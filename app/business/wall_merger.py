"""
Wall Merger - 平行牆偵測與群組管理
處理重疊物件偵測和平行線配對
"""
import builtins
from typing import List, Dict, Optional
from dataclasses import asdict

from app.data.database import DatabaseManager
from app.business.precision_config import get_decimal_places
from app.business.geometry_utils import (
    find_parallel_groups,
    find_parallel_groups_by_layer,
    ParallelGroup,
    ParallelGroupMember,
    # 共線重疊偵測
    find_collinear_groups,
    find_collinear_groups_by_layer,
    CollinearGroup,
    collinear_groups_to_dict,
    merge_collinear_chain,
    # 中心線計算
    STANDARD_THICKNESSES,
    STANDARD_TOLERANCE,
    ThicknessMatch,
    CenterlineSegment,
    CenterlineNode,
    find_parallel_pairs_multi_thickness,
    build_centerlines_from_pairs,
    detect_wall_contact_points,
    detect_centerline_intersections,
    apply_centerline_breaks,
    detect_collinear_centerlines,
    merge_overlapping_centerlines,
    merge_adjacent_collinear_centerlines,
    centerline_segments_to_dict,
    centerline_nodes_to_dict,
    # 小精靈停止邏輯
    apply_pacman_stop_conditions,
    # Pac-Man 轉角連接
    CorridorCorner,
    detect_corridor_corners,
    connect_centerlines_at_corners,
    corridor_corners_to_dict,
    # 節點處理（修復 3 和 5）
    deduplicate_nodes,
    filter_orphan_nodes
)


# 座標精度設定：預設 2 位小數 (相容舊版，新版由 INSUNITS 決定)
DEFAULT_COORDINATE_PRECISION = 2  # 小數位數


def safe_print(*args, **kwargs):
    """Best-effort print for verbose calculation diagnostics."""
    try:
        builtins.print(*args, **kwargs)
    except (BrokenPipeError, OSError, ValueError, UnicodeError):
        pass


# Keep existing debug print calls while preventing logging failures from breaking APIs.
print = safe_print


def round_coordinate(value: float, insunits: int = 0) -> float:
    """根據 INSUNITS 四捨五入座標值"""
    precision = get_decimal_places(insunits)
    return round(value, precision)


def round_segment_coordinates(seg: dict, insunits: int = 0) -> dict:
    """
    根據 INSUNITS 四捨五入線段座標，減少不必要的計算精度

    Args:
        seg: 線段 dict
        insunits: DXF INSUNITS 值 (0=未指定, 4=mm, 5=cm, 6=m)

    Returns:
        座標已四捨五入的線段 dict
    """
    precision = get_decimal_places(insunits)
    rounded = seg.copy()
    if 'start_x' in rounded:
        rounded['start_x'] = round(rounded['start_x'], precision)
    if 'start_y' in rounded:
        rounded['start_y'] = round(rounded['start_y'], precision)
    if 'end_x' in rounded:
        rounded['end_x'] = round(rounded['end_x'], precision)
    if 'end_y' in rounded:
        rounded['end_y'] = round(rounded['end_y'], precision)
    if 'length' in rounded:
        rounded['length'] = round(rounded['length'], precision)
    return rounded


def merge_collinear_segments_for_centerline(segments, collinear_groups_by_layer, insunits: int = 0):
    """
    將共線重疊的線段合併為單一線段，用於中心線計算

    Args:
        segments: List[dict] - 拆分後的線段列表
        collinear_groups_by_layer: Dict[str, List[CollinearGroup]] - 按圖層分組的共線群組
        insunits: DXF INSUNITS 值 (用於座標精度)

    Returns:
        List[dict] - 合併後的線段列表（數量減少）
    """
    if not collinear_groups_by_layer:
        return segments

    # 1. 建立「要被合併的線段 ID」集合
    merged_ids = set()
    for layer, groups in collinear_groups_by_layer.items():
        for group in groups:
            for seg_id in group.segment_ids:
                merged_ids.add(str(seg_id))  # 確保是字串比對

    print(f"[DEBUG] merge_collinear_segments_for_centerline:")
    print(f"  共線群組數: {sum(len(g) for g in collinear_groups_by_layer.values())}")
    print(f"  被合併的線段 ID: {merged_ids}")

    # 2. 保留未被合併的線段
    result = []
    for seg in segments:
        seg_id = str(seg.get('id', seg.get('original_id', '')))
        if seg_id not in merged_ids:
            result.append(seg)

    print(f"  原始線段數: {len(segments)}, 保留未合併線段數: {len(result)}")

    # 3. 為每個共線群組建立一個合併後的線段（座標四捨五入）
    precision = get_decimal_places(insunits)
    merge_id_counter = 900000  # 虛擬 ID 起始值
    for layer, groups in collinear_groups_by_layer.items():
        for group in groups:
            merged_seg = {
                'id': str(merge_id_counter),
                'original_id': str(merge_id_counter),
                'start_x': round(group.merged_start[0], precision),
                'start_y': round(group.merged_start[1], precision),
                'end_x': round(group.merged_end[0], precision),
                'end_y': round(group.merged_end[1], precision),
                'length': round(group.merged_length, precision),
                'layer': layer,
                'dxf_layer': layer,
                'is_merged': True,
                'source_ids': [str(sid) for sid in group.segment_ids]
            }
            result.append(merged_seg)
            print(f"  建立合併線段: id={merge_id_counter}, layer={layer}, "
                  f"from ({merged_seg['start_x']:.1f}, {merged_seg['start_y']:.1f}) "
                  f"to ({merged_seg['end_x']:.1f}, {merged_seg['end_y']:.1f}), "
                  f"length={merged_seg['length']:.1f}, source_ids={group.segment_ids}")
            merge_id_counter += 1

    print(f"  最終線段數: {len(result)}")
    return result


