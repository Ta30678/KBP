"""
多進程 DXF 圖層處理器
使用多進程 (Multiprocessing) 平行處理 DXF 圖層，突破 Python GIL 限制
"""
import time
import os
import json
import sqlite3
import concurrent.futures
import multiprocessing
from typing import List, Dict, Any, Tuple
from app.input.dxf_parser import DXFParser, WallSegment
from app.business.precision_config import round_point, round_vertices

# 導入新的解析模組
from app.input.dxf_stream_parser.block_resolver import BlockResolver
from app.input.dxf_stream_parser.indexer import DXFEntityIndexer
from app.input.dxf_stream_parser.entity_parsers.insert import InsertExpander, InsertEntity, InsertParser
from app.input.dxf_stream_parser.entity_parsers.line import LineParser
from app.input.dxf_stream_parser.entity_parsers.lwpolyline import LWPolylineParser
from app.input.dxf_stream_parser.entity_parsers.arc import ArcParser
from app.input.dxf_stream_parser.entity_parsers.circle import CircleParser
from app.input.dxf_stream_parser.entity_parsers.spline import SplineParser
from app.input.dxf_stream_parser.entity_parsers.ellipse import EllipseParser
from app.input.dxf_stream_parser.entity_parsers.polyline import PolylineParser
from app.input.dxf_stream_parser.entity_parsers.hatch import HatchParser
import math

