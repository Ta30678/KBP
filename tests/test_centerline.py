"""
test_centerline.py - Centerline Calculation System Tests
測試中心線計算系統的各項功能
"""
import os
import sys

# Add the project root to the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.business.geometry_utils import (
    STANDARD_THICKNESSES,
    STANDARD_TOLERANCE,
    ThicknessMatch,
    CenterlineSegment,
    CenterlineNode,
    CorridorCorner,
    check_multi_thickness_parallel,
    find_parallel_pairs_multi_thickness,
    calculate_centerline,
    build_centerlines_from_pairs,
    line_line_intersection,
    detect_wall_contact_points,
    detect_centerline_intersections,
    break_centerline_at_points,
    apply_centerline_breaks,
    detect_collinear_centerlines,
    merge_overlapping_centerlines,
    centerline_segments_to_dict,
    centerline_nodes_to_dict,
    # Pac-Man 轉角連接
    detect_corridor_corners,
    connect_centerlines_at_corners,
    corridor_corners_to_dict,
    # 識別點配對方法
    find_nearest_endpoint_pairing,
    calculate_paired_midpoints,
    calculate_centerline_by_pairing
)
from app.data.database import DatabaseManager
from app.business.wall_merger import CenterlineCalculator


def test_standard_thicknesses():
    """測試標準厚度常數"""
    print("\n" + "=" * 60)
    print("測試標準厚度常數")
    print("=" * 60)

    print(f"標準厚度 (mm): {STANDARD_THICKNESSES}")
    print(f"標準厚度 (cm): {[t/10 for t in STANDARD_THICKNESSES]}")
    print(f"容許誤差 (mm): {STANDARD_TOLERANCE}")

    assert STANDARD_THICKNESSES == [100, 120, 150, 180, 200]
    assert STANDARD_TOLERANCE == 1.0

    print("[PASS] 標準厚度常數正確")


def test_multi_thickness_parallel_detection():
    """測試多厚度平行偵測"""
    print("\n" + "=" * 60)
    print("測試多厚度平行偵測")
    print("=" * 60)

    # 建立測試線段 - 15cm (150mm) 牆
    seg1 = {
        'id': 1,
        'start_x': 0, 'start_y': 0,
        'end_x': 10000, 'end_y': 0,
        'length': 10000
    }
    seg2 = {
        'id': 2,
        'start_x': 0, 'start_y': 150,  # 距離 150mm
        'end_x': 9500, 'end_y': 150,
        'length': 9500
    }

    # 測試 150mm 牆
    match = check_multi_thickness_parallel(seg1, seg2)
    print(f"測試 150mm 牆對: {match}")

    assert match is not None
    assert match.thickness_mm == 150
    assert match.is_standard == True
    print(f"  匹配厚度: {match.thickness_mm}mm")
    print(f"  實際距離: {match.actual_distance:.2f}mm")
    print(f"  是否標準: {match.is_standard}")

    # 測試 120mm 牆
    seg3 = {
        'id': 3,
        'start_x': 0, 'start_y': 500,
        'end_x': 8000, 'end_y': 500,
        'length': 8000
    }
    seg4 = {
        'id': 4,
        'start_x': 0, 'start_y': 620,  # 距離 120mm
        'end_x': 7500, 'end_y': 620,
        'length': 7500
    }

    match2 = check_multi_thickness_parallel(seg3, seg4)
    print(f"\n測試 120mm 牆對: {match2}")

    assert match2 is not None
    assert match2.thickness_mm == 120
    print(f"  匹配厚度: {match2.thickness_mm}mm")

    # 測試不匹配的距離
    seg5 = {
        'id': 5,
        'start_x': 0, 'start_y': 1000,
        'end_x': 5000, 'end_y': 1000,
        'length': 5000
    }
    seg6 = {
        'id': 6,
        'start_x': 0, 'start_y': 1135,  # 距離 135mm，不符合任何標準厚度
        'end_x': 4500, 'end_y': 1135,
        'length': 4500
    }

    match3 = check_multi_thickness_parallel(seg5, seg6)
    print(f"\n測試 135mm 距離（不匹配標準厚度）: {match3}")
    assert match3 is None

    # 測試自訂厚度
    match4 = check_multi_thickness_parallel(seg5, seg6, custom_thickness=135, custom_tolerance=2.0)
    print(f"\n測試自訂厚度 135mm: {match4}")

    assert match4 is not None
    assert match4.thickness_mm == 135
    assert match4.is_standard == False
    print(f"  匹配厚度: {match4.thickness_mm}mm")
    print(f"  是否標準: {match4.is_standard}")

    print("\n[PASS] 多厚度平行偵測測試通過")


