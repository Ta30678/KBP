"""
效能優化測試腳本
驗證 DXF 快取和解析效能
"""
import time
import os
import sys

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from app.input.dxf_parser import DXFParser
from app.input.dxf_cache import get_cache

def test_cache_performance(dxf_file):
    """
    測試快取效能

    Args:
        dxf_file: DXF 檔案路徑
    """
    if not os.path.exists(dxf_file):
        print(f"✗ 檔案不存在: {dxf_file}")
        print(f"  請提供一個真實的 DXF 檔案進行測試")
        return

    file_size_mb = os.path.getsize(dxf_file) / (1024 * 1024)
    print("\n" + "="*60)
    print(f"測試檔案: {dxf_file}")
    print(f"檔案大小: {file_size_mb:.2f} MB")
    print("="*60)

    # 測試 1: 首次載入 (無快取)
    print("\n[測試 1] 首次載入 (無快取)...")

    # 清除快取
    cache = get_cache()
    cache.invalidate(dxf_file)

    parser1 = DXFParser(dxf_file)
    start = time.time()
    parser1.load()
    layers1 = parser1.extract_layers(use_cache=True)
    elapsed1 = time.time() - start

    print(f"✓ 完成")
    print(f"  時間: {elapsed1:.2f}s")
    print(f"  速度: {file_size_mb / elapsed1:.2f} MB/s")
    print(f"  圖層數: {len(layers1)}")

    # 測試 2: 重複載入 (有快取)
    print("\n[測試 2] 重複載入 (快取命中)...")

    parser2 = DXFParser(dxf_file)
    start = time.time()
    parser2.load()
    layers2 = parser2.extract_layers(use_cache=True)
    elapsed2 = time.time() - start

    print(f"✓ 完成")
    print(f"  時間: {elapsed2:.2f}s")
    print(f"  速度: {file_size_mb / elapsed2:.2f} MB/s" if elapsed2 > 0 else "  速度: ∞ MB/s")
    print(f"  圖層數: {len(layers2)}")

    # 測試 3: 不使用快取
    print("\n[測試 3] 不使用快取...")

    parser3 = DXFParser(dxf_file)
    start = time.time()
    parser3.load()
    layers3 = parser3.extract_layers(use_cache=False)
    elapsed3 = time.time() - start

    print(f"✓ 完成")
    print(f"  時間: {elapsed3:.2f}s")
    print(f"  速度: {file_size_mb / elapsed3:.2f} MB/s")
    print(f"  圖層數: {len(layers3)}")

    # 效能比較
    print("\n" + "="*60)
    print("效能比較")
    print("="*60)
    print(f"首次載入:   {elapsed1:.2f}s")
    print(f"快取命中:   {elapsed2:.2f}s  (提升 {elapsed1/elapsed2:.1f}x)" if elapsed2 > 0 else f"快取命中:   {elapsed2:.2f}s  (提升 ∞x)")
    print(f"不用快取:   {elapsed3:.2f}s")

    # 快取統計
    print("\n" + "="*60)
    print("快取統計")
    print("="*60)
    stats = cache.get_stats()
    print(f"快取檔案數: {stats.get('total_files', 0)}")
    print(f"快取大小:   {stats.get('total_size_mb', 0):.2f} MB")
    print(f"使用率:     {stats.get('usage_percent', 0):.1f}%")

    print("\n✓ 測試完成!\n")


def main():
    """主函數"""
    print("\n" + "="*60)
    print("DXF 效能優化測試")
    print("="*60)

    # 提示用戶
    print("\n請提供一個 DXF 檔案路徑進行測試")
    print("範例: uploads/sample.dxf")
    print("\n如果沒有測試檔案，本測試將跳過。")
    print("您可以稍後使用實際的 DXF 檔案執行此測試。\n")

    # 檢查是否有 uploads 目錄中的檔案
    test_files = []
    if os.path.exists('uploads'):
        for filename in os.listdir('uploads'):
            if filename.lower().endswith('.dxf'):
                test_files.append(os.path.join('uploads', filename))

    if test_files:
        print(f"找到 {len(test_files)} 個 DXF 檔案:")
        for i, f in enumerate(test_files, 1):
            size = os.path.getsize(f) / (1024 * 1024)
            print(f"  {i}. {f} ({size:.2f} MB)")

        # 測試第一個檔案
        test_cache_performance(test_files[0])
    else:
        print("✗ 未找到測試檔案")
        print("  請將 DXF 檔案放入 uploads/ 目錄後重新執行")
        print("\n測試腳本已準備就緒，可隨時使用實際檔案測試。")


if __name__ == "__main__":
    main()
