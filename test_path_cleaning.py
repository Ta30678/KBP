import re
import os

# 模擬從前端收到的路徑（包含不可見字元）
test_paths = [
    "\u202AC:/Users/qazxs/OneDrive/TEST2.dxf",  # 包含 U+202A
    "C:/Users/qazxs/OneDrive/TEST2.dxf",        # 正常路徑
    "\u202AC:\\Users\\qazxs\\OneDrive\\圖片\\桌面\\TEST2.dxf",  # 包含 U+202A 和中文
]

for i, filepath in enumerate(test_paths, 1):
    print(f"\n測試 {i}:")
    print(f"原始路徑: {repr(filepath)}")
    
    # 清理路徑
    original_filepath = filepath
    filepath = filepath.strip().strip('"').strip("'")
    
    # 移除 Unicode 雙向控制字元
    filepath = re.sub(r'[\u202A-\u202E\u200E\u200F\u061C]', '', filepath)
    
    # 正規化路徑
    filepath = os.path.normpath(filepath)
    
    print(f"清理後路徑: {repr(filepath)}")
    print(f"檔案存在: {os.path.exists(filepath)}")
