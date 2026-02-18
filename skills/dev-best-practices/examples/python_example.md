# Python 專案架構範例

這個範例展示如何在 Python 專案中應用最佳實踐原則。

## 專案結構

```
data-processor/
├── config/
│   └── settings.json
├── input/
│   ├── __init__.py
│   └── file_reader.py
├── business/
│   ├── __init__.py
│   ├── data_validator.py
│   └── data_processor.py
├── output/
│   ├── __init__.py
│   └── report_generator.py
├── tests/
│   ├── test_validator.py
│   └── test_processor.py
├── main.py
└── requirements.txt
```

## 完整實作範例

### config/settings.json
```json
{
    "input": {
        "supported_formats": [".csv", ".xlsx"],
        "encoding": "utf-8"
    },
    "processing": {
        "remove_duplicates": true,
        "fill_missing": true,
        "default_value": 0
    },
    "output": {
        "format": "excel",
        "include_summary": true
    }
}
```

### input/file_reader.py
```python
"""
資料輸入模組 - 負責從各種來源讀取資料
遵循原則: 高內聚 (只專注於資料讀取)
"""
import pandas as pd
from pathlib import Path
from typing import Union


class FileReader:
    """檔案讀取器 - 支援多種格式"""

    def __init__(self, supported_formats: list = None):
        self.supported_formats = supported_formats or ['.csv', '.xlsx']

    def read_file(self, file_path: Union[str, Path]) -> pd.DataFrame:
        """
        讀取檔案並回傳 DataFrame

        Args:
            file_path: 檔案路徑

        Returns:
            pd.DataFrame: 讀取的資料

        Raises:
            FileNotFoundError: 檔案不存在
            ValueError: 不支援的檔案格式
        """
        path = Path(file_path)

        # 驗證檔案存在
        if not path.exists():
            raise FileNotFoundError(f"找不到檔案: {file_path}")

        # 驗證檔案格式
        if path.suffix not in self.supported_formats:
            raise ValueError(
                f"不支援的格式 {path.suffix}。"
                f"支援格式: {', '.join(self.supported_formats)}"
            )

        # 根據格式讀取
        try:
            if path.suffix == '.csv':
                return pd.read_csv(path)
            elif path.suffix == '.xlsx':
                return pd.read_excel(path)
        except Exception as e:
            raise IOError(f"讀取檔案時發生錯誤: {e}")

    def read_multiple_files(self, file_paths: list) -> pd.DataFrame:
        """
        讀取多個檔案並合併

        Args:
            file_paths: 檔案路徑列表

        Returns:
            pd.DataFrame: 合併後的資料
        """
        dataframes = []
        for path in file_paths:
            df = self.read_file(path)
            dataframes.append(df)

        return pd.concat(dataframes, ignore_index=True)
```

### business/data_validator.py
```python
"""
資料驗證模組 - 負責檢查資料品質
遵循原則: 單一職責 (只做驗證,不做處理)
"""
import pandas as pd
from typing import Tuple, List


class DataValidator:
    """資料驗證器"""

    @staticmethod
    def validate_required_columns(
        df: pd.DataFrame,
        required_columns: List[str]
    ) -> Tuple[bool, List[str]]:
        """
        檢查必要欄位是否存在

        Args:
            df: 要檢查的 DataFrame
            required_columns: 必要欄位列表

        Returns:
            Tuple[bool, List[str]]: (是否通過, 缺失的欄位)
        """
        missing = [col for col in required_columns if col not in df.columns]
        return len(missing) == 0, missing

    @staticmethod
    def validate_data_types(
        df: pd.DataFrame,
        type_mapping: dict
    ) -> Tuple[bool, List[str]]:
        """
        檢查欄位資料型態

        Args:
            df: 要檢查的 DataFrame
            type_mapping: {欄位名: 預期型態} 對應

        Returns:
            Tuple[bool, List[str]]: (是否通過, 型態錯誤的欄位)
        """
        errors = []
        for col, expected_type in type_mapping.items():
            if col in df.columns:
                if not pd.api.types.is_dtype_equal(df[col].dtype, expected_type):
                    errors.append(
                        f"{col} 型態錯誤: "
                        f"預期 {expected_type}, 實際 {df[col].dtype}"
                    )
        return len(errors) == 0, errors

    @staticmethod
    def check_missing_values(df: pd.DataFrame) -> dict:
        """
        檢查遺失值

        Args:
            df: 要檢查的 DataFrame

        Returns:
            dict: {欄位名: 遺失值數量}
        """
        missing_counts = df.isnull().sum()
        return missing_counts[missing_counts > 0].to_dict()
```

