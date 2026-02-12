"""
DXF 分析腳本 - 分析 DXF 檔案中的實體類型和圖層
用於診斷解析不完全的問題
"""
import ezdxf
import os
import sys
from collections import Counter

def analyze_dxf(filepath):
    """分析 DXF 檔案的內容"""
    print(f"\n{'='*60}")
    print(f"分析 DXF 檔案: {filepath}")
    print(f"{'='*60}\n")
    
    # 檢查檔案
    if not os.path.exists(filepath):
        print(f"[ERROR] 檔案不存在: {filepath}")
        return
    
    file_size_mb = os.path.getsize(filepath) / 1024 / 1024
    print(f"檔案大小: {file_size_mb:.1f} MB")
    
    # 嘗試讀取
    try:
        doc = ezdxf.readfile(filepath)
        print(f"DXF 版本: {doc.dxfversion}")
    except Exception as e:
        print(f"[ERROR] 無法讀取: {e}")
        try:
            doc, auditor = ezdxf.recover.readfile(filepath)
            print(f"[使用恢復模式讀取] DXF 版本: {doc.dxfversion}")
        except Exception as e2:
            print(f"[ERROR] 恢復模式也失敗: {e2}")
            return
    
    msp = doc.modelspace()
    
    # 1. 統計實體類型
    print(f"\n📊 實體類型統計:")
    entity_types = Counter()
    entity_by_layer = {}
    
    for entity in msp:
        dxftype = entity.dxftype()
        layer = entity.dxf.layer
        entity_types[dxftype] += 1
        
        if layer not in entity_by_layer:
            entity_by_layer[layer] = Counter()
        entity_by_layer[layer][dxftype] += 1
    
    total_entities = sum(entity_types.values())
    print(f"  總實體數: {total_entities:,}")
    
    # 按數量排序
    for etype, count in entity_types.most_common(30):
        pct = count / total_entities * 100
        supported = etype in ["LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "SPLINE", "ELLIPSE", "INSERT", "HATCH"]
        status = "✅" if supported else "❌"
        print(f"  {status} {etype}: {count:,} ({pct:.1f}%)")
    
    # 2. 圖層統計
    print(f"\n📂 圖層統計 (總共 {len(entity_by_layer)} 個圖層):")
    sorted_layers = sorted(entity_by_layer.items(), key=lambda x: sum(x[1].values()), reverse=True)
    
    for i, (layer, types) in enumerate(sorted_layers[:20]):
        total = sum(types.values())
        type_summary = ", ".join(f"{t}:{c}" for t, c in types.most_common(3))
        print(f"  [{i+1}] {layer}: {total:,} 個實體 ({type_summary})")
    
    # 3. INSERT/圖塊分析
    print(f"\n🧱 圖塊 (BLOCKS) 分析:")
    block_usage = Counter()
    nested_inserts = 0
    
    for entity in msp:
        if entity.dxftype() == "INSERT":
            block_name = entity.dxf.name
            block_usage[block_name] += 1
    
    print(f"  被引用的圖塊數: {len(block_usage)}")
    print(f"  INSERT 引用總數: {sum(block_usage.values())}")
    
    # 分析圖塊內容
    insert_entity_total = 0
    for block_name, usage_count in block_usage.most_common(10):
        if block_name in doc.blocks:
            block = doc.blocks[block_name]
            block_entities = list(block)
            block_entity_types = Counter(e.dxftype() for e in block_entities)
            
            # 計算此圖塊被引用後產生的實體總數
            entity_per_insert = len(block_entities)
            total_from_block = entity_per_insert * usage_count
            insert_entity_total += total_from_block
            
            # 檢查是否有巢狀 INSERT
            nested = block_entity_types.get("INSERT", 0)
            if nested > 0:
                nested_inserts += nested * usage_count
            
            print(f"  圖塊 '{block_name}': 被引用 {usage_count} 次, 含 {entity_per_insert} 個實體")
            print(f"       -> 實際會展開為 {total_from_block:,} 個實體")
            print(f"       -> 類型: {dict(block_entity_types.most_common(5))}")
    
    print(f"\n  📌 前 10 個常用圖塊展開後約 {insert_entity_total:,} 個實體")
    if nested_inserts > 0:
        print(f"  ⚠️ 有 {nested_inserts} 個巢狀 INSERT (圖塊內含圖塊引用)")
    
    # 4. 分析未支援的類型
    unsupported = {t: c for t, c in entity_types.items() 
                   if t not in ["LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", 
                               "SPLINE", "ELLIPSE", "INSERT", "HATCH"]}
    
    if unsupported:
        print(f"\n⚠️ 未支援的實體類型:")
        for t, c in sorted(unsupported.items(), key=lambda x: -x[1]):
            print(f"  ❌ {t}: {c:,}")
        
        unsupported_total = sum(unsupported.values())
        print(f"\n  未支援實體總數: {unsupported_total:,} ({unsupported_total/total_entities*100:.1f}%)")
    
    # 5. 輸出建議
    print(f"\n📋 建議:")
    
    supported_count = sum(entity_types[t] for t in ["LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "SPLINE", "ELLIPSE"])
    insert_count = entity_types.get("INSERT", 0)
    hatch_count = entity_types.get("HATCH", 0)
    
    print(f"  直接支援的幾何實體: {supported_count:,}")
    print(f"  INSERT 引用: {insert_count:,} (需展開圖塊)")
    print(f"  HATCH 填充: {hatch_count:,}")
    
    if insert_count > 0:
        print(f"\n  💡 INSERT 處理是關鍵! 如果有大量實體在圖塊中，需確保正確展開")
        print(f"     建議使用 ezdxf.explode.explode_entity() 或 entity.virtual_entities()")
    
    if nested_inserts > 0:
        print(f"\n  💡 發現巢狀圖塊! 需要遞迴處理 INSERT")

if __name__ == "__main__":
    # 預設分析 TEST2.dxf
    default_path = r"C:\Users\User\Desktop\KBJ-main\TEST2.dxf"
    
    if len(sys.argv) > 1:
        filepath = sys.argv[1]
    else:
        filepath = default_path
    
    analyze_dxf(filepath)
