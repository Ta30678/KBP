"""
LINE 實體解析器

解析 DXF LINE 實體。

LINE 實體的 DXF 結構：
```
  0
LINE
  5
<handle>
  8
<layer_name>
 10
<start_x>
 20
<start_y>
 30
<start_z>
 11
<end_x>
 21
<end_y>
 31
<end_z>
```
"""
from typing import List, Tuple, Optional
from .base import EntityParser, ParsedEntity


class LineParser(EntityParser):
    """
    LINE 實體解析器
    
    LINE 是最基本的 DXF 實體，由兩個端點定義。
    
    相關組碼：
    - 8:  圖層名稱
    - 10: 起點 X
    - 20: 起點 Y
    - 30: 起點 Z（可選，預設 0）
    - 11: 終點 X
    - 21: 終點 Y
    - 31: 終點 Z（可選，預設 0）
    """
    
    ENTITY_TYPE = "LINE"
    
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析 LINE 實體
        
        Args:
            pairs: 組碼-值對列表
            
        Returns:
            ParsedEntity 或 None
        """
        layer = "0"  # 預設圖層
        handle = ""
        color = 256
        
        start_x = 0.0
        start_y = 0.0
        start_z = 0.0
        end_x = 0.0
        end_y = 0.0
        end_z = 0.0
        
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
                    start_x = float(value)
                except ValueError:
                    pass
            elif code == 20:
                try:
                    start_y = float(value)
                except ValueError:
                    pass
            elif code == 30:
                try:
                    start_z = float(value)
                except ValueError:
                    pass
            elif code == 11:
                try:
                    end_x = float(value)
                except ValueError:
                    pass
            elif code == 21:
                try:
                    end_y = float(value)
                except ValueError:
                    pass
            elif code == 31:
                try:
                    end_z = float(value)
                except ValueError:
                    pass
        
        # 建立頂點列表（2D 投影）
        vertices = [
            (start_x, start_y),
            (end_x, end_y)
        ]
        
        return ParsedEntity(
            entity_type=self.ENTITY_TYPE,
            layer=layer,
            vertices=vertices,
            handle=handle,
            color=color,
            raw_params={
                "start": (start_x, start_y, start_z),
                "end": (end_x, end_y, end_z)
            }
        )