class WallMerger:
    """平行牆偵測與合併管理器"""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def detect_parallel_groups(
        self,
        project_id: int,
        wall_thickness: float,
        category_id: int = None,
        thickness_multiplier: float = 1.5,
        tolerance: float = 1.0,
        overlap_threshold: float = 5.0,
        by_layer: bool = True
    ) -> List[ParallelGroup]:
        """
        偵測專案中的平行線群組

        Args:
            project_id: 專案 ID
            wall_thickness: 預期牆厚度 (mm)
            category_id: 可選，只偵測特定類型
            thickness_multiplier: 厚度倍數（預設 1.5）
            tolerance: 距離容許誤差 (mm)
            overlap_threshold: 重疊閾值 (mm)
            by_layer: 是否按圖層分組偵測（預設 True）

        Returns:
            ParallelGroup 列表
        """
        # 取得線段資料
        segments = self.db.get_segments(project_id, category_id)

        if not segments:
            return []

        # 轉換資料格式（database.py 使用不同的欄位名稱）
        formatted_segments = []
        for seg in segments:
            formatted_segments.append({
                'id': seg['id'],
                'start_x': seg['start_x'],
                'start_y': seg['start_y'],
                'end_x': seg['end_x'],
                'end_y': seg['end_y'],
                'length': seg['length'],
                'layer': seg.get('dxf_layer', '')
            })

        # 偵測群組
        if by_layer:
            groups_by_layer = find_parallel_groups_by_layer(
                formatted_segments,
                wall_thickness,
                thickness_multiplier,
                tolerance,
                overlap_threshold
            )
            # 合併所有圖層的群組
            all_groups = []
            for layer_groups in groups_by_layer.values():
                all_groups.extend(layer_groups)
            return all_groups
        else:
            return find_parallel_groups(
                formatted_segments,
                wall_thickness,
                thickness_multiplier,
                tolerance,
                overlap_threshold
            )

    def apply_grouping(
        self,
        project_id: int,
        groups: List[ParallelGroup],
        clear_existing: bool = True
    ) -> dict:
        """
        將群組資訊寫入資料庫

        Args:
            project_id: 專案 ID
            groups: ParallelGroup 列表
            clear_existing: 是否先清除現有群組

        Returns:
            統計資訊
        """
        if clear_existing:
            self.db.clear_parallel_groups(project_id)

        saved_count = 0
        overlap_count = 0

        for group in groups:
            # 轉換為 dict 格式
            group_data = {
                'primary_segment_id': group.primary_id,
                'is_overlap': group.is_overlap,
                'min_distance': group.min_distance,
                'max_distance': group.max_distance,
                'members': [
                    {
                        'segment_id': m.segment_id,
                        'distance_to_primary': m.distance_to_primary
                    }
                    for m in group.members
                ]
            }

            self.db.save_parallel_group(project_id, group_data)
            saved_count += 1
            if group.is_overlap:
                overlap_count += 1

        return {
            'total_groups': saved_count,
            'overlap_groups': overlap_count,
            'normal_groups': saved_count - overlap_count
        }

    def detect_and_save(
        self,
        project_id: int,
        wall_thickness: float,
        category_id: int = None,
        thickness_multiplier: float = 1.5,
        tolerance: float = 1.0,
        overlap_threshold: float = 5.0,
        by_layer: bool = True
    ) -> dict:
        """
        偵測平行群組並儲存到資料庫

        Args:
            同 detect_parallel_groups

        Returns:
            統計資訊
        """
        groups = self.detect_parallel_groups(
            project_id,
            wall_thickness,
            category_id,
            thickness_multiplier,
            tolerance,
            overlap_threshold,
            by_layer
        )

        return self.apply_grouping(project_id, groups)

    def get_overlap_groups_for_display(self, project_id: int) -> List[dict]:
        """
        取得重疊群組供前端顯示

        Args:
            project_id: 專案 ID

        Returns:
            重疊群組列表，每個群組包含成員詳細資訊
        """
        groups = self.db.get_parallel_groups(project_id, overlap_only=True)

        result = []
        for group in groups:
            detail = self.db.get_parallel_group_detail(group['id'])
            if detail:
                result.append({
                    'group_id': detail['id'],
                    'is_overlap': bool(detail['is_overlap']),
                    'member_count': detail['member_count'],
                    'min_distance': detail['min_distance'],
                    'max_distance': detail['max_distance'],
                    'primary_layer': detail['primary_layer'],
                    'primary_length': detail['primary_length'],
                    'members': [
                        {
                            'segment_id': m['segment_id'],
                            'layer': m['layer'],
                            'length': m['length'],
                            'distance_to_primary': m['distance_to_primary'],
                            'start_x': m['start_x'],
                            'start_y': m['start_y'],
                            'end_x': m['end_x'],
                            'end_y': m['end_y']
                        }
                        for m in detail['members']
                    ]
                })

        return result

    def get_group_for_segment(self, segment_id: int) -> Optional[dict]:
        """
        取得線段所屬的群組

        Args:
            segment_id: 線段 ID

        Returns:
            群組詳細資訊
        """
        return self.db.get_overlap_groups_for_segment(segment_id)

    def get_statistics(self, project_id: int) -> dict:
        """
        取得平行群組統計資訊

        Args:
            project_id: 專案 ID

        Returns:
            統計資訊
        """
        return self.db.get_parallel_group_statistics(project_id)

    def clear_groups(self, project_id: int) -> int:
        """
        清除專案的所有平行群組

        Args:
            project_id: 專案 ID

        Returns:
            刪除的群組數量
        """
        return self.db.clear_parallel_groups(project_id)

    # ==================== 共線重疊偵測 ====================

    def detect_collinear_overlaps(
        self,
        project_id: int,
        distance_tolerance: float = 5.0,
        angle_tolerance: float = 1.0,
        min_overlap: float = 1.0,
        layer_filter: List[str] = None
    ) -> List[CollinearGroup]:
        """
        偵測專案中的共線重疊線段

        Args:
            project_id: 專案 ID
            distance_tolerance: 共線距離容許誤差 (mm)，預設 5mm
            angle_tolerance: 角度容許誤差 (度)，預設 1°
            min_overlap: 最小重疊長度 (mm)，預設 1mm
            layer_filter: 可選，只偵測特定圖層

        Returns:
            CollinearGroup 列表
        """
        # 取得線段資料
        segments = self.db.get_segments(project_id)

        if not segments:
            return []

        # 轉換資料格式
        formatted_segments = []
        for seg in segments:
            layer = seg.get('dxf_layer', '')

            # 圖層過濾
            if layer_filter and layer not in layer_filter:
                continue

            formatted_segments.append({
                'id': seg['id'],
                'start_x': seg['start_x'],
                'start_y': seg['start_y'],
                'end_x': seg['end_x'],
                'end_y': seg['end_y'],
                'length': seg['length'],
                'layer': layer,
                'dxf_layer': layer
            })

        if not formatted_segments:
            return []

        # 按圖層偵測共線重疊
        groups_by_layer = find_collinear_groups_by_layer(
            formatted_segments,
            distance_tolerance,
            angle_tolerance,
            min_overlap
        )

        # 合併所有圖層的群組
        all_groups = []
        for layer_groups in groups_by_layer.values():
            all_groups.extend(layer_groups)

        return all_groups

    def apply_collinear_merge(
        self,
        project_id: int,
        groups: List[CollinearGroup]
    ) -> dict:
        """
        執行共線重疊合併

        對每個群組：
        1. 建立新的合併後線段
        2. 標記原始線段為已合併
        3. 記錄合併歷史

        Args:
            project_id: 專案 ID
            groups: CollinearGroup 列表

        Returns:
            合併統計資訊
        """
        total_groups = len(groups)
        total_segments_merged = 0
        total_duplicate_length = 0.0
        merge_records = []

        for group in groups:
            if len(group.segment_ids) < 2:
                continue

            # 計算統計
            total_segments_merged += len(group.segment_ids)
            total_duplicate_length += group.duplicate_length

            # 儲存合併記錄
            merge_data = {
                'layer': group.layer,
                'source_segment_ids': group.segment_ids,
                'original_total_length': group.original_total_length,
                'merged_length': group.merged_length,
                'duplicate_length_removed': group.duplicate_length,
                'merged_start': group.merged_start,
                'merged_end': group.merged_end
            }

            # 儲存到資料庫
            record_id = self.db.save_collinear_merge(project_id, merge_data)

            if record_id:
                # 標記原始線段為已合併
                self.db.mark_segments_merged(group.segment_ids, merged_into_id=None)
                merge_records.append(record_id)

        return {
            'success': True,
            'total_groups': total_groups,
            'total_segments_merged': total_segments_merged,
            'total_duplicate_length': total_duplicate_length,
            'merge_records': merge_records
        }

    def detect_and_merge_collinear(
        self,
        project_id: int,
        distance_tolerance: float = 5.0,
        angle_tolerance: float = 1.0,
        min_overlap: float = 1.0,
        layer_filter: List[str] = None,
        preview_only: bool = False
    ) -> dict:
        """
        偵測並合併共線重疊線段（一站式方法）

        Args:
            project_id: 專案 ID
            distance_tolerance: 共線距離容許誤差 (mm)
            angle_tolerance: 角度容許誤差 (度)
            min_overlap: 最小重疊長度 (mm)
            layer_filter: 可選，只偵測特定圖層
            preview_only: 如果為 True，只偵測不執行合併

        Returns:
            偵測/合併結果
        """
        # 偵測共線重疊
        groups = self.detect_collinear_overlaps(
            project_id,
            distance_tolerance,
            angle_tolerance,
            min_overlap,
            layer_filter
        )

        # 計算統計
        total_segments_affected = sum(len(g.segment_ids) for g in groups)
        total_duplicate_length = sum(g.duplicate_length for g in groups)

        # 按圖層統計
        by_layer = {}
        for group in groups:
            layer = group.layer
            if layer not in by_layer:
                by_layer[layer] = {
                    'overlap_groups': 0,
                    'segments_affected': 0,
                    'duplicate_length': 0.0
                }
            by_layer[layer]['overlap_groups'] += 1
            by_layer[layer]['segments_affected'] += len(group.segment_ids)
            by_layer[layer]['duplicate_length'] += group.duplicate_length

        result = {
            'success': True,
            'preview_only': preview_only,
            'summary': {
                'layers_with_overlaps': len(by_layer),
                'total_overlap_groups': len(groups),
                'total_segments_affected': total_segments_affected,
                'duplicate_length_detected': total_duplicate_length
            },
            'by_layer': by_layer,
            'groups': collinear_groups_to_dict(groups)
        }

        # 執行合併（如果不是預覽模式）
        if not preview_only and groups:
            merge_result = self.apply_collinear_merge(project_id, groups)
            result['merge_result'] = merge_result
            result['summary']['duplicate_length_removed'] = merge_result['total_duplicate_length']

        return result

    def get_collinear_statistics(self, project_id: int) -> dict:
        """
        取得共線合併統計資訊

        Args:
            project_id: 專案 ID

        Returns:
            統計資訊
        """
        records = self.db.get_collinear_merge_records(project_id)

        total_groups = len(records)
        total_segments = sum(len(r.get('source_segment_ids', [])) for r in records)
        total_duplicate_removed = sum(r.get('duplicate_length_removed', 0) for r in records)

        # 按圖層統計
        by_layer = {}
        for r in records:
            layer = r.get('layer', '')
            if layer not in by_layer:
                by_layer[layer] = {
                    'merge_count': 0,
                    'duplicate_removed': 0.0
                }
            by_layer[layer]['merge_count'] += 1
            by_layer[layer]['duplicate_removed'] += r.get('duplicate_length_removed', 0)

        return {
            'total_merge_groups': total_groups,
            'total_segments_merged': total_segments,
            'total_duplicate_removed': total_duplicate_removed,
            'by_layer': by_layer
        }

    def calculate_net_length(
        self,
        segment_ids: List[int],
        distance_tolerance: float = 5.0,
        angle_tolerance: float = 1.0,
        min_overlap: float = 1.0
    ) -> dict:
        """
        計算選定線段的淨長度（扣除共線重疊）

        當使用者選取多條線段進行統計時，此方法會偵測共線重疊，
        並計算扣除重疊後的實際淨長度。

        Args:
            segment_ids: 要計算的線段 ID 列表
            distance_tolerance: 共線距離容許誤差 (mm)，預設 5mm
            angle_tolerance: 角度容許誤差 (度)，預設 1°
            min_overlap: 最小重疊長度 (mm)，預設 1mm

        Returns:
            dict 包含:
                - segment_count: 線段數量
                - total_length: 簡單加總的總長度
                - net_length: 扣除重疊後的淨長度
                - duplicate_length: 重複長度
                - overlap_groups: 共線重疊群組數
                - by_layer: 按圖層分解的統計
                - groups: 偵測到的共線群組詳情
        """
        if not segment_ids:
            return {
                'success': True,
                'segment_count': 0,
                'total_length': 0.0,
                'net_length': 0.0,
                'duplicate_length': 0.0,
                'overlap_groups': 0,
                'by_layer': {},
                'groups': []
            }

        # 取得線段資料
        segments = self.db.get_segments_by_ids(segment_ids)

        if not segments:
            return {
                'success': True,
                'segment_count': 0,
                'total_length': 0.0,
                'net_length': 0.0,
                'duplicate_length': 0.0,
                'overlap_groups': 0,
                'by_layer': {},
                'groups': []
            }

        # 轉換資料格式
        formatted_segments = []
        for seg in segments:
            layer = seg.get('dxf_layer', '')
            formatted_segments.append({
                'id': seg['id'],
                'start_x': seg['start_x'],
                'start_y': seg['start_y'],
                'end_x': seg['end_x'],
                'end_y': seg['end_y'],
                'length': seg['length'],
                'layer': layer,
                'dxf_layer': layer
            })

        # 計算簡單加總
        total_length = sum(seg['length'] for seg in formatted_segments)
        segment_count = len(formatted_segments)

        # 按圖層分組偵測共線重疊
        groups_by_layer = find_collinear_groups_by_layer(
            formatted_segments,
            distance_tolerance,
            angle_tolerance,
            min_overlap
        )

        # 合併所有圖層的群組
        all_groups: List[CollinearGroup] = []
        for layer_groups in groups_by_layer.values():
            all_groups.extend(layer_groups)

        # 計算重複長度
        total_duplicate_length = sum(g.duplicate_length for g in all_groups)

        # 計算淨長度
        net_length = total_length - total_duplicate_length

        # 按圖層統計
        by_layer = {}
        for seg in formatted_segments:
            layer = seg.get('layer', '')
            if layer not in by_layer:
                by_layer[layer] = {
                    'segment_count': 0,
                    'total_length': 0.0,
                    'net_length': 0.0,
                    'duplicate_length': 0.0
                }
            by_layer[layer]['segment_count'] += 1
            by_layer[layer]['total_length'] += seg['length']
            by_layer[layer]['net_length'] += seg['length']  # 暫時等於 total

        # 調整按圖層的淨長度
        for layer, layer_groups in groups_by_layer.items():
            if layer in by_layer:
                layer_duplicate = sum(g.duplicate_length for g in layer_groups)
                by_layer[layer]['duplicate_length'] = layer_duplicate
                by_layer[layer]['net_length'] -= layer_duplicate

        return {
            'success': True,
            'segment_count': segment_count,
            'total_length': total_length,
            'net_length': net_length,
            'duplicate_length': total_duplicate_length,
            'overlap_groups': len(all_groups),
            'by_layer': by_layer,
            'groups': collinear_groups_to_dict(all_groups)
        }


