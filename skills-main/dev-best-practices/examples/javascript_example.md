# JavaScript/TypeScript 專案架構範例

這個範例展示如何在 JavaScript (Node.js) 或 TypeScript 專案中應用最佳實踐原則。

## 專案結構

```
data-processor/
├── config/
│   └── settings.json
├── src/
│   ├── input/
│   │   └── fileReader.js
│   ├── business/
│   │   ├── dataValidator.js
│   │   └── dataProcessor.js
│   ├── output/
│   │   └── reportGenerator.js
│   └── index.js
├── tests/
│   ├── processor.test.js
│   └── validator.test.js
├── package.json
└── README.md
```

## 完整實作範例 (ES6+ / CommonJS)

### config/settings.json
```json
{
  "input": {
    "supportedFormats": [".json", ".csv"],
    "encoding": "utf-8"
  },
  "processing": {
    "removeDuplicates": true,
    "fillMissing": true,
    "defaultValue": 0
  },
  "output": {
    "format": "json",
    "pretty": true
  }
}
```

### src/input/fileReader.js
```javascript
/**
 * 資料輸入模組 - 負責從各種來源讀取資料
 * 遵循原則: 高內聚 (只專注於資料讀取)
 */
const fs = require('fs');
const path = require('path');
const csv = require('csv-parser');

class FileReader {
  /**
   * 初始化檔案讀取器
   * @param {string[]} supportedFormats - 支援的檔案格式
   */
  constructor(supportedFormats = ['.json', '.csv']) {
    this.supportedFormats = supportedFormats;
  }

  /**
   * 讀取檔案並回傳資料
   * @param {string} filePath - 檔案路徑
   * @returns {Promise<Array<Object>>} 讀取的資料
   * @throws {Error} 檔案不存在或格式不支援
   */
  async readFile(filePath) {
    // 驗證檔案存在
    if (!fs.existsSync(filePath)) {
      throw new Error(`找不到檔案: ${filePath}`);
    }

    // 驗證檔案格式
    const ext = path.extname(filePath);
    if (!this.supportedFormats.includes(ext)) {
      throw new Error(
        `不支援的格式 ${ext}。支援格式: ${this.supportedFormats.join(', ')}`
      );
    }

    // 根據格式讀取
    try {
      if (ext === '.json') {
        return this._readJson(filePath);
      } else if (ext === '.csv') {
        return this._readCsv(filePath);
      }
    } catch (error) {
      throw new Error(`讀取檔案時發生錯誤: ${error.message}`);
    }
  }

  /**
   * 讀取 JSON 檔案
   * @private
   */
  _readJson(filePath) {
    const content = fs.readFileSync(filePath, 'utf-8');
    return JSON.parse(content);
  }

  /**
   * 讀取 CSV 檔案
   * @private
   */
  async _readCsv(filePath) {
    return new Promise((resolve, reject) => {
      const results = [];
      fs.createReadStream(filePath)
        .pipe(csv())
        .on('data', (data) => results.push(data))
        .on('end', () => resolve(results))
        .on('error', (error) => reject(error));
    });
  }

  /**
   * 讀取多個檔案並合併
   * @param {string[]} filePaths - 檔案路徑列表
   * @returns {Promise<Array<Object>>} 合併後的資料
   */
  async readMultipleFiles(filePaths) {
    const dataArrays = await Promise.all(
      filePaths.map(path => this.readFile(path))
    );
    return dataArrays.flat();
  }
}

module.exports = FileReader;
```

