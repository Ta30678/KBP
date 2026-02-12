"""
測試 DXF 解析修復 - 驗證 INSERT 遞歸展開是否正常運作
"""
import sys
import os

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from app.input.dxf_parser import DXFParser
import time

def test_dxf_parsing(filepath):
    """測試 DXF 解析"""
    print(f"\n{'='*60}")
    print(f"測試 DXF 解析: {filepath}")
    print(f"{'='*60}\n")
    
    if not os.path.exists(filepath):
        print(f"[ERROR] 檔案不存在: {filepath}")
        return
    
    file_size_mb = os.path.getsize(filepath) / 1024 / 1024
    print(f"檔案大小: {file_size_mb:.1f} MB")
    
    parser = DXFParser(filepath)
    
    # 載入
    print("\n>> 載入 DXF...")
    start = time.time()
    if not parser.load():
        print("[ERROR] 載入失敗")
        return
    print(f"   載入完成: {time.time() - start:.2f} 秒")
    
    # 提取圖層
    print("\n>> 提取圖層...")
    start = time.time()
    layers = parser.extract_layers()
    print(f"   找到 {len(layers)} 個圖層 ({time.time() - start:.2f} 秒)")
    
    # 提取所有圖層的線段（不過濾）
    print("\n>> 提取所有線段 (包含 INSERT 展開)...")
    start = time.time()
    
    # 使用 specific_layers 指定所有圖層
    all_layer_names = list(layers.keys())
    segments = parser.extract_wall_entities(wall_layer_prefix=None, specific_layers=all_layer_names)
    
    elapsed = time.time() - start
    print(f"\n✅ 提取完成:")
    print(f"   總線段數: {len(segments):,} 條")
    print(f"   耗時: {elapsed:.2f} 秒")
    
    # 按圖層統計
    from collections import Counter
    layer_counts = Counter(seg.layer for seg in segments)
    
    print(f"\n📊 圖層線段統計 (前 15):")
    for layer, count in layer_counts.most_common(15):
        print(f"   {layer}: {count:,} 條")
    
    # 按類型統計
    type_counts = Counter(seg.entity_type for seg in segments)
    print(f"\n📊 實體類型統計:")
    for etype, count in type_counts.most_common():
        print(f"   {etype}: {count:,} 條")

if __name__ == "__main__":
    default_path = r"C:\Users\User\Desktop\KBJ-main\TEST2.dxf"
    
    if len(sys.argv) > 1:
        filepath = sys.argv[1]
    else:
        filepath = default_path
    
    test_dxf_parsing(filepath)
