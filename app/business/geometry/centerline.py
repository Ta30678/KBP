"""
中心線計算模組
check_multi_thickness_parallel, calculate_centerline, build_centerlines_from_pairs 等函式
"""
import math
import builtins
from collections import defaultdict
from typing import Tuple, Optional, List, Dict

from .primitives import (
    Vector2D,
    LineSegment,
    are_lines_parallel,
    perpendicular_distance_averaged,
    calculate_overlap_region,
    point_distance,
)
from .types import (
    STANDARD_THICKNESSES,
    STANDARD_TOLERANCE,
    ThicknessMatch,
    CenterlineSegment,
    CenterlineNode,
)
from .parallel import UnionFind
from .collinear import (
    check_collinear_overlap,
    merge_collinear_chain,
)
from .spatial_index import GridIndex, determine_cell_size


def safe_print(*args, **kwargs):
    """Best-effort print for debug output inside geometry calculations."""
    try:
        builtins.print(*args, **kwargs)
    except (BrokenPipeError, OSError, ValueError, UnicodeError):
        pass


# Prevent debug prints from breaking calculation flow when stdout is unavailable.
print = safe_print


def check_multi_thickness_parallel(
    seg1: dict,
    seg2: dict,
    custom_thickness: float = None,
    custom_tolerance: float = 1.0,
    angle_tolerance: float = 1.0,
    min_overlap: float = 10.0,
    unit_scale: float = 1.0
) -> Optional[ThicknessMatch]:
    """
    檢查兩條線段是否匹配任何標準牆厚度或自訂厚度

    標準厚度: 100mm (10cm), 120mm (12cm), 150mm (15cm), 180mm (18cm), 200mm (20cm)
    每個標準厚度的容許誤差為 ±1mm (0.1cm)

    Args:
        seg1, seg2: 線段資料 dict，需包含 id, start_x, start_y, end_x, end_y, length
        custom_thickness: 自訂牆厚度 (mm)，可選
        custom_tolerance: 自訂厚度的容許誤差 (mm)，預設 1.0
        angle_tolerance: 角度容許誤差 (度)，預設 1°
        min_overlap: 最小重疊長度 (mm)，預設 10mm
        unit_scale: 單位縮放比例 (預設 1.0 = mm)

    Returns:
        ThicknessMatch 如果匹配任何厚度，否則返回 None
    """
    line1 = LineSegment(
        (seg1['start_x'], seg1['start_y']),
        (seg1['end_x'], seg1['end_y'])
    )
    line2 = LineSegment(
        (seg2['start_x'], seg2['start_y']),
        (seg2['end_x'], seg2['end_y'])
    )

    # 步驟 1: 檢查平行性
    if not are_lines_parallel(line1, line2, angle_tolerance):
        return None

    # 步驟 2: 計算垂直距離
    dist = perpendicular_distance_averaged(line1, line2)
    if dist is None:
        return None

    # 步驟 3: 檢查重疊
    scaled_min_overlap = min_overlap * unit_scale
    overlap = calculate_overlap_region(line1, line2)
    if overlap is None or overlap['length'] < scaled_min_overlap:
        return None

    # 步驟 4: 檢查是否匹配任何標準厚度
    best_match: Optional[ThicknessMatch] = None
    min_diff = float('inf')

    for thickness_mm in STANDARD_THICKNESSES:
        target_thickness = thickness_mm * unit_scale
        target_tolerance = STANDARD_TOLERANCE * unit_scale

        diff = abs(dist - target_thickness)
        if diff <= target_tolerance and diff < min_diff:
            min_diff = diff
            best_match = ThicknessMatch(
                thickness_mm=thickness_mm,
                actual_distance=dist,
                tolerance_mm=STANDARD_TOLERANCE,
                is_standard=True
            )

    # 步驟 5: 檢查自訂厚度
    if custom_thickness is not None:
        target_custom = custom_thickness * unit_scale
        target_custom_tolerance = custom_tolerance * unit_scale

        diff = abs(dist - target_custom)
        if diff <= target_custom_tolerance:
            if best_match is None or diff < min_diff:
                best_match = ThicknessMatch(
                    thickness_mm=custom_thickness,
                    actual_distance=dist,
                    tolerance_mm=custom_tolerance,
                    is_standard=False
                )

    return best_match


def project_overlap_interval(
    seg_a: dict,
    seg_b: dict
) -> Optional[Tuple[float, float]]:
    """
    將 seg_b 投影到 seg_a 的方向軸上，回傳 seg_a 上被覆蓋的正規化區間 (0-1)。

    Args:
        seg_a: 被投影的參考線段
        seg_b: 投影來源線段

    Returns:
        (t_start, t_end) 正規化到 [0, 1]，若無重疊則回傳 None
    """
    ax, ay = seg_a['start_x'], seg_a['start_y']
    bx, by = seg_a['end_x'], seg_a['end_y']

    vx = bx - ax
    vy = by - ay
    v_len = math.sqrt(vx * vx + vy * vy)

    if v_len < 1e-10:
        return None

    nx = vx / v_len
    ny = vy / v_len

    def project(px, py):
        return ((px - ax) * nx + (py - ay) * ny) / v_len

    t_b_start = project(seg_b['start_x'], seg_b['start_y'])
    t_b_end = project(seg_b['end_x'], seg_b['end_y'])

    if t_b_start > t_b_end:
        t_b_start, t_b_end = t_b_end, t_b_start

    overlap_start = max(0.0, t_b_start)
    overlap_end = min(1.0, t_b_end)

    if overlap_start >= overlap_end:
        return None

    return (overlap_start, overlap_end)