### src/business/dataValidator.js
```javascript
/**
 * 資料驗證模組 - 負責檢查資料品質
 * 遵循原則: 單一職責 (只做驗證,不做處理)
 */

class DataValidator {
  /**
   * 檢查必要欄位是否存在
   * @param {Array<Object>} data - 要檢查的資料
   * @param {string[]} requiredFields - 必要欄位列表
   * @returns {{isValid: boolean, missing: string[]}}
   */
  static validateRequiredFields(data, requiredFields) {
    if (!data || data.length === 0) {
      return { isValid: false, missing: requiredFields };
    }

    const firstItem = data[0];
    const existingFields = Object.keys(firstItem);
    const missing = requiredFields.filter(
      field => !existingFields.includes(field)
    );

    return {
      isValid: missing.length === 0,
      missing
    };
  }

  /**
   * 檢查欄位資料型態
   * @param {Array<Object>} data - 要檢查的資料
   * @param {Object} typeMapping - {欄位名: 預期型態} 對應
   * @returns {{isValid: boolean, errors: string[]}}
   */
  static validateDataTypes(data, typeMapping) {
    const errors = [];

    for (const item of data) {
      for (const [field, expectedType] of Object.entries(typeMapping)) {
        if (field in item) {
          const actualType = typeof item[field];
          if (actualType !== expectedType && item[field] !== null) {
            errors.push(
              `欄位 '${field}' 型態錯誤: 預期 ${expectedType}, 實際 ${actualType}`
            );
          }
        }
      }
    }

    return {
      isValid: errors.length === 0,
      errors: [...new Set(errors)] // 去除重複錯誤訊息
    };
  }

  /**
   * 檢查遺失值
   * @param {Array<Object>} data - 要檢查的資料
   * @returns {Object} {欄位名: 遺失值數量}
   */
  static checkMissingValues(data) {
    if (!data || data.length === 0) return {};

    const missingCounts = {};
    const fields = Object.keys(data[0]);

    for (const field of fields) {
      const missingCount = data.filter(
        item => item[field] === null || item[field] === undefined || item[field] === ''
      ).length;

      if (missingCount > 0) {
        missingCounts[field] = missingCount;
      }
    }

    return missingCounts;
  }

  /**
   * 檢查重複資料
   * @param {Array<Object>} data - 要檢查的資料
   * @param {string[]} keyFields - 用於判斷重複的欄位
   * @returns {number} 重複項目數量
   */
  static checkDuplicates(data, keyFields) {
    const seen = new Set();
    let duplicateCount = 0;

    for (const item of data) {
      const key = keyFields.map(field => item[field]).join('|');
      if (seen.has(key)) {
        duplicateCount++;
      } else {
        seen.add(key);
      }
    }

    return duplicateCount;
  }
}

module.exports = DataValidator;
```

### src/business/dataProcessor.js
```javascript
/**
 * 資料處理模組 - 負責核心業務邏輯
 * 遵循原則: 依賴注入 (接收 validator,不自己創建)
 */

const DataValidator = require('./dataValidator');

class DataProcessor {
  /**
   * 初始化處理器
   * @param {DataValidator} validator - 資料驗證器 (依賴注入)
   * @param {Object} config - 處理設定
   */
  constructor(validator = DataValidator, config = {}) {
    this.validator = validator;
    this.config = config;
  }

  /**
   * 清理資料
   * @param {Array<Object>} data - 原始資料
   * @returns {Array<Object>} 清理後的資料
   */
  cleanData(data) {
    let cleaned = [...data]; // 複製資料,避免修改原始資料

    // 根據設定處理
    if (this.config.removeDuplicates) {
      cleaned = this._removeDuplicates(cleaned);
    }

    if (this.config.fillMissing) {
      cleaned = this._fillMissingValues(cleaned);
    }

    return cleaned;
  }

  /**
   * 移除重複資料
   * @private
   */
  _removeDuplicates(data) {
    const seen = new Set();
    return data.filter(item => {
      const key = JSON.stringify(item);
      if (seen.has(key)) {
        return false;
      }
      seen.add(key);
      return true;
    });
  }

  /**
   * 填補遺失值
   * @private
   */
  _fillMissingValues(data) {
    const defaultValue = this.config.defaultValue ?? 0;

    return data.map(item => {
      const filled = { ...item };
      for (const key in filled) {
        if (filled[key] === null || filled[key] === undefined || filled[key] === '') {
          filled[key] = defaultValue;
        }
      }
      return filled;
    });
  }

  /**
   * 完整處理流程
   * @param {Array<Object>} data - 原始資料
   * @param {string[]} requiredFields - 必要欄位
   * @returns {Array<Object>} 處理後的資料
   * @throws {Error} 驗證失敗時
   */
  processData(data, requiredFields) {
    // 1. 驗證必要欄位
    const { isValid, missing } = this.validator.validateRequiredFields(
      data,
      requiredFields
    );

    if (!isValid) {
      throw new Error(`缺少必要欄位: ${missing.join(', ')}`);
    }

    // 2. 檢查遺失值
    const missingValues = this.validator.checkMissingValues(data);
    if (Object.keys(missingValues).length > 0 && !this.config.fillMissing) {
      console.warn('警告: 發現遺失值', missingValues);
    }

    // 3. 清理資料
    const cleaned = this.cleanData(data);

    return cleaned;
  }

  /**
   * 計算統計資訊
   * @param {Array<Object>} data - 資料
   * @returns {Object} 統計結果
   */
  calculateStatistics(data) {
    const numericFields = this._getNumericFields(data);
    const numericStats = {};

    for (const field of numericFields) {
      const values = data.map(item => parseFloat(item[field])).filter(v => !isNaN(v));
      numericStats[field] = {
        count: values.length,
        sum: values.reduce((a, b) => a + b, 0),
        avg: values.reduce((a, b) => a + b, 0) / values.length,
        min: Math.min(...values),
        max: Math.max(...values)
      };
    }

    return {
      totalRows: data.length,
      totalFields: Object.keys(data[0] || {}).length,
      numericStats,
      missingValues: this.validator.checkMissingValues(data)
    };
  }

  /**
   * 取得數值型欄位
   * @private
   */
  _getNumericFields(data) {
    if (!data || data.length === 0) return [];

    const firstItem = data[0];
    return Object.keys(firstItem).filter(key => {
      const value = firstItem[key];
      return typeof value === 'number' || !isNaN(parseFloat(value));
    });
  }
}

module.exports = DataProcessor;
```

