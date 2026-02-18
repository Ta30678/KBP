# 手動加入計算線段 - 完整實作規格

## 📋 功能概述

**目標**: 允許使用者將系統漏算的線段手動加入計算,在統計時一併納入長度計算

**核心概念**: 
- 紅框 = 「暫存標記」(如果被選入統計範圍,這條要算進去)
- 計算 ≠ 統計 (兩者分離,互不干擾)
- 只有在「統計選取範圍」時才真正產生結果

---

## ✅ 已確認的設計決策

| 項目 | 規格 |
|------|------|
| **觸發方式** | `Ctrl` + 點擊線段 / `Ctrl` + 框選 |
| **視覺標記** | 紅色外框 (保留線段原本顏色) |
| **加入條件** | 只能加入「未被配對的線段」(uncovered segments) |
| **重複操作** | Toggle 行為 (再點一次移除紅框) |
| **重新計算** | 保留紅框標記 (計算 ≠ 統計,兩者分離) |
| **統計範圍** | 只包含**選取範圍內**的紅框線段 |
| **統計報表** | 合併顯示總長度 (不分開系統/手動) |
| **圖層歸屬** | 線段原本的圖層 + 遵循 TYPE 設定 |
| **資料儲存** | 詳細記錄手動加入的線段 ID |
| **UI 提示** | 保持簡潔,不顯示通知訊息 |
| **面板顯示** | 只在「統計選取範圍」時顯示手動部分 |

---

## 🔄 完整工作流程

```
┌─────────────────────────────────────────────────────┐
│ 步驟 1: 選取線段 → 點擊「計算中心線」                    │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ 步驟 2: 系統計算並顯示結果                              │
│   - 藍色中心線 (配對成功的牆)                           │
│   - 灰色原始線段 (未配對)                              │
│   - state.uncoveredSegmentIds 記錄未配對線段 ID        │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ 步驟 3: 使用者檢視結果,發現有線段沒被計算到               │
│   Ctrl + 點擊該線段 → 加上紅框標記                     │
│   Ctrl + 框選多條 → 批次加上紅框                       │
│                                                      │
│   ⚠️ 注意:                                           │
│   - 只有「未配對線段」可以加紅框                        │
│   - 已配對的線段 Ctrl + 點擊會被忽略                   │
│   - 紅框線段再點一次 → 移除紅框 (toggle)               │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ 步驟 4: (可選) 重新計算                                │
│   使用者又選取新的線段範圍 → 再次點擊「計算中心線」       │
│                                                      │
│   結果:                                               │
│   - 中心線更新為新的計算結果                           │
│   - 紅框標記保留 (因為計算 ≠ 統計)                     │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ 步驟 5: 選取要統計的範圍                               │
│   點擊/框選統計範圍:                                   │
│   - 選到的中心線 → 加入統計                            │
│   - 選到的紅框線段 → 加入統計                          │
│   - 選取範圍外的紅框 → 不計入統計                      │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ 步驟 6: 點擊「統計選取範圍」                            │
│   右側面板顯示:                                        │
│   ┌─────────────────────────────────┐               │
│   │ 📊 統計預覽                      │               │
│   │ 總計: 1050.75 m (55條)          │               │
│   │ ├─ 中心線: 1000.50 m (50條)    │               │
│   │ └─ 手動加入: 50.25 m (5條)     │               │
│   └─────────────────────────────────┘               │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│ 步驟 7: 開啟命名對話框 → 儲存統計結果                   │
│   資料庫記錄 (saved_stats 表):                         │
│   {                                                  │
│     name: "統計 1/5 14:30",                          │
│     totalLength: 1050.75,                           │
│     totalCount: 55,                                 │
│     metadata: {                                     │
│       centerlineIds: [1,2,3,...],                  │
│       manualSegmentIds: [101,102,...],             │
│       centerlineLength: 1000.50,                   │
│       manualLength: 50.25                          │
│     }                                               │
│   }                                                 │
└─────────────────────────────────────────────────────┘
```

---

## 🎯 互動邏輯詳細規格

### 1. Ctrl + 點擊線段

```javascript
/**
 * 處理 Ctrl + 點擊線段
 */
function handleCtrlClickSegment(segment) {
  // 1. 檢查是否為未配對線段
  if (!state.uncoveredSegmentIds.has(segment.id)) {
    // 已配對的線段,忽略
    return;
  }
  
  // 2. Toggle 行為
  const index = state.manuallyAddedSegments.findIndex(s => s.id === segment.id);
  
  if (index >= 0) {
    // 已有紅框 → 移除
    state.manuallyAddedSegments.splice(index, 1);
    state.manuallyAddedSegmentIds.delete(segment.id);
  } else {
    // 沒有紅框 → 加入
    state.manuallyAddedSegments.push(segment);
    state.manuallyAddedSegmentIds.add(segment.id);
  }
  
  render();
}
```

