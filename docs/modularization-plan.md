# Modularization Plan

This document records the assessment of what could be modularized and the rationale
for deferring each change. Created 2026-03-03 as part of the project restructuring effort.

---

## 1. Backend: `app/api/app.py` (2868 lines, ~60 endpoints)

### Current State (after Agent 1 cleanup)
- Well-organized with 12 section headers (`# ==================== ... ====================`)
- Helper functions extracted (`_segments_to_frontend_format`, `_get_project_insunits`)
- Module docstring added
- Shared state at module level: `db`, `merger`, `centerline_calculator`,
  `stats_progress`, `e2k_sessions`, `config`, `UPLOAD_FOLDER`, `DB_PATH`

### Proposed Blueprint Split

```
app/api/
  __init__.py          # create_app() factory
  routes/
    __init__.py
    file_processing.py # upload, parse, parse-local (lines 213-433)
    hierarchy.py       # projects, buildings, floors, categories, mappings (lines 163-602)
    geometry.py        # detect-groups, collinear, centerlines, intersections (lines 604-1583)
    calculation.py     # calculate-objects, statistics-from-calculated, batches (lines 1611-2167)
    statistics.py      # summary, hierarchy-summary, export/csv (lines 2169-2275)
    export.py          # Excel export helpers + endpoint (lines 2277-2710)
    e2k.py             # E2K upload, stories, elements (lines 2712-2801)
```

### Why Deferred

1. **Shared state complexity**: All endpoints share `db`, `merger`,
   `centerline_calculator`, `stats_progress`, `e2k_sessions`. Converting to
   Blueprints requires passing these via `current_app.extensions` or a
   service-locator pattern -- significant refactoring.

2. **Inline imports**: Several endpoints do inline imports
   (`from app.input.multiprocess_processor import ...`,
   `from app.business.geometry.intersection import ...`). These would need
   careful reorganization.

3. **Large coupled endpoint**: `calculate-objects` (lines 1613-1916, ~300 lines)
   contains many inline helper functions (`_to_int`, `_dedupe_int_ids`,
   `_resolve_source_ids`, `_pick_display_source_id`, `_resolve_assigned_type_name`,
   `_build_by_layer_summary`) that are used only within that endpoint.

4. **Risk/reward**: With clear section headers, the file is already navigable.
   The risk of breaking 60 endpoints outweighs the marginal improvement
   in file size reduction.

### Prerequisites for Future Split

- Create `create_app()` factory function
- Move shared state (db, merger, centerline_calculator) into `app.extensions` dict
- Extract `calculate-objects` inline helpers into a service module
- Write integration tests that hit every endpoint before and after the split
- Verify `run.py` still works with the new factory pattern

---

## 2. Frontend: `static/index.html` (12381 lines)

### Current State (after Agent 2 cleanup)
- Single-page application with inline `<script>` block (~9000+ lines of JS)
- Heavy reliance on global state (`state`, `segments`, `zoom`, `panX`, etc.)
- Canvas rendering, API calls, UI controls, E2K overlay all in one file
- Agent 2 added 15+ null guards and fixed hardcoded localhost URLs

### Proposed JS Module Split

```
static/
  index.html           # HTML structure + minimal bootstrap JS
  js/
    excel-export.js    # Already extracted
    state.js           # Global state object, constants
    api-client.js      # All fetch() API calls
    canvas-renderer.js # Canvas drawing, zoom, pan, hit testing
    layer-manager.js   # Layer visibility, color management
    e2k-overlay.js     # E2K rendering, correction factor
    ui-controls.js     # Modals, panels, form handlers, sidebar
```

### Why Deferred

1. **Global state coupling**: The JS code uses hundreds of global variables
   (`selectedSegmentIds`, `layerColors`, `zoom`, `panX`, `canvasSegments`,
   `e2kCorrectionFactor`, etc.) that are read and written across all
   functional areas. Untangling these requires a state management pattern.

2. **No module system**: Using plain `<script>` includes (not ES modules)
   means everything shares the global namespace. Extraction order matters
   and any missed dependency causes silent runtime failures.

3. **Canvas rendering interleaving**: The canvas draw function references
   segment data, E2K data, identification points, centerlines, and selection
   state -- all in a single render loop. Splitting the renderer requires
   a callback/plugin architecture.

4. **Fragility**: A single misplaced variable or function would break the
   entire application with no compile-time safety net.

### Prerequisites for Future Split

- Introduce a single `window.App` namespace object to hold all shared state
- Convert all global functions to `App.functionName` pattern
- Add a minimal test harness (e.g., Playwright) to verify UI doesn't break
- Extract API client first (lowest risk -- pure fetch wrappers)
- Extract state management second
- Extract canvas renderer last (highest coupling)

---

## 3. Folder Structure Assessment

### Current Structure (Good)

```
KBJ/
  run.py                  # Entry point
  requirements.txt        # Dependencies
  CLAUDE.md               # Project docs for Claude Code
  app/                    # Application source (layered architecture)
    api/app.py            #   Presentation layer
    input/                #   Input layer (DXF/E2K parsing)
    business/             #   Business logic (geometry, wall detection)
    data/                 #   Data layer (SQLite)
  static/                 # Frontend SPA
    index.html
    styles.css
    promax-sidebar.css
    js/excel-export.js
  config/config.json      # External configuration
  tests/                  # Test files
  tools/                  # Utilities
  docs/                   # Documentation
  cache/                  # DXF parse cache (auto-generated)
  uploads/                # User uploads (auto-generated)
```

**Verdict**: The layered architecture (`api/`, `input/`, `business/`, `data/`)
is already well-organized. All `__init__.py` files are present. No reorganization needed.

### Issues Found and Addressed

1. **Junk files at root** (from botched shell commands):
   - `(c)` -- empty file, 0 bytes
   - `Microsoft` -- empty file, 0 bytes
   - `et --hard 44f8ac9` -- git log output accidentally written to a file
   - `nul` -- already in .gitignore

2. **Root-level images not referenced by code**:
   - `dxf.png`, `E2K.png`, `insert.png` -- likely documentation screenshots
   - Not referenced by any HTML, CSS, JS, or Python file
   - Left in place since they may be used in external docs/README

3. **Stale duplicate**: `docs/CLAUDE.md` (113 lines) is an older version of
   the root `CLAUDE.md` (400+ lines). Could be removed in a future cleanup.

---

## 4. Recommended Action Items (Priority Order)

### Immediate (Low Risk)
- [x] Clean up junk files from root directory
- [x] Update .gitignore to prevent future accidental file creation
- [x] Document modularization plan (this file)

### Short-term (Medium Risk)
- [ ] Extract API client functions from index.html into `static/js/api-client.js`
- [ ] Extract `_build_excel_sheet`, `_classify_layer`, `_extract_thickness_cm`
      from app.py into `app/api/excel_helpers.py`

### Long-term (High Risk -- requires test coverage first)
- [ ] Split app.py into Flask Blueprints
- [ ] Introduce `window.App` namespace and extract JS modules
- [ ] Add Playwright E2E tests before any frontend splitting
