"""
走廊轉角處理模組
detect_corridor_corners, connect_centerlines_at_corners 等函式
"""
import math
from typing import Tuple, Optional, List, Dict

from .primitives import (
    point_distance,
)
from .types import (
    CenterlineSegment,
    ThicknessMatch,
    CorridorCorner,
)


def line_line_intersection_extended(
    p1: Tuple[float, float], p2: Tuple[float, float],
    p3: Tuple[float, float], p4: Tuple[float, float]
) -> Optional[Tuple[float, float]]:
    """
    計算兩條直線（無限延伸）的交點
    """
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    x4, y4 = p4

    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-10:
        return None  # 平行線

    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denom

    ix = x1 + t * (x2 - x1)
    iy = y1 + t * (y2 - y1)

    return (ix, iy)


def get_centerline_direction_angle(cl: CenterlineSegment) -> float:
    """取得中心線的方向角度 (弧度)"""
    dx = cl.end[0] - cl.start[0]
    dy = cl.end[1] - cl.start[1]
    return math.atan2(dy, dx)


def classify_corner_by_angles(angles: List[float]) -> str:
    """
    根據中心線角度判斷轉角類型

    Returns:
        'L' - 兩條中心線成角度（轉彎）
        'T' - 三條中心線交會（T 型交叉）
        '+' - 四條以上中心線交會
        'continuation' - 幾乎同向（走廊延續，不是轉角）
        'endpoint' - 單一端點
    """
    if len(angles) < 2:
        return 'endpoint'

    if len(angles) == 2:
        # 計算兩個角度的差異
        diff = abs(angles[0] - angles[1])
        # 正規化到 [0, pi]
        diff = min(diff, 2 * math.pi - diff)

        if diff > math.radians(45):  # 角度差 > 45度視為轉角
            return 'L'
        else:
            return 'continuation'  # 幾乎同向，走廊延續

    elif len(angles) == 3:
        return 'T'

    else:  # >= 4
        return '+'


