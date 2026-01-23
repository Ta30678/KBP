"""
基礎幾何類別
Vector2D 和 LineSegment 的定義
"""
import math
from typing import Tuple, Optional, Union
from dataclasses import dataclass
import numpy as np


@dataclass
class Vector2D:
    """2D 向量表示"""
    x: float
    y: float

    def length(self) -> float:
        """計算向量長度"""
        return math.sqrt(self.x * self.x + self.y * self.y)

    def normalize(self) -> 'Vector2D':
        """正規化向量（單位向量）"""
        l = self.length()
        if l < 1e-10:  # 避免除以零
            return Vector2D(0.0, 0.0)
        return Vector2D(self.x / l, self.y / l)

    def dot(self, other: 'Vector2D') -> float:
        """計算點積"""
        return self.x * other.x + self.y * other.y

    def __add__(self, other: 'Vector2D') -> 'Vector2D':
        return Vector2D(self.x + other.x, self.y + other.y)

    def __sub__(self, other: 'Vector2D') -> 'Vector2D':
        return Vector2D(self.x - other.x, self.y - other.y)

    def __mul__(self, scalar: float) -> 'Vector2D':
        return Vector2D(self.x * scalar, self.y * scalar)


@dataclass
class LineSegment:
    """線段表示"""
    start: Tuple[float, float]
    end: Tuple[float, float]

    def direction_vector(self) -> Vector2D:
        """取得方向向量"""
        return Vector2D(
            self.end[0] - self.start[0],
            self.end[1] - self.start[1]
        )

    def length(self) -> float:
        """計算線段長度"""
        return self.direction_vector().length()

    def midpoint(self) -> Tuple[float, float]:
        """計算中點"""
        return (
            (self.start[0] + self.end[0]) / 2,
            (self.start[1] + self.end[1]) / 2
        )


def are_lines_parallel(line1: LineSegment, line2: LineSegment,
                       angle_tolerance: float = 1.0) -> bool:
    """
    判斷兩條線段是否平行

    Args:
        line1, line2: 要比較的線段
        angle_tolerance: 角度容許誤差（度），預設 1°

    Returns:
        True 如果兩線平行（在容許誤差內）
    """
    v1 = line1.direction_vector().normalize()
    v2 = line2.direction_vector().normalize()

    # 處理零長度線段
    if v1.length() < 1e-10 or v2.length() < 1e-10:
        return False

    # 使用點積計算夾角的餘弦值
    dot_product = abs(v1.dot(v2))  # abs 處理反向平行

    # 將容許誤差轉換為弧度
    tolerance_rad = math.radians(angle_tolerance)

    # 平行時 cos(θ) ≈ 1（θ ≈ 0° 或 180°）
    return dot_product >= math.cos(tolerance_rad)


def perpendicular_distance(line1: LineSegment, line2: LineSegment) -> Optional[float]:
    """
    計算兩條平行線之間的垂直距離

    使用點到線距離公式：d = |AB × AP| / |AB|
    其中 AB 是 line1 的方向向量，P 是 line2 的起點

    Args:
        line1: 第一條線段（參考線）
        line2: 第二條線段

    Returns:
        垂直距離，如果計算失敗則返回 None
    """
    # 取 line2 的起點
    p = line2.start

    # line1 定義為 A→B
    a = line1.start
    b = line1.end

    # 計算 2D 叉積
    bax = b[0] - a[0]
    bay = b[1] - a[1]
    apx = a[0] - p[0]
    apy = a[1] - p[1]

    cross = abs(bax * apy - bay * apx)
    line_length = line1.length()

    if line_length < 1e-10:  # 避免除以零
        return None

    return cross / line_length