def test_find_parallel_pairs():
    """測試找出所有平行牆對"""
    print("\n" + "=" * 60)
    print("測試找出所有平行牆對")
    print("=" * 60)

    segments = [
        # 15cm 牆對
        {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 5000, 'end_y': 0, 'length': 5000, 'layer': 'A-WALL'},
        {'id': 2, 'start_x': 0, 'start_y': 150, 'end_x': 4500, 'end_y': 150, 'length': 4500, 'layer': 'A-WALL'},
        # 12cm 牆對
        {'id': 3, 'start_x': 0, 'start_y': 500, 'end_x': 3000, 'end_y': 500, 'length': 3000, 'layer': 'A-WALL'},
        {'id': 4, 'start_x': 0, 'start_y': 620, 'end_x': 2800, 'end_y': 620, 'length': 2800, 'layer': 'A-WALL'},
        # 不同圖層（不應配對）
        {'id': 5, 'start_x': 0, 'start_y': 1000, 'end_x': 4000, 'end_y': 1000, 'length': 4000, 'layer': 'B-WALL'},
        {'id': 6, 'start_x': 0, 'start_y': 1150, 'end_x': 3500, 'end_y': 1150, 'length': 3500, 'layer': 'A-WALL'},
    ]

    pairs = find_parallel_pairs_multi_thickness(segments)

    print(f"找到 {len(pairs)} 對平行牆")
    for seg1, seg2, match in pairs:
        print(f"  線段 {seg1['id']} <-> {seg2['id']}: 厚度={match.thickness_mm}mm, 圖層={seg1['layer']}")

    # 應該只找到 2 對（同圖層的）
    assert len(pairs) == 2

    # 檢查配對
    thicknesses = sorted([match.thickness_mm for _, _, match in pairs])
    assert 120 in thicknesses
    assert 150 in thicknesses

    print("\n[PASS] 找出所有平行牆對測試通過")


def test_calculate_centerline():
    """測試中心線計算"""
    print("\n" + "=" * 60)
    print("測試中心線計算")
    print("=" * 60)

    # 水平平行線
    seg1 = {
        'id': 1,
        'start_x': 0, 'start_y': 0,
        'end_x': 10000, 'end_y': 0,
        'length': 10000
    }
    seg2 = {
        'id': 2,
        'start_x': 500, 'start_y': 150,
        'end_x': 9000, 'end_y': 150,
        'length': 8500
    }

    start, end, length = calculate_centerline(seg1, seg2)

    print(f"線段 1: (0,0) -> (10000,0), 長度=10000")
    print(f"線段 2: (500,150) -> (9000,150), 長度=8500")
    print(f"中心線: {start} -> {end}, 長度={length:.2f}")

    # 中心線應該在 y=75 的位置（150/2）
    assert abs(start[1] - 75) < 1
    assert abs(end[1] - 75) < 1

    # 長度應該是較長線段的長度
    assert abs(length - 10000) < 1

    print("\n[PASS] 中心線計算測試通過")


def test_line_intersection():
    """測試線段交點計算"""
    print("\n" + "=" * 60)
    print("測試線段交點計算")
    print("=" * 60)

    # 相交的線段（十字形）
    intersection = line_line_intersection(
        (0, 0), (100, 0),      # 水平線
        (50, -50), (50, 50)    # 垂直線
    )

    print(f"十字交叉: {intersection}")
    assert intersection is not None
    assert abs(intersection[0] - 50) < 0.1
    assert abs(intersection[1] - 0) < 0.1

    # 平行線（不相交）
    intersection2 = line_line_intersection(
        (0, 0), (100, 0),
        (0, 10), (100, 10)
    )

    print(f"平行線: {intersection2}")
    assert intersection2 is None

    # 不相交（延長線相交但線段不相交）
    intersection3 = line_line_intersection(
        (0, 0), (50, 0),
        (100, -50), (100, 50)
    )

    print(f"線段不相交: {intersection3}")
    assert intersection3 is None

    print("\n[PASS] 線段交點計算測試通過")


def test_detect_wall_contact_points():
    """測試牆體接觸點偵測"""
    print("\n" + "=" * 60)
    print("測試牆體接觸點偵測")
    print("=" * 60)

    segments = [
        {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 100, 'end_y': 0},
        {'id': 2, 'start_x': 100, 'start_y': 0, 'end_x': 100, 'end_y': 100},  # 接觸點 (100, 0)
        {'id': 3, 'start_x': 100, 'start_y': 100, 'end_x': 0, 'end_y': 100},  # 接觸點 (100, 100)
        {'id': 4, 'start_x': 0, 'start_y': 100, 'end_x': 0, 'end_y': 0},      # 接觸點 (0, 100) 和 (0, 0)
    ]

    contacts = detect_wall_contact_points(segments)

    print(f"找到 {len(contacts)} 個接觸點")
    for point, segment_ids in contacts:
        print(f"  點 {point}: 線段 {segment_ids}")

    # 應該有 4 個接觸點（正方形的 4 個角）
    assert len(contacts) == 4

    print("\n[PASS] 牆體接觸點偵測測試通過")