def detect_corridor_corners(
    centerlines: List[CenterlineSegment],
    parallel_pairs: List[Tuple[dict, dict, 'ThicknessMatch']],
    tolerance: float = 50.0
) -> List[CorridorCorner]:
    """
    偵測走廊轉角 - Pac-Man 模式的核心函式 (改進版：延伸相交)

    Args:
        centerlines: 中心線列表
        parallel_pairs: 平行牆對列表（用於取得牆壁資訊）
        tolerance: 搜尋範圍容差 (mm)

    Returns:
        CorridorCorner 列表
    """
    if not centerlines:
        return []

    corners = []
    corner_id = 1

    MAX_EXTENSION_DIST = 600.0 

    # 步驟 1: 建立中心線索引與端點列表
    endpoints = []
    for cl in centerlines:
        # 計算方向向量 (正規化)
        dx = cl.end[0] - cl.start[0]
        dy = cl.end[1] - cl.start[1]
        length = math.sqrt(dx*dx + dy*dy)
        if length < 1e-6:
            continue
        
        dir_vec = (dx/length, dy/length)
        
        # start 端點: 向外延伸的方向是 "反向"
        endpoints.append({
            'cl': cl,
            'type': 'start',
            'pos': cl.start,
            'ext_dir': (-dir_vec[0], -dir_vec[1]),
             # 原始線段向量 (用於判斷垂直)
            'line_vec': dir_vec
        })
        
        # end 端點: 向外延伸的方向是 "正向"
        endpoints.append({
            'cl': cl,
            'type': 'end',
            'pos': cl.end,
            'ext_dir': dir_vec,
            'line_vec': dir_vec
        })

    used_endpoints = set() # 記錄已處理的端點 (cl_id, type)
    
    # 步驟 2: 尋找轉角
    for i, ep1 in enumerate(endpoints):
        key1 = (ep1['cl'].id, ep1['type'])
        if key1 in used_endpoints:
            continue

        best_corner_candidate = None
        min_dist_to_intersection = float('inf')
        
        # 尋找與 ep1 形成最佳轉角的 ep2
        for j, ep2 in enumerate(endpoints):
            if i == j: continue
            if ep1['cl'].id == ep2['cl'].id: continue # 同一條線忽略

            key2 = (ep2['cl'].id, ep2['type'])
            if key2 in used_endpoints:
                continue

            # 1. 檢查角度 (需接近 90 度，或 T 型)
            # 點積接近 0 表示垂直
            dot = ep1['line_vec'][0] * ep2['line_vec'][0] + ep1['line_vec'][1] * ep2['line_vec'][1]
            
            # 如果是平行的 (abs(dot) > 0.9)，則不是轉角 (是延續或平行線)
            if abs(dot) > 0.8: # > ~36度 視為非垂直
                continue

            # 2. 計算延伸交點
            p1_start = ep1['pos']
            p1_end   = (ep1['pos'][0] + ep1['line_vec'][0], ep1['pos'][1] + ep1['line_vec'][1])
            
            p2_start = ep2['pos']
            p2_end   = (ep2['pos'][0] + ep2['line_vec'][0], ep2['pos'][1] + ep2['line_vec'][1])

            intersection = line_line_intersection_extended(p1_start, p1_end, p2_start, p2_end)
            
            if not intersection:
                continue

            # 3. 驗證交點距離
            dist1 = point_distance(ep1['pos'], intersection)
            dist2 = point_distance(ep2['pos'], intersection)

            # 檢查是否為"延伸"方向 (t > 0)
            vec1_to_int = (intersection[0] - ep1['pos'][0], intersection[1] - ep1['pos'][1])
            dot_dir1 = vec1_to_int[0] * ep1['ext_dir'][0] + vec1_to_int[1] * ep1['ext_dir'][1]
            
            vec2_to_int = (intersection[0] - ep2['pos'][0], intersection[1] - ep2['pos'][1])
            dot_dir2 = vec2_to_int[0] * ep2['ext_dir'][0] + vec2_to_int[1] * ep2['ext_dir'][1]

            # 容許一點點的反向 (例如 -10mm)
            if dot_dir1 < -10.0 or dot_dir2 < -10.0:
                continue

            # 限制最大延伸距離
            if dist1 > MAX_EXTENSION_DIST or dist2 > MAX_EXTENSION_DIST:
                continue

            # 如果都符合，這是一個候選轉角
            total_dist = dist1 + dist2
            if total_dist < min_dist_to_intersection:
                min_dist_to_intersection = total_dist
                best_corner_candidate = {
                    'pos': intersection,
                    'ep2_idx': j,
                    'dist1': dist1,
                    'dist2': dist2,
                    'ep2': ep2
                }

        # 如果找到了最佳轉角候選
        if best_corner_candidate:
            ep2_idx = best_corner_candidate['ep2_idx']
            ep2 = best_corner_candidate['ep2']
            key2 = (ep2['cl'].id, ep2['type'])
            
            # 標記為已使用
            used_endpoints.add(key1)
            used_endpoints.add(key2)
            
            # 收集資訊
            cl_ids = [ep1['cl'].id, ep2['cl'].id]
            centerline_endpoints = [
                (ep1['cl'].id, ep1['type']),
                (ep2['cl'].id, ep2['type'])
            ]
            
            # 收集 wall segment ids
            wall_segment_ids = []
            wall_segment_ids.extend([ep1['cl'].source_pair[0], ep1['cl'].source_pair[1]])
            wall_segment_ids.extend([ep2['cl'].source_pair[0], ep2['cl'].source_pair[1]])

            corners.append(CorridorCorner(
                id=corner_id,
                position=best_corner_candidate['pos'],
                corner_type='L', # 暫定 L，連接階段會處理
                connected_centerline_ids=cl_ids,
                centerline_endpoints=centerline_endpoints,
                wall_segment_ids=list(set(wall_segment_ids))
            ))
            corner_id += 1

    return corners


def is_main_corridor(
    centerline: CenterlineSegment,
    corner_position: Tuple[float, float],
    all_segments: List[dict],
    tolerance: float = 50.0
) -> bool:
    """
    判斷中心線是否為主走廊（用於 T 型交叉）

    Args:
        centerline: 要判斷的中心線
        corner_position: 轉角位置
        all_segments: 所有線段
        tolerance: 判斷容差

    Returns:
        True 如果是主走廊（牆壁在兩側延續）
    """
    # 取得中心線的來源牆段 ID
    source_ids = set([centerline.source_pair[0], centerline.source_pair[1]])

    # 找出來源牆段
    source_walls = [seg for seg in all_segments if seg['id'] in source_ids]

    if len(source_walls) < 2:
        return False

    cl_start = centerline.start
    cl_end = centerline.end
    cl_length = point_distance(cl_start, cl_end)

    if cl_length < 1e-6:
        return False

    # 計算轉角在中心線上的投影參數 t
    dx = cl_end[0] - cl_start[0]
    dy = cl_end[1] - cl_start[1]

    t = ((corner_position[0] - cl_start[0]) * dx +
         (corner_position[1] - cl_start[1]) * dy) / (dx*dx + dy*dy)

    # 如果轉角位置在中心線中間（不在端點附近），則為主走廊
    margin = tolerance / cl_length
    is_in_middle = (t > margin) and (t < 1 - margin)

    return is_in_middle


