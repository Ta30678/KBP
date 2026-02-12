"""
Test Collinear Overlap Detection and Merging
測試共線重疊偵測與合併功能
"""
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 測試核心演算法
from app.business.geometry_utils import (
    check_collinear_overlap,
    merge_intervals,
    merge_collinear_chain,
    find_collinear_groups,
    find_collinear_groups_by_layer,
    CollinearGroup
)


def test_check_collinear_overlap():
    """測試共線重疊檢查函式"""
    print("\n" + "=" * 60)
    print("測試 1: check_collinear_overlap")
    print("=" * 60)

    # 測試案例 1: 完全重疊的兩條線段
    print("\n案例 1: 完全重疊")
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000}
    seg2 = {'id': 2, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000}
    result = check_collinear_overlap(seg1, seg2)
    print(f"  結果: {'有重疊' if result else '無重疊'} (預期: 有重疊)")
    if result:
        print(f"  垂直距離: {result['perpendicular_distance']:.2f} mm (預期: 0.00)")
        print(f"  重疊長度: {result['overlap_length']:.2f} mm (預期: 1000.00)")
    assert result is not None, "完全重疊應該被偵測到"

    # 測試案例 2: 部分重疊
    print("\n案例 2: 部分重疊")
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000}
    seg2 = {'id': 2, 'start_x': 500, 'start_y': 0, 'end_x': 1500, 'end_y': 0, 'length': 1000}
    result = check_collinear_overlap(seg1, seg2)
    print(f"  結果: {'有重疊' if result else '無重疊'} (預期: 有重疊)")
    if result:
        print(f"  重疊長度: {result['overlap_length']:.2f} mm (預期: 500.00)")
    assert result is not None, "部分重疊應該被偵測到"
    assert abs(result['overlap_length'] - 500) < 1, "重疊長度應約為 500mm"

    # 測試案例 3: 完全包含
    print("\n案例 3: 完全包含（短線在長線內）")
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000}
    seg2 = {'id': 2, 'start_x': 200, 'start_y': 0, 'end_x': 800, 'end_y': 0, 'length': 600}
    result = check_collinear_overlap(seg1, seg2)
    print(f"  結果: {'有重疊' if result else '無重疊'} (預期: 有重疊)")
    if result:
        print(f"  重疊長度: {result['overlap_length']:.2f} mm (預期: 600.00)")
    assert result is not None, "包含關係應該被偵測到"
    assert abs(result['overlap_length'] - 600) < 1, "重疊長度應約為 600mm"

    # 測試案例 4: 接近共線但有小距離（< 5mm）
    print("\n案例 4: 接近共線 (距離 3mm)")
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000}
    seg2 = {'id': 2, 'start_x': 0, 'start_y': 3, 'end_x': 1000, 'end_y': 3, 'length': 1000}
    result = check_collinear_overlap(seg1, seg2, distance_tolerance=5.0)
    print(f"  結果: {'有重疊' if result else '無重疊'} (預期: 有重疊)")
    if result:
        print(f"  垂直距離: {result['perpendicular_distance']:.2f} mm (預期: 3.00)")
    assert result is not None, "距離 3mm 應在 5mm 容許範圍內"

    # 測試案例 5: 超出共線容許範圍（> 5mm）
    print("\n案例 5: 超出共線範圍 (距離 10mm)")
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000}
    seg2 = {'id': 2, 'start_x': 0, 'start_y': 10, 'end_x': 1000, 'end_y': 10, 'length': 1000}
    result = check_collinear_overlap(seg1, seg2, distance_tolerance=5.0)
    print(f"  結果: {'有重疊' if result else '無重疊'} (預期: 無重疊)")
    assert result is None, "距離 10mm 應超出 5mm 容許範圍"

    # 測試案例 6: 不重疊（有間隙）
    print("\n案例 6: 不重疊（有間隙）")
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 100, 'end_y': 0, 'length': 100}
    seg2 = {'id': 2, 'start_x': 200, 'start_y': 0, 'end_x': 300, 'end_y': 0, 'length': 100}
    result = check_collinear_overlap(seg1, seg2)
    print(f"  結果: {'有重疊' if result else '無重疊'} (預期: 無重疊)")
    assert result is None, "有間隙的線段不應被偵測為重疊"

    # 測試案例 7: 垂直線段（不平行）
    print("\n案例 7: 垂直線段")
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000}
    seg2 = {'id': 2, 'start_x': 500, 'start_y': 0, 'end_x': 500, 'end_y': 1000, 'length': 1000}
    result = check_collinear_overlap(seg1, seg2)
    print(f"  結果: {'有重疊' if result else '無重疊'} (預期: 無重疊)")
    assert result is None, "垂直線段不應被偵測為共線重疊"

    print("\n[PASS] check_collinear_overlap 測試通過")


