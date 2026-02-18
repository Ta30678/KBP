---
name: dev-best-practices
description: Apply universal software development best practices including modular architecture, separation of concerns, error handling, and maintainable code design. Use when developing, refactoring, or reviewing any software project regardless of programming language.
license: MIT
allowed-tools:
  - Read
  - Edit
  - Write
  - Glob
  - Grep
metadata:
  version: "1.0.0"
  languages: "universal"
  skill-type: "architecture-and-design"
---

# Universal Development Best Practices

這份指南整合了跨語言適用的軟體開發最佳實踐，無論你使用 Python、JavaScript、Java、C#、Go 或任何程式語言，都能應用這些原則來建構高品質、易維護的專案。

## 核心原則 Core Principles

### 1. 關注點分離 (Separation of Concerns)

**原則**: 將程式功能按職責拆分成獨立的模組，每個模組專注處理單一類型的工作。

**通用架構模式**:
```
project/
├── input/          # 資料輸入層 (Data Input Layer)
├── business/       # 業務邏輯層 (Business Logic Layer)
├── output/         # 資料輸出層 (Data Output Layer)
├── presentation/   # 展示層 (Presentation Layer)
└── utils/          # 通用工具層 (Utility Layer)
```

**各層職責**:
- **Input Layer**: 負責從外部來源讀取資料 (檔案、API、資料庫、使用者輸入)
- **Business Logic**: 負責核心演算法、計算、規則驗證
- **Output Layer**: 負責格式化與輸出結果 (檔案、API回應、資料庫寫入)
- **Presentation Layer**: 負責使用者介面 (GUI、CLI、Web Interface)
- **Utility Layer**: 提供跨模組共用的輔助功能

**語言實作範例**:

**Python**:
```python
# input/file_reader.py
def read_csv_data(file_path):
    import pandas as pd
    return pd.read_csv(file_path)

# business/calculator.py
class Calculator:
    def calculate(self, data):
        # Core logic here
        return result

# output/report_generator.py
def generate_excel_report(data, output_path):
    data.to_excel(output_path)

# presentation/gui.py or main.py
from input import file_reader
from business import calculator
from output import report_generator

def main():
    data = file_reader.read_csv_data('input.csv')
    result = calculator.Calculator().calculate(data)
    report_generator.generate_excel_report(result, 'output.xlsx')
```

**JavaScript/TypeScript**:
```javascript
// input/fileReader.js
export function readJsonData(filePath) {
    return JSON.parse(fs.readFileSync(filePath, 'utf-8'));
}

// business/calculator.js
export class Calculator {
    calculate(data) {
        // Core logic here
        return result;
    }
}

// output/reportGenerator.js
export function generateReport(data, outputPath) {
    fs.writeFileSync(outputPath, JSON.stringify(data));
}

// main.js
import { readJsonData } from './input/fileReader.js';
import { Calculator } from './business/calculator.js';
import { generateReport } from './output/reportGenerator.js';

const data = readJsonData('input.json');
const result = new Calculator().calculate(data);
generateReport(result, 'output.json');
```

**Java**:
```java
// input/FileReader.java
package input;
public class FileReader {
    public Data readCsvData(String filePath) { ... }
}

// business/Calculator.java
package business;
public class Calculator {
    public Result calculate(Data data) { ... }
}

// output/ReportGenerator.java
package output;
public class ReportGenerator {
    public void generateExcelReport(Result data, String outputPath) { ... }
}

// Main.java
import input.FileReader;
import business.Calculator;
import output.ReportGenerator;

public class Main {
    public static void main(String[] args) {
        Data data = new FileReader().readCsvData("input.csv");
        Result result = new Calculator().calculate(data);
        new ReportGenerator().generateExcelReport(result, "output.xlsx");
    }
}
```

### 2. 高內聚、低耦合 (High Cohesion, Low Coupling)

#### 高內聚 (High Cohesion)
**定義**: 一個模組內的功能應該緊密相關，專注做好一件事。

**壞的設計** ❌:
```
utils.py / utils.js / Utils.java
├── readFile()          # 檔案處理
├── calculateTax()      # 稅務計算
├── sendEmail()         # 郵件發送
└── validatePassword()  # 密碼驗證
```

**好的設計** ✅:
```
fileUtils     → readFile(), writeFile()
taxCalculator → calculateTax(), calculateVAT()
emailService  → sendEmail(), formatEmailBody()
authValidator → validatePassword(), checkStrength()
```

#### 低耦合 (Low Coupling)
**定義**: 模組之間的依賴應該最小化，避免緊密綁定。