### 2. Ctrl + 框選

```javascript
/**
 * 處理 Ctrl + 框選
 */
function handleCtrlBoxSelect(selectedSegments) {
  // 1. 過濾:只保留未配對線段
  const uncoveredSegments = selectedSegments.filter(seg => 
    state.uncoveredSegmentIds.has(seg.id)
  );
  
  // 2. 批次加入紅框 (不重複)
  uncoveredSegments.forEach(seg => {
    if (!state.manuallyAddedSegmentIds.has(seg.id)) {
      state.manuallyAddedSegments.push(seg);
      state.manuallyAddedSegmentIds.add(seg.id);
    }
  });
  
  render();
}
```

### 3. 選取統計範圍 (含紅框線段)

```javascript
/**
 * 選取統計範圍
 * 需要檢查:
 * 1. 中心線是否在選取範圍內
 * 2. 紅框線段是否在選取範圍內
 */
function selectStatisticsRange(selectionBox) {
  // 1. 選取範圍內的中心線
  state.selectedCenterlines = state.tempCenterlines.filter(cl => 
    isLineInBox(cl, selectionBox)
  );
  
  // 2. 選取範圍內的紅框線段
  state.selectedManualSegments = state.manuallyAddedSegments.filter(seg => 
    isLineInBox(seg, selectionBox)
  );
  
  render();
}

/**
 * 判斷線段是否在選取框內
 */
function isLineInBox(line, box) {
  // 檢查線段的起點和終點是否都在框內
  const startInBox = (
    line.start_x >= box.minX && line.start_x <= box.maxX &&
    line.start_y >= box.minY && line.start_y <= box.maxY
  );
  
  const endInBox = (
    line.end_x >= box.minX && line.end_x <= box.maxX &&
    line.end_y >= box.minY && line.end_y <= box.maxY
  );
  
  // 起點和終點都在框內才算選取
  return startInBox && endInBox;
}
```

---

## 💾 資料結構

### State 新增欄位

```javascript
const state = {
  // ... 原有欄位 ...
  
  // ========== 新增欄位 ==========
  
  // 未配對線段 ID 集合 (從 API 計算結果取得)
  uncoveredSegmentIds: new Set(),
  
  // 手動加入的線段 (紅框標記)
  manuallyAddedSegmentIds: new Set(),   // 快速查詢 O(1)
  manuallyAddedSegments: [],            // 完整資料
  
  // 選取要統計的紅框線段 (選取範圍內的紅框)
  selectedManualSegments: [],
};
```

### API 回應處理

```javascript
/**
 * 計算中心線完成後的處理
 */
async function calculateCenterlines() {
  // ... 呼叫 API ...
  
  const result = await response.json();
  
  // 記錄未配對線段 ID
  if (result.uncovered_segments) {
    state.uncoveredSegmentIds = new Set(
      result.uncovered_segments.map(seg => seg.id)
    );
  }
  
  // 儲存計算結果
  state.tempCenterlines = result.centerlines || [];
  
  // ⚠️ 注意:不清除紅框標記
  // state.manuallyAddedSegments 保持不變
  
  render();
}
```

---

## 🎨 視覺渲染

### 紅框繪製

```javascript
/**
 * 繪製手動加入的線段 (紅框)
 */
function renderManuallyAddedSegments(ctx) {
  if (!state.manuallyAddedSegments || state.manuallyAddedSegments.length === 0) {
    return;
  }
  
  state.manuallyAddedSegments.forEach(seg => {
    const start = worldToCanvas(seg.startX, seg.startY);
    const end = worldToCanvas(seg.endX, seg.endY);
    
    // 1. 繪製原始線段 (保持原本圖層顏色)
    ctx.beginPath();
    ctx.moveTo(start.x, start.y);
    ctx.lineTo(end.x, end.y);
    ctx.strokeStyle = getLayerColor(seg.layer); // 圖層原色
    ctx.lineWidth = 1;
    ctx.stroke();
    
    // 2. 繪製紅色外框
    ctx.beginPath();
    ctx.moveTo(start.x, start.y);
    ctx.lineTo(end.x, end.y);
    ctx.strokeStyle = '#ef4444'; // 紅色
    ctx.lineWidth = 3;
    ctx.globalAlpha = 0.6; // 半透明
    ctx.stroke();
    ctx.globalAlpha = 1.0; // 恢復
  });
}
```