### src/output/reportGenerator.js
```javascript
/**
 * 報告輸出模組 - 負責產生各種格式的報告
 * 遵循原則: 低耦合 (不依賴具體的資料來源或處理邏輯)
 */

const fs = require('fs');
const path = require('path');

class ReportGenerator {
  /**
   * 初始化報告產生器
   * @param {string} outputDir - 輸出目錄
   */
  constructor(outputDir = 'output') {
    this.outputDir = outputDir;

    // 建立輸出目錄
    if (!fs.existsSync(outputDir)) {
      fs.mkdirSync(outputDir, { recursive: true });
    }
  }

  /**
   * 產生 JSON 報告
   * @param {Array<Object>|Object} data - 要輸出的資料
   * @param {string} filename - 檔案名稱
   * @param {boolean} pretty - 是否格式化輸出
   * @returns {string} 輸出檔案路徑
   */
  generateJsonReport(data, filename, pretty = true) {
    const outputPath = path.join(this.outputDir, filename);

    try {
      const jsonString = pretty
        ? JSON.stringify(data, null, 2)
        : JSON.stringify(data);

      fs.writeFileSync(outputPath, jsonString, 'utf-8');
      return outputPath;
    } catch (error) {
      throw new Error(`產生 JSON 報告時發生錯誤: ${error.message}`);
    }
  }

  /**
   * 產生 CSV 報告
   * @param {Array<Object>} data - 要輸出的資料
   * @param {string} filename - 檔案名稱
   * @returns {string} 輸出檔案路徑
   */
  generateCsvReport(data, filename) {
    const outputPath = path.join(this.outputDir, filename);

    try {
      if (!data || data.length === 0) {
        throw new Error('資料為空,無法產生 CSV');
      }

      // 取得欄位名稱
      const headers = Object.keys(data[0]);
      const csvRows = [];

      // 標題列
      csvRows.push(headers.join(','));

      // 資料列
      for (const item of data) {
        const values = headers.map(header => {
          const value = item[header];
          // 處理包含逗號或引號的值
          if (typeof value === 'string' && (value.includes(',') || value.includes('"'))) {
            return `"${value.replace(/"/g, '""')}"`;
          }
          return value ?? '';
        });
        csvRows.push(values.join(','));
      }

      fs.writeFileSync(outputPath, csvRows.join('\n'), 'utf-8');
      return outputPath;
    } catch (error) {
      throw new Error(`產生 CSV 報告時發生錯誤: ${error.message}`);
    }
  }

  /**
   * 產生文字摘要報告
   * @param {Object} statistics - 統計資訊
   * @param {string} filename - 檔案名稱
   * @returns {string} 輸出檔案路徑
   */
  generateSummaryText(statistics, filename) {
    const outputPath = path.join(this.outputDir, filename);

    try {
      const lines = [];
      lines.push('資料處理摘要報告');
      lines.push('='.repeat(50));
      lines.push('');
      lines.push(`總行數: ${statistics.totalRows || 0}`);
      lines.push(`總欄位數: ${statistics.totalFields || 0}`);
      lines.push('');

      // 遺失值統計
      const missing = statistics.missingValues || {};
      if (Object.keys(missing).length > 0) {
        lines.push('遺失值統計:');
        for (const [field, count] of Object.entries(missing)) {
          lines.push(`  ${field}: ${count}`);
        }
      } else {
        lines.push('無遺失值');
      }
      lines.push('');

      // 數值統計
      if (statistics.numericStats) {
        lines.push('數值欄位統計:');
        for (const [field, stats] of Object.entries(statistics.numericStats)) {
          lines.push(`  ${field}:`);
          lines.push(`    平均: ${stats.avg.toFixed(2)}`);
          lines.push(`    最小: ${stats.min}`);
          lines.push(`    最大: ${stats.max}`);
        }
      }

      fs.writeFileSync(outputPath, lines.join('\n'), 'utf-8');
      return outputPath;
    } catch (error) {
      throw new Error(`產生文字報告時發生錯誤: ${error.message}`);
    }
  }
}

