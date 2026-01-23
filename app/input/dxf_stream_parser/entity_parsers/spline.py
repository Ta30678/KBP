"""
SPLINE 實體解析器

解析 DXF SPLINE（樣條曲線）實體。

SPLINE 實體的 DXF 結構：
```
  0
SPLINE
  5
<handle>
  8
<layer_name>
 70
<flags>       (1=closed, 2=periodic, 4=rational, 8=planar, 16=linear)
 71
<degree>
 72
<num_knots>
 73
<num_control_points>
 74
<num_fit_points>
 40
<knot_value>  (多個)
 10
<control_x>  (多個)
 20
<control_y>
 30
<control_z>
 11
<fit_x>      (多個，可選)
 21
<fit_y>
 31
<fit_z>
```
"""
from typing import List, Tuple, Optional
from .base import EntityParser, ParsedEntity
import math


class SplineParser(EntityParser):
    """
    SPLINE 實體解析器
    
    SPLINE 是 B-Spline 曲線，由控制點和結點定義。
    這裡使用簡化的線性插值來近似曲線。
    
    相關組碼：
    - 8:  圖層名稱
    - 70: 旗標 (1=封閉)
    - 71: 階數
    - 10, 20, 30: 控制點（多個）
    - 11, 21, 31: 擬合點（多個，可選）
    """
    
    ENTITY_TYPE = "SPLINE"
    
    # 曲線近似分段數
    SEGMENTS_PER_CONTROL_POINT = 8
    
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析 SPLINE 實體
        
        Args:
            pairs: 組碼-值對列表
            
        Returns:
            ParsedEntity 或 None
        """
        layer = "0"
        handle = ""
        color = 256
        flags = 0
        degree = 3
        
        # 控制點
        control_points: List[Tuple[float, float, float]] = []
        current_cp = [0.0, 0.0, 0.0]
        
        # 擬合點
        fit_points: List[Tuple[float, float, float]] = []
        current_fp = [0.0, 0.0, 0.0]
        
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
            elif code == 71:
                try:
                    degree = int(value)
                except ValueError:
                    pass
            elif code == 10:
                # 新控制點
                if current_cp[0] != 0 or current_cp[1] != 0:
                    control_points.append(tuple(current_cp))
                try:
                    current_cp = [float(value), 0.0, 0.0]
                except ValueError:
                    current_cp = [0.0, 0.0, 0.0]
            elif code == 20:
                try:
                    current_cp[1] = float(value)
                except ValueError:
                    pass
            elif code == 30:
                try:
                    current_cp[2] = float(value)
                except ValueError:
                    pass
            elif code == 11:
                # 新擬合點
                if current_fp[0] != 0 or current_fp[1] != 0:
                    fit_points.append(tuple(current_fp))
                try:
                    current_fp = [float(value), 0.0, 0.0]
                except ValueError:
                    current_fp = [0.0, 0.0, 0.0]
            elif code == 21:
                try:
                    current_fp[1] = float(value)
                except ValueError:
                    pass
            elif code == 31:
                try:
                    current_fp[2] = float(value)
                except ValueError:
                    pass
        
        # 儲存最後一個點
        if current_cp[0] != 0 or current_cp[1] != 0:
            control_points.append(tuple(current_cp))
        if current_fp[0] != 0 or current_fp[1] != 0:
            fit_points.append(tuple(current_fp))
        
        # 優先使用擬合點，否則使用控制點
        points = fit_points if fit_points else control_points
        
        if len(points) < 2:
            return None
        
        # 使用 Catmull-Rom 樣條近似（比 B-Spline 簡單但效果相似）
        is_closed = (flags & 1) != 0
        vertices = self._approximate_spline(points, is_closed)
        
        if len(vertices) < 2:
            # 如果近似失敗，直接連接點
            vertices = [(p[0], p[1]) for p in points]
        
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
                "degree": degree,
                "control_points": control_points,
                "fit_points": fit_points
            }
        )
    
    def _approximate_spline(
        self, 
        points: List[Tuple[float, float, float]], 
        is_closed: bool
    ) -> List[Tuple[float, float]]:
        """
        使用 Catmull-Rom 樣條近似 B-Spline
        
        Args:
            points: 控制點或擬合點列表
            is_closed: 是否封閉
            
        Returns:
            頂點座標列表
        """
        if len(points) < 2:
            return []
        
        if len(points) == 2:
            return [(points[0][0], points[0][1]), (points[1][0], points[1][1])]
        
        vertices = []
        n = len(points)
        segments = self.SEGMENTS_PER_CONTROL_POINT
        
        for i in range(n - 1):
            # 取四個點（Catmull-Rom 需要）
            p0 = points[max(0, i - 1)]
            p1 = points[i]
            p2 = points[min(n - 1, i + 1)]
            p3 = points[min(n - 1, i + 2)]
            
            for t_idx in range(segments):
                t = t_idx / segments
                
                # Catmull-Rom 插值
                t2 = t * t
                t3 = t2 * t
                
                x = 0.5 * (
                    (2 * p1[0]) +
                    (-p0[0] + p2[0]) * t +
                    (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                    (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3
                )
                
                y = 0.5 * (
                    (2 * p1[1]) +
                    (-p0[1] + p2[1]) * t +
                    (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                    (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3
                )
                
                vertices.append((x, y))
        
        # 加入最後一個點
        vertices.append((points[-1][0], points[-1][1]))
        
        return vertices
