"""
共線偵測模組
CollinearGroup, check_collinear_overlap, merge_collinear_chain 等函式
"""
from typing import Tuple, Optional, List, Dict
from dataclasses import dataclass, field

from .primitives import (
    Vector2D,
    LineSegment,
    are_lines_parallel,
    perpendicular_distance_averaged,
    calculate_overlap_region,
)
from .parallel import UnionFind


@dataclass
class CollinearGroup:
    """共線重疊群組"""
    group_id: int
    layer: str
    segment_ids: List[int] = field(default_factory=list)
    original_total_length: float = 0.0  # 原始線段總長度
    merged_length: float = 0.0          # 合併後長度
    duplicate_length: float = 0.0       # 重複長度
    merged_start: Tuple[float, float] = (0.0, 0.0)
    merged_end: Tuple[float, float] = (0.0, 0.0)
    members: List[dict] = field(default_factory=list)  # 成員詳情


def check_collinear_overlap(
    seg1: dict,
    seg2: dict,
    distance_tolerance: float = 5.0,
    angle_tolerance: float = 1.0,
    min_overlap: float = 1.0
) -> Optional[dict]:
    """
    檢查兩條線段是否共線重疊

    共線條件：
    1. 平行（方向向量夾角 < angle_tolerance）
    2. 垂直距離 < distance_tolerance
    3. 有投影重疊 >= min_overlap

    Args:
        seg1, seg2: 線段資料 dict，需包含 id, start_x, start_y, end_x, end_y, length
        distance_tolerance: 共線距離容許誤差 (mm)，預設 5mm
        angle_tolerance: 角度容許誤差 (度)，預設 1°
        min_overlap: 最小重疊長度 (mm)，預設 1mm

    Returns:
        dict 包含重疊資訊，如果不是共線重疊則返回 None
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

    # 步驟 2: 檢查垂直距離是否接近 0（共線條件）
    dist = perpendicular_distance_averaged(line1, line2)
    if dist is None or dist > distance_tolerance:
        return None

    # 步驟 3: 計算投影重疊
    overlap = calculate_overlap_region(line1, line2)
    if overlap is None or overlap['length'] < min_overlap:
        return None

    return {
        'perpendicular_distance': dist,
        'overlap_length': overlap['length'],
        'overlap_start': overlap['start'],
        'overlap_end': overlap['end'],
        't_start': overlap['t_start'],
        't_end': overlap['t_end']
    }


def merge_intervals(intervals: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    """
    合併重疊的區間（經典區間合併演算法）

    Args:
        intervals: 區間列表 [(start, end), ...]

    Returns:
        合併後的區間列表
    """
    if not intervals:
        return []

    # 先按起點排序
    sorted_intervals = sorted(intervals, key=lambda x: x[0])
    result = [sorted_intervals[0]]

    for start, end in sorted_intervals[1:]:
        last_start, last_end = result[-1]
        if start <= last_end:  # 有重疊或相鄰
            # 合併區間
            result[-1] = (last_start, max(last_end, end))
        else:
            # 不重疊，新增區間
            result.append((start, end))

    return result


def project_point_to_line(
    point: Tuple[float, float],
    line_origin: Tuple[float, float],
    line_direction: Vector2D
) -> float:
    """
    將點投影到直線上，返回參數 t

    Args:
        point: 要投影的點 (x, y)
        line_origin: 直線原點 (x, y)
        line_direction: 直線方向（單位向量）

    Returns:
        參數 t，表示投影點在直線上的位置
    """
    dx = point[0] - line_origin[0]
    dy = point[1] - line_origin[1]
    return dx * line_direction.x + dy * line_direction.y


def merge_collinear_chain(segments: List[dict]) -> Optional[CollinearGroup]:
    """
    合併共線重疊線段鏈

    演算法：
    1. 選擇最長線段作為參考
    2. 投影所有端點到參考方向
    3. 使用區間合併演算法
    4. 產生合併後的線段

    Args:
        segments: 同一共線群組的線段列表

    Returns:
        CollinearGroup 物件
    """
    if not segments:
        return None

    if len(segments) == 1:
        seg = segments[0]
        return CollinearGroup(
            group_id=0,
            layer=seg.get('layer', seg.get('dxf_layer', '')),
            segment_ids=[seg['id']],
            original_total_length=seg['length'],
            merged_length=seg['length'],
            duplicate_length=0.0,
            merged_start=(seg['start_x'], seg['start_y']),
            merged_end=(seg['end_x'], seg['end_y']),
            members=[{
                'id': seg['id'],
                'length': seg['length'],
                'start': (seg['start_x'], seg['start_y']),
                'end': (seg['end_x'], seg['end_y'])
            }]
        )

    # 計算原始總長度
    original_total = sum(seg['length'] for seg in segments)

    # 選擇最長線段作為參考
    ref_seg = max(segments, key=lambda s: s['length'])
    ref_line = LineSegment(
        (ref_seg['start_x'], ref_seg['start_y']),
        (ref_seg['end_x'], ref_seg['end_y'])
    )
    ref_vec = ref_line.direction_vector()
    ref_len = ref_vec.length()

    if ref_len < 1e-10:
        return None

    ref_vec_norm = Vector2D(ref_vec.x / ref_len, ref_vec.y / ref_len)
    ref_origin = ref_line.start

    # 投影所有線段端點到參考方向，收集區間
    intervals: List[Tuple[float, float]] = []
    members: List[dict] = []

    for seg in segments:
        t_start = project_point_to_line(
            (seg['start_x'], seg['start_y']),
            ref_origin,
            ref_vec_norm
        )
        t_end = project_point_to_line(
            (seg['end_x'], seg['end_y']),
            ref_origin,
            ref_vec_norm
        )

        # 確保 t_start < t_end
        if t_start > t_end:
            t_start, t_end = t_end, t_start

        intervals.append((t_start, t_end))

        members.append({
            'id': seg['id'],
            'length': seg['length'],
            'start': (seg['start_x'], seg['start_y']),
            'end': (seg['end_x'], seg['end_y']),
            't_start': t_start,
            't_end': t_end
        })

    # 合併區間
    merged_intervals = merge_intervals(intervals)

    # 計算合併後總長度
    merged_length = sum(end - start for start, end in merged_intervals)

    # 如果只有一個區間，計算合併後的線段座標
    if len(merged_intervals) == 1:
        t_min, t_max = merged_intervals[0]
        merged_start = (
            ref_origin[0] + t_min * ref_vec_norm.x,
            ref_origin[1] + t_min * ref_vec_norm.y
        )
        merged_end = (
            ref_origin[0] + t_max * ref_vec_norm.x,
            ref_origin[1] + t_max * ref_vec_norm.y
        )
    else:
        # 多個區間，取整體範圍
        t_min = merged_intervals[0][0]
        t_max = merged_intervals[-1][1]
        merged_start = (
            ref_origin[0] + t_min * ref_vec_norm.x,
            ref_origin[1] + t_min * ref_vec_norm.y
        )
        merged_end = (
            ref_origin[0] + t_max * ref_vec_norm.x,
            ref_origin[1] + t_max * ref_vec_norm.y
        )

    layer = ref_seg.get('layer', ref_seg.get('dxf_layer', ''))

    return CollinearGroup(
        group_id=0,
        layer=layer,
        segment_ids=[seg['id'] for seg in segments],
        original_total_length=original_total,
        merged_length=merged_length,
        duplicate_length=original_total - merged_length,
        merged_start=merged_start,
        merged_end=merged_end,
        members=members
    )


def find_collinear_groups(
    segments: List[dict],
    distance_tolerance: float = 5.0,
    angle_tolerance: float = 1.0,
    min_overlap: float = 1.0
) -> List[CollinearGroup]:
    """
    偵測共線重疊線段群組

    Args:
        segments: 線段資料列表
        distance_tolerance: 共線距離容許誤差 (mm)
        angle_tolerance: 角度容許誤差 (度)
        min_overlap: 最小重疊長度 (mm)

    Returns:
        CollinearGroup 列表
    """
    if not segments:
        return []

    # 使用 Union-Find 來合併相關線段
    uf = UnionFind()

    # 建立 ID 到線段的對應
    seg_by_id: Dict[int, dict] = {seg['id']: seg for seg in segments}

    # 對每對線段檢查是否共線重疊
    n = len(segments)
    for i in range(n):
        seg1 = segments[i]
        for j in range(i + 1, n):
            seg2 = segments[j]

            # 檢查是否共線重疊
            overlap_info = check_collinear_overlap(
                seg1, seg2, distance_tolerance, angle_tolerance, min_overlap
            )

            if overlap_info is not None:
                # 合併到同一群組
                uf.union(seg1['id'], seg2['id'])

    # 取得所有群組
    raw_groups = uf.get_groups()

    # 建立 CollinearGroup 物件
    result: List[CollinearGroup] = []
    group_id = 0

    for root, member_ids in raw_groups.items():
        if len(member_ids) < 2:
            # 單一線段不構成群組（沒有重疊問題）
            continue

        group_id += 1

        # 取得群組內的所有線段
        group_segments = [seg_by_id[sid] for sid in member_ids]

        # 合併線段鏈
        merged_group = merge_collinear_chain(group_segments)
        if merged_group:
            merged_group.group_id = group_id
            result.append(merged_group)

    return result


def find_collinear_groups_by_layer(
    segments: List[dict],
    distance_tolerance: float = 5.0,
    angle_tolerance: float = 1.0,
    min_overlap: float = 1.0
) -> Dict[str, List[CollinearGroup]]:
    """
    按圖層分組偵測共線重疊線段

    Args:
        segments: 線段資料列表
        distance_tolerance: 共線距離容許誤差 (mm)
        angle_tolerance: 角度容許誤差 (度)
        min_overlap: 最小重疊長度 (mm)

    Returns:
        Dict[layer_name, List[CollinearGroup]]
    """
    # 按圖層分組
    by_layer: Dict[str, List[dict]] = {}
    for seg in segments:
        layer = seg.get('layer', seg.get('dxf_layer', ''))
        if layer not in by_layer:
            by_layer[layer] = []
        by_layer[layer].append(seg)

    # 對每個圖層偵測群組
    result: Dict[str, List[CollinearGroup]] = {}
    for layer, layer_segments in by_layer.items():
        groups = find_collinear_groups(
            layer_segments,
            distance_tolerance,
            angle_tolerance,
            min_overlap
        )
        if groups:
            result[layer] = groups

    return result


def collinear_groups_to_dict(groups: List[CollinearGroup]) -> List[dict]:
    """
    將 CollinearGroup 列表轉換為 dict 列表（用於 JSON 序列化）
    """
    result = []
    for g in groups:
        result.append({
            'group_id': g.group_id,
            'layer': g.layer,
            'segment_ids': g.segment_ids,
            'original_total_length': g.original_total_length,
            'merged_length': g.merged_length,
            'duplicate_length': g.duplicate_length,
            'merged_start': g.merged_start,
            'merged_end': g.merged_end,
            'members': g.members
        })
    return result
