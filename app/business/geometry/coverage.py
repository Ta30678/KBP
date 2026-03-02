"""
覆蓋範圍與小精靈邏輯模組
find_wall_coverage_along_centerline, apply_pacman_stop_conditions 等函式
"""
import math
import builtins
from typing import Tuple, Optional, List, Dict

def safe_print(*args, **kwargs):
    try:
        builtins.print(*args, **kwargs)
    except (BrokenPipeError, OSError, ValueError, UnicodeError):
        pass

print = safe_print

from .primitives import (
    point_distance,
)
from .types import (
    CenterlineSegment,
    ThicknessMatch,
)
from .centerline import (
    line_line_intersection,
)

# 精度設定：0.01cm = 2 位小數
DEFAULT_PRECISION = 2

def _round_coord(value: float, precision: int = DEFAULT_PRECISION) -> float:
    """四捨五入座標值"""
    return round(value, precision)

def _round_point(point: Tuple[float, float], precision: int = DEFAULT_PRECISION) -> Tuple[float, float]:
    """四捨五入座標點"""
    return (round(point[0], precision), round(point[1], precision))

def _round_range(r: Tuple[float, float], precision: int = 4) -> Tuple[float, float]:
    """四捨五入範圍參數 t（保留 4 位小數以確保精度）"""
    return (round(r[0], precision), round(r[1], precision))


def find_segment_coverage_on_centerline(
    centerline: CenterlineSegment,
    segment: dict,
    tolerance: float = 0.1
) -> Optional[Tuple[float, float]]:
    """
    計算一條線段在中心線上的覆蓋範圍（投影範圍）

    Args:
        centerline: 中心線
        segment: 線段資料 dict
        tolerance: 距離容許誤差 (mm)，預設 0.1mm (0.01cm)

    Returns:
        (t_start, t_end) - 線段投影到中心線的參數範圍 [0, 1]
        如果線段不在中心線附近，返回 None
    """
    # 中心線的方向向量
    cl_dx = centerline.end[0] - centerline.start[0]
    cl_dy = centerline.end[1] - centerline.start[1]
    cl_len_sq = cl_dx * cl_dx + cl_dy * cl_dy

    if cl_len_sq < 1e-10:
        return None

    # 線段端點
    seg_start = (segment['start_x'], segment['start_y'])
    seg_end = (segment['end_x'], segment['end_y'])

    # 計算兩個端點到中心線的投影參數
    def project_to_centerline(point: Tuple[float, float]) -> Tuple[float, float]:
        """返回 (t, perpendicular_distance)"""
        dx = point[0] - centerline.start[0]
        dy = point[1] - centerline.start[1]
        t = (dx * cl_dx + dy * cl_dy) / cl_len_sq

        # 投影點
        proj_x = centerline.start[0] + t * cl_dx
        proj_y = centerline.start[1] + t * cl_dy

        # 垂直距離
        perp_dist = math.sqrt((point[0] - proj_x) ** 2 + (point[1] - proj_y) ** 2)

        return (t, perp_dist)

    t1, dist1 = project_to_centerline(seg_start)
    t2, dist2 = project_to_centerline(seg_end)

    # 檢查線段是否在中心線附近（垂直距離在牆厚度範圍內）
    max_dist = centerline.wall_thickness / 2 + tolerance
    if dist1 > max_dist and dist2 > max_dist:
        return None

    # 取投影範圍
    t_min = min(t1, t2)
    t_max = max(t1, t2)

    return (t_min, t_max)


