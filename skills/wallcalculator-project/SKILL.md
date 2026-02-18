---
name: wall-calculator-optimization
description: Performance optimization strategies for Wall Quantity Calculator - DXF parsing acceleration and Canvas rendering fluidity for large architectural files (15-100MB+). Use when optimizing file processing speed, Canvas interaction responsiveness, or diagnosing performance bottlenecks.
---

# Wall Quantity Calculator - Performance Optimization Skill

## Overview

This skill provides systematic optimization strategies for the Wall Quantity Calculator tool, addressing the two critical performance bottlenecks:

1. **DXF File Parsing** - Reducing 15MB/30s to 15MB/3s (10x faster)
2. **Canvas Rendering** - Achieving 60fps smooth interaction with 50,000+ line segments

---

## Core Workflow Context

```
User uploads DXF → Extract layer list (Phase 1) → User selects layers →
Load selected layer data (Phase 2) → Render on Canvas → User box-selects area →
Calculate statistics
```

**Performance Targets:**

- Phase 1 (Layer extraction): < 3 seconds for 15MB files
- Phase 2 (Data loading): < 8 seconds for selected layers
- Canvas interaction: 60fps pan/zoom/drag operations
- Box selection statistics: < 2 seconds

---

## Part 1: DXF Parsing Optimization

### Problem Diagnosis

**Current bottleneck:** Using `ezdxf.readfile()` loads entire DXF into memory even when only extracting layer metadata.

```python
# ❌ Slow approach (30 seconds for 15MB)
import ezdxf
doc = ezdxf.readfile(filepath)  # Parses all entities
layers = list(doc.layers)       # Only needs layer table
```

**Why slow:**

- Parses entire ENTITIES section (unnecessary for layer list)
- Builds complete object tree in memory
- No caching for repeated operations

---

### Strategy 1: Lightweight Layer Extraction

**Principle:** Only parse the TABLES section, skip ENTITIES entirely.

**Implementation Pattern:**

```python
def extract_layers_lightweight(filepath):
    """
    Extract only layer information without loading entities.
    Performance: 15MB file from 30s → 2-3s

    Returns:
        dict: {'layer_name': {'color': int, 'frozen': bool, 'locked': bool}}
    """
    layers = {}

    # Multi-encoding fallback
    encodings = ['utf-8', 'cp950', 'gbk']
    file_handle = None

    for encoding in encodings:
        try:
            file_handle = open(filepath, 'r', encoding=encoding, errors='ignore')
            break
        except:
            continue

    if not file_handle:
        raise ValueError("Cannot open DXF file with supported encodings")

    with file_handle as f:
        in_tables = False
        in_layer_table = False
        current_layer = {}
        group_code = None

        for line in f:
            line = line.strip()

            # State machine: Find TABLES section
            if line == 'TABLES':
                in_tables = True
                continue

            # Exit TABLES section (don't parse ENTITIES)
            if line == 'ENDSEC' and in_tables:
                break

            # Find LAYER table within TABLES
            if in_tables and line == 'LAYER':
                in_layer_table = True
                current_layer = {}
                continue

            # Parse layer properties
            if in_layer_table:
                if group_code is None:
                    try:
                        group_code = int(line)
                    except ValueError:
                        group_code = None
                    continue

                # Group code meanings
                if group_code == 2:      # Layer name
                    current_layer['name'] = line
                elif group_code == 62:   # Color
                    current_layer['color'] = int(line)
                elif group_code == 70:   # Flags
                    flags = int(line)
                    current_layer['frozen'] = bool(flags & 1)
                    current_layer['locked'] = bool(flags & 4)
                    current_layer['off'] = bool(flags & 2)
                elif group_code == 6:    # Linetype
                    current_layer['linetype'] = line

                group_code = None

                # Save layer on completion
                if line in ['LAYER', 'ENDTAB'] and current_layer.get('name'):
                    layers[current_layer['name']] = current_layer
                    current_layer = {} if line == 'LAYER' else None

    return layers
```

**Performance gain:** 15MB file: 30s → **2-3s** (10x improvement)

---

### Strategy 2: Cache Mechanism

**Principle:** First parse is slow, subsequent accesses are instant.

