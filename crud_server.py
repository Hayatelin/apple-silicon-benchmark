# -*- coding: utf-8 -*-
"""
crud_server.py — Apple Silicon Benchmark CRUD FastAPI Server
基地 URL: http://localhost:8765
所有路由均有 try/except，錯誤回傳 HTTP 4xx/5xx + JSON 錯誤訊息
"""

import re
import json
import shutil
import subprocess
import sys
import os
from datetime import datetime
from pathlib import Path
from typing import Optional, Any

# ── Windows UTF-8 輸出設定 ───────────────────────────────────────────────────
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, field_validator

# ── 路徑設定 ─────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
HTML_FILE = BASE_DIR / "apple_silicon_benchmark.html"
BACKUP_DIR = BASE_DIR / "backups"
BACKUP_DIR.mkdir(exist_ok=True)

# ── FastAPI 初始化 ───────────────────────────────────────────────────────────
app = FastAPI(
    title="Apple Silicon Benchmark CRUD API",
    description="管理 apple_silicon_benchmark.html 內的晶片資料",
    version="1.0.0"
)

# ── CORS 設定（允許 localhost 所有 port）────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── 資料模型 ─────────────────────────────────────────────────────────────────
VALID_TYPES = [
    "base", "pro", "max", "ultra", "mobile",
    "win-arm", "win-intel", "win-amd", "gpu-nvidia", "intel"
]
VALID_CONFIDENCE = ["✅", "★", "~", "—", "n/a"]
VALID_LTAG = ["lx", "ls", "lf", "lo"]


class ChipData(BaseModel):
    """晶片資料模型（對應 D 陣列中每個物件的欄位）"""
    name: str
    gen: int
    type: str
    cpuC: str
    gpuC: int
    noGenChart: Optional[bool] = None
    llmEff: Optional[float] = None
    # CB2024 CPU 效能
    sc: Optional[float] = None
    scS: str = "—"
    mc: Optional[float] = None
    mcS: str = "—"
    # Cinebench R23
    r23sc: Optional[float] = None
    r23scS: str = "—"
    r23mc: Optional[float] = None
    r23mcS: str = "—"
    # 3DMark GPU
    snl: Optional[float] = None
    snlS: str = "—"
    sb: Optional[float] = None
    sbS: str = "—"
    wle: Optional[float] = None
    wleS: str = "—"
    # CB2024 GPU
    cb24g: Optional[float] = None
    cb24gS: str = "—"
    # 規格
    bw: float
    ram: int
    proc: str
    tdp: float
    trans: float
    tops: float
    rel: int
    # LLM
    llm: float
    ltag: str = "lx"
    lnote: str = ""

    @field_validator("type")
    @classmethod
    def validate_type(cls, v):
        if v not in VALID_TYPES:
            raise ValueError(f"type 必須是 {VALID_TYPES} 之一")
        return v

    @field_validator("ltag")
    @classmethod
    def validate_ltag(cls, v):
        if v not in VALID_LTAG:
            raise ValueError(f"ltag 必須是 {VALID_LTAG} 之一")
        return v


class ReorderRequest(BaseModel):
    """重新排序請求"""
    indices: list[int]


# ── 核心工具函式 ─────────────────────────────────────────────────────────────

def read_html() -> str:
    """讀取 HTML 檔案內容"""
    try:
        return HTML_FILE.read_text(encoding="utf-8")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"無法讀取 HTML 檔案: {e}")


def extract_d_array(html: str) -> tuple[str, int, int]:
    """
    從 HTML 中提取 D 陣列內容字串。
    回傳 (D陣列內容字串, 開始位置, 結束位置)
    """
    # 找到 const D=[ 的開始
    match = re.search(r'const D=\[', html)
    if not match:
        raise HTTPException(status_code=500, detail="找不到 const D=[ 區塊")

    start = match.start()
    # 從 [ 開始找對應的 ]
    bracket_start = html.index('[', start)
    depth = 0
    i = bracket_start
    while i < len(html):
        if html[i] == '[':
            depth += 1
        elif html[i] == ']':
            depth -= 1
            if depth == 0:
                end = i + 1
                break
        i += 1
    else:
        raise HTTPException(status_code=500, detail="D 陣列括號不匹配")

    d_content = html[bracket_start:end]  # 包含 [ 和 ]
    return d_content, bracket_start, end


