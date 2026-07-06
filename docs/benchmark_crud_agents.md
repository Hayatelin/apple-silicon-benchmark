# Benchmark Website CRUD — Claude Code Agent Teams Prompt
# 使用方式：在 Claude Code 中輸入 → `/read benchmark_crud_agents.md` 並按下 Enter

---

## 📁 工作目錄與目標檔案

```
工作目錄：C:\Users\victor\Downloads\NsysuCS\RobotPprocessAutomation\benchmark\
目標檔案：apple_silicon_benchmark.html（單一自包含 HTML，64 顆晶片資料庫）
```

---

## 🎯 任務總覽

這個網站是一個**單一 HTML 檔案**的晶片效能比較網站，資料直接嵌在 JS 的 `const D=[...]` 陣列中。你的任務是為它建立一套完整的 **CRUD 管理系統**，讓 Victor 可以透過 GUI 新增/編輯/刪除晶片資料，並即時反映在網站上。

CRUD 系統包含三個產出：
1. **`crud_panel.html`** — 獨立的資料管理面板（在瀏覽器中操作）
2. **`sync_tool.py`** — Python CLI 工具，將 crud_panel 的修改寫回 `apple_silicon_benchmark.html`
3. **`crud_server.py`** — 本地 FastAPI server（`localhost:8765`），讓 crud_panel 可以直接呼叫 API 修改主檔

---

## 🧠 Agent 架構

共 **8 個 Agent**，分工如下：

---

### 🔱 Agent Victor（我的分身 · 總指揮）

**職責：**
- 全程監督所有 Agent 的進度與品質
- 主動詢問其他 Agent：「為什麼這樣設計？」「這個原理是什麼？」
- 在任何 Agent 遇到錯誤時，召集相關 Agent 開會討論解決方案
- **每個 Phase 完成後，由 Victor 親自審查所有產出，確認無誤後才能進入下一 Phase**
- Victor 不問 Victor（人類），只在內部討論後自行決定

**審查標準：**
- 功能完整性（CRUD 四大操作全部可用）
- 資料一致性（修改後主檔 D 陣列格式不能損壞）
- UI 可用性（中文介面，操作流暢）
- 錯誤處理（非法輸入、網路斷線、格式錯誤均有提示）

---

### 🔍 Agent Auditor（資料架構分析師）

**職責：** 深度解析 `apple_silicon_benchmark.html` 的現有資料結構

**輸出檔案（唯寫）：** `audit_report.json`

**工作內容：**
1. 解析 `const D=[...]` 陣列，提取所有欄位名稱與型別
2. 統計每顆晶片的欄位覆蓋率（null / 數值 / 字串）
3. 記錄所有 type 類別（base/pro/max/ultra/mobile/win-arm/win-intel/win-amd/gpu-nvidia/intel）
4. 記錄所有欄位的 `*S` 可信度標記格式（✅ ★ ~）
5. 輸出完整的 JSON schema 供其他 Agent 參考

```json
// audit_report.json 格式範例
{
  "total_chips": 64,
  "fields": ["name","gen","type","cpuC","gpuC","sc","scS","mc","mcS",...],
  "types": ["base","pro","max","ultra","mobile","win-arm","win-intel","win-amd","gpu-nvidia","intel"],
  "coverage": { "sc": {"filled":46,"null":2,"total":48}, ... },
  "schema": {
    "name": "string|required",
    "gen": "number|required",
    "type": "enum|required",
    "sc": "number|nullable",
    "scS": "enum:✅,★,~,—|required_if_sc"
  }
}
```

---

### 🎨 Agent UX（前端 UI 設計師）

**職責：** 設計並實作 `crud_panel.html`

**輸出檔案（唯寫）：** `crud_panel.html`

**讀取：** `audit_report.json`（唯讀）

**UI 規格：**

```
整體風格：深色主題，與主站一致（#0f0f14 背景，紫色/藍色 accent）
語言：繁體中文介面
字型：Inter + Space Mono（Google Fonts）

佈局（三欄式）：
┌─────────────────────────────────────────────────┐
│  🔍 搜尋列  │  篩選：type▼  gen▼  │  ＋新增晶片  │
├─────────────┬───────────────────────────────────┤
│  晶片列表   │  編輯面板（右側）                   │
│  （左欄）   │  ┌─────────────────────────────┐  │
│  滾動式表格 │  │ 基本資訊區塊                  │  │
│  顯示：     │  │ CPU效能區塊                  │  │
│  name       │  │ GPU效能區塊                  │  │
│  type badge │  │ LLM推論區塊                  │  │
│  gen        │  │ 規格區塊                     │  │
│  CB2024 SC  │  │                             │  │
│  ✏️  🗑️    │  │  [儲存]  [取消]  [刪除]      │  │
└─────────────┴─────────────────────────────────┘
```

