"""
Geometry 子模組
提供平行線偵測、垂直距離計算、重疊區域分析等幾何計算功能

模組結構:
- primitives: ✅ 基礎類別 (Vector2D, LineSegment) 和基本運算
- parallel: ✅ 平行線偵測 (ParallelPair, ParallelGroup, find_parallel_*)
- collinear: ✅ 共線偵測 (CollinearGroup, check_collinear_*, merge_*)
- types: ✅ 資料類別定義 (CenterlineSegment, CenterlineNode, CorridorCorner)
- centerline: ✅ 中心線計算函式
- coverage: ✅ 覆蓋範圍與小精靈邏輯
- corridor: ✅ 走廊轉角處理

向後相容:
所有原先從 geometry_utils 匯入的內容都可以從此模組匯入
"""

# ==================== 已拆分模組 ====================

# 基礎幾何類別
from .primitives import (
    Vector2D,
    LineSegment,
    are_lines_parallel,
    perpendicular_distance,
    perpendicular_distance_averaged,
    calculate_overlap_region,
    point_distance,
    endpoints_too_close,
)

# 平行線偵測
from .parallel import (
    ParallelPair,
    ParallelGroupMember,
    ParallelGroup,
    UnionFind,
    find_parallel_pair,
    check_segments_related,
    find_parallel_groups,
    find_parallel_groups_by_layer,
)

# 共線偵測
from .collinear import (
    CollinearGroup,
    check_collinear_overlap,
    merge_intervals,
    project_point_to_line,
    merge_collinear_chain,
    find_collinear_groups,
    find_collinear_groups_by_layer,
    collinear_groups_to_dict,
)

# 資料類別定義
from .types import (
    STANDARD_THICKNESSES,
    STANDARD_TOLERANCE,
    ThicknessMatch,
    CenterlineSegment,
    CenterlineNode,
    CorridorCorner,
    centerline_segments_to_dict,
    centerline_nodes_to_dict,
    corridor_corners_to_dict,
)

# 中心線計算
from .centerline import (
    check_multi_thickness_parallel,
    find_parallel_pairs_multi_thickness,
    find_nearest_endpoint_pairing,
    calculate_paired_midpoints,
    calculate_centerline_by_pairing,
    calculate_centerline,
    build_centerlines_from_pairs,
    line_line_intersection,
    detect_wall_contact_points,
    detect_centerline_intersections,
    
    # 中心線進階處理
    project_point_to_segment,
    break_centerline_at_points,
    apply_centerline_breaks,
    detect_collinear_centerlines,
    merge_overlapping_centerlines,
    merge_adjacent_collinear_centerlines,

    # 節點處理（修復 3 和 5）
    deduplicate_nodes,
    filter_orphan_nodes,
)

# 覆蓋範圍與小精靈邏輯
from .coverage import (
    find_segment_coverage_on_centerline,
    find_wall_coverage_along_centerline,
    apply_pacman_stop_conditions,
    find_collision_with_selected_segments,
    trim_centerline_by_coverage,
)

# 走廊轉角處理
from .corridor import (
    line_line_intersection_extended,
    get_centerline_direction_angle,
    classify_corner_by_angles,
    detect_corridor_corners,
    is_main_corridor,
    identify_main_corridor_in_t_junction,
    connect_centerlines_at_corners,
)

# 交點分割
from .intersection import (
    line_segment_intersection,
    find_all_intersections,
    split_segment_at_points,
    split_segments_at_intersections,
)

# ==================== 所有模組已拆分 ====================

__all__ = [
    # 基礎類別 (primitives.py)
    'Vector2D',
    'LineSegment',
    'are_lines_parallel',
    'perpendicular_distance',
    'perpendicular_distance_averaged',
    'calculate_overlap_region',
    'point_distance',
    'endpoints_too_close',
    
    # 平行線相關 (parallel.py)
    'ParallelPair',
    'ParallelGroupMember',
    'ParallelGroup',
    'UnionFind',
    'find_parallel_pair',
    'check_segments_related',
    'find_parallel_groups',
    'find_parallel_groups_by_layer',
    
    # 共線相關 (collinear.py)
    'CollinearGroup',
    'check_collinear_overlap',
    'merge_intervals',
    'project_point_to_line',
    'merge_collinear_chain',
    'find_collinear_groups',
    'find_collinear_groups_by_layer',
    'collinear_groups_to_dict',
    
    # 資料類別 (types.py)
    'STANDARD_THICKNESSES',
    'STANDARD_TOLERANCE',
    'ThicknessMatch',
    'CenterlineSegment',
    'CenterlineNode',
    'CorridorCorner',
    'centerline_segments_to_dict',
    'centerline_nodes_to_dict',
    'corridor_corners_to_dict',
    
    # 中心線計算 (centerline.py)
    'check_multi_thickness_parallel',
    'find_parallel_pairs_multi_thickness',
    'find_nearest_endpoint_pairing',
    'calculate_paired_midpoints',
    'calculate_centerline_by_pairing',
    'calculate_centerline',
    'build_centerlines_from_pairs',
    'line_line_intersection',
    'detect_wall_contact_points',
    'detect_centerline_intersections',
    
    # 覆蓋範圍 (coverage.py)
    'find_segment_coverage_on_centerline',
    'find_wall_coverage_along_centerline',
    'apply_pacman_stop_conditions',
    'find_collision_with_selected_segments',
    'trim_centerline_by_coverage',
    
    # 走廊轉角 (corridor.py)
    'line_line_intersection_extended',
    'get_centerline_direction_angle',
    'classify_corner_by_angles',
    'detect_corridor_corners',
    'is_main_corridor',
    'identify_main_corridor_in_t_junction',
    'connect_centerlines_at_corners',
    
    # 中心線進階處理 (尚未拆分)
    'project_point_to_segment',
    'break_centerline_at_points',
    'apply_centerline_breaks',
    'detect_collinear_centerlines',
    'merge_overlapping_centerlines',
    'merge_adjacent_collinear_centerlines',

    # 節點處理（修復 3 和 5）
    'deduplicate_nodes',
    'filter_orphan_nodes',
]
