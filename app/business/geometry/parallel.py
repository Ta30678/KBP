"""
平行線偵測模組
ParallelPair, ParallelGroup, find_parallel_* 等函式
"""
from typing import Tuple, Optional, List, Dict
from dataclasses import dataclass, field
import numpy as np
import math

from .primitives import (
    LineSegment,
    are_lines_parallel,
    perpendicular_distance_averaged,
    calculate_overlap_region,
)


@dataclass
class ParallelPair:
    """平行線對資訊"""
    primary_id: int        # 主要線段 ID（較長者）
    secondary_id: int      # 次要線段 ID（較短者，將被合併）
    distance: float        # 垂直距離
    overlap_length: float  # 重疊長度
    overlap_region: dict   # 重疊區域詳情


@dataclass
class ParallelGroupMember:
    """平行群組成員資訊"""
    segment_id: int
    layer: str
    length: float
    distance_to_primary: float  # 與主要線段的垂直距離


@dataclass
class ParallelGroup:
    """平行線群組（支援 >2 條重疊線）"""
    group_id: int
    segment_ids: List[int] = field(default_factory=list)  # 群組內所有線段 ID
    primary_id: int = 0                                    # 主要線段（最長者）
    is_overlap: bool = False                               # True if 任何距離 < 5mm
    min_distance: float = 0.0                              # 群組內最小距離
    max_distance: float = 0.0                              # 群組內最大距離
    members: List[ParallelGroupMember] = field(default_factory=list)


class UnionFind:
    """Union-Find 資料結構，用於合併相關線段成群組"""

    def __init__(self):
        self.parent: Dict[int, int] = {}
        self.rank: Dict[int, int] = {}

    def find(self, x: int) -> int:
        """找到 x 的根節點（帶路徑壓縮）"""
        if x not in self.parent:
            self.parent[x] = x
            self.rank[x] = 0
        if self.parent[x] != x:
            self.parent[x] = self.find(self.parent[x])
        return self.parent[x]

    def union(self, x: int, y: int) -> None:
        """合併 x 和 y 所屬的集合"""
        root_x = self.find(x)
        root_y = self.find(y)

        if root_x == root_y:
            return

        # 按秩合併
        if self.rank[root_x] < self.rank[root_y]:
            self.parent[root_x] = root_y
        elif self.rank[root_x] > self.rank[root_y]:
            self.parent[root_y] = root_x
        else:
            self.parent[root_y] = root_x
            self.rank[root_x] += 1

    def get_groups(self) -> Dict[int, List[int]]:
        """取得所有群組"""
        groups: Dict[int, List[int]] = {}
        for x in self.parent:
            root = self.find(x)
            if root not in groups:
                groups[root] = []
            groups[root].append(x)
        return groups


def find_parallel_pair(seg1: dict, seg2: dict,
                       wall_thickness: float,
                       tolerance: float = 1.0,
                       angle_tolerance: float = 1.0,
                       min_overlap: float = 10.0) -> Optional[ParallelPair]:
    """
    檢查兩條線段是否構成平行牆對

    Args:
        seg1, seg2: 線段資料 dict，需包含 id, start_x, start_y, end_x, end_y, length
        wall_thickness: 預期牆厚度 (mm)
        tolerance: 距離容許誤差 (mm)
        angle_tolerance: 角度容許誤差 (度)
        min_overlap: 最小重疊長度 (mm)

    Returns:
        ParallelPair 物件，如果不構成平行對則返回 None
    """
    # 建立 LineSegment 物件
    line1 = LineSegment(
        (seg1['start_x'], seg1['start_y']),
        (seg1['end_x'], seg1['end_y'])
    )
    line2 = LineSegment(
        (seg2['start_x'], seg2['start_y']),
        (seg2['end_x'], seg2['end_y'])
    )

    # 步驟 1: 判斷是否平行
    if not are_lines_parallel(line1, line2, angle_tolerance):
        return None

    # 步驟 2: 計算垂直距離
    dist = perpendicular_distance_averaged(line1, line2)
    if dist is None:
        return None

    # 步驟 3: 檢查距離是否符合牆厚度 ± 容許誤差
    if not (wall_thickness - tolerance <= dist <= wall_thickness + tolerance):
        return None

    # 步驟 4: 計算重疊區域
    overlap = calculate_overlap_region(line1, line2)
    if overlap is None or overlap['length'] < min_overlap:
        return None

    # 步驟 5: 決定主要線段（較長者）與次要線段（較短者）
    len1 = seg1['length']
    len2 = seg2['length']

    if len1 >= len2:
        primary_id = seg1['id']
        secondary_id = seg2['id']
    else:
        primary_id = seg2['id']
        secondary_id = seg1['id']

    return ParallelPair(
        primary_id=primary_id,
        secondary_id=secondary_id,
        distance=dist,
        overlap_length=overlap['length'],
        overlap_region=overlap
    )