def identify_main_corridor_in_t_junction(
    centerlines: List[CenterlineSegment],
    corner: CorridorCorner,
    all_segments: List[dict]
) -> Optional[int]:
    """
    在 T 型交叉中識別主走廊

    Args:
        centerlines: 參與交叉的中心線列表
        corner: 轉角資訊
        all_segments: 所有線段

    Returns:
        主走廊的中心線 ID，如果無法判斷則返回 None
    """
    # 取得參與交叉的中心線
    cls_at_corner = [cl for cl in centerlines if cl.id in corner.connected_centerline_ids]

    # 方法 1: 用牆壁連續性判斷
    for cl in cls_at_corner:
        if is_main_corridor(cl, corner.position, all_segments):
            return cl.id

    # 方法 2: 用長度判斷（較長的為主走廊）
    if cls_at_corner:
        longest = max(cls_at_corner, key=lambda c: c.length)
        return longest.id

    return None


def _project_point_to_line(
    point: Tuple[float, float],
    line_start: Tuple[float, float],
    line_end: Tuple[float, float]
) -> Tuple[float, float]:
    """將點投影到直線上"""
    dx = line_end[0] - line_start[0]
    dy = line_end[1] - line_start[1]

    length_sq = dx*dx + dy*dy
    if length_sq < 1e-10:
        return line_start

    t = ((point[0] - line_start[0]) * dx +
         (point[1] - line_start[1]) * dy) / length_sq

    # 限制 t 在 [0, 1] 範圍內
    t = max(0, min(1, t))

    return (
        line_start[0] + t * dx,
        line_start[1] + t * dy
    )


def _process_l_corner(
    cl_dict: Dict[int, CenterlineSegment],
    corner: CorridorCorner,
    modified_ids: set
) -> None:
    """處理 L 型轉角"""
    if len(corner.connected_centerline_ids) != 2:
        return

    cl1_id, cl2_id = corner.connected_centerline_ids
    cl1 = cl_dict.get(cl1_id)
    cl2 = cl_dict.get(cl2_id)

    if cl1 is None or cl2 is None:
        return

    # 判斷哪個端點靠近轉角
    cl1_near_start = point_distance(cl1.start, corner.position) < point_distance(cl1.end, corner.position)
    cl2_near_start = point_distance(cl2.start, corner.position) < point_distance(cl2.end, corner.position)

    # 延伸中心線求交點
    intersection = line_line_intersection_extended(
        cl1.start, cl1.end,
        cl2.start, cl2.end
    )

    if intersection is None:
        return  # 平行線，無法求交點

    # 修改 cl1 端點
    if cl1_near_start:
        new_cl1 = CenterlineSegment(
            id=cl1.id,
            source_pair=cl1.source_pair,
            layer=cl1.layer,
            wall_thickness=cl1.wall_thickness,
            start=intersection,
            end=cl1.end,
            length=point_distance(intersection, cl1.end),
            is_broken=True,
            parent_id=cl1.parent_id or cl1.id
        )
    else:
        new_cl1 = CenterlineSegment(
            id=cl1.id,
            source_pair=cl1.source_pair,
            layer=cl1.layer,
            wall_thickness=cl1.wall_thickness,
            start=cl1.start,
            end=intersection,
            length=point_distance(cl1.start, intersection),
            is_broken=True,
            parent_id=cl1.parent_id or cl1.id
        )

    # 修改 cl2 端點
    if cl2_near_start:
        new_cl2 = CenterlineSegment(
            id=cl2.id,
            source_pair=cl2.source_pair,
            layer=cl2.layer,
            wall_thickness=cl2.wall_thickness,
            start=intersection,
            end=cl2.end,
            length=point_distance(intersection, cl2.end),
            is_broken=True,
            parent_id=cl2.parent_id or cl2.id
        )
    else:
        new_cl2 = CenterlineSegment(
            id=cl2.id,
            source_pair=cl2.source_pair,
            layer=cl2.layer,
            wall_thickness=cl2.wall_thickness,
            start=cl2.start,
            end=intersection,
            length=point_distance(cl2.start, intersection),
            is_broken=True,
            parent_id=cl2.parent_id or cl2.id
        )

    cl_dict[cl1_id] = new_cl1
    cl_dict[cl2_id] = new_cl2
    modified_ids.add(cl1_id)
    modified_ids.add(cl2_id)