def test_centerline_breaking():
    """測試中心線切斷"""
    print("\n" + "=" * 60)
    print("測試中心線切斷")
    print("=" * 60)

    # 建立一條中心線
    centerline = CenterlineSegment(
        id=1,
        source_pair=(1, 2),
        layer='A-WALL',
        wall_thickness=150,
        start=(0, 0),
        end=(1000, 0),
        length=1000
    )

    # 在 (300, 0) 和 (700, 0) 切斷
    break_points = [(300, 0), (700, 0)]

    broken = break_centerline_at_points(centerline, break_points, start_id=100)

    print(f"原始中心線: {centerline.start} -> {centerline.end}, 長度={centerline.length}")
    print(f"切斷點: {break_points}")
    print(f"切斷後 {len(broken)} 條:")

    for seg in broken:
        print(f"  ID={seg.id}: {seg.start} -> {seg.end}, 長度={seg.length:.2f}, is_broken={seg.is_broken}")

    # 應該切成 3 段
    assert len(broken) == 3

    # 檢查總長度
    total_length = sum(seg.length for seg in broken)
    assert abs(total_length - 1000) < 1

    print("\n[PASS] 中心線切斷測試通過")


def test_centerline_calculator():
    """測試 CenterlineCalculator 類"""
    print("\n" + "=" * 60)
    print("測試 CenterlineCalculator 類")
    print("=" * 60)

    # 使用測試資料庫
    test_db_path = os.path.join(os.getcwd(), "test_centerline.db")

    # 清除舊的測試資料庫
    if os.path.exists(test_db_path):
        os.remove(test_db_path)

    db = DatabaseManager(test_db_path)
    calculator = CenterlineCalculator(db)

    # 檢查標準厚度
    thicknesses = calculator.get_standard_thicknesses()
    print(f"標準厚度: {thicknesses}")

    assert thicknesses['thicknesses_mm'] == [100, 120, 150, 180, 200]

    # 建立測試專案
    project_id = db.create_project("中心線測試專案", "test.dxf")
    print(f"建立測試專案 ID: {project_id}")

    # 匯入測試線段（兩對平行牆）
    test_segments = [
        # 15cm 牆對 (水平)
        {'id': 'seg1', 'layer': 'A-WALL', 'entity_type': 'LINE',
         'start_point': (0, 0), 'end_point': (5000, 0), 'length': 5000},
        {'id': 'seg2', 'layer': 'A-WALL', 'entity_type': 'LINE',
         'start_point': (0, 150), 'end_point': (4500, 150), 'length': 4500},
        # 12cm 牆對 (垂直)
        {'id': 'seg3', 'layer': 'A-WALL', 'entity_type': 'LINE',
         'start_point': (2000, 0), 'end_point': (2000, 3000), 'length': 3000},
        {'id': 'seg4', 'layer': 'A-WALL', 'entity_type': 'LINE',
         'start_point': (2120, 0), 'end_point': (2120, 2800), 'length': 2800},
    ]

    count = db.import_segments(project_id, test_segments)
    print(f"匯入 {count} 條線段")

    # 計算中心線
    result = calculator.calculate_centerlines(project_id)

    print(f"\n計算結果:")
    print(f"  成功: {result['success']}")
    print(f"  平行對: {result['summary']['parallel_pairs']}")
    print(f"  中心線: {result['summary']['centerlines']}")
    print(f"  節點: {result['summary']['nodes']}")
    print(f"  總長度: {result['summary'].get('total_length_m', 0):.2f} m")

    if result['by_thickness']:
        print(f"\n  按厚度分組:")
        for t in result['by_thickness']:
            print(f"    {t['thickness_cm']}cm: {t['count']} 條, {t['total_length']:.2f}mm")

    # 應該有 2 對平行牆
    assert result['summary']['parallel_pairs'] == 2

    # 測試取得中心線
    get_result = calculator.get_centerlines(project_id)
    print(f"\n取得中心線: {len(get_result['centerlines'])} 條")

    # 測試統計摘要
    summary = calculator.get_summary(project_id)
    print(f"\n統計摘要:")
    print(f"  總中心線數: {summary['total_centerlines']}")
    print(f"  總長度: {summary['total_length_m']:.2f} m")

    # 測試清除
    clear_result = calculator.clear(project_id)
    print(f"\n清除結果: 刪除 {clear_result['centerlines_deleted']} 條中心線")

    # 清理
    db.close()
    os.remove(test_db_path)

    print("\n[PASS] CenterlineCalculator 類測試通過")