module.exports = ReportGenerator;
```

### src/index.js
```javascript
/**
 * 主程式 - 組織並協調各模組
 * 遵循原則: 關注點分離 (只負責組裝,不包含業務邏輯)
 */

const fs = require('fs');
const path = require('path');

const FileReader = require('./input/fileReader');
const DataValidator = require('./business/dataValidator');
const DataProcessor = require('./business/dataProcessor');
const ReportGenerator = require('./output/reportGenerator');

/**
 * 載入設定檔
 * @param {string} configPath - 設定檔路徑
 * @returns {Object} 設定物件
 */
function loadConfig(configPath = 'config/settings.json') {
  const content = fs.readFileSync(configPath, 'utf-8');
  return JSON.parse(content);
}

/**
 * 主執行流程
 */
async function main() {
  console.log('資料處理系統啟動...\n');

  try {
    // 1. 載入設定
    const config = loadConfig();
    console.log('✓ 設定載入完成');

    // 2. 初始化各模組 (依賴注入)
    const reader = new FileReader(config.input.supportedFormats);
    const processor = new DataProcessor(DataValidator, config.processing);
    const reporter = new ReportGenerator();
    console.log('✓ 模組初始化完成');

    // 3. 讀取資料
    const data = await reader.readFile('data/sample_data.json');
    console.log(`✓ 讀取資料完成: ${data.length} 筆`);

    // 4. 處理資料
    const requiredFields = ['id', 'name', 'value'];
    const processedData = processor.processData(data, requiredFields);
    console.log(`✓ 資料處理完成: ${processedData.length} 筆`);

    // 5. 計算統計
    const statistics = processor.calculateStatistics(processedData);
    console.log('✓ 統計計算完成');

    // 6. 產生報告
    const jsonPath = reporter.generateJsonReport(
      processedData,
      'result.json',
      config.output.pretty
    );
    console.log(`✓ JSON 報告已產生: ${jsonPath}`);

    const csvPath = reporter.generateCsvReport(processedData, 'result.csv');
    console.log(`✓ CSV 報告已產生: ${csvPath}`);

    const summaryPath = reporter.generateSummaryText(statistics, 'summary.txt');
    console.log(`✓ 摘要報告已產生: ${summaryPath}`);

    console.log('\n處理完成!');

  } catch (error) {
    if (error.message.includes('找不到檔案')) {
      console.error(`✗ 檔案錯誤: ${error.message}`);
    } else if (error.message.includes('缺少必要欄位')) {
      console.error(`✗ 驗證錯誤: ${error.message}`);
    } else if (error.message.includes('產生')) {
      console.error(`✗ 輸出錯誤: ${error.message}`);
    } else {
      console.error(`✗ 未預期的錯誤: ${error.message}`);
    }
    process.exit(1);
  }
}

// 執行主程式
if (require.main === module) {
  main();
}

module.exports = { main, loadConfig };
```

### tests/processor.test.js
```javascript
/**
 * 單元測試範例 (使用 Jest)
 * 遵循原則: 測試驅動開發 (TDD)
 */

const DataProcessor = require('../src/business/dataProcessor');
const DataValidator = require('../src/business/dataValidator');

