"""
DXF Parser for Wall Quantity Calculator
提取 DXF 檔案中的圖層資訊和幾何實體，計算各類型牆的長度
使用 DXF Group Codes 資料庫進行解析
"""
import ezdxf
import math
import json
from typing import Dict, List, Tuple, Any, Optional
from dataclasses import dataclass, asdict, field

# 導入座標精度配置
from app.business.precision_config import get_decimal_places, round_value, round_point, round_vertices

# 導入快取管理器
from app.input.dxf_cache import get_cache

# 導入 DXF 文檔快取
from app.input.dxf_doc_cache import get_doc_cache

# 導入 DXF 組碼資料庫
try:
    from app.input.dxf_group_codes import (
        DXF_GROUP_CODES, DXF_HEADER_VARIABLES, DXF_ENTITY_TYPES,
        get_group_code_info, get_header_variable_info, get_entity_type_info,
        get_units_conversion_factor, interpret_group_code, GroupCodeCategory
    )
    DXF_DB_AVAILABLE = True
except ImportError:
    DXF_DB_AVAILABLE = False
    print("[!] DXF Group Codes database not available")

@dataclass
class WallSegment:
    """代表一條牆線段"""
    id: str
    layer: str
    entity_type: str
    start_point: Tuple[float, float]
    end_point: Tuple[float, float]
    length: float
    vertices: List[Tuple[float, float]] = None  # For polylines (deprecated, kept for compatibility)
    parent_entity_id: str = None  # 原始多線段 ID（分解後的線段才有）
    line_index: int = None  # 在原多線段中的順序（分解後的線段才有）
    
    def to_dict(self):
        return asdict(self)