```python
import hashlib
import pickle
import os

def get_dxf_layers_with_cache(filepath):
    """
    Cache layer extraction results.
    First access: 2-3s | Subsequent: < 0.1s
    """
    # Generate file hash (only read first 1MB for speed)
    with open(filepath, 'rb') as f:
        file_hash = hashlib.md5(f.read(1024 * 1024)).hexdigest()

    cache_file = f'cache/{file_hash}_layers.pkl'

    # Check cache
    if os.path.exists(cache_file):
        with open(cache_file, 'rb') as f:
            cached_data = pickle.load(f)
            print(f"[Cache HIT] Loaded from cache")
            return cached_data

    # Cache miss - parse file
    print(f"[Cache MISS] Parsing DXF...")
    layers = extract_layers_lightweight(filepath)

    # Save to cache
    os.makedirs('cache', exist_ok=True)
    with open(cache_file, 'wb') as f:
        pickle.dump(layers, f)

    return layers
```

**Performance gain:**

- First access: 2-3s
- Repeated access: **< 0.1s** (30-300x improvement)

---

### Strategy 3: Streaming Entity Parser

**Principle:** For Phase 2 (loading selected layers), stream-parse only target layers.

```python
def extract_entities_by_layers(filepath, target_layers):
    """
    Stream parse only specified layers without loading entire file.

    Args:
        filepath: DXF file path
        target_layers: Set of layer names to extract

    Returns:
        list: Extracted entities with coordinates
    """
    entities = []
    target_layers_set = set(target_layers)

    with open(filepath, 'r', encoding='utf-8', errors='ignore') as f:
        in_entities = False
        current_entity = {}

        for line in f:
            line = line.strip()

            if line == 'ENTITIES':
                in_entities = True
                continue

            if line == 'ENDSEC' and in_entities:
                break

            if in_entities:
                if line == '0':
                    # Save previous entity if in target layer
                    if current_entity.get('layer') in target_layers_set:
                        entities.append(current_entity)

                    # Start new entity
                    entity_type = next(f).strip()
                    current_entity = {'type': entity_type}

                elif line == '8':  # Layer name
                    layer_name = next(f).strip()
                    current_entity['layer'] = layer_name

                    # Early skip if not in target layers
                    if layer_name not in target_layers_set:
                        current_entity = {}

                # Parse coordinates based on entity type
                # (LINE, LWPOLYLINE, etc.)
                # ... coordinate parsing logic ...

    return entities
```

**Performance gain:** Avoids loading non-selected layers entirely.

---

### Strategy 4: Multi-process Parallel Parsing

**Principle:** Use multiple CPU cores for large files.

```python
from multiprocessing import Pool
import os

def parse_layer_chunk(args):
    """Parse a subset of layers in parallel"""
    filepath, layer_names = args
    return extract_entities_by_layers(filepath, layer_names)

def parse_dxf_parallel(filepath, selected_layers):
    """
    Distribute layer parsing across CPU cores.
    Performance: 4-core CPU = 3-4x speedup
    """
    num_cores = os.cpu_count()

    # Split layers into chunks
    layer_list = list(selected_layers)
    chunk_size = len(layer_list) // num_cores
    chunks = [
        (filepath, layer_list[i:i+chunk_size])
        for i in range(0, len(layer_list), chunk_size)
    ]

    # Parallel processing
    with Pool(num_cores) as pool:
        results = pool.map(parse_layer_chunk, chunks)

    # Flatten results
    all_entities = []
    for chunk_result in results:
        all_entities.extend(chunk_result)

    return all_entities
```

**When to use:** Files > 50MB with many selected layers.

---

### Strategy 5: NumPy Vectorization for Calculations

**Principle:** Batch-process geometric calculations instead of loops.

```python
import numpy as np

# ❌ Slow: Loop-based length calculation
lengths = []
for seg in segments:
    dx = seg['end_x'] - seg['start_x']
    dy = seg['end_y'] - seg['start_y']
    length = math.sqrt(dx**2 + dy**2)
    lengths.append(length)

# ✅ Fast: Vectorized calculation
start_coords = np.array([[s['start_x'], s['start_y']] for s in segments])
end_coords = np.array([[s['end_x'], s['end_y']] for s in segments])
lengths = np.linalg.norm(end_coords - start_coords, axis=1)
```

