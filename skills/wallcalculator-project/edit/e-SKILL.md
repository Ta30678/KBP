# 手動加入計算線段 - 快速實作清單

## 🎯 核心邏輯速查

**紅框 = 暫存標記** (如果被選入統計範圍,這條要算進去)  
**計算 ≠ 統計** (兩者分離,重新計算不清除紅框)  
**只統計範圍內的紅框** (不是全部紅框都計入)

---

## ✅ 需要修改的位置

### 1. State 新增欄位 (約第 300 行)

```javascript
const state = {
  // ... 原有欄位 ...
  
  // ========== 新增 ==========
  uncoveredSegmentIds: new Set(),        // 未配對線段 ID
  manuallyAddedSegmentIds: new Set(),    // 紅框線段 ID (快速查詢)
  manuallyAddedSegments: [],             // 紅框線段完整資料
  selectedManualSegments: [],            // 選取範圍內的紅框線段
};
```

---

### 2. 計算中心線時記錄未配對線段 (約第 2600 行)

**在 `calculateCenterlines()` 函式中新增**:

```javascript
async function calculateCenterlines() {
  // ... 原有程式碼 ...
  
  const result = await response.json();
  
  // ========== 新增 ==========
  // 記錄未配對線段 ID
  if (result.uncovered_segments) {
    state.uncoveredSegmentIds = new Set(
      result.uncovered_segments.map(seg => seg.id)
    );
  }
  
  // ⚠️ 注意:不清除紅框
  // state.manuallyAddedSegments 保持不變
  
  // ... 原有程式碼 ...
}
```

---

### 3. Canvas 點擊事件處理 (約第 3500 行)

**修改 Canvas click 事件**:

```javascript
canvas.addEventListener('click', (e) => {
  const rect = canvas.getBoundingClientRect();
  const canvasX = e.clientX - rect.left;
  const canvasY = e.clientY - rect.top;
  const worldCoord = canvasToWorld(canvasX, canvasY);

  // ========== 新增 Ctrl 判斷 ==========
  if (e.ctrlKey) {
    // Ctrl + 點擊 → 手動加入模式
    handleCtrlClickSegment(worldCoord.x, worldCoord.y);
    return;
  }

  // 一般點擊邏輯
  // ... 原有程式碼 ...
});
```

---

### 4. 新增 Ctrl + 點擊處理函式 (約第 3600 行後插入)

```javascript
/**
 * 處理 Ctrl + 點擊線段
 */
function handleCtrlClickSegment(worldX, worldY) {
  // 1. 找到最近的線段
  const threshold = 10 / state.scale;
  const clickedSegment = findNearestSegment(worldX, worldY, threshold);
  
  if (!clickedSegment) return;
  
  // 2. 檢查是否為未配對線段
  if (!state.uncoveredSegmentIds.has(clickedSegment.id)) {
    console.log('[handleCtrlClick] 已配對線段,忽略');
    return;
  }
  
  // 3. Toggle 行為
  const index = state.manuallyAddedSegments.findIndex(
    s => s.id === clickedSegment.id
  );
  
  if (index >= 0) {
    // 已有紅框 → 移除
    state.manuallyAddedSegments.splice(index, 1);
    state.manuallyAddedSegmentIds.delete(clickedSegment.id);
    console.log('[handleCtrlClick] 移除紅框:', clickedSegment.id);
  } else {
    // 沒有紅框 → 加入
    state.manuallyAddedSegments.push(clickedSegment);
    state.manuallyAddedSegmentIds.add(clickedSegment.id);
    console.log('[handleCtrlClick] 加入紅框:', clickedSegment.id);
  }
  
  render();
}

/**
 * 找到最近的線段
 */
function findNearestSegment(worldX, worldY, threshold) {
  let closestSegment = null;
  let minDistance = threshold;
  
  state.allSegments.forEach(seg => {
    const dist = distanceToLineSegment(
      worldX, worldY,
      seg.startX, seg.startY,
      seg.endX, seg.endY
    );
    
    if (dist < minDistance) {
      minDistance = dist;
      closestSegment = seg;
    }
  });
  
  return closestSegment;
}

/**
 * 計算點到線段的最短距離
 */
function distanceToLineSegment(px, py, x1, y1, x2, y2) {
  const A = px - x1, B = py - y1;
  const C = x2 - x1, D = y2 - y1;
  const dot = A * C + B * D;
  const lenSq = C * C + D * D;
  const param = lenSq !== 0 ? dot / lenSq : -1;

  let xx, yy;
  if (param < 0) {
    xx = x1; yy = y1;
  } else if (param > 1) {
    xx = x2; yy = y2;
  } else {
    xx = x1 + param * C;
    yy = y1 + param * D;
  }

  const dx = px - xx, dy = py - yy;
  return Math.sqrt(dx * dx + dy * dy);
}
```