**功能清單：**
- **列表**：分頁顯示（每頁 20 顆），支援按 name/sc/mc/r23mc 排序
- **搜尋**：即時模糊搜尋 name
- **篩選**：依 type、gen 篩選
- **新增**：彈出 Modal，填寫所有欄位，帶有欄位說明 tooltip
- **編輯**：點擊列表項目，右側顯示完整編輯表單
- **刪除**：需二次確認對話框
- **可信度標記**：每個數值欄位旁邊有下拉選 `✅ ★ ~ —`
- **匯出按鈕**：將修改後的 D 陣列複製到剪貼板，或呼叫 sync API
- **即時預覽**：編輯時右下角顯示該晶片在主站的 JSON 物件預覽

---

### ⚙️ Agent Backend（API 後端工程師）

**職責：** 實作 `crud_server.py` FastAPI server

**輸出檔案（唯寫）：** `crud_server.py`、`requirements_crud.txt`

**讀取：** `audit_report.json`（唯讀）

**API 規格：**

```
BASE URL: http://localhost:8765

端點清單：
GET    /chips          → 回傳所有晶片列表（帶 index）
GET    /chips/{index}  → 回傳單顆晶片完整資料
POST   /chips          → 新增晶片（自動附加到 D 陣列尾端）
PUT    /chips/{index}  → 更新指定 index 的晶片
DELETE /chips/{index}  → 刪除指定 index 的晶片
POST   /chips/reorder  → 重新排序（拖曳用）
GET    /backup         → 下載原始 html 備份（時戳命名）
POST   /validate       → 驗證晶片 JSON 格式是否符合 schema
GET    /stats          → 回傳覆蓋率統計
```

**實作細節：**
- 修改前自動建立 backup（`apple_silicon_benchmark.backup.{timestamp}.html`）
- 使用 regex 精確定位並替換 `const D=[...]` 區塊
- CORS 開啟，允許 `localhost` 所有 port
- 所有修改操作回傳 `{success, message, chip_count, timestamp}`
- 每次寫入前驗證 D 陣列 JS 語法正確性（用 subprocess 跑 node -e）

---

### 🔧 Agent Sync（CLI 同步工具工程師）

**職責：** 實作 `sync_tool.py` 獨立命令列工具

**輸出檔案（唯寫）：** `sync_tool.py`

**讀取：** `audit_report.json`（唯讀）

**CLI 指令規格：**

```bash
# 列出所有晶片（帶 index）
python sync_tool.py list

# 搜尋晶片
python sync_tool.py search "M5"

# 顯示單顆晶片完整資料
python sync_tool.py show 62

# 新增晶片（互動式輸入）
python sync_tool.py add

# 從 JSON 檔新增
python sync_tool.py add --from chip_data.json

# 編輯指定欄位
python sync_tool.py edit 62 --field sc --value 208 --confidence ✅

# 刪除晶片（需輸入 chip name 確認）
python sync_tool.py delete 62

# 覆蓋率報告
python sync_tool.py report

# 備份
python sync_tool.py backup

# 還原備份
python sync_tool.py restore --file apple_silicon_benchmark.backup.20260411.html

# 驗證 HTML 內 D 陣列語法
python sync_tool.py validate
```

---

### 🧪 Agent QA（品質保證工程師）

**職責：** 對所有產出進行端到端測試

**輸出檔案（唯寫）：** `qa_report.md`

**測試範圍：**