def test_merge_intervals():
    """測試區間合併演算法"""
    print("\n" + "=" * 60)
    print("測試 2: merge_intervals")
    print("=" * 60)

    # 案例 1: 完全重疊區間
    print("\n案例 1: 完全重疊區間")
    intervals = [(0, 100), (0, 100)]
    result = merge_intervals(intervals)
    print(f"  輸入: {intervals}")
    print(f"  輸出: {result} (預期: [(0, 100)])")
    assert result == [(0, 100)], "完全重疊應合併為一個區間"

    # 案例 2: 部分重疊區間
    print("\n案例 2: 部分重疊區間")
    intervals = [(0, 100), (50, 150)]
    result = merge_intervals(intervals)
    print(f"  輸入: {intervals}")
    print(f"  輸出: {result} (預期: [(0, 150)])")
    assert result == [(0, 150)], "部分重疊應合併"

    # 案例 3: 多區間合併
    print("\n案例 3: 多區間合併")
    intervals = [(0, 100), (50, 150), (200, 300)]
    result = merge_intervals(intervals)
    print(f"  輸入: {intervals}")
    print(f"  輸出: {result} (預期: [(0, 150), (200, 300)])")
    assert result == [(0, 150), (200, 300)], "應合併為兩個不相連的區間"

    # 案例 4: 三段連續合併
    print("\n案例 4: 三段連續合併")
    intervals = [(0, 100), (80, 200), (150, 300)]
    result = merge_intervals(intervals)
    print(f"  輸入: {intervals}")
    print(f"  輸出: {result} (預期: [(0, 300)])")
    assert result == [(0, 300)], "三段連續應合併為一個區間"

    print("\n[PASS] merge_intervals 測試通過")


def test_merge_collinear_chain():
    """測試共線鏈合併"""
    print("\n" + "=" * 60)
    print("測試 3: merge_collinear_chain")
    print("=" * 60)

    # 案例 1: 兩條部分重疊的線段
    print("\n案例 1: 兩條部分重疊")
    segments = [
        {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000, 'layer': 'WALL'},
        {'id': 2, 'start_x': 500, 'start_y': 0, 'end_x': 1500, 'end_y': 0, 'length': 1000, 'layer': 'WALL'}
    ]
    result = merge_collinear_chain(segments)
    print(f"  原始總長度: {result.original_total_length:.2f} mm (預期: 2000.00)")
    print(f"  合併後長度: {result.merged_length:.2f} mm (預期: 1500.00)")
    print(f"  重複長度: {result.duplicate_length:.2f} mm (預期: 500.00)")
    assert abs(result.original_total_length - 2000) < 1
    assert abs(result.merged_length - 1500) < 1
    assert abs(result.duplicate_length - 500) < 1

    # 案例 2: 三條線段鏈
    print("\n案例 2: 三條線段鏈")
    segments = [
        {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000, 'layer': 'WALL'},
        {'id': 2, 'start_x': 500, 'start_y': 0, 'end_x': 1500, 'end_y': 0, 'length': 1000, 'layer': 'WALL'},
        {'id': 3, 'start_x': 1000, 'start_y': 0, 'end_x': 2000, 'end_y': 0, 'length': 1000, 'layer': 'WALL'}
    ]
    result = merge_collinear_chain(segments)
    print(f"  原始總長度: {result.original_total_length:.2f} mm (預期: 3000.00)")
    print(f"  合併後長度: {result.merged_length:.2f} mm (預期: 2000.00)")
    print(f"  重複長度: {result.duplicate_length:.2f} mm (預期: 1000.00)")
    assert abs(result.original_total_length - 3000) < 1
    assert abs(result.merged_length - 2000) < 1
    assert abs(result.duplicate_length - 1000) < 1

    print("\n[PASS] merge_collinear_chain 測試通過")


