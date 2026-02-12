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

## Architecture

### Layered Architecture
```
┌─────────────────────────────────────────┐
│  app/api/        Presentation Layer     │  Flask REST API (~80+ endpoints)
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

**Two DXF parsing paths** (important architectural distinction):

1. **[dxf_parser.py](app/input/dxf_parser.py)** - Original parser using `ezdxf` library
   - Multi-entity support: LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE, SPLINE, INSERT
   - Multi-encoding: UTF-8 → CP950 (繁中) → GBK (簡中) → auto-recovery
   - Extracts DIMSCALE and INSUNITS for coordinate precision

2. **[dxf_stream_parser/](app/input/dxf_stream_parser/)** - High-performance stream parser (no ezdxf dependency)
   - Reads raw DXF group codes directly
   - DB-backed entity storage for large files
   - Modular entity parsers in `entity_parsers/` subdirectory
   - Block resolution via `block_resolver.py`
   - Used by `multiprocess_processor.py` for parallel layer processing

**Performance infrastructure**:
- [multiprocess_processor.py](app/input/multiprocess_processor.py) - Multiprocess layer parsing (bypasses GIL)
- [parallel_layer_processor.py](app/input/parallel_layer_processor.py) - Multi-threaded alternative with `LayerIndex`
- [dxf_cache.py](app/input/dxf_cache.py) - Parse result caching (pickle-based, 7-day TTL, file hash keyed)
- [dxf_doc_cache.py](app/input/dxf_doc_cache.py) - ezdxf document LRU cache (max 3-5 docs in memory)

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

#### Data Layer

**[database.py](app/data/database.py)** - SQLite with virtual merging support (original DXF data never modified).

#### Frontend

**[static/index.html](static/index.html)** (~7700 lines) - Single-page application with:
- HTML5 Canvas rendering of DXF segments with pan/zoom/multi-select
- Layer visibility toggle, color-coded by wall category
- E2K overlay: beams, columns, axis grids with story selector
- Identification points display
- E2K/DXF coordinate alignment via correction factors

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

### Coordinate Precision
DXF INSUNITS → decimal places: `0`→2dp, `4`(mm)→2dp, `5`(cm)→3dp, `6`(m)→4dp. See [precision_config.py](app/business/precision_config.py).

### E2K/DXF Overlay Alignment
E2K is always in meters; DXF can be mm/cm/m. `computeE2kCorrectionFactor()` in the frontend auto-detects scale and offset by comparing bounding box extents and centroids. Key state: `e2kCorrectionFactor` (scale), `e2kOffsetX`/`e2kOffsetY` (translation).

## API Design

All endpoints return: `{"success": true, "data": {...}}` or `{"success": false, "error": "..."}`

### Endpoint Categories

| Category | Examples |
|----------|---------|
| File Processing | `POST /api/upload`, `POST /api/parse` |
| E2K Processing | `POST /api/upload-e2k`, `GET /api/e2k/<id>/stories`, `GET /api/e2k/<id>/elements` |
| Hierarchy CRUD | `/api/projects`, `/api/projects/<id>/buildings`, `/api/buildings/<id>/floors`, `/api/projects/<id>/categories` |
| Layer Processing | `POST /api/projects/<id>/load-layers` (multiprocess on-demand) |
| Geometry Processing | `detect-groups`, `detect-collinear-overlaps`, `calculate-centerlines`, `split-at-intersections` |
| Identification Points | `GET/POST /api/projects/<id>/identification-points` |
| Statistics & Export | `/api/projects/<id>/summary`, `/api/projects/<id>/export/csv` |

## Database Schema

### Virtual Merging
Original DXF data is never modified:
- `is_virtual_merged` flag on segments
- `merged_into_segment_id` points to virtual merged segment
- `parent_segment_ids` tracks merge source
- Queries exclude merged segments by default (`exclude_merged=True`)

### Core Tables
`projects` → `buildings` → `floors` → `wall_categories` → `wall_segments` → `parallel_groups` / `centerlines` / `collinear_merge_records`

Additional: `layer_mappings`, `identification_points`, `dxf_raw_entities` (stream parser), `edit_history` (future undo/redo)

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

Legacy imports from `geometry_utils` still work (re-exported) but prefer specific module imports.

## Project Directory Layout

```
KBJ/
├── run.py                  # Flask entry point
├── requirements.txt        # Python dependencies
├── CLAUDE.md               # This file
├── app/                    # Application source code (layered architecture)
├── static/                 # Frontend SPA (index.html, styles.css)
├── config/                 # config.json (external configuration)
├── tests/                  # All test files (pytest + integration/performance)
├── tools/                  # Standalone utilities (analyze_dxf.py)
├── docs/                   # Documentation (migration notes, optimization summaries)
├── cache/                  # DXF parse cache (auto-generated .pkl files)
├── uploads/                # User-uploaded DXF/E2K files
└── skills-main/            # Unrelated to this project
```

## Important Notes

- **Config path**: `config/config.json` (inside `config/` directory, not root)
- **File paths**: Use `os.path.join()` for cross-platform compatibility
- **DXF parsing fallback**: UTF-8 → CP950 → GBK → auto-recovery. Re-save as DXF 2018 if parsing fails.
- **Float precision**: Use configured decimal places from INSUNITS
- **Database growth**: Can reach 3.8GB on large projects; consider cleanup
- **INSUNITS=0 pitfall**: `scale=1`, treats DXF coords as meters. Real mm drawings create 1000x mismatch.
- **Ignore**: [skills-main/](skills-main/) is unrelated to this project