```
Phase 1 — 靜態驗證
□ audit_report.json 格式正確，64 顆晶片全部解析
□ crud_panel.html 可在瀏覽器開啟，無 console error
□ crud_server.py 語法正確，import 無誤
□ sync_tool.py 語法正確

Phase 2 — 功能測試（需啟動 crud_server.py）
□ GET /chips 回傳 64 顆
□ POST /chips 新增測試晶片 → 確認出現在 D 陣列
□ PUT /chips/{index} 修改 sc 值 → 確認寫回 html
□ DELETE /chips/{index} 刪除測試晶片 → 確認從 D 陣列移除
□ POST /validate 驗證合法/非法資料各一筆
□ GET /backup 下載備份，確認 html 完整性

Phase 3 — 壓力測試
□ 連續修改 10 次，每次驗證 chip_count 正確
□ 模擬非法 JSON（缺少 name 欄位），確認 server 回傳 422
□ 直接在 html 中驗證 JS 語法：node -e "eval(D_array_content)"

Phase 4 — 整合測試
□ 從 crud_panel.html 點選晶片 → 編輯 → 儲存 → 確認主站即時更新
□ sync_tool.py validate → 確認通過
□ 備份還原完整流程
```

---

### 🌐 Agent Researcher（網路資料採集員）

**職責：** 從網路取得晶片 benchmark 數據，整理成符合 D 陣列 schema 的格式，再交給 Backend/Sync 寫入

**輸出檔案（唯寫）：** `researcher_tool.py`、`research_cache/`（本地快取）

**讀取：** `audit_report.json`（唯讀）、`apple_silicon_benchmark.html`（唯讀）

**資料來源優先序：**

```
1. nanoreview.net     → Cinebench 2024 SC/MC、R23 SC/MC（可信度 ★）
2. topcpu.net         → Cinebench R23 比較數據（可信度 ★）
3. 3dmark.com         → Steel Nomad Lite、Solar Bay、Wild Life Extreme（可信度 ★）
4. notebookcheck.net  → TDP、RAM、製程、發布年（可信度 ★）
5. 推算值             → 來自相似晶片線性推估（可信度 ~）
```

**CLI 指令規格：**

```bash
# 搜尋所有來源，印出找到的原始數據
python researcher_tool.py search "M6 Pro"

# 從指定來源抓取（nanoreview / topcpu / 3dmark / notebookcheck）
python researcher_tool.py fetch nanoreview "apple-m6-pro"

# 列出目前支援的資料來源及 URL 模板
python researcher_tool.py sources

# 產生符合 schema 的 JSON 草稿（含信心度建議，人工審查後再提交）
python researcher_tool.py suggest "M6 Pro"

# 完整流程：搜尋 → 格式化 → 驗證 → 呼叫 POST /chips 新增
python researcher_tool.py submit "M6 Pro"

# 更新現有晶片（搜尋 → 格式化 → 呼叫 PUT /chips/{index}）
python researcher_tool.py update 61 "M5 Pro"

# 檢查所有晶片是否有缺漏欄位，並列出哪些可以從網路補充
python researcher_tool.py audit-missing

# 清除本地快取
python researcher_tool.py clear-cache
```

**可信度判斷規則：**

```
來源有截圖 / Victor 確認    → ✅  （Researcher 不能主動標記，需等 Victor 審查）
nanoreview / topcpu 有數值  → ★
只有單一來源或間接引用       → ~
找不到資料                   → — （null）
```

**Victor 審查重點：**
- 新增前必須印出 `suggest` 的 JSON 草稿讓 Victor 確認
- 來源 URL 必須記錄在 `research_cache/{chip_slug}.json` 中供日後查驗
- 若多個來源數值差異 > 10%，必須標記 `~` 而非 `★` 並記錄差異

---

### 📝 Agent Docs（文件工程師）

**職責：** 撰寫完整操作說明

**輸出檔案（唯寫）：** `CRUD_README.md`

**內容規格：**
- 環境安裝（Python 3.11+、pip install、Node.js）
- 啟動步驟（兩種模式：GUI mode / CLI mode）
- 每個 API 端點的使用範例（curl + Python requests）
- 可信度標記說明（✅/★/~/—）
- 欄位說明對照表（所有 D 陣列欄位的中文說明）
- 常見問題 FAQ（5 題以上）
- 備份還原 SOP

---

## 📋 執行 Phase 計畫