**壞的設計** ❌:
```python
# calculator.py 直接依賴具體的輸出方式
class Calculator:
    def calculate(self, data):
        result = self.do_calculation(data)
        print("計算完成!")  # 緊耦合到終端機輸出
        return result
```

**好的設計** ✅:
```python
# calculator.py 只負責計算,回傳結果
class Calculator:
    def calculate(self, data):
        result = self.do_calculation(data)
        return result  # 讓呼叫者決定如何處理

# main.py 或 gui.py 決定如何輸出
result = Calculator().calculate(data)
print("計算完成!")  # CLI 版本

# 或者
result = Calculator().calculate(data)
messagebox.showinfo("完成", "計算完成!")  # GUI 版本
```

### 3. 例外處理原則 (Exception Handling)

#### 規則 1: 捕捉特定的例外,不要全抓

**壞的設計** ❌:

**Python**:
```python
try:
    data = read_file(path)
except:  # 抓太廣,連語法錯誤都會被吃掉
    print("出錯了")
```

**JavaScript**:
```javascript
try {
    const data = readFile(path);
} catch (e) {  // 沒有區分錯誤類型
    console.log("出錯了");
}
```

**好的設計** ✅:

**Python**:
```python
try:
    data = pd.read_csv(path)
except FileNotFoundError:
    print("找不到檔案,請確認路徑")
except pd.errors.EmptyDataError:
    print("檔案內容為空")
except PermissionError:
    print("沒有讀取權限")
except Exception as e:
    print(f"未預期的錯誤: {e}")
```

**JavaScript**:
```javascript
try {
    const data = JSON.parse(fs.readFileSync(path, 'utf-8'));
} catch (e) {
    if (e.code === 'ENOENT') {
        console.error('找不到檔案,請確認路徑');
    } else if (e instanceof SyntaxError) {
        console.error('JSON 格式錯誤');
    } else {
        console.error(`未預期的錯誤: ${e.message}`);
    }
}
```

**Java**:
```java
try {
    BufferedReader reader = new BufferedReader(new FileReader(path));
} catch (FileNotFoundException e) {
    System.err.println("找不到檔案,請確認路徑");
} catch (IOException e) {
    System.err.println("讀取檔案時發生錯誤: " + e.getMessage());
} catch (Exception e) {
    System.err.println("未預期的錯誤: " + e.getMessage());
}
```

**C#**:
```csharp
try {
    string data = File.ReadAllText(path);
} catch (FileNotFoundException) {
    Console.WriteLine("找不到檔案,請確認路徑");
} catch (UnauthorizedAccessException) {
    Console.WriteLine("沒有讀取權限");
} catch (Exception e) {
    Console.WriteLine($"未預期的錯誤: {e.Message}");
}
```

#### 規則 2: 在正確的層級處理錯誤

**分層錯誤處理策略**:
- **底層模組** (Data/Business Layer): 往上拋出 (throw/raise) 或回傳錯誤狀態
- **介面層** (Presentation Layer): 捕捉錯誤並向使用者呈現友善訊息

**Python 範例**:
```python
# input/file_reader.py (底層 - 拋出錯誤)
def load_data(path):
    if not path.endswith('.csv'):
        raise ValueError("只支援 CSV 格式")
    return pd.read_csv(path)

# presentation/gui.py (介面層 - 捕捉錯誤)
def on_button_click():
    try:
        data = file_reader.load_data(user_input_path)
        process_data(data)
    except ValueError as err:
        messagebox.showerror("格式錯誤", str(err))
    except FileNotFoundError:
        messagebox.showerror("錯誤", "找不到檔案")
```

**JavaScript 範例**:
```javascript
// input/fileReader.js (底層 - 拋出錯誤)
export function loadData(path) {
    if (!path.endsWith('.json')) {
        throw new Error('只支援 JSON 格式');
    }
    return JSON.parse(fs.readFileSync(path, 'utf-8'));
}

// presentation/app.js (介面層 - 捕捉錯誤)
function onButtonClick() {
    try {
        const data = loadData(userInputPath);
        processData(data);
    } catch (e) {
        if (e.message.includes('只支援')) {
            alert(`格式錯誤: ${e.message}`);
        } else {
            alert('發生錯誤,請檢查檔案');
        }
    }
}
```

### 4. 函式設計原則 (Function Design)

#### 單一職責原則 (Single Responsibility)
每個函式應該只做一件事,並做好它。

**壞的設計** ❌:
```python
def process_user_data(file_path):
    # 做太多事了!
    data = pd.read_csv(file_path)  # 讀取
    data = data.dropna()            # 清理
    result = data.sum()             # 計算
    result.to_excel('output.xlsx')  # 輸出
    print("完成!")                  # 通知
    return result
```