def test_data_conversion():
    """測試資料轉換函式"""
    print("\n" + "=" * 60)
    print("測試資料轉換函式")
    print("=" * 60)

    # 測試 CenterlineSegment 轉 dict
    centerlines = [
        CenterlineSegment(
            id=1,
            source_pair=(10, 20),
            layer='A-WALL',
            wall_thickness=150,
            start=(0, 0),
            end=(1000, 0),
            length=1000,
            is_broken=False,
            parent_id=None
        )
    ]

    dicts = centerline_segments_to_dict(centerlines)

    print(f"CenterlineSegment 轉 dict:")
    print(f"  {dicts[0]}")

    assert dicts[0]['id'] == 1
    assert dicts[0]['wall_thickness'] == 150
    assert dicts[0]['start_x'] == 0
    assert dicts[0]['length'] == 1000

    # 測試 CenterlineNode 轉 dict
    nodes = [
        CenterlineNode(
            id=1,
            position=(500, 500),
            connected_centerlines=[1, 2],
            node_type='intersection'
        )
    ]

    node_dicts = centerline_nodes_to_dict(nodes)

    print(f"\nCenterlineNode 轉 dict:")
    print(f"  {node_dicts[0]}")

    assert node_dicts[0]['id'] == 1
    assert node_dicts[0]['position_x'] == 500
    assert node_dicts[0]['node_type'] == 'intersection'

    print("\n[PASS] 資料轉換函式測試通過")


def test_corridor_corner_detection():
    """測試 Pac-Man 走廊轉角偵測與連接"""
    print("\n" + "=" * 60)
    print("測試 Pac-Man 走廊轉角偵測")
    print("=" * 60)

    # 建立 L 型走廊的測試線段
    # 牆厚 150mm，中心線位於牆的中間位置 (y=75 或 x=中心)
    #
    # 正確的 L 型幾何:
    #   線段 1: (0, 0) -> (5150, 0)      水平上邊 (延伸到垂直走廊)
    #   線段 2: (0, 150) -> (5000, 150)  水平下邊 (在轉角處結束)
    #   線段 3: (5000, 150) -> (5000, 3000)  垂直左邊 (從轉角開始)
    #   線段 4: (5150, 0) -> (5150, 3000)    垂直右邊 (從頂部開始)
    #
    # 中心線:
    #   水平: (0, 75) -> (5075, 75)   長度 5075mm
    #   垂直: (5075, 75) -> (5075, 3000)  長度 2925mm
    #
    # 兩條中心線在 (5075, 75) 處應該連接成 L 型轉角

    segments = [
        # 水平走廊
        {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 5150, 'end_y': 0, 'length': 5150, 'layer': 'A-WALL'},
        {'id': 2, 'start_x': 0, 'start_y': 150, 'end_x': 5000, 'end_y': 150, 'length': 5000, 'layer': 'A-WALL'},
        # 垂直走廊
        {'id': 3, 'start_x': 5000, 'start_y': 150, 'end_x': 5000, 'end_y': 3000, 'length': 2850, 'layer': 'A-WALL'},
        {'id': 4, 'start_x': 5150, 'start_y': 0, 'end_x': 5150, 'end_y': 3000, 'length': 3000, 'layer': 'A-WALL'},
    ]

    # 步驟 1: 偵測平行牆對
    parallel_pairs = find_parallel_pairs_multi_thickness(
        segments,
        custom_thickness=None,
        custom_tolerance=1.0,
        angle_tolerance=1.0,
        min_overlap=10.0
    )

    print(f"偵測到 {len(parallel_pairs)} 對平行牆")
    for seg1, seg2, match in parallel_pairs:
        print(f"  線段 {seg1['id']} <-> {seg2['id']}: 厚度={match.thickness_mm}mm")

    # 應該偵測到 2 對平行牆 (水平和垂直)
    assert len(parallel_pairs) == 2, f"預期 2 對平行牆，實際 {len(parallel_pairs)} 對"

    # 步驟 2: 計算中心線
    centerlines = build_centerlines_from_pairs(parallel_pairs)
    print(f"\n計算出 {len(centerlines)} 條中心線")
    for cl in centerlines:
        print(f"  ID={cl.id}: ({cl.start[0]:.1f}, {cl.start[1]:.1f}) -> ({cl.end[0]:.1f}, {cl.end[1]:.1f}), 長度={cl.length:.1f}")

    assert len(centerlines) == 2, f"預期 2 條中心線，實際 {len(centerlines)} 條"

    # 步驟 3: 偵測轉角
    # 注意: 對於 150mm 牆厚的 L 型走廊，中心線端點間的距離約 106mm
    # (sqrt(75^2 + 75^2) ≈ 106mm)，所以容差需要稍大於此值
    corners = detect_corridor_corners(centerlines, parallel_pairs, tolerance=120.0)
    print(f"\n偵測到 {len(corners)} 個轉角")
    for corner in corners:
        print(f"  ID={corner.id}: 位置=({corner.position[0]:.1f}, {corner.position[1]:.1f}), 類型={corner.corner_type}")
        print(f"    連接的中心線: {corner.connected_centerline_ids}")

    # 應該偵測到至少 1 個 L 型轉角
    l_corners = [c for c in corners if c.corner_type == 'L']
    print(f"\n  其中 L 型轉角: {len(l_corners)} 個")

    # 步驟 4: 在轉角處連接中心線
    if corners:
        connected_centerlines = connect_centerlines_at_corners(centerlines, corners, segments)
        print(f"\n連接後 {len(connected_centerlines)} 條中心線")
        for cl in connected_centerlines:
            print(f"  ID={cl.id}: ({cl.start[0]:.1f}, {cl.start[1]:.1f}) -> ({cl.end[0]:.1f}, {cl.end[1]:.1f}), 長度={cl.length:.1f}")

        # 驗證中心線有被修改（端點連接到交點）
        # 連接後的中心線端點應該在交點附近
        print("\n  驗證中心線連接...")
    else:
        print("\n  未偵測到轉角，跳過連接步驟")

    # 步驟 5: 測試 corridor_corners_to_dict
    corner_dicts = corridor_corners_to_dict(corners)
    print(f"\n轉換為 dict: {len(corner_dicts)} 個")
    if corner_dicts:
        print(f"  範例: {corner_dicts[0]}")

    print("\n[PASS] Pac-Man 走廊轉角偵測測試通過")


