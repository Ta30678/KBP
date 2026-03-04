# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Wall Quantity Calculator (牆量計算工具)** - A Python/Flask web application that replaces Bluebeam for calculating wall quantities from DXF architectural floor plans.

**Problem Solved**: Traditional AutoCAD → PDF → Bluebeam workflow loses layer information and requires manual measurement. This tool parses DXF files directly, preserving layer data for automatic wall classification and quantity calculation.

**Core Principle**: 無結構圖也能完整使用 (Works fully without structural drawings; E2K overlay is optional)

## Common Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Start server (preferred)
python run.py
# Alternative: python app/api/app.py
# Server runs at http://localhost:5000

# Run all tests
pytest tests/

# Run individual test files
python tests/test_wall_merger.py       # Parallel wall detection
python tests/test_collinear_merge.py   # Collinear overlap detection
python tests/test_centerline.py        # Centerline calculation
python tests/test_api.py              # API endpoints
python tests/test_database.py         # Database operations

# DXF analysis utility
python tools/analyze_dxf.py <filepath>
```

## Configuration

Edit [config/config.json](config/config.json) (NOT root-level `config.json`). Key sections:
- `app.port`: Server port (default: 5000)
- `app.max_content_length_mb`: Max upload size (default: 500MB)
- `wall_detection`: Thickness, tolerance, overlap parameters
- `performance`: Multiprocessing workers, numpy toggle, large file thresholds
- `cache`: Parse result caching (TTL, max size)
- `canvas`: LOD thresholds, viewport margin, drag sample rate
- `collinear_detection`: Distance/angle tolerance, min overlap
- `centerline`: Auto-break, merge overlaps, custom tolerance

## Architecture

### Layered Architecture
```
┌─────────────────────────────────────────┐
│  app/api/        Presentation Layer     │  Flask REST API (60 endpoints)
├─────────────────────────────────────────┤
│  app/input/      Input Layer            │  DXF parsing, E2K parsing, caching, multiprocessing
├─────────────────────────────────────────┤
│  app/business/   Business Logic Layer   │  Wall detection, geometry, centerline calc
├─────────────────────────────────────────┤
│  app/data/       Data Layer             │  SQLite database operations
└─────────────────────────────────────────┘
```

### Data Hierarchy
```
Project (專案) → Building (棟) → Floor (樓層) → WallCategory (牆類型) → Segment (線段)
```

### Key Modules

#### Input Layer (`app/input/`)

**DXF Ingestion — 3-step pipeline:**

**Step 1: Parse (layer list only)**

Two entry points, both extract only the layer list on first call:
- `POST /api/parse-local` — **preferred for large/Chinese-path files**: accepts a local file path directly, strips Unicode RTL control characters from the path, auto-selects lightweight mode for files >30MB
- `POST /api/upload` + `POST /api/parse` — HTTP multipart upload then parse; same logic, but limited by upload size

Both use **[dxf_parser.py](app/input/dxf_parser.py)** (`DXFParser`):
- Full load: uses `ezdxf`; supports LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE, SPLINE, INSERT
- Lightweight load (`load_lightweight()`): stream-reads only HEADER+TABLES sections (skips ENTITIES); reduces 90MB parse from >60s to ~5s
- Multi-encoding: UTF-8 → CP950 (繁中) → GBK (簡中) → auto-recovery
- Extracts DIMSCALE and INSUNITS for coordinate precision

After parsing, **[dxf_stream_parser/indexer.py](app/input/dxf_stream_parser/indexer.py)** (`DXFEntityIndexer`) is triggered synchronously: it stream-scans the DXF file and stores all raw entities + block definitions into `dxf_raw_entities` in the database. This prepares data for parallel workers.

**Step 2: Load layers on demand**

`POST /api/projects/<id>/load-layers` — called when the user selects which layers to display:
- **Multiprocess path** (≥3 new layers): spawns worker processes via `MultiprocessLayerCoordinator` in **[multiprocess_processor.py](app/input/multiprocess_processor.py)**. Each worker reads from `dxf_raw_entities` DB table and uses modular entity parsers (`entity_parsers/line.py`, `arc.py`, `lwpolyline.py`, `polyline.py`, `spline.py`, `ellipse.py`, `circle.py`, `hatch.py`). Block expansion handled by `BlockResolver` + `InsertExpander`.
- **Sequential path** (<3 layers): uses `DXFParser.extract_wall_entities()` directly

**Step 3: Geometry processing**

Once segments are loaded into DB, subsequent API calls run geometry algorithms on the stored data.

**Performance infrastructure**:
- [dxf_cache.py](app/input/dxf_cache.py) — parse result caching (pickle-based, 7-day TTL, file hash keyed); used internally by `DXFParser`
- [dxf_doc_cache.py](app/input/dxf_doc_cache.py) — ezdxf document LRU cache (max 3-5 docs in memory); used internally by `DXFParser`
- [dxf_group_codes.py](app/input/dxf_group_codes.py) — DXF group code reference database; optionally imported by `dxf_parser.py` for unit conversion and code interpretation

**[e2k_parser.py](app/input/e2k_parser.py)** - ETABS .e2k structural file parser
- Extracts stories, points, line connectivities, frame sections, grid lines
- Section dimension parsing from naming conventions (e.g., "C80X100" → 0.80m × 1.00m)
- Returns structured data: beams, columns, grids per story

#### Business Logic Layer (`app/business/`)

**[wall_merger.py](app/business/wall_merger.py)** - Core orchestrator
- `WallMerger`: Parallel wall detection and grouping
- `CenterlineCalculator`: Centerline generation from wall pairs

**[geometry/](app/business/geometry/)** - Modular geometry package (8 focused modules):

| Module | Purpose |
|--------|---------|
| [primitives.py](app/business/geometry/primitives.py) | `Vector2D`, `LineSegment`, parallel check, perpendicular distance |
| [parallel.py](app/business/geometry/parallel.py) | `find_parallel_groups()`, `UnionFind` for wall pairing |
| [collinear.py](app/business/geometry/collinear.py) | `merge_collinear_chain()` for deduplication |
| [centerline.py](app/business/geometry/centerline.py) | Multi-thickness centerline generation, breaking, merging |
| [intersection.py](app/business/geometry/intersection.py) | Line segment intersection detection and splitting |
| [coverage.py](app/business/geometry/coverage.py) | Wall coverage analysis, Pac-Man stop logic |
| [corridor.py](app/business/geometry/corridor.py) | L/T/X corridor corner detection and connection |
| [spatial_index.py](app/business/geometry/spatial_index.py) | `GridIndex` for O(n×m) spatial queries (replaces O(n²)) |
| [types.py](app/business/geometry/types.py) | `CenterlineSegment`, `CenterlineNode`, `CorridorCorner`, `STANDARD_THICKNESSES` |

**[geometry_utils.py](app/business/geometry_utils.py)** — legacy shim re-exporting from `geometry/`; still directly imported by `app/api/app.py` for `find_collinear_groups_by_layer` and `merge_collinear_chain`.

#### Data Layer

**[database.py](app/data/database.py)** - SQLite with virtual merging support (original DXF data never modified). Includes `_migrate_database()` for schema evolution (graceful ALTER TABLE with column existence checks).

#### Frontend

**[static/index.html](static/index.html)** (~10000 lines) - Single-page application with:
- HTML5 Canvas rendering of DXF segments with pan/zoom/multi-select
- Layer visibility toggle, color-coded by wall category
- E2K overlay: beams, columns, axis grids with story selector
- Identification points display
- E2K/DXF coordinate alignment via correction factors
- Calculation batches system for centerline statistics

**[static/js/excel-export.js](static/js/excel-export.js)** — Excel export module (extracted from index.html):
- Offscreen canvas rendering of segments and centerlines (dark background, zoom-to-fit)
- Legend panel renderer with layer colors and centerline lengths
- `captureCanvasScreenshot(statRecord)` — captures 1200x800 PNG per stat record
- `exportToExcel()` — POSTs records with base64 screenshots to `/api/export/excel` for Excel embedding

**[static/styles.css](static/styles.css)** / **[static/promax-sidebar.css](static/promax-sidebar.css)** — main styles and sidebar variant styles.

**Canvas coordinate system** (critical for rendering work):
- DXF screen position: `rawDxf * scale * zoom + panX`
- E2K screen position: `(e2kMeters * e2kCorrectionFactor + e2kOffset) * zoom + panX`
- `scale = getCoordinateScale(insunits)` converts DXF raw units to meters
- E2K coordinates are always in meters

## Key Domain Concepts

### Wall Classification
- **A-WALL-** prefix indicates architectural walls in DXF layers
- Position types: 室內 (indoor), 室外 (outdoor), 梁下 (below beam), 陽台 (balcony)
- Height types: 樓高-梁深 (floor height minus beam depth), 同樓高 (same as floor), 固定高度 (fixed)

### Parallel Wall Detection
Double-line walls: two parallel lines = wall sides. Parameters in `config/config.json` under `wall_detection`.

Algorithm: parallel check → perpendicular distance → thickness range check → overlap verification → Union-Find grouping

### Centerline Calculation
Standard thicknesses: 100, 120, 150, 180, 200mm. Multi-step: pair detection → centerline generation → node detection → intersection breaking → overlap merging → corner connection.

**Pac-Man Stop Logic**: Centerlines stop when encountering perpendicular walls.

**Calculation batches**: `calculate-objects` stores results to `calculated_centerline_details` for preview before committing to statistics via `statistics-from-calculated`.

### Coordinate Precision
DXF INSUNITS → decimal places: `0`→2dp, `4`(mm)→2dp, `5`(cm)→3dp, `6`(m)→4dp. See [precision_config.py](app/business/precision_config.py).

### E2K/DXF Overlay Alignment
E2K is always in meters; DXF can be mm/cm/m. `computeE2kCorrectionFactor()` in the frontend auto-detects scale and offset by comparing bounding box extents and centroids. Key state: `e2kCorrectionFactor` (scale), `e2kOffsetX`/`e2kOffsetY` (translation).

## API Design

All endpoints return: `{"success": true, "data": {...}}` or `{"success": false, "error": "..."}`

### Endpoint Categories

| Category | Examples |
|----------|---------|
| File Processing | `POST /api/upload`, `POST /api/parse`, `POST /api/parse-local` |
| E2K Processing | `POST /api/upload-e2k`, `GET /api/e2k/<id>/stories`, `GET /api/e2k/<id>/elements` |
| Hierarchy CRUD | `/api/projects`, `/api/projects/<id>/buildings`, `/api/buildings/<id>/floors`, `/api/projects/<id>/categories` |
| Layer Processing | `POST /api/projects/<id>/load-layers` (multiprocess on-demand) |
| Geometry Processing | `detect-groups`, `detect-collinear-overlaps`, `calculate-centerlines`, `split-at-intersections`, `integrate-collinear`, `calculate-net-length` |
| Calculation Batches | `calculate-objects`, `calculated-results`, `statistics-from-calculated`, `check-calculated`, `calculation-batches` |
| Identification Points | `GET/POST /api/projects/<id>/identification-points` |
| Statistics & Export | `/api/projects/<id>/summary`, `/api/projects/<id>/export/csv`, `hierarchy-summary`, `POST /api/export/excel` (accepts optional `screenshot` base64 PNG per record for image embedding) |

## Database Schema

### Virtual Merging
Original DXF data is never modified:
- `is_virtual_merged` flag on segments
- `merged_into_segment_id` points to virtual merged segment
- `parent_segment_ids` tracks merge source
- Queries exclude merged segments by default (`exclude_merged=True`)

### Core Tables
`projects` → `buildings` → `floors` → `wall_categories` → `wall_segments` → `parallel_groups` / `centerlines` / `collinear_merge_records`

Additional: `layer_mappings`, `identification_points`, `dxf_raw_entities` (stream parser indexer output), `calculation_batches`, `calculated_centerlines`, `calculated_centerline_details`, `uncovered_segments`, `centerline_nodes`, `edit_history` (future undo/redo)

## Import Paths

```python
from app.data.database import DatabaseManager
from app.input.dxf_parser import DXFParser
from app.input.e2k_parser import E2KParser  # or parse_e2k_file()
from app.business.wall_merger import WallMerger, CenterlineCalculator
from app.business.geometry import Vector2D, LineSegment, find_parallel_groups
from app.business.geometry.centerline import build_centerlines_from_pairs
from app.business.geometry.spatial_index import GridIndex
```

`geometry_utils` still works (re-exported) but prefer specific module imports.

## Project Directory Layout

```
KBJ/
├── run.py                  # Flask entry point
├── requirements.txt        # Python dependencies
├── CLAUDE.md               # This file
├── app/                    # Application source code (layered architecture)
├── static/                 # Frontend SPA (index.html, styles.css, promax-sidebar.css)
│   └── js/                 # Extracted JS modules (excel-export.js)
├── config/                 # config.json (external configuration)
├── data/                   # Database files (wall_calculator.db, e2k_data.db)
├── tests/                  # All test files (pytest + integration/performance)
├── tools/                  # Standalone utilities (analyze_dxf.py)
├── docs/                   # Documentation (migration notes, optimization summaries)
├── cache/                  # DXF parse cache (auto-generated .pkl files)
├── uploads/                # User-uploaded DXF/E2K files
└── skills-main/            # Unrelated to this project
```

## Important Notes & Gotchas

- **Windows CP950 encoding**: Do NOT use Unicode symbols (`✓`, `✗`, etc.) in `print()` statements — they crash on Windows with `UnicodeEncodeError` since the terminal uses CP950. Use ASCII equivalents like `[OK]`, `[FAIL]`.
- **`secure_filename` strips Chinese**: Werkzeug's `secure_filename()` removes Chinese characters. Upload handler must fallback to timestamp-based names when the result has no file extension.
- **Config path**: `config/config.json` (inside `config/` directory, not root)
- **File paths**: Use `os.path.join()` for cross-platform compatibility
- **DXF parsing fallback**: UTF-8 → CP950 → GBK → auto-recovery. Re-save as DXF 2018 if parsing fails.
- **Float precision**: Use configured decimal places from INSUNITS
- **Database growth**: Can reach 3.8GB on large projects; consider cleanup
- **INSUNITS=0 pitfall**: `scale=1`, treats DXF coords as meters. Real mm drawings create 1000x mismatch.
- **Frontend missing HTML elements**: Some JS functions reference DOM elements (`buildingFilter`, `floorFilter`, `categoryFilter`, `propertiesPanel`) that don't exist in HTML. Always add null guards when accessing these.
- **parse-local path cleaning**: `parse-local` strips leading/trailing quotes, spaces, and Unicode RTL control characters (U+202A–U+202E) that Windows File Explorer sometimes appends when copying paths.
- **Pillow dependency**: `Pillow>=10.0.0` is required for embedding screenshots in Excel exports (openpyxl Image). The export endpoint degrades gracefully if Pillow is not installed (screenshots are simply omitted).
- **Ignore**: [skills-main/](skills-main/) is unrelated to this project