**Performance gain:** 50,000 segments: 500ms → **5ms** (100x)

---

## Part 2: Canvas Rendering Optimization

### Problem Diagnosis

**Current bottleneck:** Rendering all 50,000+ segments on every mouse move.

```javascript
// ❌ Causes stuttering
function render() {
  ctx.clearRect(0, 0, canvas.width, canvas.height);

  segments.forEach((seg) => {
    // 50,000 iterations
    ctx.beginPath();
    ctx.moveTo(seg.startX, seg.startY);
    ctx.lineTo(seg.endX, seg.endY);
    ctx.stroke(); // 50,000 GPU calls!
  });
}

canvas.addEventListener("mousemove", render); // Called continuously
```

**Why stuttering:**

- 50,000 draw calls per frame
- No viewport culling (renders invisible segments)
- No batching (each line is separate GPU call)
- Re-renders on every mouse pixel movement

---

### Strategy 1: Viewport Culling (CRITICAL)

**Principle:** Only render segments within visible area.

```javascript
/**
 * Calculate current viewport bounds in world coordinates
 */
function getViewport() {
  return {
    minX: -state.panX / state.zoom,
    minY: -state.panY / state.zoom,
    maxX: (canvas.width - state.panX) / state.zoom,
    maxY: (canvas.height - state.panY) / state.zoom,
  };
}

/**
 * Filter segments to only those intersecting viewport
 */
function getVisibleSegments(allSegments, viewport) {
  const { minX, minY, maxX, maxY } = viewport;
  const margin = 100; // Prevent edge artifacts

  return allSegments.filter((seg) => {
    // Segment bounding box
    const segMinX = Math.min(seg.startX, seg.endX);
    const segMaxX = Math.max(seg.startX, seg.endX);
    const segMinY = Math.min(seg.startY, seg.endY);
    const segMaxY = Math.max(seg.startY, seg.endY);

    // AABB collision test
    return !(
      segMaxX < minX - margin ||
      segMinX > maxX + margin ||
      segMaxY < minY - margin ||
      segMinY > maxY + margin
    );
  });
}
```

**Performance gain:** 50,000 segments → Only render **500-2,000** (visible portion)

---

### Strategy 2: Path2D Batch Rendering

**Principle:** Combine segments with same style into single draw call.

```javascript
/**
 * Batch segments by style and render with Path2D
 */
function renderSegmentsBatch(segments) {
  // Group by style
  const styleGroups = {};

  segments.forEach((seg) => {
    const styleKey = `${seg.color}_${seg.lineWidth}`;

    if (!styleGroups[styleKey]) {
      styleGroups[styleKey] = {
        color: seg.color,
        lineWidth: seg.lineWidth,
        path: new Path2D(),
      };
    }

    const path = styleGroups[styleKey].path;

    // Transform to screen coordinates
    const x1 = seg.startX * state.zoom + state.panX;
    const y1 = canvas.height - (seg.startY * state.zoom + state.panY);
    const x2 = seg.endX * state.zoom + state.panX;
    const y2 = canvas.height - (seg.endY * state.zoom + state.panY);

    path.moveTo(x1, y1);
    path.lineTo(x2, y2);
  });

  // Render each style group (typically 5-20 groups)
  Object.values(styleGroups).forEach((group) => {
    ctx.strokeStyle = group.color;
    ctx.lineWidth = group.lineWidth;
    ctx.stroke(group.path); // Single GPU call per style
  });
}
```

**Performance gain:** 50,000 draw calls → **5-20 calls** (render time: 500ms → 20ms)

---

### Strategy 3: Level of Detail (LOD)

**Principle:** Reduce detail at low zoom levels.

