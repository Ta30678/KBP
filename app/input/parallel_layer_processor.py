"""
平行圖層處理器
使用多執行緒平行處理 DXF 圖層，提升效能
"""
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Tuple, Any, Set, Optional
from dataclasses import dataclass
from collections import defaultdict


@dataclass
class EntityData:
    """實體資料（可序列化的輕量版本）"""
    entity: Any  # ezdxf 實體物件
    layer: str
    dxftype: str


class LayerIndex:
    """
    圖層索引：將實體按圖層分組，避免重複遍歷
    
    建立索引後，可以快速取得特定圖層的所有實體，
    不需要再次遍歷整個 modelspace。
    """
    
    def __init__(self):
        self._index: Dict[str, List[Any]] = defaultdict(list)
        self._insert_index: List[Any] = []  # INSERT 實體單獨索引（需特別處理）
        self._total_entities = 0
        self._build_time = 0.0
        self._lock = threading.Lock()
    
    def build(self, msp, target_layers: Optional[Set[str]] = None) -> 'LayerIndex':
        """
        建立圖層索引
        
        Args:
            msp: ezdxf modelspace 物件
            target_layers: 目標圖層集合（如果為 None，則索引所有圖層）
            
        Returns:
            self（支援鏈式調用）
        """
        start_time = time.time()
        
        # 支援的實體類型
        supported_types = {"LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", 
                          "SPLINE", "ELLIPSE", "HATCH", "INSERT"}
        
        entity_count = 0
        insert_count = 0
        
        for entity in msp:
            dxftype = entity.dxftype()
            
            if dxftype not in supported_types:
                continue
            
            entity_count += 1
            layer = entity.dxf.layer
            
            # INSERT 需要特別處理（可能包含多個圖層的實體）
            if dxftype == "INSERT":
                self._insert_index.append(entity)
                insert_count += 1
                continue
            
            # 如果指定了目標圖層，只索引這些圖層
            if target_layers is not None and layer not in target_layers:
                continue
            
            self._index[layer].append(entity)
        
        self._total_entities = entity_count
        self._build_time = time.time() - start_time
        
        print(f"[LayerIndex] 索引建立完成:")
        print(f"  總實體數: {entity_count:,}")
        print(f"  索引圖層: {len(self._index)}")
        print(f"  INSERT 數: {insert_count}")
        print(f"  耗時: {self._build_time:.2f} 秒")
        
        return self
    
    def get_entities(self, layer: str) -> List[Any]:
        """取得指定圖層的所有實體"""
        return self._index.get(layer, [])
    
    def get_inserts(self) -> List[Any]:
        """取得所有 INSERT 實體"""
        return self._insert_index
    
    def get_indexed_layers(self) -> List[str]:
        """取得已索引的圖層列表"""
        return list(self._index.keys())
    
    @property
    def total_entities(self) -> int:
        return self._total_entities
    
    @property
    def build_time(self) -> float:
        return self._build_time


