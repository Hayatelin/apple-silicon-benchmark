# Apple Silicon Benchmark — CRUD 管理系統操作說明

本文件說明如何使用 CRUD 管理系統對 `apple_silicon_benchmark.html` 內的晶片資料進行新增、編輯、刪除操作。

---

## 目錄

1. [環境需求](#1-環境需求)
2. [安裝步驟](#2-安裝步驟)
3. [啟動方式](#3-啟動方式)
4. [GUI 模式（crud_panel.html）](#4-gui-模式crud_panelhtml)
5. [CLI 模式（sync_tool.py）](#5-cli-模式sync_toolpy)
6. [API 端點說明](#6-api-端點說明)
7. [可信度標記說明](#7-可信度標記說明)
8. [欄位說明對照表](#8-欄位說明對照表)
9. [備份還原 SOP](#9-備份還原-sop)
10. [常見問題 FAQ](#10-常見問題-faq)

---

## 1. 環境需求

| 軟體 | 版本需求 | 說明 |
|------|----------|------|
| Python | 3.11 以上 | 執行後端 API 伺服器與 CLI 工具 |
| Node.js | 14 以上 | 驗證 D 陣列 JS 語法 |
| 現代瀏覽器 | Chrome/Edge/Firefox 最新版 | 開啟 GUI 管理面板 |

---

## 2. 安裝步驟

### 安裝 Python 依賴

```bash
# 進入專案目錄
cd "C:\Users\victor\Downloads\SideProject\apple_silicon_benchmark"

# 安裝依賴套件
pip install -r requirements_crud.txt
```

`requirements_crud.txt` 內容：
```
fastapi>=0.111.0
uvicorn[standard]>=0.29.0
pydantic>=2.7.0
```

### 確認 Node.js 可用

```bash
node --version
# 應輸出 v14.x 以上版本
```

---

## 3. 啟動方式

### GUI 模式（推薦）

**步驟 1：** 啟動後端 API 伺服器

```bash
# Windows
set PYTHONIOENCODING=utf-8
python crud_server.py

# macOS/Linux
PYTHONIOENCODING=utf-8 python crud_server.py
```

伺服器啟動後會顯示：
```
INFO:     Uvicorn running on http://0.0.0.0:8765
```

**步驟 2：** 在瀏覽器開啟管理面板

```
直接雙擊 crud_panel.html 檔案
或在瀏覽器輸入：file:///C:/Users/victor/Downloads/SideProject/apple_silicon_benchmark/crud_panel.html
```

面板右上角的狀態指示燈變為綠色 `API 連線中` 表示連線成功。

### CLI 模式（輕量操作）

無需啟動伺服器，直接使用命令列：

```bash
python sync_tool.py <指令> [選項]
```

---

## 4. GUI 模式（crud_panel.html）

### 介面說明

```
┌────────────────────────────────────────────────────────────┐
│  🔍 搜尋列  │  篩選：type▼  gen▼  │  ＋新增晶片  │ 📋 ⬆ │
├────────────┬──────────────────────────────────┬────────────┤
│  晶片列表  │  編輯面板                         │ JSON 預覽  │
│  （左欄）  │  基本資訊 / CPU 效能 / GPU 效能  │            │
│  每頁 20 顆│  LLM 推論 / 規格                 │  即時更新  │
│  可排序    │  [💾 儲存] [取消] [🗑 刪除]       │            │
└────────────┴──────────────────────────────────┴────────────┘
```

### 操作流程

#### 查詢晶片
- 在頂部搜尋欄輸入名稱關鍵字（即時模糊搜尋）
- 使用「類型」下拉篩選 base/pro/max 等類型
- 使用「世代」下拉篩選 M1~M5 世代
- 點擊「名稱/SC/MC/R23 MC」按鈕切換排序方式

#### 編輯晶片
1. 在左側列表點擊欲編輯的晶片
2. 右側出現完整編輯表單
3. 修改各欄位（數值旁有可信度下拉選單）
4. 右下角 JSON 預覽即時更新
5. 點擊「💾 儲存」確認修改

#### 新增晶片
1. 點擊頂部「＋ 新增晶片」
2. 在彈出的 Modal 填寫所有欄位（帶 `*` 為必填）
3. 每個欄位旁有 `?` 圖示說明欄位用途
4. 點擊「新增晶片」完成

#### 刪除晶片
1. 選取晶片後點擊「🗑 刪除」，或直接點擊列表上的垃圾桶圖示
2. 確認對話框中確認操作
3. 系統自動備份後執行刪除

#### 匯出資料
- **📋 複製 D[]**：將修改後的 D 陣列複製到剪貼板
- **⬆ 同步主檔**：每次 CRUD 操作已即時寫入主檔，此按鈕為狀態確認

---

## 5. CLI 模式（sync_tool.py）

### 完整指令清單

```bash
# 列出所有晶片（帶 index）
python sync_tool.py list

# 搜尋晶片（模糊比對名稱）
python sync_tool.py search "M5"
python sync_tool.py search "RTX"

# 顯示單顆晶片完整資料
python sync_tool.py show 62

# 新增晶片（互動式輸入）
python sync_tool.py add

# 從 JSON 檔案新增晶片
python sync_tool.py add --from chip_data.json

# 編輯指定欄位（同步更新可信度）
python sync_tool.py edit 62 --field sc --value 208 --confidence ✅
python sync_tool.py edit 62 --field lnote --value "最新旗艦"

# 刪除晶片（需輸入 chip name 確認）
python sync_tool.py delete 62

# 顯示欄位覆蓋率報告
python sync_tool.py report

# 手動備份
python sync_tool.py backup

# 還原備份
python sync_tool.py restore --file apple_silicon_benchmark.backup.20260411_120000.html

# 驗證 HTML 內 D 陣列語法
python sync_tool.py validate
```

### JSON 檔案新增範例（chip_data.json）

```json
{
  "name": "M6 (10-GPU)",
  "gen": 6,
  "type": "base",
  "cpuC": "4S+6P",
  "gpuC": 10,
  "sc": 250,
  "scS": "★",
  "mc": 1400,
  "mcS": "★",
  "r23sc": 2600,
  "r23scS": "★",
  "r23mc": 18000,
  "r23mcS": "★",
  "snl": null,
  "snlS": "—",
  "sb": null,
  "sbS": "—",
  "wle": null,
  "wleS": "—",
  "cb24g": null,
  "cb24gS": "—",
  "bw": 180,
  "ram": 32,
  "proc": "2nm N2",
  "tdp": 30,
  "trans": 35,
  "tops": 50,
  "rel": 2026,
  "llm": 45,
  "ltag": "lf",
  "lnote": "假設規格，待確認"
}
```

---

## 6. API 端點說明

**基底 URL：** `http://localhost:8765`

**互動式 API 文件：** `http://localhost:8765/docs`

### GET /chips

取得所有晶片列表（帶 index）

```bash
curl http://localhost:8765/chips
```

```python
import requests
resp = requests.get("http://localhost:8765/chips")
data = resp.json()
print(f"共 {data['chip_count']} 顆晶片")
chips = data['chips']  # list，每個元素帶 index 欄位
```

### GET /chips/{index}

取得單顆晶片完整資料

```bash
curl http://localhost:8765/chips/62
```

```python
resp = requests.get("http://localhost:8765/chips/62")
chip = resp.json()['chip']
print(chip['name'], chip['sc'])
```

### POST /chips

新增晶片（附加到 D 陣列尾端）

```bash
curl -X POST http://localhost:8765/chips \
  -H "Content-Type: application/json" \
  -d @chip_data.json
```

```python
import json
with open("chip_data.json") as f:
    chip = json.load(f)
resp = requests.post("http://localhost:8765/chips", json=chip)
print(resp.json()['message'])
```

### PUT /chips/{index}

更新指定晶片

```bash
curl -X PUT http://localhost:8765/chips/62 \
  -H "Content-Type: application/json" \
  -d @updated_chip.json
```

```python
chip_data = { ... }  # 完整晶片資料（所有欄位）
resp = requests.put("http://localhost:8765/chips/62", json=chip_data)
print(resp.json()['message'])
```

### DELETE /chips/{index}

刪除指定晶片

```bash
curl -X DELETE http://localhost:8765/chips/62
```

```python
resp = requests.delete("http://localhost:8765/chips/62")
print(resp.json()['message'])
```

### POST /chips/reorder

重新排序晶片（拖曳排序用）

```bash
curl -X POST http://localhost:8765/chips/reorder \
  -H "Content-Type: application/json" \
  -d '{"indices": [0, 1, 2, ...]}'
```

```python
# indices 為 0 到 N-1 的完整排列
resp = requests.post("http://localhost:8765/chips/reorder",
                     json={"indices": new_order})
```

### GET /backup

下載備份（時戳命名）

```bash
curl -o my_backup.html http://localhost:8765/backup
```

```python
resp = requests.get("http://localhost:8765/backup")
with open("my_backup.html", "wb") as f:
    f.write(resp.content)
```

### POST /validate

驗證晶片資料格式

```bash
curl -X POST http://localhost:8765/validate \
  -H "Content-Type: application/json" \
  -d '{"name":"test","gen":5,"type":"base","cpuC":"4P","gpuC":10,"bw":100,"ram":16,"proc":"3nm","tdp":20,"trans":10,"tops":38,"rel":2025,"llm":20}'
```

```python
chip = { ... }
resp = requests.post("http://localhost:8765/validate", json=chip)
result = resp.json()
if result['valid']:
    print("驗證通過")
else:
    print("錯誤：", result['errors'])
```

### GET /stats

取得欄位覆蓋率統計

```bash
curl http://localhost:8765/stats
```

```python
resp = requests.get("http://localhost:8765/stats")
stats = resp.json()
print("SC 填充率：", stats['field_coverage']['sc']['fill_rate'], "%")
```

---

## 7. 可信度標記說明

每個數值欄位旁都有對應的 `*S` 可信度欄位，用來標記資料來源的可靠程度：

| 標記 | 意義 | 使用時機 |
|------|------|----------|
| ✅ | Victor 親自截圖確認 | 最高可信度，有原始截圖為證 |
| ★  | 媒體/topcpu/nanoreview 確認 | 來自可信第三方媒體評測 |
| ~  | 估算值 | 理論推算或非官方來源 |
| — | 無資料（null） | 該晶片無此項目的測試數據 |
| n/a | 不適用 | 此類型晶片不支援此指標（如 GPU 晶片的 CPU 分數） |

---

## 8. 欄位說明對照表

| 欄位名 | 中文說明 | 類型 | 必填 | 範例 |
|--------|----------|------|------|------|
| `name` | 晶片唯一識別名稱 | string | ✅ | `M5 Pro (18-core)` |
| `gen` | 世代編號 | int | ✅ | `5`（M5）、`0`（非 Apple）、`-1`（Intel Mac） |
| `type` | 晶片類型 | enum | ✅ | `base/pro/max/ultra/mobile/win-arm/win-intel/win-amd/gpu-nvidia/intel` |
| `cpuC` | CPU 核心配置 | string | ✅ | `6S+12P`、`4P+6E`、`N/A` |
| `gpuC` | GPU 核心數量 | int | ✅ | `40`、`10`、`4608` |
| `noGenChart` | 排除世代比較圖 | bool | 否 | `true`（非 Apple Silicon 通常設定） |
| `llmEff` | LLM 推論效率係數 | float | 否 | `0.95`（NVIDIA GPU）、`0.60`（AMD） |
| `sc` | Cinebench 2024 單核分數 | float/null | 否 | `208` |
| `scS` | sc 可信度標記 | enum | 是 | `✅/★/~/—/n/a` |
| `mc` | Cinebench 2024 多核分數 | float/null | 否 | `1183` |
| `mcS` | mc 可信度標記 | enum | 是 | `✅/★/~/—/n/a` |
| `r23sc` | Cinebench R23 單核分數 | float/null | 否 | `2399` |
| `r23scS` | r23sc 可信度標記 | enum | 是 | `✅/★/~/—` |
| `r23mc` | Cinebench R23 多核分數 | float/null | 否 | `15574` |
| `r23mcS` | r23mc 可信度標記 | enum | 是 | `✅/★/~/—` |
| `snl` | 3DMark Steel Nomad Lite 分數 | float/null | 否 | `14663` |
| `snlS` | snl 可信度標記 | enum | 是 | `✅/★/~/—` |
| `sb` | 3DMark Solar Bay 分數（光追） | float/null | 否 | `73000` |
| `sbS` | sb 可信度標記 | enum | 是 | `✅/★/~/—` |
| `wle` | 3DMark Wild Life Extreme 分數 | float/null | 否 | `45900` |
| `wleS` | wle 可信度標記 | enum | 是 | `✅/★/~/—` |
| `cb24g` | Cinebench 2024 GPU 分數 | float/null | 否 | `16783` |
| `cb24gS` | cb24g 可信度標記 | enum | 是 | `✅/★/~/—` |
| `bw` | 記憶體頻寬（GB/s） | float | ✅ | `614`（M5 Max）、`576`（RTX 5090） |
| `ram` | 最大可配置 RAM（GB） | int | ✅ | `128`（M5 Max）、`16`（M5 8-GPU） |
| `proc` | 製程節點 | string | ✅ | `3nm N3P`、`4nm TSMC`、`4nm Blackwell` |
| `tdp` | 熱設計功耗（W） | float | ✅ | `75`（M5 Max）、`150`（RTX 5090） |
| `trans` | 電晶體數量（十億顆） | float | ✅ | `92`（M5 Max）、`90`（RTX 5090） |
| `tops` | Neural Engine 算力（TOPS） | float | ✅ | `38`（所有 M4/M5）、`0`（無 NE 晶片） |
| `rel` | 發布年份 | int | ✅ | `2025`、`2026` |
| `llm` | LLM 推論速度（8B Q4, tok/s） | float | ✅ | `100`（M5 Max）、`35`（M5 base） |
| `ltag` | LLM 速度等級標籤 | enum | ✅ | `lx`=慢、`ls`=中、`lf`=快、`lo`=適中 |
| `lnote` | 備註說明 | string | 否 | `MacBook Pro 14" M5 Max 高配` |

---

## 9. 備份還原 SOP

### 自動備份

每次執行以下操作時，系統自動備份：
- `PUT /chips/{index}`（更新晶片）
- `POST /chips`（新增晶片）
- `DELETE /chips/{index}`（刪除晶片）
- `POST /chips/reorder`（重新排序）
- `sync_tool.py add / edit / delete`

備份存放路徑：`backups/apple_silicon_benchmark.backup.{YYYYMMDD_HHMMSS}.html`

### 手動備份

```bash
# CLI 方式
python sync_tool.py backup

# API 方式
curl -o "my_backup_$(date +%Y%m%d).html" http://localhost:8765/backup
```

### 還原備份

**方式一：CLI 還原（推薦）**

```bash
# 先確認備份檔案清單
ls backups/

# 還原指定備份（輸入 y 確認）
python sync_tool.py restore --file apple_silicon_benchmark.backup.20260411_120000.html
```

**方式二：手動複製**

```bash
# 先手動備份目前版本
copy apple_silicon_benchmark.html apple_silicon_benchmark.html.bak

# 複製備份檔案
copy backups\apple_silicon_benchmark.backup.20260411_120000.html apple_silicon_benchmark.html

# 驗證還原結果
python sync_tool.py validate
```

**驗證還原成功：**

```bash
python sync_tool.py validate
# 應顯示：✅ JS 語法正確：chips: XX
```

---

## 10. 常見問題 FAQ

### Q1：開啟 crud_panel.html 後右上角顯示「伺服器離線」，無法操作？

**A：** 需先啟動後端 API 伺服器。

```bash
# 在終端機執行
set PYTHONIOENCODING=utf-8
cd "C:\Users\victor\Downloads\SideProject\apple_silicon_benchmark"
python crud_server.py
```

確認看到 `Uvicorn running on http://0.0.0.0:8765` 後，重新整理瀏覽器頁面。

---

### Q2：執行 `python crud_server.py` 出現 `Address already in use` 或 `port 8765 已佔用`？

**A：** 有另一個伺服器實例在執行中。

```bash
# Windows 查詢 port 佔用
netstat -ano | findstr ":8765"

# 取得 PID 後強制終止（假設 PID 為 12345）
powershell -Command "Stop-Process -Id 12345 -Force"

# 重新啟動
python crud_server.py
```

---

### Q3：Python 終端機顯示亂碼（方塊字或奇怪符號）？

**A：** Windows 預設使用 CP950 編碼，需指定 UTF-8。

```bash
# 方式一：執行時指定
set PYTHONIOENCODING=utf-8
python crud_server.py

# 方式二：切換終端機為 UTF-8
chcp 65001
python crud_server.py
```

---

### Q4：修改後主站 `apple_silicon_benchmark.html` 的資料看起來沒有更新？

**A：** 確認以下事項：

1. 在 `crud_panel.html` 中點擊「💾 儲存」後，狀態列應顯示「成功」
2. 重新整理主站 HTML（Ctrl+Shift+R 強制清除快取）
3. 用 CLI 驗證：`python sync_tool.py validate`
4. 檢查是否有備份被建立：`ls backups/`（有備份表示修改已執行）

---

### Q5：`sync_tool.py edit` 修改數值後，可信度欄位沒有更新？

**A：** 需要同時傳入 `--confidence` 參數：

```bash
# 正確方式（同時更新數值與可信度）
python sync_tool.py edit 62 --field sc --value 208 --confidence ✅

# 若不指定 --confidence，系統會保留原有可信度（除非新值為 null，則自動設為 —）
python sync_tool.py edit 62 --field sc --value 208
# → scS 維持原值

# 設為 null 時自動更新可信度
python sync_tool.py edit 62 --field sc --value null
# → scS 自動設為 —
```

---

### Q6：可以在 Linux/macOS 上使用嗎？

**A：** 可以。移除 Windows 特定的環境設定即可：

```bash
# macOS/Linux 直接執行
python crud_server.py

python sync_tool.py list
```

主要差異：編碼問題在 macOS/Linux 不存在（預設 UTF-8）。

---

### Q7：如何同時管理多個 HTML 檔案？

**A：** 修改 `crud_server.py` 和 `sync_tool.py` 頂部的路徑設定：

```python
# crud_server.py（第 27 行附近）
HTML_FILE = BASE_DIR / "另一個檔案.html"

# sync_tool.py（第 29 行附近）
HTML_FILE = BASE_DIR / "另一個檔案.html"
```

---

*最後更新：2026-04-11 | 由 Agent Docs 生成 | 審查：Agent Victor*