def test_find_collinear_groups_by_layer():
    """測試按圖層分組偵測"""
    print("\n" + "=" * 60)
    print("測試 4: find_collinear_groups_by_layer")
    print("=" * 60)

    # 建立測試線段（兩個圖層各有重疊）
    segments = [
        # 圖層 A: 兩條重疊線段
        {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0, 'length': 1000, 'layer': 'WALL-A'},
        {'id': 2, 'start_x': 500, 'start_y': 0, 'end_x': 1500, 'end_y': 0, 'length': 1000, 'layer': 'WALL-A'},
        # 圖層 B: 兩條重疊線段
        {'id': 3, 'start_x': 0, 'start_y': 100, 'end_x': 800, 'end_y': 100, 'length': 800, 'layer': 'WALL-B'},
        {'id': 4, 'start_x': 300, 'start_y': 100, 'end_x': 1000, 'end_y': 100, 'length': 700, 'layer': 'WALL-B'},
        # 圖層 A: 另一條不重疊的線段（垂直）
        {'id': 5, 'start_x': 2000, 'start_y': 0, 'end_x': 2000, 'end_y': 1000, 'length': 1000, 'layer': 'WALL-A'},
    ]

    result = find_collinear_groups_by_layer(segments, distance_tolerance=5.0)

    print(f"\n偵測到 {len(result)} 個圖層有重疊:")
    for layer, groups in result.items():
        print(f"\n  圖層 {layer}:")
        for g in groups:
            print(f"    群組 {g.group_id}: {len(g.segment_ids)} 條線段")
            print(f"      原始長度: {g.original_total_length:.2f} mm")
            print(f"      合併長度: {g.merged_length:.2f} mm")
            print(f"      重複長度: {g.duplicate_length:.2f} mm")

    assert 'WALL-A' in result, "WALL-A 應有重疊群組"
    assert 'WALL-B' in result, "WALL-B 應有重疊群組"
    assert len(result['WALL-A']) == 1, "WALL-A 應有 1 個重疊群組"
    assert len(result['WALL-B']) == 1, "WALL-B 應有 1 個重疊群組"

    print("\n[PASS] find_collinear_groups_by_layer 測試通過")