**好的設計** ✅:
```python
def read_data(file_path):
    return pd.read_csv(file_path)

def clean_data(data):
    return data.dropna()

def calculate_sum(data):
    return data.sum()

def export_to_excel(data, output_path):
    data.to_excel(output_path)

# 在 main 或控制器中組合
def process_user_data(file_path, output_path):
    data = read_data(file_path)
    cleaned = clean_data(data)
    result = calculate_sum(cleaned)
    export_to_excel(result, output_path)
    return result
```

#### 函式命名規範

**動詞 + 名詞** 的命名風格 (跨語言通用):

| 用途 | 命名範例 |
|------|---------|
| 讀取資料 | `readFile`, `loadConfig`, `fetchUserData` |
| 寫入資料 | `writeFile`, `saveData`, `updateRecord` |
| 計算處理 | `calculateSum`, `processImage`, `validateInput` |
| 檢查判斷 | `isValid`, `hasPermission`, `canAccess` (回傳 boolean) |
| 取得資訊 | `getUser`, `findById`, `queryDatabase` |

### 5. 設定檔分離 (Configuration Management)

**原則**: 不要把設定值寫死在程式碼裡,應該外部化管理。

**壞的設計** ❌:
```python
# calculator.py
class Calculator:
    def check_ratio(self, column_moment, beam_moment):
        safety_factor = 1.2  # 寫死在程式碼裡
        return column_moment >= safety_factor * beam_moment
```

**好的設計** ✅:

**Python (使用 config.json)**:
```python
# config.json
{
    "safety_factor": 1.2,
    "output_format": "excel",
    "decimal_places": 2
}

# calculator.py
import json

class Calculator:
    def __init__(self, config_path='config.json'):
        with open(config_path) as f:
            self.config = json.load(f)

    def check_ratio(self, column_moment, beam_moment):
        factor = self.config['safety_factor']
        return column_moment >= factor * beam_moment
```

**JavaScript (使用環境變數 + config file)**:
```javascript
// config.js
export const config = {
    safetyFactor: parseFloat(process.env.SAFETY_FACTOR) || 1.2,
    outputFormat: process.env.OUTPUT_FORMAT || 'excel'
};

// calculator.js
import { config } from './config.js';

class Calculator {
    checkRatio(columnMoment, beamMoment) {
        return columnMoment >= config.safetyFactor * beamMoment;
    }
}
```

**Java (使用 .properties)**:
```java
// config.properties
safety.factor=1.2
output.format=excel

// Calculator.java
import java.util.Properties;

public class Calculator {
    private Properties config;

    public Calculator(String configPath) throws IOException {
        config = new Properties();
        config.load(new FileInputStream(configPath));
    }

    public boolean checkRatio(double columnMoment, double beamMoment) {
        double factor = Double.parseDouble(config.getProperty("safety.factor"));
        return columnMoment >= factor * beamMoment;
    }
}
```

### 6. 依賴注入 (Dependency Injection)

**原則**: 不要在類別內部創建依賴物件,而是從外部傳入。

**壞的設計** ❌:
```python
class ReportGenerator:
    def __init__(self):
        self.calculator = Calculator()  # 緊耦合,難以測試

    def generate(self, data):
        result = self.calculator.calculate(data)
        return result
```

**好的設計** ✅:
```python
class ReportGenerator:
    def __init__(self, calculator):  # 從外部注入
        self.calculator = calculator

    def generate(self, data):
        result = self.calculator.calculate(data)
        return result

# 使用時
calc = Calculator(config_path='config.json')
generator = ReportGenerator(calculator=calc)
```

**好處**:
- 易於單元測試 (可注入 mock 物件)
- 降低耦合度
- 提高程式碼重用性

### 7. 版本控制與程式碼審查 (Version Control & Code Review)

#### Git 最佳實踐

**Commit 訊息規範**:
```
<type>(<scope>): <subject>

<body>

<footer>
```

**Type 類型**:
- `feat`: 新功能
- `fix`: 錯誤修復
- `refactor`: 重構 (不改變功能)
- `docs`: 文件更新
- `test`: 測試相關
- `chore`: 建構工具或輔助工具變動

**範例**:
```
feat(calculator): add support for custom safety factor

- Allow users to specify safety factor in config.json
- Add validation for factor range (1.0 - 2.0)
- Update tests to cover new configuration

Closes #123
```

#### Code Review 檢查清單

✅ **功能性**:
- [ ] 程式碼是否達成了預期功能?
- [ ] 是否處理了邊界情況和錯誤?