def intervals_overlap(
    interval_a: Tuple[float, float],
    interval_b: Tuple[float, float],
    tolerance: float = 0.01
) -> bool:
    """
    檢查兩個區間是否重疊超過 tolerance。

    Args:
        interval_a: (start, end) 第一個區間
        interval_b: (start, end) 第二個區間
        tolerance: 最小重疊量（正規化值，預設 0.01 = 線段長度的 1%）

    Returns:
        True 表示區間重疊
    """
    overlap_start = max(interval_a[0], interval_b[0])
    overlap_end = min(interval_a[1], interval_b[1])
    return (overlap_end - overlap_start) > tolerance


def find_parallel_pairs_multi_thickness(
    segments: List[dict],
    custom_thickness: float = None,
    custom_tolerance: float = 1.0,
    angle_tolerance: float = 1.0,
    min_overlap: float = 10.0,
    unit_scale: float = 1.0,
    use_distance_priority: bool = True
) -> List[Tuple[dict, dict, ThicknessMatch]]:
    """
    找出所有匹配標準或自訂厚度的平行牆對（僅同一圖層）

    修改版本：
    1. 距離優先：當一條線有多個候選配對時，選擇距離最近的
    2. 嚴格牆厚驗證：如果設定自訂牆厚，配對時必須驗證間距在「設定牆厚 ± tolerance」範圍內
    3. 貪婪配對：已配對的線段不再參與後續配對

    Args:
        segments: 線段資料列表
        custom_thickness: 自訂牆厚度 (mm)，如果設定會嚴格驗證
        custom_tolerance: 自訂厚度的容許誤差 (mm)，預設 1.0
        angle_tolerance: 角度容許誤差 (度)
        min_overlap: 最小重疊長度 (mm)
        unit_scale: 單位縮放比例
        use_distance_priority: 是否使用距離優先貪婪配對

    Returns:
        List of (segment1, segment2, ThicknessMatch) 元組
    """
    if not segments:
        return []

    # 按圖層分組
    by_layer: Dict[str, List[dict]] = {}
    for seg in segments:
        layer = seg.get('layer', seg.get('dxf_layer', ''))
        if layer not in by_layer:
            by_layer[layer] = []
        by_layer[layer].append(seg)

    final_result: List[Tuple[dict, dict, ThicknessMatch]] = []

    # 對每個圖層進行配對
    for layer, layer_segments in by_layer.items():
        n = len(layer_segments)
        
        # 使用空間索引加速（O(n × m) 而非 O(n²)）
        # 格子大小根據最大標準牆厚度 200mm 決定
        cell_size = determine_cell_size(max(STANDARD_THICKNESSES) * unit_scale)
        grid_index = GridIndex(cell_size=cell_size)
        grid_index.build(layer_segments)
        
        # 從空間索引取得候選配對（只有空間上接近的線段才會被配對）
        candidate_segment_pairs = grid_index.get_candidate_pairs()
        
        if not use_distance_priority:
            # 原始邏輯：直接配對（不使用距離優先）
            for seg1, seg2 in candidate_segment_pairs:
                match = check_multi_thickness_parallel(
                    seg1, seg2,
                    custom_thickness, custom_tolerance,
                    angle_tolerance, min_overlap,
                    unit_scale=unit_scale
                )
                if match is not None:
                    final_result.append((seg1, seg2, match))
        else:
            # 新邏輯：距離優先貪婪配對
            # 第一步：收集所有候選配對及其距離
            candidate_pairs = []
            
            for seg1, seg2 in candidate_segment_pairs:
                match = check_multi_thickness_parallel(
                    seg1, seg2,
                    custom_thickness, custom_tolerance,
                    angle_tolerance, min_overlap,
                    unit_scale=unit_scale
                )
                
                if match is not None:
                    candidate_pairs.append({
                        'seg1': seg1,
                        'seg2': seg2,
                        'match': match,
                        'actual_distance': match.actual_distance
                    })
            
            # 第二步：按距離排序（距離越小越優先）
            candidate_pairs.sort(key=lambda x: x['actual_distance'])
            
            # 第三步：區間覆蓋貪婪選擇配對（允許同一線段的不同區段重用）
            segment_pairings = defaultdict(list)  # seg_id -> [(start_t, end_t), ...]

            for candidate in candidate_pairs:
                seg1 = candidate['seg1']
                seg2 = candidate['seg2']
                seg1_id = seg1.get('id')
                seg2_id = seg2.get('id')

                # 計算此配對在兩條線段上的覆蓋區間
                overlap_on_seg1 = project_overlap_interval(seg1, seg2)
                overlap_on_seg2 = project_overlap_interval(seg2, seg1)

                if overlap_on_seg1 is None or overlap_on_seg2 is None:
                    continue

                # 檢查是否與已有配對的區間衝突
                seg1_conflict = any(
                    intervals_overlap(overlap_on_seg1, existing)
                    for existing in segment_pairings[seg1_id]
                )
                seg2_conflict = any(
                    intervals_overlap(overlap_on_seg2, existing)
                    for existing in segment_pairings[seg2_id]
                )

                if seg1_conflict or seg2_conflict:
                    continue

                # 接受配對
                final_result.append((seg1, seg2, candidate['match']))
                segment_pairings[seg1_id].append(overlap_on_seg1)
                segment_pairings[seg2_id].append(overlap_on_seg2)

    return final_result



