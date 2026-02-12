import os
import sys


sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.input.e2k_parser import E2KParser


def _write_e2k(tmp_path, content: str):
    filepath = tmp_path / "sample.e2k"
    filepath.write_text(content, encoding="utf-8")
    return str(filepath)


def test_e2k_mm_is_converted_to_meters(tmp_path):
    filepath = _write_e2k(
        tmp_path,
        """$ CONTROLS
  UNITS  "TON"  "MM"
$ STORIES - IN SEQUENCE FROM TOP
  STORY "1F"  HEIGHT  3000
$ POINT COORDINATES
  POINT "1"  1000  2000
  POINT "2"  4000  2000
$ LINE CONNECTIVITIES
  LINE "B1"  BEAM  "1"  "2"
  LINE "C1"  COLUMN  "1"  "1"
$ LINE ASSIGNS
  LINEASSIGN "B1"  "1F"  SECTION "B30X50"
  LINEASSIGN "C1"  "1F"  SECTION "RECT_COL"
$ FRAME SECTIONS
  FRAMESECTION "RECT_COL"  MATERIAL "CONC"  SHAPE "Rectangular"  D 400  B 600
$ GRIDS
  GRID "GLOBAL" LABEL "A" DIR "X" COORD 1000
  GRID "GLOBAL" LABEL "1" DIR "Y" COORD 2000
""",
    )

    parser = E2KParser(filepath)
    parser.parse()

    unit_info = parser.get_unit_info()
    assert unit_info["length_unit"] == "MM"
    assert unit_info["length_to_meters"] == 0.001

    stories = parser.get_stories()
    assert stories[0]["height"] == 3.0

    grids = parser.get_grids()
    assert any(g["direction"] == "X" and g["coordinate"] == 1.0 for g in grids)
    assert any(g["direction"] == "Y" and g["coordinate"] == 2.0 for g in grids)

    elements = parser.get_elements_for_story("1F")
    beam = elements["beams"][0]
    assert beam["start_x"] == 1.0
    assert beam["start_y"] == 2.0
    assert beam["end_x"] == 4.0
    assert beam["end_y"] == 2.0

    # Beam section 30x50 is interpreted as cm => 0.30m x 0.50m
    assert beam["width"] == 0.3
    assert beam["depth"] == 0.5

    # Column uses FRAMESECTION dimensions in file unit (MM), converted to meters
    column = elements["columns"][0]
    assert column["depth"] == 0.4
    assert column["breadth"] == 0.6


def test_e2k_meter_alias_normalizes_to_meters(tmp_path):
    filepath = _write_e2k(
        tmp_path,
        """$ CONTROLS
  UNITS  "TON"  "METERS"
$ STORIES - IN SEQUENCE FROM TOP
  STORY "RF"  HEIGHT  3.2
""",
    )

    parser = E2KParser(filepath)
    parser.parse()

    unit_info = parser.get_unit_info()
    assert unit_info["length_unit"] == "M"
    assert unit_info["length_to_meters"] == 1.0

    stories = parser.get_stories()
    assert stories[0]["height"] == 3.2