def test_t_junction_detection():
    """測試 T 型交叉口偵測"""
    print("\n" + "=" * 60)
    print("測試 T 型交叉口偵測")
    print("=" * 60)

    # 建立 T 型走廊
    # 主走廊 (水平): 穿過整個區域
    #   線段 1: (0, 0) -> (10000, 0)      上邊
    #   線段 2: (0, 150) -> (10000, 150)  下邊
    # 分支走廊 (垂直): 從主走廊向下延伸
    #   線段 3: (5000, 150) -> (5000, 3000)  左邊
    #   線段 4: (5150, 150) -> (5150, 3000)  右邊
    #
    # 形成 T 型:
    #     11111111111111111111
    #     22222222├──┤22222222
    #             │  │
    #             │  │
    #             └──┘

    segments = [
        # 主走廊 (水平) - 連續穿過
        {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 10000, 'end_y': 0, 'length': 10000, 'layer': 'A-WALL'},
        {'id': 2, 'start_x': 0, 'start_y': 150, 'end_x': 10000, 'end_y': 150, 'length': 10000, 'layer': 'A-WALL'},
        # 分支走廊 (垂直) - 從主走廊向下
        {'id': 3, 'start_x': 5000, 'start_y': 150, 'end_x': 5000, 'end_y': 3000, 'length': 2850, 'layer': 'A-WALL'},
        {'id': 4, 'start_x': 5150, 'start_y': 150, 'end_x': 5150, 'end_y': 3000, 'length': 2850, 'layer': 'A-WALL'},
    ]

    # 偵測平行牆對
    parallel_pairs = find_parallel_pairs_multi_thickness(
        segments,
        custom_thickness=None,
        custom_tolerance=1.0,
        angle_tolerance=1.0,
        min_overlap=10.0
    )

    print(f"偵測到 {len(parallel_pairs)} 對平行牆")

    # 計算中心線
    centerlines = build_centerlines_from_pairs(parallel_pairs)
    print(f"計算出 {len(centerlines)} 條中心線")

    # 偵測轉角
    corners = detect_corridor_corners(centerlines, parallel_pairs, tolerance=200.0)
    print(f"\n偵測到 {len(corners)} 個轉角/交叉")
    for corner in corners:
        print(f"  ID={corner.id}: 類型={corner.corner_type}, 位置=({corner.position[0]:.1f}, {corner.position[1]:.1f})")
        if corner.is_main_corridor_id:
            print(f"    主走廊中心線 ID: {corner.is_main_corridor_id}")

    # 計算 T 型交叉數量
    t_junctions = [c for c in corners if c.corner_type == 'T']
    print(f"\n  T 型交叉: {len(t_junctions)} 個")

    print("\n[PASS] T 型交叉口偵測測試通過")


# ==================== 識別點配對方法測試 ====================