def parse_chips(html: str) -> list[dict]:
    """使用 Node.js eval 解析 D 陣列，回傳 Python list"""
    d_content, _, _ = extract_d_array(html)
    inner = d_content[1:-1]  # 去掉首尾的 [ ]

    # 用 Node.js eval 解析
    node_script = f"""
try {{
  const D = [{inner}];
  console.log(JSON.stringify(D));
}} catch(e) {{
  process.stderr.write(e.message);
  process.exit(1);
}}
"""
    result = subprocess.run(
        ["node", "-e", node_script],
        capture_output=True, text=True, encoding="utf-8"
    )
    if result.returncode != 0:
        raise HTTPException(status_code=500, detail=f"Node.js 解析失敗: {result.stderr}")

    return json.loads(result.stdout)


def chip_to_js(chip: dict) -> str:
    """將 Python dict 轉成 JS 物件字串（符合原始格式）"""
    parts = []
    for key, val in chip.items():
        if val is None:
            parts.append(f'{key}:null')
        elif isinstance(val, bool):
            parts.append(f'{key}:{"true" if val else "false"}')
        elif isinstance(val, str):
            # 跳脫字串中的反斜線和引號
            escaped = val.replace('\\', '\\\\').replace('"', '\\"')
            parts.append(f'{key}:"{escaped}"')
        elif isinstance(val, (int, float)):
            # 避免浮點數精度問題
            if isinstance(val, float) and val == int(val):
                parts.append(f'{key}:{int(val)}')
            else:
                parts.append(f'{key}:{val}')
        else:
            parts.append(f'{key}:{json.dumps(val)}')
    return ' {' + ','.join(parts) + '}'


def chips_to_d_array(chips: list[dict]) -> str:
    """將晶片列表轉成 JS D 陣列字串"""
    items = [chip_to_js(c) for c in chips]
    return '[\n' + ',\n'.join(items) + '\n]'


def validate_js_syntax(d_array_str: str) -> bool:
    """用 Node.js 驗證 D 陣列 JS 語法正確性"""
    script = f"const D={d_array_str}; console.log('chips:',D.length)"
    result = subprocess.run(
        ["node", "-e", script],
        capture_output=True, text=True, encoding="utf-8"
    )
    return result.returncode == 0, result.stdout.strip(), result.stderr.strip()