def find_nearest_endpoint_pairing(
    seg1: dict,
    seg2: dict
) -> Tuple[Tuple[str, str], Tuple[str, str]]:
    """
    找出兩條平行線段端點的最近鄰配對（投影方向匹配）

    使用較長線段的方向作為參考軸，將所有端點投影到此軸上，
    依投影位置配對（位置接近的端點配在一起），避免長短線段
    因歐幾里得距離造成的錯誤配對。

    Args:
        seg1, seg2: 線段資料 dict

    Returns:
        ((A_point_id, B_point_id), (A_point_id, B_point_id)) - 兩組端點配對
    """
    A1 = (seg1['start_x'], seg1['start_y'])
    A2 = (seg1['end_x'], seg1['end_y'])
    B1 = (seg2['start_x'], seg2['start_y'])
    B2 = (seg2['end_x'], seg2['end_y'])

    # 使用較長線段的方向作為投影參考軸
    len1 = seg1.get('length', point_distance(A1, A2))
    len2 = seg2.get('length', point_distance(B1, B2))

    if len1 >= len2:
        ref_start, ref_end = A1, A2
    else:
        ref_start, ref_end = B1, B2

    dx = ref_end[0] - ref_start[0]
    dy = ref_end[1] - ref_start[1]

    # 將所有端點投影到參考方向上
    def proj(px, py):
        return (px - ref_start[0]) * dx + (py - ref_start[1]) * dy

    t_A1 = proj(A1[0], A1[1])
    t_A2 = proj(A2[0], A2[1])
    t_B1 = proj(B1[0], B1[1])
    t_B2 = proj(B2[0], B2[1])

    # 比較兩種配對方式的投影距離差之和
    straight_diff = abs(t_A1 - t_B1) + abs(t_A2 - t_B2)
    cross_diff = abs(t_A1 - t_B2) + abs(t_A2 - t_B1)

    seg1_id = str(seg1['id'])
    seg2_id = str(seg2['id'])

    if straight_diff <= cross_diff:
        pair1 = (f"{seg1_id}_start", f"{seg2_id}_start")
        pair2 = (f"{seg1_id}_end", f"{seg2_id}_end")
    else:
        pair1 = (f"{seg1_id}_start", f"{seg2_id}_end")
        pair2 = (f"{seg1_id}_end", f"{seg2_id}_start")

    return (pair1, pair2)


def calculate_paired_midpoints(
    seg1: dict,
    seg2: dict,
    pairing: Tuple[Tuple[str, str], Tuple[str, str]]
) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    """
    根據端點配對計算兩個中點

    Args:
        seg1, seg2: 線段資料 dict
        pairing: ((pair1_A, pair1_B), (pair2_A, pair2_B)) 配對資訊

    Returns:
        (M1, M2) - 兩個中點座標，用於形成中心線
    """
    def get_point(seg: dict, point_id: str) -> Tuple[float, float]:
        """根據 point_id 取得對應的座標"""
        if point_id.endswith('_start'):
            return (seg['start_x'], seg['start_y'])
        else:
            return (seg['end_x'], seg['end_y'])

    def midpoint(p1: Tuple[float, float], p2: Tuple[float, float]) -> Tuple[float, float]:
        """計算兩點的中點"""
        return ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)

    pair1, pair2 = pairing

    # 取得第一組配對的點
    p1_A = get_point(seg1, pair1[0])
    p1_B = get_point(seg2, pair1[1])
    M1 = midpoint(p1_A, p1_B)

    # 取得第二組配對的點
    p2_A = get_point(seg1, pair2[0])
    p2_B = get_point(seg2, pair2[1])
    M2 = midpoint(p2_A, p2_B)

    return (M1, M2)


def calculate_centerline_by_pairing(
    seg1: dict,
    seg2: dict,
    validate_parallel: bool = True,
    parallel_tolerance: float = 5.0
) -> Tuple[Tuple[float, float], Tuple[float, float], float, Tuple[Tuple[str, str], Tuple[str, str]]]:
    """
    使用識別點配對方法計算中心線

    流程:
    1. 找出投影方向配對（確定 A/B 端方向）
    2. 計算配對的中點
    3. 連接中點形成中心線
    4. 驗證中心線與原線段平行（防呆機制）

    Args:
        seg1, seg2: 線段資料 dict
        validate_parallel: 是否驗證中心線平行於原線段
        parallel_tolerance: 平行驗證的角度容許誤差（度）

    Returns:
        (start_point, end_point, length, pairing_info)
    """
    # Step 1: 找出投影方向配對
    pairing = find_nearest_endpoint_pairing(seg1, seg2)

    # Step 2: 計算配對中點
    M1, M2 = calculate_paired_midpoints(seg1, seg2, pairing)

    # Step 3: 計算中心線長度
    dx = M2[0] - M1[0]
    dy = M2[1] - M1[1]
    length = math.sqrt(dx * dx + dy * dy)

    # Step 4: 防呆機制 - 驗證中心線平行於原線段
    if validate_parallel and length > 1e-6:
        seg1_dir = Vector2D(
            seg1['end_x'] - seg1['start_x'],
            seg1['end_y'] - seg1['start_y']
        ).normalize()

        cl_dir = Vector2D(dx, dy).normalize()

        dot = abs(seg1_dir.dot(cl_dir))
        tolerance_rad = math.radians(parallel_tolerance)
        threshold = math.cos(tolerance_rad)

        if dot < threshold:
            print(f"[WARNING] 中心線不平行於原線段! dot={dot:.4f} < threshold={threshold:.4f}")

    return (M1, M2, length, pairing)


