"""
空間索引模組
使用 Grid 索引加速線段配對查詢，將 O(n²) 降低到 O(n × m)
其中 m 是每個格子及其鄰居中的平均線段數
"""
from typing import List, Dict, Set, Tuple
from collections import defaultdict


class GridIndex:
    """
    Grid 空間索引
    
    將空間劃分為固定大小的格子，每條線段根據其邊界框放入對應的格子。
    查詢時只檢查同一格子及相鄰格子中的線段。
    
    時間複雜度：
    - 建立索引：O(n)
    - 查詢候選配對：O(n × m)，其中 m 是格子平均線段數
    
    適用場景：
    - 平行牆配對（牆厚度有上限，如 200mm，格子大小可設為此值）
    """
    
    def __init__(self, cell_size: float = 200.0):
        """
        初始化 Grid 索引
        
        Args:
            cell_size: 格子大小（單位與座標相同，預設 200mm）
        """
        self.cell_size = cell_size
        self.grid: Dict[Tuple[int, int], List[dict]] = defaultdict(list)
        self.segments: List[dict] = []
    
    def _get_cell_key(self, x: float, y: float) -> Tuple[int, int]:
        """計算座標對應的格子 key"""
        return (int(x // self.cell_size), int(y // self.cell_size))
    
    def _get_segment_cells(self, seg: dict) -> Set[Tuple[int, int]]:
        """
        計算線段覆蓋的所有格子
        
        一條線段可能跨越多個格子，需要將它加入所有覆蓋的格子
        """
        x1, y1 = seg['start_x'], seg['start_y']
        x2, y2 = seg['end_x'], seg['end_y']
        
        # 計算邊界框
        min_x, max_x = min(x1, x2), max(x1, x2)
        min_y, max_y = min(y1, y2), max(y1, y2)
        
        # 計算覆蓋的格子範圍
        cell_x1 = int(min_x // self.cell_size)
        cell_x2 = int(max_x // self.cell_size)
        cell_y1 = int(min_y // self.cell_size)
        cell_y2 = int(max_y // self.cell_size)
        
        cells = set()
        for cx in range(cell_x1, cell_x2 + 1):
            for cy in range(cell_y1, cell_y2 + 1):
                cells.add((cx, cy))
        
        return cells
    
    def build(self, segments: List[dict]) -> None:
        """
        建立索引
        
        Args:
            segments: 線段列表，每個 dict 需包含 start_x, start_y, end_x, end_y
        """
        self.segments = segments
        self.grid.clear()
        
        for seg in segments:
            cells = self._get_segment_cells(seg)
            for cell in cells:
                self.grid[cell].append(seg)
    
    def get_nearby_segments(self, seg: dict, include_neighbors: bool = True) -> List[dict]:
        """
        取得可能與指定線段配對的候選線段
        
        Args:
            seg: 目標線段
            include_neighbors: 是否包含相鄰格子的線段
            
        Returns:
            候選線段列表（不包含自己）
        """
        cells = self._get_segment_cells(seg)
        candidates = set()
        seg_id = seg.get('id')
        
        for cell in cells:
            # 加入本格子的線段
            for s in self.grid[cell]:
                if s.get('id') != seg_id:
                    candidates.add(s.get('id'))
            
            # 加入相鄰格子的線段
            if include_neighbors:
                cx, cy = cell
                for dx in [-1, 0, 1]:
                    for dy in [-1, 0, 1]:
                        if dx == 0 and dy == 0:
                            continue
                        neighbor = (cx + dx, cy + dy)
                        for s in self.grid.get(neighbor, []):
                            if s.get('id') != seg_id:
                                candidates.add(s.get('id'))
        
        # 將 id 轉換回線段
        id_to_seg = {s.get('id'): s for s in self.segments}
        return [id_to_seg[cid] for cid in candidates if cid in id_to_seg]
    
    def get_candidate_pairs(self) -> List[Tuple[dict, dict]]:
        """
        取得所有可能配對的線段對
        
        使用空間索引過濾，只返回「可能」配對的線段對。
        每對線段只返回一次（避免 A-B 和 B-A 重複）。
        
        Returns:
            候選配對列表，每個元素為 (seg1, seg2)
        """
        pairs = set()
        
        for seg in self.segments:
            seg_id = seg.get('id')
            candidates = self.get_nearby_segments(seg)
            
            for candidate in candidates:
                cand_id = candidate.get('id')
                # 確保每對只加入一次（使用較小的 id 在前）
                pair_key = (min(seg_id, cand_id), max(seg_id, cand_id))
                pairs.add(pair_key)
        
        # 將 pair_key 轉換回線段
        id_to_seg = {s.get('id'): s for s in self.segments}
        result = []
        for id1, id2 in pairs:
            if id1 in id_to_seg and id2 in id_to_seg:
                result.append((id_to_seg[id1], id_to_seg[id2]))
        
        return result
    
    def get_statistics(self) -> dict:
        """取得索引統計資訊"""
        cell_counts = [len(segs) for segs in self.grid.values()]
        return {
            'total_segments': len(self.segments),
            'total_cells': len(self.grid),
            'max_per_cell': max(cell_counts) if cell_counts else 0,
            'avg_per_cell': sum(cell_counts) / len(cell_counts) if cell_counts else 0,
            'cell_size': self.cell_size
        }


def determine_cell_size(max_wall_thickness: float = 200.0) -> float:
    """
    根據最大牆厚度決定合適的格子大小
    
    格子大小應略大於最大牆厚度，這樣平行的牆壁一定會在同一格子或相鄰格子中。
    
    Args:
        max_wall_thickness: 最大牆厚度（預設 200mm）
    
    Returns:
        建議的格子大小
    """
    # 格子大小 = 最大牆厚度 × 1.5，確保相鄰的牆壁在相鄰格子中
    return max_wall_thickness * 1.5