class CenterlineCalculator:
    """中心線計算器 - 計算平行牆之間的中心線"""

    def __init__(self, db: DatabaseManager):
        self.db = db

    def calculate_centerlines(
        self,
        project_id: int,
        custom_thickness: float = None,
        custom_tolerance: float = 1.0,
        layer_filter: List[str] = None,
        auto_break: bool = True,
        merge_overlaps: bool = True,
        preview_only: bool = False,
        insunits: int = 0
    ) -> dict:
        """
        計算平行牆對之間的中心線

        主要工作流程：
        1. 從資料庫取得線段
        2. 依圖層過濾
        3. 偵測平行牆對（多厚度同時檢查）
        4. 計算中心線
        5. 偵測節點（牆體接觸點 + 中心線交叉點）
        6. 在節點處切斷中心線
        7. 合併重疊的中心線
        8. 儲存到資料庫

        Args:
            project_id: 專案 ID
            custom_thickness: 自訂牆厚度 (mm)，可選
            custom_tolerance: 自訂厚度的容許誤差 (mm)
            layer_filter: 圖層過濾列表，可選
            auto_break: 是否在交叉點自動切斷中心線
            merge_overlaps: 是否合併重疊的中心線
            preview_only: 如果為 True，只計算不儲存
            insunits: DXF INSUNITS 值 (用於座標精度)

        Returns:
            計算結果 dict
        """
        # 步驟 1: 取得線段資料
        segments = self.db.get_segments(project_id)

        if not segments:
            return {
                'success': True,
                'preview_only': preview_only,
                'summary': {
                    'total_segments': 0,
                    'parallel_pairs': 0,
                    'centerlines': 0,
                    'nodes': 0
                },
                'centerlines': [],
                'nodes': [],
                'by_thickness': {}
            }

        # 步驟 2: 轉換資料格式並依圖層過濾（座標四捨五入到 0.1 單位精度）
        formatted_segments = []
        for seg in segments:
            layer = seg.get('dxf_layer', '')

            # 圖層過濾
            if layer_filter and layer not in layer_filter:
                continue

            # 座標四捨五入，減少不必要的計算精度
            formatted_segments.append(round_segment_coordinates({
                'id': seg['id'],
                'start_x': seg['start_x'],
                'start_y': seg['start_y'],
                'end_x': seg['end_x'],
                'end_y': seg['end_y'],
                'length': seg['length'],
                'layer': layer,
                'dxf_layer': layer
            }, insunits))

        if not formatted_segments:
            return {
                'success': True,
                'preview_only': preview_only,
                'summary': {
                    'total_segments': 0,
                    'parallel_pairs': 0,
                    'centerlines': 0,
                    'nodes': 0
                },
                'centerlines': [],
                'nodes': [],
                'by_thickness': {}
            }

        # 步驟 2.5: 整合共線重疊線段
        # 目的：將同圖層內共線重疊的線段合併為一條，避免錯誤的平行配對
        print(f"[DEBUG] 步驟 2.5: 整合共線重疊線段")
        print(f"  輸入線段數: {len(formatted_segments)}")

        collinear_groups_by_layer = find_collinear_groups_by_layer(
            formatted_segments,
            distance_tolerance=5.0,
            angle_tolerance=1.0,
            min_overlap=1.0
        )

        if collinear_groups_by_layer:
            total_groups = sum(len(groups) for groups in collinear_groups_by_layer.values())
            print(f"  發現共線群組: {total_groups} 個")
            for layer, groups in collinear_groups_by_layer.items():
                for g in groups:
                    print(f"    圖層 {layer}: segment_ids={g.segment_ids}, merged_length={g.merged_length:.2f}")

            formatted_segments = merge_collinear_segments_for_centerline(
                formatted_segments,
                collinear_groups_by_layer
            )
        else:
            print(f"  無共線重疊線段")

        # 步驟 3: 偵測平行牆對（多厚度）
        parallel_pairs = find_parallel_pairs_multi_thickness(
            formatted_segments,
            custom_thickness=custom_thickness,
            custom_tolerance=custom_tolerance,
            angle_tolerance=1.0,
            min_overlap=10.0
        )

        if not parallel_pairs:
            return {
                'success': True,
                'preview_only': preview_only,
                'summary': {
                    'total_segments': len(formatted_segments),
                    'parallel_pairs': 0,
                    'centerlines': 0,
                    'nodes': 0
                },
                'centerlines': [],
                'nodes': [],
                'by_thickness': {}
            }

        # 步驟 4: 計算中心線
        centerlines = build_centerlines_from_pairs(parallel_pairs)

        # 步驟 4a: 應用小精靈 Pac-Man 走路模式 (停止與轉彎)
        # 1. 停止條件：當兩側牆壁停止時，中心線停止
        centerlines = apply_pacman_stop_conditions(
            centerlines, 
            formatted_segments, 
            parallel_pairs
        )

        # 2. 偵測轉角：找出斷開的中心線端點是否形成轉角
        # 已禁用：轉角連接會延伸中心線超出識別點範圍
        # corners = detect_corridor_corners(centerlines, parallel_pairs)

        # 3. 連接轉角：將中心線在轉角處連接 (L型, T型等)
        # 已禁用：改為保持中心線端點 = M1/M2（識別點中點）
        # centerlines = connect_centerlines_at_corners(centerlines, corners, formatted_segments)

        # 步驟 5: 先合併重疊的中心線（在偵測交點之前）
        # 這樣可以確保重疊的線段先被合併，然後在交點處正確切斷
        print(f"[DEBUG] 步驟 5: 合併重疊中心線")
        print(f"  合併前中心線數量: {len(centerlines)}")
        if merge_overlaps and len(centerlines) > 1:
            overlap_groups = detect_collinear_centerlines(centerlines)
            if overlap_groups:
                print(f"  發現 {len(overlap_groups)} 組重疊群組")
                centerlines = merge_overlapping_centerlines(centerlines, overlap_groups)
                print(f"  合併後中心線數量: {len(centerlines)}")
            else:
                print(f"  無重疊群組")

        # 步驟 6: 偵測合併後的中心線交點
        print(f"[DEBUG] 步驟 6: 偵測交點")
        all_nodes: List[CenterlineNode] = []

        # 6a: 偵測中心線交叉點（使用合併後的中心線）
        intersection_nodes = detect_centerline_intersections(centerlines)
        all_nodes.extend(intersection_nodes)
        print(f"  中心線交叉點: {len(intersection_nodes)} 個")

        # 6b: 偵測牆體接觸點
        wall_contacts = detect_wall_contact_points(formatted_segments)
        print(f"  牆體接觸點: {len(wall_contacts)} 個")

        # 步驟 7: 在交點處切斷合併後的中心線
        print(f"[DEBUG] 步驟 7: 在交點處切斷")
        if auto_break and (all_nodes or wall_contacts):
            centerlines = apply_centerline_breaks(centerlines, all_nodes, wall_contacts)
            print(f"  切斷後中心線數量: {len(centerlines)}")

            # 重新偵測切斷後的交叉點
            new_nodes = detect_centerline_intersections(centerlines)
            # 將原始節點和新節點合併
            node_id = max(n.id for n in all_nodes) + 1 if all_nodes else 1
            for node in new_nodes:
                node.id = node_id
                node_id += 1
            all_nodes.extend(new_nodes)

        # 步驟 7b: 節點去重和孤立節點過濾（修復 3 和 5）
        print(f"[DEBUG] 步驟 7b: 節點去重和過濾")
        print(f"  去重前節點數量: {len(all_nodes)}")
        
        # 去除重複節點
        all_nodes = deduplicate_nodes(all_nodes, tolerance=0.001)
        
        # 過濾孤立節點（沒有中心線經過的節點）
        all_nodes = filter_orphan_nodes(all_nodes, centerlines, tolerance=0.0001)
        
        print(f"  最終節點數量: {len(all_nodes)}")

        # 步驟 7c: 合併相鄰共線中心線（最終後處理）
        print(f"[DEBUG] 步驟 7c: 合併相鄰共線中心線")
        print(f"  合併前中心線數量: {len(centerlines)}")
        centerlines = merge_adjacent_collinear_centerlines(
            centerlines,
            distance_tolerance=5.0,
            angle_tolerance=2.0,
            gap_tolerance=50.0
        )
        print(f"  合併後中心線數量: {len(centerlines)}")

        # 統計按厚度分組
        by_thickness: Dict[float, dict] = {}
        for cl in centerlines:
            thickness = cl.wall_thickness
            if thickness not in by_thickness:
                by_thickness[thickness] = {
                    'thickness_mm': thickness,
                    'thickness_cm': thickness / 10,
                    'count': 0,
                    'total_length': 0.0
                }
            by_thickness[thickness]['count'] += 1
            by_thickness[thickness]['total_length'] += cl.length

        # 步驟 8: 儲存到資料庫
        if not preview_only:
            # 清除現有資料
            self.db.clear_centerlines(project_id)

            # 轉換為 dict 格式
            centerline_dicts = []
            for cl in centerlines:
                centerline_dicts.append({
                    'source_segment_1_id': cl.source_pair[0],
                    'source_segment_2_id': cl.source_pair[1],
                    'layer': cl.layer,
                    'wall_thickness': cl.wall_thickness,
                    'start_x': cl.start[0],
                    'start_y': cl.start[1],
                    'end_x': cl.end[0],
                    'end_y': cl.end[1],
                    'length': cl.length,
                    'is_broken': cl.is_broken,
                    'parent_centerline_id': cl.parent_id
                })

            # 儲存中心線
            self.db.save_centerlines(project_id, centerline_dicts)

            # 儲存節點
            node_dicts = []
            for node in all_nodes:
                node_dicts.append({
                    'position_x': node.position[0],
                    'position_y': node.position[1],
                    'node_type': node.node_type,
                    'connected_centerlines': node.connected_centerlines
                })
            self.db.save_centerline_nodes(project_id, node_dicts)

        # 計算總長度
        total_length = sum(cl.length for cl in centerlines)

        return {
            'success': True,
            'preview_only': preview_only,
            'summary': {
                'total_segments': len(formatted_segments),
                'parallel_pairs': len(parallel_pairs),
                'centerlines': len(centerlines),
                'nodes': len(all_nodes),
                'total_length': total_length,
                'total_length_m': total_length / 1000
            },
            'centerlines': centerline_segments_to_dict(centerlines),
            'nodes': centerline_nodes_to_dict(all_nodes),
            'by_thickness': list(by_thickness.values())
        }

    def get_centerlines(self, project_id: int, layer: str = None) -> dict:
        """
        取得專案的中心線資料

        Args:
            project_id: 專案 ID
            layer: 圖層篩選（可選）

        Returns:
            中心線資料
        """
        centerlines = self.db.get_centerlines(project_id, layer)
        nodes = self.db.get_centerline_nodes(project_id)

        total_length = sum(cl['length'] for cl in centerlines)

        return {
            'success': True,
            'centerlines': centerlines,
            'nodes': nodes,
            'summary': {
                'centerlines': len(centerlines),
                'nodes': len(nodes),
                'total_length': total_length,
                'total_length_m': total_length / 1000
            }
        }

    def get_summary(self, project_id: int) -> dict:
        """
        取得中心線統計摘要

        Args:
            project_id: 專案 ID

        Returns:
            統計資料
        """
        return self.db.get_centerline_summary(project_id)

    def clear(self, project_id: int) -> dict:
        """
        清除專案的所有中心線資料

        Args:
            project_id: 專案 ID

        Returns:
            刪除統計
        """
        result = self.db.clear_centerlines(project_id)
        result['success'] = True
        return result

    def get_standard_thicknesses(self) -> dict:
        """
        取得標準牆厚度列表

        Returns:
            標準厚度資訊
        """
        return {
            'thicknesses_mm': STANDARD_THICKNESSES,
            'thicknesses_cm': [t / 10 for t in STANDARD_THICKNESSES],
            'tolerance_mm': STANDARD_TOLERANCE,
            'tolerance_cm': STANDARD_TOLERANCE / 10
        }

    def calculate_centerlines_from_segments(
        self,
        segments: List[dict],
        auto_break: bool = True,
        merge_overlaps: bool = True,
        connect_corners: bool = True,
        corner_tolerance: float = 50.0,
        insunits: int = 0,
        progress_callback = None
    ) -> dict:
        """
        從傳入的線段列表計算中心線（用於前端選取線段的統計功能）

        此方法不儲存到資料庫，僅返回計算結果供前端顯示。
        會識別未配對的線段，讓前端分開顯示「中心線長度」和「未配對線段長度」。

        Pac-Man 走廊模式：
        1. 轉角連接 - 中心線在走廊轉角處 (L/T 型) 自動連接
        2. 遇牆停止 - 中心線遇到其他牆壁時停止

        Args:
            segments: 線段資料列表，每個 dict 需包含:
                - id: 線段 ID
                - start_x, start_y, end_x, end_y: 座標
                - length: 長度
                - layer 或 dxf_layer: 圖層名稱
            auto_break: 是否在交叉點自動切斷中心線
            merge_overlaps: 是否合併重疊的中心線
            connect_corners: 是否在轉角處連接中心線 (Pac-Man 模式)
            corner_tolerance: 轉角端點聚類容差 (mm)，預設 50mm
            insunits: DXF INSUNITS 值 (用於座標精度)

        Returns:
            計算結果 dict，包含：
            - centerlines: 中心線列表
            - nodes: 節點列表
            - corners: 偵測到的轉角列表 (Pac-Man 模式)
            - by_layer: 按圖層統計（中心線長度 + 未配對長度）
            - uncovered_segments: 未配對的線段列表
        """
        if not segments:
            return {
                'success': True,
                'summary': {
                    'total_segments': 0,
                    'parallel_pairs': 0,
                    'centerlines': 0,
                    'centerline_length': 0,
                    'uncovered_length': 0,
                    'nodes': 0,
                    'corners': 0
                },
                'centerlines': [],
                'nodes': [],
                'corners': [],
                'by_layer': [],
                'uncovered_segments': []
            }

        # 格式化線段資料
        # 注意：多線段分解現在在 DXFParser 匯入時已完成
        # 此處只需格式化座標（防禦性四捨五入）
        formatted_segments = []
        for seg in segments:
            layer = seg.get('layer', seg.get('dxf_layer', ''))
            base_id = str(seg['id'])

            # 注意：資料庫回傳的是 start_x/end_x，前端傳入的可能是 start_point
            if 'start_x' in seg:
                formatted_segments.append(round_segment_coordinates({
                    'id': base_id,
                    'original_id': seg.get('parent_entity_id', base_id),
                    'start_x': seg['start_x'],
                    'start_y': seg['start_y'],
                    'end_x': seg['end_x'],
                    'end_y': seg['end_y'],
                    'length': seg['length'],
                    'layer': layer,
                    'dxf_layer': layer,
                    'is_decomposed': seg.get('parent_entity_id') is not None
                }, insunits))
            else:
                # 舊格式相容 (start_point / end_point)
                formatted_segments.append(round_segment_coordinates({
                    'id': base_id,
                    'original_id': seg.get('parent_entity_id', base_id),
                    'start_x': seg['start_point'][0] if 'start_point' in seg else seg['start_x'],
                    'start_y': seg['start_point'][1] if 'start_point' in seg else seg['start_y'],
                    'end_x': seg['end_point'][0] if 'end_point' in seg else seg['end_x'],
                    'end_y': seg['end_point'][1] if 'end_point' in seg else seg['end_y'],
                    'length': seg['length'],
                    'layer': layer,
                    'dxf_layer': layer,
                    'is_decomposed': seg.get('parent_entity_id') is not None
                }, insunits))

        # 進度更新輔助函數
        def report_progress(step_name, step_num, total=8):
            if progress_callback:
                progress_callback(step_name, step_num, total)

        # 步驟 0.5: 整合共線重疊線段（防禦性措施）
        report_progress('整合共線重疊線段...', 1)
        # 注意：共線重疊整合現在在 /api/parse 上傳時已完成
        # 此處保留作為防禦性措施，處理：
        # 1. 舊資料（上傳時未執行整合）
        # 2. 多段線分解後產生的新共線線段
        print(f"[DEBUG] 步驟 0.5: 檢查共線重疊線段（防禦性）")
        print(f"  輸入線段數: {len(formatted_segments)}")

        collinear_groups_by_layer = find_collinear_groups_by_layer(
            formatted_segments,
            distance_tolerance=5.0,
            angle_tolerance=1.0,
            min_overlap=1.0
        )

        if collinear_groups_by_layer:
            total_groups = sum(len(groups) for groups in collinear_groups_by_layer.values())
            print(f"  發現共線群組: {total_groups} 個")
            for layer, groups in collinear_groups_by_layer.items():
                for g in groups:
                    print(f"    圖層 {layer}: segment_ids={g.segment_ids}, merged_length={g.merged_length:.2f}")

            formatted_segments = merge_collinear_segments_for_centerline(
                formatted_segments,
                collinear_groups_by_layer
            )
        else:
            print(f"  無共線重疊線段")

        # 步驟 1: 偵測平行牆對（多厚度）
        report_progress('偵測平行牆配對...', 2)

        # 根據 INSUNITS 決定單位縮放比例
        # INSUNITS: 0=未指定, 4=mm, 5=cm, 6=m
        insunits_to_scale = {
            4: 1.0,    # mm
            5: 0.1,    # cm -> mm 轉換
            6: 0.001,  # m -> mm 轉換
            1: 25.4,   # 英寸 -> mm
            2: 304.8,  # 英尺 -> mm
        }

        if insunits != 0 and insunits in insunits_to_scale:
            # INSUNITS 已明確指定，直接使用對應的縮放比例
            unit_scale = insunits_to_scale[insunits]
            print(f"開始偵測平行牆... 線段數: {len(formatted_segments)}, INSUNITS={insunits}, scale={unit_scale}")

            parallel_pairs = find_parallel_pairs_multi_thickness(
                formatted_segments,
                custom_thickness=None,
                custom_tolerance=1.0,
                angle_tolerance=1.0,
                min_overlap=10.0,
                unit_scale=unit_scale
            )
        else:
            # INSUNITS=0 或未知：自動偵測單位
            # 嘗試 mm, cm, m 三種縮放比例，選擇配對數最多的
            candidate_scales = [
                (1.0, 'mm'),
                (0.1, 'cm'),
                (0.001, 'm'),
            ]
            best_pairs = []
            best_scale = 1.0
            best_scale_name = 'mm'

            print(f"INSUNITS={insunits}（未指定），自動偵測單位... 線段數: {len(formatted_segments)}")

            for scale, name in candidate_scales:
                pairs = find_parallel_pairs_multi_thickness(
                    formatted_segments,
                    custom_thickness=None,
                    custom_tolerance=1.0,
                    angle_tolerance=1.0,
                    min_overlap=10.0,
                    unit_scale=scale
                )
                print(f"  嘗試 {name} (scale={scale}): 找到 {len(pairs)} 組配對")
                if len(pairs) > len(best_pairs):
                    best_pairs = pairs
                    best_scale = scale
                    best_scale_name = name

            parallel_pairs = best_pairs
            unit_scale = best_scale
            print(f"  → 自動選擇: {best_scale_name} (scale={best_scale})")

        print(f"找到 {len(parallel_pairs)} 組平行牆配對")


        # 收集已配對的線段 ID
        paired_segment_ids = set()
        for seg1, seg2, match in parallel_pairs:
            paired_segment_ids.add(seg1['id'])
            paired_segment_ids.add(seg2['id'])

        # 識別未配對的線段
        uncovered_segments = [
            seg for seg in formatted_segments
            if seg['id'] not in paired_segment_ids
        ]

        # 如果沒有平行對
        if not parallel_pairs:
            # 全部都是未配對線段
            by_layer = {}
            for seg in formatted_segments:
                layer = seg['layer']
                if layer not in by_layer:
                    by_layer[layer] = {
                        'layer': layer,
                        'centerline_count': 0,
                        'centerline_length': 0.0,
                        'uncovered_count': 0,
                        'uncovered_length': 0.0
                    }
                by_layer[layer]['uncovered_count'] += 1
                by_layer[layer]['uncovered_length'] += seg['length']

            total_uncovered_length = sum(seg['length'] for seg in formatted_segments)

            return {
                'success': True,
                'summary': {
                    'total_segments': len(formatted_segments),
                    'parallel_pairs': 0,
                    'centerlines': 0,
                    'centerline_length': 0,
                    'centerline_length_m': 0,
                    'uncovered_count': len(formatted_segments),
                    'uncovered_length': total_uncovered_length,
                    'uncovered_length_m': total_uncovered_length / 1000,
                    'nodes': 0,
                    'corners': 0
                },
                'centerlines': [],
                'nodes': [],
                'corners': [],
                'by_layer': list(by_layer.values()),
                'uncovered_segments': uncovered_segments
            }

        # 步驟 2: 計算中心線
        report_progress('計算中心線...', 3)
        centerlines = build_centerlines_from_pairs(parallel_pairs)

        # 步驟 3: 先合併重疊的中心線（在偵測交點之前）
        report_progress('合併重疊中心線...', 4)
        # 這樣可以確保重疊的線段先被合併，然後在交點處正確切斷
        print(f"[DEBUG] 步驟 3: 合併重疊中心線")
        print(f"  合併前中心線數量: {len(centerlines)}")
        if merge_overlaps and len(centerlines) > 1:
            overlap_groups = detect_collinear_centerlines(centerlines)
            if overlap_groups:
                print(f"  發現 {len(overlap_groups)} 組重疊群組")
                centerlines = merge_overlapping_centerlines(centerlines, overlap_groups)
                print(f"  合併後中心線數量: {len(centerlines)}")
            else:
                print(f"  無重疊群組")

        # 步驟 4: 偵測合併後的中心線交點
        report_progress('偵測交點...', 5)
        print(f"[DEBUG] 步驟 4: 偵測交點")
        all_nodes: List[CenterlineNode] = []

        # 4a: 偵測中心線交叉點（使用合併後的中心線）
        intersection_nodes = detect_centerline_intersections(centerlines)
        all_nodes.extend(intersection_nodes)
        print(f"  中心線交叉點: {len(intersection_nodes)} 個")

        # 4b: 偵測牆體接觸點
        wall_contacts = detect_wall_contact_points(formatted_segments)
        print(f"  牆體接觸點: {len(wall_contacts)} 個")

        # 步驟 5: 在交點處切斷合併後的中心線
        report_progress('切斷中心線...', 6)
        print(f"[DEBUG] 步驟 5: 在交點處切斷")
        if auto_break and (all_nodes or wall_contacts):
            centerlines = apply_centerline_breaks(centerlines, all_nodes, wall_contacts)
            print(f"  切斷後中心線數量: {len(centerlines)}")

            # 重新偵測切斷後的交叉點
            new_nodes = detect_centerline_intersections(centerlines)
            node_id = max(n.id for n in all_nodes) + 1 if all_nodes else 1
            for node in new_nodes:
                node.id = node_id
                node_id += 1
            all_nodes.extend(new_nodes)

        # 步驟 5.5: 應用小精靈停止條件 (先停止，確保端點位置正確)
        report_progress('應用停止條件...', 7)
        # 停止條件 1: 當左/右兩側有一邊斷開時停止
        # 停止條件 2: 當碰到其他選取的線段時停止
        centerlines = apply_pacman_stop_conditions(
            centerlines,
            formatted_segments,  # 用戶選取的所有線段
            parallel_pairs,      # 平行牆對資訊
            tolerance=5.0
        )

        # 步驟 5.6: Pac-Man 轉角偵測與連接 (基於停止後的端點)
        # 偵測走廊轉角 (L 型、T 型等) 並連接中心線
        corners: List[CorridorCorner] = []
        # 已禁用轉角連接：改為保持中心線端點 = M1/M2（識別點中點）
        # if connect_corners and len(centerlines) > 1:
        #     # 偵測轉角
        #     corners = detect_corridor_corners(
        #         centerlines,
        #         parallel_pairs,
        #         tolerance=corner_tolerance
        #     )
        #
        #     # 在轉角處連接中心線
        #     if corners:
        #         centerlines = connect_centerlines_at_corners(centerlines, corners, formatted_segments)

        # 步驟 5.7: 節點去重和孤立節點過濾（修復 3 和 5）
        print(f"[DEBUG] 步驟 5.7: 節點去重和過濾")
        print(f"  去重前節點數量: {len(all_nodes)}")
        
        # 去除重複節點
        all_nodes = deduplicate_nodes(all_nodes, tolerance=0.001)
        
        # 過濾孤立節點（沒有中心線經過的節點）
        all_nodes = filter_orphan_nodes(all_nodes, centerlines, tolerance=0.0001)
        
        print(f"  最終節點數量: {len(all_nodes)}")

        # 步驟 5.8: 合併相鄰共線中心線（最終後處理）
        # 將同圖層、同方向、端點接近的中心線片段合併為一條連續線
        print(f"[DEBUG] 步驟 5.8: 合併相鄰共線中心線")
        print(f"  合併前中心線數量: {len(centerlines)}")
        centerlines = merge_adjacent_collinear_centerlines(
            centerlines,
            distance_tolerance=5.0,
            angle_tolerance=2.0,
            gap_tolerance=50.0
        )
        print(f"  合併後中心線數量: {len(centerlines)}")

        # 步驟 6: 按圖層統計
        report_progress('彙整統計結果...', 8)
        by_layer: Dict[str, dict] = {}

        # 統計中心線長度（按圖層）
        for cl in centerlines:
            layer = cl.layer
            if layer not in by_layer:
                by_layer[layer] = {
                    'layer': layer,
                    'centerline_count': 0,
                    'centerline_length': 0.0,
                    'uncovered_count': 0,
                    'uncovered_length': 0.0
                }
            by_layer[layer]['centerline_count'] += 1
            by_layer[layer]['centerline_length'] += cl.length

        # 統計未配對線段長度（按圖層）
        for seg in uncovered_segments:
            layer = seg['layer']
            if layer not in by_layer:
                by_layer[layer] = {
                    'layer': layer,
                    'centerline_count': 0,
                    'centerline_length': 0.0,
                    'uncovered_count': 0,
                    'uncovered_length': 0.0
                }
            by_layer[layer]['uncovered_count'] += 1
            by_layer[layer]['uncovered_length'] += seg['length']

        # 計算總長度
        total_centerline_length = sum(cl.length for cl in centerlines)
        total_uncovered_length = sum(seg['length'] for seg in uncovered_segments)

        return {
            'success': True,
            'summary': {
                'total_segments': len(formatted_segments),
                'parallel_pairs': len(parallel_pairs),
                'centerlines': len(centerlines),
                'centerline_length': total_centerline_length,
                'centerline_length_m': total_centerline_length / 1000,
                'uncovered_count': len(uncovered_segments),
                'uncovered_length': total_uncovered_length,
                'uncovered_length_m': total_uncovered_length / 1000,
                'nodes': len(all_nodes),
                'corners': len(corners)
            },
            'centerlines': centerline_segments_to_dict(centerlines),
            'nodes': centerline_nodes_to_dict(all_nodes),
            'corners': corridor_corners_to_dict(corners),
            'by_layer': list(by_layer.values()),
            'uncovered_segments': uncovered_segments,
            'merged_segments': formatted_segments  # 新增: 回傳共線整合後的線段供前端顯示
        }


