"""
BLOCKS 區段解析器

解析 DXF BLOCKS 區段，建立圖塊定義的映射。

BLOCKS 區段結構：
```
  0
SECTION
  2
BLOCKS
  0
BLOCK
  8
0
  2
<block_name>
 10
<base_x>
 20
<base_y>
 70
<flags>
  0
LINE          <- 圖塊內的實體
...
  0
ENDBLK
  0
BLOCK
...
  0
ENDSEC
```
"""
import os
import re
import time
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field


@dataclass
class BlockDefinition:
    """圖塊定義"""
    name: str
    base_point: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    layer: str = "0"
    flags: int = 0
    entities_data: List[Tuple[str, List[Tuple[int, str]]]] = field(default_factory=list)
    # entities_data: [(entity_type, [(code, value), ...]), ...]
    
    @property
    def entity_count(self) -> int:
        return len(self.entities_data)


class BlockResolver:
    """
    BLOCKS 區段解析器
    
    解析 BLOCKS 區段，建立圖塊名稱 -> BlockDefinition 的映射。
    用於 INSERT 實體展開。
    
    使用範例:
        resolver = BlockResolver("file.dxf")
        resolver.parse()
        
        block = resolver.get_block("SOME_BLOCK")
        if block:
            print(f"圖塊 {block.name} 有 {block.entity_count} 個實體")
    """
    
    def __init__(self, filepath: Optional[str] = None, encoding: str = 'utf-8'):
        """
        初始化
        
        Args:
            filepath: DXF 檔案路徑 (若是從資料庫載入可為 None)
            encoding: 檔案編碼
        """
        self.filepath = filepath
        self.encoding = encoding
        self.blocks: Dict[str, BlockDefinition] = {}
        self._parsed = False

    def parse(self) -> Dict[str, BlockDefinition]:
        """
        解析 BLOCKS 區段
        
        Returns:
            圖塊名稱 -> BlockDefinition 映射
        """
        if self._parsed:
            return self.blocks
            
        if not self.filepath:
            print("[BlockResolver] 未指定檔案路徑，無法解析")
            return {}
        
        print(f"\n>> 解析 BLOCKS 區段...")
        start_time = time.time()
        
        self.blocks = {}
        
        # 狀態機
        in_blocks = False
        in_block = False
        in_entity = False
        
        current_block: Optional[BlockDefinition] = None
        current_entity_type: Optional[str] = None
        current_entity_pairs: List[Tuple[int, str]] = []
        
        with open(self.filepath, 'r', encoding=self.encoding, errors='replace') as f:
            while True:
                # 讀取組碼
                code_line = f.readline()
                if not code_line:
                    break
                
                value_line = f.readline()
                if not value_line:
                    break
                
                try:
                    code = int(code_line.strip())
                except ValueError:
                    continue
                
                value = value_line.strip()
                
                # 進入 BLOCKS 區段
                if code == 2 and value.upper() == 'BLOCKS':
                    in_blocks = True
                    continue
                
                # 離開 BLOCKS 區段
                if in_blocks and code == 0 and value == 'ENDSEC':
                    break
                
                if not in_blocks:
                    continue
                
                # BLOCK 開始
                if code == 0 and value == 'BLOCK':
                    # 儲存前一個圖塊的最後一個實體
                    if current_block and current_entity_type and current_entity_pairs:
                        current_block.entities_data.append(
                            (current_entity_type, current_entity_pairs)
                        )
                    
                    current_block = BlockDefinition(name="")
                    current_entity_type = None
                    current_entity_pairs = []
                    in_block = True
                    in_entity = False
                    continue
                
                # BLOCK 結束
                if code == 0 and value == 'ENDBLK':
                    if current_block and current_block.name:
                        # 儲存最後一個實體
                        if current_entity_type and current_entity_pairs:
                            current_block.entities_data.append(
                                (current_entity_type, current_entity_pairs)
                            )
                        self.blocks[current_block.name] = current_block
                    
                    current_block = None
                    current_entity_type = None
                    current_entity_pairs = []
                    in_block = False
                    in_entity = False
                    continue
                
                if not in_block or not current_block:
                    continue
                
                # 圖塊內的實體開始
                if code == 0:
                    # 儲存前一個實體
                    if current_entity_type and current_entity_pairs:
                        current_block.entities_data.append(
                            (current_entity_type, current_entity_pairs)
                        )
                    
                    current_entity_type = value.upper()
                    current_entity_pairs = []
                    in_entity = True
                    continue
                
                # 收集屬性
                if in_entity:
                    current_entity_pairs.append((code, value))
                else:
                    # BLOCK 本身的屬性
                    if code == 2:
                        current_block.name = value
                    elif code == 8:
                        current_block.layer = value
                    elif code == 10:
                        try:
                            base = list(current_block.base_point)
                            base[0] = float(value)
                            current_block.base_point = tuple(base)
                        except ValueError:
                            pass
                    elif code == 20:
                        try:
                            base = list(current_block.base_point)
                            base[1] = float(value)
                            current_block.base_point = tuple(base)
                        except ValueError:
                            pass
                    elif code == 30:
                        try:
                            base = list(current_block.base_point)
                            base[2] = float(value)
                            current_block.base_point = tuple(base)
                        except ValueError:
                            pass
                    elif code == 70:
                        try:
                            current_block.flags = int(value)
                        except ValueError:
                            pass
        
        elapsed = time.time() - start_time
        
        # 統計
        total_entities = sum(b.entity_count for b in self.blocks.values())
        print(f"[OK] 找到 {len(self.blocks)} 個圖塊定義，共 {total_entities} 個實體 ({elapsed:.2f} 秒)")
        
        # 輸出前 5 個圖塊
        for i, (name, block) in enumerate(list(self.blocks.items())[:5]):
            print(f"   圖塊 '{name}': {block.entity_count} 個實體")
        if len(self.blocks) > 5:
            print(f"   ... 還有 {len(self.blocks) - 5} 個圖塊")
        
        self._parsed = True
        return self.blocks
    
    def get_block(self, name: str) -> Optional[BlockDefinition]:
        """
        取得圖塊定義
        
        Args:
            name: 圖塊名稱
            
        Returns:
            BlockDefinition 或 None
        """
        if not self._parsed and self.filepath:
            self.parse()
        return self.blocks.get(name)
    
    def get_block_names(self) -> List[str]:
        """取得所有圖塊名稱"""
        if not self._parsed and self.filepath:
            self.parse()
        return list(self.blocks.keys())

    def load_from_db(self, project_id: int, db_path: str) -> None:
        """從資料庫載入圖塊定義"""
        import json
        import sqlite3
        
        self.blocks = {}
        
        try:
            conn = sqlite3.connect(db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            
            cursor.execute("SELECT name, base_point_json, data_json FROM dxf_blocks WHERE project_id = ?", (project_id,))
            
            rows = cursor.fetchall()
            for row in rows:
                name = row['name']
                try:
                    base_point = tuple(json.loads(row['base_point_json']))
                    entities_data = json.loads(row['data_json'])
                    
                    parsed_entities = []
                    for etype, pairs in entities_data:
                        parsed_pairs = [(p[0], p[1]) for p in pairs]
                        parsed_entities.append((etype, parsed_pairs))
                    
                    self.blocks[name] = BlockDefinition(
                        name=name,
                        base_point=base_point,
                        entities_data=parsed_entities
                    )
                except Exception as e:
                    print(f"[BlockResolver] 載入圖塊 {name} 失敗: {e}")
                    continue
                
            self._parsed = True
            print(f"[BlockResolver] 從資料庫載入 {len(self.blocks)} 個圖塊定義")
            
        except Exception as e:
            print(f"[BlockResolver] 資料庫載入失敗: {e}")
            import traceback
            traceback.print_exc()
        finally:
            if 'conn' in locals():
                conn.close()