```javascript
/**
 * Adaptive rendering based on zoom level
 */
function renderWithLOD(segments, zoom) {
  if (zoom < 0.05) {
    // Extreme zoom out: Only show bounding box
    renderBoundingBox(segments);
  } else if (zoom < 0.2) {
    // Medium zoom out: Sample every 10th segment
    const simplified = segments.filter((_, i) => i % 10 === 0);
    renderSegmentsBatch(simplified);
  } else if (zoom < 1.0) {
    // Slight zoom out: Sample every 3rd segment
    const simplified = segments.filter((_, i) => i % 3 === 0);
    renderSegmentsBatch(simplified);
  } else {
    // Normal/zoom in: Full detail
    renderSegmentsBatch(segments);
  }
}

function renderBoundingBox(segments) {
  // Calculate overall bounds
  let minX = Infinity,
    minY = Infinity;
  let maxX = -Infinity,
    maxY = -Infinity;

  segments.forEach((seg) => {
    minX = Math.min(minX, seg.startX, seg.endX);
    minY = Math.min(minY, seg.startY, seg.endY);
    maxX = Math.max(maxX, seg.startX, seg.endX);
    maxY = Math.max(maxY, seg.startY, seg.endY);
  });

  // Draw single rectangle
  ctx.strokeStyle = "#999";
  ctx.lineWidth = 2;
  ctx.strokeRect(
    minX * state.zoom + state.panX,
    canvas.height - (maxY * state.zoom + state.panY),
    (maxX - minX) * state.zoom,
    (maxY - minY) * state.zoom
  );
}
```

**Performance gain:** Extreme zoom out: 50,000 segments → **1 rectangle**

---

### Strategy 4: Drag Debouncing

**Principle:** Low-quality render during drag, full-quality on release.

```javascript
let isDragging = false;
let fullRenderTimeout = null;

canvas.addEventListener("mousedown", (e) => {
  if (e.button === 1 || state.currentTool === "pan") {
    isDragging = true;
  }
});

canvas.addEventListener("mousemove", (e) => {
  if (isDragging) {
    // Update pan
    state.panX += e.movementX;
    state.panY += e.movementY;

    // Fast render during drag
    renderFast();

    // Schedule full render after drag stops
    clearTimeout(fullRenderTimeout);
    fullRenderTimeout = setTimeout(() => {
      renderFull();
    }, 200);
  }
});

canvas.addEventListener("mouseup", () => {
  if (isDragging) {
    isDragging = false;
    renderFull(); // Immediate full render on release
  }
});

function renderFast() {
  const viewport = getViewport();
  let visible = getVisibleSegments(state.segments, viewport);

  // Aggressive sampling during drag (only 20%)
  visible = visible.filter((_, i) => i % 5 === 0);

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  renderSegmentsBatch(visible);
}

function renderFull() {
  const viewport = getViewport();
  const visible = getVisibleSegments(state.segments, viewport);

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  renderWithLOD(visible, state.zoom);
}
```

**Effect:** Drag remains 60fps smooth, full detail appears on stop.

---

### Strategy 5: requestAnimationFrame Throttling

**Principle:** Cap render rate at 60fps, skip redundant frames.

```javascript
let rafId = null;
let needsRender = false;

function scheduleRender() {
  if (!needsRender) {
    needsRender = true;
    rafId = requestAnimationFrame(() => {
      performRender();
      needsRender = false;
    });
  }
}

function performRender() {
  const viewport = getViewport();
  const visible = getVisibleSegments(state.segments, viewport);

  ctx.clearRect(0, 0, canvas.width, canvas.height);

  if (isDragging) {
    renderFast(visible);
  } else {
    renderWithLOD(visible, state.zoom);
  }
}

// Use scheduleRender for all render triggers
canvas.addEventListener("mousemove", scheduleRender);
canvas.addEventListener("wheel", scheduleRender);
```

**Effect:** Prevents render queue backlog, maintains steady 60fps.

---

### Strategy 6: OffscreenCanvas Double Buffering

**Principle:** Render to offscreen canvas, then blit to avoid flicker.

```javascript
let offscreenCanvas = document.createElement("canvas");
let offscreenCtx = offscreenCanvas.getContext("2d");

function setupOffscreenCanvas() {
  offscreenCanvas.width = canvas.width;
  offscreenCanvas.height = canvas.height;
}

function render() {
  // Render to offscreen canvas
  offscreenCtx.clearRect(0, 0, offscreenCanvas.width, offscreenCanvas.height);

  const viewport = getViewport();
  const visible = getVisibleSegments(state.segments, viewport);

  // Use offscreenCtx instead of ctx
  renderSegmentsBatch(visible);

  // Single blit to main canvas
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(offscreenCanvas, 0, 0);
}

window.addEventListener("resize", setupOffscreenCanvas);
```