def check_segments_related(seg1: dict, seg2: dict,
                           max_distance: float,
                           angle_tolerance: float = 1.0,
                           min_overlap: float = 10.0) -> Optional[float]:
    """
    檢查兩條線段是否相關（平行且在距離範圍內且有重疊）

    Args:
        seg1, seg2: 線段資料 dict
        max_distance: 最大允許距離 (mm)
        angle_tolerance: 角度容許誤差 (度)
        min_overlap: 最小重疊長度 (mm)

    Returns:
        垂直距離，如果不相關則返回 None
    """
    line1 = LineSegment(
        (seg1['start_x'], seg1['start_y']),
        (seg1['end_x'], seg1['end_y'])
    )
    line2 = LineSegment(
        (seg2['start_x'], seg2['start_y']),
        (seg2['end_x'], seg2['end_y'])
    )

    # 檢查平行性
    if not are_lines_parallel(line1, line2, angle_tolerance):
        return None

    # 計算垂直距離
    dist = perpendicular_distance_averaged(line1, line2)
    if dist is None:
        return None

    # 檢查距離是否在範圍內
    if dist > max_distance:
        return None

    # 檢查重疊
    overlap = calculate_overlap_region(line1, line2)
    if overlap is None or overlap['length'] < min_overlap:
        return None

    return dist