✅ **可讀性**:
- [ ] 變數和函式命名是否清晰?
- [ ] 複雜邏輯是否有註解說明?
- [ ] 程式碼結構是否容易理解?

✅ **可維護性**:
- [ ] 是否遵循 DRY 原則 (Don't Repeat Yourself)?
- [ ] 函式是否過長 (建議 < 50 行)?
- [ ] 類別是否過於龐大?

✅ **效能**:
- [ ] 是否有明顯的效能問題?
- [ ] 是否有不必要的迴圈或計算?

✅ **安全性**:
- [ ] 是否有 SQL Injection 風險?
- [ ] 使用者輸入是否有驗證?
- [ ] 敏感資訊是否被妥善保護?

### 8. 測試驅動開發 (Test-Driven Development)

#### 測試金字塔

```
        /\
       /  \      E2E Tests (少量)
      /____\     - 測試完整使用者流程
     /      \
    /________\   Integration Tests (適量)
   /          \  - 測試模組間互動
  /____________\
 /              \ Unit Tests (大量)
/______________\ - 測試個別函式/方法
```

#### 單元測試範例

**Python (pytest)**:
```python
# test_calculator.py
import pytest
from business.calculator import Calculator

def test_calculate_with_valid_data():
    calc = Calculator(safety_factor=1.2)
    result = calc.check_ratio(column_moment=100, beam_moment=80)
    assert result == True

def test_calculate_with_invalid_data():
    calc = Calculator(safety_factor=1.2)
    result = calc.check_ratio(column_moment=90, beam_moment=80)
    assert result == False

def test_divide_by_zero():
    calc = Calculator()
    with pytest.raises(ZeroDivisionError):
        calc.calculate(numerator=10, denominator=0)
```

**JavaScript (Jest)**:
```javascript
// calculator.test.js
import { Calculator } from '../business/calculator.js';

describe('Calculator', () => {
    test('should return true when ratio is valid', () => {
        const calc = new Calculator(1.2);
        expect(calc.checkRatio(100, 80)).toBe(true);
    });

    test('should return false when ratio is invalid', () => {
        const calc = new Calculator(1.2);
        expect(calc.checkRatio(90, 80)).toBe(false);
    });

    test('should throw error on division by zero', () => {
        const calc = new Calculator();
        expect(() => calc.divide(10, 0)).toThrow();
    });
});
```

**Java (JUnit)**:
```java
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;

class CalculatorTest {
    @Test
    void testCheckRatioValid() {
        Calculator calc = new Calculator(1.2);
        assertTrue(calc.checkRatio(100.0, 80.0));
    }

    @Test
    void testCheckRatioInvalid() {
        Calculator calc = new Calculator(1.2);
        assertFalse(calc.checkRatio(90.0, 80.0));
    }

    @Test
    void testDivideByZero() {
        Calculator calc = new Calculator();
        assertThrows(ArithmeticException.class, () -> {
            calc.divide(10, 0);
        });
    }
}
```

### 9. 文件化原則 (Documentation)

#### 何時需要註解?

**不需要註解** ❌:
```python
# 將兩個數字相加
def add(a, b):
    return a + b  # 回傳 a + b
```

**需要註解** ✅:
```python
def calculate_structural_capacity(section_properties, material_strength):
    """
    根據 ACI 318-19 第 22.4.2 節計算梁的抗彎強度

    Args:
        section_properties (dict): 包含 width, depth, rebar_area
        material_strength (dict): 包含 fc (混凝土強度), fy (鋼筋強度)

    Returns:
        float: 標稱彎矩強度 Mn (kN-m)

    Note:
        此計算假設受拉控制破壞模式 (tension-controlled)
    """
    # 計算中性軸深度 (使用力平衡)
    c = (section_properties['rebar_area'] * material_strength['fy']) / \
        (0.85 * material_strength['fc'] * section_properties['width'])

    # 計算彎矩臂 (lever arm)
    d = section_properties['depth'] - section_properties['cover']
    a = 0.85 * c  # Whitney 應力塊深度
    lever_arm = d - a / 2

    # 計算標稱彎矩強度
    Mn = section_properties['rebar_area'] * material_strength['fy'] * lever_arm
    return Mn / 1000  # 轉換為 kN-m
```

#### README 必備內容

```markdown
# 專案名稱

簡短描述專案目的 (1-2 句話)

## 功能特色
- 功能 1
- 功能 2

## 安裝方式
\`\`\`bash
npm install  # 或 pip install -r requirements.txt
\`\`\`

## 使用方式
\`\`\`bash
npm start  # 或 python main.py
\`\`\`

## 專案結構
\`\`\`
src/
├── input/      # 資料輸入模組
├── business/   # 核心業務邏輯
└── output/     # 資料輸出模組
\`\`\`

## 執行測試
\`\`\`bash
npm test  # 或 pytest
\`\`\`

## 授權
MIT License
```

### 10. 效能最佳化原則

#### 先確保正確,再追求快速

**優化順序**:
1. **先寫正確的程式碼** (Correctness First)
2. **測試驗證功能** (Test First)
3. **效能分析找瓶頸** (Profile Before Optimize)
4. **針對性優化** (Optimize Bottlenecks Only)

#### 常見效能陷阱

**Python**:
```python
# ❌ 壞: 在迴圈中重複計算
for item in large_list:
    result = expensive_calculation()  # 每次都重算
    process(item, result)

# ✅ 好: 提到迴圈外
result = expensive_calculation()  # 只算一次
for item in large_list:
    process(item, result)

# ❌ 壞: 用 + 串接大量字串
output = ""
for i in range(10000):
    output += str(i)  # 每次都創建新字串

# ✅ 好: 使用 join
output = "".join(str(i) for i in range(10000))
```

**JavaScript**:
```javascript
// ❌ 壞: 在迴圈中查詢 DOM
for (let i = 0; i < 1000; i++) {
    document.getElementById('container').innerHTML += `<div>${i}</div>`;
}

// ✅ 好: 一次性更新
let html = '';
for (let i = 0; i < 1000; i++) {
    html += `<div>${i}</div>`;
}
document.getElementById('container').innerHTML = html;
```

## 專案檢查清單 Project Checklist

在開始新專案或重構現有專案時,使用此清單確保品質:

### 架構設計
- [ ] 是否按照職責分層 (Input/Business/Output/Presentation)?
- [ ] 模組是否做到高內聚、低耦合?
- [ ] 是否避免循環依賴 (Circular Dependencies)?

### 程式碼品質
- [ ] 函式是否遵循單一職責原則?
- [ ] 變數和函式命名是否清晰易懂?
- [ ] 是否避免重複程式碼 (DRY)?
- [ ] 複雜邏輯是否有適當註解?

### 錯誤處理
- [ ] 是否捕捉特定的例外類型?
- [ ] 錯誤訊息是否對使用者友善?
- [ ] 是否在正確的層級處理錯誤?

### 測試
- [ ] 核心業務邏輯是否有單元測試?
- [ ] 測試覆蓋率是否達到 70% 以上?
- [ ] 是否測試了邊界情況和錯誤路徑?

### 設定與部署
- [ ] 設定值是否外部化 (config.json, .env)?
- [ ] 是否有 .gitignore 避免提交敏感檔案?
- [ ] README 是否包含安裝和使用說明?

### 文件
- [ ] 是否有 README 說明專案目的和使用方式?
- [ ] 複雜演算法是否有文件說明?
- [ ] API 是否有文件 (如 Swagger, JSDoc)?

## 語言特定資源

雖然本指南為通用原則,各語言有其特定的最佳實踐:

- **Python**: PEP 8 (Style Guide), PEP 20 (Zen of Python)
- **JavaScript**: Airbnb Style Guide, Google JavaScript Style Guide
- **Java**: Oracle Code Conventions, Google Java Style Guide
- **C#**: Microsoft C# Coding Conventions
- **Go**: Effective Go
- **TypeScript**: TypeScript Deep Dive

## 進階主題

當你掌握了基礎原則後,可以探索這些進階模式:

- **設計模式** (Design Patterns): Factory, Strategy, Observer, Dependency Injection
- **SOLID 原則**: Single Responsibility, Open/Closed, Liskov Substitution, Interface Segregation, Dependency Inversion
- **Clean Architecture**: 六角架構 (Hexagonal Architecture), 洋蔥架構 (Onion Architecture)
- **領域驅動設計** (Domain-Driven Design)

## 總結

記住這些核心原則:

1. **關注點分離**: 按職責分層,每層專注一件事
2. **高內聚低耦合**: 模組內緊密,模組間鬆散
3. **明確的錯誤處理**: 捕捉特定例外,在正確層級處理
4. **單一職責**: 一個函式做一件事
5. **設定外部化**: 不寫死常數,使用設定檔
6. **測試驅動**: 先寫測試,再寫實作
7. **持續重構**: 定期清理程式碼債務

優質的程式碼不是一次寫成的,而是透過持續重構和改進達成的。

---

**License**: MIT
**Version**: 1.0.0
**Maintained by**: Your Team