### 選取狀態高亮

```javascript
/**
 * 繪製選取的紅框線段 (用於統計範圍)
 */
function renderSelectedManualSegments(ctx) {
  if (!state.selectedManualSegments || state.selectedManualSegments.length === 0) {
    return;
  }
  
  const selectedIds = new Set(state.selectedManualSegments.map(s => s.id));
  
  state.manuallyAddedSegments.forEach(seg => {
    if (!selectedIds.has(seg.id)) return;
    
    const start = worldToCanvas(seg.startX, seg.startY);
    const end = worldToCanvas(seg.endX, seg.endY);
    
    // 選取的紅框線段用更亮的紅色
    ctx.beginPath();
    ctx.moveTo(start.x, start.y);
    ctx.lineTo(end.x, end.y);
    ctx.strokeStyle = '#dc2626'; // 深紅色
    ctx.lineWidth = 4;
    ctx.globalAlpha = 0.8;
    ctx.stroke();
    ctx.globalAlpha = 1.0;
  });
}
```

---

## 📊 統計計算邏輯

### 主要統計函式

```javascript
/**
 * 從選取範圍計算統計資料
 */
function calculateStatsFromSelection() {
  // 1. 中心線長度
  const centerlineLength = state.selectedCenterlines.reduce(
    (sum, cl) => sum + (cl.length || 0), 0
  );
  const centerlineCount = state.selectedCenterlines.length;
  
  // 2. 手動加入線段長度 (只計算選取範圍內的)
  const manualLength = state.selectedManualSegments.reduce(
    (sum, seg) => sum + (seg.length || 0), 0
  );
  const manualCount = state.selectedManualSegments.length;
  
  // 3. 合併計算
  const totalLength = centerlineLength + manualLength;
  const totalLengthM = totalLength / 1000;
  const totalCount = centerlineCount + manualCount;
  
  // 4. 按圖層分組統計
  const layerStats = {};
  
  // 4.1 中心線按圖層
  state.selectedCenterlines.forEach(cl => {
    const layer = cl.layer || 'Unknown';
    if (!layerStats[layer]) {
      layerStats[layer] = { 
        layer: layer, 
        length: 0, 
        lengthM: 0,
        count: 0 
      };
    }
    layerStats[layer].length += cl.length || 0;
    layerStats[layer].count++;
  });
  
  // 4.2 手動線段按圖層 (遵循 TYPE 設定)
  state.selectedManualSegments.forEach(seg => {
    // 取得線段原本的圖層
    const originalLayer = seg.layer || 'Unknown';
    
    // 檢查是否有 TYPE 對應
    const mappedCategory = getCategoryByLayer(originalLayer);
    const displayLayer = mappedCategory ? mappedCategory.name : originalLayer;
    
    if (!layerStats[displayLayer]) {
      layerStats[displayLayer] = { 
        layer: displayLayer, 
        length: 0, 
        lengthM: 0,
        count: 0 
      };
    }
    layerStats[displayLayer].length += seg.length || 0;
    layerStats[displayLayer].count++;
  });
  
  // 4.3 轉換為公尺
  Object.values(layerStats).forEach(stat => {
    stat.lengthM = stat.length / 1000;
  });
  
  return {
    // 統計摘要 (合併顯示)
    summary: {
      totalLength: totalLength,
      totalLengthM: totalLengthM,
      totalCount: totalCount
    },
    
    // 按圖層統計
    layers: Object.values(layerStats),
    
    // 詳細資料 (供儲存使用)
    _metadata: {
      centerlineIds: state.selectedCenterlines.map(cl => cl.id),
      centerlineLength: centerlineLength,
      centerlineCount: centerlineCount,
      manualSegmentIds: state.selectedManualSegments.map(seg => seg.id),
      manualLength: manualLength,
      manualCount: manualCount
    }
  };
}
```

### 輔助函式

```javascript
/**
 * 根據圖層名稱取得對應的牆類型
 */
function getCategoryByLayer(layerName) {
  // 從 state.layerMappings 或 API 取得圖層對應
  // 如果有設定 TYPE,回傳 TYPE 名稱
  // 否則回傳 null
  
  const mapping = state.layerMappings?.find(m => m.dxf_layer === layerName);
  if (mapping && mapping.category_id) {
    const category = state.categories?.find(c => c.id === mapping.category_id);
    return category;
  }
  return null;
}
```