---

### 5. Canvas 框選事件處理 (約第 3700 行)

**修改 mouseup 事件 (框選完成)**:

```javascript
canvas.addEventListener('mouseup', (e) => {
  if (!state.isDragging) return;
  
  state.isDragging = false;
  
  const selectionBox = calculateSelectionBox();
  
  // ========== 新增 Ctrl 判斷 ==========
  if (e.ctrlKey) {
    // Ctrl + 框選 → 批次加入紅框
    handleCtrlBoxSelect(selectionBox);
  } else {
    // 一般框選 → 選取統計範圍
    selectStatisticsRange(selectionBox);
  }
  
  state.selectionBox = null;
  render();
});
```

---

### 6. 新增 Ctrl + 框選處理函式 (插入)

```javascript
/**
 * 處理 Ctrl + 框選
 */
function handleCtrlBoxSelect(box) {
  // 1. 找出框內的所有線段
  const segmentsInBox = state.allSegments.filter(seg => 
    isSegmentInBox(seg, box)
  );
  
  // 2. 過濾:只保留未配對線段
  const uncoveredSegments = segmentsInBox.filter(seg => 
    state.uncoveredSegmentIds.has(seg.id)
  );
  
  console.log(`[handleCtrlBoxSelect] 框內線段: ${segmentsInBox.length}, 未配對: ${uncoveredSegments.length}`);
  
  // 3. 批次加入紅框 (避免重複)
  uncoveredSegments.forEach(seg => {
    if (!state.manuallyAddedSegmentIds.has(seg.id)) {
      state.manuallyAddedSegments.push(seg);
      state.manuallyAddedSegmentIds.add(seg.id);
    }
  });
  
  render();
}

/**
 * 判斷線段是否在框內
 */
function isSegmentInBox(seg, box) {
  // 起點和終點都在框內才算
  const startInBox = (
    seg.startX >= box.minX && seg.startX <= box.maxX &&
    seg.startY >= box.minY && seg.startY <= box.maxY
  );
  
  const endInBox = (
    seg.endX >= box.minX && seg.endX <= box.maxX &&
    seg.endY >= box.minY && seg.endY <= box.maxY
  );
  
  return startInBox && endInBox;
}
```

---

### 7. 修改選取統計範圍邏輯 (約第 3800 行)

**更新 `selectStatisticsRange()` 函式**:

```javascript
/**
 * 選取統計範圍 (框選完成)
 */
function selectStatisticsRange(box) {
  // 1. 選取範圍內的中心線
  state.selectedCenterlines = (state.tempCenterlines || []).filter(cl => 
    isCenterlineInBox(cl, box)
  );
  
  // ========== 新增 ==========
  // 2. 選取範圍內的紅框線段
  state.selectedManualSegments = state.manuallyAddedSegments.filter(seg => 
    isSegmentInBox(seg, box)
  );
  
  console.log(`[selectStatisticsRange] 選取中心線: ${state.selectedCenterlines.length}, 紅框線段: ${state.selectedManualSegments.length}`);
  
  render();
}

/**
 * 判斷中心線是否在框內
 */
function isCenterlineInBox(cl, box) {
  const startInBox = (
    cl.start_x >= box.minX && cl.start_x <= box.maxX &&
    cl.start_y >= box.minY && cl.start_y <= box.maxY
  );
  
  const endInBox = (
    cl.end_x >= box.minX && cl.end_x <= box.maxX &&
    cl.end_y >= box.minY && cl.end_y <= box.maxY
  );
  
  return startInBox && endInBox;
}
```

