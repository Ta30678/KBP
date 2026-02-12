import requests
import json

print("簡化測試：檢查關鍵路徑")
print("=" * 60)

# 測試最重要的幾個路徑
paths_to_test = [
    ("正常路徑", "C:/Users/qazxs/OneDrive/TEST2.dxf"),
    ("中文路徑", "C:/Users/qazxs/OneDrive/圖片/桌面/TEST2.dxf"),
]

for name, path in paths_to_test:
    print(f"\n測試: {name}")
    print(f"路徑: {path}")
    
    try:
        resp = requests.post(
            "http://localhost:5000/api/parse-local",
            json={"filepath": path, "project_name": "test"},
            timeout=30
        )
        data = resp.json()
        
        if data.get('success'):
            print(f"結果: SUCCESS")
            print(f"  專案ID: {data.get('project_id')}")
            print(f"  圖層數: {len(data.get('layers', {}))}")
        else:
            print(f"結果: FAILED")
            print(f"  錯誤: {data.get('error')}")
    except Exception as e:
        print(f"結果: ERROR - {e}")

print("\n" + "=" * 60)
print("測試完成")