def calculate_centerline(
    seg1: dict,
    seg2: dict
) -> Tuple[Tuple[float, float], Tuple[float, float], float]:
    """
    計算兩條平行線之間的中心線

    中心線的長度以較長線段為基準

    Args:
        seg1, seg2: 線段資料 dict

    Returns:
        (start_point, end_point, length) - 中心線的起點、終點和長度
    """
    line1 = LineSegment(
        (seg1['start_x'], seg1['start_y']),
        (seg1['end_x'], seg1['end_y'])
    )
    line2 = LineSegment(
        (seg2['start_x'], seg2['start_y']),
        (seg2['end_x'], seg2['end_y'])
    )

    # 決定哪條線較長
    len1 = seg1['length']
    len2 = seg2['length']

    if len1 >= len2:
        long_line = line1
        short_line = line2
    else:
        long_line = line2
        short_line = line1

    # 取得長線段的方向向量
    long_vec = long_line.direction_vector()
    long_len = long_vec.length()
    if long_len < 1e-10:
        return ((0, 0), (0, 0), 0)

    # 正規化方向
    long_vec_norm = Vector2D(long_vec.x / long_len, long_vec.y / long_len)

    # 計算垂直方向（用於偏移到中心線）
    perp = Vector2D(-long_vec_norm.y, long_vec_norm.x)

    # 計算垂直距離
    dist = perpendicular_distance_averaged(long_line, short_line)
    if dist is None:
        return ((0, 0), (0, 0), 0)

    # 偏移量是距離的一半（到中心線）
    offset = dist / 2

    # 判斷短線段在長線段的哪一側
    mid_short = short_line.midpoint()
    mid_long = long_line.midpoint()
    to_short = Vector2D(
        mid_short[0] - mid_long[0],
        mid_short[1] - mid_long[1]
    )

    if perp.dot(to_short) < 0:
        offset = -offset

    perp_norm = perp

    # 計算中心線端點
    center_start = (
        long_line.start[0] + offset * perp_norm.x,
        long_line.start[1] + offset * perp_norm.y
    )
    center_end = (
        long_line.end[0] + offset * perp_norm.x,
        long_line.end[1] + offset * perp_norm.y
    )

    center_length = long_len

    return (center_start, center_end, center_length)


def build_centerlines_from_pairs(
    parallel_pairs: List[Tuple[dict, dict, ThicknessMatch]],
    start_id: int = 1,
    use_pairing_method: bool = True
) -> List[CenterlineSegment]:
    """
    從平行牆對生成中心線段

    Args:
        parallel_pairs: find_parallel_pairs_multi_thickness 的結果
        start_id: 起始 ID
        use_pairing_method: 是否使用識別點配對方法（預設 True）

    Returns:
        CenterlineSegment 列表
    """
    centerlines: List[CenterlineSegment] = []
    current_id = start_id

    for seg1, seg2, match in parallel_pairs:
        if use_pairing_method:
            start, end, length, pairing = calculate_centerline_by_pairing(seg1, seg2)
            start_pairing = pairing[0]
            end_pairing = pairing[1]
        else:
            start, end, length = calculate_centerline(seg1, seg2)
            start_pairing = None
            end_pairing = None

        layer = seg1.get('layer', seg1.get('dxf_layer', ''))

        centerline = CenterlineSegment(
            id=current_id,
            source_pair=(seg1['id'], seg2['id']),
            layer=layer,
            wall_thickness=match.thickness_mm,
            start=start,
            end=end,
            length=length,
            is_broken=False,
            parent_id=None,
            start_pairing=start_pairing,
            end_pairing=end_pairing
        )

        centerlines.append(centerline)
        current_id += 1

    return centerlines