---

### 8. render() 函式新增紅框繪製 (約第 4000 行)

**在 render() 函式中新增**:

```javascript
function render() {
  // ... 原有繪製邏輯 ...
  
  // ========== 新增:繪製紅框線段 ==========
  renderManuallyAddedSegments(ctx);
  
  // ... 其他繪製邏輯 ...
}

/**
 * 繪製紅框線段
 */
function renderManuallyAddedSegments(ctx) {
  if (!state.manuallyAddedSegments || state.manuallyAddedSegments.length === 0) {
    return;
  }
  
  state.manuallyAddedSegments.forEach(seg => {
    const start = worldToCanvas(seg.startX, seg.startY);
    const end = worldToCanvas(seg.endX, seg.endY);
    
    // 1. 繪製原始線段 (保持原色)
    ctx.beginPath();
    ctx.moveTo(start.x, start.y);
    ctx.lineTo(end.x, end.y);
    ctx.strokeStyle = getLayerColor(seg.layer) || '#666';
    ctx.lineWidth = 1;
    ctx.stroke();
    
    // 2. 繪製紅色外框
    ctx.beginPath();
    ctx.moveTo(start.x, start.y);
    ctx.lineTo(end.x, end.y);
    ctx.strokeStyle = '#ef4444'; // 紅色
    ctx.lineWidth = 3;
    ctx.globalAlpha = 0.6;
    ctx.stroke();
    ctx.globalAlpha = 1.0;
  });
}
```

---

### 9. 修改統計計算函式 (約第 2800 行)

**更新 `calculateStatsFromSelection()` 函式**:

```javascript
function calculateStatsFromSelection() {
  // 1. 中心線長度
  const centerlineLength = state.selectedCenterlines.reduce(
    (sum, cl) => sum + (cl.length || 0), 0
  );
  
  // ========== 新增 ==========
  // 2. 手動線段長度 (只計算選取範圍內的)
  const manualLength = state.selectedManualSegments.reduce(
    (sum, seg) => sum + (seg.length || 0), 0
  );
  
  // 3. 合併計算
  const totalLength = centerlineLength + manualLength;
  const totalCount = state.selectedCenterlines.length + 
                     state.selectedManualSegments.length;
  
  // 4. 按圖層分組
  const layerStats = {};
  
  // 4.1 中心線按圖層
  state.selectedCenterlines.forEach(cl => {
    const layer = cl.layer || 'Unknown';
    if (!layerStats[layer]) {
      layerStats[layer] = { layer, length: 0, count: 0 };
    }
    layerStats[layer].length += cl.length || 0;
    layerStats[layer].count++;
  });
  
  // ========== 新增 ==========
  // 4.2 手動線段按圖層 (遵循 TYPE 設定)
  state.selectedManualSegments.forEach(seg => {
    const originalLayer = seg.layer || 'Unknown';
    
    // 檢查 TYPE 對應
    const mappedCategory = getCategoryByLayer(originalLayer);
    const displayLayer = mappedCategory ? mappedCategory.name : originalLayer;
    
    if (!layerStats[displayLayer]) {
      layerStats[displayLayer] = { layer: displayLayer, length: 0, count: 0 };
    }
    layerStats[displayLayer].length += seg.length || 0;
    layerStats[displayLayer].count++;
  });
  
  // 轉換為公尺
  Object.values(layerStats).forEach(stat => {
    stat.lengthM = stat.length / 1000;
  });
  
  return {
    summary: {
      totalLength: totalLength,
      totalLengthM: totalLength / 1000,
      totalCount: totalCount
    },
    layers: Object.values(layerStats),
    
    // ========== 新增:詳細記錄 ==========
    _metadata: {
      centerlineIds: state.selectedCenterlines.map(cl => cl.id),
      centerlineLength: centerlineLength,
      centerlineCount: state.selectedCenterlines.length,
      manualSegmentIds: state.selectedManualSegments.map(seg => seg.id),
      manualLength: manualLength,
      manualCount: state.selectedManualSegments.length
    }
  };
}
```

---

### 10. 修改統計預覽顯示 (約第 2900 行)

