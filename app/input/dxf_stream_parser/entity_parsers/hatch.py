"""
HATCH 實體解析器

解析 DXF HATCH（填充）實體的邊界路徑。

HATCH 是複雜實體，包含多個邊界路徑（loops）。
每個邊界路徑可以是：
1. Polyline 邊界
2. Edge 邊界（由 Line/Arc/Ellipse/Spline 組成）

HATCH 實體的主要組碼：
  0 HATCH
  8 <layer_name>
 91 <num_loops>
 92 <loop_type_flag>  (1=外部, 2=polyline, 16=最外層)
...
"""
from typing import List, Tuple, Optional, Dict, Any
from .base import EntityParser, ParsedEntity
import math


class HatchParser(EntityParser):
    """
    HATCH 實體解析器
    
    解析 HATCH 的邊界路徑，產生頂點列表。
    
    相關組碼：
    - 8:  圖層名稱
    - 91: 邊界路徑數量
    - 92: 路徑類型旗標
    - 93: 邊界邊緣數量（Edge 模式）
    - 10, 20: 頂點座標
    - 42: Bulge 值
    - 72: 邊緣類型 (1=線, 2=圓弧, 3=橢圓弧, 4=樣條)
    """
    
    ENTITY_TYPE = "HATCH"
    
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析 HATCH 實體
        
        Args:
            pairs: 組碼-值對列表
            
        Returns:
            ParsedEntity 包含所有邊界頂點
        """
        layer = "0"
        handle = ""
        color = 256
        
        all_vertices: List[Tuple[float, float]] = []
        all_loops: List[List[Tuple[float, float]]] = []
        
        # 解析狀態
        num_loops = 0
        current_loop_type = 0
        in_polyline_loop = False
        in_edge_loop = False
        num_edges = 0
        edge_count = 0
        current_edge_type = 0
        
        # 臨時資料
        loop_vertices: List[Tuple[float, float]] = []
        current_point = [0.0, 0.0]
        current_bulge = 0.0
        
        # Edge 資料
        edge_start = [0.0, 0.0]
        edge_end = [0.0, 0.0]
        arc_center = [0.0, 0.0]
        arc_radius = 0.0
        arc_start_angle = 0.0
        arc_end_angle = 0.0
        arc_ccw = True
        
        i = 0
        while i < len(pairs):
            code, value = pairs[i]
            
            if code == 8:
                layer = value
            elif code == 5:
                handle = value
            elif code == 62:
                try:
                    color = int(value)
                except ValueError:
                    pass
            elif code == 91:
                # 邊界路徑數量
                try:
                    num_loops = int(value)
                except ValueError:
                    pass
            elif code == 92:
                # 新的邊界路徑開始
                # 先儲存前一個路徑
                if loop_vertices:
                    all_vertices.extend(loop_vertices)
                    all_loops.append(loop_vertices)
                    loop_vertices = []
                
                try:
                    current_loop_type = int(value)
                except ValueError:
                    current_loop_type = 0
                
                in_polyline_loop = (current_loop_type & 2) != 0
                in_edge_loop = not in_polyline_loop
                edge_count = 0
                
            elif code == 93:
                # 邊緣數量（Edge 模式）
                try:
                    num_edges = int(value)
                except ValueError:
                    num_edges = 0
                edge_count = 0
                
            elif code == 72 and in_edge_loop:
                # 邊緣類型
                try:
                    current_edge_type = int(value)
                except ValueError:
                    current_edge_type = 1
                
            elif code == 10:
                try:
                    if in_polyline_loop:
                        # Polyline 頂點
                        if current_point[0] != 0 or current_point[1] != 0 or loop_vertices:
                            # 處理前一個頂點的 bulge
                            loop_vertices.append((current_point[0], current_point[1]))
                            if abs(current_bulge) > 1e-10 and len(loop_vertices) >= 1:
                                # 這裡簡化處理，不計算弧線中間點
                                pass
                        current_point = [float(value), 0.0]
                        current_bulge = 0.0
                    elif in_edge_loop:
                        # Edge 頂點
                        if current_edge_type == 1:  # Line
                            edge_start = [float(value), current_point[1] if len(current_point) > 1 else 0.0]
                            current_point[0] = float(value)
                        elif current_edge_type == 2:  # Arc
                            arc_center[0] = float(value)
                        else:
                            current_point[0] = float(value)
                except ValueError:
                    pass
                    
            elif code == 20:
                try:
                    if in_polyline_loop:
                        current_point[1] = float(value)
                    elif in_edge_loop:
                        if current_edge_type == 1:
                            edge_start[1] = float(value)
                            current_point[1] = float(value)
                        elif current_edge_type == 2:
                            arc_center[1] = float(value)
                        else:
                            current_point[1] = float(value)
                except ValueError:
                    pass
                    
            elif code == 11:
                try:
                    if current_edge_type == 1:  # Line end point
                        edge_end[0] = float(value)
                except ValueError:
                    pass
                    
            elif code == 21:
                try:
                    if current_edge_type == 1:  # Line end point
                        edge_end[1] = float(value)
                        # 完成一條線
                        loop_vertices.append((edge_start[0], edge_start[1]))
                        loop_vertices.append((edge_end[0], edge_end[1]))
                        edge_count += 1
                except ValueError:
                    pass
                    
            elif code == 40:
                try:
                    if current_edge_type == 2:  # Arc radius
                        arc_radius = float(value)
                except ValueError:
                    pass
                    
            elif code == 50:
                try:
                    if current_edge_type == 2:  # Arc start angle
                        arc_start_angle = float(value)
                except ValueError:
                    pass
                    
            elif code == 51:
                try:
                    if current_edge_type == 2:  # Arc end angle
                        arc_end_angle = float(value)
                        # 完成一個弧
                        arc_pts = self.flatten_arc(
                            (arc_center[0], arc_center[1]),
                            arc_radius,
                            arc_start_angle,
                            arc_end_angle,
                            segments=16
                        )
                        loop_vertices.extend(arc_pts)
                        edge_count += 1
                except ValueError:
                    pass
                    
            elif code == 42:
                try:
                    current_bulge = float(value)
                except ValueError:
                    pass
            
            i += 1
        
        # 儲存最後一個頂點和路徑
        if in_polyline_loop and (current_point[0] != 0 or current_point[1] != 0):
            loop_vertices.append((current_point[0], current_point[1]))
        
        if loop_vertices:
            all_vertices.extend(loop_vertices)
            all_loops.append(loop_vertices)
        
        if not all_vertices:
            return None
        
        return ParsedEntity(
            entity_type=self.ENTITY_TYPE,
            layer=layer,
            vertices=all_vertices,
            handle=handle,
            color=color,
            raw_params={
                "num_loops": num_loops,
                "vertex_count": len(all_vertices),
                "loops": all_loops 
            }
        )
