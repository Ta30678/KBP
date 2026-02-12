"""
E2K Parser for ETABS Structural Model Files
解析 ETABS E2K 結構檔案，提取樓層、梁、柱、軸線資訊
用於在 DXF 牆量計算工具中疊加顯示結構位置
"""
import re
from dataclasses import dataclass, asdict
from typing import Dict, List, Tuple, Optional


@dataclass
class E2KStory:
    """樓層資料"""
    name: str
    height: float       # 樓層高度（公尺）
    elevation: float    # 樓層標高（公尺）


@dataclass
class E2KGrid:
    """軸線資料"""
    label: str
    direction: str      # 'X' or 'Y'
    coordinate: float   # 座標（公尺）


@dataclass
class E2KBeam:
    """梁資料"""
    name: str
    story: str
    section: str
    start_x: float      # 公尺
    start_y: float
    end_x: float
    end_y: float
    width: float = 0.0   # 梁寬（公尺），從 section 名稱解析
    depth: float = 0.0   # 梁深（公尺），從 section 名稱解析


@dataclass
class E2KColumn:
    """柱資料"""
    name: str
    story: str
    section: str
    x: float             # 公尺
    y: float
    depth: float         # 斷面深度（公尺）
    breadth: float       # 斷面寬度（公尺）


class E2KParser:
    """解析 ETABS E2K 結構檔案"""

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.force_unit: str = 'UNKNOWN'
        self.length_unit: str = 'M'
        self.length_to_meters: float = 1.0
        self.stories: List[E2KStory] = []
        self.points: Dict[str, Tuple[float, float]] = {}  # {name: (x, y)}
        self.line_connectivities: Dict[str, dict] = {}     # {name: {type, pt1, pt2}}
        self.line_assigns: Dict[str, List[dict]] = {}      # {name: [{story, section}]}
        self.frame_sections: Dict[str, dict] = {}          # {name: {depth, breadth}}
        self.grids: List[E2KGrid] = []
        self._parsed = False

    def parse(self):
        """解析 E2K 檔案"""
        with open(self.filepath, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()

        self._parse_controls(content)
        self._parse_stories(content)
        self._parse_points(content)
        self._parse_connectivities(content)
        self._parse_line_assigns(content)
        self._parse_frame_sections(content)
        self._parse_grids(content)
        self._parsed = True

    def _get_section(self, content: str, header: str) -> str:
        """提取指定區段的內容（從 header 到下一個 $ 區段）"""
        pattern = re.escape(header) + r'\s*\n(.*?)(?=\n\s*\$|\Z)'
        match = re.search(pattern, content, re.DOTALL)
        return match.group(1) if match else ''

    def _parse_controls(self, content: str):
        """Parse $ CONTROLS block and normalize E2K units."""
        section = self._get_section(content, '$ CONTROLS')
        if not section:
            return

        # E2K format: UNITS "FORCE_UNIT" "LENGTH_UNIT"
        match = re.search(
            r'UNITS\s+"([^"]+)"\s+"([^"]+)"',
            section,
            re.IGNORECASE
        )
        if not match:
            return

        self.force_unit = match.group(1).strip().upper()

        raw_length_unit = match.group(2).strip().upper()
        unit_aliases = {
            'METER': 'M',
            'METERS': 'M',
            'MTR': 'M',
            'MTRS': 'M',
            'MILLIMETER': 'MM',
            'MILLIMETERS': 'MM',
            'CENTIMETER': 'CM',
            'CENTIMETERS': 'CM',
            'FEET': 'FT',
            'FOOT': 'FT',
            'INCH': 'IN',
            'INCHES': 'IN',
        }
        normalized_length_unit = unit_aliases.get(raw_length_unit, raw_length_unit)

        unit_to_meter_map = {
            'M': 1.0,
            'CM': 0.01,
            'MM': 0.001,
            'KM': 1000.0,
            'IN': 0.0254,
            'FT': 0.3048,
            'YD': 0.9144,
        }

        self.length_unit = normalized_length_unit
        self.length_to_meters = unit_to_meter_map.get(normalized_length_unit, 1.0)

    def _to_meters(self, value: float) -> float:
        """Convert E2K length value to meters."""
        return value * self.length_to_meters

    def _parse_stories(self, content: str):
        """解析樓層資訊 - $ STORIES - IN SEQUENCE FROM TOP"""
        section = self._get_section(content, '$ STORIES - IN SEQUENCE FROM TOP')
        if not section:
            return

        # E2K format: STORY "name"  HEIGHT value
        story_pattern = re.compile(
            r'STORY\s+"([^"]+)"\s+HEIGHT\s+([\d.eE+-]+)',
            re.IGNORECASE
        )

        raw_stories = []
        for match in story_pattern.finditer(section):
            name = match.group(1)
            height = self._to_meters(float(match.group(2)))
            raw_stories.append((name, height))

        # 計算標高（從頂部往下累積）
        elevation = 0.0
        for name, height in raw_stories:
            self.stories.append(E2KStory(
                name=name,
                height=height,
                elevation=elevation
            ))
            elevation -= height

    def _parse_points(self, content: str):
        """解析節點座標 - $ POINT COORDINATES"""
        section = self._get_section(content, '$ POINT COORDINATES')
        if not section:
            return

        # E2K format: POINT "name"  x  y
        point_pattern = re.compile(
            r'POINT\s+"([^"]+)"\s+([\d.eE+-]+)\s+([\d.eE+-]+)'
        )

        for match in point_pattern.finditer(section):
            name = match.group(1)
            x = self._to_meters(float(match.group(2)))
            y = self._to_meters(float(match.group(3)))
            self.points[name] = (x, y)

    def _parse_connectivities(self, content: str):
        """解析線元素連接 - $ LINE CONNECTIVITIES"""
        section = self._get_section(content, '$ LINE CONNECTIVITIES')
        if not section:
            return

        # E2K format: LINE "name" BEAM/COLUMN "pt1" "pt2"
        line_pattern = re.compile(
            r'LINE\s+"([^"]+)"\s+(BEAM|COLUMN)\s+"([^"]+)"\s+"([^"]+)"',
            re.IGNORECASE
        )

        for match in line_pattern.finditer(section):
            name = match.group(1)
            elem_type = match.group(2).upper()
            pt1 = match.group(3)
            pt2 = match.group(4)
            self.line_connectivities[name] = {
                'type': elem_type,
                'pt1': pt1,
                'pt2': pt2
            }

    def _parse_line_assigns(self, content: str):
        """解析線元素指派 - $ LINE ASSIGNS"""
        section = self._get_section(content, '$ LINE ASSIGNS')
        if not section:
            return

        # E2K format: LINEASSIGN "name" "story" SECTION "section_name" ...
        assign_pattern = re.compile(
            r'LINEASSIGN\s+"([^"]+)"\s+"([^"]+)"\s+.*?SECTION\s+"([^"]+)"'
        )

        for match in assign_pattern.finditer(section):
            name = match.group(1)
            story = match.group(2)
            section_name = match.group(3)
            if name not in self.line_assigns:
                self.line_assigns[name] = []
            self.line_assigns[name].append({
                'story': story,
                'section': section_name
            })

    @staticmethod
    def _parse_section_dimensions(section_name: str) -> Tuple[Optional[float], Optional[float]]:
        """從斷面名稱解析尺寸 (dim1, dim2) 公尺

        Section 命名慣例（單位：公分）：
            C80X100C420SD490 → Column 80cm × 100cm → (0.80, 1.00)
            6B70X100C420     → Beam 寬70cm 深100cm → (0.70, 1.00)
            SB25X50          → 小梁 寬25cm 深50cm  → (0.25, 0.50)
            3.5sb35X65       → 小梁 寬35cm 深65cm  → (0.35, 0.65)

        Returns:
            (dim1_m, dim2_m) 或 (None, None)
        """
        match = re.search(r'(\d+)\s*[xX×]\s*(\d+)', section_name)
        if match:
            dim1 = float(match.group(1)) / 100.0  # cm → m
            dim2 = float(match.group(2)) / 100.0
            return dim1, dim2
        return None, None

    def _parse_frame_sections(self, content: str):
        """解析斷面資訊 - $ FRAME SECTIONS"""
        section = self._get_section(content, '$ FRAME SECTIONS')
        if not section:
            return

        # E2K format: FRAMESECTION "name" ... D value B value
        # Use strict number pattern to avoid matching 'e' from words
        num = r'(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)'
        frame_pattern = re.compile(
            r'FRAMESECTION\s+"([^"]+)"[^\n]*?'
            r'\bD\s+' + num + r'[^\n]*?'
            r'\bB\s+' + num
        )

        for match in frame_pattern.finditer(section):
            name = match.group(1)
            depth = self._to_meters(float(match.group(2)))
            breadth = self._to_meters(float(match.group(3)))
            self.frame_sections[name] = {
                'depth': depth,
                'breadth': breadth
            }

    def _parse_grids(self, content: str):
        """解析軸線 - $ GRIDS"""
        section = self._get_section(content, '$ GRIDS')
        if not section:
            return

        # Format 1: GRID "GLOBAL" LABEL "name" DIR "X" COORD value ...
        grid_pattern1 = re.compile(
            r'GRID\s+"[^"]*"\s+LABEL\s+"([^"]+)"\s+DIR\s+"(X|Y)"\s+COORD\s+([\d.eE+-]+)',
            re.IGNORECASE
        )

        for match in grid_pattern1.finditer(section):
            label = match.group(1)
            direction = match.group(2).upper()
            coordinate = self._to_meters(float(match.group(3)))
            self.grids.append(E2KGrid(
                label=label,
                direction=direction,
                coordinate=coordinate
            ))

        # Format 2 (fallback): GRID "system" "label" X coordinate
        if not self.grids:
            grid_pattern2 = re.compile(
                r'GRID\s+(?:"[^"]*"\s+)?"([^"]+)"\s+'
                r'(X|Y)\s+([\d.eE+-]+)',
                re.IGNORECASE
            )

            for match in grid_pattern2.finditer(section):
                label = match.group(1)
                direction = match.group(2).upper()
                coordinate = self._to_meters(float(match.group(3)))
                self.grids.append(E2KGrid(
                    label=label,
                    direction=direction,
                    coordinate=coordinate
                ))

    def get_stories(self) -> List[dict]:
        """返回樓層列表"""
        if not self._parsed:
            self.parse()
        return [asdict(s) for s in self.stories]

    def get_grids(self) -> List[dict]:
        """返回軸線列表"""
        if not self._parsed:
            self.parse()
        return [asdict(g) for g in self.grids]

    def get_unit_info(self) -> dict:
        """Return parsed E2K unit metadata."""
        if not self._parsed:
            self.parse()

        return {
            'force_unit': self.force_unit,
            'length_unit': self.length_unit,
            'length_to_meters': self.length_to_meters,
        }

    def get_elements_for_story(self, story_name: str) -> dict:
        """返回指定樓層的梁、柱、軸線"""
        if not self._parsed:
            self.parse()

        beams = []
        columns = []

        for line_name, conn in self.line_connectivities.items():
            # 查找此線元素在指定樓層的指派
            assigns = self.line_assigns.get(line_name, [])
            for assign in assigns:
                if assign['story'] != story_name:
                    continue

                pt1_name = conn['pt1']
                pt2_name = conn['pt2']

                if pt1_name not in self.points or pt2_name not in self.points:
                    continue

                pt1 = self.points[pt1_name]
                pt2 = self.points[pt2_name]
                section_name = assign['section']

                if conn['type'] == 'BEAM':
                    # 從 section 名稱解析梁寬/深（cm → m）
                    w, d = self._parse_section_dimensions(section_name)
                    beams.append(asdict(E2KBeam(
                        name=line_name,
                        story=story_name,
                        section=section_name,
                        start_x=pt1[0],
                        start_y=pt1[1],
                        end_x=pt2[0],
                        end_y=pt2[1],
                        width=w if w else 0.3,
                        depth=d if d else 0.6
                    )))
                elif conn['type'] == 'COLUMN':
                    # 優先從 section 名稱解析尺寸
                    w, d = self._parse_section_dimensions(section_name)
                    if w and d:
                        breadth = w
                        depth = d
                    else:
                        sec = self.frame_sections.get(section_name, {})
                        depth = sec.get('depth', 0.5)
                        breadth = sec.get('breadth', 0.5)

                    # 柱用中點座標
                    cx = (pt1[0] + pt2[0]) / 2
                    cy = (pt1[1] + pt2[1]) / 2

                    columns.append(asdict(E2KColumn(
                        name=line_name,
                        story=story_name,
                        section=section_name,
                        x=cx,
                        y=cy,
                        depth=depth,
                        breadth=breadth
                    )))

        return {
            'beams': beams,
            'columns': columns,
            'grids': [asdict(g) for g in self.grids]
        }
