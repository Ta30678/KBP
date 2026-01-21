# DXF 圖層提取標準化流程

## 概述

本文檔說明如何規則化地從 DXF 檔案的 **TABLES 區段** 中提取圖層定義，避免誤讀實體區段中的圖層引用。

## DXF 檔案結構層級

DXF 檔案是結構化的文本格式，必須按照正確的層級順序讀取：

```
DXF 檔案
├── HEADER 區段 (檔案資訊、單位等)
├── CLASSES 區段 (類別定義)
├── TABLES 區段 ⭐ 圖層定義在這裡
│   ├── VPORT 表格 (視埠)
│   ├── LTYPE 表格 (線型)
│   ├── LAYER 表格 ⭐ 目標：圖層定義
│   │   ├── LAYER 紀錄 1
│   │   ├── LAYER 紀錄 2
│   │   └── ...
│   ├── STYLE 表格 (文字樣式)
│   └── ...
├── BLOCKS 區段 (圖塊定義)
├── ENTITIES 區段 ⚠️ 這裡的群組碼 8 是「物件所在圖層」，不是圖層定義
└── OBJECTS 區段 (物件字典)
```

## 標準化解析流程

### 步驟 1: 定位 TABLES 區段

尋找群組碼序列：

```
  0        <- 群組碼
SECTION    <- 值
  2        <- 群組碼
TABLES     <- 值 ⭐ 確認進入 TABLES 區段
```

### 步驟 2: 定位 LAYER 表格容器

在 TABLES 區段內尋找：

```
  0        <- 群組碼
TABLE      <- 值
  2        <- 群組碼
LAYER      <- 值 ⭐ 確認進入 LAYER 表格
```

此時會看到表格容器資訊：

```
  0
TABLE
  2
LAYER
  5
<句柄>
100
AcDbSymbolTable     ⭐ 容器類別
 70
5                   ⭐ 大概有 5 個圖層（不可靠，可能包含已刪除）
```

**注意**：不要依賴群組碼 70 的數字來寫迴圈，因為它可能包含已刪除但未清除的計數。

### 步驟 3: 迴圈讀取 LAYER 紀錄

持續讀取下一個群組碼 0：

- **如果值為 `LAYER`**：這是一個圖層定義，進入步驟 4
- **如果值為 `ENDTAB`**：表格結束，停止讀取

```
  0
LAYER      ⭐ 新圖層開始
  5
<句柄>
100
AcDbSymbolTableRecord
100
AcDbLayerTableRecord
  2
A-WALL-EXT ⭐ 圖層名稱
 70
0          ⭐ 狀態旗標
 62
1          ⭐ 顏色
  6
CONTINUOUS ⭐ 線型
  0
LAYER      ⭐ 下一個圖層
  ...
  0
ENDTAB     ⭐ 表格結束
```

### 步驟 4: 提取關鍵屬性

當確認進入一個 `0 LAYER` 後，讀取以下關鍵群組碼（直到遇到下一個 0）：

| 群組碼 | 意義 | 解析規則 | 範例 |
|--------|------|----------|------|
| **2** | 圖層名稱 | 最重要的識別 ID | "A-WALL-EXT" |
| **70** | 狀態旗標 | 位元編碼 (Bit-coded)<br>Bit 0 (1): 凍結 (Frozen)<br>Bit 2 (4): 鎖定 (Locked) | 0=正常, 1=凍結, 4=鎖定 |
| **62** | 顏色索引 | 正數 = 顏色 (1-255)<br>負數 = 圖層關閉，絕對值為顏色 | 1=紅, -1=紅色但關閉 |
| **6** | 線型名稱 | 線型樣式 | "CONTINUOUS", "DASHED" |
| **370** | 線寬 | 單位: 1/100mm<br>-3 = 預設值 | 30 = 0.3mm |
| **290** | 出圖標記 | 1=可出圖, 0=不可出圖 | 1 (布林值) |

## 程式實現

### 使用 ezdxf 庫（推薦）

`ezdxf` 已經封裝了標準化解析邏輯，會正確從 `TABLES->LAYER` 讀取：

```python
from app.input.dxf_parser import DXFParser

parser = DXFParser('file.dxf')
parser.load()

# ezdxf 內部會從 SECTION->TABLES->TABLE->LAYER 區段讀取
for layer in parser.doc.layers:
    layer_name = layer.dxf.name                    # Code 2
    color_code = layer.dxf.color                   # Code 62
    flags = layer.dxf.flags                        # Code 70
    linetype = layer.dxf.linetype                  # Code 6
    lineweight = layer.dxf.lineweight              # Code 370
    plot = layer.dxf.plot                          # Code 290

    # 解析狀態
    is_on = color_code >= 0                        # 負數表示關閉
    is_frozen = bool(flags & 1)                    # Bit 0
    is_locked = bool(flags & 4)                    # Bit 2
```

### 我們的實現

參見 [app/input/dxf_parser.py](../app/input/dxf_parser.py) 的 `extract_layers()` 方法：