---

## 🖥️ UI 顯示規格

### 統計預覽面板

**顯示時機**: 只在點擊「統計選取範圍」後顯示

```html
<div id="statsPreview" style="...">
  <h4>📊 統計預覽</h4>
  
  <!-- 合併顯示總計 -->
  <div class="stats-total">
    <span>總計</span>
    <span>1050.75 m (55條)</span>
  </div>
  
  <!-- 分開顯示詳情 -->
  <div class="stats-detail">
    <div class="stats-row">
      <span>├─ 中心線</span>
      <span>1000.50 m (50條)</span>
    </div>
    <div class="stats-row">
      <span>└─ 手動加入</span>
      <span>50.25 m (5條)</span>
    </div>
  </div>
  
  <!-- 按圖層統計 -->
  <div class="stats-by-layer">
    <h5>按圖層統計</h5>
    <div class="layer-row">
      <span>A-WALL-150</span>
      <span>520.00 m (25條)</span>
    </div>
    <div class="layer-row">
      <span>A-WALL-180</span>
      <span>480.50 m (23條)</span>
    </div>
    <!-- ... -->
  </div>
</div>
```

---

## 🎹 鍵盤與滑鼠事件

### Canvas 事件綁定

```javascript
/**
 * Canvas 滑鼠點擊事件
 */
canvas.addEventListener('click', (e) => {
  const rect = canvas.getBoundingClientRect();
  const canvasX = e.clientX - rect.left;
  const canvasY = e.clientY - rect.top;
  const worldCoord = canvasToWorld(canvasX, canvasY);
  
  // 檢查是否按住 Ctrl
  if (e.ctrlKey) {
    // Ctrl + 點擊 → 手動加入模式
    const clickedSegment = findNearestSegment(worldCoord.x, worldCoord.y);
    if (clickedSegment) {
      handleCtrlClickSegment(clickedSegment);
    }
  } else {
    // 一般點擊 → 選取模式
    handleNormalClick(worldCoord.x, worldCoord.y);
  }
});

/**
 * Canvas 滑鼠拖曳事件 (框選)
 */
canvas.addEventListener('mouseup', (e) => {
  if (!state.isDragging) return;
  
  state.isDragging = false;
  
  const selectionBox = calculateSelectionBox();
  
  if (e.ctrlKey) {
    // Ctrl + 框選 → 批次加入
    const selectedSegments = findSegmentsInBox(selectionBox);
    handleCtrlBoxSelect(selectedSegments);
  } else {
    // 一般框選 → 選取統計範圍
    selectStatisticsRange(selectionBox);
  }
  
  state.selectionBox = null;
  render();
});
```

---

## 💾 資料庫儲存

### saved_stats 表結構

```sql
-- 新增欄位記錄手動加入資訊
ALTER TABLE saved_stats ADD COLUMN metadata TEXT;
```

### 儲存格式

```javascript
/**
 * 儲存統計結果
 */
async function saveStatsResult(name) {
  const stats = state.pendingStats;
  
  const data = {
    name: name,
    project_id: state.projectId,
    total_length: stats.summary.totalLength,
    total_length_m: stats.summary.totalLengthM,
    total_count: stats.summary.totalCount,
    layers: stats.layers,
    
    // 新增: 詳細記錄 (JSON 格式)
    metadata: JSON.stringify({
      centerline_ids: stats._metadata.centerlineIds,
      centerline_length: stats._metadata.centerlineLength,
      centerline_count: stats._metadata.centerlineCount,
      manual_segment_ids: stats._metadata.manualSegmentIds,
      manual_length: stats._metadata.manualLength,
      manual_count: stats._metadata.manualCount,
      created_at: new Date().toISOString()
    })
  };
  
  const response = await fetch(`/api/stats/save`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data)
  });
  
  // ...
}
```

---

## 🧪 測試案例

### 測試案例 1: 基本加入與移除

```
前置條件: 已計算中心線,有 5 條未配對線段

步驟:
1. Ctrl + 點擊線段 A → 加上紅框
2. Ctrl + 點擊線段 B → 加上紅框
3. Ctrl + 點擊線段 A → 移除紅框
4. 框選統計範圍 (包含線段 B)
5. 點擊「統計選取範圍」

預期結果:
- 只有線段 B 的長度被計入統計
- 線段 A 沒有被計入
```

### 測試案例 2: 批次框選