### business/data_processor.py
```python
"""
資料處理模組 - 負責核心業務邏輯
遵循原則: 依賴注入 (接收 validator,不自己創建)
"""
import pandas as pd
from .data_validator import DataValidator


class DataProcessor:
    """資料處理器"""

    def __init__(self, validator: DataValidator = None, config: dict = None):
        """
        初始化處理器

        Args:
            validator: 資料驗證器 (依賴注入)
            config: 處理設定
        """
        self.validator = validator or DataValidator()
        self.config = config or {}

    def clean_data(self, df: pd.DataFrame) -> pd.DataFrame:
        """
        清理資料

        Args:
            df: 原始資料

        Returns:
            pd.DataFrame: 清理後的資料
        """
        cleaned = df.copy()

        # 根據設定處理
        if self.config.get('remove_duplicates', False):
            cleaned = cleaned.drop_duplicates()

        if self.config.get('fill_missing', False):
            default_value = self.config.get('default_value', 0)
            cleaned = cleaned.fillna(default_value)

        return cleaned

    def process_data(self, df: pd.DataFrame, required_columns: list) -> pd.DataFrame:
        """
        完整處理流程

        Args:
            df: 原始資料
            required_columns: 必要欄位

        Returns:
            pd.DataFrame: 處理後的資料

        Raises:
            ValueError: 驗證失敗時
        """
        # 1. 驗證
        is_valid, missing = self.validator.validate_required_columns(
            df, required_columns
        )
        if not is_valid:
            raise ValueError(f"缺少必要欄位: {', '.join(missing)}")

        # 2. 檢查遺失值
        missing_values = self.validator.check_missing_values(df)
        if missing_values and not self.config.get('fill_missing'):
            print(f"警告: 發現遺失值 {missing_values}")

        # 3. 清理資料
        cleaned = self.clean_data(df)

        return cleaned

    def calculate_statistics(self, df: pd.DataFrame) -> dict:
        """
        計算統計資訊

        Args:
            df: 資料

        Returns:
            dict: 統計結果
        """
        return {
            'total_rows': len(df),
            'total_columns': len(df.columns),
            'numeric_summary': df.describe().to_dict(),
            'missing_values': self.validator.check_missing_values(df)
        }
```

### output/report_generator.py
```python
"""
報告輸出模組 - 負責產生各種格式的報告
遵循原則: 低耦合 (不依賴具體的資料來源或處理邏輯)
"""
import pandas as pd
from pathlib import Path
from typing import Union


class ReportGenerator:
    """報告產生器"""

    def __init__(self, output_dir: Union[str, Path] = 'output'):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)

    def generate_excel_report(
        self,
        data: pd.DataFrame,
        filename: str,
        include_summary: bool = True
    ) -> Path:
        """
        產生 Excel 報告

        Args:
            data: 要輸出的資料
            filename: 檔案名稱
            include_summary: 是否包含摘要工作表

        Returns:
            Path: 輸出檔案路徑
        """
        output_path = self.output_dir / filename

        try:
            with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
                # 主資料
                data.to_excel(writer, sheet_name='Data', index=False)

                # 摘要統計
                if include_summary:
                    summary = data.describe()
                    summary.to_excel(writer, sheet_name='Summary')

            return output_path

        except Exception as e:
            raise IOError(f"產生 Excel 報告時發生錯誤: {e}")

    def generate_csv_report(
        self,
        data: pd.DataFrame,
        filename: str
    ) -> Path:
        """
        產生 CSV 報告

        Args:
            data: 要輸出的資料
            filename: 檔案名稱

        Returns:
            Path: 輸出檔案路徑
        """
        output_path = self.output_dir / filename

        try:
            data.to_csv(output_path, index=False, encoding='utf-8-sig')
            return output_path
        except Exception as e:
            raise IOError(f"產生 CSV 報告時發生錯誤: {e}")

    def generate_summary_text(self, statistics: dict, filename: str) -> Path:
        """
        產生文字摘要報告

        Args:
            statistics: 統計資訊
            filename: 檔案名稱

        Returns:
            Path: 輸出檔案路徑
        """
        output_path = self.output_dir / filename

        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write("資料處理摘要報告\n")
                f.write("=" * 50 + "\n\n")
                f.write(f"總行數: {statistics.get('total_rows', 0)}\n")
                f.write(f"總欄位數: {statistics.get('total_columns', 0)}\n\n")

                missing = statistics.get('missing_values', {})
                if missing:
                    f.write("遺失值統計:\n")
                    for col, count in missing.items():
                        f.write(f"  {col}: {count}\n")
                else:
                    f.write("無遺失值\n")

            return output_path

        except Exception as e:
            raise IOError(f"產生文字報告時發生錯誤: {e}")
```