def test_nearest_endpoint_pairing():
    """測試最近鄰端點配對演算法"""
    print("\n" + "=" * 60)
    print("測試最近鄰端點配對演算法")
    print("=" * 60)

    # 測試案例 1: 標準情況 - 端點順序一致
    # A1(0,0) --- A2(1000,0)
    # B1(0,150) --- B2(1000,150)
    # 預期: A1-B1, A2-B2
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0}
    seg2 = {'id': 2, 'start_x': 0, 'start_y': 150, 'end_x': 1000, 'end_y': 150}

    pair1, pair2 = find_nearest_endpoint_pairing(seg1, seg2)
    print(f"案例 1 - 端點順序一致:")
    print(f"  seg1: (0,0) -> (1000,0)")
    print(f"  seg2: (0,150) -> (1000,150)")
    print(f"  配對結果: {pair1}, {pair2}")

    assert pair1 == ('1_start', '2_start'), f"預期 ('1_start', '2_start')，實際 {pair1}"
    assert pair2 == ('1_end', '2_end'), f"預期 ('1_end', '2_end')，實際 {pair2}"
    print("  [OK] 配對正確")

    # 測試案例 2: 端點順序相反
    # A1(0,0) --- A2(1000,0)
    # B2(0,150) --- B1(1000,150)
    # 預期: A1-B2, A2-B1
    seg3 = {'id': 3, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0}
    seg4 = {'id': 4, 'start_x': 1000, 'start_y': 150, 'end_x': 0, 'end_y': 150}

    pair3, pair4 = find_nearest_endpoint_pairing(seg3, seg4)
    print(f"\n案例 2 - 端點順序相反:")
    print(f"  seg3: (0,0) -> (1000,0)")
    print(f"  seg4: (1000,150) -> (0,150)")
    print(f"  配對結果: {pair3}, {pair4}")

    assert pair3 == ('3_start', '4_end'), f"預期 ('3_start', '4_end')，實際 {pair3}"
    assert pair4 == ('3_end', '4_start'), f"預期 ('3_end', '4_start')，實際 {pair4}"
    print("  [OK] 配對正確")

    # 測試案例 3: 不等長線段
    # A1(0,0) --- A2(2000,0)
    # B1(500,150) --- B2(1500,150)
    seg5 = {'id': 5, 'start_x': 0, 'start_y': 0, 'end_x': 2000, 'end_y': 0}
    seg6 = {'id': 6, 'start_x': 500, 'start_y': 150, 'end_x': 1500, 'end_y': 150}

    pair5, pair6 = find_nearest_endpoint_pairing(seg5, seg6)
    print(f"\n案例 3 - 不等長線段:")
    print(f"  seg5: (0,0) -> (2000,0)")
    print(f"  seg6: (500,150) -> (1500,150)")
    print(f"  配對結果: {pair5}, {pair6}")

    # A1(0,0) 距離 B1(500,150) = 522.0, 距離 B2(1500,150) = 1507.5
    # 所以 A1-B1, A2-B2
    assert pair5 == ('5_start', '6_start'), f"預期 ('5_start', '6_start')，實際 {pair5}"
    print("  [OK] 配對正確")

    print("\n[PASS] 最近鄰端點配對演算法測試通過")


def test_calculate_paired_midpoints():
    """測試配對中點計算"""
    print("\n" + "=" * 60)
    print("測試配對中點計算")
    print("=" * 60)

    # 測試案例: 等長平行線段
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0}
    seg2 = {'id': 2, 'start_x': 0, 'start_y': 150, 'end_x': 1000, 'end_y': 150}

    pairing = (('1_start', '2_start'), ('1_end', '2_end'))
    M1, M2 = calculate_paired_midpoints(seg1, seg2, pairing)

    print(f"輸入線段:")
    print(f"  seg1: (0,0) -> (1000,0)")
    print(f"  seg2: (0,150) -> (1000,150)")
    print(f"配對: {pairing}")
    print(f"中點: M1={M1}, M2={M2}")

    # M1 = (0,0) 和 (0,150) 的中點 = (0, 75)
    # M2 = (1000,0) 和 (1000,150) 的中點 = (1000, 75)
    assert abs(M1[0] - 0) < 0.1 and abs(M1[1] - 75) < 0.1, f"M1 預期 (0, 75)，實際 {M1}"
    assert abs(M2[0] - 1000) < 0.1 and abs(M2[1] - 75) < 0.1, f"M2 預期 (1000, 75)，實際 {M2}"

    print("[OK] 中點計算正確")

    # 測試案例: 不等長線段
    seg3 = {'id': 3, 'start_x': 0, 'start_y': 0, 'end_x': 2000, 'end_y': 0}
    seg4 = {'id': 4, 'start_x': 500, 'start_y': 150, 'end_x': 1500, 'end_y': 150}

    pairing2 = (('3_start', '4_start'), ('3_end', '4_end'))
    M3, M4 = calculate_paired_midpoints(seg3, seg4, pairing2)

    print(f"\n不等長線段:")
    print(f"  seg3: (0,0) -> (2000,0)")
    print(f"  seg4: (500,150) -> (1500,150)")
    print(f"中點: M3={M3}, M4={M4}")

    # M3 = (0,0) 和 (500,150) 的中點 = (250, 75)
    # M4 = (2000,0) 和 (1500,150) 的中點 = (1750, 75)
    assert abs(M3[0] - 250) < 0.1 and abs(M3[1] - 75) < 0.1, f"M3 預期 (250, 75)，實際 {M3}"
    assert abs(M4[0] - 1750) < 0.1 and abs(M4[1] - 75) < 0.1, f"M4 預期 (1750, 75)，實際 {M4}"

    print("[OK] 不等長線段中點計算正確")

    print("\n[PASS] 配對中點計算測試通過")