def test_integration_with_database():
    """測試與資料庫的整合"""
    print("\n" + "=" * 60)
    print("測試 5: 資料庫整合測試")
    print("=" * 60)

    from app.data.database import DatabaseManager
    from app.business.wall_merger import WallMerger

    # 使用測試資料庫
    test_db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_collinear.db")

    # 清除舊的測試資料庫
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    db = DatabaseManager(test_db_path)
    merger = WallMerger(db)

    # 建立測試專案
    project_id = db.create_project("共線測試專案", "test.dxf")
    print(f"\n建立測試專案 ID: {project_id}")

    # 建立測試線段（模擬共線重疊）
    test_segments = [
        # 水平重疊
        {'id': 'seg1', 'layer': 'WALL-輕', 'entity_type': 'LINE',
         'start_point': (0, 0), 'end_point': (3000, 0), 'length': 3000},
        {'id': 'seg2', 'layer': 'WALL-輕', 'entity_type': 'LINE',
         'start_point': (1000, 0), 'end_point': (4000, 0), 'length': 3000},  # 重疊 2000mm

        # 垂直重疊
        {'id': 'seg3', 'layer': 'WALL-輕', 'entity_type': 'LINE',
         'start_point': (5000, 0), 'end_point': (5000, 2000), 'length': 2000},
        {'id': 'seg4', 'layer': 'WALL-輕', 'entity_type': 'LINE',
         'start_point': (5000, 1000), 'end_point': (5000, 3000), 'length': 2000},  # 重疊 1000mm

        # 不重疊的線段
        {'id': 'seg5', 'layer': 'WALL-輕', 'entity_type': 'LINE',
         'start_point': (10000, 0), 'end_point': (11000, 0), 'length': 1000},
    ]

    # 匯入線段
    count = db.import_segments(project_id, test_segments)
    print(f"匯入 {count} 條線段")

    # 偵測共線重疊（預覽模式）
    print("\n偵測共線重疊（預覽模式）...")
    result = merger.detect_and_merge_collinear(
        project_id,
        distance_tolerance=5.0,
        preview_only=True
    )

    print(f"\n偵測結果:")
    print(f"  發現重疊群組: {result['summary']['total_overlap_groups']}")
    print(f"  涉及線段數: {result['summary']['total_segments_affected']}")
    print(f"  重複長度: {result['summary']['duplicate_length_detected']:.2f} mm")

    assert result['summary']['total_overlap_groups'] == 2, "應偵測到 2 個重疊群組"
    assert abs(result['summary']['duplicate_length_detected'] - 3000) < 10, "重複長度應約為 3000mm"

    # 執行合併
    print("\n執行合併...")
    result = merger.detect_and_merge_collinear(
        project_id,
        distance_tolerance=5.0,
        preview_only=False
    )

    print(f"\n合併結果:")
    print(f"  合併群組數: {result['merge_result']['total_groups']}")
    print(f"  合併線段數: {result['merge_result']['total_segments_merged']}")
    print(f"  移除重複長度: {result['merge_result']['total_duplicate_length']:.2f} mm")

    # 驗證統計
    stats = merger.get_collinear_statistics(project_id)
    print(f"\n統計資訊:")
    print(f"  合併記錄數: {stats['total_merge_groups']}")
    print(f"  已合併線段: {stats['total_segments_merged']}")
    print(f"  已移除重複: {stats['total_duplicate_removed']:.2f} mm")

    # 清理
    db.close()
    os.remove(test_db_path)

    print("\n[PASS] 資料庫整合測試通過")


