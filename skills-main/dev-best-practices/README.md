# Development Best Practices Skill

## 概述

這是一個通用的軟體開發最佳實踐 skill,整合了跨語言適用的程式設計原則和架構模式。無論你使用 Python、JavaScript、Java、C#、Go 或任何其他程式語言,都能應用這些原則來建構高品質、易維護的專案。

## 何時使用這個 Skill

當你在進行以下任務時,Claude Code 會自動載入並應用這些最佳實踐:

- 🏗️ **開發新專案**: 需要規劃專案架構和模組分層
- 🔧 **重構現有程式碼**: 改善程式碼結構和可維護性
- 📝 **Code Review**: 審查程式碼品質和設計模式
- 🐛 **修復 Bug**: 確保修復符合最佳實踐
- 📚 **學習軟體架構**: 了解模組化設計原則

## 核心原則

### 1. 關注點分離 (Separation of Concerns)
將程式功能按職責分層,每層專注單一職責:
- **Input Layer** (輸入層): 資料讀取
- **Business Logic** (業務邏輯層): 核心演算法
- **Output Layer** (輸出層): 資料輸出
- **Presentation Layer** (展示層): 使用者介面

### 2. 高內聚、低耦合 (High Cohesion, Low Coupling)
- **高內聚**: 模組內的功能緊密相關
- **低耦合**: 模組間依賴最小化

### 3. 明確的錯誤處理 (Exception Handling)
- 捕捉特定的例外類型,不要全抓
- 在正確的層級處理錯誤
- 提供友善的錯誤訊息

### 4. 單一職責原則 (Single Responsibility)
每個函式/類別應該只做一件事,並做好它

### 5. 設定外部化 (Configuration Management)
不要把設定值寫死在程式碼裡,使用設定檔或環境變數

### 6. 依賴注入 (Dependency Injection)
從外部傳入依賴物件,而非在內部創建

### 7. 測試驅動開發 (Test-Driven Development)
先寫測試,再寫實作,確保程式碼品質

## 檔案結構

```
dev-best-practices/
├── SKILL.md              # 主要指南 (完整最佳實踐說明)
├── README.md             # 本檔案
└── examples/             # 多語言範例
    ├── python_example.md
    └── javascript_example.md
```

## 使用方式

### 在 Claude Code 中使用

這個 skill 會在以下情境自動觸發:

```bash
# 建立新專案時
"幫我建立一個資料處理專案,使用最佳實踐架構"

# 重構程式碼時
"重構這個檔案,套用模組化設計原則"

# Code Review 時
"審查這段程式碼,檢查是否符合最佳實踐"
```

### 手動參考

你也可以直接閱讀 [SKILL.md](SKILL.md) 來學習所有原則,或查看 `examples/` 目錄中的語言特定範例。

## 範例專案

### Python 範例
完整的 Python 專案架構範例,展示:
- 資料輸入/輸出模組分離
- 業務邏輯封裝
- 完整的錯誤處理
- pytest 單元測試
- 型別提示 (type hints)
- 設定檔管理

詳見: [examples/python_example.md](examples/python_example.md)

### JavaScript/TypeScript 範例
Node.js 專案架構範例,展示:
- ES6+ 模組化設計
- Promise/async-await 處理
- Jest 測試框架
- JSDoc 文件註解
- CommonJS 與 ES Modules
- TypeScript 型別定義

詳見: [examples/javascript_example.md](examples/javascript_example.md)

## 專案檢查清單

使用以下清單檢查你的專案品質:

### ✅ 架構設計
- [ ] 是否按照職責分層?
- [ ] 模組是否高內聚、低耦合?
- [ ] 是否避免循環依賴?

### ✅ 程式碼品質
- [ ] 函式是否遵循單一職責?
- [ ] 命名是否清晰易懂?
- [ ] 是否避免重複程式碼?

### ✅ 錯誤處理
- [ ] 是否捕捉特定例外類型?
- [ ] 錯誤訊息是否友善?
- [ ] 是否在正確層級處理?

### ✅ 測試
- [ ] 核心邏輯是否有單元測試?
- [ ] 測試覆蓋率是否達標?
- [ ] 是否測試邊界情況?

### ✅ 文件
- [ ] 是否有 README?
- [ ] 複雜邏輯是否有註解?
- [ ] API 是否有文件?

## 語言支援

這個 skill 的原則適用於所有主流程式語言:

- ✅ Python
- ✅ JavaScript / TypeScript
- ✅ Java
- ✅ C# / .NET
- ✅ Go
- ✅ Ruby
- ✅ PHP
- ✅ Swift / Kotlin
- ✅ Rust / C++

每種語言都有其特定的實作細節,但核心原則保持一致。

## 進階主題

當你熟悉基礎原則後,可以探索:

- **設計模式**: Factory, Strategy, Observer, Singleton 等
- **SOLID 原則**: 物件導向設計的五大原則
- **Clean Architecture**: 六角架構、洋蔥架構
- **領域驅動設計** (DDD): 複雜業務邏輯的建模方式
- **微服務架構**: 大型系統的模組化設計

## 貢獻

如果你有其他語言的範例或最佳實踐建議,歡迎新增到 `examples/` 目錄中。

## 授權

MIT License

## 維護者

本 skill 基於業界通用的軟體工程最佳實踐,整合了來自各大科技公司的 Style Guide 和設計原則。

---

**記住**: 好的程式碼不是一次寫成的,而是透過持續重構和改進達成的。這些原則是指引,而非鐵律。根據專案規模和需求靈活應用! 🚀
