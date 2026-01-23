"""
DXF 區段定位器

快速定位 DXF 檔案中各區段的位置，
用於按需載入和多進程分割。

優化版本：使用快速字串搜尋定位區段標記，
避免逐行解析整個檔案。
"""
import os
import re
from typing import Dict, Optional, Tuple, List
from dataclasses import dataclass


@dataclass
class SectionInfo:
    """區段資訊"""
    name: str              # 區段名稱 (HEADER, TABLES, BLOCKS, ENTITIES)
    start_offset: int      # 起始位元組位置
    end_offset: int        # 結束位元組位置
    start_line: int        # 起始行號（估計值）
    end_line: int          # 結束行號（估計值）
    
    @property
    def byte_size(self) -> int:
        """區段大小（位元組）"""
        return self.end_offset - self.start_offset
    
    @property
    def line_count(self) -> int:
        """區段行數（估計值）"""
        return self.end_line - self.start_line


class SectionLocator:
    """
    DXF 區段定位器（優化版）
    
    使用二進位搜尋快速定位區段，而非逐行解析。
    對於大檔案（>100MB）可節省數分鐘。
    
    使用範例:
        locator = SectionLocator("file.dxf")
        locator.scan()
        
        entities_info = locator.get_section("ENTITIES")
        print(f"ENTITIES 區段: {entities_info.start_offset} - {entities_info.end_offset}")
    """
    
    # 標準 DXF 區段順序
    SECTION_ORDER = ['HEADER', 'CLASSES', 'TABLES', 'BLOCKS', 'ENTITIES', 'OBJECTS', 'THUMBNAILIMAGE']
    
    def __init__(self, filepath: str, encoding: str = 'utf-8'):
        """
        初始化定位器
        
        Args:
            filepath: DXF 檔案路徑
            encoding: 檔案編碼
        """
        self.filepath = filepath
        self.encoding = encoding
        self.sections: Dict[str, SectionInfo] = {}
        self._scanned = False
        self._file_size = os.path.getsize(filepath) if os.path.exists(filepath) else 0
    
    def scan(self) -> Dict[str, SectionInfo]:
        """
        快速掃描檔案，定位所有區段
        
        使用二進位模式讀取，搜尋區段標記。
        
        Returns:
            區段名稱到 SectionInfo 的映射
        """
        if self._scanned:
            return self.sections
        
        self.sections = {}
        
        # 讀取整個檔案內容（二進位模式）
        # 對於 200MB 檔案，讀取到記憶體約需 1-2 秒
        with open(self.filepath, 'rb') as f:
            content = f.read()
        
        # 尋找所有區段
        # DXF 格式：\r\n  0\r\nSECTION\r\n  2\r\n<NAME>\r\n
        # 或：\n  0\nSECTION\n  2\n<NAME>\n
        
        # 建立搜尋模式（支援 \r\n 和 \n）
        # 組碼 0 可能有前導空格
        section_pattern = rb'(?:\r?\n)\s*0\r?\n\s*SECTION\r?\n\s*2\r?\n\s*([A-Z]+)\r?\n'
        endsec_pattern = rb'(?:\r?\n)\s*0\r?\n\s*ENDSEC\r?\n'
        
        # 找所有 SECTION 開始
        section_starts = []
        for match in re.finditer(section_pattern, content):
            section_name = match.group(1).decode('ascii', errors='ignore')
            # 區段開始位置是組碼 0 的位置
            start_pos = match.start() + 1  # 跳過開頭的換行
            section_starts.append((section_name, start_pos, match.end()))
        
        # 找所有 ENDSEC
        endsec_positions = [m.end() for m in re.finditer(endsec_pattern, content)]
        
        # 配對 SECTION 和 ENDSEC
        for i, (section_name, start_pos, content_start) in enumerate(section_starts):
            # 找到這個區段之後的第一個 ENDSEC
            end_pos = None
            for endsec_pos in endsec_positions:
                if endsec_pos > content_start:
                    end_pos = endsec_pos
                    break
            
            if end_pos is None:
                # 如果是最後一個區段，使用檔案結尾
                end_pos = len(content)
            
            # 估計行數（假設平均每行 20 位元組）
            avg_line_size = 20
            estimated_lines = (end_pos - start_pos) // avg_line_size
            
            self.sections[section_name] = SectionInfo(
                name=section_name,
                start_offset=start_pos,
                end_offset=end_pos,
                start_line=start_pos // avg_line_size,
                end_line=end_pos // avg_line_size
            )
        
        self._scanned = True
        return self.sections
    
    def scan_fast(self) -> Dict[str, SectionInfo]:
        """
        超快速掃描：只定位關鍵區段
        
        跳過不需要的區段，專注於 TABLES 和 ENTITIES。
        
        Returns:
            區段名稱到 SectionInfo 的映射
        """
        if self._scanned:
            return self.sections
        
        # 使用分塊讀取避免載入整個檔案到記憶體
        CHUNK_SIZE = 10 * 1024 * 1024  # 10MB 塊
        
        sections_found = {}
        current_section: Optional[str] = None
        current_start = 0
        
        with open(self.filepath, 'rb') as f:
            offset = 0
            prev_chunk_tail = b''
            
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                
                # 合併前一塊的尾部（避免跨塊的匹配失敗）
                search_chunk = prev_chunk_tail + chunk
                adjust_offset = len(prev_chunk_tail)
                
                # 搜尋 SECTION 開始
                for match in re.finditer(rb'\s*0[\r\n]+SECTION[\r\n]+\s*2[\r\n]+([A-Z]+)[\r\n]', search_chunk):
                    section_name = match.group(1).decode('ascii', errors='ignore')
                    section_start = offset - adjust_offset + match.start()
                    
                    # 如果有前一個區段，記錄其結束
                    if current_section:
                        # 找這個區段之前的 ENDSEC
                        endsec_match = re.search(
                            rb'\s*0[\r\n]+ENDSEC[\r\n]',
                            search_chunk[:match.start()]
                        )
                        if endsec_match:
                            end_pos = offset - adjust_offset + endsec_match.end()
                            sections_found[current_section] = (current_start, end_pos)
                    
                    current_section = section_name
                    current_start = section_start
                
                # 保留尾部用於下一次迭代
                prev_chunk_tail = chunk[-1000:] if len(chunk) >= 1000 else chunk
                offset += len(chunk)
            
            # 處理最後一個區段
            if current_section and current_section not in sections_found:
                sections_found[current_section] = (current_start, offset)
        
        # 轉換為 SectionInfo
        avg_line_size = 20
        for name, (start, end) in sections_found.items():
            self.sections[name] = SectionInfo(
                name=name,
                start_offset=start,
                end_offset=end,
                start_line=start // avg_line_size,
                end_line=end // avg_line_size
            )
        
        self._scanned = True
        return self.sections
    
    def get_section(self, section_name: str) -> Optional[SectionInfo]:
        """
        取得指定區段的資訊
        
        Args:
            section_name: 區段名稱
            
        Returns:
            SectionInfo 或 None
        """
        if not self._scanned:
            self.scan()
        
        return self.sections.get(section_name.upper())
    
    def get_entities_section(self) -> Optional[SectionInfo]:
        """取得 ENTITIES 區段資訊"""
        return self.get_section('ENTITIES')
    
    def get_blocks_section(self) -> Optional[SectionInfo]:
        """取得 BLOCKS 區段資訊"""
        return self.get_section('BLOCKS')
    
    def get_tables_section(self) -> Optional[SectionInfo]:
        """取得 TABLES 區段資訊"""
        return self.get_section('TABLES')
    
    def split_entities_section(self, num_chunks: int) -> List[Tuple[int, int]]:
        """
        將 ENTITIES 區段分割為多個塊
        
        用於多進程平行處理。
        分割點會對齊到實體邊界（組碼 0）。
        
        Args:
            num_chunks: 分割數量
            
        Returns:
            [(start_offset, end_offset), ...] 列表
        """
        entities = self.get_entities_section()
        if not entities:
            return []
        
        total_size = entities.byte_size
        chunk_size = total_size // num_chunks
        
        if chunk_size < 10000:  # 如果塊太小，不分割
            return [(entities.start_offset, entities.end_offset)]
        
        chunks = []
        current_start = entities.start_offset
        
        with open(self.filepath, 'r', encoding=self.encoding, errors='replace') as f:
            for i in range(num_chunks - 1):
                # 跳到預估的分割點
                target_offset = entities.start_offset + (i + 1) * chunk_size
                f.seek(target_offset)
                
                # 跳過可能不完整的行
                f.readline()
                
                # 尋找下一個實體邊界（組碼 0）
                found_boundary = False
                while not found_boundary:
                    code_line = f.readline()
                    if not code_line:
                        break
                    
                    value_line = f.readline()
                    if not value_line:
                        break
                    
                    try:
                        code = int(code_line.strip())
                        if code == 0:
                            # 找到實體邊界
                            # 回退到組碼 0 的開始位置
                            boundary_offset = f.tell() - len(code_line) - len(value_line)
                            chunks.append((current_start, boundary_offset))
                            current_start = boundary_offset
                            found_boundary = True
                    except ValueError:
                        continue
        
        # 最後一塊
        chunks.append((current_start, entities.end_offset))
        
        return chunks
    
    def print_summary(self):
        """印出區段摘要"""
        if not self._scanned:
            self.scan()
        
        print(f"\n=== DXF 區段摘要 ===")
        print(f"檔案: {os.path.basename(self.filepath)}")
        print(f"大小: {os.path.getsize(self.filepath) / 1024 / 1024:.1f} MB")
        print()
        
        for section_name in self.SECTION_ORDER:
            info = self.sections.get(section_name)
            if info:
                size_kb = info.byte_size / 1024
                print(f"  {section_name}:")
                print(f"    位置: {info.start_offset:,} - {info.end_offset:,}")
                print(f"    大小: {size_kb:.1f} KB")
                print(f"    行數: {info.line_count:,}")