def line_line_intersection(
    line1_start: Tuple[float, float],
    line1_end: Tuple[float, float],
    line2_start: Tuple[float, float],
    line2_end: Tuple[float, float],
    tolerance: float = 0.1
) -> Optional[Tuple[float, float]]:
    """
    計算兩條線段的交點

    使用參數化方法：
    Line1: P1 + t * (P2 - P1), t in [0, 1]
    Line2: P3 + s * (P4 - P3), s in [0, 1]

    Args:
        line1_start, line1_end: 第一條線段的端點
        line2_start, line2_end: 第二條線段的端點
        tolerance: 參數容許誤差

    Returns:
        交點座標，如果不相交則返回 None
    """
    # 方向向量
    d1x = line1_end[0] - line1_start[0]
    d1y = line1_end[1] - line1_start[1]
    d2x = line2_end[0] - line2_start[0]
    d2y = line2_end[1] - line2_start[1]

    # 2D 叉積
    cross = d1x * d2y - d1y * d2x

    if abs(cross) < 1e-10:
        return None  # 平行或共線

    # 計算參數
    dx = line2_start[0] - line1_start[0]
    dy = line2_start[1] - line1_start[1]

    t = (dx * d2y - dy * d2x) / cross
    s = (dx * d1y - dy * d1x) / cross

    # 檢查交點是否在兩條線段上
    if -tolerance <= t <= 1 + tolerance and -tolerance <= s <= 1 + tolerance:
        # 計算交點座標
        x = line1_start[0] + t * d1x
        y = line1_start[1] + t * d1y
        return (x, y)

    return None


def detect_wall_contact_points(
    segments: List[dict],
    tolerance: float = 1.0
) -> List[Tuple[Tuple[float, float], List[int]]]:
    """
    偵測原始牆線端點接觸的位置

    Args:
        segments: 線段資料列表
        tolerance: 端點距離容許誤差 (mm)

    Returns:
        List of (contact_point, [segment_ids]) - 接觸點及相關線段 ID
    """
    # 收集所有端點
    endpoints: List[Tuple[Tuple[float, float], int, str]] = []
    for seg in segments:
        endpoints.append(((seg['start_x'], seg['start_y']), seg['id'], 'start'))
        endpoints.append(((seg['end_x'], seg['end_y']), seg['id'], 'end'))

    # 找出接觸點（多條線段端點接近的位置）
    contacts: List[Tuple[Tuple[float, float], List[int]]] = []
    used = set()

    for i, (point1, seg_id1, _) in enumerate(endpoints):
        if i in used:
            continue

        # 找出所有接近此點的端點
        nearby = [seg_id1]
        avg_x = point1[0]
        avg_y = point1[1]
        count = 1

        for j, (point2, seg_id2, _) in enumerate(endpoints):
            if i == j or j in used:
                continue

            dist = point_distance(point1, point2)
            if dist < tolerance:
                used.add(j)
                if seg_id2 not in nearby:
                    nearby.append(seg_id2)
                avg_x += point2[0]
                avg_y += point2[1]
                count += 1

        if len(nearby) >= 2:
            # 這是一個接觸點（至少2條線段）
            contact_point = (avg_x / count, avg_y / count)
            contacts.append((contact_point, nearby))
            used.add(i)

    return contacts


def detect_centerline_intersections(
    centerlines: List[CenterlineSegment],
    tolerance: float = 0.1
) -> List[CenterlineNode]:
    """
    偵測中心線之間的交叉點

    Args:
        centerlines: 中心線列表
        tolerance: 交點參數容許誤差

    Returns:
        CenterlineNode 列表
    """
    nodes: List[CenterlineNode] = []
    node_id = 1

    n = len(centerlines)
    for i in range(n):
        cl1 = centerlines[i]
        for j in range(i + 1, n):
            cl2 = centerlines[j]

            # 檢查是否相交
            intersection = line_line_intersection(
                cl1.start, cl1.end,
                cl2.start, cl2.end,
                tolerance
            )

            if intersection:
                node = CenterlineNode(
                    id=node_id,
                    position=intersection,
                    connected_centerlines=[cl1.id, cl2.id],
                    node_type='intersection'
                )
                nodes.append(node)
                node_id += 1

    return nodes


def deduplicate_nodes(
    nodes: List[CenterlineNode],
    tolerance: float = 0.001
) -> List[CenterlineNode]:
    """
    去除重複的中心線節點

    當多個節點座標非常接近時，只保留一個（保留涉及更多中心線的節點）

    Args:
        nodes: 節點列表
        tolerance: 距離容許誤差（單位與座標相同）

    Returns:
        去重後的節點列表
    """
    if not nodes:
        return []

    unique_nodes: List[CenterlineNode] = []

    for node in nodes:
        is_duplicate = False

        for i, existing in enumerate(unique_nodes):
            dist = point_distance(node.position, existing.position)

            if dist < tolerance:
                # 找到重複節點
                # 保留涉及更多中心線的節點
                if len(node.connected_centerlines) > len(existing.connected_centerlines):
                    unique_nodes[i] = node
                is_duplicate = True
                break

        if not is_duplicate:
            unique_nodes.append(node)

    removed_count = len(nodes) - len(unique_nodes)
    if removed_count > 0:
        print(f"[deduplicate_nodes] 移除 {removed_count} 個重複節點")
        print(f"[deduplicate_nodes] 保留 {len(unique_nodes)} 個唯一節點")

    return unique_nodes