class DXFParser:
    """解析 DXF 檔案並提取牆線段資訊"""
    
    def __init__(self, filepath: str):
        self.filepath = filepath
        self.doc = None
        self.layers: Dict[str, dict] = {}
        self.segments: List[WallSegment] = []
        self._segment_counter = 0
        self.dimscale = 1.0  # DXF DIMSCALE 變數（尺寸縮放比例）
        self.insunits = 0    # DXF INSUNITS 變數（插入單位）

    def _round_point(self, point: Tuple[float, float]) -> Tuple[float, float]:
        """根據 INSUNITS 四捨五入座標點"""
        return round_point(point, self.insunits)

    def _round_value(self, value: float) -> float:
        """根據 INSUNITS 四捨五入數值"""
        return round_value(value, self.insunits)

    def _round_vertices(self, vertices: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
        """根據 INSUNITS 四捨五入頂點列表"""
        return round_vertices(vertices, self.insunits)

    def load(self, use_cache: bool = True):
        """
        載入 DXF 檔案（支援多種版本和編碼）
        
        Args:
            use_cache: 是否使用文檔快取（預設 True）
                       如果快取中有該檔案，直接使用快取的 doc 物件
                       可將 187MB 檔案的載入時間從 35s 降至幾乎 0s
        """
        import os
        import time

        # 檢查檔案是否存在
        if not os.path.exists(self.filepath):
            print(f"[X] 檔案不存在: {self.filepath}")
            return False

        start_time = time.time()
        file_size_mb = os.path.getsize(self.filepath) / 1024 / 1024
        
        # 嘗試從快取取得
        if use_cache:
            doc_cache = get_doc_cache()
            cached_doc = doc_cache.get(self.filepath)
            if cached_doc is not None:
                self.doc = cached_doc
                # 從快取的文檔讀取標頭資訊
                self._read_header_info()
                elapsed = time.time() - start_time
                print(f"[OK] 從快取載入 DXF: {os.path.basename(self.filepath)} ({file_size_mb:.1f}MB, {elapsed:.2f}秒)")
                return True

        # 嘗試多種方式讀取
        attempts = [
            ("預設讀取", lambda: ezdxf.readfile(self.filepath)),
            ("指定 UTF-8 編碼", lambda: ezdxf.readfile(self.filepath, encoding='utf-8')),
            ("指定 CP950 編碼 (繁中)", lambda: ezdxf.readfile(self.filepath, encoding='cp950')),
            ("指定 GBK 編碼 (簡中)", lambda: ezdxf.readfile(self.filepath, encoding='gbk')),
            ("自動修復模式", lambda: ezdxf.recover.readfile(self.filepath)),
        ]

        for method_name, read_func in attempts:
            try:
                print(f">> 嘗試 {method_name}...")
                self.doc = read_func()
                
                elapsed = time.time() - start_time
                print(f"[OK] 成功載入 DXF 檔案: {os.path.basename(self.filepath)}")
                print(f"     大小: {file_size_mb:.1f} MB, 耗時: {elapsed:.2f} 秒")
                print(f"     DXF 版本: {self.doc.dxfversion}")
                print(f"     使用方法: {method_name}")

                # 讀取 DXF 標頭變數
                self._read_header_info()

                # 將載入的文檔存入快取
                if use_cache:
                    doc_cache = get_doc_cache()
                    doc_cache.set(self.filepath, self.doc)

                return True

            except IOError as e:
                if method_name == attempts[-1][0]:  # 最後一次嘗試
                    print(f"[X] 無法讀取檔案: {e}")
                continue

            except ezdxf.DXFStructureError as e:
                if method_name == attempts[-1][0]:
                    print(f"[X] DXF 檔案結構錯誤: {e}")
                continue

            except UnicodeDecodeError as e:
                if method_name == attempts[-1][0]:
                    print(f"[X] 編碼錯誤: {e}")
                continue

            except Exception as e:
                if method_name == attempts[-1][0]:
                    print(f"[X] 未知錯誤: {type(e).__name__}: {e}")
                continue

        print("\n[X] 所有讀取方法都失敗")
        print("建議：")
        print("  1. 確認檔案不是 DWG 格式（需先轉換為 DXF）")
        print("  2. 使用 ODA File Converter 重新轉換，選擇較舊的 DXF 版本（如 2018 ASCII DXF）")
        print("  3. 在 AutoCAD 中開啟後另存為 DXF，選擇 'AutoCAD 2018 DXF' 格式")
        return False

    def _read_header_info(self):
        """讀取 DXF 標頭變數"""
        # 讀取 DIMSCALE
        try:
            self.dimscale = self.doc.header.get('$DIMSCALE', 1.0)
            print(f"     DIMSCALE: {self.dimscale}")
        except:
            self.dimscale = 1.0
            print("     DIMSCALE: 1.0 (預設)")

        # 讀取 INSUNITS
        try:
            self.insunits = self.doc.header.get('$INSUNITS', 0)
            units_map = {
                0: "未指定", 1: "英寸", 2: "英尺", 3: "英里",
                4: "毫米", 5: "公分", 6: "公尺", 7: "公里"
            }
            print(f"     INSUNITS: {self.insunits} ({units_map.get(self.insunits, '其他')})")
        except:
            self.insunits = 0
            print("     INSUNITS: 0 (未指定)")

    def load_lightweight(self) -> bool:
        """
        輕量級載入：只解析 HEADER 和 TABLES 區段，跳過 ENTITIES
        
        適用場景：只需要圖層列表時使用，不載入幾何資料
        效能提升：90MB 檔案從 >60s 降至 ~5s
        
        Returns:
            bool: 是否成功載入
        """
        import os
        import time

        if not os.path.exists(self.filepath):
            print(f"[X] 檔案不存在: {self.filepath}")
            return False

        file_size_mb = os.path.getsize(self.filepath) / 1024 / 1024
        print(f"\n>> 使用輕量級模式載入 DXF ({file_size_mb:.1f} MB)")
        start_time = time.time()

        # 多編碼嘗試
        encodings = ['utf-8', 'cp950', 'gbk', 'latin-1']

        for encoding in encodings:
            try:
                print(f"  嘗試編碼: {encoding}")
                with open(self.filepath, 'r', encoding=encoding, errors='ignore') as f:
                    # 解析 HEADER 區段（提取 DIMSCALE, INSUNITS 等）
                    self._parse_header_stream(f)
                    
                    # 解析 TABLES 區段（提取圖層資訊）
                    # 注意：需要重新開啟檔案因為 header 解析可能跳過了 TABLES
                
                # 重新開啟解析 TABLES
                with open(self.filepath, 'r', encoding=encoding, errors='ignore') as f:
                    self.layers = self._parse_tables_stream(f)

                elapsed = time.time() - start_time
                print(f"[OK] 輕量級載入完成: {elapsed:.2f} 秒")
                print(f"     找到 {len(self.layers)} 個圖層")
                print(f"     DIMSCALE: {self.dimscale}, INSUNITS: {self.insunits}")
                return True

            except Exception as e:
                print(f"  [!] 編碼 {encoding} 失敗: {e}")
                continue

        print("[X] 輕量級載入失敗，所有編碼都不適用")
        return False

    def _parse_header_stream(self, f) -> None:
        """
        串流式解析 HEADER 區段，提取關鍵變數
        只讀取到 ENDSEC 為止
        
        DXF HEADER 格式：
        $VARIABLE_NAME
        group_code (e.g., 70)
        value (e.g., 4)
        """
        in_header = False
        current_var = None
        expecting_value_for_code = None  # 追蹤等待讀取值的組碼
        
        for line in f:
            line = line.strip()
            
            # 進入 HEADER 區段
            if line == 'HEADER':
                in_header = True
                continue
            
            # 離開 HEADER 區段
            if line == 'ENDSEC' and in_header:
                break
            
            if not in_header:
                continue
            
            # 解析標頭變數名稱
            if line.startswith('$'):
                current_var = line
                expecting_value_for_code = None
                continue
            
            # 如果正在等待某個組碼的值
            if expecting_value_for_code is not None:
                if current_var == '$DIMSCALE' and expecting_value_for_code == 40:
                    try:
                        val = float(line)
                        if val > 0:
                            self.dimscale = val
                    except ValueError:
                        pass
                    current_var = None
                elif current_var == '$INSUNITS' and expecting_value_for_code == 70:
                    try:
                        val = int(line)
                        self.insunits = val
                    except ValueError:
                        pass
                    current_var = None
                expecting_value_for_code = None
                continue
            
            # 嘗試解析組碼
            try:
                code = int(line)
                # DIMSCALE 使用組碼 40，INSUNITS 使用組碼 70
                if current_var == '$DIMSCALE' and code == 40:
                    expecting_value_for_code = 40
                elif current_var == '$INSUNITS' and code == 70:
                    expecting_value_for_code = 70
            except ValueError:
                pass

    def _parse_tables_stream(self, f) -> Dict[str, dict]:
        """
        串流式解析 TABLES 區段，只提取 LAYER 表格
        在遇到 ENTITIES 區段前停止，避免載入大量幾何資料
        
        DXF 格式說明：
        - Section 結構: 0 SECTION / 2 TABLES
        - Table 結構: 0 TABLE / 2 LAYER
        - Layer 結構: 0 LAYER / 2 <name> / 62 <color> / ...
        - 組碼和值是成對出現：組碼行後面一定跟著值行
        
        Returns:
            Dict[str, dict]: 圖層資訊字典
        """
        layers = {}
        in_tables = False
        in_layer_table = False
        current_layer = {}
        
        # 使用迭代器讀取，這樣可以每次讀取組碼-值對
        lines_iter = iter(f)
        
        while True:
            try:
                # 讀取組碼行
                code_line = next(lines_iter).strip()
                try:
                    code = int(code_line)
                except ValueError:
                    # 無法解析為組碼，跳過
                    continue
                
                # 讀取值行
                value_line = next(lines_iter).strip()
                value = value_line
                
            except StopIteration:
                break
            
            # 進入 TABLES 區段: 0 SECTION 後跟 2 TABLES
            if code == 2 and value.upper() == 'TABLES':
                in_tables = True
                print(f"    [_parse_tables_stream] 進入 TABLES 區段")
                continue
            
            # 離開 TABLES 區段
            if code == 0 and value in ('ENDSEC', 'EOF'):
                if in_tables:
                    # 保存最後一個圖層
                    if current_layer.get('name'):
                        layers[current_layer['name']] = self._finalize_layer(current_layer)
                    break
                continue
            
            # 遇到 ENTITIES 區段就停止
            if code == 2 and value.upper() == 'ENTITIES':
                break
            
            if not in_tables:
                continue
            
            # 進入 LAYER 表格: 0 TABLE 後跟 2 LAYER
            if code == 2 and value == 'LAYER' and not in_layer_table:
                in_layer_table = True
                print(f"    [_parse_tables_stream] 進入 LAYER 表格")
                continue
            
            # LAYER 表格結束
            if code == 0 and value == 'ENDTAB' and in_layer_table:
                # 保存最後一個圖層
                if current_layer.get('name'):
                    layers[current_layer['name']] = self._finalize_layer(current_layer)
                in_layer_table = False
                print(f"    [_parse_tables_stream] LAYER 表格結束，共 {len(layers)} 個圖層")
                break
            
            if not in_layer_table:
                continue
            
            # 新圖層開始
            if code == 0 and value == 'LAYER':
                # 保存前一個圖層
                if current_layer.get('name'):
                    layers[current_layer['name']] = self._finalize_layer(current_layer)
                current_layer = {}
                continue
            
            # 解析圖層屬性
            if code == 2:
                # 圖層名稱
                current_layer['name'] = value
            elif code == 62:
                # 顏色 (ACI 索引)
                try:
                    current_layer['color'] = int(value)
                except ValueError:
                    current_layer['color'] = 7
            elif code == 420:
                # TrueColor (32位真彩色 RGB)
                try:
                    rgb_int = int(value)
                    # 轉換為 #RRGGBB 格式
                    r = (rgb_int >> 16) & 0xFF
                    g = (rgb_int >> 8) & 0xFF
                    b = rgb_int & 0xFF
                    current_layer['truecolor'] = f"#{r:02X}{g:02X}{b:02X}"
                except ValueError:
                    pass
            elif code == 70:
                # 旗標
                try:
                    current_layer['flags'] = int(value)
                except ValueError:
                    current_layer['flags'] = 0
            elif code == 6:
                # 線型
                current_layer['linetype'] = value
            elif code == 370:
                # 線寬
                try:
                    current_layer['lineweight'] = int(value)
                except ValueError:
                    current_layer['lineweight'] = -3
            elif code == 290:
                # 可出圖
                try:
                    current_layer['plot'] = int(value) != 0
                except ValueError:
                    current_layer['plot'] = True
        
        print(f"  [_parse_tables_stream] 從 TABLES 區段找到 {len(layers)} 個圖層")
        
        # 輸出前 5 個圖層的顏色作為驗證
        for i, (name, data) in enumerate(list(layers.items())[:5]):
            color_info = f"color={data.get('color', 'N/A')}"
            if 'truecolor' in data:
                color_info += f", truecolor={data.get('truecolor')}"
            print(f"    圖層 '{name}': {color_info}")
        
        return layers

    def _finalize_layer(self, layer_data: dict) -> dict:
        """整理圖層資料，填入預設值"""
        name = layer_data.get('name', 'Unknown')
        color = layer_data.get('color', 7)
        flags = layer_data.get('flags', 0)
        
        result = {
            "name": name,
            "color": abs(color) if color < 0 else color,
            "flags": flags,
            "linetype": layer_data.get('linetype', 'Continuous'),
            "plot": layer_data.get('plot', True),
            "lineweight": layer_data.get('lineweight', -3),
            "is_frozen": (flags & 1) != 0,
            "is_locked": (flags & 4) != 0,
            "is_off": color < 0
        }
        
        # 如果有 TrueColor，添加到結果中
        if 'truecolor' in layer_data:
            result['truecolor'] = layer_data['truecolor']
        
        return result

    def extract_layers(self, use_cache: bool = True) -> Dict[str, dict]:
        """
        快速提取圖層資訊（從 TABLES 區段的 LAYER 表格）
        支援快取機制加速重複載入

        遵循 DXF 規則化解析流程：
        1. SECTION -> TABLES
        2. TABLE -> LAYER
        3. 迴圈讀取每個 LAYER 紀錄
        4. 提取關鍵屬性（Code 2: 名稱, Code 62: 顏色, Code 70: 狀態）

        Args:
            use_cache: 是否使用快取 (預設 True)

        Returns:
            Dict[str, dict]: 圖層資訊字典
                {
                    "圖層名稱": {
                        "name": str,       # 圖層名稱 (Code 2)
                        "color": int,      # ACI 顏色索引 (Code 62)
                        "flags": int,      # 狀態旗標 (Code 70)
                        "linetype": str    # 線型名稱 (Code 6)
                    }
                }
        """
        if not self.doc:
            return {}

        # 嘗試從快取載入
        if use_cache:
            cache = get_cache()
            cached_layers = cache.get_or_compute(
                self.filepath,
                self._extract_layers_impl,
                cache_type='layers'
            )
            self.layers = cached_layers
            return self.layers

        # 不使用快取, 直接提取
        return self._extract_layers_impl()

    def _extract_layers_impl(self) -> Dict[str, dict]:
        """
        實際提取圖層的實作 (供快取機制調用)
        """
        layers = {}

        # 直接從 ezdxf 的 layers 物件提取完整屬性
        # ezdxf 已經正確解析了 TABLES -> LAYER 區段
        for layer in self.doc.layers:
            layer_name = layer.dxf.name

            # 提取圖層屬性
            try:
                # Code 62: 顏色索引
                # 正數=顏色索引值 (1-255), 負數=圖層被關閉 (Off)
                layer_color = layer.dxf.color
                if layer_color < 0:
                    layer_color = abs(layer_color)  # 取絕對值作為顏色
            except:
                layer_color = 7  # 預設白色/黑色

            try:
                # Code 70: 狀態旗標 (1=凍結, 4=鎖定, 0=正常)
                layer_flags = layer.dxf.flags
            except:
                layer_flags = 0

            try:
                # Code 6: 線型名稱
                layer_linetype = layer.dxf.linetype
            except:
                layer_linetype = "Continuous"

            try:
                # Code 290: 是否可出圖
                layer_plot = layer.dxf.plot
            except:
                layer_plot = True

            try:
                # Code 370: 線寬 (1/100mm, -3=預設)
                layer_lineweight = layer.dxf.lineweight
            except:
                layer_lineweight = -3

            layers[layer_name] = {
                "name": layer_name,
                "color": layer_color,
                "flags": layer_flags,
                "linetype": layer_linetype,
                "plot": layer_plot,
                "lineweight": layer_lineweight,
                "is_frozen": (layer_flags & 1) != 0,
                "is_locked": (layer_flags & 4) != 0,
                "is_off": layer.dxf.color < 0 if hasattr(layer.dxf, 'color') else False
            }

        print(f"\n[_extract_layers_impl] 從 TABLES->LAYER 區段找到 {len(layers)} 個圖層")

        # 印出前 5 個圖層的顏色資訊作為 debug
        for i, (name, info) in enumerate(list(layers.items())[:5]):
            print(f"  圖層 '{name}': 顏色={info['color']}, 線型={info['linetype']}")

        return layers
    
    def extract_header_info(self) -> Dict[str, Any]:
        """
        提取並解釋 DXF 標頭變數
        使用 DXF Group Codes 資料庫進行解釋
        """
        if not self.doc:
            return {}
        
        header_info = {}
        
        # 常用的標頭變數列表
        important_vars = [
            '$DIMSCALE', '$DIMLFAC', '$INSUNITS', '$LUNITS', '$LUPREC',
            '$EXTMIN', '$EXTMAX', '$LIMMIN', '$LIMMAX',
            '$CLAYER', '$CECOLOR', '$CELTYPE', '$LTSCALE',
            '$ACADVER', '$DWGCODEPAGE'
        ]
        
        for var_name in important_vars:
            try:
                value = self.doc.header.get(var_name)
                if value is not None:
                    var_info = {
                        "value": value,
                        "raw_value": str(value)
                    }
                    
                    # 使用 DXF 組碼資料庫提供詳細資訊
                    if DXF_DB_AVAILABLE:
                        db_info = get_header_variable_info(var_name)
                        if db_info:
                            var_info["description_zh"] = db_info.get("description_zh", "")
                            var_info["description_en"] = db_info.get("description_en", "")
                            var_info["type"] = db_info.get("type", "unknown")
                            
                            # 如果有值對照表，提供解釋
                            if "values" in db_info and value in db_info["values"]:
                                var_info["interpreted"] = db_info["values"][value]
                    
                    header_info[var_name] = var_info
            except Exception as e:
                print(f"  [!] 無法讀取 {var_name}: {e}")
        
        # 輸出重要資訊摘要
        print(f"\n=== DXF 標頭變數摘要 ===")
        print(f"  DIMSCALE: {header_info.get('$DIMSCALE', {}).get('value', 'N/A')}")
        print(f"  INSUNITS: {header_info.get('$INSUNITS', {}).get('value', 'N/A')}")
        if DXF_DB_AVAILABLE and '$INSUNITS' in header_info:
            insunits = header_info['$INSUNITS'].get('value', 0)
            units_info = get_header_variable_info('$INSUNITS')
            if units_info and 'values' in units_info:
                print(f"           ({units_info['values'].get(insunits, '未知')})")
        
        return header_info
    
    def get_calculated_scale(self) -> float:
        """
        計算真實的比例係數
        結合 DIMSCALE 和 INSUNITS 計算正確的測量比例
        """
        scale = self.dimscale
        if DXF_DB_AVAILABLE and self.insunits > 0:
            unit_factor = get_units_conversion_factor(self.insunits, "mm")
            if unit_factor != 1.0:
                print(f"  單位轉換係數: {unit_factor}")
        return scale

    def _generate_id(self) -> str:
        """生成唯一 ID"""
        self._segment_counter += 1
        return f"seg_{self._segment_counter:05d}"

    def _calculate_length(self, start: Tuple, end: Tuple) -> float:
        """計算兩點間距離"""
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        return math.sqrt(dx * dx + dy * dy)
    
    def _calculate_polyline_length(self, vertices: List[Tuple]) -> float:
        """計算多段線總長度"""
        total = 0.0
        for i in range(len(vertices) - 1):
            total += self._calculate_length(vertices[i], vertices[i + 1])
        return total
    
    def _transform_point(self, point: Tuple[float, float], 
                         insert: Tuple[float, float], 
                         rotation: float, 
                         x_scale: float, 
                         y_scale: float) -> Tuple[float, float]:
        """圖塊座標轉換"""
        x, y = point
        x *= x_scale
        y *= y_scale
        cos_r = math.cos(rotation)
        sin_r = math.sin(rotation)
        rx = x * cos_r - y * sin_r
        ry = x * sin_r + y * cos_r
        return (rx + insert[0], ry + insert[1])

    def _get_sagitta(self) -> float:
        """根據單位決定曲線平滑度 (Sagitta)"""
        # 預設 0.01 (適合公尺)
        if self.insunits == 4: # 毫米
            return 10.0 # 10mm
        elif self.insunits == 5: # 公分
            return 1.0 # 1cm
        elif self.insunits == 6: # 公尺
            return 0.01 # 1cm
        elif self.insunits == 1: # 英吋
            return 0.5 # 0.5 inch
        else:
            # 未指定或其他，嘗試根據 DIMSCALE 猜測
            return 0.01 * self.dimscale if self.dimscale > 0 else 0.01

    def _get_entity_vertices(self, entity) -> List[Tuple[float, float]]:
        """
        使用 ezdxf.path 統一處理實體幾何
        自動處理 OCS (Extrusion)、Polyline Bulge、Spline 等
        回傳 WCS 座標 (如果是 INSERT 內的實體，則是 Block Space 座標)
        """
        try:
            from ezdxf.path import make_path
            path = make_path(entity)
            sagitta = self._get_sagitta()
            # flattening 回傳 Vec3 生成器
            vertices = [(v.x, v.y) for v in path.flattening(sagitta)]
            return vertices
        except Exception as e:
            # Fallback specifically for simple lines if path extraction fails (unlikely)
            if entity.dxftype() == 'LINE':
                # ezdxf handles OCS for start/end property access automatically? 
                # ezdxf docs: "start and end points are 3D points in WCS" usually.
                # But make_path is safer. If it failed, we skip.
                print(f"  [!] 幾何提取失敗 ({entity.dxftype()}): {e}")
            return []

    def _get_hatch_boundary_vertices(self, hatch_entity) -> List[List[Tuple[float, float]]]:
        """
        從 HATCH 實體提取所有邊界路徑的頂點
        根據 DXF 規範，HATCH 可以有多個迴圈 (loops)，每個迴圈可以是：
        1. Polyline 邊界 (群組碼 92 的 bit 1 = 2)
        2. Edge 邊界 (由 Line/Arc/Ellipse/Spline 組成)
        
        回傳: List of loops, 每個 loop 是一個頂點列表
        """
        all_loops = []
        
        try:
            # ezdxf 提供 paths 屬性來存取邊界路徑
            for boundary_path in hatch_entity.paths:
                loop_vertices = []
                
                # 判斷路徑類型
                path_type = boundary_path.path_type_flags
                
                # Polyline 邊界 (path_type_flags bit 1 = 2)
                if hasattr(boundary_path, 'vertices') and boundary_path.vertices:
                    # PolylinePath: 有 vertices 屬性
                    # 每個 vertex 是 (x, y, bulge) 的 tuple
                    vertices_data = list(boundary_path.vertices)
                    is_closed = getattr(boundary_path, 'is_closed', True)
                    
                    if len(vertices_data) < 2:
                        continue
                    
                    # 處理頂點和凸度 (bulge)
                    for i, v in enumerate(vertices_data):
                        x, y = v[0], v[1]
                        bulge = v[2] if len(v) > 2 else 0.0
                        
                        loop_vertices.append((x, y))
                        
                        # 如果有凸度，需要計算弧線上的中間點
                        if abs(bulge) > 1e-6 and i < len(vertices_data) - 1:
                            next_v = vertices_data[i + 1]
                            arc_pts = self._bulge_to_arc_points(
                                (x, y), (next_v[0], next_v[1]), bulge
                            )
                            loop_vertices.extend(arc_pts)
                    
                    # 如果封閉，處理最後一段到起點的弧線
                    if is_closed and len(vertices_data) > 0:
                        last_v = vertices_data[-1]
                        first_v = vertices_data[0]
                        bulge = last_v[2] if len(last_v) > 2 else 0.0
                        if abs(bulge) > 1e-6:
                            arc_pts = self._bulge_to_arc_points(
                                (last_v[0], last_v[1]), (first_v[0], first_v[1]), bulge
                            )
                            loop_vertices.extend(arc_pts)
                        # 封閉路徑，加入起點作為終點
                        loop_vertices.append((first_v[0], first_v[1]))
                
                # Edge 邊界
                elif hasattr(boundary_path, 'edges') and boundary_path.edges:
                    # EdgePath: 有 edges 屬性
                    for edge in boundary_path.edges:
                        edge_type = edge.EDGE_TYPE  # 'LineEdge', 'ArcEdge', etc.
                        
                        if edge_type == 'LineEdge':
                            # 直線: 起點和終點
                            loop_vertices.append((edge.start[0], edge.start[1]))
                            loop_vertices.append((edge.end[0], edge.end[1]))
                        
                        elif edge_type == 'ArcEdge':
                            # 圓弧: 圓心、半徑、起始/終止角度
                            arc_pts = self._arc_edge_to_points(edge)
                            loop_vertices.extend(arc_pts)
                        
                        elif edge_type == 'EllipseEdge':
                            # 橢圓弧
                            ellipse_pts = self._ellipse_edge_to_points(edge)
                            loop_vertices.extend(ellipse_pts)
                        
                        elif edge_type == 'SplineEdge':
                            # 樣條曲線 - 使用 ezdxf 的 path 功能
                            try:
                                from ezdxf.path import make_path
                                # SplineEdge 有 control_points 或 fit_points
                                if hasattr(edge, 'control_points') and edge.control_points:
                                    for cp in edge.control_points:
                                        loop_vertices.append((cp[0], cp[1]))
                            except:
                                pass
                
                if len(loop_vertices) >= 2:
                    all_loops.append(loop_vertices)
        
        except Exception as e:
            print(f"  [!] HATCH 邊界提取失敗: {e}")
        
        return all_loops

    def _bulge_to_arc_points(self, start: Tuple[float, float], end: Tuple[float, float], 
                              bulge: float, num_segments: int = 8) -> List[Tuple[float, float]]:
        """
        將 Polyline 的凸度 (bulge) 轉換為弧線上的點
        Bulge = tan(包含角 / 4)
        正值 = 逆時針，負值 = 順時針
        """
        if abs(bulge) < 1e-6:
            return []
        
        # 計算包含角
        included_angle = 4 * math.atan(abs(bulge))
        
        # 計算弦長
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        chord_length = math.sqrt(dx * dx + dy * dy)
        
        if chord_length < 1e-6:
            return []
        
        # 計算半徑
        radius = chord_length / (2 * math.sin(included_angle / 2))
        
        # 計算弦的中點
        mid_x = (start[0] + end[0]) / 2
        mid_y = (start[1] + end[1]) / 2
        
        # 計算中垂線方向
        perp_x = -dy / chord_length
        perp_y = dx / chord_length
        
        # 計算圓心到弦中點的距離
        h = radius * math.cos(included_angle / 2)
        
        # 根據 bulge 符號決定圓心方向
        if bulge > 0:
            center_x = mid_x - perp_x * h
            center_y = mid_y - perp_y * h
        else:
            center_x = mid_x + perp_x * h
            center_y = mid_y + perp_y * h
        
        # 計算起始和終止角度
        start_angle = math.atan2(start[1] - center_y, start[0] - center_x)
        end_angle = math.atan2(end[1] - center_y, end[0] - center_x)
        
        # 生成弧線上的點
        arc_points = []
        if bulge > 0:
            # 逆時針
            if end_angle < start_angle:
                end_angle += 2 * math.pi
        else:
            # 順時針
            if end_angle > start_angle:
                end_angle -= 2 * math.pi
        
        for i in range(1, num_segments):
            t = i / num_segments
            angle = start_angle + t * (end_angle - start_angle)
            px = center_x + radius * math.cos(angle)
            py = center_y + radius * math.sin(angle)
            arc_points.append((px, py))
        
        return arc_points

    def _arc_edge_to_points(self, edge, num_segments: int = 16) -> List[Tuple[float, float]]:
        """將 ArcEdge 轉換為點序列"""
        try:
            center = edge.center
            radius = edge.radius
            start_angle = math.radians(edge.start_angle)
            end_angle = math.radians(edge.end_angle)
            is_ccw = getattr(edge, 'ccw', True)  # 預設逆時針
            
            # 計算角度差
            if is_ccw:
                if end_angle < start_angle:
                    end_angle += 2 * math.pi
            else:
                if end_angle > start_angle:
                    end_angle -= 2 * math.pi
            
            points = []
            for i in range(num_segments + 1):
                t = i / num_segments
                angle = start_angle + t * (end_angle - start_angle)
                x = center[0] + radius * math.cos(angle)
                y = center[1] + radius * math.sin(angle)
                points.append((x, y))
            
            return points
        except Exception as e:
            return []

    def _ellipse_edge_to_points(self, edge, num_segments: int = 16) -> List[Tuple[float, float]]:
        """將 EllipseEdge 轉換為點序列"""
        try:
            center = edge.center
            major_axis = edge.major_axis  # 長軸向量
            ratio = edge.ratio  # 短長軸比例
            start_param = edge.start_param
            end_param = edge.end_param
            
            # 計算長軸長度和角度
            major_len = math.sqrt(major_axis[0]**2 + major_axis[1]**2)
            minor_len = major_len * ratio
            rotation = math.atan2(major_axis[1], major_axis[0])
            
            points = []
            for i in range(num_segments + 1):
                t = i / num_segments
                param = start_param + t * (end_param - start_param)
                
                # 橢圓參數方程
                x_local = major_len * math.cos(param)
                y_local = minor_len * math.sin(param)
                
                # 旋轉到世界座標
                cos_r = math.cos(rotation)
                sin_r = math.sin(rotation)
                x = center[0] + x_local * cos_r - y_local * sin_r
                y = center[1] + x_local * sin_r + y_local * cos_r
                
                points.append((x, y))
            
            return points
        except Exception as e:
            return []

    def extract_wall_entities(self, wall_layer_prefix: str = "A-WALL", specific_layers: List[str] = None, 
                               progress_callback=None) -> List[WallSegment]:
        """
        提取牆相關的實體
        使用 ezdxf.path 確保正確處理所有幾何變換（含 OCS/Bulge）
        支援 HATCH 實體的邊界路徑提取

        Args:
            wall_layer_prefix: 圖層前綴過濾（例如 "A-WALL"），若為 None 則不過濾
            specific_layers: 指定要提取的圖層清單，若提供則優先使用此清單
            progress_callback: 進度回調函數，接收 (current, total, message) 參數

        Returns:
            List[WallSegment]: 提取的線段清單
        """
        import time
        
        if not self.doc:
            return []

        msp = self.doc.modelspace()
        # 新增 HATCH 到支援的類型
        supported_types = ["LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "SPLINE", "ELLIPSE"]
        
        # 預先計算總實體數（用於進度顯示）
        start_time = time.time()
        entities = list(msp)
        total_entities = len(entities)
        
        print(f"[extract_wall_entities] 開始處理 {total_entities:,} 個實體...")
        if specific_layers:
            print(f"[extract_wall_entities] 過濾圖層: {specific_layers[:5]}{'...' if len(specific_layers) > 5 else ''}")
        
        # 進度追蹤
        processed = 0
        insert_count = 0
        last_progress_time = start_time

        # 1. 處理模型空間中的實體
        for entity in entities:
            processed += 1
            
            # 每秒最多更新一次進度
            current_time = time.time()
            if progress_callback and (current_time - last_progress_time >= 1.0):
                progress_callback(processed, total_entities, f"處理中... {processed:,}/{total_entities:,}")
                last_progress_time = current_time
            
            # 每處理 10000 個實體打印一次進度
            if processed % 10000 == 0:
                elapsed = time.time() - start_time
                rate = processed / elapsed if elapsed > 0 else 0
                eta = (total_entities - processed) / rate if rate > 0 else 0
                print(f"  進度: {processed:,}/{total_entities:,} ({processed/total_entities*100:.1f}%), "
                      f"線段: {len(self.segments):,}, INSERT: {insert_count}, "
                      f"速率: {rate:.0f}/秒, 預估剩餘: {eta:.0f}秒")
            
            dxftype = entity.dxftype()
            if dxftype not in supported_types and dxftype != "INSERT" and dxftype != "HATCH":
                continue

            layer = entity.dxf.layer

            # 根據 specific_layers 或 wall_layer_prefix 過濾圖層
            if specific_layers is not None:
                # 如果指定了圖層清單，只提取這些圖層
                if layer not in specific_layers:
                    if dxftype != "INSERT":  # INSERT 需要特別處理
                        continue
            elif wall_layer_prefix and not layer.startswith(wall_layer_prefix):
                # 使用前綴過濾
                if dxftype != "INSERT":
                    continue
            
            # --- 處理一般幾何實體 ---
            if dxftype in supported_types:
                vertices = self._get_entity_vertices(entity)
                if len(vertices) < 2:
                    continue

                # 建立線段（根據 INSUNITS 四捨五入座標）
                rounded_vertices = self._round_vertices(vertices)
                
                # 判斷是否為多線段（頂點數 > 2）
                is_polyline = dxftype in ["LWPOLYLINE", "POLYLINE"] and len(rounded_vertices) > 2
                
                if is_polyline:
                    # 分解多線段為獨立單線段
                    parent_id = self._generate_id()
                    for i in range(len(rounded_vertices) - 1):
                        p1 = rounded_vertices[i]
                        p2 = rounded_vertices[i + 1]
                        seg_length = self._round_value(self._calculate_length(p1, p2))
                        
                        # 忽略極短線段（< 0.1 單位）
                        if seg_length < 0.1:
                            continue
                        
                        segment = WallSegment(
                            id=f"{parent_id}_{i}",
                            layer=layer,
                            entity_type="LINE",  # 分解後視為 LINE
                            start_point=p1,
                            end_point=p2,
                            length=seg_length,
                            vertices=None,
                            parent_entity_id=parent_id,
                            line_index=i
                        )
                        self.segments.append(segment)
                else:
                    # 單線段或簡單弧線
                    segment = WallSegment(
                        id=self._generate_id(),
                        layer=layer,
                        entity_type=dxftype,
                        start_point=rounded_vertices[0],
                        end_point=rounded_vertices[-1],
                        length=self._round_value(self._calculate_polyline_length(vertices)),
                        vertices=rounded_vertices if len(rounded_vertices) > 2 else None
                    )
                    self.segments.append(segment)
            
            # --- 處理 HATCH 實體 ---
            elif dxftype == "HATCH":
                self._process_hatch_entity(entity, wall_layer_prefix, specific_layers)

            # --- 處理圖塊引用 (INSERT) ---
            elif dxftype == "INSERT":
                insert_count += 1
                self._process_insert_entity(entity, wall_layer_prefix, specific_layers)
        
        elapsed = time.time() - start_time
        print(f"\n[extract_wall_entities] 完成!")
        print(f"  處理實體: {total_entities:,} 個")
        print(f"  INSERT 展開: {insert_count} 個")
        print(f"  提取線段: {len(self.segments):,} 條")
        print(f"  耗時: {elapsed:.2f} 秒 ({total_entities/elapsed:.0f} 實體/秒)")
        
        return self.segments

    def _process_hatch_entity(self, entity, wall_layer_prefix, specific_layers=None):
        """處理 HATCH 實體，提取其邊界路徑並分解為單線段"""
        layer = entity.dxf.layer

        # 檢查圖層是否符合過濾條件
        if specific_layers is not None and layer not in specific_layers:
            return
        elif wall_layer_prefix and not layer.startswith(wall_layer_prefix):
            return

        # 提取所有邊界迴圈
        boundary_loops = self._get_hatch_boundary_vertices(entity)

        for loop_vertices in boundary_loops:
            if len(loop_vertices) < 2:
                continue

            # 建立線段（根據 INSUNITS 四捨五入座標）
            rounded_loop = self._round_vertices(loop_vertices)
            
            # 分解邊界路徑為獨立線段
            if len(rounded_loop) > 2:
                parent_id = self._generate_id()
                for i in range(len(rounded_loop) - 1):
                    p1 = rounded_loop[i]
                    p2 = rounded_loop[i + 1]
                    seg_length = self._round_value(self._calculate_length(p1, p2))
                    
                    if seg_length < 0.1:
                        continue
                    
                    segment = WallSegment(
                        id=f"{parent_id}_{i}",
                        layer=layer,
                        entity_type="LINE",
                        start_point=p1,
                        end_point=p2,
                        length=seg_length,
                        vertices=None,
                        parent_entity_id=parent_id,
                        line_index=i
                    )
                    self.segments.append(segment)
            else:
                # 只有兩點的簡單邊界
                segment = WallSegment(
                    id=self._generate_id(),
                    layer=layer,
                    entity_type="HATCH_BOUNDARY",
                    start_point=rounded_loop[0],
                    end_point=rounded_loop[-1],
                    length=self._round_value(self._calculate_polyline_length(loop_vertices)),
                    vertices=None
                )
                self.segments.append(segment)

    def _process_insert_entity(self, entity, wall_layer_prefix, specific_layers=None, depth=0):
        """
        處理圖塊引用，使用 ezdxf 的 virtual_entities() 方法正確展開所有實體
        
        改進：
        1. 使用 virtual_entities() 方法處理巢狀 INSERT
        2. 支援遞歸展開深度限制（防止無限遞歸）
        3. 直接取得 WCS 座標（不需手動變換）
        
        Args:
            entity: INSERT 實體
            wall_layer_prefix: 圖層前綴過濾
            specific_layers: 指定的圖層清單
            depth: 當前遞歸深度（防止無限遞歸）
        """
        MAX_DEPTH = 10  # 最大遞歸深度
        
        if depth > MAX_DEPTH:
            print(f"  [!] INSERT 遞歸深度超過 {MAX_DEPTH}，跳過")
            return
        
        try:
            # 使用 virtual_entities() 方法展開圖塊
            # 這會自動處理巢狀 INSERT 和座標變換
            insert_layer = entity.dxf.layer
            supported_types = ["LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "SPLINE", "ELLIPSE"]
            
            # virtual_entities() 回傳已變換到 WCS 的虛擬實體
            for virtual_entity in entity.virtual_entities():
                dxftype = virtual_entity.dxftype()
                
                # 遞歸處理巢狀 INSERT
                if dxftype == "INSERT":
                    self._process_insert_entity(
                        virtual_entity, 
                        wall_layer_prefix, 
                        specific_layers, 
                        depth + 1
                    )
                    continue
                
                if dxftype not in supported_types:
                    continue
                
                # 決定圖層：如果是 0 層，則繼承 INSERT 的圖層
                block_layer = virtual_entity.dxf.layer if hasattr(virtual_entity.dxf, 'layer') else insert_layer
                if block_layer == "0":
                    block_layer = insert_layer
                
                # 根據 specific_layers 或 wall_layer_prefix 過濾圖層
                if specific_layers is not None and block_layer not in specific_layers:
                    continue
                elif wall_layer_prefix and not block_layer.startswith(wall_layer_prefix):
                    continue
                
                # 提取幾何（virtual_entity 已經在 WCS 中）
                vertices_ws = self._get_entity_vertices(virtual_entity)
                if len(vertices_ws) < 2:
                    continue
                
                # 建立線段（根據 INSUNITS 四捨五入座標）
                rounded_ws = self._round_vertices(vertices_ws)
                
                # 判斷是否為多線段
                is_polyline = dxftype in ["LWPOLYLINE", "POLYLINE"] and len(rounded_ws) > 2
                
                if is_polyline:
                    # 分解多線段
                    parent_id = self._generate_id()
                    for i in range(len(rounded_ws) - 1):
                        p1 = rounded_ws[i]
                        p2 = rounded_ws[i + 1]
                        seg_length = self._round_value(self._calculate_length(p1, p2))
                        
                        if seg_length < 0.1:
                            continue
                        
                        segment = WallSegment(
                            id=f"{parent_id}_{i}",
                            layer=block_layer,
                            entity_type="LINE",
                            start_point=p1,
                            end_point=p2,
                            length=seg_length,
                            vertices=None,
                            parent_entity_id=parent_id,
                            line_index=i
                        )
                        self.segments.append(segment)
                else:
                    # 單線段或弧線
                    segment = WallSegment(
                        id=self._generate_id(),
                        layer=block_layer,
                        entity_type=dxftype,
                        start_point=rounded_ws[0],
                        end_point=rounded_ws[-1],
                        length=self._round_value(self._calculate_polyline_length(vertices_ws)),
                        vertices=rounded_ws if len(rounded_ws) > 2 else None
                    )
                    self.segments.append(segment)
                
        except Exception as e:
            if depth == 0:
                print(f"  [!] 處理 INSERT 實體時發生錯誤: {e}")
            pass
    
    def summarize_by_layer(self) -> Dict[str, dict]:
        """按圖層統計牆長度"""
        summary = {}
        
        for seg in self.segments:
            if seg.layer not in summary:
                summary[seg.layer] = {
                    "layer": seg.layer,
                    "count": 0,
                    "total_length": 0.0,
                    "segments": []
                }
            
            summary[seg.layer]["count"] += 1
            summary[seg.layer]["total_length"] += seg.length
            summary[seg.layer]["segments"].append(seg.id)
        
        return summary
    
    def print_summary(self):
        """印出統計摘要"""
        summary = self.summarize_by_layer()

        # 取得單位名稱
        units_map = {
            0: "未指定", 1: "英寸", 2: "英尺", 3: "英里",
            4: "毫米", 5: "公分", 6: "公尺", 7: "公里"
        }
        unit_name = units_map.get(self.insunits, "未知")

        print("\n" + "=" * 60)
        print("牆長度統計摘要")
        print(f"(單位: {unit_name}, INSUNITS={self.insunits})")
        print("=" * 60)

        total_length = 0
        total_count = 0

        for layer, data in sorted(summary.items()):
            print(f"\n{layer}:")
            print(f"  線段數量: {data['count']}")
            print(f"  總長度: {data['total_length']:.2f} {unit_name}")
            total_length += data["total_length"]
            total_count += data["count"]

        print("\n" + "-" * 60)
        print(f"總計: {total_count} 條線段, {total_length:.2f} {unit_name}")
        print("=" * 60)
    
    def export_to_json(self, output_path: str):
        """匯出為 JSON 格式（供前端使用）"""
        data = {
            "source_file": self.filepath,
            "dimscale": self.dimscale,
            "insunits": self.insunits,
            "layers": self.layers,
            "segments": [seg.to_dict() for seg in self.segments],
            "summary": self.summarize_by_layer()
        }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        
        print(f"\n[OK] 已匯出 JSON: {output_path}")


def main():
    # 測試用範例檔案
    parser = DXFParser("/home/claude/wall-quantity-calculator/sample_floor_plan.dxf")
    
    if parser.load():
        parser.extract_layers()
        parser.extract_wall_entities(wall_layer_prefix="A-WALL")
        parser.print_summary()
        parser.export_to_json("/home/claude/wall-quantity-calculator/parsed_data.json")


if __name__ == "__main__":
    main()
