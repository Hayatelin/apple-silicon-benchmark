# Apple Silicon Benchmark

[English README](README.md)

一個互動式、單一 HTML 檔案的 Apple Silicon 晶片效能比較網站，搭配一套小型的 FastAPI CRUD 後台與 CLI 工具，用來維護底層資料集。

## 這是什麼

- **64 顆晶片**（Apple M1–M5 base/Pro/Max/Ultra、A 系列行動晶片，以及作為對照組的 Windows ARM/Intel/AMD 筆電、NVIDIA GPU、舊款 Intel MacBook Pro），共 **33 個資料欄位**（CPU/GPU 跑分、記憶體頻寬、TDP、製程節點、電晶體數量、LLM 推論速度等）。
- 每個數值欄位都附帶一個可信度標記，讓你知道這個數字有多可靠：
  - `✅` — 由維護者親自截圖確認
  - `★` — 來自 NanoReview / NotebookCheck 等第三方媒體評測
  - `~` — 估算值（例如透過換算比例，從相關跑分推算而來）
  - `—` — 無資料（null）
  - `n/a` — 此指標不適用於該晶片類型

## Live Demo

不需要啟動任何伺服器。直接用瀏覽器開啟 `apple_silicon_benchmark.html` 即可（雙擊檔案，或用 `file://` 開啟）。所有資料都以 JavaScript 陣列的形式內嵌在頁面中——沒有建置步驟，瀏覽網站也不需要任何外部 API。

## 資料管理：FastAPI CRUD 後台

`crud_server.py` 是一個小型的 FastAPI 應用程式（預設：`http://localhost:8765`），讓你可以透過程式化方式或搭配的 `crud_panel.html` GUI 面板編輯晶片資料集，不需要手動修改 `apple_silicon_benchmark.html` 裡的 JS 陣列。

每次寫入操作都會：
1. 動作前先在 `backups/` 建立目前 HTML 檔案的時戳備份。
2. 從記憶體中的晶片列表重新產生 `const D=[...]` 陣列。
3. 寫入前先用 `node -e` 驗證產生的 JavaScript 語法是否正確。
4. 只有驗證通過才會把新的 HTML 寫回磁碟。

### API 端點

| 方法 | 路徑 | 說明 |
|---|---|---|
| GET | `/chips` | 取得所有晶片列表，每筆資料附帶其陣列 index |
| GET | `/chips/{index}` | 取得單一晶片的完整資料 |
| POST | `/chips` | 新增一顆晶片到資料集尾端 |
| PUT | `/chips/{index}` | 以指定 index 覆寫該筆晶片資料 |
| DELETE | `/chips/{index}` | 刪除指定 index 的晶片 |
| POST | `/chips/reorder` | 依照給定的完整 index 排列重新排序晶片（例如拖曳排序介面用） |
| GET | `/backup` | 下載目前 HTML 的最新時戳備份 |
| POST | `/validate` | 驗證晶片 JSON 物件是否符合 schema，但不寫入任何內容 |
| GET | `/stats` | 取得整個資料集的欄位覆蓋率與類型分佈統計 |

伺服器啟動後，可在 `http://localhost:8765/docs` 使用互動式 API 文件（FastAPI 內建的 Swagger UI）。

### 啟動伺服器

```bash
pip install -r requirements_crud.txt
python crud_server.py
```

伺服器會在 `http://0.0.0.0:8765` 啟動。接著用瀏覽器開啟 `crud_panel.html` 即可使用 GUI，或直接用 `curl`/`requests` 呼叫上述端點。

## CLI 工具

### `sync_tool.py` — 資料集 CLI 工具

一個獨立的命令列工具，不需要啟動 API 伺服器即可查詢與編輯晶片資料集。它直接讀寫 `apple_silicon_benchmark.html`，使用與 API 相同的「備份 + Node.js 語法驗證」安全流程。

指令：`list`、`search <關鍵字>`、`show <index>`、`add`（互動式輸入或 `--from <json 檔案>`）、`edit <index> --field <欄位> --value <值> [--confidence <標記>]`、`delete <index>`、`report`（欄位覆蓋率報告）、`backup`、`restore --file <備份檔>`、`validate`。

### `researcher_tool.py` — 資料採集 CLI 工具

一個從第三方來源（NanoReview、TopCPU，以及透過 DuckDuckGo 輔助搜尋）抓取跑分數據的 CLI 工具，將結果整理成符合 schema 的 JSON 草稿，供人工審查後再提交到 CRUD API。多個來源的數值欄位會被合併；若不同來源的數值差異超過 10%，該欄位會自動降級為 `~`（估算值）可信度標記，並記錄衝突細節。

指令：`sources`（列出支援的資料來源）、`fetch <來源> <slug>`、`search <晶片名稱>`、`suggest <晶片名稱>`（產生可審查的 JSON 草稿，快取於 `research_cache/`）、`submit <晶片名稱>`（suggest → 驗證 → `POST /chips`）、`update <index> <晶片名稱>`（suggest → `PUT /chips/{index}`）、`audit-missing`（列出可從網路補齊欄位的晶片）、`clear-cache`。

`submit`/`update`/`audit-missing` 指令需要 `crud_server.py` 正在執行，因為這些指令會呼叫 API。

## 資料來源說明

根據網頁內的圖例說明：跑分數據來自三種管道混合而成——(a) 維護者親自截圖確認的數值、(b) 第三方跑分彙整網站與媒體評測（NanoReview、NotebookCheck 等）、(c) 透過已記錄的換算比例從相關跑分推算的估算值（例如 Cinebench R15 以 R23 ÷ 6.5 概算）。每個欄位的可信度標記（見上）會告訴你它屬於哪一種。目前沒有單一的權威批次資料來源——個別項目如何被採集與更新，請參考上面的 CLI 工具說明。

## 環境需求

- Python 3.11+（執行 `crud_server.py`、`sync_tool.py`、`researcher_tool.py`）
- Node.js 14+（CRUD 後台/CLI 用來在寫入前驗證 JS 陣列語法）
- 現代瀏覽器（開啟主頁面與 `crud_panel.html`）

## Screenshots

<!-- TODO: Victor 補圖 -->

## License

MIT — 詳見 [LICENSE](LICENSE)。