```
前置條件: 已計算中心線,有 10 條未配對線段

步驟:
1. Ctrl + 拖曳框選 (包含 8 條未配對線段 + 2 條已配對線段)
2. 檢查紅框標記

預期結果:
- 只有 8 條未配對線段加上紅框
- 2 條已配對線段被忽略
```

### 測試案例 3: 重新計算保留紅框

```
前置條件: 已計算中心線並加入 3 條紅框線段

步驟:
1. 選取新的線段範圍
2. 再次點擊「計算中心線」
3. 檢查紅框是否還在

預期結果:
- 中心線更新為新的計算結果
- 原本的 3 條紅框線段依然保留紅框
```

### 測試案例 4: 選取範圍統計

```
前置條件: 
- 已計算中心線 50 條
- 已加入紅框線段 10 條 (分散在不同位置)

步驟:
1. 框選統計範圍 (包含 30 條中心線 + 4 條紅框線段)
2. 點擊「統計選取範圍」

預期結果:
- 統計顯示:
  - 中心線: 30 條的長度
  - 手動加入: 4 條的長度
  - 總計: 34 條的總長度
- 範圍外的 6 條紅框線段不被計入
```

### 測試案例 5: 圖層與 TYPE 對應

```
前置條件:
- 圖層 "A-WALL-150" 對應到 TYPE "室內牆_15cm"
- 圖層 "A-WALL-180" 對應到 TYPE "室內牆_18cm"
- 已加入 2 條紅框線段:
  - 線段 X (來自 A-WALL-150)
  - 線段 Y (來自 A-WALL-180)

步驟:
1. 選取統計範圍 (包含這 2 條紅框線段)
2. 點擊「統計選取範圍」
3. 檢查按圖層統計結果

預期結果:
- 圖層統計顯示:
  - 室內牆_15cm: X 的長度
  - 室內牆_18cm: Y 的長度
```

---

## ⚠️ 注意事項與限制

### 1. 已配對線段無法加入
- 只有「未配對線段」可以加紅框
- 已經在中心線計算中的線段會被忽略
- 避免重複計算長度

### 2. 紅框是暫存標記
- 紅框不代表立即生效
- 只有在「統計選取範圍」時才真正計算
- 使用者可以隨時加入/移除紅框

### 3. 選取範圍的判定
- 線段的起點和終點都在框內才算選取
- 部分在框內不算 (避免誤選)

### 4. 重新計算的行為
- 重新計算會更新中心線
- 但不會清除紅框標記
- 紅框與計算是獨立的兩個概念

### 5. 圖層對應的優先順序
```
手動線段的圖層歸屬:
1. 優先使用 TYPE 對應 (如果有設定)
2. 否則使用線段原本的圖層名稱
```

---

## 📚 相關檔案

- **前端**: `static/index.html` (~5000 行)
- **後端 API**: `app/api/app.py`
  - `/api/projects/<id>/calculate-centerlines-from-selection` (計算中心線)
- **資料庫**: `app/data/database.py`
  - `saved_stats` 表 (統計結果)

---

## 🎯 實作優先順序

### Phase 1: 核心功能 (MVP)
- [ ] State 新增欄位
- [ ] Ctrl + 點擊加入紅框
- [ ] Ctrl + 框選批次加入
- [ ] 紅框視覺渲染
- [ ] 過濾已配對線段
- [ ] Toggle 移除紅框

### Phase 2: 統計整合
- [ ] 選取範圍包含紅框線段
- [ ] 計算統計資料
- [ ] 統計預覽面板顯示
- [ ] 按圖層分組統計
- [ ] TYPE 對應處理

### Phase 3: 資料持久化
- [ ] 資料庫 metadata 欄位
- [ ] 儲存詳細記錄
- [ ] 載入歷史統計時顯示手動部分

### Phase 4: 優化與測試
- [ ] 所有測試案例驗證
- [ ] 效能優化 (大量紅框線段)
- [ ] 邊界情況處理

---

## 💡 未來可能的擴充

1. **紅框線段列表面板**
   - 顯示所有已加入的紅框線段
   - 可以點擊定位到該線段
   - 可以批次移除

2. **紅框匯出/匯入**
   - 儲存紅框標記到檔案
   - 跨專案複用紅框設定

3. **智能建議**
   - 系統自動建議可能漏算的線段
   - 一鍵批次加入建議的線段

4. **紅框顏色自訂**
   - 讓使用者選擇標記顏色
   - 用不同顏色區分不同類型

---

**文件版本**: v1.0  
**最後更新**: 2026-01-05  
**狀態**: 規格確認完成,待實作