def filter_orphan_nodes(
    nodes: List[CenterlineNode],
    centerlines: List[CenterlineSegment],
    tolerance: float = 0.0001
) -> List[CenterlineNode]:
    """
    過濾孤立節點（沒有中心線經過的節點）

    只保留「至少有一條中心線經過」的節點

    Args:
        nodes: 所有節點列表
        centerlines: 所有中心線列表
        tolerance: 座標比較容許誤差

    Returns:
        過濾後的節點列表（只包含有中心線經過的節點）
    """
    if not nodes or not centerlines:
        return nodes if nodes else []

    # 收集所有中心線的端點座標
    centerline_points = set()

    for cl in centerlines:
        # 加入起點和終點（使用四捨五入避免浮點數誤差）
        start_key = (round(cl.start[0], 4), round(cl.start[1], 4))
        end_key = (round(cl.end[0], 4), round(cl.end[1], 4))
        centerline_points.add(start_key)
        centerline_points.add(end_key)

    # 過濾節點：只保留座標接近某條中心線端點的節點
    valid_nodes = []

    for node in nodes:
        # 檢查節點是否是某條中心線的端點
        is_valid = False
        for cl_point in centerline_points:
            dist = point_distance(node.position, cl_point)
            if dist < tolerance:
                is_valid = True
                break

        if is_valid:
            valid_nodes.append(node)

    removed_count = len(nodes) - len(valid_nodes)
    if removed_count > 0:
        print(f"[filter_orphan_nodes] 移除 {removed_count} 個孤立節點")
        print(f"[filter_orphan_nodes] 保留 {len(valid_nodes)} 個有效節點")

    return valid_nodes


def project_point_to_segment(
    point: Tuple[float, float],
    seg_start: Tuple[float, float],
    seg_end: Tuple[float, float]
) -> Tuple[float, Tuple[float, float]]:
    """
    將點投影到線段上

    Args:
        point: 要投影的點
        seg_start, seg_end: 線段端點

    Returns:
        (t, projected_point) - 參數 t 和投影點座標
    """
    dx = seg_end[0] - seg_start[0]
    dy = seg_end[1] - seg_start[1]
    length_sq = dx * dx + dy * dy

    if length_sq < 1e-10:
        return (0.0, seg_start)

    # 投影參數
    t = ((point[0] - seg_start[0]) * dx + (point[1] - seg_start[1]) * dy) / length_sq

    # 投影點
    proj_x = seg_start[0] + t * dx
    proj_y = seg_start[1] + t * dy

    return (t, (proj_x, proj_y))


def break_centerline_at_points(
    centerline: CenterlineSegment,
    break_points: List[Tuple[float, float]],
    start_id: int
) -> List[CenterlineSegment]:
    """
    在指定的點切斷中心線

    Args:
        centerline: 要切斷的中心線
        break_points: 切斷點列表
        start_id: 新線段的起始 ID

    Returns:
        切斷後的中心線片段列表
    """
    if not break_points:
        return [centerline]

    # 計算每個切斷點在中心線上的參數 t
    points_with_t: List[Tuple[float, Tuple[float, float]]] = []

    for point in break_points:
        t, proj = project_point_to_segment(point, centerline.start, centerline.end)

        # 只保留在線段內部的切斷點 (0 < t < 1)
        if 0.01 < t < 0.99:
            points_with_t.append((t, proj))

    if not points_with_t:
        return [centerline]

    # 按 t 排序
    points_with_t.sort(key=lambda x: x[0])

    # 建立切割點列表（包含起點和終點）
    all_points = [centerline.start]
    for t, proj in points_with_t:
        all_points.append(proj)
    all_points.append(centerline.end)

    # 建立切斷後的線段
    segments: List[CenterlineSegment] = []
    current_id = start_id

    for i in range(len(all_points) - 1):
        start = all_points[i]
        end = all_points[i + 1]

        # 計算長度
        length = point_distance(start, end)

        if length > 0.1:  # 忽略過短的片段
            segment = CenterlineSegment(
                id=current_id,
                source_pair=centerline.source_pair,
                layer=centerline.layer,
                wall_thickness=centerline.wall_thickness,
                start=start,
                end=end,
                length=length,
                is_broken=True,
                parent_id=centerline.id
            )
            segments.append(segment)
            current_id += 1

    return segments if segments else [centerline]


def apply_centerline_breaks(
    centerlines: List[CenterlineSegment],
    nodes: List[CenterlineNode],
    wall_contacts: List[Tuple[Tuple[float, float], List[int]]] = None
) -> List[CenterlineSegment]:
    """
    對所有中心線應用切斷

    Args:
        centerlines: 中心線列表
        nodes: 中心線交叉節點
        wall_contacts: 牆體接觸點（可選）

    Returns:
        切斷後的中心線列表
    """
    # 為每條中心線收集切斷點
    break_points_by_centerline: Dict[int, List[Tuple[float, float]]] = {}

    for cl in centerlines:
        break_points_by_centerline[cl.id] = []

    # 從節點收集切斷點
    for node in nodes:
        for cl_id in node.connected_centerlines:
            if cl_id in break_points_by_centerline:
                break_points_by_centerline[cl_id].append(node.position)

    # 從牆體接觸點收集切斷點（投影到中心線上）
    if wall_contacts:
        for contact_point, segment_ids in wall_contacts:
            for cl in centerlines:
                # 檢查這條中心線的源線段是否在接觸點中
                if cl.source_pair[0] in segment_ids or cl.source_pair[1] in segment_ids:
                    # 將接觸點投影到中心線上
                    t, proj = project_point_to_segment(contact_point, cl.start, cl.end)
                    # 只有當投影點在線段內時才加入
                    if 0.01 < t < 0.99:
                        break_points_by_centerline[cl.id].append(proj)

    # 執行切斷
    result: List[CenterlineSegment] = []
    next_id = max(cl.id for cl in centerlines) + 1 if centerlines else 1

    for cl in centerlines:
        break_points = break_points_by_centerline.get(cl.id, [])
        broken_segments = break_centerline_at_points(cl, break_points, next_id)

        for seg in broken_segments:
            if seg.id >= next_id:
                next_id = seg.id + 1

        result.extend(broken_segments)

    return result


