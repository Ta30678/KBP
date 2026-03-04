"""
DXF 解析快取管理器
提供檔案 hash 快取機制,加速重複載入
"""
import os
import hashlib
import pickle
import time
from typing import Any, Optional, Callable, Dict

class DXFCache:
    """DXF 解析結果快取管理器"""

    def __init__(self, cache_dir='cache', max_size_mb=1000, ttl_hours=168):
        """
        初始化快取管理器

        Args:
            cache_dir: 快取目錄路徑
            max_size_mb: 最大快取大小 (MB)
            ttl_hours: 快取有效期 (小時), 預設 7 天
        """
        self.cache_dir = cache_dir
        self.max_size_mb = max_size_mb
        self.ttl_seconds = ttl_hours * 3600

        # 確保快取目錄存在
        os.makedirs(cache_dir, exist_ok=True)

    def get_cache_key(self, filepath: str) -> str:
        """
        生成快取鍵值
        使用檔案大小 + 修改時間 + 前 1MB 的 hash

        Args:
            filepath: DXF 檔案路徑

        Returns:
            str: 快取鍵值 (hex)
        """
        try:
            stat = os.stat(filepath)
            size = stat.st_size
            mtime = int(stat.st_mtime)

            # 讀取檔案前 1MB 計算 hash (避免大檔案全讀)
            with open(filepath, 'rb') as f:
                sample = f.read(1024 * 1024)  # 1MB
                file_hash = hashlib.md5(sample).hexdigest()[:16]

            # 組合鍵值: size_mtime_hash
            cache_key = f"{size}_{mtime}_{file_hash}"
            return cache_key
        except Exception as e:
            print(f"[DXFCache] 生成快取鍵值失敗: {e}")
            return None

    def get_cache_path(self, cache_key: str, cache_type: str = "layers") -> str:
        """
        取得快取檔案路徑

        Args:
            cache_key: 快取鍵值
            cache_type: 快取類型 ('layers', 'entities', 'header')

        Returns:
            str: 快取檔案路徑
        """
        return os.path.join(self.cache_dir, f"{cache_key}_{cache_type}.pkl")

    def get(self, cache_key: str, cache_type: str = "layers") -> Optional[Any]:
        """
        從快取取得資料

        Args:
            cache_key: 快取鍵值
            cache_type: 快取類型

        Returns:
            Any: 快取的資料, 若不存在或過期則返回 None
        """
        if not cache_key:
            return None

        cache_path = self.get_cache_path(cache_key, cache_type)

        if not os.path.exists(cache_path):
            return None

        try:
            # 檢查是否過期
            cache_age = time.time() - os.path.getmtime(cache_path)
            if cache_age > self.ttl_seconds:
                print(f"[DXFCache] 快取已過期 ({cache_age / 3600:.1f}小時), 刪除: {cache_type}")
                os.remove(cache_path)
                return None

            # 載入快取
            with open(cache_path, 'rb') as f:
                data = pickle.load(f)

            print(f"[DXFCache] OK - 快取命中: {cache_type} (年齡: {cache_age / 3600:.1f}小時)")
            return data

        except Exception as e:
            print(f"[DXFCache] 讀取快取失敗: {e}")
            # 刪除損壞的快取
            try:
                os.remove(cache_path)
            except OSError:
                pass
            return None

    def set(self, cache_key: str, data: Any, cache_type: str = "layers") -> bool:
        """
        儲存資料到快取

        Args:
            cache_key: 快取鍵值
            data: 要快取的資料
            cache_type: 快取類型

        Returns:
            bool: 是否成功
        """
        if not cache_key:
            return False

        cache_path = self.get_cache_path(cache_key, cache_type)

        try:
            # 儲存快取
            with open(cache_path, 'wb') as f:
                pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)

            file_size = os.path.getsize(cache_path) / (1024 * 1024)  # MB
            print(f"[DXFCache] OK - 快取已儲存: {cache_type} ({file_size:.2f} MB)")

            # 檢查快取總大小
            self._cleanup_old_caches()

            return True

        except Exception as e:
            print(f"[DXFCache] 儲存快取失敗: {e}")
            return False

    def get_or_compute(
        self,
        filepath: str,
        compute_func: Callable,
        cache_type: str = "layers",
        *args,
        **kwargs
    ) -> Any:
        """
        取得快取資料, 若不存在則計算並快取

        Args:
            filepath: DXF 檔案路徑
            compute_func: 計算函數
            cache_type: 快取類型
            *args, **kwargs: 傳給計算函數的參數

        Returns:
            Any: 資料
        """
        cache_key = self.get_cache_key(filepath)

        # 嘗試從快取取得
        cached_data = self.get(cache_key, cache_type)
        if cached_data is not None:
            return cached_data

        # 快取未命中, 計算資料
        print(f"[DXFCache] MISS - 快取未命中: {cache_type}, 開始計算...")
        data = compute_func(*args, **kwargs)

        # 儲存到快取
        self.set(cache_key, data, cache_type)

        return data

    def invalidate(self, filepath: str, cache_type: Optional[str] = None):
        """
        使快取失效 (刪除)

        Args:
            filepath: DXF 檔案路徑
            cache_type: 快取類型, None 則刪除所有類型
        """
        cache_key = self.get_cache_key(filepath)
        if not cache_key:
            return

        if cache_type:
            # 刪除特定類型
            cache_path = self.get_cache_path(cache_key, cache_type)
            if os.path.exists(cache_path):
                os.remove(cache_path)
                print(f"[DXFCache] 快取已刪除: {cache_type}")
        else:
            # 刪除所有類型
            for ct in ['layers', 'entities', 'header']:
                cache_path = self.get_cache_path(cache_key, ct)
                if os.path.exists(cache_path):
                    os.remove(cache_path)
                    print(f"[DXFCache] 快取已刪除: {ct}")

    def _cleanup_old_caches(self):
        """清理超出大小限制的舊快取"""
        try:
            # 取得所有快取檔案及其修改時間
            cache_files = []
            total_size = 0

            for filename in os.listdir(self.cache_dir):
                if filename.endswith('.pkl'):
                    filepath = os.path.join(self.cache_dir, filename)
                    size = os.path.getsize(filepath)
                    mtime = os.path.getmtime(filepath)
                    cache_files.append((filepath, size, mtime))
                    total_size += size

            total_size_mb = total_size / (1024 * 1024)

            # 如果超出大小限制, 刪除最舊的
            if total_size_mb > self.max_size_mb:
                print(f"[DXFCache] 快取總大小 {total_size_mb:.1f} MB 超過限制 {self.max_size_mb} MB, 清理中...")

                # 按修改時間排序 (最舊的在前)
                cache_files.sort(key=lambda x: x[2])

                # 刪除直到低於限制
                for filepath, size, _ in cache_files:
                    if total_size_mb <= self.max_size_mb * 0.8:  # 保留 80% 空間
                        break
                    os.remove(filepath)
                    total_size_mb -= size / (1024 * 1024)
                    print(f"[DXFCache]   刪除舊快取: {os.path.basename(filepath)}")

                print(f"[DXFCache] 清理完成, 剩餘 {total_size_mb:.1f} MB")

        except Exception as e:
            print(f"[DXFCache] 清理快取失敗: {e}")

    def get_stats(self) -> Dict[str, Any]:
        """
        取得快取統計資訊

        Returns:
            dict: 統計資訊
        """
        try:
            cache_files = []
            total_size = 0

            for filename in os.listdir(self.cache_dir):
                if filename.endswith('.pkl'):
                    filepath = os.path.join(self.cache_dir, filename)
                    size = os.path.getsize(filepath)
                    cache_files.append(filepath)
                    total_size += size

            return {
                'total_files': len(cache_files),
                'total_size_mb': total_size / (1024 * 1024),
                'max_size_mb': self.max_size_mb,
                'usage_percent': (total_size / (1024 * 1024)) / self.max_size_mb * 100 if self.max_size_mb > 0 else 0
            }
        except Exception as e:
            print(f"[DXFCache] 取得統計失敗: {e}")
            return {}


# 全域快取實例
_global_cache = None

def get_cache(cache_dir='cache', max_size_mb=1000, ttl_hours=168) -> DXFCache:
    """取得全域快取實例"""
    global _global_cache
    if _global_cache is None:
        _global_cache = DXFCache(cache_dir, max_size_mb, ttl_hours)
    return _global_cache
