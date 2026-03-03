/**
 * Excel Export Module
 * 匯出 Excel 牆量統計表含 Canvas 截圖
 *
 * Dependencies (globals defined in index.html before this script loads):
 *   state, getCoordinateScale, getCenterlineDisplayInfo, getSourcePairIds,
 *   findSegmentByIdLoose, getSegmentDisplayColor, showNotification
 */
(function (window) {
  'use strict';

  // ========== Private helpers ==========

  /**
   * 取得線段顏色（匯出用，強制深色模式）
   * @param {Object} seg - 線段物件
   * @returns {string} - 顏色 hex 字串
   */
  function getSegmentColorForExport(seg) {
    let color;

    if (seg.customTypeColor) {
      color = seg.customTypeColor;
    } else {
      const category = state.categories.find(function (c) { return c.id === seg.categoryId; });
      if (category) {
        color = category.color;
      } else if (state.layerColors && state.layerColors[seg.layer]) {
        color = state.layerColors[seg.layer];
      } else {
        color = "#e0e0e0";
      }
    }

    // 強制深色模式：太暗的顏色轉為淺灰
    try {
      var hex = color.startsWith("#") ? color.slice(1) : color;
      if (hex.length === 3) {
        hex = hex[0] + hex[0] + hex[1] + hex[1] + hex[2] + hex[2];
      }
      if (hex.length === 6) {
        var r = parseInt(hex.substring(0, 2), 16);
        var g = parseInt(hex.substring(2, 4), 16);
        var b = parseInt(hex.substring(4, 6), 16);
        var brightness = (r * 299 + g * 587 + b * 114) / 1000;
        if (brightness < 40) {
          return "#e0e0e0";
        }
      }
    } catch (e) {
      return "#e0e0e0";
    }

    return color;
  }

  /**
   * 離屏渲染線段（匯出用）
   */
  function renderSegmentsToOffscreen(offCtx, canvasH, segments, zoom, panX, panY, scale) {
    if (!segments || segments.length === 0) return;

    var segmentsWithColor = segments.map(function (seg) {
      return { seg: seg, color: getSegmentColorForExport(seg) };
    });
    segmentsWithColor.sort(function (a, b) { return a.color.localeCompare(b.color); });

    var BATCH_SIZE = 1000;
    offCtx.lineWidth = 1;
    offCtx.lineCap = "round";
    offCtx.lineJoin = "round";

    var currentColor = null;
    var currentPath = new Path2D();
    var count = 0;

    for (var i = 0; i < segmentsWithColor.length; i++) {
      var item = segmentsWithColor[i];
      var seg = item.seg;
      var color = item.color;

      if (color !== currentColor || count >= BATCH_SIZE) {
        if (currentColor && count > 0) {
          offCtx.strokeStyle = currentColor;
          offCtx.stroke(currentPath);
        }
        currentColor = color;
        currentPath = new Path2D();
        count = 0;
      }

      if (seg.vertices && seg.vertices.length >= 2) {
        for (var j = 0; j < seg.vertices.length; j++) {
          var vx = seg.vertices[j][0] * zoom * scale + panX;
          var vy = canvasH - (seg.vertices[j][1] * zoom * scale + panY);
          if (j === 0) currentPath.moveTo(vx, vy);
          else currentPath.lineTo(vx, vy);
        }
      } else {
        var x1 = seg.startX * zoom * scale + panX;
        var y1 = canvasH - (seg.startY * zoom * scale + panY);
        var x2 = seg.endX * zoom * scale + panX;
        var y2 = canvasH - (seg.endY * zoom * scale + panY);
        currentPath.moveTo(x1, y1);
        currentPath.lineTo(x2, y2);
      }
      count++;
    }

    if (currentColor && count > 0) {
      offCtx.strokeStyle = currentColor;
      offCtx.stroke(currentPath);
    }
  }

  /**
   * 離屏渲染中心線（匯出用）
   */
  function renderCenterlinesToOffscreen(offCtx, canvasH, centerlines, zoom, panX, panY, scale) {
    if (!centerlines || centerlines.length === 0) return;

    offCtx.lineWidth = 2;
    offCtx.lineCap = "round";
    offCtx.setLineDash([8, 4]);

    for (var i = 0; i < centerlines.length; i++) {
      var cl = centerlines[i];
      var color = '#06b6d4';
      try {
        var info = getCenterlineDisplayInfo(cl);
        if (info && info.color) color = info.color;
      } catch (e) {
        // fallback color
      }

      var sx = cl.start_x * zoom * scale + panX;
      var sy = canvasH - (cl.start_y * zoom * scale + panY);
      var ex = cl.end_x * zoom * scale + panX;
      var ey = canvasH - (cl.end_y * zoom * scale + panY);

      offCtx.strokeStyle = color;
      offCtx.beginPath();
      offCtx.moveTo(sx, sy);
      offCtx.lineTo(ex, ey);
      offCtx.stroke();
    }

    offCtx.setLineDash([]);
  }

  /**
   * 在離屏 canvas 上繪製圖例面板
   * @param {CanvasRenderingContext2D} offCtx
   * @param {Array} layers - [{layer, centerlineLengthM, color}]
   * @param {number} x - 左上角 X
   * @param {number} y - 左上角 Y
   * @param {number} maxWidth - 最大寬度
   */
  function drawLegendOnCanvas(offCtx, layers, x, y, maxWidth) {
    var lineHeight = 22;
    var swatchSize = 14;
    var maxH = 740; // 留一些底部空間
    var curY = y;

    // 標題
    offCtx.font = 'bold 14px sans-serif';
    offCtx.fillStyle = '#e0e0e0';
    offCtx.fillText('\u5716\u4f8b', x, curY + 14);  // 圖例
    curY += 22;

    // 分隔線
    offCtx.strokeStyle = '#444444';
    offCtx.lineWidth = 1;
    offCtx.setLineDash([]);
    offCtx.beginPath();
    offCtx.moveTo(x, curY);
    offCtx.lineTo(x + maxWidth, curY);
    offCtx.stroke();
    curY += 8;

    // 圖層項目
    for (var i = 0; i < layers.length; i++) {
      if (curY + lineHeight > maxH) {
        offCtx.font = '12px sans-serif';
        offCtx.fillStyle = '#e0e0e0';
        offCtx.fillText('...', x, curY + 12);
        break;
      }

      var layer = layers[i];
      var color = layer.color || '#e0e0e0';
      var name = layer.layer || layer.name || '';
      var length = layer.centerlineLengthM || 0;

      // 色塊
      offCtx.fillStyle = color;
      offCtx.fillRect(x, curY, swatchSize, swatchSize);
      offCtx.strokeStyle = '#666666';
      offCtx.lineWidth = 1;
      offCtx.setLineDash([]);
      offCtx.strokeRect(x, curY, swatchSize, swatchSize);

      // 文字
      offCtx.font = '12px sans-serif';
      offCtx.fillStyle = '#e0e0e0';
      var label = name + ' (' + length.toFixed(2) + 'm)';
      offCtx.fillText(label, x + swatchSize + 6, curY + 11, maxWidth - swatchSize - 10);

      curY += lineHeight;
    }

    // 中心線圖例項目
    if (curY + lineHeight <= maxH) {
      curY += 6;
      // 虛線樣本
      offCtx.strokeStyle = '#06b6d4';
      offCtx.lineWidth = 2;
      offCtx.setLineDash([8, 4]);
      offCtx.lineCap = 'round';
      offCtx.beginPath();
      offCtx.moveTo(x, curY + swatchSize / 2);
      offCtx.lineTo(x + swatchSize, curY + swatchSize / 2);
      offCtx.stroke();
      offCtx.setLineDash([]);

      // 文字
      offCtx.font = '12px sans-serif';
      offCtx.fillStyle = '#e0e0e0';
      offCtx.fillText('\u4e2d\u5fc3\u7dda', x + swatchSize + 6, curY + 11);  // 中心線
    }
  }

  // ========== Public API ==========

  /**
   * 為一筆統計紀錄擷取 canvas 截圖 (async)
   * @param {Object} statRecord - savedStats 中的一筆紀錄
   * @returns {Promise<string|null>} - base64 PNG 字串或 null
   */
  async function captureCanvasScreenshot(statRecord) {
    var W = 1200, H = 800, LEGEND_W = 240, PAD = 60;
    var DRAW_W = W - LEGEND_W;

    try {
      // 1. 取得該紀錄的圖層名稱集合
      var layerNames = new Set((statRecord.layers || []).map(function (l) { return l.layer || l.name || ''; }));
      if (layerNames.size === 0) return null;

      // 2. 過濾中心線：只保留 layer 匹配的
      var clFiltered = (state.centerlines || []).filter(function (cl) {
        try {
          var info = getCenterlineDisplayInfo(cl);
          return info && layerNames.has(info.layer);
        } catch (e) {
          return false;
        }
      });

      if (clFiltered.length === 0) return null;

      // 3. 收集來源線段 ID
      var sourceSegIds = new Set();
      for (var ci = 0; ci < clFiltered.length; ci++) {
        var pairIds = getSourcePairIds(clFiltered[ci]);
        if (pairIds) {
          if (pairIds[0]) sourceSegIds.add(String(pairIds[0]));
          if (pairIds[1]) sourceSegIds.add(String(pairIds[1]));
        }
      }

      // 4. 過濾線段
      var segFiltered = (state.segments || []).filter(function (s) { return sourceSegIds.has(String(s.id)); });

      // 5. 計算 bounding box (世界座標)
      var minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;

      for (var ci2 = 0; ci2 < clFiltered.length; ci2++) {
        var cl = clFiltered[ci2];
        if (cl.start_x < minX) minX = cl.start_x;
        if (cl.end_x < minX) minX = cl.end_x;
        if (cl.start_x > maxX) maxX = cl.start_x;
        if (cl.end_x > maxX) maxX = cl.end_x;
        if (cl.start_y < minY) minY = cl.start_y;
        if (cl.end_y < minY) minY = cl.end_y;
        if (cl.start_y > maxY) maxY = cl.start_y;
        if (cl.end_y > maxY) maxY = cl.end_y;
      }

      for (var si = 0; si < segFiltered.length; si++) {
        var seg = segFiltered[si];
        if (seg.vertices && seg.vertices.length >= 2) {
          for (var vi = 0; vi < seg.vertices.length; vi++) {
            var v = seg.vertices[vi];
            if (v[0] < minX) minX = v[0];
            if (v[0] > maxX) maxX = v[0];
            if (v[1] < minY) minY = v[1];
            if (v[1] > maxY) maxY = v[1];
          }
        } else {
          if (seg.startX < minX) minX = seg.startX;
          if (seg.endX < minX) minX = seg.endX;
          if (seg.startX > maxX) maxX = seg.startX;
          if (seg.endX > maxX) maxX = seg.endX;
          if (seg.startY < minY) minY = seg.startY;
          if (seg.endY < minY) minY = seg.endY;
          if (seg.startY > maxY) maxY = seg.startY;
          if (seg.endY > maxY) maxY = seg.endY;
        }
      }

      if (!isFinite(minX) || !isFinite(minY)) return null;

      // 6. 計算 zoom-to-fit
      var scale = getCoordinateScale(state.insunits);
      var contentW = (maxX - minX) * scale;
      var contentH = (maxY - minY) * scale;
      var fitZoom = Math.min(
        (DRAW_W - PAD * 2) / Math.max(contentW, 0.001),
        (H - PAD * 2) / Math.max(contentH, 0.001)
      );
      var zoom = Math.max(0.001, Math.min(100, fitZoom));
      var centerX = (minX + maxX) / 2;
      var centerY = (minY + maxY) / 2;
      var panX = DRAW_W / 2 - centerX * zoom * scale;
      var panY = H / 2 - centerY * zoom * scale;

      // 7. 建立離屏 canvas
      var offCanvas = document.createElement('canvas');
      offCanvas.width = W;
      offCanvas.height = H;
      var offCtx = offCanvas.getContext('2d');

      // 8. 深色背景
      offCtx.fillStyle = '#000000';
      offCtx.fillRect(0, 0, W, H);

      // 9. 渲染線段與中心線
      offCtx.save();
      offCtx.beginPath();
      offCtx.rect(0, 0, DRAW_W, H);
      offCtx.clip();
      renderSegmentsToOffscreen(offCtx, H, segFiltered, zoom, panX, panY, scale);
      renderCenterlinesToOffscreen(offCtx, H, clFiltered, zoom, panX, panY, scale);
      offCtx.restore();

      // 10. 繪圖區與圖例區分隔線
      offCtx.strokeStyle = '#333333';
      offCtx.lineWidth = 1;
      offCtx.setLineDash([]);
      offCtx.beginPath();
      offCtx.moveTo(DRAW_W, 0);
      offCtx.lineTo(DRAW_W, H);
      offCtx.stroke();

      // 11. 繪製圖例
      var legendLayers = (statRecord.layers || []).map(function (l) {
        return {
          layer: l.layer || l.name || '',
          centerlineLengthM: l.centerlineLengthM || 0,
          color: l.color || '#e0e0e0'
        };
      });
      drawLegendOnCanvas(offCtx, legendLayers, DRAW_W + 16, 30, LEGEND_W - 32);

      // 12. 回傳 base64
      return offCanvas.toDataURL('image/png').split(',')[1];
    } catch (e) {
      console.warn('captureCanvasScreenshot error:', e);
      return null;
    }
  }

  /**
   * 匯出所有紀錄為 Excel 檔案
   */
  async function exportToExcel() {
    var stats = state.savedStats || [];
    if (!stats.length) {
      alert('\u6c92\u6709\u53ef\u532f\u51fa\u7684\u7d00\u9304');  // 沒有可匯出的紀錄
      return;
    }

    // Build project name map from state.projects
    var projectNameMap = {};
    (state.projects || []).forEach(function (p) {
      projectNameMap[String(p.id)] = p.name || p.building_code || String(p.id);
    });

    var btn = document.getElementById('sidebarExcelBtn');
    if (btn) {
      btn.style.opacity = '0.5';
      btn.style.pointerEvents = 'none';
    }

    try {
      // Capture screenshots for each stat record
      var records = [];
      for (var i = 0; i < stats.length; i++) {
        var stat = stats[i];
        if (typeof showNotification === 'function') {
          showNotification('\u6b63\u5728\u64f7\u53d6\u622a\u5716 (' + (i + 1) + '/' + stats.length + ')...', 'info');  // 正在擷取截圖
        }

        var screenshot = null;
        try {
          screenshot = await captureCanvasScreenshot(stat);
        } catch (e) {
          console.warn('Screenshot capture failed for record', stat.name, e);
        }

        records.push({
          name: stat.name || '\u672a\u547d\u540d\u7d00\u9304',  // 未命名紀錄
          projectId: stat.projectId ? String(stat.projectId) : null,
          projectName: stat.projectId
            ? (projectNameMap[String(stat.projectId)] || String(stat.projectId))
            : 'Recents',
          screenshot: screenshot,
          layers: (stat.layers || []).map(function (l) {
            return {
              layer: l.layer || l.name || '',
              centerlineLengthM: l.centerlineLengthM || 0,
              category: l.category || null,
              color: l.color || null
            };
          })
        });
      }

      if (typeof showNotification === 'function') {
        showNotification('\u6b63\u5728\u7522\u751f Excel \u6a94\u6848...', 'info');  // 正在產生 Excel 檔案
      }

      var res = await fetch('/api/export/excel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ records: records })
      });

      if (!res.ok) {
        var err = await res.json().catch(function () { return {}; });
        alert('\u532f\u51fa\u5931\u6557: ' + (err.error || res.status));  // 匯出失敗
        return;
      }

      var cd = res.headers.get('Content-Disposition') || '';
      var match = cd.match(/filename[^;=\n]*=((['"]).*?\2|[^;\n]*)/);
      var filename = match ? match[1].replace(/['"]/g, '') : 'wall_export.xlsx';

      var blob = await res.blob();
      var url = URL.createObjectURL(blob);
      var a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      if (typeof showNotification === 'function') {
        showNotification('Excel \u532f\u51fa\u5b8c\u6210', 'success');  // Excel 匯出完成
      }
    } catch (e) {
      alert('\u532f\u51fa\u5931\u6557: ' + e.message);  // 匯出失敗
    } finally {
      if (btn) {
        btn.style.opacity = '';
        btn.style.pointerEvents = '';
      }
    }
  }

  // Expose public API
  window.captureCanvasScreenshot = captureCanvasScreenshot;
  window.exportToExcel = exportToExcel;

})(window);
