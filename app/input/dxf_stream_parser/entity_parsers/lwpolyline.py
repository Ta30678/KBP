"""
LWPOLYLINE 實體解析器

解析 DXF LWPOLYLINE（輕量多段線）實體。

LWPOLYLINE 實體的 DXF 結構：
```
  0
LWPOLYLINE
  5
<handle>
  8
<layer_name>
 90
<vertex_count>
 70
<flags>       (1 = closed)
 10
<x1>
 20
<y1>
 42
<bulge1>      (可選，弧段)
 10
<x2>
 20
<y2>
 42
<bulge2>
...
```
"""
from typing import List, Tuple, Optional
from .base import EntityParser, ParsedEntity


class LWPolylineParser(EntityParser):
    """
    LWPOLYLINE 實體解析器
    
    LWPOLYLINE 是輕量級多段線，2D only。
    比傳統 POLYLINE 更簡潔高效。
    
    相關組碼：
    - 8:  圖層名稱
    - 90: 頂點數量
    - 70: 旗標 (1 = 封閉)
    - 10: 頂點 X（多個）
    - 20: 頂點 Y（多個）
    - 42: Bulge 值（可選，定義弧段）
    - 40: 起始寬度（可選）
    - 41: 結束寬度（可選）
    """
    
    ENTITY_TYPE = "LWPOLYLINE"
    
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析 LWPOLYLINE 實體
        
        Args:
            pairs: 組碼-值對列表
            
        Returns:
            ParsedEntity 或 None
        """
        layer = "0"
        handle = ""
        color = 256
        flags = 0
        
        # 收集頂點資料
        # 每個頂點有 x, y, 和可選的 bulge
        raw_vertices: List[dict] = []
        current_vertex = {}
        
        for code, value in pairs:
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
            elif code == 10:
                # 新頂點開始
                if current_vertex.get('x') is not None:
                    # 儲存前一個頂點
                    raw_vertices.append(current_vertex)
                    current_vertex = {}
                try:
                    current_vertex['x'] = float(value)
                except ValueError:
                    current_vertex['x'] = 0.0
            elif code == 20:
                try:
                    current_vertex['y'] = float(value)
                except ValueError:
                    current_vertex['y'] = 0.0
            elif code == 42:
                try:
                    current_vertex['bulge'] = float(value)
                except ValueError:
                    pass
        
        # 儲存最後一個頂點
        if current_vertex.get('x') is not None:
            raw_vertices.append(current_vertex)
        
        if len(raw_vertices) < 2:
            return None
        
        # 建立頂點列表，處理 bulge（弧線）
        vertices = []
        is_closed = (flags & 1) != 0
        
        for i, v in enumerate(raw_vertices):
            x = v.get('x', 0.0)
            y = v.get('y', 0.0)
            bulge = v.get('bulge', 0.0)
            
            vertices.append((x, y))
            
            # 如果有 bulge，計算弧線中間點
            if abs(bulge) > 1e-10:
                # 確定下一個頂點
                if i < len(raw_vertices) - 1:
                    next_v = raw_vertices[i + 1]
                elif is_closed:
                    next_v = raw_vertices[0]
                else:
                    continue
                
                next_x = next_v.get('x', 0.0)
                next_y = next_v.get('y', 0.0)
                
                # 計算弧線上的中間點
                arc_points = self.bulge_to_arc(
                    (x, y),
                    (next_x, next_y),
                    bulge,
                    segments=8
                )
                # 加入弧線點（不包含終點，因為下一個迴圈會加入）
                vertices.extend(arc_points[:-1])
        
        # 如果封閉，加入起點作為終點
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
                "raw_vertices": raw_vertices
            }
        )
