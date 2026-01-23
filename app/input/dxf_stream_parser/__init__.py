"""
DXF 流式解析器模組

提供高效能的 DXF 檔案解析，透過：
1. 原生流式讀取（不依賴 ezdxf）
2. 多進程平行處理
3. 按需載入（只解析需要的區段）

使用方式:
    from app.input.dxf_stream_parser import DXFStreamParser
    
    parser = DXFStreamParser("path/to/file.dxf")
    layers = parser.get_layers()
    segments = parser.parse_entities(selected_layers, expand_inserts=True)
"""

from .stream_reader import DXFStreamReader
from .section_locator import SectionLocator
from .block_resolver import BlockResolver, BlockDefinition
from .dxf_stream_parser import DXFStreamParser, StreamParserResult
from .indexer import DXFEntityIndexer

__all__ = [
    'DXFStreamReader',
    'SectionLocator',
    'BlockResolver',
    'BlockDefinition',
    'DXFStreamParser',
    'StreamParserResult',
    'DXFEntityIndexer',
]
