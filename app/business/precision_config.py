"""
Precision Configuration for Wall Quantity Calculator
根據 DXF INSUNITS 設定統一的座標精度

INSUNITS 對應:
- 0: 未指定 -> 2 位小數 (預設)
- 1: 英寸 -> 2 位小數
- 2: 英尺 -> 3 位小數
- 4: 毫米 -> 1 位小數 (0.1mm = 0.01cm)
- 5: 公分 -> 2 位小數 (0.01cm)
- 6: 公尺 -> 4 位小數 (0.0001m = 0.01cm)
"""
from typing import Tuple

# INSUNITS -> 小數位數對應
PRECISION_MAP = {
    0: 2,  # 未指定 -> 2位小數
    1: 2,  # 英寸 -> 2位小數
    2: 3,  # 英尺 -> 3位小數
    4: 1,  # mm -> 1位小數 (0.1mm)
    5: 2,  # cm -> 2位小數 (0.01cm)
    6: 4,  # m -> 4位小數 (0.0001m)
}

# 預設小數位數
DEFAULT_DECIMAL_PLACES = 2


def get_decimal_places(insunits: int) -> int:
    """
    根據 INSUNITS 取得小數位數

    Args:
        insunits: DXF INSUNITS 值

    Returns:
        小數位數
    """
    return PRECISION_MAP.get(insunits, DEFAULT_DECIMAL_PLACES)


def round_value(value: float, insunits: int) -> float:
    """
    根據 INSUNITS 四捨五入數值

    Args:
        value: 要四捨五入的數值
        insunits: DXF INSUNITS 值

    Returns:
        四捨五入後的數值
    """
    return round(value, get_decimal_places(insunits))


def round_point(point: Tuple[float, float], insunits: int) -> Tuple[float, float]:
    """
    根據 INSUNITS 四捨五入座標點

    Args:
        point: (x, y) 座標點
        insunits: DXF INSUNITS 值

    Returns:
        四捨五入後的座標點
    """
    precision = get_decimal_places(insunits)
    return (round(point[0], precision), round(point[1], precision))


def round_vertices(vertices: list, insunits: int) -> list:
    """
    根據 INSUNITS 四捨五入頂點列表

    Args:
        vertices: 頂點列表 [(x1,y1), (x2,y2), ...]
        insunits: DXF INSUNITS 值

    Returns:
        四捨五入後的頂點列表
    """
    precision = get_decimal_places(insunits)
    return [(round(v[0], precision), round(v[1], precision)) for v in vertices]


def get_unit_name(insunits: int) -> str:
    """
    取得單位名稱

    Args:
        insunits: DXF INSUNITS 值

    Returns:
        單位名稱
    """
    unit_names = {
        0: "未指定",
        1: "英寸",
        2: "英尺",
        3: "英里",
        4: "毫米",
        5: "公分",
        6: "公尺",
        7: "公里",
    }
    return unit_names.get(insunits, "其他")
