"""
中心線相關的資料類別定義
CenterlineSegment, CenterlineNode, ThicknessMatch, CorridorCorner 等
"""
from typing import Tuple, Optional, List
from dataclasses import dataclass, field


# 標準牆厚度 (mm): 10cm, 12cm, 15cm, 18cm, 20cm
STANDARD_THICKNESSES = [100, 120, 150, 180, 200]
STANDARD_TOLERANCE = 1.0  # mm (0.1 cm)


@dataclass
class ThicknessMatch:
    """牆厚度匹配結果"""
    thickness_mm: float      # 匹配的標準厚度 (mm)
    actual_distance: float   # 實際測量距離 (mm)
    tolerance_mm: float      # 使用的容許誤差 (mm)
    is_standard: bool        # True 表示標準厚度, False 表示自訂厚度


@dataclass
class CenterlineSegment:
    """計算出的中心線段"""
    id: int
    source_pair: Tuple[int, int]  # (segment_id_1, segment_id_2)
    layer: str
    wall_thickness: float         # 偵測到的牆厚度
    start: Tuple[float, float]    # 中心線起點
    end: Tuple[float, float]      # 中心線終點
    length: float
    is_broken: bool = False       # 是否在交叉點被切斷
    parent_id: Optional[int] = None  # 若被切斷，原始中心線 ID
    # 識別點配對資訊（用於視覺化和追蹤）
    start_pairing: Optional[Tuple[str, str]] = None  # 起點配對 (seg1_point_id, seg2_point_id)
    end_pairing: Optional[Tuple[str, str]] = None    # 終點配對 (seg1_point_id, seg2_point_id)


@dataclass
class CenterlineNode:
    """中心線交叉節點"""
    id: int
    position: Tuple[float, float]
    connected_centerlines: List[int] = field(default_factory=list)
    node_type: str = 'intersection'  # 'endpoint', 'intersection', 'wall_contact'


@dataclass
class CorridorCorner:
    """走廊轉角節點 - Pac-Man 模式的轉角連接點"""
    id: int
    position: Tuple[float, float]           # 轉角位置 (交點座標)
    corner_type: str                        # 'L', 'T', '+', 'continuation', 'endpoint'
    connected_centerline_ids: List[int]     # 連接的中心線 ID
    centerline_endpoints: List[Tuple[int, str]] = field(default_factory=list)  # [(cl_id, 'start'/'end'), ...]
    wall_segment_ids: List[int] = field(default_factory=list)  # 相關牆段 ID
    is_main_corridor_id: Optional[int] = None  # T 型交叉時，主走廊的中心線 ID


def centerline_segments_to_dict(centerlines: List[CenterlineSegment]) -> List[dict]:
    """
    將 CenterlineSegment 列表轉換為 dict 列表（用於 JSON 序列化）
    包含識別點配對資訊供前端視覺化使用
    """
    result = []
    for cl in centerlines:
        d = {
            'id': cl.id,
            'source_pair': cl.source_pair,
            'source_segment_1_id': cl.source_pair[0] if cl.source_pair else 0,
            'source_segment_2_id': cl.source_pair[1] if cl.source_pair else 0,
            'layer': cl.layer,
            'wall_thickness': cl.wall_thickness,
            'start_x': cl.start[0],
            'start_y': cl.start[1],
            'end_x': cl.end[0],
            'end_y': cl.end[1],
            'length': cl.length,
            'is_broken': cl.is_broken,
            'parent_id': cl.parent_id
        }
        # 加入識別點配對資訊（如果有的話）
        if cl.start_pairing:
            d['start_pairing'] = cl.start_pairing
        if cl.end_pairing:
            d['end_pairing'] = cl.end_pairing
        result.append(d)
    return result


def centerline_nodes_to_dict(nodes: List[CenterlineNode]) -> List[dict]:
    """
    將 CenterlineNode 列表轉換為 dict 列表（用於 JSON 序列化）
    """
    return [
        {
            'id': n.id,
            'position_x': n.position[0],
            'position_y': n.position[1],
            'connected_centerlines': n.connected_centerlines,
            'node_type': n.node_type
        }
        for n in nodes
    ]


def corridor_corners_to_dict(corners: List[CorridorCorner]) -> List[dict]:
    """將 CorridorCorner 列表轉換為 dict 列表（用於 JSON 序列化）"""
    return [
        {
            'id': c.id,
            'position_x': c.position[0],
            'position_y': c.position[1],
            'corner_type': c.corner_type,
            'connected_centerline_ids': c.connected_centerline_ids,
            'centerline_endpoints': c.centerline_endpoints,
            'wall_segment_ids': c.wall_segment_ids,
            'is_main_corridor_id': c.is_main_corridor_id
        }
        for c in corners
    ]