**更新 `showStatsPreview()` 函式** (在「統計選取範圍」時顯示):

```javascript
function showStatsPreview(stats) {
  const previewEl = document.getElementById("statsPreview");
  if (!previewEl) return;

  let html = "<div style='padding: 12px;'>";
  html += "<h4>📊 統計預覽</h4>";

  // 合併顯示總計
  html += `
    <div style="font-size: 16px; font-weight: 600; margin: 12px 0;">
      總計: ${stats.summary.totalLengthM.toFixed(2)} m (${stats.summary.totalCount}條)
    </div>
  `;

  // ========== 新增:分開顯示詳情 ==========
  if (stats._metadata) {
    html += "<div style='font-size: 13px; color: var(--text-secondary); margin-left: 8px;'>";
    html += `<div>├─ 中心線: ${(stats._metadata.centerlineLength / 1000).toFixed(2)} m (${stats._metadata.centerlineCount}條)</div>`;
    html += `<div>└─ 手動加入: ${(stats._metadata.manualLength / 1000).toFixed(2)} m (${stats._metadata.manualCount}條)</div>`;
    html += "</div>";
  }

  // 按圖層統計
  html += "<div style='margin-top: 16px;'><h5>按圖層統計</h5>";
  stats.layers.forEach(layer => {
    html += `
      <div style='display: flex; justify-content: space-between; padding: 4px 0;'>
        <span>${layer.layer}</span>
        <span>${layer.lengthM.toFixed(2)} m (${layer.count}條)</span>
      </div>
    `;
  });
  html += "</div></div>";

  previewEl.innerHTML = html;
}
```

---

## 🧪 測試檢查清單

### 基本功能測試
- [ ] Ctrl + 點擊未配對線段 → 加上紅框
- [ ] Ctrl + 再次點擊紅框線段 → 移除紅框
- [ ] Ctrl + 點擊已配對線段 → 忽略(不加紅框)
- [ ] Ctrl + 框選多條線段 → 只有未配對線段加紅框

### 統計功能測試
- [ ] 框選包含中心線和紅框線段 → 兩者都被選取
- [ ] 點擊「統計選取範圍」→ 顯示合併的總長度
- [ ] 統計預覽顯示分開的中心線和手動加入長度
- [ ] 按圖層統計正確 (遵循 TYPE 設定)

### 重新計算測試
- [ ] 加入紅框後重新計算 → 紅框保留
- [ ] 紅框線段的 ID 記錄正確

### 邊界測試
- [ ] 沒有未配對線段時 Ctrl + 點擊 → 不報錯
- [ ] 選取範圍不包含任何紅框 → 統計正常
- [ ] 所有線段都有紅框 → 統計正常

---

## ⚠️ 常見問題排查

### 問題 1: Ctrl + 點擊沒反應
**檢查**:
- `state.uncoveredSegmentIds` 是否有值?
- `findNearestSegment()` 是否正確找到線段?
- Console 有沒有錯誤訊息?

### 問題 2: 紅框沒顯示
**檢查**:
- `renderManuallyAddedSegments()` 是否在 `render()` 中被呼叫?
- `state.manuallyAddedSegments` 是否有資料?
- Canvas 繪製順序是否正確?

### 問題 3: 統計長度不對
**檢查**:
- `state.selectedManualSegments` 是否正確過濾?
- `calculateStatsFromSelection()` 的計算邏輯是否正確?
- Console 列印中間結果確認數值

### 問題 4: 重新計算後紅框消失
**檢查**:
- `calculateCenterlines()` 是否誤清除了 `state.manuallyAddedSegments`?
- 確認沒有 `state.manuallyAddedSegments = []` 這行

---

## 🎯 實作順序建議

1. **先實作 State 和基本邏輯** (步驟 1-4)
2. **實作視覺渲染** (步驟 8)
3. **測試單點加入/移除**
4. **實作框選功能** (步驟 5-7)
5. **測試批次加入**
6. **實作統計整合** (步驟 9-10)
7. **完整測試所有情境**

---

**預估時間**: 60-90 分鐘  
**難度**: ⭐⭐⭐⭐ (中高)