def test_calculate_net_length():
    """測試淨長度計算功能"""
    print("\n" + "=" * 60)
    print("測試 6: calculate_net_length (淨長度計算)")
    print("=" * 60)

    from app.data.database import DatabaseManager
    from app.business.wall_merger import WallMerger

    # 使用測試資料庫
    test_db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_net_length.db")

    # 清除舊的測試資料庫
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    db = DatabaseManager(test_db_path)
    merger = WallMerger(db)

    # 建立測試專案
    project_id = db.create_project("淨長度測試專案", "test.dxf")
    print(f"\n建立測試專案 ID: {project_id}")

    # 建立測試線段（模擬使用者截圖中的情況）
    # 三條重疊線段: 3000mm + 3320mm + 5200mm = 11520mm
    # 實際淨長度應該是最長那條約 5200mm
    test_segments = [
        {'id': 'seg1', 'layer': 'WALL', 'entity_type': 'LINE',
         'start_point': (0, 0), 'end_point': (3000, 0), 'length': 3000},
        {'id': 'seg2', 'layer': 'WALL', 'entity_type': 'LINE',
         'start_point': (100, 0), 'end_point': (3420, 0), 'length': 3320},
        {'id': 'seg3', 'layer': 'WALL', 'entity_type': 'LINE',
         'start_point': (0, 0), 'end_point': (5200, 0), 'length': 5200},
    ]

    # 匯入線段
    count = db.import_segments(project_id, test_segments)
    print(f"匯入 {count} 條線段")

    # 取得線段 ID（資料庫中的 ID，不是 segment_uid）
    segments = db.get_segments(project_id)
    segment_ids = [seg['id'] for seg in segments]
    print(f"線段 ID: {segment_ids}")

    # 計算淨長度
    print("\n計算淨長度...")
    result = merger.calculate_net_length(segment_ids)

    print(f"\n計算結果:")
    print(f"  線段數量: {result['segment_count']}")
    print(f"  簡單加總: {result['total_length']:.2f} mm ({result['total_length']/1000:.2f} m)")
    print(f"  淨長度: {result['net_length']:.2f} mm ({result['net_length']/1000:.2f} m)")
    print(f"  重複長度: {result['duplicate_length']:.2f} mm")
    print(f"  重疊群組: {result['overlap_groups']}")

    # 驗證結果
    expected_total = 3000 + 3320 + 5200  # 11520
    expected_net = 5200  # 最長線段覆蓋所有其他線段
    expected_duplicate = expected_total - expected_net  # 6320

    print(f"\n預期值:")
    print(f"  簡單加總: {expected_total} mm")
    print(f"  淨長度: {expected_net} mm (三條線完全共線，合併後長度)")
    print(f"  重複長度: {expected_duplicate} mm")

    assert result['segment_count'] == 3, "應有 3 條線段"
    assert abs(result['total_length'] - expected_total) < 1, f"總長度應為 {expected_total}"
    assert abs(result['net_length'] - expected_net) < 1, f"淨長度應為 {expected_net}"
    assert result['overlap_groups'] == 1, "應有 1 個重疊群組"

    # 測試不同圖層的線段（不應合併）
    print("\n測試案例 2: 不同圖層線段")
    test_segments2 = [
        {'id': 'seg4', 'layer': 'WALL-A', 'entity_type': 'LINE',
         'start_point': (10000, 0), 'end_point': (11000, 0), 'length': 1000},
        {'id': 'seg5', 'layer': 'WALL-B', 'entity_type': 'LINE',
         'start_point': (10000, 0), 'end_point': (11000, 0), 'length': 1000},
    ]

    count = db.import_segments(project_id, test_segments2)
    segments = db.get_segments(project_id)
    segment_ids_layer = [seg['id'] for seg in segments if seg['dxf_layer'] in ['WALL-A', 'WALL-B']]

    result2 = merger.calculate_net_length(segment_ids_layer)
    print(f"  不同圖層總長度: {result2['total_length']:.2f} mm")
    print(f"  不同圖層淨長度: {result2['net_length']:.2f} mm")
    print(f"  不同圖層重疊群組: {result2['overlap_groups']}")

    assert result2['overlap_groups'] == 0, "不同圖層不應有重疊群組"
    assert abs(result2['net_length'] - result2['total_length']) < 1, "不同圖層淨長度應等於總長度"

    # 清理
    db.close()
    os.remove(test_db_path)

    print("\n[PASS] calculate_net_length 測試通過")


def main():
    """執行所有測試"""
    print("\n" + "=" * 80)
    print("共線重疊偵測功能測試")
    print("=" * 80)

    try:
        test_check_collinear_overlap()
        test_merge_intervals()
        test_merge_collinear_chain()
        test_find_collinear_groups_by_layer()
        test_integration_with_database()
        test_calculate_net_length()

        print("\n" + "=" * 80)
        print("[SUCCESS] 所有測試通過！")
        print("=" * 80)

    except AssertionError as e:
        print(f"\n[FAIL] 測試失敗: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] 發生錯誤: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
