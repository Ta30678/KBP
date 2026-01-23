"""
ELLIPSE 實體解析器

解析 DXF ELLIPSE（橢圓）實體。

ELLIPSE 實體的 DXF 結構：
```
  0
ELLIPSE
  5
<handle>
  8
<layer_name>
 10
<center_x>
 20
<center_y>
 30
<center_z>
 11
<major_axis_x>   (主軸端點相對於圓心)
 21
<major_axis_y>
 31
<major_axis_z>
 40
<ratio>          (短軸/長軸比例)
 41
<start_param>    (起始參數，0-2π)
 42
<end_param>      (結束參數，0-2π)
```
"""
from typing import List, Tuple, Optional
from .base import EntityParser, ParsedEntity
import math


class EllipseParser(EntityParser):
    """
    ELLIPSE 實體解析器
    
    ELLIPSE 由圓心、主軸向量、軸比例和參數範圍定義。
    
    相關組碼：
    - 8:  圖層名稱
    - 10, 20, 30: 圓心
    - 11, 21, 31: 主軸端點（相對於圓心的向量）
    - 40: 短軸/長軸比例 (0-1)
    - 41: 起始參數（弧度）
    - 42: 結束參數（弧度）
    """
    
    ENTITY_TYPE = "ELLIPSE"
    
    # 橢圓離散化的分段數
    DEFAULT_SEGMENTS = 64
    
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析 ELLIPSE 實體
        
        Args:
            pairs: 組碼-值對列表
            
        Returns:
            ParsedEntity 或 None
        """
        layer = "0"
        handle = ""
        color = 256
        
        center_x = 0.0
        center_y = 0.0
        center_z = 0.0
        
        major_x = 1.0  # 主軸 X 分量
        major_y = 0.0  # 主軸 Y 分量
        major_z = 0.0
        
        ratio = 1.0    # 短軸/長軸比例
        start_param = 0.0
        end_param = 2 * math.pi  # 完整橢圓
        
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
            elif code == 10:
                try:
                    center_x = float(value)
                except ValueError:
                    pass
            elif code == 20:
                try:
                    center_y = float(value)
                except ValueError:
                    pass
            elif code == 30:
                try:
                    center_z = float(value)
                except ValueError:
                    pass
            elif code == 11:
                try:
                    major_x = float(value)
                except ValueError:
                    pass
            elif code == 21:
                try:
                    major_y = float(value)
                except ValueError:
                    pass
            elif code == 31:
                try:
                    major_z = float(value)
                except ValueError:
                    pass
            elif code == 40:
                try:
                    ratio = float(value)
                except ValueError:
                    pass
            elif code == 41:
                try:
                    start_param = float(value)
                except ValueError:
                    pass
            elif code == 42:
                try:
                    end_param = float(value)
                except ValueError:
                    pass
        
        # 計算主軸長度
        major_length = math.sqrt(major_x**2 + major_y**2)
        if major_length < 1e-10:
            return None
        
        # 計算主軸角度（旋轉）
        rotation = math.atan2(major_y, major_x)
        
        # 計算短軸長度
        minor_length = major_length * ratio
        
        # 離散化橢圓
        vertices = self._flatten_ellipse(
            center=(center_x, center_y),
            major_length=major_length,
            minor_length=minor_length,
            rotation=rotation,
            start_param=start_param,
            end_param=end_param,
            segments=self.DEFAULT_SEGMENTS
        )
        
        if len(vertices) < 2:
            return None
        
        # 判斷是否為完整橢圓
        is_closed = abs(end_param - start_param - 2 * math.pi) < 0.01
        
        return ParsedEntity(
            entity_type=self.ENTITY_TYPE,
            layer=layer,
            vertices=vertices,
            is_closed=is_closed,
            handle=handle,
            color=color,
            raw_params={
                "center": (center_x, center_y, center_z),
                "major_axis": (major_x, major_y, major_z),
                "ratio": ratio,
                "start_param": start_param,
                "end_param": end_param
            }
        )
    
    def _flatten_ellipse(
        self,
        center: Tuple[float, float],
        major_length: float,
        minor_length: float,
        rotation: float,
        start_param: float,
        end_param: float,
        segments: int
    ) -> List[Tuple[float, float]]:
        """
        將橢圓離散化為頂點列表
        
        橢圓參數方程：
        x = a * cos(t)
        y = b * sin(t)
        旋轉後：
        x' = x * cos(θ) - y * sin(θ) + cx
        y' = x * sin(θ) + y * cos(θ) + cy
        
        Args:
            center: 圓心
            major_length: 主軸長度
            minor_length: 短軸長度
            rotation: 旋轉角度（弧度）
            start_param: 起始參數
            end_param: 結束參數
            segments: 分段數
            
        Returns:
            頂點座標列表
        """
        cos_rot = math.cos(rotation)
        sin_rot = math.sin(rotation)
        
        # 處理參數範圍
        if end_param < start_param:
            end_param += 2 * math.pi
        
        param_span = end_param - start_param
        step = param_span / segments
        
        vertices = []
        for i in range(segments + 1):
            t = start_param + i * step
            
            # 橢圓上的點（未旋轉）
            x_local = major_length * math.cos(t)
            y_local = minor_length * math.sin(t)
            
            # 旋轉並平移到世界坐標
            x = center[0] + x_local * cos_rot - y_local * sin_rot
            y = center[1] + x_local * sin_rot + y_local * cos_rot
            
            vertices.append((x, y))
        
        return vertices
