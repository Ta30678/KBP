#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
完整的 API 端到端測試
測試各種路徑格式，確保系統可以正確處理
"""
import requests
import json
import sys
import io

# 設定 stdout 編碼為 UTF-8
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

# 測試用的路徑列表
test_cases = [
    {
        "name": "測試 1: 包含 U+202A 不可見字元的路徑",
        "path": "\u202AC:/Users/qazxs/OneDrive/TEST2.dxf",
        "expected": "success"
    },
    {
        "name": "測試 2: 乾淨的正斜線路徑",
        "path": "C:/Users/qazxs/OneDrive/TEST2.dxf",
        "expected": "success"
    },
    {
        "name": "測試 3: 反斜線路徑",
        "path": "C:\\Users\\qazxs\\OneDrive\\TEST2.dxf",
        "expected": "success"
    },
    {
        "name": "測試 4: 包含中文的路徑",
        "path": "C:/Users/qazxs/OneDrive/圖片/桌面/TEST2.dxf",
        "expected": "success"
    },
    {
        "name": "測試 5: 包含中文和不可見字元的路徑",
        "path": "\u202AC:\\Users\\qazxs\\OneDrive\\圖片\\桌面\\TEST2.dxf",
        "expected": "success"
    },
    {
        "name": "測試 6: 不存在的檔案",
        "path": "C:/Users/qazxs/OneDrive/NOTEXIST.dxf",
        "expected": "fail"
    }
]

print("=" * 80)
print("開始 API 端到端測試")
print("=" * 80)

success_count = 0
fail_count = 0

for i, test in enumerate(test_cases, 1):
    print(f"\n{'=' * 80}")
    print(f"{test['name']}")
    print(f"{'=' * 80}")
    
    # 安全地顯示路徑
    try:
        print(f"路徑 (repr): {repr(test['path'])}")
        # 只顯示可列印字元
        safe_path = ''.join(c if c.isprintable() else f'\\u{ord(c):04x}' for c in test['path'])
        print(f"路徑 (安全顯示): {safe_path}")
    except:
        print(f"路徑: [無法顯示]")
    
    print(f"預期結果: {test['expected']}")
    
    try:
        response = requests.post(
            "http://localhost:5000/api/parse-local",
            json={
                "filepath": test['path'],
                "project_name": f"測試專案{i}"
            },
            timeout=30
        )
        
        result = response.json()
        
        print(f"\nHTTP 狀態碼: {response.status_code}")
        print(f"API 回應成功: {result.get('success', False)}")
        
        if result.get('success'):
            print(f"✅ 解析成功!")
            print(f"   - 專案 ID: {result.get('project_id')}")
            print(f"   - 圖層數量: {len(result.get('layers', {}))}")
            print(f"   - 檔案大小: {result.get('file_size_mb', 'N/A')} MB")
            print(f"   - 解析時間: {result.get('parse_time_seconds', 'N/A')} 秒")
            
            if test['expected'] == 'success':
                print(f"✅ 測試通過 (預期成功，實際成功)")
                success_count += 1
            else:
                print(f"❌ 測試失敗 (預期失敗，實際成功)")
                fail_count += 1
        else:
            error_msg = result.get('error', '未知錯誤')
            print(f"❌ 解析失敗: {error_msg}")
            
            if test['expected'] == 'fail':
                print(f"✅ 測試通過 (預期失敗，實際失敗)")
                success_count += 1
            else:
                print(f"❌ 測試失敗 (預期成功，實際失敗)")
                fail_count += 1
                
    except requests.exceptions.RequestException as e:
        print(f"❌ 請求失敗: {e}")
        if test['expected'] == 'fail':
            success_count += 1
        else:
            fail_count += 1
    except Exception as e:
        print(f"❌ 未預期的錯誤: {e}")
        fail_count += 1

print(f"\n{'=' * 80}")
print(f"測試總結")
print(f"{'=' * 80}")
print(f"總測試數: {len(test_cases)}")
print(f"✅ 通過: {success_count}")
print(f"❌ 失敗: {fail_count}")
print(f"成功率: {success_count / len(test_cases) * 100:.1f}%")

if fail_count == 0:
    print(f"\n🎉 所有測試通過！系統可以正確處理各種路徑格式。")
    sys.exit(0)
else:
    print(f"\n⚠️ 有 {fail_count} 個測試失敗，請檢查上述錯誤訊息。")
    sys.exit(1)