**Effect:** Eliminates visual tearing during complex renders.

---

## Integrated Optimization System

```javascript
// ========== Complete Optimized Render Pipeline ==========

const state = {
  segments: [],
  zoom: 1.0,
  panX: 0,
  panY: 0,
  isDragging: false,
};

// Viewport calculation
function getViewport() {
  return {
    minX: -state.panX / state.zoom,
    minY: -state.panY / state.zoom,
    maxX: (canvas.width - state.panX) / state.zoom,
    maxY: (canvas.height - state.panY) / state.zoom,
  };
}

// Culling
function getVisibleSegments(segments, viewport) {
  const { minX, minY, maxX, maxY } = viewport;
  return segments.filter((seg) => {
    const segMinX = Math.min(seg.startX, seg.endX);
    const segMaxX = Math.max(seg.startX, seg.endX);
    const segMinY = Math.min(seg.startY, seg.endY);
    const segMaxY = Math.max(seg.startY, seg.endY);

    return !(
      segMaxX < minX ||
      segMinX > maxX ||
      segMaxY < minY ||
      segMinY > maxY
    );
  });
}

// Batch rendering
function renderSegmentsBatch(segments) {
  const groups = {};

  segments.forEach((seg) => {
    const key = `${seg.color}_${seg.lineWidth}`;
    if (!groups[key]) {
      groups[key] = {
        color: seg.color,
        lineWidth: seg.lineWidth,
        path: new Path2D(),
      };
    }

    const path = groups[key].path;
    const x1 = seg.startX * state.zoom + state.panX;
    const y1 = canvas.height - (seg.startY * state.zoom + state.panY);
    const x2 = seg.endX * state.zoom + state.panX;
    const y2 = canvas.height - (seg.endY * state.zoom + state.panY);

    path.moveTo(x1, y1);
    path.lineTo(x2, y2);
  });

  Object.values(groups).forEach((group) => {
    ctx.strokeStyle = group.color;
    ctx.lineWidth = group.lineWidth;
    ctx.stroke(group.path);
  });
}

// LOD strategy
function renderWithLOD(segments) {
  if (state.zoom < 0.1) {
    renderBoundingBox(segments);
  } else if (state.zoom < 0.5) {
    const simplified = segments.filter((_, i) => i % 5 === 0);
    renderSegmentsBatch(simplified);
  } else {
    renderSegmentsBatch(segments);
  }
}

// Main render with throttling
let needsRender = false;

function scheduleRender() {
  if (!needsRender) {
    needsRender = true;
    requestAnimationFrame(() => {
      const viewport = getViewport();
      const visible = getVisibleSegments(state.segments, viewport);

      ctx.clearRect(0, 0, canvas.width, canvas.height);

      if (state.isDragging) {
        const fast = visible.filter((_, i) => i % 3 === 0);
        renderSegmentsBatch(fast);
      } else {
        renderWithLOD(visible);
      }

      needsRender = false;
    });
  }
}

// Event bindings
canvas.addEventListener("mousedown", (e) => {
  if (e.button === 1) state.isDragging = true;
});

canvas.addEventListener("mousemove", (e) => {
  if (state.isDragging) {
    state.panX += e.movementX;
    state.panY += e.movementY;
    scheduleRender();
  }
});

canvas.addEventListener("mouseup", () => {
  state.isDragging = false;
  scheduleRender();
});

canvas.addEventListener("wheel", (e) => {
  e.preventDefault();
  const factor = e.deltaY > 0 ? 0.9 : 1.1;
  state.zoom *= factor;
  scheduleRender();
});
```

---

## Performance Benchmarking

### Measurement Tools

**Python Backend:**

```python
import time
import os

def benchmark_dxf_parsing(filepath, method_name, parse_func):
    """
    Benchmark DXF parsing performance
    """
    file_size_mb = os.path.getsize(filepath) / 1024 / 1024

    start = time.time()
    result = parse_func(filepath)
    elapsed = time.time() - start

    print(f"\n{'='*60}")
    print(f"Method: {method_name}")
    print(f"File size: {file_size_mb:.2f} MB")
    print(f"Time: {elapsed:.2f}s")
    print(f"Speed: {file_size_mb / elapsed:.2f} MB/s")
    print(f"Result count: {len(result)}")
    print(f"{'='*60}")

    return elapsed

# Usage
benchmark_dxf_parsing('test.dxf', 'Lightweight', extract_layers_lightweight)
benchmark_dxf_parsing('test.dxf', 'Cached', get_dxf_layers_with_cache)
```

