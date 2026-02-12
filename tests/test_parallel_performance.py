"""
測試平行圖層處理效能
比較順序處理 vs 平行處理的耗時
"""
import sys
import os
import time

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from app.input.dxf_parser import DXFParser
from app.input.parallel_layer_processor import ParallelLayerProcessor

def test_performance(filepath, test_layers):
    """比較順序處理 vs 平行處理的效能"""
    print(f"\n{'='*60}")
    print(f"效能測試: {os.path.basename(filepath)}")
    print(f"測試圖層數: {len(test_layers)}")
    print(f"{'='*60}")
    
    if not os.path.exists(filepath):
        print(f"[ERROR] 檔案不存在: {filepath}")
        return
    
    # 載入 DXF
    print("\n>> 載入 DXF...")
    parser = DXFParser(filepath)
    start = time.time()
    if not parser.load():
        print("[ERROR] 載入失敗")
        return
    load_time = time.time() - start
    print(f"   載入完成: {load_time:.2f} 秒")
    
    # 方法 1: 順序處理
    print("\n" + "="*40)
    print("方法 1: 順序處理")
    print("="*40)
    
    parser1 = DXFParser(filepath)
    parser1.load()  # 使用快取
    
    start = time.time()
    segments1 = parser1.extract_wall_entities(
        wall_layer_prefix=None, 
        specific_layers=test_layers
    )
    sequential_time = time.time() - start
    
    print(f"\n結果: {len(segments1):,} 條線段")
    print(f"耗時: {sequential_time:.2f} 秒")
    
    # 方法 2: 平行處理
    print("\n" + "="*40)
    print("方法 2: 平行處理")
    print("="*40)
    
    parser2 = DXFParser(filepath)
    parser2.load()  # 使用快取
    
    start = time.time()
    processor = ParallelLayerProcessor(parser2)
    processor.build_index(test_layers)
    segments2 = processor.process_layers_parallel(test_layers)
    parallel_time = time.time() - start
    
    print(f"\n結果: {len(segments2):,} 條線段")
    print(f"耗時: {parallel_time:.2f} 秒")
    
    # 比較結果
    print("\n" + "="*60)
    print("效能比較")
    print("="*60)
    print(f"順序處理: {sequential_time:.2f} 秒, {len(segments1):,} 條線段")
    print(f"平行處理: {parallel_time:.2f} 秒, {len(segments2):,} 條線段")
    
    if sequential_time > 0:
        speedup = sequential_time / parallel_time
        print(f"\n加速比: {speedup:.2f}x ({(1-parallel_time/sequential_time)*100:.1f}% 更快)")
    
    if len(segments1) != len(segments2):
        print(f"\n⚠️ 警告: 線段數不一致！ (差異: {abs(len(segments1)-len(segments2))})")
    else:
        print(f"\n✅ 線段數一致")

if __name__ == "__main__":
    # 使用 TEST2.dxf 測試
    default_path = r"C:\Users\User\Desktop\KBJ-main\TEST2.dxf"
    
    # 選擇一些測試圖層
    test_layers = [
        "WALL2", "WALL3", "WALL4", "WALL5", "WALL6", 
        "WALL7", "WALL8", "WALL9", "RC牆", "內牆"
    ]
    
    if len(sys.argv) > 1:
        filepath = sys.argv[1]
    else:
        filepath = default_path
    
    test_performance(filepath, test_layers)
