"""
DXF 流式解析器 - 主類別

整合流式讀取器和各實體解析器，提供與 DXFParser 相同的介面。
"""
import os
import time
from typing import Dict, List, Optional, Tuple, Any, Set
from dataclasses import dataclass, field

from .stream_reader import DXFStreamReader, GroupCodePair
from .section_locator import SectionLocator, SectionInfo
from .block_resolver import BlockResolver, BlockDefinition
from .entity_parsers import (
    EntityParser, ParsedEntity,
    LineParser, LWPolylineParser, ArcParser, CircleParser,
    SplineParser, EllipseParser, PolylineParser,
    InsertParser, InsertExpander, HatchParser
)


@dataclass
class StreamParserResult:
    """流式解析器的結果"""
    entities: List[ParsedEntity]
    parse_time: float  # 解析耗時（秒）
    entity_count_by_type: Dict[str, int] = field(default_factory=dict)
    entity_count_by_layer: Dict[str, int] = field(default_factory=dict)
    insert_expanded_count: int = 0  # INSERT 展開的實體數量


class DXFStreamParser:
    """
    DXF 流式解析器
    
    使用原生流式讀取取代 ezdxf，提供更高效能。
    
    支援的實體類型：
    - LINE
    - LWPOLYLINE（含 bulge 弧段）
    - POLYLINE（傳統多段線）
    - ARC
    - CIRCLE
    - SPLINE（樣條曲線）
    - ELLIPSE（橢圓）
    - INSERT（圖塊引用，支援展開）
    - HATCH（填充邊界）
    
    使用範例:
        parser = DXFStreamParser("file.dxf")
        
        # 取得圖層列表
        layers = parser.get_layers()
        
        # 解析指定圖層的實體（自動展開 INSERT）
        result = parser.parse_entities(["Layer1", "Layer2"], expand_inserts=True)
        
        for entity in result.entities:
            print(f"{entity.entity_type} on {entity.layer}: {entity.length:.2f}")
    """
    
    # 可用的實體解析器
    ENTITY_PARSERS: Dict[str, EntityParser] = {
        "LINE": LineParser(),
        "LWPOLYLINE": LWPolylineParser(),
        "POLYLINE": PolylineParser(),
        "ARC": ArcParser(),
        "CIRCLE": CircleParser(),
        "SPLINE": SplineParser(),
        "ELLIPSE": EllipseParser(),
        "INSERT": InsertParser(),
        "HATCH": HatchParser(),
    }
    
    def __init__(self, filepath: str, encoding: Optional[str] = None):
        """
        初始化流式解析器
        
        Args:
            filepath: DXF 檔案路徑
            encoding: 指定編碼，None 則自動偵測
        """
        self.filepath = filepath
        self._encoding = encoding
        
        # 核心元件
        self._reader: Optional[DXFStreamReader] = None
        self._locator: Optional[SectionLocator] = None
        
        # 快取
        self._layers_cache: Optional[Dict[str, dict]] = None
        self._sections_cache: Optional[Dict[str, SectionInfo]] = None
        
        # 驗證檔案
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"檔案不存在: {filepath}")
    
    @property
    def reader(self) -> DXFStreamReader:
        """取得流式讀取器（延遲初始化）"""
        if self._reader is None:
            self._reader = DXFStreamReader(self.filepath)
            if self._encoding:
                self._reader._encoding = self._encoding
            else:
                self._reader.detect_encoding()
                self._encoding = self._reader._encoding
        return self._reader
    
    @property
    def locator(self) -> SectionLocator:
        """取得區段定位器（延遲初始化）"""
        if self._locator is None:
            self._locator = SectionLocator(
                self.filepath, 
                encoding=self._encoding or 'utf-8'
            )
        return self._locator
    
    @property
    def encoding(self) -> str:
        """檔案編碼"""
        if self._encoding is None:
            _ = self.reader  # 觸發偵測
        return self._encoding or 'utf-8'
    
    def get_sections(self) -> Dict[str, SectionInfo]:
        """
        取得檔案區段資訊
        
        Returns:
            區段名稱 -> SectionInfo 映射
        """
        if self._sections_cache is None:
            self._sections_cache = self.locator.scan()
        return self._sections_cache
    
    def get_layers(self) -> Dict[str, dict]:
        """
        取得圖層列表
        
        從 TABLES 區段的 LAYER 表格解析。
        
        Returns:
            圖層名稱 -> 圖層資訊 映射
        """
        if self._layers_cache is not None:
            return self._layers_cache
        
        print(f"\n>> 流式解析圖層資訊...")
        start_time = time.time()
        
        layers = {}
        in_tables = False
        in_layer_table = False
        current_layer: Dict[str, Any] = {}
        
        for pair in self.reader.iter_pairs():
            # 進入 TABLES 區段
            if pair.code == 2 and pair.value.upper() == 'TABLES':
                in_tables = True
                continue
            
            # TABLES 區段結束
            if in_tables and pair.code == 0 and pair.value in ('ENDSEC', 'EOF'):
                # 儲存最後一個圖層
                if current_layer.get('name'):
                    layers[current_layer['name']] = self._finalize_layer(current_layer)
                break
            
            if not in_tables:
                continue
            
            # 進入 LAYER 表格
            if pair.code == 2 and pair.value == 'LAYER' and not in_layer_table:
                in_layer_table = True
                continue
            
            # LAYER 表格結束
            if in_layer_table and pair.code == 0 and pair.value == 'ENDTAB':
                if current_layer.get('name'):
                    layers[current_layer['name']] = self._finalize_layer(current_layer)
                break
            
            if not in_layer_table:
                continue
            
            # 新圖層開始
            if pair.code == 0 and pair.value == 'LAYER':
                if current_layer.get('name'):
                    layers[current_layer['name']] = self._finalize_layer(current_layer)
                current_layer = {}
                continue
            
            # 解析圖層屬性
            if pair.code == 2:
                current_layer['name'] = pair.value
            elif pair.code == 62:
                try:
                    current_layer['color'] = int(pair.value)
                except ValueError:
                    pass
            elif pair.code == 420:
                # TrueColor
                try:
                    rgb_int = int(pair.value)
                    r = (rgb_int >> 16) & 0xFF
                    g = (rgb_int >> 8) & 0xFF
                    b = rgb_int & 0xFF
                    current_layer['truecolor'] = f"#{r:02X}{g:02X}{b:02X}"
                except ValueError:
                    pass
            elif pair.code == 70:
                try:
                    current_layer['flags'] = int(pair.value)
                except ValueError:
                    pass
            elif pair.code == 6:
                current_layer['linetype'] = pair.value
            elif pair.code == 370:
                try:
                    current_layer['lineweight'] = int(pair.value)
                except ValueError:
                    pass
        
        elapsed = time.time() - start_time
        print(f"[OK] 找到 {len(layers)} 個圖層 ({elapsed:.2f} 秒)")
        
        self._layers_cache = layers
        return layers
    
    def _finalize_layer(self, layer_data: dict) -> dict:
        """整理圖層資料"""
        name = layer_data.get('name', 'Unknown')
        color = layer_data.get('color', 7)
        flags = layer_data.get('flags', 0)
        
        result = {
            "name": name,
            "color": abs(color) if color < 0 else color,
            "flags": flags,
            "linetype": layer_data.get('linetype', 'Continuous'),
            "lineweight": layer_data.get('lineweight', -3),
            "is_frozen": (flags & 1) != 0,
            "is_locked": (flags & 4) != 0,
            "is_off": color < 0
        }
        
        if 'truecolor' in layer_data:
            result['truecolor'] = layer_data['truecolor']
        
        return result
    
    def parse_entities(
        self, 
        target_layers: Optional[List[str]] = None,
        entity_types: Optional[List[str]] = None,
        expand_inserts: bool = False
    ) -> StreamParserResult:
        """
        解析實體
        
        Args:
            target_layers: 目標圖層列表，None 表示所有圖層
            entity_types: 目標實體類型，None 表示所有支援的類型
            expand_inserts: 是否展開 INSERT 圖塊引用
            
        Returns:
            StreamParserResult
        """
        print(f"\n>> 流式解析實體...")
        start_time = time.time()
        
        # 準備目標條件
        target_layer_set: Optional[Set[str]] = None
        if target_layers:
            target_layer_set = set(target_layers)
            print(f"   目標圖層: {len(target_layer_set)} 個")
        
        target_type_set: Optional[Set[str]] = None
        if entity_types:
            target_type_set = set(t.upper() for t in entity_types)
        else:
            target_type_set = set(self.ENTITY_PARSERS.keys())
        print(f"   目標類型: {target_type_set}")
        
        # 如果要展開 INSERT，先解析 BLOCKS
        block_resolver = None
        insert_expander = None
        if expand_inserts:
            print(f"   啟用 INSERT 展開...")
            block_resolver = BlockResolver(self.filepath, encoding=self.encoding)
            block_resolver.parse()
            insert_expander = InsertExpander(block_resolver)
        
        # 解析實體
        entities: List[ParsedEntity] = []
        count_by_type: Dict[str, int] = {}
        count_by_layer: Dict[str, int] = {}
        insert_expanded_count = 0
        
        # 狀態機
        in_entities = False
        current_entity_type: Optional[str] = None
        current_pairs: List[Tuple[int, str]] = []
        
        for pair in self.reader.iter_pairs():
            # 進入 ENTITIES 區段
            if pair.code == 2 and pair.value.upper() == 'ENTITIES':
                in_entities = True
                continue
            
            # ENTITIES 區段結束
            if in_entities and pair.code == 0 and pair.value in ('ENDSEC', 'EOF'):
                # 處理最後一個實體
                if current_entity_type and current_pairs:
                    result = self._process_entity(
                        current_entity_type, current_pairs,
                        target_layer_set, target_type_set,
                        expand_inserts, insert_expander
                    )
                    for entity in result:
                        entities.append(entity)
                        count_by_type[entity.entity_type] = count_by_type.get(entity.entity_type, 0) + 1
                        count_by_layer[entity.layer] = count_by_layer.get(entity.layer, 0) + 1
                    if current_entity_type == 'INSERT' and len(result) > 0:
                        insert_expanded_count += len(result)
                break
            
            if not in_entities:
                continue
            
            # 新實體開始
            if pair.code == 0:
                # 處理前一個實體
                if current_entity_type and current_pairs:
                    result = self._process_entity(
                        current_entity_type, current_pairs,
                        target_layer_set, target_type_set,
                        expand_inserts, insert_expander
                    )
                    for entity in result:
                        entities.append(entity)
                        count_by_type[entity.entity_type] = count_by_type.get(entity.entity_type, 0) + 1
                        count_by_layer[entity.layer] = count_by_layer.get(entity.layer, 0) + 1
                    if current_entity_type == 'INSERT' and len(result) > 0:
                        insert_expanded_count += len(result)
                
                # 重置
                current_entity_type = pair.value.upper()
                current_pairs = []
            else:
                # 收集組碼-值對
                current_pairs.append((pair.code, pair.value))
        
        elapsed = time.time() - start_time
        print(f"[OK] 解析完成: {len(entities)} 個實體 ({elapsed:.2f} 秒)")
        if insert_expanded_count > 0:
            print(f"   INSERT 展開: {insert_expanded_count} 個實體")
        
        # 輸出統計
        for etype, count in sorted(count_by_type.items(), key=lambda x: -x[1])[:5]:
            print(f"   {etype}: {count}")
        
        return StreamParserResult(
            entities=entities,
            parse_time=elapsed,
            entity_count_by_type=count_by_type,
            entity_count_by_layer=count_by_layer,
            insert_expanded_count=insert_expanded_count
        )
    
    def _process_entity(
        self,
        entity_type: str,
        pairs: List[Tuple[int, str]],
        target_layer_set: Optional[Set[str]],
        target_type_set: Optional[Set[str]],
        expand_inserts: bool,
        insert_expander: Optional[InsertExpander]
    ) -> List[ParsedEntity]:
        """
        處理單一實體（支援 INSERT 展開）
        
        Returns:
            展開後的實體列表（一般實體只有一個，INSERT 可能有多個）
        """
        # INSERT 特殊處理
        if entity_type == 'INSERT' and expand_inserts and insert_expander:
            # 快速檢查圖層
            layer = None
            for code, value in pairs:
                if code == 8:
                    layer = value
                    break
            
            if target_layer_set and layer and layer not in target_layer_set:
                return []
            
            # 解析 INSERT 資料
            insert_parser = InsertParser()
            insert_data = insert_parser.parse_insert_data(pairs)
            if not insert_data:
                return []
            
            # 展開
            expanded = insert_expander.expand(insert_data)
            
            # 過濾圖層
            if target_layer_set:
                expanded = [e for e in expanded if e.layer in target_layer_set]
            
            return expanded
        
        # 一般實體
        entity = self._parse_single_entity(
            entity_type, pairs, target_layer_set, target_type_set
        )
        return [entity] if entity else []
    
    def _parse_single_entity(
        self,
        entity_type: str,
        pairs: List[Tuple[int, str]],
        target_layer_set: Optional[Set[str]],
        target_type_set: Optional[Set[str]]
    ) -> Optional[ParsedEntity]:
        """
        解析單一實體
        
        Args:
            entity_type: 實體類型
            pairs: 組碼-值對
            target_layer_set: 目標圖層集合
            target_type_set: 目標類型集合
            
        Returns:
            ParsedEntity 或 None
        """
        # 檢查是否為支援的類型
        if target_type_set and entity_type not in target_type_set:
            return None
        
        # 快速檢查圖層（組碼 8）
        if target_layer_set:
            layer = None
            for code, value in pairs:
                if code == 8:
                    layer = value
                    break
            if layer and layer not in target_layer_set:
                return None
        
        # 取得對應的解析器
        parser = self.ENTITY_PARSERS.get(entity_type)
        if not parser:
            return None
        
        # 解析
        try:
            return parser.parse(pairs)
        except Exception as e:
            print(f"  [!] 解析 {entity_type} 失敗: {e}")
            return None
    
    def print_summary(self):
        """輸出檔案摘要"""
        file_size_mb = os.path.getsize(self.filepath) / (1024 * 1024)
        
        print(f"\n=== DXF 流式解析器摘要 ===")
        print(f"檔案: {os.path.basename(self.filepath)}")
        print(f"大小: {file_size_mb:.1f} MB")
        print(f"編碼: {self.encoding}")
        
        # 區段資訊
        sections = self.get_sections()
        print(f"\n區段:")
        for name, info in sections.items():
            print(f"  {name}: {info.byte_size / 1024:.1f} KB")
        
        # 圖層資訊
        layers = self.get_layers()
        print(f"\n圖層: {len(layers)} 個")
        for i, (name, info) in enumerate(list(layers.items())[:5]):
            print(f"  {name}: color={info.get('color', 'N/A')}")
        if len(layers) > 5:
            print(f"  ... 還有 {len(layers) - 5} 個圖層")