describe('DataProcessor', () => {
  let processor;
  let sampleData;

  beforeEach(() => {
    // 設定測試環境
    const config = {
      removeDuplicates: true,
      fillMissing: true,
      defaultValue: 0
    };
    processor = new DataProcessor(DataValidator, config);

    sampleData = [
      { id: 1, name: 'A', value: 10 },
      { id: 2, name: 'B', value: 20 },
      { id: 3, name: 'C', value: null },
      { id: 4, name: 'D', value: 40 }
    ];
  });

  describe('cleanData', () => {
    test('應該填補遺失值', () => {
      const cleaned = processor.cleanData(sampleData);
      const hasNull = cleaned.some(item => item.value === null);
      expect(hasNull).toBe(false);
    });

    test('應該移除重複資料', () => {
      const duplicateData = [
        { id: 1, name: 'A' },
        { id: 1, name: 'A' },
        { id: 2, name: 'B' }
      ];
      const cleaned = processor.cleanData(duplicateData);
      expect(cleaned.length).toBe(2);
    });

    test('不應修改原始資料', () => {
      const original = [...sampleData];
      processor.cleanData(sampleData);
      expect(sampleData).toEqual(original);
    });
  });

  describe('processData', () => {
    test('缺少必要欄位時應拋出錯誤', () => {
      expect(() => {
        processor.processData(sampleData, ['id', 'missing_column']);
      }).toThrow('缺少必要欄位');
    });

    test('應該回傳處理後的資料', () => {
      const result = processor.processData(sampleData, ['id', 'name', 'value']);
      expect(Array.isArray(result)).toBe(true);
      expect(result.length).toBeGreaterThan(0);
    });
  });

  describe('calculateStatistics', () => {
    test('應該回傳正確的統計結構', () => {
      const stats = processor.calculateStatistics(sampleData);

      expect(stats).toHaveProperty('totalRows');
      expect(stats).toHaveProperty('totalFields');
      expect(stats).toHaveProperty('numericStats');
      expect(stats.totalRows).toBe(4);
    });

    test('應該計算數值統計', () => {
      const stats = processor.calculateStatistics(sampleData);
      expect(stats.numericStats).toHaveProperty('value');
      expect(stats.numericStats.value).toHaveProperty('avg');
      expect(stats.numericStats.value).toHaveProperty('min');
      expect(stats.numericStats.value).toHaveProperty('max');
    });
  });
});
```

### package.json
```json
{
  "name": "data-processor",
  "version": "1.0.0",
  "description": "通用資料處理系統",
  "main": "src/index.js",
  "scripts": {
    "start": "node src/index.js",
    "test": "jest",
    "test:watch": "jest --watch",
    "test:coverage": "jest --coverage"
  },
  "keywords": ["data", "processing", "best-practices"],
  "author": "Your Name",
  "license": "MIT",
  "dependencies": {
    "csv-parser": "^3.0.0"
  },
  "devDependencies": {
    "jest": "^29.0.0"
  },
  "jest": {
    "testEnvironment": "node",
    "coveragePathIgnorePatterns": ["/node_modules/"]
  }
}
```

## 執行方式

### 安裝依賴
```bash
npm install
```

### 執行程式
```bash
npm start
```

### 執行測試
```bash
npm test
```

### 測試覆蓋率
```bash
npm run test:coverage
```

## 設計亮點

1. **ES6+ 語法**: 使用 class, async/await, destructuring 等現代語法

2. **Promise 處理**: 正確處理非同步操作 (async/await)

3. **錯誤分類處理**: 根據錯誤類型提供不同訊息

4. **JSDoc 註解**: 完整的函式文件,IDE 可提供自動完成

5. **模組化設計**: 使用 CommonJS (require/module.exports) 或 ES Modules (import/export)

6. **單元測試**: 使用 Jest,包含 beforeEach, describe, test 等組織方式

7. **不可變性**: 使用 spread operator 避免修改原始資料

## TypeScript 版本差異

如果使用 TypeScript,主要差異為:

```typescript
// src/business/dataProcessor.ts
import { DataValidator } from './dataValidator';

interface ProcessorConfig {
  removeDuplicates: boolean;
  fillMissing: boolean;
  defaultValue: number | string;
}

interface DataItem {
  [key: string]: any;
}

class DataProcessor {
  private validator: typeof DataValidator;
  private config: ProcessorConfig;

  constructor(
    validator: typeof DataValidator = DataValidator,
    config: Partial<ProcessorConfig> = {}
  ) {
    this.validator = validator;
    this.config = {
      removeDuplicates: false,
      fillMissing: false,
      defaultValue: 0,
      ...config
    };
  }

  cleanData(data: DataItem[]): DataItem[] {
    // ... 實作
  }

  processData(data: DataItem[], requiredFields: string[]): DataItem[] {
    // ... 實作
  }
}

export { DataProcessor, ProcessorConfig, DataItem };
```

## 擴充方向

- 加入 Express.js 建立 REST API
- 使用 React/Vue 建立 Web 前端
- 連接資料庫 (MongoDB, PostgreSQL)
- 實作 WebSocket 即時更新
- 加入 Docker 容器化部署
