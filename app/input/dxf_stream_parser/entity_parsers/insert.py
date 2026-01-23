"""
INSERT 實體解析器

解析 DXF INSERT（圖塊插入）實體，並支援圖塊展開。

INSERT 實體的 DXF 結構：
```
  0
INSERT
  5
<handle>
  8
<layer_name>
  2
<block_name>
 10
<insert_x>
 20
<insert_y>
 30
<insert_z>
 41
<x_scale>      (預設 1.0)
 42
<y_scale>      (預設 1.0)
 43
<z_scale>      (預設 1.0)
 50
<rotation>     (度，預設 0)
```
"""
import math
from typing import List, Tuple, Optional, Dict, Any, TYPE_CHECKING
from dataclasses import dataclass, field
from .base import EntityParser, ParsedEntity

if TYPE_CHECKING:
    from ..block_resolver import BlockDefinition


@dataclass
class InsertEntity:
    """INSERT 實體資料（未展開）"""
    block_name: str
    layer: str = "0"
    insert_point: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    x_scale: float = 1.0
    y_scale: float = 1.0
    z_scale: float = 1.0
    rotation: float = 0.0  # 度
    handle: str = ""
    color: int = 256


class InsertParser(EntityParser):
    """
    INSERT 實體解析器
    
    解析 INSERT 實體的基本屬性。
    實際的圖塊展開由 InsertExpander 處理。
    
    相關組碼：
    - 8:  圖層名稱
    - 2:  圖塊名稱
    - 10, 20, 30: 插入點
    - 41: X 縮放
    - 42: Y 縮放
    - 43: Z 縮放
    - 50: 旋轉角度（度）
    """
    
    ENTITY_TYPE = "INSERT"
    
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析 INSERT 實體
        
        注意：此方法只回傳 INSERT 的位置資訊（單點），
        不會展開圖塊內容。使用 InsertExpander 進行完整展開。
        
        Returns:
            ParsedEntity 包含插入點座標
        """
        insert = self.parse_insert_data(pairs)
        if not insert:
            return None
        
        # 回傳單點表示 INSERT 位置
        vertices = [
            (insert.insert_point[0], insert.insert_point[1])
        ]
        
        return ParsedEntity(
            entity_type=self.ENTITY_TYPE,
            layer=insert.layer,
            vertices=vertices,
            handle=insert.handle,
            color=insert.color,
            raw_params={
                "block_name": insert.block_name,
                "insert_point": insert.insert_point,
                "x_scale": insert.x_scale,
                "y_scale": insert.y_scale,
                "z_scale": insert.z_scale,
                "rotation": insert.rotation
            }
        )
    
    def parse_insert_data(self, pairs: List[Tuple[int, str]]) -> Optional[InsertEntity]:
        """
        解析 INSERT 完整資料
        
        Args:
            pairs: 組碼-值對列表
            
        Returns:
            InsertEntity 或 None
        """
        insert = InsertEntity(block_name="")
        
        insert_x = 0.0
        insert_y = 0.0
        insert_z = 0.0
        
        for code, value in pairs:
            if code == 8:
                insert.layer = value
            elif code == 5:
                insert.handle = value
            elif code == 62:
                try:
                    insert.color = int(value)
                except ValueError:
                    pass
            elif code == 2:
                insert.block_name = value
            elif code == 10:
                try:
                    insert_x = float(value)
                except ValueError:
                    pass
            elif code == 20:
                try:
                    insert_y = float(value)
                except ValueError:
                    pass
            elif code == 30:
                try:
                    insert_z = float(value)
                except ValueError:
                    pass
            elif code == 41:
                try:
                    insert.x_scale = float(value)
                except ValueError:
                    pass
            elif code == 42:
                try:
                    insert.y_scale = float(value)
                except ValueError:
                    pass
            elif code == 43:
                try:
                    insert.z_scale = float(value)
                except ValueError:
                    pass
            elif code == 50:
                try:
                    insert.rotation = float(value)
                except ValueError:
                    pass
        
        insert.insert_point = (insert_x, insert_y, insert_z)
        
        if not insert.block_name:
            return None
        
        return insert


class InsertExpander:
    """
    INSERT 圖塊展開器
    
    將 INSERT 實體展開為其引用的圖塊中的實際幾何實體。
    支援縮放、旋轉和平移變換。
    
    使用範例:
        from app.input.dxf_stream_parser.block_resolver import BlockResolver
        
        resolver = BlockResolver("file.dxf")
        resolver.parse()
        
        expander = InsertExpander(resolver)
        
        # 假設 insert_data 是解析得到的 InsertEntity
        expanded = expander.expand(insert_data)
        
        for entity in expanded:
            print(f"展開的 {entity.entity_type}")
    """
    
    def __init__(self, block_resolver):
        """
        初始化展開器
        
        Args:
            block_resolver: BlockResolver 實例
        """
        self.block_resolver = block_resolver
        self._entity_parsers = None
    
    @property
    def entity_parsers(self) -> Dict[str, EntityParser]:
        """延遲載入實體解析器"""
        if self._entity_parsers is None:
            from .line import LineParser
            from .lwpolyline import LWPolylineParser
            from .arc import ArcParser
            from .circle import CircleParser
            from .spline import SplineParser
            from .ellipse import EllipseParser
            from .polyline import PolylineParser
            
            self._entity_parsers = {
                "LINE": LineParser(),
                "LWPOLYLINE": LWPolylineParser(),
                "POLYLINE": PolylineParser(),
                "ARC": ArcParser(),
                "CIRCLE": CircleParser(),
                "SPLINE": SplineParser(),
                "ELLIPSE": EllipseParser(),
            }
        return self._entity_parsers
    
    def expand(
        self, 
        insert: InsertEntity,
        max_depth: int = 10
    ) -> List[ParsedEntity]:
        """
        展開 INSERT 實體
        
        Args:
            insert: InsertEntity 資料
            max_depth: 最大巢狀深度（防止無限遞迴）
            
        Returns:
            展開後的 ParsedEntity 列表
        """
        if max_depth <= 0:
            return []
        
        # 取得圖塊定義
        block = self.block_resolver.get_block(insert.block_name)
        if not block:
            return []
        
        expanded_entities = []
        
        # 計算變換參數
        rotation_rad = math.radians(insert.rotation)
        cos_rot = math.cos(rotation_rad)
        sin_rot = math.sin(rotation_rad)
        
        # 處理圖塊內的每個實體
        for entity_type, pairs in block.entities_data:
            # 巢狀 INSERT
            if entity_type == "INSERT":
                nested_insert = InsertParser().parse_insert_data(pairs)
                if nested_insert:
                    # 變換巢狀 INSERT 的位置
                    transformed_point = self._transform_point(
                        nested_insert.insert_point,
                        insert.insert_point,
                        insert.x_scale,
                        insert.y_scale,
                        cos_rot,
                        sin_rot,
                        block.base_point
                    )
                    
                    # 建立變換後的巢狀 INSERT
                    nested_insert.insert_point = transformed_point
                    nested_insert.x_scale *= insert.x_scale
                    nested_insert.y_scale *= insert.y_scale
                    nested_insert.rotation += insert.rotation
                    
                    # 如果 INSERT 沒有指定圖層，繼承父 INSERT 的圖層
                    if nested_insert.layer == "0":
                        nested_insert.layer = insert.layer
                    
                    # 遞迴展開
                    nested_expanded = self.expand(nested_insert, max_depth - 1)
                    expanded_entities.extend(nested_expanded)
                continue
            
            # 一般實體
            parser = self.entity_parsers.get(entity_type)
            if not parser:
                continue
            
            try:
                entity = parser.parse(pairs)
                if entity is None:
                    continue
                
                # 變換頂點
                transformed_vertices = []
                for x, y in entity.vertices:
                    tx, ty = self._transform_point_2d(
                        x, y,
                        insert.insert_point[0], insert.insert_point[1],
                        insert.x_scale, insert.y_scale,
                        cos_rot, sin_rot,
                        block.base_point[0], block.base_point[1]
                    )
                    transformed_vertices.append((tx, ty))
                
                entity.vertices = transformed_vertices
                
                # 圖層繼承：如果實體在圖層 "0"，繼承 INSERT 的圖層
                if entity.layer == "0":
                    entity.layer = insert.layer
                
                expanded_entities.append(entity)
                
            except Exception as e:
                # 解析失敗，跳過
                continue
        
        return expanded_entities
    
    def _transform_point(
        self,
        point: Tuple[float, float, float],
        insert_point: Tuple[float, float, float],
        x_scale: float,
        y_scale: float,
        cos_rot: float,
        sin_rot: float,
        base_point: Tuple[float, float, float]
    ) -> Tuple[float, float, float]:
        """3D 座標變換"""
        # 相對於基點
        x = point[0] - base_point[0]
        y = point[1] - base_point[1]
        z = point[2] - base_point[2]
        
        # 縮放
        x *= x_scale
        y *= y_scale
        
        # 旋轉（只在 XY 平面）
        rx = x * cos_rot - y * sin_rot
        ry = x * sin_rot + y * cos_rot
        
        # 平移到插入點
        return (
            rx + insert_point[0],
            ry + insert_point[1],
            z + insert_point[2]
        )
    
    def _transform_point_2d(
        self,
        x: float, y: float,
        insert_x: float, insert_y: float,
        x_scale: float, y_scale: float,
        cos_rot: float, sin_rot: float,
        base_x: float, base_y: float
    ) -> Tuple[float, float]:
        """2D 座標變換"""
        # 相對於基點
        px = x - base_x
        py = y - base_y
        
        # 縮放
        px *= x_scale
        py *= y_scale
        
        # 旋轉
        rx = px * cos_rot - py * sin_rot
        ry = px * sin_rot + py * cos_rot
        
        # 平移
        return (rx + insert_x, ry + insert_y)
