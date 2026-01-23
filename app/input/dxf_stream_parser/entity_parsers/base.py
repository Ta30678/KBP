"""
實體解析器基礎類別

定義所有實體解析器的共同介面和資料結構。
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Any, Optional
import math


@dataclass
class ParsedEntity:
    """
    解析後的實體資料
    
    與現有 WallSegment 格式兼容，可直接用於渲染和計算。
    """
    # 基本屬性
    entity_type: str           # 實體類型 (LINE, LWPOLYLINE, ARC, etc.)
    layer: str                 # 圖層名稱
    
    # 幾何資料 - 用頂點列表表示（適用所有類型）
    vertices: List[Tuple[float, float]] = field(default_factory=list)
    
    # 可選屬性
    is_closed: bool = False    # 是否封閉（用於多段線）
    handle: str = ""           # DXF 實體 Handle
    color: int = 256           # 顏色 (256 = ByLayer)
    
    # 原始參數（用於精確重建或進一步計算）
    raw_params: Dict[str, Any] = field(default_factory=dict)
    
    @property
    def start_point(self) -> Optional[Tuple[float, float]]:
        """起點"""
        return self.vertices[0] if self.vertices else None
    
    @property
    def end_point(self) -> Optional[Tuple[float, float]]:
        """終點"""
        return self.vertices[-1] if self.vertices else None
    
    @property
    def length(self) -> float:
        """計算總長度"""
        if len(self.vertices) < 2:
            return 0.0
        
        total = 0.0
        for i in range(len(self.vertices) - 1):
            dx = self.vertices[i+1][0] - self.vertices[i][0]
            dy = self.vertices[i+1][1] - self.vertices[i][1]
            total += math.sqrt(dx*dx + dy*dy)
        
        return total
    
    def to_segments(self) -> List[Tuple[Tuple[float, float], Tuple[float, float]]]:
        """
        將頂點轉換為線段列表
        
        Returns:
            [(start, end), ...] 線段列表
        """
        segments = []
        for i in range(len(self.vertices) - 1):
            segments.append((self.vertices[i], self.vertices[i+1]))
        return segments
    
    def to_wall_segment_dict(self, segment_id: str) -> Dict[str, Any]:
        """
        轉換為 WallSegment 兼容的字典格式
        
        Args:
            segment_id: 線段 ID
            
        Returns:
            與 WallSegment.to_dict() 相同格式的字典
        """
        return {
            "id": segment_id,
            "layer": self.layer,
            "entity_type": self.entity_type,
            "start_point": self.start_point,
            "end_point": self.end_point,
            "length": self.length,
            "vertices": self.vertices if len(self.vertices) > 2 else None,
        }


class EntityParser(ABC):
    """
    實體解析器抽象基礎類別
    
    每種 DXF 實體類型（LINE, ARC, LWPOLYLINE 等）都需要
    繼承此類別並實作 parse() 方法。
    """
    
    # 子類別需要覆寫此屬性
    ENTITY_TYPE: str = ""
    
    # DXF 組碼定義
    # 通用組碼
    CODE_ENTITY_TYPE = 0      # 實體類型
    CODE_HANDLE = 5           # Handle
    CODE_LAYER = 8            # 圖層名稱
    CODE_COLOR = 62           # 顏色
    
    # 座標組碼
    CODE_X = 10               # X 座標
    CODE_Y = 20               # Y 座標
    CODE_Z = 30               # Z 座標
    CODE_X2 = 11              # 第二個 X 座標
    CODE_Y2 = 21              # 第二個 Y 座標
    CODE_Z2 = 31              # 第二個 Z 座標
    
    def __init__(self):
        """初始化解析器"""
        pass
    
    @abstractmethod
    def parse(self, pairs: List[Tuple[int, str]]) -> Optional[ParsedEntity]:
        """
        解析組碼-值對列表，產生 ParsedEntity
        
        Args:
            pairs: [(code, value), ...] 組碼-值對列表
                   這些是從組碼 0 (實體類型) 到下一個組碼 0 之間的所有配對
        
        Returns:
            ParsedEntity 或 None（解析失敗時）
        """
        pass
    
    @staticmethod
    def flatten_arc(
        center: Tuple[float, float],
        radius: float,
        start_angle: float,
        end_angle: float,
        segments: int = 32
    ) -> List[Tuple[float, float]]:
        """
        將弧線離散化為頂點列表
        
        Args:
            center: 圓心 (x, y)
            radius: 半徑
            start_angle: 起始角度（度）
            end_angle: 結束角度（度）
            segments: 分段數
            
        Returns:
            頂點座標列表
        """
        # 轉換為弧度
        start_rad = math.radians(start_angle)
        end_rad = math.radians(end_angle)
        
        # 處理跨越 0 度的情況
        if end_rad < start_rad:
            end_rad += 2 * math.pi
        
        # 計算角度步進
        angle_span = end_rad - start_rad
        step = angle_span / segments
        
        vertices = []
        for i in range(segments + 1):
            angle = start_rad + i * step
            x = center[0] + radius * math.cos(angle)
            y = center[1] + radius * math.sin(angle)
            vertices.append((x, y))
        
        return vertices
    
    @staticmethod
    def flatten_circle(
        center: Tuple[float, float],
        radius: float,
        segments: int = 64
    ) -> List[Tuple[float, float]]:
        """
        將圓形離散化為頂點列表
        
        Args:
            center: 圓心 (x, y)
            radius: 半徑
            segments: 分段數
            
        Returns:
            頂點座標列表（首尾相連）
        """
        vertices = []
        for i in range(segments + 1):
            angle = 2 * math.pi * i / segments
            x = center[0] + radius * math.cos(angle)
            y = center[1] + radius * math.sin(angle)
            vertices.append((x, y))
        
        return vertices
    
    @staticmethod
    def bulge_to_arc(
        start: Tuple[float, float],
        end: Tuple[float, float],
        bulge: float,
        segments: int = 8
    ) -> List[Tuple[float, float]]:
        """
        將 bulge 值轉換為弧線頂點
        
        Bulge = tan(θ/4)，其中 θ 是弧線所對應的圓心角
        正值 = 逆時針弧，負值 = 順時針弧
        
        Args:
            start: 起點
            end: 終點
            bulge: Bulge 值
            segments: 弧線分段數
            
        Returns:
            弧線上的頂點列表（不包含起點，包含終點）
        """
        if abs(bulge) < 1e-10:
            # bulge 太小，視為直線
            return [end]
        
        # 計算弦長
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        chord_length = math.sqrt(dx*dx + dy*dy)
        
        if chord_length < 1e-10:
            return [end]
        
        # 計算弧線參數
        # θ = 4 * arctan(bulge)
        theta = 4 * math.atan(abs(bulge))
        
        # 半徑
        radius = chord_length / (2 * math.sin(theta / 2))
        
        # 弦的中點
        mid_x = (start[0] + end[0]) / 2
        mid_y = (start[1] + end[1]) / 2
        
        # 弦的法向量（單位向量）
        nx = -dy / chord_length
        ny = dx / chord_length
        
        # 圓心到弦中點的距離
        d = radius * math.cos(theta / 2)
        
        # 根據 bulge 符號決定圓心位置
        if bulge > 0:
            center_x = mid_x + d * nx
            center_y = mid_y + d * ny
        else:
            center_x = mid_x - d * nx
            center_y = mid_y - d * ny
        
        # 計算起點和終點相對於圓心的角度
        start_angle = math.atan2(start[1] - center_y, start[0] - center_x)
        end_angle = math.atan2(end[1] - center_y, end[0] - center_x)
        
        # 根據 bulge 符號調整角度範圍
        if bulge > 0:
            # 逆時針
            if end_angle < start_angle:
                end_angle += 2 * math.pi
        else:
            # 順時針
            if end_angle > start_angle:
                end_angle -= 2 * math.pi
        
        # 生成弧線頂點（不包含起點）
        vertices = []
        for i in range(1, segments + 1):
            t = i / segments
            angle = start_angle + t * (end_angle - start_angle)
            x = center_x + radius * math.cos(angle)
            y = center_y + radius * math.sin(angle)
            vertices.append((x, y))
        
        return vertices