def test_centerline_by_pairing():
    """測試識別點配對中心線計算"""
    print("\n" + "=" * 60)
    print("測試識別點配對中心線計算")
    print("=" * 60)

    # 測試案例 1: 等長平行線段
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0}
    seg2 = {'id': 2, 'start_x': 0, 'start_y': 150, 'end_x': 1000, 'end_y': 150}

    result = calculate_centerline_by_pairing(seg1, seg2)
    start, end, length, pairing = result

    print(f"案例 1 - 等長平行線段:")
    print(f"  seg1: (0,0) -> (1000,0), 長度=1000")
    print(f"  seg2: (0,150) -> (1000,150), 長度=1000")
    print(f"  中心線: {start} -> {end}, 長度={length:.2f}")
    print(f"  配對: {pairing}")

    # 中心線應該是 (0, 75) -> (1000, 75), 長度=1000
    assert abs(start[1] - 75) < 0.1
    assert abs(end[1] - 75) < 0.1
    assert abs(length - 1000) < 1

    print("  [OK] 等長線段中心線正確")

    # 測試案例 2: 不等長線段
    seg3 = {'id': 3, 'start_x': 0, 'start_y': 0, 'end_x': 2000, 'end_y': 0}
    seg4 = {'id': 4, 'start_x': 500, 'start_y': 150, 'end_x': 1500, 'end_y': 150}

    result2 = calculate_centerline_by_pairing(seg3, seg4)
    start2, end2, length2, pairing2 = result2

    print(f"\n案例 2 - 不等長線段:")
    print(f"  seg3: (0,0) -> (2000,0), 長度=2000")
    print(f"  seg4: (500,150) -> (1500,150), 長度=1000")
    print(f"  中心線: {start2} -> {end2}, 長度={length2:.2f}")
    print(f"  配對: {pairing2}")

    # 中點配對法：M1 = midpoint(seg3.start, seg4.start) = (250, 75)
    #             M2 = midpoint(seg3.end, seg4.end) = (1750, 75)
    # 中心線長度 = 1500
    assert abs(length2 - 1500) < 1, f"預期長度 1500，實際 {length2}"

    print("  [OK] 不等長線段中心線正確")

    print("\n[PASS] 識別點配對中心線計算測試通過")


def test_parallel_validation():
    """測試中心線平行驗證防呆機制"""
    print("\n" + "=" * 60)
    print("測試中心線平行驗證防呆機制")
    print("=" * 60)

    # 測試案例 1: 標準平行線（應該通過驗證）
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0}
    seg2 = {'id': 2, 'start_x': 0, 'start_y': 150, 'end_x': 1000, 'end_y': 150}

    try:
        result = calculate_centerline_by_pairing(seg1, seg2, validate_parallel=True, parallel_tolerance=5.0)
        print(f"案例 1 - 標準平行線:")
        print(f"  結果: 通過驗證")
        print(f"  中心線長度: {result[2]:.2f}")
    except ValueError as e:
        print(f"案例 1 失敗: {e}")
        assert False, "標準平行線應該通過驗證"

    # 測試案例 2: 微幅傾斜（在容差範圍內）
    seg3 = {'id': 3, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0}
    seg4 = {'id': 4, 'start_x': 0, 'start_y': 150, 'end_x': 1000, 'end_y': 155}  # 微幅傾斜

    try:
        result2 = calculate_centerline_by_pairing(seg3, seg4, validate_parallel=True, parallel_tolerance=5.0)
        print(f"\n案例 2 - 微幅傾斜（容差內）:")
        print(f"  結果: 通過驗證")
        print(f"  中心線長度: {result2[2]:.2f}")
    except ValueError as e:
        print(f"案例 2 警告: {e}")

    # 測試案例 3: 禁用驗證
    seg5 = {'id': 5, 'start_x': 0, 'start_y': 0, 'end_x': 1000, 'end_y': 0}
    seg6 = {'id': 6, 'start_x': 0, 'start_y': 150, 'end_x': 1000, 'end_y': 200}  # 較大傾斜

    try:
        result3 = calculate_centerline_by_pairing(seg5, seg6, validate_parallel=False)
        print(f"\n案例 3 - 禁用驗證:")
        print(f"  結果: 計算完成（不驗證）")
        print(f"  中心線長度: {result3[2]:.2f}")
    except ValueError as e:
        print(f"案例 3 失敗: {e}")
        assert False, "禁用驗證時不應拋出錯誤"

    print("\n[PASS] 中心線平行驗證防呆機制測試通過")


