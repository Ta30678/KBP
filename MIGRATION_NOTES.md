# 專案重組遷移說明 Migration Notes

## 重組日期 Migration Date
2025-12-30

## 重組目的 Purpose
將專案重組為符合軟體開發最佳實踐的分層架構，提高可維護性和可擴展性。

## 主要變更 Major Changes

### 1. 目錄結構變更 Directory Structure Changes

**舊結構 (Before)**:
```
kill-bluebeam-project-main/
├── app.py
├── database.py
├── dxf_parser.py
├── wall_merger.py
├── geometry_utils.py
├── precision_config.py
├── test_*.py (散落在根目錄)
├── index.html
└── ...
```

**新結構 (After)**:
```
wall-quantity-calculator/
├── app/                      # 源代碼 (分層架構)
│   ├── api/                  # Presentation Layer
│   ├── input/                # Input Layer
│   ├── business/             # Business Logic Layer
│   └── data/                 # Data Layer
├── static/                   # 前端靜態檔案
├── tests/                    # 所有測試檔案
├── docs/                     # 文件
├── config.json              # 配置檔案 (新增)
├── requirements.txt         # 依賴清單 (新增)
└── run.py                   # 主入口 (新增)
```

### 2. 檔案對應關係 File Mappings

| 舊位置 (Old) | 新位置 (New) | 說明 |
|-------------|-------------|------|
| `app.py` | `app/api/app.py` | API 伺服器 |
| `database.py` | `app/data/database.py` | 資料層 |
| `dxf_parser.py` | `app/input/dxf_parser.py` | 輸入層 |
| `dxf_group_codes.py` | `app/input/dxf_group_codes.py` | 輸入層 |
| `wall_merger.py` | `app/business/wall_merger.py` | 業務邏輯層 |
| `geometry_utils.py` | `app/business/geometry_utils.py` | 業務邏輯層 |
| `precision_config.py` | `app/business/precision_config.py` | 業務邏輯層 |
| `index.html` | `static/index.html` | 前端靜態檔案 |
| `test_*.py` | `tests/test_*.py` | 測試檔案 |
| `使用說明.md` | `docs/使用說明.md` | 文件 |

### 3. 配置外部化 Configuration Externalization

新增 `config.json` 檔案，將所有硬編碼的設定值外部化：

```json
{
  "app": {
    "host": "0.0.0.0",
    "port": 5000,
    "debug": true,
    "max_content_length_mb": 500
  },
  "paths": {
    "upload_folder": "uploads",
    "database": "wall_calculator.db",
    "static_folder": "static"
  },
  "wall_detection": {
    "default_thickness_mm": 150,
    "distance_tolerance_mm": 1.0,
    ...
  }
}
```

### 4. Import 路徑變更 Import Path Changes

**舊 import (Old)**:
```python
from database import DatabaseManager
from dxf_parser import DXFParser
from wall_merger import WallMerger
```

**新 import (New)**:
```python
from app.data.database import DatabaseManager
from app.input.dxf_parser import DXFParser
from app.business.wall_merger import WallMerger
```

## 如何使用新結構 How to Use New Structure

### 啟動應用程式 Start Application

**方法 1: 使用新的入口檔案**
```bash
python run.py
```

**方法 2: 直接執行 API 模組**
```bash
python app/api/app.py
```

**方法 3: 使用舊的 app.py (向後兼容)**
```bash
python app.py  # 仍可使用，但建議遷移到新方式
```

### 執行測試 Run Tests

```bash
# 新位置
python tests/test_wall_merger.py
python tests/test_centerline.py

# 或使用 pytest
pytest tests/
```

### 修改配置 Modify Configuration

編輯 `config.json` 檔案即可，無需修改程式碼。

## 向後兼容性 Backward Compatibility

為了確保平滑遷移：

1. **舊檔案保留**: 根目錄的原始檔案 (`app.py`, `database.py` 等) 暫時保留
2. **雙重入口**: 可以使用 `python app.py` 或 `python run.py` 啟動
3. **資料庫位置不變**: `wall_calculator.db` 仍在根目錄

## 建議的清理步驟 Recommended Cleanup Steps

完成遷移測試後，可以進行以下清理：

```bash
# 1. 刪除根目錄的舊 Python 檔案 (已複製到 app/)
rm app.py database.py dxf_parser.py wall_merger.py geometry_utils.py precision_config.py dxf_group_codes.py

# 2. 刪除根目錄的測試檔案 (已移到 tests/)
rm test_*.py test_*.dxf test_*.db

# 3. 刪除根目錄的 HTML 檔案 (已移到 static/)
rm index.html index-ref.html

# 4. 刪除根目錄的文件檔案 (已移到 docs/)
rm 使用說明.md 網頁操作說明.md

# 5. 刪除不相關的資料夾
rm -rf skills-main/

# 6. 清理其他臨時檔案
rm nul
rm -rf __pycache__/
```

## 依賴管理 Dependency Management

新增 `requirements.txt`：

```bash
# 安裝所有依賴
pip install -r requirements.txt

# 或使用虛擬環境 (建議)
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows
pip install -r requirements.txt
```

## 遇到問題? Troubleshooting

### Import 錯誤

如果遇到 `ModuleNotFoundError`，確保：
1. 從專案根目錄執行指令
2. `app/` 目錄中有 `__init__.py` 檔案
3. 使用正確的 import 路徑

### 配置檔案找不到

確保 `config.json` 在專案根目錄。

### 靜態檔案載入失敗

確保 `static/index.html` 存在。

## 未來改進 Future Improvements

1. 使用環境變數 (`.env`) 管理敏感配置
2. 實作自動化測試 (pytest with coverage)
3. 加入 Docker 容器化支援
4. 加入 CI/CD pipeline

## 遵循的最佳實踐 Best Practices Applied

✅ **關注點分離**: 程式碼按職責分層 (Input/Business/Data/API)
✅ **高內聚低耦合**: 模組內緊密相關，模組間依賴最小
✅ **配置外部化**: 使用 `config.json` 而非硬編碼
✅ **依賴管理**: 使用 `requirements.txt` 記錄所有依賴
✅ **文件完整**: README, CLAUDE.md, API 文件齊全
✅ **版本控制**: 完善的 `.gitignore` 設定

## 參考資源 References

- [dev-best-practices skill](skills-main/dev-best-practices/SKILL.md) - 通用開發最佳實踐
- [CLAUDE.md](CLAUDE.md) - 專案開發指引
- [README.md](README.md) - 專案說明文件
