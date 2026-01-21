"""
平行線偵測模組
ParallelPair, ParallelGroup, find_parallel_* 等函式
"""
from typing import Tuple, Optional, List, Dict
from dataclasses import dataclass, field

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

    # 對每對線段檢查是否相關
    n = len(segments)
    for i in range(n):
        seg1 = segments[i]
        for j in range(i + 1, n):
            seg2 = segments[j]

            # 檢查是否相關
            dist = check_segments_related(
                seg1, seg2, max_distance, angle_tolerance, min_overlap
            )

            if dist is not None:
                # 合併到同一群組
                uf.union(seg1['id'], seg2['id'])

                # 記錄距離
                key = (min(seg1['id'], seg2['id']), max(seg1['id'], seg2['id']))
                distances[key] = dist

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
