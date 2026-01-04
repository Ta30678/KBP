# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**Wall Quantity Calculator (牆量計算工具)** - A Python/Flask web application that replaces Bluebeam for calculating wall quantities from DXF architectural floor plans.

**Problem Solved**: Traditional AutoCAD → PDF → Bluebeam workflow loses layer information and requires manual measurement. This tool parses DXF files directly, preserving layer data for automatic wall classification and quantity calculation.

**Core Principle**: 無結構圖也能完整使用 (Works fully without structural drawings; overlay is optional)

## Common Commands

### Running the Application
```bash
# Install dependencies
pip install -r requirements.txt

# Start server (preferred method)
python run.py

# Alternative: direct execution
python app/api/app.py

# Server runs at http://localhost:5000
```

### Running Tests
```bash
# Individual test files
python tests/test_wall_merger.py      # Parallel wall detection
python tests/test_collinear_merge.py  # Collinear overlap detection
python tests/test_centerline.py       # Centerline calculation
python tests/test_api.py              # API endpoints
python tests/test_database.py         # Database operations

# Run all tests with pytest
pytest tests/

# Generate test DXF file
python create_test_dxf.py
```

### Configuration
Edit [config.json](config.json) to adjust settings without modifying code. Key settings:
- `app.port`: Server port (default: 5000)
- `app.max_content_length_mb`: Max upload size (default: 500MB)
- `wall_detection.default_thickness_mm`: Expected wall thickness (default: 150mm)
- `paths.database`: SQLite database location

## Architecture

### Layered Architecture (Separation of Concerns)
```
┌─────────────────────────────────────────┐
│  app/api/        Presentation Layer     │  Flask REST API endpoints
├─────────────────────────────────────────┤
│  app/input/      Input Layer            │  DXF file parsing, encoding handling
├─────────────────────────────────────────┤
│  app/business/   Business Logic Layer   │  Wall detection, geometry calculations
├─────────────────────────────────────────┤
│  app/data/       Data Layer             │  SQLite database operations
└─────────────────────────────────────────┘
```

### Data Hierarchy
```
Project (專案)
  └─ Building (結構物/棟)
       └─ Floor (樓層)
            └─ WallCategory (牆類型)
                 └─ Segment (線段)
```

### Key Modules

#### [app/api/app.py](app/api/app.py)
Flask REST API server with ~80 endpoints. Handles:
- File upload/parsing
- Project/building/floor CRUD
- Wall category management
- Parallel group detection
- Centerline calculation
- Statistics and export

#### [app/input/dxf_parser.py](app/input/dxf_parser.py)
DXF file parser using `ezdxf`. Features:
- Multi-entity support: LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE, SPLINE, INSERT
- Multi-encoding: UTF-8, CP950 (繁中), GBK (簡中) with auto-recovery
- Extracts DIMSCALE and INSUNITS for coordinate precision
- Decomposes complex entities (polylines, blocks) into line segments

#### [app/business/wall_merger.py](app/business/wall_merger.py)
Core business logic orchestrator. Contains:
- `WallMerger`: Parallel wall detection and grouping
- `CenterlineCalculator`: Centerline generation from wall pairs
- Coordinate precision handling based on INSUNITS

#### [app/business/geometry/](app/business/geometry/)
Modular geometry calculation package (refactored from monolithic `geometry_utils.py`):

**[primitives.py](app/business/geometry/primitives.py)**: Base classes
- `Vector2D`: 2D vector operations
- `LineSegment`: Line segment with start/end points and length
- Basic geometry functions: parallel check, perpendicular distance, overlap calculation

**[parallel.py](app/business/geometry/parallel.py)**: Parallel wall detection
- `ParallelGroup`: Group of parallel line segments with distance and overlap
- `find_parallel_groups()`: Detects double-line walls (two parallel lines = wall sides)
- `UnionFind`: Efficiently groups related segments

**[collinear.py](app/business/geometry/collinear.py)**: Collinear overlap detection
- `CollinearGroup`: Overlapping segments on same line
- `merge_collinear_chain()`: Merges overlapping segments, calculates net length
- Used for deduplication and accurate length calculation

**[centerline.py](app/business/geometry/centerline.py)**: Centerline generation
- `find_parallel_pairs_multi_thickness()`: Finds wall pairs at standard thicknesses (100/120/150/180/200mm)
- `build_centerlines_from_pairs()`: Generates centerlines between parallel walls
- `detect_centerline_intersections()`: Finds intersection points between centerlines
- `apply_centerline_breaks()`: Splits centerlines at intersections
- `merge_overlapping_centerlines()`: Combines overlapping centerline segments

**[intersection.py](app/business/geometry/intersection.py)**: Line intersection
- `line_segment_intersection()`: Computes intersection point of two line segments
- `find_all_intersections()`: Finds all intersection points in a set of segments
- `split_segments_at_intersections()`: Breaks segments at intersection points