### main.py
```python
"""
主程式 - 組織並協調各模組
遵循原則: 關注點分離 (只負責組裝,不包含業務邏輯)
"""
import json
from pathlib import Path

from input.file_reader import FileReader
from business.data_validator import DataValidator
from business.data_processor import DataProcessor
from output.report_generator import ReportGenerator


def load_config(config_path: str = 'config/settings.json') -> dict:
    """載入設定檔"""
    with open(config_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def main():
    """主執行流程"""
    print("資料處理系統啟動...")

    try:
        # 1. 載入設定
        config = load_config()
        print("✓ 設定載入完成")

        # 2. 初始化各模組 (依賴注入)
        reader = FileReader(
            supported_formats=config['input']['supported_formats']
        )
        validator = DataValidator()
        processor = DataProcessor(
            validator=validator,
            config=config['processing']
        )
        reporter = ReportGenerator()
        print("✓ 模組初始化完成")

        # 3. 讀取資料
        data = reader.read_file('data/sample_data.csv')
        print(f"✓ 讀取資料完成: {len(data)} 筆")

        # 4. 處理資料
        required_columns = ['id', 'name', 'value']
        processed_data = processor.process_data(data, required_columns)
        print(f"✓ 資料處理完成: {len(processed_data)} 筆")

        # 5. 計算統計
        statistics = processor.calculate_statistics(processed_data)
        print("✓ 統計計算完成")

        # 6. 產生報告
        excel_path = reporter.generate_excel_report(
            processed_data,
            'result.xlsx',
            include_summary=config['output']['include_summary']
        )
        print(f"✓ Excel 報告已產生: {excel_path}")

        summary_path = reporter.generate_summary_text(
            statistics,
            'summary.txt'
        )
        print(f"✓ 摘要報告已產生: {summary_path}")

        print("\n處理完成!")

    except FileNotFoundError as e:
        print(f"✗ 檔案錯誤: {e}")
    except ValueError as e:
        print(f"✗ 驗證錯誤: {e}")
    except IOError as e:
        print(f"✗ 輸出錯誤: {e}")
    except Exception as e:
        print(f"✗ 未預期的錯誤: {e}")


if __name__ == '__main__':
    main()
```

### tests/test_processor.py
```python
"""
單元測試範例
遵循原則: 測試驅動開發 (TDD)
"""
import pytest
import pandas as pd
from business.data_processor import DataProcessor
from business.data_validator import DataValidator


class TestDataProcessor:
    """DataProcessor 測試套件"""

    @pytest.fixture
    def sample_data(self):
        """測試用資料"""
        return pd.DataFrame({
            'id': [1, 2, 3, 4],
            'name': ['A', 'B', 'C', 'D'],
            'value': [10, 20, None, 40]
        })

    @pytest.fixture
    def processor(self):
        """測試用處理器"""
        config = {
            'remove_duplicates': True,
            'fill_missing': True,
            'default_value': 0
        }
        return DataProcessor(config=config)

    def test_clean_data_fills_missing_values(self, processor, sample_data):
        """測試: 應該填補遺失值"""
        cleaned = processor.clean_data(sample_data)
        assert cleaned['value'].isnull().sum() == 0

    def test_clean_data_removes_duplicates(self, processor):
        """測試: 應該移除重複資料"""
        duplicate_data = pd.DataFrame({
            'id': [1, 1, 2],
            'name': ['A', 'A', 'B']
        })
        cleaned = processor.clean_data(duplicate_data)
        assert len(cleaned) == 2

    def test_process_data_raises_on_missing_columns(self, processor, sample_data):
        """測試: 缺少必要欄位時應拋出例外"""
        with pytest.raises(ValueError, match="缺少必要欄位"):
            processor.process_data(sample_data, required_columns=['id', 'missing_col'])

    def test_calculate_statistics_returns_correct_shape(self, processor, sample_data):
        """測試: 統計計算應回傳正確結構"""
        stats = processor.calculate_statistics(sample_data)
        assert 'total_rows' in stats
        assert 'total_columns' in stats
        assert stats['total_rows'] == 4
        assert stats['total_columns'] == 3
```

## 執行方式

### 安裝依賴
```bash
pip install pandas openpyxl pytest
```

### 執行程式
```bash
python main.py
```

### 執行測試
```bash
pytest tests/ -v
```

## 設計亮點

1. **關注點分離**: 每個模組專注單一職責
   - `input/` 只負責讀取
   - `business/` 只負責邏輯
   - `output/` 只負責輸出

2. **依賴注入**: `DataProcessor` 接收 `DataValidator`,易於測試和替換

3. **設定外部化**: 所有設定值都在 `config/settings.json`,不寫死在程式碼裡

4. **完整錯誤處理**: 捕捉特定例外,提供友善訊息

5. **可測試性**: 使用 pytest fixtures,測試各種情境

6. **型別提示**: 使用 type hints 提高程式碼可讀性 (Python 3.5+)

7. **文件字串**: 每個函式都有 docstring 說明用途、參數、回傳值

## 擴充方向

- 加入 GUI (使用 tkinter 或 PyQt)
- 支援更多輸入格式 (JSON, XML, 資料庫)
- 加入資料視覺化 (matplotlib, plotly)
- 實作 CI/CD pipeline