class ParallelLayerProcessor:
    """
    平行圖層處理器
    
    使用 ThreadPoolExecutor 平行處理多個圖層，
    每個圖層由獨立的 worker 處理。
    """
    
    def __init__(self, parser, max_workers: int = None):
        """
        初始化處理器
        
        Args:
            parser: DXFParser 實例
            max_workers: 最大 worker 數量（預設為 CPU 核心數）
        """
        import os
        self.parser = parser
        self.max_workers = max_workers or min(os.cpu_count() or 4, 8)
        self._layer_index: Optional[LayerIndex] = None
        self._results_lock = threading.Lock()
    
    def build_index(self, target_layers: Optional[List[str]] = None) -> LayerIndex:
        """
        建立圖層索引
        
        Args:
            target_layers: 目標圖層列表
            
        Returns:
            LayerIndex 物件
        """
        if not self.parser.doc:
            raise ValueError("DXF 文檔未載入")
        
        msp = self.parser.doc.modelspace()
        target_set = set(target_layers) if target_layers else None
        
        self._layer_index = LayerIndex().build(msp, target_set)
        return self._layer_index
    
    def process_layers_parallel(self, layers: List[str], 
                                 progress_callback=None) -> List[Any]:
        """
        平行處理多個圖層
        
        Args:
            layers: 要處理的圖層列表
            progress_callback: 進度回調函數
            
        Returns:
            所有提取的線段列表
        """
        if not self._layer_index:
            print("[ParallelLayerProcessor] 索引不存在，先建立索引...")
            self.build_index(layers)
        
        start_time = time.time()
        all_segments = []
        completed_layers = 0
        total_layers = len(layers)
        
        print(f"\n[ParallelLayerProcessor] 開始平行處理 {total_layers} 個圖層...")
        print(f"  使用 {self.max_workers} 個 worker")
        
        # 使用 ThreadPoolExecutor 平行處理
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # 提交所有圖層處理任務
            future_to_layer = {}
            for layer in layers:
                entities = self._layer_index.get_entities(layer)
                future = executor.submit(
                    self._process_layer_worker,
                    layer,
                    entities
                )
                future_to_layer[future] = layer
            
            # 收集結果
            for future in as_completed(future_to_layer):
                layer = future_to_layer[future]
                try:
                    segments = future.result()
                    with self._results_lock:
                        all_segments.extend(segments)
                        completed_layers += 1
                    
                    if progress_callback:
                        progress_callback(completed_layers, total_layers, 
                                        f"已完成: {layer} ({len(segments)} 條)")
                    
                    print(f"  ✓ {layer}: {len(segments):,} 條線段")
                    
                except Exception as e:
                    print(f"  ✗ {layer}: 處理失敗 - {e}")
        
        # 處理 INSERT 實體
        insert_segments = self._process_inserts_for_layers(layers)
        all_segments.extend(insert_segments)
        
        elapsed = time.time() - start_time
        print(f"\n[ParallelLayerProcessor] 完成!")
        print(f"  處理圖層: {total_layers} 個")
        print(f"  提取線段: {len(all_segments):,} 條")
        print(f"  INSERT 線段: {len(insert_segments):,} 條")
        print(f"  總耗時: {elapsed:.2f} 秒")
        
        return all_segments
    
    def _process_layer_worker(self, layer: str, entities: List[Any]) -> List[Any]:
        """
        單一圖層處理 worker
        
        Args:
            layer: 圖層名稱
            entities: 該圖層的所有實體
            
        Returns:
            提取的線段列表
        """
        segments = []
        
        for entity in entities:
            try:
                dxftype = entity.dxftype()
                
                # 提取頂點
                vertices = self.parser._get_entity_vertices(entity)
                if len(vertices) < 2:
                    continue
                
                # 四捨五入座標
                rounded_vertices = self.parser._round_vertices(vertices)
                
                # 判斷是否為多線段
                is_polyline = dxftype in ["LWPOLYLINE", "POLYLINE"] and len(rounded_vertices) > 2
                
                if is_polyline:
                    # 分解多線段
                    parent_id = self.parser._generate_id()
                    for i in range(len(rounded_vertices) - 1):
                        p1 = rounded_vertices[i]
                        p2 = rounded_vertices[i + 1]
                        seg_length = self.parser._round_value(
                            self.parser._calculate_length(p1, p2)
                        )
                        
                        if seg_length < 0.1:
                            continue
                        
                        from app.input.dxf_parser import WallSegment
                        segment = WallSegment(
                            id=f"{parent_id}_{i}",
                            layer=layer,
                            entity_type="LINE",
                            start_point=p1,
                            end_point=p2,
                            length=seg_length,
                            vertices=None,
                            parent_entity_id=parent_id,
                            line_index=i
                        )
                        segments.append(segment)
                else:
                    # 單線段
                    from app.input.dxf_parser import WallSegment
                    segment = WallSegment(
                        id=self.parser._generate_id(),
                        layer=layer,
                        entity_type=dxftype,
                        start_point=rounded_vertices[0],
                        end_point=rounded_vertices[-1],
                        length=self.parser._round_value(
                            self.parser._calculate_polyline_length(vertices)
                        ),
                        vertices=rounded_vertices if len(rounded_vertices) > 2 else None
                    )
                    segments.append(segment)
                    
            except Exception as e:
                # 跳過無法處理的實體
                continue
        
        return segments
    
    def _process_inserts_for_layers(self, target_layers: List[str]) -> List[Any]:
        """
        處理 INSERT 實體中屬於目標圖層的內容
        
        Args:
            target_layers: 目標圖層列表
            
        Returns:
            從 INSERT 中提取的線段列表
        """
        if not self._layer_index:
            return []
        
        inserts = self._layer_index.get_inserts()
        if not inserts:
            return []
        
        print(f"\n[ParallelLayerProcessor] 處理 {len(inserts)} 個 INSERT 實體...")
        
        segments = []
        target_set = set(target_layers)
        
        # 保存原始的 segments 列表
        original_segments = self.parser.segments
        self.parser.segments = []
        
        try:
            for insert in inserts:
                # 使用現有的 INSERT 處理邏輯
                self.parser._process_insert_entity(
                    insert, 
                    wall_layer_prefix=None, 
                    specific_layers=target_layers
                )
            
            segments = self.parser.segments
        finally:
            # 恢復原始 segments 列表
            self.parser.segments = original_segments
        
        print(f"  從 INSERT 提取: {len(segments):,} 條線段")
        return segments