def create_backup(html: str) -> str:
    """建立備份檔案，回傳備份檔名"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"apple_silicon_benchmark.backup.{timestamp}.html"
    backup_path = BACKUP_DIR / backup_name
    backup_path.write_text(html, encoding="utf-8")
    return backup_name


def write_html_with_chips(chips: list[dict]) -> dict:
    """
    將修改後的晶片列表寫回 HTML 檔案。
    步驟：1.讀取 2.備份 3.替換 D 陣列 4.驗證語法 5.寫入
    """
    html = read_html()

    # 1. 備份
    backup_name = create_backup(html)

    # 2. 產生新 D 陣列
    new_d_array = chips_to_d_array(chips)

    # 3. 驗證語法
    ok, stdout, stderr = validate_js_syntax(new_d_array)
    if not ok:
        raise HTTPException(
            status_code=422,
            detail=f"D 陣列語法驗證失敗（修改未寫入）: {stderr}"
        )

    # 4. 替換 HTML 中的 D 陣列
    _, bracket_start, bracket_end = extract_d_array(html)
    new_html = html[:bracket_start] + new_d_array + html[bracket_end:]

    # 5. 寫入
    HTML_FILE.write_text(new_html, encoding="utf-8")

    return {
        "success": True,
        "chip_count": len(chips),
        "backup": backup_name,
        "timestamp": datetime.now().isoformat()
    }


def success_response(message: str, chips: list[dict], backup: str = "") -> dict:
    """標準成功回應格式"""
    return {
        "success": True,
        "message": message,
        "chip_count": len(chips),
        "backup": backup,
        "timestamp": datetime.now().isoformat()
    }


# ── API 路由 ─────────────────────────────────────────────────────────────────

@app.get("/chips", summary="取得所有晶片列表（帶 index）")
async def get_all_chips():
    """回傳所有晶片列表，每個物件附帶 index 欄位"""
    try:
        html = read_html()
        chips = parse_chips(html)
        return {"success": True, "chip_count": len(chips),
                "chips": [{"index": i, **c} for i, c in enumerate(chips)]}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"取得晶片列表失敗: {e}")


@app.get("/chips/{index}", summary="取得單顆晶片完整資料")
async def get_chip(index: int):
    """回傳指定 index 的晶片完整資料"""
    try:
        html = read_html()
        chips = parse_chips(html)
        if index < 0 or index >= len(chips):
            raise HTTPException(
                status_code=404,
                detail=f"找不到 index={index} 的晶片（共 {len(chips)} 顆）"
            )
        return {"success": True, "index": index, "chip": chips[index]}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"取得晶片失敗: {e}")


@app.post("/chips", summary="新增晶片（附加到 D 陣列尾端）")
async def create_chip(chip: ChipData):
    """新增一顆晶片到 D 陣列最後"""
    try:
        html = read_html()
        chips = parse_chips(html)

        # 檢查 name 是否已存在
        existing_names = [c.get("name", "") for c in chips]
        if chip.name in existing_names:
            raise HTTPException(
                status_code=422,
                detail=f"晶片名稱 '{chip.name}' 已存在"
            )

        # 將 Pydantic model 轉為 dict，排除 None 的可選欄位（noGenChart, llmEff）
        chip_dict = chip.model_dump(exclude_none=False)
        # 移除值為 None 的可選欄位（保留 null 的測量值）
        optional_none = ["noGenChart", "llmEff"]
        for f in optional_none:
            if chip_dict.get(f) is None:
                del chip_dict[f]

        chips.append(chip_dict)
        result = write_html_with_chips(chips)
        result["message"] = f"新增晶片 '{chip.name}' 成功"
        result["new_index"] = len(chips) - 1
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"新增晶片失敗: {e}")


@app.put("/chips/{index}", summary="更新指定 index 的晶片")
async def update_chip(index: int, chip: ChipData):
    """更新指定 index 的晶片資料"""
    try:
        html = read_html()
        chips = parse_chips(html)

        if index < 0 or index >= len(chips):
            raise HTTPException(
                status_code=404,
                detail=f"找不到 index={index} 的晶片"
            )

        old_name = chips[index].get("name", "")

        chip_dict = chip.model_dump(exclude_none=False)
        # 移除值為 None 的可選欄位（布林旗標類）
        optional_none = ["noGenChart", "llmEff"]
        for f in optional_none:
            if chip_dict.get(f) is None:
                del chip_dict[f]

        chips[index] = chip_dict
        result = write_html_with_chips(chips)
        result["message"] = f"更新晶片 index={index} ('{old_name}') 成功"
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"更新晶片失敗: {e}")


@app.delete("/chips/{index}", summary="刪除指定 index 的晶片")
async def delete_chip(index: int):
    """刪除指定 index 的晶片"""
    try:
        html = read_html()
        chips = parse_chips(html)

        if index < 0 or index >= len(chips):
            raise HTTPException(
                status_code=404,
                detail=f"找不到 index={index} 的晶片"
            )

        deleted_name = chips[index].get("name", "unknown")
        chips.pop(index)
        result = write_html_with_chips(chips)
        result["message"] = f"刪除晶片 index={index} ('{deleted_name}') 成功"
        result["deleted_name"] = deleted_name
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"刪除晶片失敗: {e}")


@app.post("/chips/reorder", summary="重新排序晶片（拖曳用）")
async def reorder_chips(req: ReorderRequest):
    """依照給定的 index 順序重新排列晶片"""
    try:
        html = read_html()
        chips = parse_chips(html)

        if len(req.indices) != len(chips):
            raise HTTPException(
                status_code=422,
                detail=f"indices 長度 ({len(req.indices)}) 必須等於晶片數量 ({len(chips)})"
            )
        if sorted(req.indices) != list(range(len(chips))):
            raise HTTPException(
                status_code=422,
                detail="indices 必須是 0 到 N-1 的完整排列"
            )

        reordered = [chips[i] for i in req.indices]
        result = write_html_with_chips(reordered)
        result["message"] = "重新排序成功"
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"重新排序失敗: {e}")


@app.get("/backup", summary="下載原始 HTML 備份")
async def download_backup():
    """備份目前的 HTML 檔案並提供下載（時戳命名）"""
    try:
        html = read_html()
        backup_name = create_backup(html)
        backup_path = BACKUP_DIR / backup_name
        return FileResponse(
            path=str(backup_path),
            filename=backup_name,
            media_type="text/html"
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"備份失敗: {e}")


@app.post("/validate", summary="驗證晶片 JSON 格式是否符合 schema")
async def validate_chip(chip: dict):
    """驗證傳入的晶片物件是否符合 schema 規格"""
    try:
        errors = []
        warnings = []

        # 必要欄位檢查
        required_fields = ["name", "gen", "type", "cpuC", "gpuC", "bw", "ram",
                           "proc", "tdp", "trans", "tops", "rel", "llm"]
        for f in required_fields:
            if f not in chip:
                errors.append(f"缺少必要欄位: {f}")
            elif chip[f] is None:
                errors.append(f"必要欄位 {f} 不能為 null")

        # type 欄位驗證
        if "type" in chip and chip["type"] not in VALID_TYPES:
            errors.append(f"type '{chip['type']}' 不合法，必須是 {VALID_TYPES} 之一")

        # 可信度欄位驗證
        confidence_pairs = [
            ("sc", "scS"), ("mc", "mcS"),
            ("r23sc", "r23scS"), ("r23mc", "r23mcS"),
            ("snl", "snlS"), ("sb", "sbS"),
            ("wle", "wleS"), ("cb24g", "cb24gS")
        ]
        for val_field, conf_field in confidence_pairs:
            if conf_field in chip and chip[conf_field] not in VALID_CONFIDENCE:
                warnings.append(f"{conf_field} 值 '{chip[conf_field]}' 不是標準可信度標記")
            # 若有數值但缺少可信度欄位
            if val_field in chip and chip[val_field] is not None and conf_field not in chip:
                warnings.append(f"欄位 {val_field} 有數值但缺少 {conf_field}")

        is_valid = len(errors) == 0
        return {
            "valid": is_valid,
            "errors": errors,
            "warnings": warnings,
            "message": "驗證通過" if is_valid else f"驗證失敗（{len(errors)} 個錯誤）"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"驗證失敗: {e}")


@app.get("/stats", summary="回傳欄位覆蓋率統計")
async def get_stats():
    """回傳各欄位的資料填充率統計"""
    try:
        html = read_html()
        chip_list = parse_chips(html)
        total = len(chip_list)

        # 收集所有欄位名稱
        all_fields: set = set()
        for entry in chip_list:
            all_fields.update(entry.keys())

        # 計算各欄位覆蓋率
        stats: dict = {}
        for field in sorted(all_fields):
            vals = [entry.get(field) for entry in chip_list]
            filled = sum(1 for v in vals if v is not None and v != "\u2014" and v != "n/a")
            null_count = total - filled
            stats[field] = {
                "filled": filled,
                "null": null_count,
                "total": total,
                "fill_rate": round(filled / total * 100, 1)
            }

        # 依 type 統計
        type_counts: dict = {}
        for entry in chip_list:
            t = entry.get("type", "unknown")
            type_counts[t] = type_counts.get(t, 0) + 1

        return {
            "success": True,
            "total_chips": total,
            "type_distribution": type_counts,
            "field_coverage": stats
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"取得統計失敗: {e}")


# ── 啟動入口 ─────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    print("🚀 啟動 Apple Silicon Benchmark CRUD Server")
    print(f"📁 HTML 檔案: {HTML_FILE}")
    print(f"📂 備份目錄: {BACKUP_DIR}")
    print("🌐 API 文件: http://localhost:8765/docs")
    uvicorn.run(app, host="0.0.0.0", port=8765, reload=False)
