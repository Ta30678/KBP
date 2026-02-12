"""
DXF 流式解析器測試腳本

測試新的流式解析器的功能和效能。
"""
import os
import sys
import time

# 確保可以導入 app 模組
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.input.dxf_stream_parser import DXFStreamParser


def test_stream_parser(filepath: str):
    """測試流式解析器"""
    
    print(f"\n{'='*60}")
    print(f"測試 DXF 流式解析器")
    print(f"{'='*60}")
    
    # 檢查檔案
    if not os.path.exists(filepath):
        print(f"[ERROR] 檔案不存在: {filepath}")
        return
    
    file_size_mb = os.path.getsize(filepath) / (1024 * 1024)
    print(f"\n檔案: {os.path.basename(filepath)}")
    print(f"大小: {file_size_mb:.1f} MB")
    
    # 建立解析器
    total_start = time.time()
    parser = DXFStreamParser(filepath)
    
    # 測試 1: 區段定位
    print(f"\n--- 測試 1: 區段定位 ---")
    section_start = time.time()
    sections = parser.get_sections()
    section_time = time.time() - section_start
    
    print(f"找到 {len(sections)} 個區段 ({section_time:.2f} 秒)")
    for name, info in sections.items():
        size_kb = info.byte_size / 1024
        print(f"  {name}: {size_kb:.1f} KB, {info.line_count:,} 行")
    
    # 測試 2: 圖層解析
    print(f"\n--- 測試 2: 圖層解析 ---")
    layer_start = time.time()
    layers = parser.get_layers()
    layer_time = time.time() - layer_start
    
    print(f"找到 {len(layers)} 個圖層 ({layer_time:.2f} 秒)")
    for i, (name, info) in enumerate(list(layers.items())[:10]):
        color_info = f"color={info.get('color', 'N/A')}"
        if 'truecolor' in info:
            color_info += f", truecolor={info.get('truecolor')}"
        print(f"  [{i+1}] {name}: {color_info}")
    if len(layers) > 10:
        print(f"  ... 還有 {len(layers) - 10} 個圖層")
    
    # 測試 3: 實體解析（全部）
    print(f"\n--- 測試 3: 實體解析 (全部) ---")
    entity_start = time.time()
    result = parser.parse_entities()
    entity_time = time.time() - entity_start
    
    print(f"解析了 {len(result.entities)} 個實體 ({entity_time:.2f} 秒)")
    print(f"各類型統計:")
    for etype, count in sorted(result.entity_count_by_type.items(), key=lambda x: -x[1]):
        print(f"  {etype}: {count:,}")
    
    # 測試 4: 選擇性圖層解析
    if len(layers) > 0:
        print(f"\n--- 測試 4: 選擇性圖層解析 ---")
        # 選擇前 3 個圖層
        selected_layers = list(layers.keys())[:3]
        print(f"選擇圖層: {selected_layers}")
        
        selective_start = time.time()
        selective_result = parser.parse_entities(target_layers=selected_layers)
        selective_time = time.time() - selective_start
        
        print(f"解析了 {len(selective_result.entities)} 個實體 ({selective_time:.2f} 秒)")
        for layer, count in sorted(selective_result.entity_count_by_layer.items(), key=lambda x: -x[1]):
            print(f"  {layer}: {count}")
    
    # 總計
    total_time = time.time() - total_start
    print(f"\n--- 總結 ---")
    print(f"總耗時: {total_time:.2f} 秒")
    print(f"  區段定位: {section_time:.2f} 秒")
    print(f"  圖層解析: {layer_time:.2f} 秒")
    print(f"  實體解析: {entity_time:.2f} 秒")
    
    # 效能指標
    if file_size_mb > 0:
        print(f"\n效能指標:")
        print(f"  解析速度: {file_size_mb / total_time:.1f} MB/秒")
        print(f"  實體解析速度: {len(result.entities) / entity_time:.0f} 實體/秒")
    

def compare_with_ezdxf(filepath: str):
    """與 ezdxf 比較效能"""
    print(f"\n{'='*60}")
    print(f"與 ezdxf 比較")
    print(f"{'='*60}")
    
    try:
        import ezdxf
    except ImportError:
        print("[!] ezdxf 未安裝，跳過比較")
        return
    
    file_size_mb = os.path.getsize(filepath) / (1024 * 1024)
    
    # ezdxf 測試
    print(f"\n--- ezdxf 載入 ---")
    ezdxf_start = time.time()
    try:
        doc = ezdxf.readfile(filepath)
        ezdxf_load_time = time.time() - ezdxf_start
        
        msp = doc.modelspace()
        
        # 計算實體數量
        ezdxf_count_start = time.time()
        entity_count = 0
        for entity in msp:
            entity_count += 1
        ezdxf_count_time = time.time() - ezdxf_count_start
        
        print(f"載入時間: {ezdxf_load_time:.2f} 秒")
        print(f"實體計數: {entity_count} ({ezdxf_count_time:.2f} 秒)")
        print(f"總計: {ezdxf_load_time + ezdxf_count_time:.2f} 秒")
        
    except Exception as e:
        print(f"[ERROR] ezdxf 載入失敗: {e}")
        return
    
    # 流式解析器測試
    print(f"\n--- 流式解析器 ---")
    stream_start = time.time()
    parser = DXFStreamParser(filepath)
    result = parser.parse_entities()
    stream_time = time.time() - stream_start
    
    print(f"解析時間: {stream_time:.2f} 秒")
    print(f"實體數量: {len(result.entities)}")
    
    # 比較
    ezdxf_total = ezdxf_load_time + ezdxf_count_time
    speedup = ezdxf_total / stream_time if stream_time > 0 else 0
    
    print(f"\n--- 比較結果 ---")
    print(f"ezdxf:     {ezdxf_total:.2f} 秒")
    print(f"流式解析:  {stream_time:.2f} 秒")
    print(f"加速比:    {speedup:.2f}x")


if __name__ == "__main__":
    # 預設測試檔案
    default_path = r"C:\Users\User\Desktop\KBJ-main\TEST2.dxf"
    
    if len(sys.argv) > 1:
        filepath = sys.argv[1]
    else:
        filepath = default_path
    
    if os.path.exists(filepath):
        test_stream_parser(filepath)
        compare_with_ezdxf(filepath)
    else:
        print(f"[ERROR] 找不到測試檔案: {filepath}")
        print(f"使用方式: python test_stream_parser.py <dxf_file_path>")