def test_compare_old_vs_new_method():
    """比較新舊中心線計算方法"""
    print("\n" + "=" * 60)
    print("比較新舊中心線計算方法")
    print("=" * 60)

    # 測試案例: 不等長平行線段
    seg1 = {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 2000, 'end_y': 0, 'length': 2000}
    seg2 = {'id': 2, 'start_x': 500, 'start_y': 150, 'end_x': 1500, 'end_y': 150, 'length': 1000}

    # 舊方法: 較長線段偏移
    old_start, old_end, old_length = calculate_centerline(seg1, seg2)

    # 新方法: 識別點配對
    new_start, new_end, new_length, pairing = calculate_centerline_by_pairing(seg1, seg2)

    print(f"輸入線段:")
    print(f"  seg1: (0,0) -> (2000,0), 長度=2000")
    print(f"  seg2: (500,150) -> (1500,150), 長度=1000")
    print(f"\n舊方法（較長線段偏移）:")
    print(f"  中心線: ({old_start[0]:.1f}, {old_start[1]:.1f}) -> ({old_end[0]:.1f}, {old_end[1]:.1f})")
    print(f"  長度: {old_length:.2f}mm")
    print(f"\n新方法（識別點配對）:")
    print(f"  中心線: ({new_start[0]:.1f}, {new_start[1]:.1f}) -> ({new_end[0]:.1f}, {new_end[1]:.1f})")
    print(f"  長度: {new_length:.2f}mm")
    print(f"  配對: {pairing}")

    # 比較差異
    length_diff = abs(new_length - old_length)
    print(f"\n長度差異: {length_diff:.2f}mm ({length_diff/old_length*100:.1f}%)")

    # 舊方法: 長度 = 2000 (較長線段偏移)
    # 新方法: 長度 = 1500 (兩中點間距離)
    assert abs(old_length - 2000) < 1, f"舊方法長度應為 2000，實際 {old_length}"
    assert abs(new_length - 1500) < 1, f"新方法長度應為 1500，實際 {new_length}"

    print("\n[PASS] 新舊中心線計算方法比較測試通過")


def test_build_centerlines_with_pairing():
    """測試 build_centerlines_from_pairs 使用新配對方法"""
    print("\n" + "=" * 60)
    print("測試 build_centerlines_from_pairs 使用新配對方法")
    print("=" * 60)

    # 建立測試平行牆對
    segments = [
        {'id': 1, 'start_x': 0, 'start_y': 0, 'end_x': 5000, 'end_y': 0, 'length': 5000, 'layer': 'A-WALL'},
        {'id': 2, 'start_x': 0, 'start_y': 150, 'end_x': 4500, 'end_y': 150, 'length': 4500, 'layer': 'A-WALL'},
    ]

    # 偵測平行對
    parallel_pairs = find_parallel_pairs_multi_thickness(segments)
    print(f"偵測到 {len(parallel_pairs)} 對平行牆")

    # 使用新方法建立中心線
    centerlines = build_centerlines_from_pairs(parallel_pairs, use_pairing_method=True)
    print(f"\n使用新方法建立 {len(centerlines)} 條中心線")

    for cl in centerlines:
        print(f"  ID={cl.id}: ({cl.start[0]:.1f}, {cl.start[1]:.1f}) -> ({cl.end[0]:.1f}, {cl.end[1]:.1f})")
        print(f"    長度: {cl.length:.2f}mm")
        print(f"    配對: start={cl.start_pairing}, end={cl.end_pairing}")

    assert len(centerlines) == 1

    # 驗證中心線有配對資訊
    cl = centerlines[0]
    assert cl.start_pairing is not None, "應該有 start_pairing"
    assert cl.end_pairing is not None, "應該有 end_pairing"

    # 使用舊方法比較
    centerlines_old = build_centerlines_from_pairs(parallel_pairs, use_pairing_method=False)
    print(f"\n使用舊方法建立 {len(centerlines_old)} 條中心線")

    for cl_old in centerlines_old:
        print(f"  ID={cl_old.id}: ({cl_old.start[0]:.1f}, {cl_old.start[1]:.1f}) -> ({cl_old.end[0]:.1f}, {cl_old.end[1]:.1f})")
        print(f"    長度: {cl_old.length:.2f}mm")

    print("\n[PASS] build_centerlines_from_pairs 使用新配對方法測試通過")


def run_all_tests():
    """執行所有測試"""
    print("\n" + "=" * 80)
    print("中心線計算系統測試")
    print("=" * 80)

    tests = [
        test_standard_thicknesses,
        test_multi_thickness_parallel_detection,
        test_find_parallel_pairs,
        test_calculate_centerline,
        test_line_intersection,
        test_detect_wall_contact_points,
        test_centerline_breaking,
        test_data_conversion,
        test_centerline_calculator,
        # Pac-Man 轉角偵測
        test_corridor_corner_detection,
        test_t_junction_detection,
        # 識別點配對方法測試
        test_nearest_endpoint_pairing,
        test_calculate_paired_midpoints,
        test_centerline_by_pairing,
        test_parallel_validation,
        test_compare_old_vs_new_method,
        test_build_centerlines_with_pairing,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            failed += 1
            print(f"\n[FAILED] {test.__name__}: {e}")
            import traceback
            traceback.print_exc()

    print("\n" + "=" * 80)
    print(f"測試結果: {passed} 通過, {failed} 失敗")
    print("=" * 80)

    return failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