```python
def extract_layers(self) -> Dict[str, dict]:
    """
    快速提取圖層名稱列表（從 TABLES 區段的 LAYER 表格）
    只提取圖層名稱（Code 2），不提取其他屬性，以最佳化上傳速度
    """
    if not self.doc:
        return {}

    for layer in self.doc.layers:  # ezdxf 已處理 TABLES->LAYER 路徑
        layer_name = layer.dxf.name  # Code 2: 圖層名稱

        self.layers[layer_name] = {
            "name": layer_name
        }

    return self.layers
```

**設計理念**：
- 只提取圖層名稱（Code 2），不掃描顏色、狀態、線型等屬性
- 避免無意義的掃描，大幅減少上傳 DXF 時的處理時間
- 圖層屬性（如顏色、線型）會在後續載入線段時一併處理

## 常見錯誤與陷阱

### ❌ 錯誤 1: 從 ENTITIES 區段讀取圖層

```python
# 錯誤示範
for entity in doc.modelspace():
    layer_name = entity.dxf.layer  # ⚠️ 這是「物件所在的圖層」，不是圖層定義
```

**問題**：
- ENTITIES 區段的群組碼 8 是「物件使用的圖層」
- 無法得知圖層的顏色、線型、狀態等屬性
- 可能漏掉沒有物件的圖層

**正確做法**：從 `doc.layers` 迭代器讀取（TABLES 區段）

### ❌ 錯誤 2: 依賴群組碼 70 的數量

```python
# 錯誤示範
layer_count = table.dxf.count  # Code 70
for i in range(layer_count):   # ⚠️ 可能包含已刪除的圖層
    ...
```

**問題**：群組碼 70 可能不準確，包含已刪除但未清除的計數

**正確做法**：迴圈讀取直到遇到 `ENDTAB`

### ❌ 錯誤 3: 忽略顏色的負數

```python
# 錯誤示範
color = layer.dxf.color  # 可能為 -1（紅色但關閉）
# 直接使用 -1 作為顏色索引 ⚠️
```

**問題**：負數表示圖層關閉，不是顏色索引

**正確做法**：
```python
color_code = layer.dxf.color
is_on = color_code >= 0
color = abs(color_code)  # 使用絕對值作為顏色索引
```

### ❌ 錯誤 4: 忽略狀態旗標的位元運算

```python
# 錯誤示範
if layer.dxf.flags == 1:  # ⚠️ 只能判斷純凍結
    is_frozen = True
```

**問題**：flags 是位元編碼，可能同時凍結+鎖定 (flags=5)

**正確做法**：
```python
flags = layer.dxf.flags
is_frozen = bool(flags & 1)  # Bit 0
is_locked = bool(flags & 4)  # Bit 2
```

## 回應格式

API `/api/parse` 回傳的圖層資訊格式：

```json
{
  "success": true,
  "project_id": 1,
  "layers": {
    "A-WALL-EXT": {
      "name": "A-WALL-EXT"           // 圖層名稱（Code 2）
    },
    "A-WALL-INT": {
      "name": "A-WALL-INT"
    }
  },
  "dimscale": 1.0,
  "insunits": 4,
  "message": "已找到 5 個圖層，請選擇要顯示的圖層"
}
```

**注意**：為了最佳化上傳速度，`extract_layers()` 只提取圖層名稱（Code 2），不提取顏色、線型、狀態等屬性。這些屬性在後續載入線段時會一併處理。

## 前端使用範例

### 顯示圖層選擇介面

```javascript
// 解析 DXF 後取得圖層清單
const response = await fetch('/api/parse', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ filepath, project_name })
});

const { layers, project_id } = await response.json();

// 顯示圖層選擇介面
const layerList = Object.values(layers);

layerList.forEach(layer => {
  console.log(`圖層: ${layer.name}`);

  // 渲染到 UI
  addLayerCheckbox({
    name: layer.name,
    checked: true  // 預設全選，讓使用者自行取消選擇
  });
});
```

### 過濾特定類型的圖層

```javascript
// 只顯示牆體相關圖層
const wallLayers = Object.values(layers).filter(layer =>
  layer.name.startsWith('A-WALL')
);

// 排除系統圖層
const userLayers = Object.values(layers).filter(layer =>
  layer.name !== '0' && layer.name !== 'Defpoints'
);
```

## 參考資料

- [DXF Reference - LAYER Table](http://help.autodesk.com/view/OARX/2021/ENU/?guid=GUID-D94802B0-8BE8-4AC9-8054-17197688AFDB)
- [DXF Group Codes](http://help.autodesk.com/view/OARX/2021/ENU/?guid=GUID-3F0380A5-1C15-464D-BC66-2C5F094BCFB9)
- [ezdxf Documentation - Layers](https://ezdxf.readthedocs.io/en/stable/tables/layer_table_entry.html)

## 相關檔案

- [app/input/dxf_parser.py](../app/input/dxf_parser.py) - DXF 解析器實現
- [app/api/app.py](../app/api/app.py) - `/api/parse` 端點
- [tests/test_lazy_loading.py](../tests/test_lazy_loading.py) - 測試腳本
