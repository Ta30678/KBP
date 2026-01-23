"""
POLYLINE 實體解析器

解析 DXF POLYLINE（傳統多段線）實體。

POLYLINE 與 LWPOLYLINE 不同，是由多個獨立的 VERTEX 實體組成的複合實體。
結構如下：
```
  0
POLYLINE
  8
<layer_name>
 66
1              (vertices follow flag)
 70
<flags>
  0
VERTEX
 10
<x1>
 20
<y1>
 42
<bulge1>
  0
VERTEX
 10
<x2>
 20
<y2>
  0
SEQEND
```

注意：這個解析器需要特殊處理，因為 VERTEX 是獨立的實體。
在流式解析器中，我們需要在主解析迴圈中特別處理 POLYLINE 序列。
"""
from typing import List, Tuple, Optional, Dict, Any
from .base import EntityParser, ParsedEntity


class PolylineParser(EntityParser):
    """
    POLYLINE（傳統多段線）實體解析器
    
    注意：此解析器預期接收包含 VERTEX 資料的配對列表。
    主解析器需要將 POLYLINE 到 SEQEND 之間的所有內容一起傳入。
    
    相關組碼：
    - 8:  圖層名稱
    - 70: 旗標 (1 = 封閉)
    - 10, 20: 頂點座標（在 VERTEX 實體中）
    - 42: Bulge 值（在 VERTEX 實體中）
    """
    
    ENTITY_TYPE = "POLYLINE"
    
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析 POLYLINE 實體
        
        Args:
            pairs: 組碼-值對列表（包含 VERTEX 資料）
            
        Returns:
            ParsedEntity 或 None
        """
        layer = "0"
        handle = ""
        color = 256
        flags = 0
        
        # 收集頂點
        vertices_data: List[Dict[str, Any]] = []
        current_vertex: Optional[Dict[str, Any]] = None
        in_vertex = False
        
        for code, value in pairs:
            # POLYLINE 本身的屬性
            if not in_vertex:
                if code == 8:
                    layer = value
                elif code == 5:
                    handle = value
                elif code == 62:
                    try:
                        color = int(value)
                    except ValueError:
                        pass
                elif code == 70:
                    try:
                        flags = int(value)
                    except ValueError:
                        pass
            
            # 處理 VERTEX
            if code == 0 and value == 'VERTEX':
                # 儲存前一個頂點
                if current_vertex and current_vertex.get('x') is not None:
                    vertices_data.append(current_vertex)
                current_vertex = {}
                in_vertex = True
                continue
            
            if code == 0 and value == 'SEQEND':
                # 序列結束，儲存最後一個頂點
                if current_vertex and current_vertex.get('x') is not None:
                    vertices_data.append(current_vertex)
                break
            
            # VERTEX 的屬性
            if in_vertex and current_vertex is not None:
                if code == 10:
                    try:
                        current_vertex['x'] = float(value)
                    except ValueError:
                        pass
                elif code == 20:
                    try:
                        current_vertex['y'] = float(value)
                    except ValueError:
                        pass
                elif code == 30:
                    try:
                        current_vertex['z'] = float(value)
                    except ValueError:
                        pass
                elif code == 42:
                    try:
                        current_vertex['bulge'] = float(value)
                    except ValueError:
                        pass
        
        if len(vertices_data) < 2:
            return None
        
        # 建立頂點列表，處理 bulge
        vertices: List[Tuple[float, float]] = []
        is_closed = (flags & 1) != 0
        
        for i, v in enumerate(vertices_data):
            x = v.get('x', 0.0)
            y = v.get('y', 0.0)
            bulge = v.get('bulge', 0.0)
            
            vertices.append((x, y))
            
            # 處理弧段
            if abs(bulge) > 1e-10:
                if i < len(vertices_data) - 1:
                    next_v = vertices_data[i + 1]
                elif is_closed:
                    next_v = vertices_data[0]
                else:
                    continue
                
                next_x = next_v.get('x', 0.0)
                next_y = next_v.get('y', 0.0)
                
                arc_points = self.bulge_to_arc(
                    (x, y),
                    (next_x, next_y),
                    bulge,
                    segments=8
                )
                vertices.extend(arc_points[:-1])
        
        # 如果封閉，加入起點
        if is_closed and vertices:
            vertices.append(vertices[0])
        
        return ParsedEntity(
            entity_type=self.ENTITY_TYPE,
            layer=layer,
            vertices=vertices,
            is_closed=is_closed,
            handle=handle,
            color=color,
            raw_params={
                "flags": flags,
                "vertices_data": vertices_data
            }
        )