def parallel_group_to_dict(group: ParallelGroup) -> dict:
    """將 ParallelGroup 轉換為 dict"""
    return {
        'group_id': group.group_id,
        'segment_ids': group.segment_ids,
        'primary_id': group.primary_id,
        'is_overlap': group.is_overlap,
        'min_distance': group.min_distance,
        'max_distance': group.max_distance,
        'members': [
            {
                'segment_id': m.segment_id,
                'layer': m.layer,
                'length': m.length,
                'distance_to_primary': m.distance_to_primary
            }
            for m in group.members
        ]
    }


def parallel_groups_to_dict(groups: List[ParallelGroup]) -> List[dict]:
    """將 ParallelGroup 列表轉換為 dict 列表"""
    return [parallel_group_to_dict(g) for g in groups]


# ==================== 測試函式 ====================

def test_wall_merger():
    """測試 WallMerger 功能"""
    import os

    print("\n" + "=" * 60)
    print("WallMerger 測試")
    print("=" * 60)

    # 使用測試資料庫
    test_db_path = os.path.join(os.getcwd(), "test_wall_merger.db")

    # 清除舊的測試資料庫
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    db = DatabaseManager(test_db_path)
    merger = WallMerger(db)

    # 建立測試專案
    project_id = db.create_project("測試專案", "test.dxf")
    print(f"\n建立測試專案 ID: {project_id}")

    # 建立測試線段（模擬重疊物件和正常牆pair）
    test_segments = [
        # 重疊物件：三條幾乎重疊的線（距離 < 5mm）
        {'id': 'seg1', 'layer': 'WALL-15CM', 'entity_type': 'LINE',
         'start_point': (0, 0), 'end_point': (10000, 0), 'length': 10000},
        {'id': 'seg2', 'layer': 'WALL-15CM', 'entity_type': 'LINE',
         'start_point': (0, 2), 'end_point': (9800, 2), 'length': 9800},  # 距離 2mm
        {'id': 'seg3', 'layer': 'WALL-15CM', 'entity_type': 'LINE',
         'start_point': (0, 4), 'end_point': (9500, 4), 'length': 9500},  # 距離 4mm

        # 正常牆 pair：兩條間距 150mm 的線
        {'id': 'seg4', 'layer': 'WALL-15CM', 'entity_type': 'LINE',
         'start_point': (0, 1000), 'end_point': (8000, 1000), 'length': 8000},
        {'id': 'seg5', 'layer': 'WALL-15CM', 'entity_type': 'LINE',
         'start_point': (0, 1150), 'end_point': (7500, 1150), 'length': 7500},  # 距離 150mm

        # 超出範圍：距離 300mm（超過 150 * 1.5 = 225mm）
        {'id': 'seg6', 'layer': 'WALL-15CM', 'entity_type': 'LINE',
         'start_point': (0, 2000), 'end_point': (6000, 2000), 'length': 6000},
        {'id': 'seg7', 'layer': 'WALL-15CM', 'entity_type': 'LINE',
         'start_point': (0, 2300), 'end_point': (5500, 2300), 'length': 5500},  # 距離 300mm
    ]

    # 匯入線段
    count = db.import_segments(project_id, test_segments)
    print(f"匯入 {count} 條線段")

    # 偵測平行群組
    print("\n偵測平行群組（牆厚 150mm, 倍數 1.5）...")
    result = merger.detect_and_save(
        project_id,
        wall_thickness=150,
        thickness_multiplier=1.5,
        overlap_threshold=5.0
    )

    print(f"\n偵測結果:")
    print(f"  總群組數: {result['total_groups']}")
    print(f"  重疊群組: {result['overlap_groups']}")
    print(f"  正常群組: {result['normal_groups']}")

    # 取得統計資訊
    stats = merger.get_statistics(project_id)
    print(f"\n統計資訊:")
    print(f"  總群組數: {stats['total_groups']}")
    print(f"  重疊群組數: {stats['overlap_groups']}")
    print(f"  涉及線段數: {stats['affected_segments']}")
    print(f"  總線段數: {stats['total_segments']}")
    print(f"  群組比例: {stats['group_ratio']:.2%}")

    # 取得重疊群組詳細資訊
    overlap_groups = merger.get_overlap_groups_for_display(project_id)
    print(f"\n重疊群組詳細資訊:")
    for group in overlap_groups:
        print(f"\n  群組 {group['group_id']}:")
        print(f"    成員數: {group['member_count']}")
        print(f"    最小距離: {group['min_distance']:.2f}mm")
        print(f"    最大距離: {group['max_distance']:.2f}mm")
        print(f"    成員:")
        for m in group['members']:
            dist_str = "基準" if m['distance_to_primary'] == 0 else f"+{m['distance_to_primary']:.1f}mm"
            print(f"      - {m['layer']}: {m['length']:.0f}mm ({dist_str})")

    # 清理
    db.close()
    os.remove(test_db_path)

    print("\n" + "=" * 60)
    print("測試完成")
    print("=" * 60)


if __name__ == "__main__":
    test_wall_merger()
