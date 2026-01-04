---
description: 專案模組化優化指南 - 根據 workflow skill 原則重構專案結構
---

# 🏗️ 專案模組化優化計畫

本 workflow 根據 `skills-main/workflow/SKILL.md` 的模組化設計原則，逐步優化專案結構。

**執行日期**: 2026-01-01

---

## 📋 執行前檢查清單

- [x] ~~確保所有測試通過~~ (模組載入測試通過)
- [x] ~~備份現有資料庫 (wall_calculator.db)~~ (未變更)
- [x] ~~Git commit 當前狀態~~ (備份至 `_backup_legacy_files/`)

---

## ✅ 階段一：統一專案結構 (已完成)

### 問題
根目錄和 `app/` 目錄有重複檔案，造成維護混亂。

### 執行步驟

// turbo
1. 查看根目錄和 app/ 目錄的檔案差異
```powershell
# 比較 database.py 版本
fc.exe .\database.py .\app\data\database.py
```

2. 決定使用哪個版本（建議使用 app/ 目錄的版本，因為更模組化）

3. 更新 `app.py` 的 import 路徑
```python
# 從
from database import DatabaseManager
# 改為
from app.data.database import DatabaseManager
```

---

## 🔄 階段二：拆分巨型檔案 (進行中)

### 2.1 拆分 geometry_utils.py (3311 行) - ✅ 已完成

**成果**: 除了向後相容的 Shim，所有實現代碼已移至 `app/business/geometry/`。

**已完成**:
- [x] 建立 `app/business/geometry/` 目錄
- [x] 建立 `primitives.py` (基礎幾何)
- [x] 建立 `parallel.py` (平行線偵測)
- [x] 建立 `collinear.py` (共線偵測)
- [x] 建立 `types.py` (資料類別)
- [x] 建立 `centerline.py` (中心線計算 + 進階處理)
- [x] 建立 `coverage.py` (覆蓋範圍/小精靈)
- [x] 建立 `corridor.py` (走廊轉角)
- [x] 建立 `__init__.py` (向後相容介面)
- [x] 清理原始 `geometry_utils.py` (替換為 Shim)

**待完成**:
- [ ] 移除測試函式到 `tests/` (選擇性，目前不影響運行)
- [ ] **下一階段**: 解析 `app.py` 的路由

目標模組結構 (已達成)：

```
app/business/geometry/
├── __init__.py           # ✅ 匯出所有公開函式
├── primitives.py         # ✅ 基礎幾何運算
├── parallel.py           # ✅ 平行線與分組
├── collinear.py          # ✅ 共線重疊處理
├── types.py              # ✅ 資料類別定義
├── centerline.py         # ✅ 中心線計算核心
├── coverage.py           # ✅ 覆蓋範圍與 Pac-Man
└── corridor.py           # ✅ 走廊轉角處理
```

**職責分配：**
| 模組 | 包含的類別/函式 |
|-----|----------------|
| `primitives.py` | `Vector2D`, `LineSegment`, `are_lines_parallel`, `perpendicular_distance`, `calculate_overlap_region`, `point_distance` |
| `parallel.py` | `ParallelPair`, `ParallelGroup`, `find_parallel_pair`, `find_parallel_groups` |
| `collinear.py` | `CollinearGroup`, `check_collinear_overlap`, `merge_collinear_chain` |
| `centerline.py` | `CenterlineSegment`, `calculate_centerline`, `build_centerlines_from_pairs` |
| `coverage.py` | `find_wall_coverage_along_centerline`, `apply_pacman_stop_conditions` |
| `corridor.py` | `CorridorCorner`, `detect_corridor_corners`, `connect_centerlines_at_corners` |

### 2.2 拆分 app.py (1054 行，60+ 路由)

將 API 路由按功能分組：

```
app/api/
├── __init__.py
├── app.py                # Flask app 實例和基礎設定
├── routes/
│   ├── __init__.py
│   ├── projects.py       # 專案相關 API
│   ├── files.py          # 檔案上傳/解析 API
│   ├── categories.py     # 牆類型 API
│   ├── buildings.py      # 棟別/樓層 API
│   ├── segments.py       # 線段 API
│   ├── parallel.py       # 平行群組 API
│   ├── collinear.py      # 共線重疊 API
│   └── centerline.py     # 中心線 API
```

**每個路由模組使用 Flask Blueprint：**

```python
# routes/projects.py
from flask import Blueprint, request, jsonify

projects_bp = Blueprint('projects', __name__)

@projects_bp.route('/projects', methods=['GET'])
def list_projects():
    # ...
    
@projects_bp.route('/projects', methods=['POST'])
def create_project():
    # ...
```

**在主 app.py 註冊 Blueprint：**

```python
# app/api/app.py
from flask import Flask
from app.api.routes.projects import projects_bp
from app.api.routes.segments import segments_bp
# ... 其他 blueprints

app = Flask(__name__)
app.register_blueprint(projects_bp, url_prefix='/api')
app.register_blueprint(segments_bp, url_prefix='/api')
```

