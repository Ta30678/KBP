
import time
import os
import sys
import shutil

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from app.input.dxf_parser import DXFParser
from app.input.multiprocess_processor import MultiprocessLayerCoordinator
from app.data.database import DatabaseManager
from app.input.dxf_stream_parser.indexer import DXFEntityIndexer

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_multiprocess.db")

def setup_db():
    if os.path.exists(DB_PATH):
        try:
            os.remove(DB_PATH)
        except:
            pass
    return DatabaseManager(DB_PATH)

def test_multiprocess(filepath, test_layers):
    print(f"\n{'='*60}")
    print(f"多進程效能測試: {os.path.basename(filepath)}")
    print(f"測試圖層數: {len(test_layers)}")
    print(f"{'='*60}")

    if not os.path.exists(filepath):
        print(f"[ERROR] 檔案不存在: {filepath}")
        return

    # --- Setup DB & Project ---
    print("\n[Setup] 建立資料庫與索引...")
    db = setup_db()
    
    # 建立專案
    project_id = db.create_project("Test Project", filepath)
    
    # 建立索引
    t_idx_start = time.time()
    indexer = DXFEntityIndexer(filepath, project_id, DB_PATH)
    indexer.index()
    t_idx = time.time() - t_idx_start
    print(f"索引耗時: {t_idx:.2f} 秒")

    # --- Baseline: Sequential ---
    print("\n[測試 1] 單進程 (Sequential)...")
    parser = DXFParser(filepath)
    t_start = time.time()
    if not parser.load(use_cache=True): # Use cache for fair baseline load
        return
    
    seq_segments = parser.extract_wall_entities(
        wall_layer_prefix=None,
        specific_layers=test_layers
    )
    t_seq = time.time() - t_start
    print(f"單進程耗時: {t_seq:.2f} 秒, 線段數: {len(seq_segments)}")

    # --- Multiprocess ---
    print("\n[測試 2] 多進程 (Multiprocess)...")
    
    coordinator = MultiprocessLayerCoordinator(max_workers=4)
    
    t_start = time.time()
    # Now passing project_id and db_path
    mp_segments = coordinator.process_layers_concurrently(project_id, filepath, test_layers, db_path=DB_PATH)
    t_mp = time.time() - t_start
    
    print(f"多進程耗時: {t_mp:.2f} 秒, 線段數: {len(mp_segments)}")

    # --- Verification ---
    print("\n" + "="*60)
    print("驗證結果")
    print("="*60)
    
    diff = abs(len(seq_segments) - len(mp_segments))
    if diff == 0:
        print("✅ 線段數量一致")
    else:
        print(f"⚠️ 線段數量不一致! 差: {diff}")
        print(f"  Seq: {len(seq_segments)}")
        print(f"  MP:  {len(mp_segments)}")
        
    if t_mp < t_seq:
        print(f"🚀 加速: {t_seq / t_mp:.2f}x")
    else:
        print(f"🐢 變慢: {t_mp / t_seq:.2f}x")
    
    # Cleanup (Optional)
    # try:
    #     os.remove(DB_PATH)
    # except:
    #     pass

if __name__ == "__main__":
    # Default file
    default_path = r"C:\Users\User\Desktop\KBJ-main\TEST2.dxf"
    
    # 測試圖層 (越多越能體現平行優勢)
    test_layers = [
        "WALL2", "WALL3", "WALL4", "WALL5", "WALL6", 
        "WALL7", "WALL8", "WALL9", "RC牆", "內牆",
        "COLUMN", "BEAM", "WINDOW", "DOOR"
    ]
    
    # 允許命令行參數覆蓋
    if len(sys.argv) > 1:
        filepath = sys.argv[1]
    else:
        filepath = default_path
        
    test_multiprocess(filepath, test_layers)