**[coverage.py](app/business/geometry/coverage.py)**: Coverage analysis
- `find_wall_coverage_along_centerline()`: Maps which walls cover which centerline portions
- `apply_pacman_stop_conditions()`: "Pac-Man logic" - stops centerline when encountering perpendicular walls

**[corridor.py](app/business/geometry/corridor.py)**: Corridor corner handling
- `detect_corridor_corners()`: Finds L/T/X junctions in centerlines
- `connect_centerlines_at_corners()`: Extends centerlines to connect at corners

**[types.py](app/business/geometry/types.py)**: Data classes
- `CenterlineSegment`, `CenterlineNode`, `CorridorCorner`
- Standard thickness constants

#### [app/data/database.py](app/data/database.py)
SQLite database manager with comprehensive schema:
- Projects, buildings, floors hierarchy
- Wall categories with custom height formulas
- Segments with virtual merging support
- Parallel groups and centerlines
- Collinear merge tracking
- Edit history (for future undo/redo)

## Key Domain Concepts

### Wall Classification
DXF files typically use layer naming conventions:
- **A-WALL-** prefix indicates architectural walls
- Layers encode position: 室內 (indoor), 室外 (outdoor), 梁下 (below beam), 陽台 (balcony)
- Height types: 樓高-梁深 (floor height minus beam depth), 同樓高 (same as floor), 固定高度 (fixed)

### Parallel Wall Detection
Identifies double-line walls (architectural convention: two parallel lines represent wall sides):

Parameters (from [config.json](config.json)):
- `wall_thickness`: Expected wall thickness in mm (e.g., 150mm)
- `thickness_multiplier`: Detection range multiplier (default: 1.5)
  - Searches from 0 to `wall_thickness × thickness_multiplier + tolerance`
- `distance_tolerance_mm`: Perpendicular distance error tolerance (default: 1.0mm)
- `overlap_threshold_mm`: Minimum overlap along parallel direction (default: 5.0mm)

Algorithm:
1. Check if two segments are parallel (angle tolerance)
2. Calculate perpendicular distance between them
3. Verify distance is within expected wall thickness range
4. Check for sufficient overlap along parallel direction
5. Group related segments using Union-Find

### Collinear Overlap Detection
Finds duplicate/overlapping segments on the same line (common in DXF exports):

Parameters:
- `distance_tolerance_mm`: Maximum perpendicular distance to be considered collinear (5.0mm)
- `angle_tolerance_degrees`: Maximum angle difference (1.0°)
- `min_overlap_mm`: Minimum overlap length to merge (1.0mm)

Purpose: Calculate accurate net length by deduplicating overlaps

### Centerline Calculation
Generates centerlines (骨架線) between parallel wall pairs for quantity calculation:

**Standard wall thicknesses**: 100, 120, 150, 180, 200mm (defined in [app/business/geometry/types.py](app/business/geometry/types.py))

**Multi-step process**:
1. **Pair Detection**: Find parallel segments at standard thicknesses
2. **Centerline Generation**: Calculate midpoint lines between pairs
3. **Node Detection**: Find wall contact points and centerline intersections
4. **Breaking**: Split centerlines at intersection points (for accurate lengths)
5. **Merging**: Combine overlapping collinear centerlines
6. **Corner Connection**: Extend centerlines to meet at corridor corners (optional)

**Pac-Man Stop Logic**: Centerlines stop when encountering perpendicular walls (like Pac-Man hitting a wall)

### Coordinate Precision
DXF INSUNITS determines precision:
- `insunits=0`: Unspecified → 2 decimal places (default)
- `insunits=4`: Millimeters → 2 decimal places
- `insunits=5`: Centimeters → 3 decimal places
- `insunits=6`: Meters → 4 decimal places

Configured in [app/business/precision_config.py](app/business/precision_config.py)

## Database Schema

### Core Tables
| Table | Purpose | Key Fields |
|-------|---------|------------|
| `projects` | DXF file projects | id, name, source_file, insunits, coordinate_precision |
| `buildings` | Building structures | id, project_id, code, name, is_basement |
| `floors` | Floor levels | id, building_id, code, name, floor_level |
| `wall_categories` | User-defined wall types | id, project_id, code, name, height_type, height_formula, wall_thickness |
| `layer_mappings` | DXF layer → category mapping | dxf_layer_name, category_id |
| `wall_segments` | Parsed line segments | id, project_id, layer, start_x/y, end_x/y, length, entity_type |
| `parallel_groups` | Detected wall pairs | id, project_id, avg_distance, overlap_length, is_overlap |
| `centerlines` | Generated centerlines | id, project_id, start_x/y, end_x/y, length, wall_thickness |
| `collinear_merge_records` | Collinear merge tracking | original_segment_ids, merged_segment_id |

