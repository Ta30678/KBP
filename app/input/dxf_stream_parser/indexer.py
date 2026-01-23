"""
DXF 實體索引器

負責將 DXF 檔案中的實體和圖塊定義掃描並存入資料庫，
供後續多進程 Worker 平行處理使用。
"""
import json
import time
import sqlite3
from typing import List, Tuple, Dict, Any, Optional
from .stream_reader import DXFStreamReader

class DXFEntityIndexer:
    """
    DXF 實體索引器
    
    掃描 DXF 檔案，將實體原始資料存入資料庫。
    """
    
    def __init__(self, filepath: str, project_id: int, db_path: str):
        self.filepath = filepath
        self.project_id = project_id
        self.db_path = db_path
        self.reader = DXFStreamReader(filepath)
        
    def index(self, force: bool = False) -> bool:
        """
        執行索引
        
        Args:
            force: 是否強制重新索引 (會刪除舊資料)
            
        Returns:
            bool: 是否成功
        """
        print(f"[Indexer] 開始為專案 {self.project_id} 建立索引...")
        start_time = time.time()
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 檢查是否已索引
        if not force:
            cursor.execute("SELECT count(*) FROM dxf_raw_entities WHERE project_id = ?", (self.project_id,))
            count = cursor.fetchone()[0]
            if count > 0:
                print(f"[Indexer] 專案 {self.project_id} 已有 {count} 筆實體資料，跳過索引")
                conn.close()
                return True
        
        # 清除舊資料
        cursor.execute("DELETE FROM dxf_raw_entities WHERE project_id = ?", (self.project_id,))
        cursor.execute("DELETE FROM dxf_blocks WHERE project_id = ?", (self.project_id,))
        conn.commit()
        
        try:
            # 單次掃描同時處理 BLOCKS 和 ENTITIES
            self._scan_dxf(cursor)
            
            conn.commit()
            elapsed = time.time() - start_time
            print(f"[Indexer] 索引完成，耗時 {elapsed:.2f} 秒")
            return True
            
        except Exception as e:
            print(f"[Indexer] 索引失敗: {e}")
            import traceback
            traceback.print_exc()
            conn.rollback()
            return False
        finally:
            conn.close()

    def _scan_dxf(self, cursor: sqlite3.Cursor):
        """掃描 DXF 並同時建立 blocks 和 entities 索引"""
        print("[Indexer] 正在掃描檔案...")
        
        # 狀態機變數
        section_type = None # 'BLOCKS', 'ENTITIES', or None
        
        # Block 相關
        in_block = False
        current_block_name = ""
        current_block_base = [0.0, 0.0, 0.0]
        current_block_entities = [] 
        batch_blocks = []
        
        # Entity 相關
        in_entity_content = False # 是否在實體內容中 (BLOCK 或 ENTITIES 區段內的實體)
        current_entity_type = ""
        current_entity_layer = "0"
        current_entity_pairs = []
        batch_entities = []
        
        BATCH_SIZE = 500
        
        encoding = self.reader.detect_encoding()
        
        for pair in self.reader.iter_pairs(encoding=encoding):
            code = pair.code
            value = pair.value
            
            # 檢查區段開始
            if code == 0 and value == 'SECTION':
                section_type = None # 重置
                continue
                
            if code == 2 and not section_type:
                if value.upper() == 'BLOCKS':
                    section_type = 'BLOCKS'
                    continue
                elif value.upper() == 'ENTITIES':
                    section_type = 'ENTITIES'
                    continue
            
            # 檢查區段結束
            if code == 0 and value == 'ENDSEC':
                # 如果是 ENTITIES 區段結束，儲存最後一個實體
                if section_type == 'ENTITIES' and in_entity_content and current_entity_type:
                    self._add_entity_batch(batch_entities, current_entity_type, current_entity_layer, current_entity_pairs)
                    in_entity_content = False
                    current_entity_type = ""
                    current_entity_pairs = []
                
                section_type = None
                continue
            
            # --- BLOCKS 區段處理 ---
            if section_type == 'BLOCKS':
                # BLOCK 定義開始
                if code == 0 and value == 'BLOCK':
                    # 儲存上一個 Block 的最後一個實體
                    if in_block and current_entity_type:
                        current_block_entities.append((current_entity_type, current_entity_pairs))
                    
                    # 初始化新 Block
                    current_block_name = ""
                    current_block_base = [0.0, 0.0, 0.0]
                    current_block_entities = []
                    current_entity_type = ""
                    current_entity_pairs = []
                    in_block = True
                    in_entity_content = False
                    continue
                
                # BLOCK 定義結束
                if code == 0 and value == 'ENDBLK':
                    if in_block and current_block_name and not current_block_name.startswith("*"):
                        # 儲存最後一個實體
                        if current_entity_type:
                            current_block_entities.append((current_entity_type, current_entity_pairs))
                        
                        # 加入批次
                        batch_blocks.append((
                            self.project_id,
                            current_block_name,
                            json.dumps(current_block_base),
                            json.dumps(current_block_entities)
                        ))
                    
                    in_block = False
                    in_entity_content = False
                    current_entity_type = ""
                    current_entity_pairs = []
                    continue
                
                # Block 內的實體或 Block 屬性
                if in_block:
                    if code == 0: # 新實體開始
                        if current_entity_type:
                            current_block_entities.append((current_entity_type, current_entity_pairs))
                        
                        current_entity_type = value.upper()
                        current_entity_pairs = []
                        in_entity_content = True
                    elif in_entity_content:
                        current_entity_pairs.append((code, value))
                    else:
                        # Block 標頭屬性
                        if code == 2:
                            current_block_name = value.upper()
                        elif code == 10:
                            try:
                                current_block_base[0] = float(value)
                            except:
                                pass
                        elif code == 20:
                            try:
                                current_block_base[1] = float(value)
                            except:
                                pass
                        elif code == 30:
                            try:
                                current_block_base[2] = float(value)
                            except:
                                pass

            # --- ENTITIES 區段處理 ---
            elif section_type == 'ENTITIES':
                if code == 0: # 新實體開始
                    if in_entity_content and current_entity_type:
                         self._add_entity_batch(batch_entities, current_entity_type, current_entity_layer, current_entity_pairs)
                    
                    current_entity_type = value.upper()
                    current_entity_layer = "0"
                    current_entity_pairs = []
                    in_entity_content = True
                elif in_entity_content:
                    current_entity_pairs.append((code, value))
                    if code == 8:
                        current_entity_layer = value.upper()
            
            # --- 批次寫入檢查 ---
            if len(batch_blocks) >= BATCH_SIZE:
                cursor.executemany(
                    "INSERT OR REPLACE INTO dxf_blocks (project_id, name, base_point_json, data_json) VALUES (?, ?, ?, ?)",
                    batch_blocks
                )
                batch_blocks = []
                
            if len(batch_entities) >= BATCH_SIZE:
                cursor.executemany(
                    "INSERT INTO dxf_raw_entities (project_id, layer, type, data_json) VALUES (?, ?, ?, ?)",
                    batch_entities
                )
                batch_entities = []

        # 寫入剩餘資料
        if batch_blocks:
            cursor.executemany(
                "INSERT OR REPLACE INTO dxf_blocks (project_id, name, base_point_json, data_json) VALUES (?, ?, ?, ?)",
                batch_blocks
            )
        if batch_entities:
            cursor.executemany(
                "INSERT INTO dxf_raw_entities (project_id, layer, type, data_json) VALUES (?, ?, ?, ?)",
                batch_entities
            )
            
    def _add_entity_batch(self, batch, etype, layer, pairs):
        """加入實體到批次列表"""
        batch.append((
            self.project_id,
            layer,
            etype,
            json.dumps(pairs)
        ))