def perpendicular_distance_averaged(line1: LineSegment, line2: LineSegment) -> Optional[float]:
    """
    計算兩條平行線之間的平均垂直距離

    取 line2 兩端點到 line1 的距離平均值，更準確處理不完全平行的情況

    Args:
        line1: 第一條線段（參考線）
        line2: 第二條線段

    Returns:
        平均垂直距離
    """
    a = line1.start
    b = line1.end

    line_length = line1.length()
    if line_length < 1e-10:
        return None

    bax = b[0] - a[0]
    bay = b[1] - a[1]

    # 計算 line2 起點到 line1 的距離
    p1 = line2.start
    apx1 = a[0] - p1[0]
    apy1 = a[1] - p1[1]
    cross1 = abs(bax * apy1 - bay * apx1)
    dist1 = cross1 / line_length

    # 計算 line2 終點到 line1 的距離
    p2 = line2.end
    apx2 = a[0] - p2[0]
    apy2 = a[1] - p2[1]
    cross2 = abs(bax * apy2 - bay * apx2)
    dist2 = cross2 / line_length

    return (dist1 + dist2) / 2


def calculate_overlap_region(line1: LineSegment, line2: LineSegment) -> Optional[dict]:
    """
    計算兩條平行線的重疊區域

    將 line2 的端點投影到 line1 的方向向量上，計算重疊區間

    Args:
        line1: 第一條線段（參考線）
        line2: 第二條線段

    Returns:
        dict 包含重疊資訊，如果無重疊則返回 None
    """
    # 取得 line1 的方向向量
    v1 = line1.direction_vector()
    v1_len = v1.length()

    if v1_len < 1e-10:
        return None

    # 正規化方向
    v1_norm = Vector2D(v1.x / v1_len, v1.y / v1_len)

    def project_point(point: Tuple[float, float]) -> float:
        """將點投影到 line1 上，返回參數 t"""
        dx = point[0] - line1.start[0]
        dy = point[1] - line1.start[1]
        return dx * v1_norm.x + dy * v1_norm.y

    # 計算所有端點的參數值
    t1_start = 0.0
    t1_end = v1_len
    t2_start = project_point(line2.start)
    t2_end = project_point(line2.end)

    # 確保 t2_start < t2_end
    if t2_start > t2_end:
        t2_start, t2_end = t2_end, t2_start

    # 計算重疊區間
    overlap_start = max(t1_start, t2_start)
    overlap_end = min(t1_end, t2_end)

    if overlap_start >= overlap_end:
        return None  # 無重疊

    # 計算重疊區域的實際座標
    overlap_start_point = (
        line1.start[0] + overlap_start * v1_norm.x,
        line1.start[1] + overlap_start * v1_norm.y
    )
    overlap_end_point = (
        line1.start[0] + overlap_end * v1_norm.x,
        line1.start[1] + overlap_end * v1_norm.y
    )

    return {
        'start': overlap_start_point,
        'end': overlap_end_point,
        'length': overlap_end - overlap_start,
        't_start': overlap_start,
        't_end': overlap_end
    }


def point_distance(p1: Tuple[float, float], p2: Tuple[float, float]) -> float:
    """計算兩點之間的距離"""
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    return math.sqrt(dx * dx + dy * dy)


def endpoints_too_close(line1: LineSegment, line2: LineSegment,
                        threshold: float = 50.0) -> bool:
    """
    檢查兩條線的端點是否過於接近（可能是 T 型接頭）

    Args:
        line1, line2: 要檢查的線段
        threshold: 距離閾值（mm）

    Returns:
        True 如果任何端點對之間的距離小於閾值
    """
    endpoints1 = [line1.start, line1.end]
    endpoints2 = [line2.start, line2.end]

    for e1 in endpoints1:
        for e2 in endpoints2:
            if point_distance(e1, e2) < threshold:
                return True
    return False


def batch_calculate_lengths(vectors: np.ndarray) -> np.ndarray:
    """
    批量計算向量長度
    Args:
        vectors: (N, 2) 向量陣列
    Returns:
        (N,) 長度陣列
    """
    return np.linalg.norm(vectors, axis=1)


def batch_normalize(vectors: np.ndarray) -> np.ndarray:
    """
    批量正規化向量
    Args:
        vectors: (N, 2) 向量陣列
    Returns:
        (N, 2) 正規化向量陣列
    """
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    # 避免除以零
    norms[norms < 1e-10] = 1.0
    return vectors / norms


def batch_dot_product(v1: np.ndarray, v2: np.ndarray) -> np.ndarray:
    """
    批量計算點積
    Args:
        v1: (N, 2)
        v2: (N, 2)
    Returns:
        (N,) 點積陣列
    """
    return np.einsum('ij,ij->i', v1, v2)