def _process_t_junction(
    cl_dict: Dict[int, CenterlineSegment],
    corner: CorridorCorner,
    modified_ids: set
) -> None:
    """處理 T 型交叉"""
    main_id = corner.is_main_corridor_id
    if main_id is None:
        # 無法判斷主走廊，改用 L 型處理方式
        return

    main_cl = cl_dict.get(main_id)
    if main_cl is None:
        return

    # 處理各分支
    for cl_id in corner.connected_centerline_ids:
        if cl_id == main_id:
            continue  # 主走廊不修改

        branch_cl = cl_dict.get(cl_id)
        if branch_cl is None:
            continue

        # 判斷分支的哪個端點靠近交叉點
        branch_near_start = point_distance(branch_cl.start, corner.position) < point_distance(branch_cl.end, corner.position)

        # 計算分支終點：投影到主走廊中心線上
        if branch_near_start:
            branch_endpoint = branch_cl.start
        else:
            branch_endpoint = branch_cl.end

        # 投影到主走廊中心線
        termination_point = _project_point_to_line(
            branch_endpoint,
            main_cl.start,
            main_cl.end
        )

        # 修改分支端點
        if branch_near_start:
            new_branch = CenterlineSegment(
                id=branch_cl.id,
                source_pair=branch_cl.source_pair,
                layer=branch_cl.layer,
                wall_thickness=branch_cl.wall_thickness,
                start=termination_point,
                end=branch_cl.end,
                length=point_distance(termination_point, branch_cl.end),
                is_broken=True,
                parent_id=branch_cl.parent_id or branch_cl.id
            )
        else:
            new_branch = CenterlineSegment(
                id=branch_cl.id,
                source_pair=branch_cl.source_pair,
                layer=branch_cl.layer,
                wall_thickness=branch_cl.wall_thickness,
                start=branch_cl.start,
                end=termination_point,
                length=point_distance(branch_cl.start, termination_point),
                is_broken=True,
                parent_id=branch_cl.parent_id or branch_cl.id
            )

        cl_dict[cl_id] = new_branch
        modified_ids.add(cl_id)


def _process_plus_intersection(
    cl_dict: Dict[int, CenterlineSegment],
    corner: CorridorCorner,
    modified_ids: set
) -> None:
    """
    處理 + 型交叉
    目前實作：保持原樣，讓現有的 apply_pacman_stop_conditions 處理
    """
    pass


def connect_centerlines_at_corners(
    centerlines: List[CenterlineSegment],
    corners: List[CorridorCorner],
    all_segments: List[dict]
) -> List[CenterlineSegment]:
    """
    將中心線在轉角處連接 - Pac-Man 模式的核心連接邏輯

    處理：
    - L 型轉角：兩條中心線延伸交會
    - T 型交叉：主走廊穿過，分支終止於主走廊中心線
    - + 型交叉：各中心線在中心點交會

    Args:
        centerlines: 中心線列表
        corners: 轉角列表
        all_segments: 所有線段（用於判斷主走廊）

    Returns:
        修改後的中心線列表
    """
    if not corners:
        return centerlines

    # 建立中心線 ID -> 物件的對應
    cl_dict = {cl.id: cl for cl in centerlines}
    modified_ids = set()

    for corner in corners:
        if corner.corner_type == 'continuation':
            continue

        elif corner.corner_type == 'L':
            _process_l_corner(cl_dict, corner, modified_ids)

        elif corner.corner_type == 'T':
            main_id = identify_main_corridor_in_t_junction(
                list(cl_dict.values()), corner, all_segments
            )
            corner.is_main_corridor_id = main_id
            _process_t_junction(cl_dict, corner, modified_ids)

        elif corner.corner_type == '+':
            _process_plus_intersection(cl_dict, corner, modified_ids)

    return list(cl_dict.values())
