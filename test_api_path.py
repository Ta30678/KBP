import requests
import json

# 測試路徑（包含不可見字元）
test_path_with_invisible = "\u202AC:/Users/qazxs/OneDrive/TEST2.dxf"
test_path_clean = "C:/Users/qazxs/OneDrive/TEST2.dxf"

print("=" * 60)
print("測試 1: 包含不可見字元的路徑")
print("=" * 60)
print(f"原始路徑: {repr(test_path_with_invisible)}")

response = requests.post(
    "http://localhost:5000/api/parse-local",
    json={
        "filepath": test_path_with_invisible,
        "project_name": "測試專案1"
    }
)

print(f"HTTP 狀態碼: {response.status_code}")
print(f"回應: {json.dumps(response.json(), ensure_ascii=False, indent=2)}")

print("\n" + "=" * 60)
print("測試 2: 乾淨的路徑")
print("=" * 60)
print(f"原始路徑: {repr(test_path_clean)}")

response = requests.post(
    "http://localhost:5000/api/parse-local",
    json={
        "filepath": test_path_clean,
        "project_name": "測試專案2"
    }
)

print(f"HTTP 狀態碼: {response.status_code}")
print(f"回應: {json.dumps(response.json(), ensure_ascii=False, indent=2)}")