def worker_process_layers(project_id: int, db_path: str, layers: List[str], insunits: int = 0) -> List[WallSegment]:
    """
    Worker 函數：在獨立進程中運行
    負責從資料庫讀取原始實體數據並解析
    
    Args:
        project_id: 專案 ID
        db_path: 資料庫路徑
        layers: 該 Worker 負責處理的圖層列表
        insunits: DXF 單位設定 (預先從主進程傳入，避免重複查詢)
        
    Returns:
        提取的 WallSegment 列表 (Picklable)
    """
    pid = os.getpid()
    print(f"[Worker-{pid}] 啟動，負責 {len(layers)} 個圖層...")
    
    conn = None
    try:
        start_time = time.time()
        
        # 1. 初始化 BlockResolver (從 DB 載入)
        block_resolver = BlockResolver(filepath=None)
        block_resolver.load_from_db(project_id, db_path)
        
        # 2. 初始化 InsertExpander 和其他解析器
        expander = InsertExpander(block_resolver)
        parsers = {
            "LINE": LineParser(),
            "LWPOLYLINE": LWPolylineParser(),
            "POLYLINE": PolylineParser(),
            "ARC": ArcParser(),
            "CIRCLE": CircleParser(),
            "SPLINE": SplineParser(),
            "ELLIPSE": EllipseParser(),
            "INSERT": InsertParser(),
            "HATCH": HatchParser()
        }
        
        # 3. 連接資料庫讀取實體
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        placeholders = ','.join('?' * len(layers))
        # Logic: (layer IN (...) OR type='INSERT') AND project_id = ?
        cursor.execute(f"""
            SELECT type, data_json, layer 
            FROM dxf_raw_entities 
            WHERE project_id = ? AND (layer IN ({placeholders}) OR type = 'INSERT')
        """, [project_id] + layers)
        
        raw_entities = cursor.fetchall()
        print(f"[Worker-{pid}] 從 DB 讀取了 {len(raw_entities)} 個原始實體 (INSUNITS={insunits})")
        
        parsed_segments = []
        
        # Convert layers list to set for O(1) lookup
        target_layers = set(layers)
        
        for row in raw_entities:
            etype = row['type']
            layer = row['layer']
            try:
                # 解析 JSON 數據
                pairs_list = json.loads(row['data_json'])
                # 轉回 tuple list
                pairs = [(p[0], p[1]) for p in pairs_list]
                
                # 根據類型解析
                if etype == "INSERT":
                    # INSERT 需要特殊處理 (展開)
                    base_insert = parsers["INSERT"].parse(pairs)
                    if base_insert:
                        # 轉換為 InsertEntity 以供展開
                        insert_data = InsertEntity(
                            block_name=base_insert.raw_params['block_name'].upper(),
                            layer=base_insert.layer,
                            # 插入點也需要修約嗎？通常展開後的座標修約比較重要
                            insert_point=base_insert.raw_params['insert_point'],
                            x_scale=base_insert.raw_params['x_scale'],
                            y_scale=base_insert.raw_params['y_scale'],
                            z_scale=base_insert.raw_params['z_scale'],
                            rotation=base_insert.raw_params['rotation'],
                            color=base_insert.color
                        )
                        
                        # 展開圖塊
                        expanded_entities = expander.expand(insert_data)
                        
                        # 轉換所有展開後的實體
                        for entity in expanded_entities:
                            # 關鍵修正: 檢查展開後的實體是否在目標圖層中
                            if entity.layer not in target_layers:
                                continue

                            # 應用座標修約
                            vertices = round_vertices(entity.vertices, insunits) if entity.vertices else []
                            
                            # 具備多頂點的實體（多線段或已離散化的曲線）拆解為單線段，符合使用者「拆成兩個點單線段」要求
                            if len(vertices) > 2:
                                parent_id = f"ie_{pid}_{len(parsed_segments)}"
                                for i in range(len(vertices) - 1):
                                    p1 = vertices[i]
                                    p2 = vertices[i+1]
                                    dx = p2[0] - p1[0]
                                    dy = p2[1] - p1[1]
                                    seg_length = math.sqrt(dx*dx + dy*dy)
                                    
                                    if seg_length < 0.1: continue
                                    
                                    seg = WallSegment(
                                        id=f"{parent_id}_{i}",
                                        layer=entity.layer,
                                        entity_type="LINE", # 拆解後視為直線
                                        start_point=p1,
                                        end_point=p2,
                                        length=seg_length,
                                        vertices=None,
                                        parent_entity_id=parent_id,
                                        line_index=i
                                    )
                                    parsed_segments.append(seg)
                            elif len(vertices) == 2:
                                p1 = vertices[0]
                                p2 = vertices[1]
                                dx = p2[0] - p1[0]
                                dy = p2[1] - p1[1]
                                seg_length = math.sqrt(dx*dx + dy*dy)
                                
                                if seg_length < 0.1: continue
                                
                                seg = WallSegment(
                                    id=f"w_{pid}_{len(parsed_segments)}",
                                    layer=entity.layer,
                                    entity_type=entity.entity_type,
                                    start_point=p1,
                                    end_point=p2,
                                    length=seg_length,
                                    vertices=None
                                )
                                parsed_segments.append(seg)
                elif etype == "HATCH":
                    # HATCH 特殊處理: 分解 Loop
                    parser = parsers.get("HATCH")
                    entity = parser.parse(pairs)
                    if entity:
                        loops = entity.raw_params.get("loops", [])
                        if not loops and entity.vertices:
                            loops = [entity.vertices]
                            
                        parent_id = f"h_{pid}_{len(parsed_segments)}"
                        for i, loop in enumerate(loops):
                            if len(loop) < 2: continue
                            
                            # 應用座標修約
                            rounded_loop = round_vertices(loop, insunits)
                            
                            # 分解為線段
                            for j in range(len(rounded_loop) - 1):
                                p1 = rounded_loop[j]
                                p2 = rounded_loop[j+1]
                                dx = p2[0] - p1[0]
                                dy = p2[1] - p1[1]
                                length = math.sqrt(dx*dx + dy*dy)
                                
                                if length < 0.1: continue
                                
                                seg = WallSegment(
                                    id=f"{parent_id}_{i}_{j}",
                                    layer=layer,
                                    entity_type="LINE",
                                    start_point=p1,
                                    end_point=p2,
                                    length=length,
                                    vertices=None,
                                    parent_entity_id=parent_id,
                                    line_index=j
                                )
                                parsed_segments.append(seg)
                            # 處理只有兩點的情況? HATCH 邊界通常是多邊形
                
                else:
                    # 一般實體
                    if layer not in target_layers:
                         continue

                    parser = parsers.get(etype)
                    if parser:
                        entity = parser.parse(pairs)
                        if entity:
                            # 應用座標修約
                            vertices = round_vertices(entity.vertices, insunits) if entity.vertices else []
                            
                            # 凡是頂點數 > 2 的都拆開（多線段、圓弧、圓、雲形線等），確保前端與後端僅處理單純線段
                            if len(vertices) > 2:
                                # 分解實體
                                parent_id = f"p_{pid}_{len(parsed_segments)}"
                                for i in range(len(vertices) - 1):
                                    p1 = vertices[i]
                                    p2 = vertices[i+1]
                                    dx = p2[0] - p1[0]
                                    dy = p2[1] - p1[1]
                                    seg_length = math.sqrt(dx*dx + dy*dy)
                                    
                                    if seg_length < 0.1: continue
                                    
                                    seg = WallSegment(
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
                                    parsed_segments.append(seg)
                            elif len(vertices) == 2:
                                # 單一線段
                                p1 = vertices[0]
                                p2 = vertices[1]
                                dx = p2[0] - p1[0]
                                dy = p2[1] - p1[1]
                                seg_length = math.sqrt(dx*dx + dy*dy)
                                
                                if seg_length < 0.1: continue
                                
                                seg = WallSegment(
                                    id=f"w_{pid}_{len(parsed_segments)}",
                                    layer=layer,
                                    entity_type=etype,
                                    start_point=p1,
                                    end_point=p2,
                                    length=seg_length,
                                    vertices=None
                                )
                                parsed_segments.append(seg)
                            
            except Exception as e:
                # print(f"[Worker-{pid}] 解析實體失敗 ({etype}): {e}")
                pass
        
        elapsed = time.time() - start_time
        print(f"[Worker-{pid}] 完成，生成 {len(parsed_segments)} 條線段 ({elapsed:.2f} 秒)")
        return parsed_segments
        
    except Exception as e:
        print(f"[Worker-{pid}] 發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        return []
    finally:
        if conn:
            conn.close()

class MultiprocessLayerCoordinator:
    """多進程協調器"""
    
    def __init__(self, max_workers: int = None):
        """
        初始化協調器
        
        Args:
            max_workers: 最大 Worker 數，預設為 CPU 核心數
        """
        self.max_workers = max_workers or multiprocessing.cpu_count()
        self.max_workers = min(self.max_workers, 6) # 提高 Worker 上限，因為現在不需要重複載入 DXF
        
    def process_layers_concurrently(self, project_id: int, filepath: str, layers: List[str], db_path: str = None) -> List[WallSegment]:
        """
        平行處理圖層
        
        Args:
            project_id: 專案 ID
            filepath: DXF 檔案路徑
            layers: 所有待處理的圖層列表
            db_path: 資料庫路徑 (可選)
            
        Returns:
            合併後的所有 WallSegment 列表
        """
        if not layers:
            return []
            
        # 規範化圖層名稱
        layers = [l.upper() for l in layers]
            
        # 取得資料庫路徑
        if not db_path:
            db_path = os.path.abspath("wall_calculator.db")
        
        start_time = time.time()
        print(f"[Multiprocess] 開始平行處理 {len(layers)} 個圖層，使用 {self.max_workers} 個 Worker")
        
        # 0. 確保索引已建立
        indexer = DXFEntityIndexer(filepath, project_id, db_path)
        indexer.index()  # 檢查並建立索引 (如果是第一次)
        
        # 1. 預先查詢 INSUNITS (只查一次，避免每個 Worker 重複查詢)
        insunits = 0
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT insunits FROM projects WHERE id = ?", (project_id,))
            row = cursor.fetchone()
            if row:
                insunits = row[0] or 0
            conn.close()
            print(f"[Multiprocess] 預先取得 INSUNITS={insunits}")
        except Exception as e:
            print(f"[Multiprocess] 查詢 INSUNITS 失敗: {e}, 使用預設值 0")
        
        # 2. 任務分配 (Partitioning)
        # 將圖層列表切分為 N 份 (N = max_workers)
        chunk_size = (len(layers) + self.max_workers - 1) // self.max_workers
        layer_chunks = [layers[i:i + chunk_size] for i in range(0, len(layers), chunk_size)]
        
        # 過濾空 chunk
        layer_chunks = [chunk for chunk in layer_chunks if chunk]
        total_chunks = len(layer_chunks)
        
        print(f"[Multiprocess] 分配為 {total_chunks} 個任務區塊")
        
        all_segments = []
        
        # 3. 執行並行任務
        # 使用 spawn 啟動模式以確保相容性 (Windows)
        ctx = multiprocessing.get_context('spawn')
        with concurrent.futures.ProcessPoolExecutor(max_workers=self.max_workers, mp_context=ctx) as executor:
            # 提交任務: 傳入 project_id, db_path, chunk, insunits
            future_to_chunk = {
                executor.submit(worker_process_layers, project_id, db_path, chunk, insunits): chunk 
                for chunk in layer_chunks
            }
            
            # 收集結果
            for future in concurrent.futures.as_completed(future_to_chunk):
                chunk = future_to_chunk[future]
                try:
                    segments = future.result()
                    all_segments.extend(segments)
                    # print(f"[Multiprocess] 任務完成，收集 {len(segments)} 條線段")
                except Exception as e:
                    print(f"[Multiprocess] 任務失敗 ({chunk}): {e}")
                    import traceback
                    traceback.print_exc()
                    
        elapsed = time.time() - start_time
        print(f"[Multiprocess] 全部完成! 總耗時: {elapsed:.2f} 秒")
        print(f"               總提取線段: {len(all_segments)}")
        
        return all_segments