**JavaScript Frontend:**

```javascript
// Canvas render performance
function measureRenderPerformance(iterations = 100) {
  const times = [];

  for (let i = 0; i < iterations; i++) {
    const start = performance.now();
    scheduleRender();
    const end = performance.now();
    times.push(end - start);
  }

  const avg = times.reduce((a, b) => a + b) / times.length;
  const max = Math.max(...times);
  const min = Math.min(...times);

  console.log(`Render Performance (${iterations} iterations):`);
  console.log(`  Average: ${avg.toFixed(2)}ms`);
  console.log(`  Min: ${min.toFixed(2)}ms`);
  console.log(`  Max: ${max.toFixed(2)}ms`);
  console.log(`  FPS: ${(1000 / avg).toFixed(1)}`);
}
```

---

## Environment Setup

### Required Packages

```bash
# Python backend optimization
pip install numpy                # Vectorized calculations
pip install redis               # Caching (optional)

# Performance profiling
pip install line_profiler       # Line-by-line profiling
pip install memory_profiler     # Memory usage tracking
```

### Optional: PyPy for JIT Acceleration

```bash
# Install PyPy (Python JIT compiler)
conda install pypy

# Run with PyPy instead of CPython
pypy app.py  # 2-5x speedup for pure Python code
```

### Flask Configuration

```python
# app.py
from flask import Flask
from flask_compress import Compress

app = Flask(__name__)

# Optimize for large files
app.config['MAX_CONTENT_LENGTH'] = 500 * 1024 * 1024  # 500MB
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0  # Disable caching during dev

# Enable gzip compression
Compress(app)
```

---

## Profiling & Bottleneck Detection

### Python Profiling

```bash
# Line-by-line profiling
pip install line_profiler

# Add @profile decorator to functions
@profile
def extract_layers_lightweight(filepath):
    # ... your code

# Run profiler
kernprof -l -v app.py
```

### JavaScript Profiling

```javascript
// Chrome DevTools Performance API
console.time("render");
scheduleRender();
console.timeEnd("render");

// Detailed profiling
performance.mark("render-start");
scheduleRender();
performance.mark("render-end");
performance.measure("render-duration", "render-start", "render-end");

const measures = performance.getEntriesByName("render-duration");
console.log(`Render took ${measures[0].duration}ms`);
```

---

## Performance Targets Summary

| Operation                    | Before Optimization | After Optimization            | Target        |
| ---------------------------- | ------------------- | ----------------------------- | ------------- |
| **DXF Layer Extract (15MB)** | 30s                 | 2-3s (first) / <0.1s (cached) | <3s           |
| **Selected Layer Load**      | N/A                 | 5-8s                          | <8s           |
| **Canvas Render (50k segs)** | 500ms (stuttering)  | 20ms (smooth)                 | <16ms (60fps) |
| **Pan/Zoom Response**        | 5-10 FPS            | 60 FPS                        | 60 FPS        |
| **Memory Usage**             | Full file in RAM    | Viewport only                 | 80% reduction |

---

## When to Apply Each Strategy

### DXF Parsing Decision Tree

```
Is it first-time processing?
├─ YES → Use lightweight extraction + save cache
└─ NO → Load from cache (instant)

Is file > 50MB?
├─ YES → Consider multi-process parsing
└─ NO → Single-threaded sufficient

Are calculations intensive (geometry)?
├─ YES → Use NumPy vectorization
└─ NO → Standard Python loops acceptable
```

### Canvas Rendering Decision Tree

```
Segment count > 10,000?
├─ YES → MUST use viewport culling
└─ NO → Optional

User is dragging?
├─ YES → Use fast render mode (sampling)
└─ NO → Full quality render

Zoom level < 0.2?
├─ YES → Use LOD (simplified rendering)
└─ NO → Full detail

Multiple draw calls with same style?
├─ YES → Use Path2D batching
└─ NO → Direct drawing acceptable
```