def find_parallel_groups(
    segments: List[dict],
    wall_thickness: float,
    thickness_multiplier: float = 1.5,
    tolerance: float = 1.0,
    overlap_threshold: float = 5.0,
    angle_tolerance: float = 1.0,
    min_overlap: float = 10.0
) -> List[ParallelGroup]:
    """
    偵測平行線群組

    偵測範圍: 0 到 (wall_thickness × thickness_multiplier + tolerance)
    重疊閾值: < overlap_threshold 視為重疊物件

    Args:
        segments: 線段資料列表，每個 dict 需包含 id, start_x, start_y, end_x, end_y, length, layer
        wall_thickness: 預期牆厚度 (mm)
        thickness_multiplier: 厚度倍數（預設 1.5）
        tolerance: 距離容許誤差 (mm)
        overlap_threshold: 重疊閾值 (mm)，小於此值視為重疊物件
        angle_tolerance: 角度容許誤差 (度)
        min_overlap: 最小重疊長度 (mm)

    Returns:
        ParallelGroup 列表
    """
    if not segments:
        return []

    # 計算最大偵測距離
    max_distance = wall_thickness * thickness_multiplier + tolerance

    # 使用 Union-Find 來合併相關線段
    uf = UnionFind()

    # 儲存線段間的距離關係
    distances: Dict[Tuple[int, int], float] = {}

    # 建立 ID 到線段的對應
    seg_by_id: Dict[int, dict] = {seg['id']: seg for seg in segments}

    n = len(segments)

    # ---------------------------------------------------------
    # NumPy Vectorized Implementation
    # ---------------------------------------------------------
    
    # 1. 準備資料
    starts = np.array([[s['start_x'], s['start_y']] for s in segments], dtype=np.float64)
    ends = np.array([[s['end_x'], s['end_y']] for s in segments], dtype=np.float64)
    ids = np.array([s['id'] for s in segments]) 
    
    # 計算向量與長度
    vecs = ends - starts
    lengths = np.linalg.norm(vecs, axis=1)
    
    # 過濾無效線段
    valid_mask = lengths > 1e-10
    
    # 正規化方向向量
    dirs = np.zeros_like(vecs)
    if np.any(valid_mask):
        dirs[valid_mask] = vecs[valid_mask] / lengths[valid_mask, np.newaxis]
    
    # 預先計算 Cosine 閾值
    cos_threshold = math.cos(math.radians(angle_tolerance))
    
    # 2. 迭代並向量化檢查
    for i in range(n):
        if not valid_mask[i]:
            continue
            
        # 只檢查 j > i 的部分
        if i + 1 >= n:
            break
            
        current_dir = dirs[i]
        
        # 目標線段資料 (j = i+1 ... n-1)
        target_dirs = dirs[i+1:] 
        
        # A. 平行性檢查
        dots = target_dirs @ current_dir
        is_parallel = np.abs(dots) >= cos_threshold
        candidates_rel = np.where(is_parallel)[0]
        
        if len(candidates_rel) == 0:
            continue
            
        # B. 距離檢查
        A = starts[i]
        D_vector = current_dir
        
        P1s = starts[i+1:][candidates_rel]
        P2s = ends[i+1:][candidates_rel]
        
        AP1 = P1s - A
        AP2 = P2s - A
        
        cross1 = np.abs(D_vector[0] * AP1[:, 1] - D_vector[1] * AP1[:, 0])
        cross2 = np.abs(D_vector[0] * AP2[:, 1] - D_vector[1] * AP2[:, 0])
        
        avg_dists = (cross1 + cross2) / 2.0
        
        dist_pass = avg_dists <= max_distance
        valid_dist_rel = np.where(dist_pass)[0]
        
        if len(valid_dist_rel) == 0:
            continue
            
        # C. 重疊檢查
        final_rel = candidates_rel[valid_dist_rel]
        final_dists = avg_dists[valid_dist_rel]
        
        P1s_final = P1s[valid_dist_rel]
        P2s_final = P2s[valid_dist_rel]
        
        t1s = (P1s_final - A) @ D_vector
        t2s = (P2s_final - A) @ D_vector
        
        t_min = np.minimum(t1s, t2s)
        t_max = np.maximum(t1s, t2s)
        
        len_i = lengths[i]
        ov_start = np.maximum(0, t_min)
        ov_end = np.minimum(len_i, t_max)
        
        ov_len = ov_end - ov_start
        overlap_pass = ov_len >= min_overlap
        
        final_valid = np.where(overlap_pass)[0]
        
        for idx in final_valid:
            j = final_rel[idx] + (i + 1)
            dist = final_dists[idx]
            
            id1 = ids[i]
            id2 = ids[j]
            
            uf.union(id1, id2)
            key = (min(id1, id2), max(id1, id2))
            distances[key] = float(dist)

    # 取得所有群組
    raw_groups = uf.get_groups()

    # 建立 ParallelGroup 物件
    result: List[ParallelGroup] = []
    group_id = 0

    for root, member_ids in raw_groups.items():
        if len(member_ids) < 2:
            # 單一線段不構成群組
            continue

        group_id += 1

        # 找出最長的線段作為主要線段
        primary_id = max(member_ids, key=lambda x: seg_by_id[x]['length'])
        primary_seg = seg_by_id[primary_id]

        # 計算每個成員到主要線段的距離
        members: List[ParallelGroupMember] = []
        all_distances: List[float] = []
        has_overlap = False

        for seg_id in member_ids:
            seg = seg_by_id[seg_id]

            if seg_id == primary_id:
                # 主要線段距離為 0
                dist_to_primary = 0.0
            else:
                # 計算到主要線段的距離
                dist_to_primary = check_segments_related(
                    primary_seg, seg, max_distance, angle_tolerance, min_overlap
                )
                if dist_to_primary is None:
                    # 如果無法直接計算，使用已記錄的距離
                    key = (min(primary_id, seg_id), max(primary_id, seg_id))
                    dist_to_primary = distances.get(key, 0.0)

            all_distances.append(dist_to_primary)

            # 檢查是否為重疊物件
            if dist_to_primary < overlap_threshold:
                has_overlap = True

            members.append(ParallelGroupMember(
                segment_id=seg_id,
                layer=seg.get('layer', seg.get('dxf_layer', '')),
                length=seg['length'],
                distance_to_primary=dist_to_primary
            ))

        # 按距離排序成員
        members.sort(key=lambda m: m.distance_to_primary)

        # 過濾掉 0 距離計算最小最大值
        non_zero_distances = [d for d in all_distances if d > 0]

        result.append(ParallelGroup(
            group_id=group_id,
            segment_ids=member_ids,
            primary_id=primary_id,
            is_overlap=has_overlap,
            min_distance=min(non_zero_distances) if non_zero_distances else 0.0,
            max_distance=max(non_zero_distances) if non_zero_distances else 0.0,
            members=members
        ))

    return result


def find_parallel_groups_by_layer(
    segments: List[dict],
    wall_thickness: float,
    thickness_multiplier: float = 1.5,
    tolerance: float = 1.0,
    overlap_threshold: float = 5.0,
    angle_tolerance: float = 1.0,
    min_overlap: float = 10.0
) -> Dict[str, List[ParallelGroup]]:
    """
    按圖層分組偵測平行線群組

    Args:
        segments: 線段資料列表
        其他參數同 find_parallel_groups

    Returns:
        Dict[layer_name, List[ParallelGroup]]
    """
    # 按圖層分組
    by_layer: Dict[str, List[dict]] = {}
    for seg in segments:
        layer = seg.get('layer', seg.get('dxf_layer', ''))
        if layer not in by_layer:
            by_layer[layer] = []
        by_layer[layer].append(seg)

    # 對每個圖層偵測群組
    result: Dict[str, List[ParallelGroup]] = {}
    for layer, layer_segments in by_layer.items():
        groups = find_parallel_groups(
            layer_segments,
            wall_thickness,
            thickness_multiplier,
            tolerance,
            overlap_threshold,
            angle_tolerance,
            min_overlap
        )
        if groups:
            result[layer] = groups

    return result