def detect_collinear_centerlines(
    centerlines: List[CenterlineSegment],
    distance_tolerance: float = 5.0,
    angle_tolerance: float = 1.0
) -> List[List[int]]:
    """
    偵測共線重疊的中心線群組

    Args:
        centerlines: 中心線列表
        distance_tolerance: 共線距離容許誤差 (mm)
        angle_tolerance: 角度容許誤差 (度)

    Returns:
        List of [centerline_ids] - 每個子列表是一組共線重疊的中心線 ID
    """
    if not centerlines:
        return []

    print(f"[DEBUG] detect_collinear_centerlines: 輸入 {len(centerlines)} 條中心線")

    # 轉換為 dict 格式以重用現有函式
    segments = []
    for cl in centerlines:
        seg_dict = {
            'id': cl.id,
            'start_x': cl.start[0],
            'start_y': cl.start[1],
            'end_x': cl.end[0],
            'end_y': cl.end[1],
            'length': cl.length,
            'layer': cl.layer
        }
        segments.append(seg_dict)
        print(f"  中心線 {cl.id}: ({cl.start[0]:.1f}, {cl.start[1]:.1f}) -> ({cl.end[0]:.1f}, {cl.end[1]:.1f}), 長度={cl.length:.1f}, 圖層={cl.layer}")

    # 使用 Union-Find 找出共線群組
    uf = UnionFind()

    n = len(segments)
    for i in range(n):
        seg1 = segments[i]
        for j in range(i + 1, n):
            seg2 = segments[j]

            # 檢查是否共線重疊
            overlap_info = check_collinear_overlap(
                seg1, seg2, distance_tolerance, angle_tolerance, min_overlap=1.0
            )

            if overlap_info is not None:
                print(f"  發現共線重疊: 中心線 {seg1['id']} <-> {seg2['id']}, 重疊長度={overlap_info['overlap_length']:.1f}")
                uf.union(seg1['id'], seg2['id'])
            else:
                # 額外診斷：為什麼不是共線？
                from .primitives import LineSegment, are_lines_parallel, perpendicular_distance_averaged, calculate_overlap_region
                line1 = LineSegment((seg1['start_x'], seg1['start_y']), (seg1['end_x'], seg1['end_y']))
                line2 = LineSegment((seg2['start_x'], seg2['start_y']), (seg2['end_x'], seg2['end_y']))
                
                is_parallel = are_lines_parallel(line1, line2, angle_tolerance)
                dist = perpendicular_distance_averaged(line1, line2)
                overlap = calculate_overlap_region(line1, line2)
                
                print(f"  比較 {seg1['id']} vs {seg2['id']}: 平行={is_parallel}, 垂直距離={dist}, 重疊={overlap}")

    # 取得群組
    raw_groups = uf.get_groups()

    # 只返回有重疊的群組（2+ 成員）
    result = []
    for root, member_ids in raw_groups.items():
        if len(member_ids) >= 2:
            result.append(member_ids)

    print(f"  共線群組數量: {len(result)}")
    return result


def merge_overlapping_centerlines(
    centerlines: List[CenterlineSegment],
    overlap_groups: List[List[int]]
) -> List[CenterlineSegment]:
    """
    合併重疊的中心線，避免重複計算

    Args:
        centerlines: 中心線列表
        overlap_groups: 重疊群組（來自 detect_collinear_centerlines）

    Returns:
        合併後的中心線列表
    """
    if not overlap_groups:
        return centerlines

    # 建立 ID 到中心線的對應
    cl_by_id: Dict[int, CenterlineSegment] = {cl.id: cl for cl in centerlines}

    # 標記已處理的中心線
    processed: set = set()

    result: List[CenterlineSegment] = []

    # 處理每個重疊群組
    for group in overlap_groups:
        # 取得群組內的中心線
        group_cls = [cl_by_id[cl_id] for cl_id in group if cl_id in cl_by_id]

        if not group_cls:
            continue

        # 標記為已處理
        for cl in group_cls:
            processed.add(cl.id)

        # 轉換為 dict 格式
        segments = []
        for cl in group_cls:
            segments.append({
                'id': cl.id,
                'start_x': cl.start[0],
                'start_y': cl.start[1],
                'end_x': cl.end[0],
                'end_y': cl.end[1],
                'length': cl.length,
                'layer': cl.layer
            })

        # 使用現有的合併函式
        merged = merge_collinear_chain(segments)

        if merged:
            # 建立合併後的中心線
            # 使用第一條線的屬性
            first_cl = group_cls[0]
            merged_cl = CenterlineSegment(
                id=first_cl.id,
                source_pair=first_cl.source_pair,
                layer=first_cl.layer,
                wall_thickness=first_cl.wall_thickness,
                start=merged.merged_start,
                end=merged.merged_end,
                length=merged.merged_length,
                is_broken=False,
                parent_id=None
            )
            result.append(merged_cl)

    # 加入未被合併的中心線
    for cl in centerlines:
        if cl.id not in processed:
            result.append(cl)

    return result