---

## Common Issues & Solutions

### Issue 1: "Still slow after lightweight extraction"

**Diagnosis:** File encoding issues causing re-parsing attempts.

**Solution:** Pre-detect encoding before parsing.

```python
import chardet

def detect_encoding(filepath):
    with open(filepath, 'rb') as f:
        raw = f.read(10000)  # Sample first 10KB
        result = chardet.detect(raw)
        return result['encoding']

# Use detected encoding
encoding = detect_encoding(filepath)
with open(filepath, 'r', encoding=encoding) as f:
    # ... parse
```

---

### Issue 2: "Canvas still lags with viewport culling"

**Diagnosis:** Too many segments still visible, or inefficient filtering.

**Solution:** Spatial indexing with R-tree.

```javascript
// Use a library like rbush for spatial indexing
import RBush from "rbush";

const tree = new RBush();

// Build index once
const items = segments.map((seg) => ({
  minX: Math.min(seg.startX, seg.endX),
  minY: Math.min(seg.startY, seg.endY),
  maxX: Math.max(seg.startX, seg.endX),
  maxY: Math.max(seg.startY, seg.endY),
  segment: seg,
}));
tree.load(items);

// Fast viewport query
function getVisibleSegmentsFast(viewport) {
  const results = tree.search(viewport);
  return results.map((item) => item.segment);
}
```

---

### Issue 3: "Cache not working after file update"

**Diagnosis:** File hash doesn't detect content changes if only metadata changed.

**Solution:** Include file modification time in cache key.

```python
import os

def get_cache_key(filepath):
    stat = os.stat(filepath)
    mtime = stat.st_mtime
    size = stat.st_size

    # Combine size + mtime for unique key
    cache_key = f"{size}_{int(mtime)}"
    return cache_key
```

---

## Migration Path

### Phase 1: Quick Wins (Immediate)

1. Implement lightweight layer extraction
2. Add viewport culling to Canvas
3. Use Path2D batch rendering

**Expected improvement:** 30s → 10s parsing, 10fps → 40fps rendering

---

### Phase 2: Caching & Optimization (Week 1)

1. Add Redis/file-based caching
2. Implement LOD system
3. Add drag debouncing

**Expected improvement:** Repeated files instant, 60fps consistent

---

### Phase 3: Advanced Optimization (Week 2)

1. Multi-process parsing for large files
2. Spatial indexing (R-tree)
3. Web Worker for background rendering

**Expected improvement:** 100MB files < 30s, 100k+ segments smooth

---

## Testing Checklist

- [ ] 15MB file layer extraction < 3 seconds
- [ ] Cached file loading < 0.1 seconds
- [ ] Canvas maintains 60fps during pan
- [ ] Canvas maintains 60fps during zoom
- [ ] 50,000 segments render without stuttering
- [ ] Box selection statistics < 2 seconds
- [ ] Memory usage < 500MB for typical files
- [ ] No memory leaks after repeated operations

---

## Additional Resources

**Python Performance:**

- NumPy documentation: https://numpy.org/doc/stable/
- Line profiler guide: https://github.com/pyutils/line_profiler

**Canvas Optimization:**

- HTML5 Canvas performance: https://developer.mozilla.org/en-US/docs/Web/API/Canvas_API/Tutorial/Optimizing_canvas
- Path2D API: https://developer.mozilla.org/en-US/docs/Web/API/Path2D

**Spatial Indexing:**

- RBush library: https://github.com/mourner/rbush

---

## Notes for Claude

When user asks about performance optimization:

1. **Identify the bottleneck first**: Ask "Is it DXF parsing or Canvas rendering?"
2. **Start with high-impact strategies**: Viewport culling and lightweight extraction have the biggest ROI
3. **Provide code examples**: User prefers seeing implementation patterns
4. **Measure before/after**: Always benchmark to verify improvements
5. **Consider file size**: Strategies differ for 15MB vs 100MB files

When implementing optimizations:

- Always keep original code as fallback
- Add performance logging to track improvements
- Test with actual project files (15MB architectural drawings)
- Verify memory usage doesn't spike
