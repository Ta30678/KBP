"""
CIRCLE 實體解析器

解析 DXF CIRCLE 實體。

CIRCLE 實體的 DXF 結構：
```
  0
CIRCLE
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
 40
<radius>
```
"""
from typing import List, Tuple, Optional
from .base import EntityParser, ParsedEntity


class CircleParser(EntityParser):
    """
    CIRCLE 實體解析器
    
    CIRCLE 由圓心和半徑定義。
    
    相關組碼：
    - 8:  圖層名稱
    - 10: 圓心 X
    - 20: 圓心 Y
    - 30: 圓心 Z（可選）
    - 40: 半徑
    """
    
    ENTITY_TYPE = "CIRCLE"
    
    # 圓形離散化的分段數
    DEFAULT_SEGMENTS = 64
    
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析 CIRCLE 實體
        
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
        radius = 0.0
        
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
            elif code == 40:
                try:
                    radius = float(value)
                except ValueError:
                    pass
        
        if radius <= 0:
            return None
        
        # 離散化圓形為頂點
        vertices = self.flatten_circle(
            center=(center_x, center_y),
            radius=radius,
            segments=self.DEFAULT_SEGMENTS
        )
        
        return ParsedEntity(
            entity_type=self.ENTITY_TYPE,
            layer=layer,
            vertices=vertices,
            is_closed=True,
            handle=handle,
            color=color,
            raw_params={
                "center": (center_x, center_y, center_z),
                "radius": radius
            }
        )