def merge_adjacent_collinear_centerlines(
    centerlines: List[CenterlineSegment],
    distance_tolerance: float = 5.0,
    angle_tolerance: float = 2.0,
    gap_tolerance: float = 50.0
) -> List[CenterlineSegment]:
    """
    合併相鄰且共線的中心線片段（最終後處理步驟）

    當同圖層、同牆厚、同方向的中心線端點接近時，合併為一條連續線。
    適用於：
    - 斷斷續續的牆體產生的多段中心線
    - 交叉切斷後應重新連接的片段

    Args:
        centerlines: 中心線列表
        distance_tolerance: 共線垂直距離容差 (mm)
        angle_tolerance: 角度容差 (度)
        gap_tolerance: 端點間距容差 (mm)，預設 50mm

    Returns:
        合併後的中心線列表
    """
    if len(centerlines) <= 1:
        return centerlines

    # 按 (layer, wall_thickness) 分組
    groups_key: Dict[str, List[CenterlineSegment]] = {}
    for cl in centerlines:
        key = f"{cl.layer}|{cl.wall_thickness}"
        if key not in groups_key:
            groups_key[key] = []
        groups_key[key].append(cl)

    result: List[CenterlineSegment] = []

    for key, group_cls in groups_key.items():
        if len(group_cls) <= 1:
            result.extend(group_cls)
            continue

        # 使用 Union-Find 對共線且相鄰的中心線分組
        uf = UnionFind()

        for i in range(len(group_cls)):
            cl1 = group_cls[i]
            for j in range(i + 1, len(group_cls)):
                cl2 = group_cls[j]

                # 1. 檢查平行性
                line1 = LineSegment(cl1.start, cl1.end)
                line2 = LineSegment(cl2.start, cl2.end)
                if not are_lines_parallel(line1, line2, angle_tolerance):
                    continue

                # 2. 檢查共線性（垂直距離小）
                dist = perpendicular_distance_averaged(line1, line2)
                if dist is None or dist > distance_tolerance:
                    continue

                # 3. 檢查端點接近（任一端點對之間距離小於 gap_tolerance）
                endpoints_close = False
                for ep1 in [cl1.start, cl1.end]:
                    for ep2 in [cl2.start, cl2.end]:
                        if point_distance(ep1, ep2) <= gap_tolerance:
                            endpoints_close = True
                            break
                    if endpoints_close:
                        break

                if not endpoints_close:
                    continue

                # 滿足所有條件，合併
                uf.union(cl1.id, cl2.id)

        # 取得合併群組
        raw_groups = uf.get_groups()
        merged_ids: set = set()

        for root, member_ids in raw_groups.items():
            if len(member_ids) < 2:
                continue

            # 取得群組內的中心線
            group_members = [cl for cl in group_cls if cl.id in member_ids]
            if len(group_members) < 2:
                continue

            for cl in group_members:
                merged_ids.add(cl.id)

            # 選擇最長的中心線作為參考方向
            ref_cl = max(group_members, key=lambda c: c.length)
            ref_line = LineSegment(ref_cl.start, ref_cl.end)
            ref_vec = ref_line.direction_vector()
            ref_len = ref_vec.length()
            if ref_len < 1e-10:
                result.extend(group_members)
                continue

            ref_dir = Vector2D(ref_vec.x / ref_len, ref_vec.y / ref_len)

            # 投影所有端點到參考方向，取極值
            t_values = []
            for cl in group_members:
                for ep in [cl.start, cl.end]:
                    dx = ep[0] - ref_cl.start[0]
                    dy = ep[1] - ref_cl.start[1]
                    t = dx * ref_dir.x + dy * ref_dir.y
                    t_values.append(t)

            t_min = min(t_values)
            t_max = max(t_values)

            merged_start = (
                ref_cl.start[0] + t_min * ref_dir.x,
                ref_cl.start[1] + t_min * ref_dir.y
            )
            merged_end = (
                ref_cl.start[0] + t_max * ref_dir.x,
                ref_cl.start[1] + t_max * ref_dir.y
            )
            merged_length = point_distance(merged_start, merged_end)

            if merged_length < 1.0:
                result.extend(group_members)
                continue

            # 建立合併後的中心線（保留第一條的 source_pair）
            merged_cl = CenterlineSegment(
                id=ref_cl.id,
                source_pair=ref_cl.source_pair,
                layer=ref_cl.layer,
                wall_thickness=ref_cl.wall_thickness,
                start=merged_start,
                end=merged_end,
                length=merged_length,
                is_broken=False,
                parent_id=None
            )
            result.append(merged_cl)

            total_before = sum(cl.length for cl in group_members)
            print(f"[merge_adjacent] 合併 {len(group_members)} 條中心線: "
                  f"合併前總長 {total_before:.1f}, 合併後 {merged_length:.1f}")

        # 加入未被合併的中心線
        for cl in group_cls:
            if cl.id not in merged_ids:
                result.append(cl)

    return result
