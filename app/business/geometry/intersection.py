"""
交點計算與線段分割模組
處理線段交點偵測和在交點處分割線段
"""
import math
from typing import List, Tuple, Optional, Dict, Set
import numpy as np

# 精度設定
DEFAULT_PRECISION = 2


def _round_coord(value: float, precision: int = DEFAULT_PRECISION) -> float:
    """四捨五入座標值"""
    return round(value, precision)


def _round_point(point: Tuple[float, float], precision: int = DEFAULT_PRECISION) -> Tuple[float, float]:
    """四捨五入座標點"""
    return (round(point[0], precision), round(point[1], precision))


def line_segment_intersection(
    p1: Tuple[float, float], p2: Tuple[float, float],
    p3: Tuple[float, float], p4: Tuple[float, float],
    tolerance: float = 0.01
) -> Optional[Tuple[float, float]]:
    """
    計算兩線段的交點（如果存在）
    
    Args:
        p1, p2: 第一條線段的端點
        p3, p4: 第二條線段的端點
        tolerance: 端點判斷容差（忽略太靠近端點的交點）
    
    Returns:
        交點座標，如果不相交或交點在端點則返回 None
    """
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    x4, y4 = p4
    
    # 計算方向向量
    dx1 = x2 - x1
    dy1 = y2 - y1
    dx2 = x4 - x3
    dy2 = y4 - y3
    
    # 計算行列式
    denom = dx1 * dy2 - dy1 * dx2
    
    # 平行檢查
    if abs(denom) < 1e-10:
        return None
    
    # 計算參數 t1 和 t2
    dx3 = x3 - x1
    dy3 = y3 - y1
    
    t1 = (dx3 * dy2 - dy3 * dx2) / denom
    t2 = (dx3 * dy1 - dy3 * dx1) / denom
    
    # 檢查交點是否在兩線段內部（排除端點）
    # 端點容差：避免在極靠近端點處分割
    endpoint_margin = tolerance / max(
        math.sqrt(dx1*dx1 + dy1*dy1),
        math.sqrt(dx2*dx2 + dy2*dy2),
        0.001
    )
    
    if endpoint_margin < t1 < 1 - endpoint_margin and endpoint_margin < t2 < 1 - endpoint_margin:
        # 交點在兩線段內部
        ix = x1 + t1 * dx1
        iy = y1 + t1 * dy1
        return _round_point((ix, iy))
    
    return None


def find_all_intersections(segments: List[dict]) -> Dict[int, List[Tuple[float, float]]]:
    """
    找出所有線段之間的交點
    
    Args:
        segments: 線段列表，每個需包含 id, start_x, start_y, end_x, end_y
    
    Returns:
        字典：{segment_id: [交點列表]}
    """
    intersections: Dict[int, List[Tuple[float, float]]] = {}
    
    n = len(segments)
    if n < 2:
        return intersections
        
    # ---------------------------------------------------------
    # NumPy Vectorized Implementation
    # ---------------------------------------------------------
    
    # 1. 準備資料
    starts = np.array([[s['start_x'], s['start_y']] for s in segments], dtype=np.float64)
    ends = np.array([[s['end_x'], s['end_y']] for s in segments], dtype=np.float64)
    ids = np.array([s['id'] for s in segments]) 
    
    # 計算方向向量 d = p2 - p1
    d = ends - starts
    
    # 2. 迭代並向量化檢查
    for i in range(n):
        if i + 1 >= n:
            break
            
        # Segment i
        p1 = starts[i]
        d1 = d[i]
        id1 = ids[i]
        
        # Segments j (j > i)
        p3s = starts[i+1:]
        d2s = d[i+1:]
        current_ids = ids[i+1:]
        
        # Denom = cross(d1, d2s)
        # d1=(dx1, dy1), d2=(dx2, dy2)
        # cross = dx1*dy2 - dy2*dx1
        denom = d1[0] * d2s[:, 1] - d1[1] * d2s[:, 0]
        
        # 過濾平行線 (denom ~ 0)
        non_parallel = np.abs(denom) > 1e-10
        valid_idx = np.where(non_parallel)[0]
        
        if len(valid_idx) == 0:
            continue
            
        # 縮減候選集
        denom_v = denom[valid_idx]
        p3_v = p3s[valid_idx]
        d2_v = d2s[valid_idx]
        ids_v = current_ids[valid_idx]
        
        # Vector dp = p3 - p1
        dp = p3_v - p1 
        
        # t = cross(dp, d2) / denom
        t_nums = dp[:, 0] * d2_v[:, 1] - dp[:, 1] * d2_v[:, 0]
        t = t_nums / denom_v
        
        # u = cross(dp, d1) / denom
        u_nums = dp[:, 0] * d1[1] - dp[:, 1] * d1[0]
        u = u_nums / denom_v
        
        # 檢查交點是否在線段內部 (0 < t < 1, 0 < u < 1)
        # 使用寬鬆的邊界 (0.001) 避免端點誤判
        mask = (t > 0.001) & (t < 0.999) & (u > 0.001) & (u < 0.999)
        
        final_idx = np.where(mask)[0]
        
        for idx in final_idx:
            # 計算交點座標
            t_val = t[idx]
            ix = p1[0] + t_val * d1[0]
            iy = p1[1] + t_val * d1[1]
            pt = _round_point((float(ix), float(iy)))
            
            id2 = ids_v[idx]
            
            if id1 not in intersections: intersections[id1] = []
            if id2 not in intersections: intersections[id2] = []
            
            # 避免重複添加 (雖然 set 可能更好，這裡維持 list 介面)
            if pt not in intersections[id1]:
                intersections[id1].append(pt)
            if pt not in intersections[id2]:
                intersections[id2].append(pt)
    
    return intersections


