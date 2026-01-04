# Wall Quantity Calculator (牆量計算工具)

A Python/Flask web application that replaces Bluebeam for calculating wall quantities from DXF architectural floor plans.

## 專案簡介 Project Overview

**Problem solved**: 傳統 AutoCAD → PDF → Bluebeam 工作流程會丟失圖層資訊，需要手動測量。本工具直接解析 DXF 檔案，保留圖層資訊以實現自動分類。

**Core principle**: 無結構圖也能完整使用 (Tool works fully without structural drawings; overlay is optional)

## 功能特色 Features

- ✅ DXF 檔案解析 (支援 LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE, SPLINE, INSERT)
- ✅ 多編碼支援 (UTF-8, CP950, GBK)
- ✅ 平行牆體偵測與配對
- ✅ 共線重疊偵測與合併
- ✅ 中心線自動計算
- ✅ 牆體分類與統計
- ✅ RESTful API 後端
- ✅ Canvas 視覺化介面 (支援縮放、平移、多選)

## 專案架構 Project Structure

```
wall-quantity-calculator/
├── app/                      # 源代碼 (關注點分離架構)
│   ├── api/                  # Presentation Layer (API 端點)
│   │   └── app.py           # Flask API 伺服器
│   ├── input/                # Input Layer (輸入層)
│   │   ├── dxf_parser.py    # DXF 檔案解析器
│   │   └── dxf_group_codes.py
│   ├── business/             # Business Logic Layer (業務邏輯層)
│   │   ├── wall_merger.py   # 牆體合併與中心線計算
│   │   ├── geometry_utils.py # 幾何運算工具
│   │   └── precision_config.py
│   └── data/                 # Data Layer (資料層)
│       └── database.py      # SQLite 資料庫管理
├── static/                   # Frontend 靜態檔案
│   ├── index.html           # 主要介面
│   └── index-ref.html       # 參考版本
├── tests/                    # 測試檔案
│   ├── test_api.py
│   ├── test_database.py
│   ├── test_wall_merger.py
│   └── ...
├── docs/                     # 文件
│   ├── 使用說明.md
│   └── 網頁操作說明.md
├── uploads/                  # DXF 上傳目錄
├── config.json              # 配置檔案
├── requirements.txt         # Python 依賴套件
├── run.py                   # 主程式入口
├── CLAUDE.md               # Claude Code 指引
└── README.md               # 本檔案
```

## 快速開始 Quick Start

### 1. 安裝依賴 Install Dependencies

```bash
pip install -r requirements.txt
```

主要依賴套件：
- Flask 3.0.0 (Web 框架)
- flask-cors 4.0.0 (跨域支援)
- ezdxf 1.1.3 (DXF 檔案處理)
- pytest 7.4.3 (測試框架)

### 2. 配置設定 Configuration

編輯 `config.json` 來調整應用程式設定：

```json
{
  "app": {
    "host": "0.0.0.0",
    "port": 5000,
    "debug": true
  },
  "wall_detection": {
    "default_thickness_mm": 150,
    "distance_tolerance_mm": 1.0
  }
}
```

### 3. 啟動伺服器 Start Server

```bash
python run.py
```

或直接執行：

```bash
python app/api/app.py
```

伺服器將在 http://localhost:5000 啟動

### 4. 執行測試 Run Tests

```bash
# 測試平行牆偵測
python tests/test_wall_merger.py

# 測試共線重疊偵測
python tests/test_collinear_merge.py

# 測試中心線計算
python tests/test_centerline.py

# 測試 API 端點
python tests/test_api.py

# 測試資料庫結構
python tests/test_database.py
```

## 資料庫架構 Database Schema

```
專案 (Project) → 結構物/棟 (Building) → 樓層 (Floor) → 牆類型 (Category) → 線段 (Segments)
```

### 主要資料表 Main Tables

| 資料表 | 用途 |
|-------|------|
| projects | DXF 檔案專案 |
| buildings/floors | 分棟分層結構 (API 已實作，前端待開發) |
| wall_categories | 使用者自定義牆體類型與高度公式 |
| wall_segments | 解析後的線段 (座標、長度、圖層) |
| parallel_groups | 偵測到的平行牆對 |
| centerlines | 計算後的中心線與厚度 |
| edit_history | Undo/Redo 功能 (尚未啟用) |

## 領域知識 Domain Knowledge

### 牆體分類 Wall Classification

- **位置類型**: 室內/室外/梁下/版下/陽台/水箱牆
- **高度類型**: 樓高-梁深 / 同樓高 / 固定高度
- **DXF 慣例**: 提取 `A-WALL` 前綴圖層 (建築圖層)

### 平行牆偵測 Parallel Wall Detection

識別雙線牆 (兩條平行線 = 牆體兩側)：
- `wall_thickness`: 預期厚度 (例如 150mm)
- `thickness_multiplier`: 偵測範圍 (預設 1.5x)
- `tolerance`: 距離誤差 (1.0mm)
- `overlap_threshold`: 最小重疊 (5.0mm)

### 中心線計算 Centerline Calculation

標準厚度: 100, 120, 150, 180, 200mm

計算流程：
1. 偵測平行牆對 (多厚度)
2. 生成中心線
3. 偵測節點 (牆體接觸點 + 交叉點)
4. 在交叉點切斷，合併重疊

## API 端點 API Endpoints

所有端點回傳格式：`{"success": true/false, "data": ...}` 或 `{"success": false, "error": "..."}`

### 核心端點 Key Endpoints

```
POST /api/upload                              - 上傳 DXF 檔案
POST /api/parse                               - 解析 DXF
GET  /api/projects                            - 列出專案
GET  /api/projects/<id>/segments              - 取得線段
POST /api/projects/<id>/detect-groups         - 平行牆偵測
POST /api/projects/<id>/calculate-centerlines - 計算中心線
GET  /api/projects/<id>/export/csv            - 匯出 CSV 統計
```

完整 API 文件請參考 [app/api/app.py](app/api/app.py)

## 開發狀態 Development Status

**✅ 已完成**:
- DXF 解析 (已測試 138MB/118K 線段)
- 平行牆偵測
- 共線重疊合併
- 中心線計算
- REST API
- 資料庫架構

**⚠️ 部分完成**:
- 分棟分層 API 已完成，但前端 UI 尚未開發

**❌ 待開發**:
- Canvas 視覺化渲染線段
- 圖層對應 UI
- Undo/Redo 功能
- 疊圖功能
- CSV 匯出前端整合

## 常見問題 Troubleshooting

### DXF 解析失敗

重新儲存為 DXF 2018 格式，使用 ODA File Converter 或 AutoCAD

### 編碼問題

解析器會自動嘗試 UTF-8 → CP950 → GBK → 自動修復

## 貢獻指南 Contributing

本專案遵循以下開發最佳實踐：

1. **關注點分離**: 程式碼按職責分層 (Input/Business/Data/API)
2. **高內聚低耦合**: 模組內緊密相關，模組間依賴最小
3. **配置外部化**: 使用 `config.json` 而非硬編碼
4. **錯誤處理**: 捕捉特定例外，提供友善訊息
5. **單元測試**: 核心邏輯都有對應測試

詳見 [CLAUDE.md](CLAUDE.md) 了解專案開發指引

## 授權 License

MIT License

## 致謝 Acknowledgments

本專案使用以下開源套件：
- Flask (Web Framework)
- ezdxf (DXF File Processing)
- SQLite (Embedded Database)

詳見 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
