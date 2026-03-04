"""
DXF 文檔快取管理器
快取已載入的 ezdxf 文檔物件，避免重複解析大型檔案
"""
import os
import time
import threading
from typing import Dict, Any, Optional
import ezdxf

class DXFDocumentCache:
    """
    DXF 文檔快取管理器
    
    快取已載入的 ezdxf 文檔物件到記憶體中，
    當同一個檔案需要多次提取不同圖層的線段時，
    可以直接使用快取的文檔物件，避免重複解析。
    
    快取策略：LRU (最近最少使用)
    """
    
    def __init__(self, max_entries: int = 3, max_age_minutes: int = 30):
        """
        初始化快取管理器
        
        Args:
            max_entries: 最大快取數量（DXF 文檔很大，建議不超過 3-5 個）
            max_age_minutes: 快取過期時間（分鐘）
        """
        self.max_entries = max_entries
        self.max_age_seconds = max_age_minutes * 60
        self._cache: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
    
    def _get_cache_key(self, filepath: str) -> str:
        """生成快取鍵值（使用檔案路徑 + 修改時間）"""
        try:
            abs_path = os.path.abspath(filepath)
            mtime = int(os.path.getmtime(filepath))
            return f"{abs_path}:{mtime}"
        except OSError:
            return filepath
    
    def get(self, filepath: str) -> Optional[Any]:
        """
        從快取取得 ezdxf 文檔物件
        
        Args:
            filepath: DXF 檔案路徑
            
        Returns:
            ezdxf.document.Drawing 或 None（如果未快取或已過期）
        """
        key = self._get_cache_key(filepath)
        
        with self._lock:
            if key not in self._cache:
                return None
            
            entry = self._cache[key]
            
            # 檢查是否過期
            age = time.time() - entry['timestamp']
            if age > self.max_age_seconds:
                print(f"[DXFDocCache] 快取已過期 ({age/60:.1f} 分鐘)，移除: {os.path.basename(filepath)}")
                del self._cache[key]
                return None
            
            # 更新訪問時間（LRU）
            entry['last_access'] = time.time()
            
            print(f"[DXFDocCache] OK - 快取命中: {os.path.basename(filepath)} (年齡: {age:.1f}秒)")
            return entry['doc']
    
    def set(self, filepath: str, doc: Any) -> None:
        """
        將 ezdxf 文檔物件存入快取
        
        Args:
            filepath: DXF 檔案路徑
            doc: ezdxf.document.Drawing 物件
        """
        key = self._get_cache_key(filepath)
        
        with self._lock:
            # 如果超過最大快取數，移除最久未訪問的
            if len(self._cache) >= self.max_entries and key not in self._cache:
                self._evict_oldest()
            
            self._cache[key] = {
                'doc': doc,
                'filepath': filepath,
                'timestamp': time.time(),
                'last_access': time.time()
            }
            
            print(f"[DXFDocCache] OK - 已快取: {os.path.basename(filepath)}")
    
    def _evict_oldest(self) -> None:
        """移除最久未訪問的快取項目"""
        if not self._cache:
            return
        
        # 找出最久未訪問的
        oldest_key = min(self._cache.keys(), 
                        key=lambda k: self._cache[k]['last_access'])
        
        filepath = self._cache[oldest_key]['filepath']
        del self._cache[oldest_key]
        print(f"[DXFDocCache] 移除舊快取: {os.path.basename(filepath)}")
    
    def clear(self) -> None:
        """清除所有快取"""
        with self._lock:
            count = len(self._cache)
            self._cache.clear()
            print(f"[DXFDocCache] 已清除 {count} 個快取")
    
    def get_stats(self) -> Dict[str, Any]:
        """取得快取統計"""
        with self._lock:
            return {
                'cached_files': len(self._cache),
                'max_entries': self.max_entries,
                'files': [os.path.basename(e['filepath']) for e in self._cache.values()]
            }


# 全域 DXF 文檔快取實例
_doc_cache = None

def get_doc_cache(max_entries: int = 3, max_age_minutes: int = 30) -> DXFDocumentCache:
    """取得全域 DXF 文檔快取實例"""
    global _doc_cache
    if _doc_cache is None:
        _doc_cache = DXFDocumentCache(max_entries, max_age_minutes)
    return _doc_cache
