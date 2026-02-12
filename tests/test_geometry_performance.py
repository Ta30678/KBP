"""
幾何運算效能基準測試
"""
import time
import random
import sys
import os
import numpy as np

# Add project root to path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

from app.business.geometry.parallel import find_parallel_groups
from app.business.geometry.intersection import find_all_intersections

def generate_random_segments(count, area_size=10000):
    """生成隨機線段"""
    random.seed(42) # Fixed seed
    segments = []
    for i in range(count):
        # 隨機起點
        x1 = random.uniform(0, area_size)
        y1 = random.uniform(0, area_size)
        
        # 隨機長度和角度
        length = random.uniform(100, 500)
        angle = random.uniform(0, 360)
        
        # 偶爾生成平行的線段 (為了讓 find_parallel_groups 有事做)
        if i > 0 and random.random() < 0.3:
            # 30% 機會與上一條平行
            prev_angle = segments[-1].get('angle', 0)
            angle = prev_angle + random.uniform(-1, 1) # 微小誤差
            
            # 靠近上一條
            x1 = segments[-1]['start_x'] + random.uniform(-50, 50)
            y1 = segments[-1]['start_y'] + random.uniform(-50, 50)
        
        import math
        rad = math.radians(angle)
        x2 = x1 + length * math.cos(rad)
        y2 = y1 + length * math.sin(rad)
        
        segments.append({
            'id': i,
            'start_x': x1,
            'start_y': y1,
            'end_x': x2,
            'end_y': y2,
            'length': length,
            'layer': 'WALL',
            'angle': angle
        })
    return segments

def test_parallel_performance(count=1000):
    print(f"\n--- 測試平行群組偵測 (N={count}) ---")
    segments = generate_random_segments(count)
    
    start = time.time()
    groups = find_parallel_groups(
        segments, 
        wall_thickness=200, 
        thickness_multiplier=2.0
    )
    elapsed = time.time() - start
    
    print(f"耗時: {elapsed:.4f} 秒")
    print(f"找到群組數: {len(groups)}")
    return elapsed

def test_intersection_performance(count=500):
    print(f"\n--- 測試交點計算 (N={count}) ---")
    segments = generate_random_segments(count)
    
    start = time.time()
    intersections = find_all_intersections(segments)
    elapsed = time.time() - start
    
    print(f"耗時: {elapsed:.4f} 秒")
    print(f"找到有交點的線段數: {len(intersections)}")
    return elapsed

if __name__ == "__main__":
    print("開始基礎效能測試...")
    
    # 預熱 (JIT if any, or cache loading)
    generate_random_segments(10)
    
    # 執行測試
    t_parallel = test_parallel_performance(1000)
    t_intersect = test_intersection_performance(500) # 交點計算是 O(N^2) 且較慢，數量減少
    
    print("\n總結:")
    print(f"平行偵測 (1000 lines): {t_parallel:.4f}s")
    print(f"交點計算 (500 lines):  {t_intersect:.4f}s")
