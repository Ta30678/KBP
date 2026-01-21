# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Wall Quantity Calculator (牆量計算工具) - A Python/Flask web application that replaces Bluebeam for calculating wall quantities from DXF architectural floor plans.

**Problem solved**: AutoCAD → PDF → Bluebeam workflow loses layer information and requires manual measurement. This tool parses DXF directly, preserving layers for automatic classification.

**Core principle**: 無結構圖也能完整使用 (Tool works fully without structural drawings; overlay is optional)

## Common Commands

```bash
# Install and run
pip install flask flask-cors ezdxf werkzeug
python app.py                      # Server at http://localhost:5000

# Testing
python test_wall_merger.py         # Parallel wall detection
python test_collinear_merge.py     # Collinear overlap detection
python test_centerline.py          # Centerline calculation
python test_api.py                 # API endpoints
python test_database.py            # Database structure
python create_test_dxf.py          # Generate test DXF file
```

**Paths**: Use `os.path.join(os.getcwd(), ...)` for cross-platform compatibility. Uploads go to `uploads/`, database is `wall_calculator.db`.

## Architecture

```
專案 (Project) → 結構物/棟 (Building) → 樓層 (Floor) → 牆類型 (Category) → 線段 (Segments)
```

**Backend (Python/Flask)**
- [app.py](app.py) - REST API server, serves frontend, handles DXF upload/parsing
- [database.py](database.py) - SQLite with `DatabaseManager` class for hierarchical data
- [dxf_parser.py](dxf_parser.py) - Parses LINE, LWPOLYLINE, POLYLINE, ARC, CIRCLE, SPLINE, INSERT entities using `ezdxf`. Multi-encoding support (UTF-8, CP950, GBK)
- [wall_merger.py](wall_merger.py) - `WallMerger` for parallel detection, `CenterlineCalculator` for centerlines
- [geometry_utils.py](geometry_utils.py) - Core geometry: `Vector2D`, `LineSegment`, `ParallelGroup`, `CollinearGroup`, distance/overlap calculations

**Frontend**
- [index.html](index.html) - Single-page app with Canvas for visualization (pan, zoom, multi-select with Shift+click)

## Key Database Tables

| Table | Purpose |
|-------|---------|
| projects | DXF file projects |
| buildings/floors | Hierarchy (implemented but not in frontend) |
| wall_categories | User-defined wall types with height formula |
| wall_segments | Parsed line segments (coords, length, layer) |
| parallel_groups | Detected wall pairs |
| centerlines | Calculated centerlines with thickness |
| edit_history | For Undo/Redo (not yet active) |

## Domain Knowledge

### Wall Classification
- **Position types**: 室內/室外/梁下/版下/陽台/水箱牆
- **Height types**: 樓高-梁深 / 同樓高 / 固定高度
- **DXF convention**: Extract `A-WALL` prefixed layers (建築圖層)

### Parallel Wall Detection
Identifies double-line walls (two parallel lines = wall sides):
- `wall_thickness`: Expected thickness (e.g., 150mm)
- `thickness_multiplier`: Detection range (default 1.5x)
- `tolerance`: Distance error (1.0mm)
- `overlap_threshold`: Minimum overlap (5.0mm)

### Collinear Overlap Detection
Finds overlapping segments on the same line (deduplication):
- `distance_tolerance`: 5.0mm
- `angle_tolerance`: 1°
- Calculates net length excluding duplicates

### Centerline Calculation
Standard thicknesses: 100, 120, 150, 180, 200mm
1. Detect parallel pairs (multi-thickness)
2. Generate centerlines
3. Detect nodes (wall contacts + intersections)
4. Break at intersections, merge overlaps

## API Patterns

All endpoints return `{"success": true/false, "data": ...}` or `{"success": false, "error": "..."}`

**Key endpoints**:
- `POST /api/upload` → `POST /api/parse` - Upload and parse DXF
- `GET/POST /api/projects` - Project CRUD
- `GET /api/projects/<id>/segments` - Get parsed segments
- `POST /api/projects/<id>/detect-groups` - Parallel detection
- `POST /api/projects/<id>/calculate-centerlines` - Generate centerlines
- `GET /api/projects/<id>/export/csv` - Export statistics

See [app.py](app.py) for full endpoint documentation.

## Development Status

**✅ Complete**: DXF parsing (tested 138MB/118K segments), parallel detection, collinear merging, centerline calculation, REST API, database schema

**⚠️ Partial**: Buildings/floors API exists but no frontend UI

**❌ TODO**: Canvas rendering of segments, layer mapping UI, undo/redo, overlay feature, CSV export frontend integration

## Important Notes

- **skills-main/** folder is unrelated (Claude Skills repo, not part of this project)
- DXF encoding: Parser tries UTF-8 → CP950 → GBK → auto-recovery
- Max upload: 500MB
- For failed DXF parsing: re-save as DXF 2018 format using ODA File Converter or AutoCAD