def split_segment_at_points(
    segment: dict,
    points: List[Tuple[float, float]]
) -> List[dict]:
    """
    在指定點處分割一條線段
    
    Args:
        segment: 原始線段
        points: 分割點列表
    
    Returns:
        分割後的線段列表
    """
    if not points:
        return [segment]
    
    start = (segment['start_x'], segment['start_y'])
    end = (segment['end_x'], segment['end_y'])
    
    # 計算原始線段方向
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    seg_len = math.sqrt(dx*dx + dy*dy)
    
    if seg_len < 0.01:
        return [segment]
    
    # 計算每個分割點在線段上的參數 t
    def point_to_t(pt: Tuple[float, float]) -> float:
        px = pt[0] - start[0]
        py = pt[1] - start[1]
        return (px * dx + py * dy) / (seg_len * seg_len)
    
    # 排序分割點
    sorted_points = sorted(points, key=point_to_t)
    
    # 去除重複和太近的點
    filtered_points = []
    last_t = 0.0
    for pt in sorted_points:
        t = point_to_t(pt)
        if t > last_t + 0.01 and t < 0.99:
            filtered_points.append((pt, t))
            last_t = t
    
    if not filtered_points:
        return [segment]
    
    # 建立分割後的線段
    result = []
    current_start = start
    layer = segment.get('layer', segment.get('dxf_layer', ''))
    entity_type = segment.get('entity_type', 'LINE')
    
    for i, (pt, t) in enumerate(filtered_points):
        # 計算這個子線段的長度
        sub_dx = pt[0] - current_start[0]
        sub_dy = pt[1] - current_start[1]
        sub_len = _round_coord(math.sqrt(sub_dx*sub_dx + sub_dy*sub_dy))
        
        if sub_len > 0.1:  # 忽略極短線段
            result.append({
                'start_x': _round_coord(current_start[0]),
                'start_y': _round_coord(current_start[1]),
                'end_x': _round_coord(pt[0]),
                'end_y': _round_coord(pt[1]),
                'length': sub_len,
                'layer': layer,
                'dxf_layer': layer,
                'entity_type': entity_type
            })
        
        current_start = pt
    
    # 最後一段
    sub_dx = end[0] - current_start[0]
    sub_dy = end[1] - current_start[1]
    sub_len = _round_coord(math.sqrt(sub_dx*sub_dx + sub_dy*sub_dy))
    
    if sub_len > 0.1:
        result.append({
            'start_x': _round_coord(current_start[0]),
            'start_y': _round_coord(current_start[1]),
            'end_x': _round_coord(end[0]),
            'end_y': _round_coord(end[1]),
            'length': sub_len,
            'layer': layer,
            'dxf_layer': layer,
            'entity_type': entity_type
        })
    
    return result if result else [segment]


def split_segments_at_intersections(
    segments: List[dict]
) -> Tuple[List[int], Dict[int, List[dict]]]:
    """
    在所有交點處分割線段
    
    Args:
        segments: 要處理的線段列表
    
    Returns:
        (需要分割的原始線段 ID 列表, {原始ID: 分割後線段列表})
    """
    # 找出所有交點
    intersections = find_all_intersections(segments)
    
    if not intersections:
        return [], {}
    
    # 建立 ID 到線段的映射
    seg_by_id = {seg['id']: seg for seg in segments}
    
    # 分割結果
    split_results: Dict[int, List[dict]] = {}
    segments_to_split: List[int] = []
    
    for seg_id, points in intersections.items():
        if seg_id in seg_by_id:
            segment = seg_by_id[seg_id]
            split_segs = split_segment_at_points(segment, points)
            
            # 只有當分割出多於一條線段時才記錄
            if len(split_segs) > 1:
                segments_to_split.append(seg_id)
                split_results[seg_id] = split_segs
    
    return segments_to_split, split_results
