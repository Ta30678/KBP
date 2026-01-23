"""
DXF 流式讀取器

實作逐行讀取 DXF 檔案，解析組碼-值對。
支援多種編碼格式。
"""
import os
from typing import Iterator, Tuple, Optional, List
from dataclasses import dataclass


@dataclass
class GroupCodePair:
    """DXF 組碼-值對"""
    code: int      # 組碼 (0-1071)
    value: str     # 值（原始字串）
    line_number: int  # 在檔案中的行號（用於除錯）
    
    def value_as_int(self) -> int:
        """將值轉換為整數"""
        return int(self.value)
    
    def value_as_float(self) -> float:
        """將值轉換為浮點數"""
        return float(self.value)
    
    def value_as_str(self) -> str:
        """取得字串值"""
        return self.value


class DXFStreamReader:
    """
    DXF 流式讀取器
    
    逐行讀取 DXF 檔案，產生組碼-值對。
    使用生成器模式，記憶體效率高。
    
    DXF 檔案格式：
    - 每兩行組成一對：
      - 第一行：組碼 (group code，整數)
      - 第二行：值 (value，字串)
    
    使用範例:
        reader = DXFStreamReader("file.dxf")
        for pair in reader.iter_pairs():
            print(f"Code {pair.code}: {pair.value}")
    """
    
    # 支援的編碼列表（按優先順序）
    ENCODINGS = ['utf-8', 'cp950', 'gbk', 'cp936', 'big5', 'latin-1']
    
    def __init__(self, filepath: str):
        """
        初始化讀取器
        
        Args:
            filepath: DXF 檔案路徑
        """
        self.filepath = filepath
        self._encoding: Optional[str] = None
        self._file_size: int = 0
        
        # 驗證檔案存在
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"檔案不存在: {filepath}")
        
        self._file_size = os.path.getsize(filepath)
    
    @property
    def file_size_mb(self) -> float:
        """檔案大小 (MB)"""
        return self._file_size / (1024 * 1024)
    
    @property
    def encoding(self) -> Optional[str]:
        """偵測到的檔案編碼"""
        return self._encoding
    
    def detect_encoding(self) -> str:
        """
        自動偵測檔案編碼
        
        嘗試多種編碼讀取檔案前 1000 行，
        回傳第一個成功的編碼。
        
        Returns:
            偵測到的編碼名稱
        """
        for encoding in self.ENCODINGS:
            try:
                with open(self.filepath, 'r', encoding=encoding) as f:
                    # 嘗試讀取前 1000 行
                    for i, _ in enumerate(f):
                        if i > 1000:
                            break
                self._encoding = encoding
                return encoding
            except (UnicodeDecodeError, UnicodeError):
                continue
        
        # 如果都失敗，使用 latin-1（不會失敗）
        self._encoding = 'latin-1'
        return 'latin-1'
    
    def iter_pairs(self, encoding: Optional[str] = None) -> Iterator[GroupCodePair]:
        """
        迭代產生組碼-值對
        
        Args:
            encoding: 指定編碼，None 則自動偵測
            
        Yields:
            GroupCodePair: 組碼-值對
        """
        if encoding is None:
            encoding = self._encoding or self.detect_encoding()
        
        line_number = 0
        
        with open(self.filepath, 'r', encoding=encoding, errors='replace') as f:
            while True:
                # 讀取組碼行
                code_line = f.readline()
                if not code_line:
                    break
                line_number += 1
                
                # 讀取值行
                value_line = f.readline()
                if not value_line:
                    break
                line_number += 1
                
                # 解析組碼
                try:
                    code = int(code_line.strip())
                except ValueError:
                    # 無法解析為整數，跳過
                    continue
                
                # 取得值（保留字串，不做型別轉換）
                value = value_line.strip()
                
                yield GroupCodePair(
                    code=code,
                    value=value,
                    line_number=line_number - 1  # 組碼行的行號
                )
    
    def iter_pairs_from_offset(
        self, 
        byte_offset: int, 
        encoding: Optional[str] = None
    ) -> Iterator[GroupCodePair]:
        """
        從指定位置開始迭代
        
        用於多進程分割處理時，從檔案中間開始讀取。
        
        Args:
            byte_offset: 起始位元組位置
            encoding: 指定編碼
            
        Yields:
            GroupCodePair: 組碼-值對
        """
        if encoding is None:
            encoding = self._encoding or self.detect_encoding()
        
        with open(self.filepath, 'r', encoding=encoding, errors='replace') as f:
            f.seek(byte_offset)
            
            # 如果不是從頭開始，需要跳過可能不完整的第一行
            if byte_offset > 0:
                f.readline()  # 跳過可能不完整的行
            
            line_number = 0  # 相對行號
            
            while True:
                code_line = f.readline()
                if not code_line:
                    break
                line_number += 1
                
                value_line = f.readline()
                if not value_line:
                    break
                line_number += 1
                
                try:
                    code = int(code_line.strip())
                except ValueError:
                    continue
                
                value = value_line.strip()
                
                yield GroupCodePair(
                    code=code,
                    value=value,
                    line_number=line_number - 1
                )
    
    def read_section_raw(
        self, 
        section_name: str, 
        encoding: Optional[str] = None
    ) -> List[GroupCodePair]:
        """
        讀取指定區段的所有組碼-值對
        
        Args:
            section_name: 區段名稱 (如 'HEADER', 'TABLES', 'ENTITIES', 'BLOCKS')
            encoding: 指定編碼
            
        Returns:
            該區段內的所有組碼-值對列表
        """
        if encoding is None:
            encoding = self._encoding or self.detect_encoding()
        
        pairs = []
        in_section = False
        found_section_start = False
        
        for pair in self.iter_pairs(encoding):
            # 尋找 SECTION
            if pair.code == 0 and pair.value == 'SECTION':
                found_section_start = True
                continue
            
            # 確認是目標區段
            if found_section_start and pair.code == 2:
                if pair.value.upper() == section_name.upper():
                    in_section = True
                found_section_start = False
                continue
            
            # 區段結束
            if in_section and pair.code == 0 and pair.value in ('ENDSEC', 'EOF'):
                break
            
            if in_section:
                pairs.append(pair)
        
        return pairs