def find_wall_coverage_along_centerline(
    centerline: CenterlineSegment,
    source_segments: List[dict],
    all_layer_segments: List[dict],
    tolerance: float = 0.1
) -> List[Tuple[float, float]]:
    """
    找出中心線沿線的牆壁覆蓋範圍

    中心線是從兩條平行牆（source_segments）計算出來的。
    這個函數檢查這兩條平行牆實際覆蓋中心線的哪個範圍。

    小精靈停止條件 1：當左/右兩側有一邊斷開時停止
    - 「左右兩側」= 中心線垂直方向的兩條平行牆線
    - 中心線只在兩側牆都覆蓋的範圍內有效

    Args:
        centerline: 中心線
        source_segments: 中心線的來源平行牆對（2條線段）
        all_layer_segments: 同圖層的所有線段（用於延伸覆蓋範圍）
        tolerance: 距離容許誤差 (mm)，預設 0.1mm (0.01cm)

    Returns:
        (start_t, end_t) - 中心線上有牆壁覆蓋的參數範圍 [0, 1]
    """
    if len(source_segments) < 2:
        return []

    # 中心線方向向量（單位向量）
    cl_dx = centerline.end[0] - centerline.start[0]
    cl_dy = centerline.end[1] - centerline.start[1]
    cl_len = math.sqrt(cl_dx * cl_dx + cl_dy * cl_dy)

    if cl_len < 1e-10:
        return []

    cl_dir = (cl_dx / cl_len, cl_dy / cl_len)

    # 垂直方向向量（用來判斷左側/右側）
    perp_dir = (-cl_dir[1], cl_dir[0])

    # 中心線的中點
    cl_mid = (
        (centerline.start[0] + centerline.end[0]) / 2,
        (centerline.start[1] + centerline.end[1]) / 2
    )

    # 分辨左側和右側線段
    def classify_side(segment: dict) -> str:
        """判斷線段在中心線的哪一側"""
        seg_mid_x = (segment['start_x'] + segment['end_x']) / 2
        seg_mid_y = (segment['start_y'] + segment['end_y']) / 2

        # 從中心線中點指向線段中點的向量
        to_seg = (seg_mid_x - cl_mid[0], seg_mid_y - cl_mid[1])

        # 計算與垂直方向的點積
        dot = to_seg[0] * perp_dir[0] + to_seg[1] * perp_dir[1]

        return 'left' if dot > 0 else 'right'

    # 收集左側和右側的覆蓋範圍
    left_coverages: List[Tuple[float, float]] = []
    right_coverages: List[Tuple[float, float]] = []

    # 處理來源線段
    for seg in source_segments:
        side = classify_side(seg)
        # 強制設定來源線段覆蓋完整中心線 [0, 1]
        coverage = (0.0, 1.0)
        if side == 'left':
            left_coverages.append(coverage)
        else:
            right_coverages.append(coverage)

    # 也檢查同圖層的其他線段（可能延伸牆壁）
    source_ids = {seg['id'] for seg in source_segments}
    for seg in all_layer_segments:
        if seg['id'] in source_ids:
            continue
        if seg.get('layer', seg.get('dxf_layer', '')) != centerline.layer:
            continue

        coverage = find_segment_coverage_on_centerline(centerline, seg, tolerance)
        if coverage is not None:
            side = classify_side(seg)
            if side == 'left':
                left_coverages.append(coverage)
            else:
                right_coverages.append(coverage)

    # 合併每一側的覆蓋範圍 (保留斷點/間隙)
    def merge_coverages(coverages: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        """合併重疊的覆蓋範圍，返回範圍列表 (保留間隙)"""
        if not coverages:
            return []

        # 按起始位置排序
        sorted_covs = sorted(coverages, key=lambda c: c[0])

        # 合併
        merged = [sorted_covs[0]]
        for cov in sorted_covs[1:]:
            # 如果與上一個範圍重疊或接續 (允許小容差)
            if cov[0] <= merged[-1][1] + 0.02: 
                # 合併
                merged[-1] = (merged[-1][0], max(merged[-1][1], cov[1]))
            else:
                merged.append(cov)

        return merged

    left_ranges = [_round_range(r) for r in merge_coverages(left_coverages)]
    right_ranges = [_round_range(r) for r in merge_coverages(right_coverages)]

    # DEBUG logs (使用格式化精度)
    if len(left_ranges) > 1 or len(right_ranges) > 1:
        print(f"  [Coverage] CL {centerline.id}: Left={left_ranges}, Right={right_ranges}")

    # 計算兩組範圍的交集
    final_ranges = []
    
    if not left_ranges or not right_ranges:
        print(f"  [Coverage] CL {centerline.id}: One side empty (L:{len(left_ranges)}, R:{len(right_ranges)})")
        return []

    for l_start, l_end in left_ranges:
        for r_start, r_end in right_ranges:
            inter_start = max(l_start, r_start)
            inter_end = min(l_end, r_end)
            
            if inter_start < inter_end - 0.001: 
                final_start = max(0.0, inter_start)
                final_end = min(1.0, inter_end)
                
                if final_start < final_end:
                   final_ranges.append((final_start, final_end))
    
    if not final_ranges:
        print(f"  [Coverage] CL {centerline.id}: No intersection range found.")

    return final_ranges


def trim_centerline_by_coverage(
    centerline: CenterlineSegment,
    start_t: float,
    end_t: float,
    new_id: int
) -> Optional[CenterlineSegment]:
    """
    根據覆蓋範圍裁剪中心線

    Args:
        centerline: 原始中心線
        start_t: 起始參數 [0, 1]
        end_t: 結束參數 [0, 1]
        new_id: 新中心線的 ID

    Returns:
        裁剪後的中心線，如果範圍無效則返回 None
    """
    if start_t >= end_t or start_t >= 1.0 or end_t <= 0.0:
        return None

    # 限制範圍在 [0, 1]
    start_t = max(0.0, min(1.0, start_t))
    end_t = max(0.0, min(1.0, end_t))

    # 計算新的端點（並四捨五入）
    cl_dx = centerline.end[0] - centerline.start[0]
    cl_dy = centerline.end[1] - centerline.start[1]

    new_start = _round_point((
        centerline.start[0] + start_t * cl_dx,
        centerline.start[1] + start_t * cl_dy
    ))
    new_end = _round_point((
        centerline.start[0] + end_t * cl_dx,
        centerline.start[1] + end_t * cl_dy
    ))

    new_length = _round_coord(point_distance(new_start, new_end))

    if new_length < 1.0:  # 忽略過短的線段
        return None

    return CenterlineSegment(
        id=new_id,
        source_pair=centerline.source_pair,
        layer=centerline.layer,
        wall_thickness=_round_coord(centerline.wall_thickness),
        start=new_start,
        end=new_end,
        length=new_length,
        is_broken=True,
        parent_id=centerline.id
    )


def find_collision_with_selected_segments(
    centerline: CenterlineSegment,
    all_selected_segments: List[dict],
    source_segment_ids: set,
    tolerance: float = 0.1
) -> List[Tuple[float, Tuple[float, float]]]:
    """
    找出中心線與選取線段的碰撞點

    小精靈停止條件 2：當中心線碰到任何選取的物件時停止

    Args:
        centerline: 中心線
        all_selected_segments: 用戶選取的所有線段（包括其他圖層）
        source_segment_ids: 中心線的來源線段 ID（排除這些）
        tolerance: 距離容許誤差 (mm)，預設 0.1mm (0.01cm)

    Returns:
        碰撞點列表 [(t, (x, y)), ...] - t 是中心線上的參數位置
    """
    collisions: List[Tuple[float, Tuple[float, float]]] = []

    # 中心線方向向量
    cl_dx = centerline.end[0] - centerline.start[0]
    cl_dy = centerline.end[1] - centerline.start[1]
    cl_len_sq = cl_dx * cl_dx + cl_dy * cl_dy

    if cl_len_sq < 1e-10:
        return collisions

    # 正規化中心線向量
    cl_len = math.sqrt(cl_len_sq)
    cl_dir = (cl_dx / cl_len, cl_dy / cl_len)
    
    # 垂直方向向量
    cl_perp = (-cl_dir[1], cl_dir[0])
    
    # 將 source_segment_ids 轉換為字串集合以確保類型匹配
    source_ids_str = {str(sid) for sid in source_segment_ids}

    for seg in all_selected_segments:
        # 跳過來源線段
        seg_id_str = str(seg.get('id', ''))
        if seg_id_str in source_ids_str:
            continue
        # 兼容: 如果有 original_id 且與來源相同，也跳過
        if 'original_id' in seg and str(seg['original_id']) in source_ids_str:
            continue

        seg_start = (seg['start_x'], seg['start_y'])
        seg_end = (seg['end_x'], seg['end_y'])

        # 1. 角度檢查：只對「接近垂直」的線段進行碰撞停止
        seg_dx = seg_end[0] - seg_start[0]
        seg_dy = seg_end[1] - seg_start[1]
        seg_len = math.sqrt(seg_dx*seg_dx + seg_dy*seg_dy)
        
        if seg_len < 1e-6:
            continue
            
        seg_dir = (seg_dx / seg_len, seg_dy / seg_len)
        dot = cl_dir[0] * seg_dir[0] + cl_dir[1] * seg_dir[1]
        
        # 如果點積接近 1 或 -1，表示平行，忽略
        if abs(dot) > 0.8:
            continue

        # 2. 方法一：傳統線段相交偵測
        intersection = line_line_intersection(
            centerline.start, centerline.end,
            seg_start, seg_end,
            tolerance=tolerance
        )

        if intersection is not None:
            # 計算交點在中心線上的參數 t
            dx = intersection[0] - centerline.start[0]
            dy = intersection[1] - centerline.start[1]
            t = (dx * cl_dx + dy * cl_dy) / cl_len_sq

            if -0.05 < t < 1.05:
                t_clamped = max(0.0, min(1.0, t))
                collisions.append((t_clamped, intersection))
                continue  # 已找到交點，不需要再用其他方法

        # 3. 方法二：檢查垂直線段是否「真正擋住」中心線路徑
        #    條件：線段的兩個端點必須分別在中心線的兩側（真正跨越）
        #    而不是只有一個端點恰好在投影範圍內
        
        # 計算兩個端點到中心線的「符號垂直距離」（正/負代表左右兩側）
        pt1_dx = seg_start[0] - centerline.start[0]
        pt1_dy = seg_start[1] - centerline.start[1]
        pt2_dx = seg_end[0] - centerline.start[0]
        pt2_dy = seg_end[1] - centerline.start[1]
        
        # 符號垂直距離（正=左側，負=右側）
        signed_dist1 = pt1_dx * cl_perp[0] + pt1_dy * cl_perp[1]
        signed_dist2 = pt2_dx * cl_perp[0] + pt2_dy * cl_perp[1]
        
        # 檢查線段是否跨越中心線（兩端點在不同側）
        crosses_centerline = (signed_dist1 * signed_dist2) < 0
        
        if not crosses_centerline:
            # 線段沒有跨越中心線，不應該阻擋
            continue
        
        # 計算中心線上的投影位置
        t_proj1 = (pt1_dx * cl_dx + pt1_dy * cl_dy) / cl_len_sq
        t_proj2 = (pt2_dx * cl_dx + pt2_dy * cl_dy) / cl_len_sq
        
        # 找出線段與中心線的交點參數（線段實際穿過的位置）
        # 使用線性插值：t = t1 + (t2-t1) * |d1| / (|d1| + |d2|)
        abs_d1 = abs(signed_dist1)
        abs_d2 = abs(signed_dist2)
        if abs_d1 + abs_d2 > 1e-6:
            t_cross = t_proj1 + (t_proj2 - t_proj1) * abs_d1 / (abs_d1 + abs_d2)
            
            if 0.0 < t_cross < 1.0:
                # 真正的阻擋點
                blocking_pt = (
                    centerline.start[0] + t_cross * cl_dx,
                    centerline.start[1] + t_cross * cl_dy
                )
                collisions.append((t_cross, blocking_pt))
                print(f"    [Blocking] Segment {seg_id_str} crosses at t={t_cross:.3f}")

    return collisions


def apply_pacman_stop_conditions(
    centerlines: List[CenterlineSegment],
    all_selected_segments: List[dict],
    parallel_pairs: List[Tuple[dict, dict, 'ThicknessMatch']],
    tolerance: float = 0.1
) -> List[CenterlineSegment]:
    """
    對所有中心線應用小精靈停止條件
    """
    if not centerlines:
        return []

    # 建立線段 ID → 線段資料的查詢表
    seg_by_id: Dict = {}
    for seg1, seg2, _ in parallel_pairs:
        seg_by_id[seg1['id']] = seg1
        seg_by_id[seg2['id']] = seg2
    for seg in all_selected_segments:
        seg_by_id[seg['id']] = seg

    # 使用 source_pair 屬性（而非位置索引）建立來源線段對應表
    # 這樣即使 centerlines 經過合併/切斷後順序改變，仍能正確對應
    source_pairs_by_centerline: Dict[int, Tuple[dict, dict]] = {}
    for cl in centerlines:
        src_id1, src_id2 = cl.source_pair
        seg1 = seg_by_id.get(src_id1)
        seg2 = seg_by_id.get(src_id2)
        if seg1 is not None and seg2 is not None:
            source_pairs_by_centerline[cl.id] = (seg1, seg2)

    result: List[CenterlineSegment] = []
    # 修正：從目前中心線的最大ID開始，避免重複
    if centerlines:
        next_id = max(cl.id for cl in centerlines) + 1
    else:
        next_id = 1

    for cl in centerlines:
        source_pair = source_pairs_by_centerline.get(cl.id)
        if source_pair is None:
            # 如果沒有配對資訊（可能是其他方式生成的），嘗試尋找或保留
            result.append(cl)
            continue

        source_segments = [source_pair[0], source_pair[1]]
        source_ids = {source_pair[0]['id'], source_pair[1]['id']}

        # 步驟 1: 找出牆壁覆蓋範圍列表
        coverage_ranges = find_wall_coverage_along_centerline(
            cl,
            source_segments,
            all_selected_segments,
            tolerance
        )

        if not coverage_ranges:
            print(f"[PacMan] CL {cl.id}: Removed (No wall coverage overlap)")
            continue
        
        if len(coverage_ranges) > 1 or (coverage_ranges and (coverage_ranges[0][0] > 0.01 or coverage_ranges[-1][1] < 0.99)):
             print(f"[PacMan] CL {cl.id}: Coverage ranges: {coverage_ranges}")

        # 對每一個覆蓋範圍進行處理
        for cov_start, cov_end in coverage_ranges:
            if cov_end - cov_start < 0.01: 
                continue

            current_start = cov_start
            current_end = cov_end

            # 步驟 2: 找出與其他線段的碰撞點
            # collisions = find_collision_with_selected_segments(
            #     cl,
            #     all_selected_segments,
            #     source_ids,
            #     tolerance
            # )
            collisions = []

            # 過濾並應用碰撞
            # valid_collisions = []
            # for t, pt in collisions:
            #      if current_start - 0.01 < t < current_end + 0.01:
            #          valid_collisions.append((t, pt))
            # 
            # collisions = valid_collisions
            # 
            # if collisions:
            #     collisions.sort(key=lambda x: x[0])
            #     print(f"[PacMan] CL {cl.id} (Range {current_start:.2f}-{current_end:.2f}): Found {len(collisions)} collisions")
            #     
            #     for t, _ in collisions:
            #         if t > current_start and t < current_end:
            #              print(f"  -> Collision at t={t:.2f}, Trimming End")
            #              current_end = t
            #              break
                
            # 步驟 4: 裁剪並建立新線段
            if abs(current_start - 0.0) < 0.01 and abs(current_end - 1.0) < 0.01:
                # 保留原始
                if len(coverage_ranges) == 1:
                    result.append(cl)
                else:
                    trimmed = trim_centerline_by_coverage(cl, 0.0, 1.0, next_id)
                    if trimmed: 
                        result.append(trimmed)
                        next_id += 1
            else:
                # 裁剪
                print(f"[PacMan] CL {cl.id}: Trimming to [{current_start:.2f}, {current_end:.2f}]")
                trimmed = trim_centerline_by_coverage(cl, current_start, current_end, next_id)
                if trimmed:
                    result.append(trimmed)
                    next_id += 1

    return result