### Virtual Merging
To avoid modifying original DXF data:
- `is_virtual_merged`: Flag on segments indicates merged status
- `merged_into_segment_id`: Points to virtual merged segment
- `parent_segment_ids`: JSON array tracking which segments were merged
- Queries exclude merged segments by default using `exclude_merged=True`

## API Design Patterns

All endpoints return JSON with consistent structure:
```json
{"success": true, "data": {...}}
{"success": false, "error": "Error message"}
```

### Key Endpoint Categories

**File Processing**:
- `POST /api/upload` → Upload DXF file
- `POST /api/parse` → Parse DXF and create project
- `POST /api/projects/<id>/integrate-collinear` → Merge collinear segments after layer selection

**Hierarchy Management**:
- `GET/POST /api/projects` → List/create projects
- `GET/POST /api/projects/<id>/buildings` → Building CRUD
- `GET/POST /api/buildings/<id>/floors` → Floor CRUD
- `GET/POST /api/projects/<id>/categories` → Wall category CRUD

**Geometry Processing**:
- `POST /api/projects/<id>/detect-groups` → Parallel wall detection
- `POST /api/projects/<id>/detect-collinear-overlaps` → Collinear merge
- `POST /api/projects/<id>/calculate-net-length` → Net length with overlap deduction
- `POST /api/projects/<id>/split-at-intersections` → Split segments at intersections
- `POST /api/projects/<id>/calculate-centerlines` → Generate centerlines
- `POST /api/projects/<id>/calculate-centerlines-from-selection` → Calculate centerlines for selected segments (frontend statistics)

**Data Retrieval**:
- `GET /api/projects/<id>/segments` → Get segments (with filters)
- `GET /api/projects/<id>/centerlines` → Get centerlines
- `GET /api/projects/<id>/summary` → Statistics by category
- `GET /api/projects/<id>/export/csv` → Export to CSV

See [app/api/app.py](app/api/app.py):1332-1383 for complete endpoint list with descriptions.

## Frontend Architecture

**Single-page application**: [static/index.html](static/index.html) (~5000 lines)

**Canvas Visualization**:
- Pan: Click and drag
- Zoom: Mouse wheel
- Multi-select: Shift+click or drag rectangle
- Layer visibility toggle
- Color-coded by wall category

**State Management**: JavaScript objects in global scope
- `currentProject`: Active project data
- `allSegments`: All parsed segments
- `selectedSegments`: Currently selected segments
- `centerlines`: Calculated centerlines

## Development Status

**✅ Completed**:
- DXF parsing with multi-encoding support (tested on 138MB files with 118K segments)
- Layered architecture refactoring (Input/Business/Data/API separation)
- Geometry module refactoring (monolithic → 8 focused modules)
- Parallel wall detection with overlap handling
- Collinear merge with virtual segment support
- Centerline calculation with multi-thickness support
- Intersection detection and splitting
- Complete REST API (80+ endpoints)
- SQLite database with comprehensive schema
- Coordinate precision based on INSUNITS

**⚠️ Partially Implemented**:
- Buildings/floors API complete, but no frontend UI
- Edit history table exists but undo/redo not implemented

**❌ Not Implemented**:
- Canvas segment rendering (segments are parsed but not visualized)
- Layer mapping UI
- Overlay feature (結構圖疊合)
- Frontend integration for CSV export

## Important Notes

### File Paths
Use `os.path.join()` for cross-platform compatibility. Key paths:
- Uploads: `uploads/` directory
- Database: `wall_calculator.db` (root directory)
- Static files: `static/` directory
- Config: `config.json` (root directory)

### DXF Parsing Issues
If parsing fails:
1. Check encoding (parser tries UTF-8 → CP950 → GBK → auto-recovery)
2. Re-save as DXF 2018 format using ODA File Converter or AutoCAD
3. Check for corrupted entities (parser will skip and log)

### Unrelated Content
The [skills-main/](skills-main/) directory contains the Claude Skills repository and is NOT part of this wall calculator project. Ignore it when working on wall calculation features.

### Testing Considerations
- Test files use small DXF samples for speed
- Production tested on 138MB DXF (118K segments)
- Database can grow large (3.8GB observed); consider cleanup strategies
- Float precision: Use configured decimal places from INSUNITS

### Import Paths
After refactoring, use:
```python
from app.data.database import DatabaseManager
from app.input.dxf_parser import DXFParser
from app.business.wall_merger import WallMerger, CenterlineCalculator
from app.business.geometry import Vector2D, LineSegment, find_parallel_groups
from app.business.geometry.centerline import build_centerlines_from_pairs
```

Legacy imports from `geometry_utils` still work (re-exported) but prefer specific module imports.