---

## 階段三：建立服務層 (Service Layer)

### 問題
目前 API 路由直接操作資料庫，違反分層原則。

### 解決方案
建立服務層，處理業務邏輯：

```
app/services/
├── __init__.py
├── project_service.py      # 專案相關業務邏輯
├── dxf_service.py          # DXF 解析服務
├── wall_service.py         # 牆體處理服務
├── centerline_service.py   # 中心線計算服務
└── export_service.py       # 匯出服務
```

**服務層範例：**

```python
# app/services/project_service.py
from app.data.database import DatabaseManager

class ProjectService:
    def __init__(self, db: DatabaseManager):
        self.db = db
    
    def create_project(self, name: str, source_file: str = None) -> dict:
        """建立專案並傳回完整資訊"""
        project_id = self.db.create_project(name, source_file)
        return self.get_project(project_id)
    
    def get_project(self, project_id: int) -> dict:
        """取得專案詳細資訊"""
        project = self.db.get_project(project_id)
        if not project:
            raise ValueError(f"專案 {project_id} 不存在")
        return project
```

**API 路由只負責 HTTP 相關處理：**

```python
# routes/projects.py
from flask import Blueprint, request, jsonify
from app.services.project_service import ProjectService

projects_bp = Blueprint('projects', __name__)
project_service = ProjectService(db)

@projects_bp.route('/projects', methods=['POST'])
def create_project():
    try:
        data = request.json
        result = project_service.create_project(
            name=data['name'],
            source_file=data.get('source_file')
        )
        return jsonify(result)
    except ValueError as e:
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': f'伺服器錯誤: {e}'}), 500
```

---

## 階段四：錯誤處理優化

### 建立統一錯誤處理

```python
# app/errors.py
class AppError(Exception):
    """應用程式基礎錯誤"""
    def __init__(self, message: str, code: int = 400):
        self.message = message
        self.code = code
        super().__init__(message)

class NotFoundError(AppError):
    """資源不存在"""
    def __init__(self, resource: str, id: int):
        super().__init__(f'{resource} {id} 不存在', 404)

class ValidationError(AppError):
    """驗證錯誤"""
    def __init__(self, message: str):
        super().__init__(message, 400)

class DXFParseError(AppError):
    """DXF 解析錯誤"""
    def __init__(self, message: str):
        super().__init__(f'DXF 解析失敗: {message}', 422)
```

**全域錯誤處理器：**

```python
# app/api/app.py
from app.errors import AppError

@app.errorhandler(AppError)
def handle_app_error(error):
    return jsonify({'error': error.message}), error.code

@app.errorhandler(Exception)
def handle_unexpected_error(error):
    app.logger.error(f'未預期錯誤: {error}')
    return jsonify({'error': '伺服器內部錯誤'}), 500
```

---

## 階段五：最終目標結構

```
kill-bluebeam-project-main/
├── app/
│   ├── __init__.py
│   ├── api/
│   │   ├── __init__.py
│   │   ├── app.py              # Flask 實例
│   │   └── routes/             # 路由模組
│   │       ├── projects.py
│   │       ├── segments.py
│   │       └── ...
│   ├── services/               # 業務邏輯層
│   │   ├── project_service.py
│   │   ├── dxf_service.py
│   │   └── ...
│   ├── business/               # 核心計算邏輯
│   │   ├── geometry/
│   │   │   ├── vector.py
│   │   │   ├── parallel.py
│   │   │   └── ...
│   │   └── wall/
│   │       └── merger.py
│   ├── data/                   # 資料存取層
│   │   ├── database.py
│   │   └── models.py
│   ├── input/                  # 輸入處理
│   │   ├── dxf_parser.py
│   │   └── dxf_group_codes.py
│   └── errors.py               # 錯誤定義
│
├── static/                     # 前端資源
├── templates/                  # HTML 模板
├── tests/                      # 測試
├── docs/                       # 文檔
├── config/                     # 設定檔
├── run.py                      # 程式入口
├── requirements.txt
└── README.md
```

---

## 📈 執行優先順序

| 優先級 | 任務 | 原因 |
|-------|------|------|
| 🔴 高 | 統一重複檔案 | 避免維護混亂 |
| 🟠 中高 | 拆分 geometry_utils.py | 最大的技術債 |
| 🟡 中 | 拆分 app.py 路由 | 提高可讀性 |
| 🟢 中低 | 建立服務層 | 長期維護性 |
| 🔵 低 | 統一錯誤處理 | 品質提升 |

---

## 🧪 驗證指令

// turbo
每個階段完成後，執行以下驗證：

```powershell
# 確認 Python 模組可正確載入
python -c "from app.api.app import app; print('API OK')"

# 執行測試
python -m pytest tests/ -v

# 啟動應用測試
python run.py
```

---

## 📚 參考資源

- Workflow Skill: `skills-main/workflow/SKILL.md`
- Flask Blueprint 文檔: https://flask.palletsprojects.com/en/latest/blueprints/
- Python 專案結構最佳實踐