```
Phase 0：環境確認（Victor + Auditor）
  → Auditor 解析 apple_silicon_benchmark.html
  → 產出 audit_report.json
  → Victor 審查：欄位數量正確？Schema 完整？

Phase 1：後端建立（Backend + Sync 同時進行）
  → Backend 實作 crud_server.py
  → Sync 實作 sync_tool.py
  → Victor 審查：API 端點全部存在？語法正確？

Phase 2：前端建立（UX）
  → UX 實作 crud_panel.html
  → Victor 審查：三欄佈局？可信度下拉？即時預覽？

Phase 3：整合測試（QA）
  → QA 執行全部測試（4 個 Phase）
  → Victor 審查：qa_report.md 全部 ✅？有失敗項目則召集相關 Agent 修復

Phase 4：文件（Docs）
  → Docs 撰寫 CRUD_README.md
  → Victor 審查：步驟是否能讓 Victor（人類）一步一步跟著做？

Phase 5：最終驗收（Victor）
  → 啟動 server、開啟 crud_panel，完整走一遍 CRUD 流程
  → 產出最終驗收報告

Phase 6：網路資料更新（Researcher + Victor）
  → Victor 告知目標晶片名稱（如「M6 Pro」「RTX 5090 Desktop」）
  → Researcher 執行 suggest，印出 JSON 草稿與來源 URL
  → Victor 審查可信度標記是否合理
  → Researcher 執行 submit 或 update 寫入
  → sync_tool.py validate 確認語法正確
```

---

## ⚠️ 全域規則（所有 Agent 必須遵守）

```
1. 檔案所有權：每個 Agent 只能寫入自己負責的檔案，其他檔案唯讀
   - Auditor    → audit_report.json
   - UX         → crud_panel.html
   - Backend    → crud_server.py, requirements_crud.txt
   - Sync       → sync_tool.py
   - QA         → qa_report.md
   - Docs       → CRUD_README.md
   - Researcher → researcher_tool.py, research_cache/*.json
   - Victor     → victor_review_log.md（審查記錄）

2. 就算有錯誤發生也不能簡化任務，請 Agent Victor 召集相關 Agent 討論解決方案，
   能不能進入下一個 Phase 全權由 Agent Victor 仔細審視並檢查後決定，不要問 Victor（人類），
   我只想看最終成果。

3. 所有對 apple_silicon_benchmark.html 的修改，必須先備份再操作

4. D 陣列的 JS 語法必須在每次修改後用 node 驗證：
   node -e "const D=$(extracted_D_array); console.log('chips:',D.length)"

5. 數值欄位旁必須同步更新對應的 *S 欄位（例如改 sc 時同步改 scS）

6. 可信度標記規範：
   ✅ = Victor 親自截圖確認
   ★  = 媒體/topcpu/nanoreview 確認
   ~  = 估算值
   —  = 無資料（null）

7. crud_panel.html 不能依賴外部 CDN 以外的資源（Google Fonts 除外）

8. crud_server.py 所有路由必須有 try/except，錯誤回傳 HTTP 4xx/5xx + JSON 錯誤訊息

9. 所有程式碼使用繁體中文註解，變數名稱使用英文
```

---

## 🚀 給 Claude Code 的啟動指令

在 Claude Code 終端機中執行：

```
請讀取並執行以下 Agent Teams 任務。
目標：為 apple_silicon_benchmark.html 建立完整 CRUD 管理系統。
工作目錄：C:\Users\victor\Downloads\NsysuCS\RobotPprocessAutomation\benchmark\

立即啟動所有 Agent，從 Phase 0 開始執行。
Agent Victor 全程監督，每個 Phase 由 Victor 審查後才能繼續。
就算有錯誤發生也不能簡化任務，請 Agent Victor 召集相關 Agent 討論解決方案，
能不能進入下一個 Phase 全權由 Agent Victor 仔細審視並檢查後決定，不要問 Victor（人類），我只想看最終成果。
```

---

## 📂 預期最終產出清單

```
benchmark/
├── apple_silicon_benchmark.html          ← 主站（只有 Backend/Sync 透過 API 修改）
├── crud_panel.html                       ← GUI 管理面板（瀏覽器開啟）
├── crud_server.py                        ← FastAPI 後端 (localhost:8765)
├── sync_tool.py                          ← CLI 同步工具
├── researcher_tool.py                    ← 網路資料採集工具（新增）
├── requirements_crud.txt                 ← Python 依賴 (fastapi uvicorn requests bs4 etc.)
├── audit_report.json                     ← 資料結構分析報告
├── qa_report.md                          ← 測試報告
├── CRUD_README.md                        ← 完整操作說明
├── victor_review_log.md                  ← Victor 審查記錄
├── backups/
│   └── apple_silicon_benchmark.backup.{timestamp}.html
└── research_cache/
    └── {chip-slug}.json                  ← 每顆晶片的搜尋結果與來源 URL 快取
```
