#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
sync_tool.py — Apple Silicon Benchmark CLI 同步工具
使用方式：python sync_tool.py <command> [options]
"""

import re
import json
import shutil
import subprocess
import sys
import os
import argparse
from datetime import datetime
from pathlib import Path
from typing import Optional

# ── Windows UTF-8 輸出設定（避免 CP950 亂碼）────────────────────────────────
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ── 路徑設定 ─────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
HTML_FILE = BASE_DIR / "apple_silicon_benchmark.html"
BACKUP_DIR = BASE_DIR / "backups"
BACKUP_DIR.mkdir(exist_ok=True)

# ── 可信度標記說明 ────────────────────────────────────────────────────────────
CONFIDENCE_MAP = {
    "✅": "Victor 親自截圖確認",
    "★":  "媒體/topcpu/nanoreview 確認",
    "~":  "估算值",
    "—":  "無資料（null）",
    "n/a": "不適用（此類型晶片無此指標）"
}
VALID_CONFIDENCE = list(CONFIDENCE_MAP.keys())

# 可信度標記對應 null 值的判斷
CONFIDENCE_NULL = {"—", "n/a"}

VALID_TYPES = [
    "base", "pro", "max", "ultra", "mobile",
    "win-arm", "win-intel", "win-amd", "gpu-nvidia", "intel"
]

# ── 顯示顏色工具（ANSI 色碼）────────────────────────────────────────────────
def c_green(s): return f"\033[92m{s}\033[0m"
def c_red(s):   return f"\033[91m{s}\033[0m"
def c_yellow(s):return f"\033[93m{s}\033[0m"
def c_cyan(s):  return f"\033[96m{s}\033[0m"
def c_bold(s):  return f"\033[1m{s}\033[0m"


# ── 核心函式 ─────────────────────────────────────────────────────────────────

def read_html() -> str:
    """讀取 HTML 檔案"""
    if not HTML_FILE.exists():
        print(c_red(f"❌ 找不到 HTML 檔案: {HTML_FILE}"))
        sys.exit(1)
    return HTML_FILE.read_text(encoding="utf-8")


def extract_d_array(html: str) -> tuple[str, int, int]:
    """
    從 HTML 中提取 D 陣列。
    回傳 (D陣列字串含括號, 開始位置, 結束位置)
    """
    match = re.search(r'const D=\[', html)
    if not match:
        print(c_red("❌ 找不到 const D=[ 區塊"))
        sys.exit(1)

    start = match.start()
    bracket_start = html.index('[', start)
    depth = 0
    i = bracket_start
    while i < len(html):
        if html[i] == '[':
            depth += 1
        elif html[i] == ']':
            depth -= 1
            if depth == 0:
                return html[bracket_start:i+1], bracket_start, i+1
        i += 1

    print(c_red("❌ D 陣列括號不匹配"))
    sys.exit(1)


def parse_chips(html: str) -> list[dict]:
    """使用 Node.js eval 解析 D 陣列，回傳 Python list"""
    d_content, _, _ = extract_d_array(html)
    inner = d_content[1:-1]  # 去掉 [ ]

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
        print(c_red(f"❌ Node.js 解析失敗: {result.stderr}"))
        sys.exit(1)

    return json.loads(result.stdout)


def chip_to_js(chip: dict) -> str:
    """將 Python dict 轉成 JS 物件字串"""
    parts = []
    for key, val in chip.items():
        if val is None:
            parts.append(f'{key}:null')
        elif isinstance(val, bool):
            parts.append(f'{key}:{"true" if val else "false"}')
        elif isinstance(val, str):
            escaped = val.replace('\\', '\\\\').replace('"', '\\"')
            parts.append(f'{key}:"{escaped}"')
        elif isinstance(val, (int, float)):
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


def validate_js_syntax(d_array_str: str) -> tuple[bool, str, str]:
    """用 Node.js 驗證 D 陣列語法"""
    script = f"const D={d_array_str}; console.log('chips:',D.length)"
    result = subprocess.run(
        ["node", "-e", script],
        capture_output=True, text=True, encoding="utf-8"
    )
    return result.returncode == 0, result.stdout.strip(), result.stderr.strip()


def create_backup(html: str) -> str:
    """建立備份，回傳備份檔名"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"apple_silicon_benchmark.backup.{timestamp}.html"
    backup_path = BACKUP_DIR / backup_name
    backup_path.write_text(html, encoding="utf-8")
    return backup_name


def write_chips(chips: list[dict]) -> str:
    """
    將修改後的晶片列表安全地寫回 HTML。
    步驟：備份 → 驗證語法 → 寫入
    回傳備份檔名
    """
    html = read_html()

    # 建立備份
    backup_name = create_backup(html)
    print(c_yellow(f"💾 已備份: backups/{backup_name}"))

    # 產生新 D 陣列
    new_d_array = chips_to_d_array(chips)

    # 驗證語法
    ok, stdout, stderr = validate_js_syntax(new_d_array)
    if not ok:
        print(c_red(f"❌ JS 語法驗證失敗，修改未寫入！\n{stderr}"))
        sys.exit(1)
    print(c_green(f"✅ JS 語法驗證通過（{stdout}）"))

    # 替換 D 陣列
    _, bracket_start, bracket_end = extract_d_array(html)
    new_html = html[:bracket_start] + new_d_array + html[bracket_end:]

    HTML_FILE.write_text(new_html, encoding="utf-8")
    return backup_name


def format_chip_row(i: int, chip: dict, width: int = 35) -> str:
    """格式化晶片列表的一行"""
    name = chip.get("name", "未知")[:width].ljust(width)
    chip_type = chip.get("type", "")
    gen = chip.get("gen", "")
    sc = chip.get("sc", "—")
    sc_str = str(sc) if sc is not None else "—"
    return f"  [{i:2d}] {name}  type={chip_type:<12} gen={gen:<3}  SC={sc_str}"


# ── CLI 指令實作 ──────────────────────────────────────────────────────────────

def cmd_list(args):
    """列出所有晶片（帶 index）"""
    html = read_html()
    chips = parse_chips(html)

    print(c_bold(f"\n{'='*75}"))
    print(c_bold(f"  Apple Silicon Benchmark 晶片列表（共 {len(chips)} 顆）"))
    print(c_bold(f"{'='*75}"))
    print(f"  {'#':>3}  {'名稱':<35}  {'類型':<12}  {'Gen':>3}  {'CB2024 SC':>9}")
    print(f"  {'-'*3}  {'-'*35}  {'-'*12}  {'-'*3}  {'-'*9}")

    for i, chip in enumerate(chips):
        sc = chip.get("sc")
        sc_str = str(sc) if sc is not None else "—"
        name = chip.get("name", "")[:35].ljust(35)
        chip_type = chip.get("type", "").ljust(12)
        gen = str(chip.get("gen", "")).rjust(3)
        print(f"  [{i:>2}] {name}  {chip_type}  {gen}  {sc_str:>9}")

    print(c_bold(f"{'='*75}\n"))


def cmd_search(args):
    """搜尋晶片（模糊比對 name）"""
    query = args.query.lower()
    html = read_html()
    chips = parse_chips(html)

    results = [(i, c) for i, c in enumerate(chips) if query in c.get("name", "").lower()]

    if not results:
        print(c_yellow(f"找不到含有 '{args.query}' 的晶片"))
        return

    print(c_bold(f"\n搜尋 '{args.query}' 的結果（共 {len(results)} 筆）：\n"))
    for i, chip in results:
        print(format_chip_row(i, chip))
    print()


def cmd_show(args):
    """顯示單顆晶片完整資料"""
    html = read_html()
    chips = parse_chips(html)

    idx = args.index
    if idx < 0 or idx >= len(chips):
        print(c_red(f"❌ index {idx} 超出範圍（共 {len(chips)} 顆）"))
        sys.exit(1)

    chip = chips[idx]
    print(c_bold(f"\n{'='*55}"))
    print(c_bold(f"  晶片 [{idx}]: {chip.get('name', '')}"))
    print(c_bold(f"{'='*55}"))

    # 欄位中文說明對照
    field_names = {
        "name":"名稱", "gen":"世代", "type":"類型", "cpuC":"CPU核心",
        "gpuC":"GPU核心數", "noGenChart":"排除世代圖", "llmEff":"LLM效率係數",
        "sc":"CB2024 SC", "scS":"SC可信度",
        "mc":"CB2024 MC", "mcS":"MC可信度",
        "r23sc":"R23 SC", "r23scS":"R23 SC可信度",
        "r23mc":"R23 MC", "r23mcS":"R23 MC可信度",
        "snl":"Steel Nomad Lite", "snlS":"SNL可信度",
        "sb":"Solar Bay", "sbS":"SB可信度",
        "wle":"Wild Life Extreme", "wleS":"WLE可信度",
        "cb24g":"CB2024 GPU", "cb24gS":"CB24G可信度",
        "bw":"記憶體頻寬(GB/s)", "ram":"最大RAM(GB)",
        "proc":"製程", "tdp":"TDP(W)", "trans":"電晶體(B)",
        "tops":"NE TOPS", "rel":"發布年",
        "llm":"LLM tok/s(8B Q4)", "ltag":"LLM等級標籤",
        "lnote":"備註"
    }

    for key, val in chip.items():
        label = field_names.get(key, key).ljust(20)
        val_str = str(val) if val is not None else c_yellow("—")
        print(f"  {c_cyan(label)} : {val_str}")

    print(c_bold(f"{'='*55}\n"))


def cmd_add(args):
    """新增晶片（互動式輸入 或 從 JSON 檔案）"""
    if args.from_file:
        # 從 JSON 檔案新增
        json_path = Path(args.from_file)
        if not json_path.exists():
            print(c_red(f"❌ 找不到檔案: {json_path}"))
            sys.exit(1)
        try:
            chip = json.loads(json_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            print(c_red(f"❌ JSON 格式錯誤: {e}"))
            sys.exit(1)
    else:
        # 互動式輸入
        print(c_bold("\n=== 新增晶片（互動式輸入）==="))
        print("（直接 Enter 跳過選填欄位，輸入 null 代表無資料）\n")

        chip = {}

        # 必填欄位
        chip["name"] = input(c_cyan("  名稱 [必填]: ")).strip()
        if not chip["name"]:
            print(c_red("❌ 名稱不能為空"))
            sys.exit(1)

        try:
            chip["gen"] = int(input(c_cyan("  世代 gen [必填，整數，如 5]: ")))
        except ValueError:
            print(c_red("❌ gen 必須是整數"))
            sys.exit(1)

        print(f"  可用類型: {', '.join(VALID_TYPES)}")
        chip["type"] = input(c_cyan("  類型 type [必填]: ")).strip()
        if chip["type"] not in VALID_TYPES:
            print(c_red(f"❌ 無效的 type"))
            sys.exit(1)

        chip["cpuC"] = input(c_cyan("  CPU核心 cpuC [必填，如 4P+6E]: ")).strip() or "N/A"

        try:
            chip["gpuC"] = int(input(c_cyan("  GPU核心數 gpuC [必填，整數]: ")))
        except ValueError:
            print(c_red("❌ gpuC 必須是整數"))
            sys.exit(1)

        # 效能欄位（選填）
        def input_num_conf(label, val_key, conf_key):
            """輸入數值及可信度標記"""
            val_str = input(c_cyan(f"  {label} 數值 [選填，Enter=null]: ")).strip()
            if val_str and val_str.lower() != "null":
                try:
                    chip[val_key] = float(val_str)
                    if chip[val_key] == int(chip[val_key]):
                        chip[val_key] = int(chip[val_key])
                except ValueError:
                    chip[val_key] = None
                    chip[conf_key] = "—"
                    return
                print(f"  可信度: {', '.join(VALID_CONFIDENCE)} — {', '.join(CONFIDENCE_MAP.values())}")
                conf = input(c_cyan(f"  {label} 可信度 [{'/'.join(VALID_CONFIDENCE)}]: ")).strip()
                chip[conf_key] = conf if conf in VALID_CONFIDENCE else "~"
            else:
                chip[val_key] = None
                chip[conf_key] = "—"

        input_num_conf("CB2024 SC", "sc", "scS")
        input_num_conf("CB2024 MC", "mc", "mcS")
        input_num_conf("R23 SC", "r23sc", "r23scS")
        input_num_conf("R23 MC", "r23mc", "r23mcS")
        input_num_conf("Steel Nomad Lite", "snl", "snlS")
        input_num_conf("Solar Bay", "sb", "sbS")
        input_num_conf("Wild Life Extreme", "wle", "wleS")
        input_num_conf("CB2024 GPU", "cb24g", "cb24gS")

        # 規格欄位（必填）
        try:
            chip["bw"] = float(input(c_cyan("  記憶體頻寬 bw GB/s [必填]: ")))
            chip["ram"] = int(input(c_cyan("  最大RAM ram GB [必填]: ")))
        except ValueError:
            print(c_red("❌ bw/ram 必須是數字"))
            sys.exit(1)

        chip["proc"] = input(c_cyan("  製程 proc [必填，如 3nm N3P]: ")).strip()

        try:
            chip["tdp"] = float(input(c_cyan("  TDP W [必填]: ")))
            chip["trans"] = float(input(c_cyan("  電晶體 trans B [必填]: ")))
            chip["tops"] = float(input(c_cyan("  NE TOPS [必填]: ")))
            chip["rel"] = int(input(c_cyan("  發布年 rel [必填，如 2025]: ")))
            chip["llm"] = float(input(c_cyan("  LLM tok/s (8B Q4) [必填]: ")))
        except ValueError:
            print(c_red("❌ 數值欄位格式錯誤"))
            sys.exit(1)

        print(f"  LLM等級: lx=慢, ls=中, lf=快, lo=適中")
        chip["ltag"] = input(c_cyan("  LLM等級 ltag [lx/ls/lf/lo]: ")).strip() or "lx"
        chip["lnote"] = input(c_cyan("  備註 lnote [選填]: ")).strip()

    # 確認並寫入
    print(c_bold(f"\n即將新增晶片: {chip.get('name', '')}"))
    confirm = input(c_yellow("確認新增？[y/N]: ")).strip().lower()
    if confirm != 'y':
        print("已取消")
        return

    html = read_html()
    chips = parse_chips(html)

    # 檢查 name 重複
    if any(c.get("name") == chip.get("name") for c in chips):
        print(c_red(f"❌ 晶片名稱 '{chip['name']}' 已存在"))
        sys.exit(1)

    chips.append(chip)
    write_chips(chips)
    print(c_green(f"✅ 新增晶片 '{chip['name']}' 成功（index={len(chips)-1}）"))


def cmd_edit(args):
    """編輯指定欄位"""
    html = read_html()
    chips = parse_chips(html)

    idx = args.index
    if idx < 0 or idx >= len(chips):
        print(c_red(f"❌ index {idx} 超出範圍"))
        sys.exit(1)

    chip = chips[idx]
    field = args.field
    value = args.value

    if field not in chip and field not in ["noGenChart", "llmEff"]:
        print(c_yellow(f"⚠️  欄位 '{field}' 在此晶片中不存在，將新增此欄位"))

    # 型別轉換
    old_val = chip.get(field)
    try:
        if isinstance(old_val, bool):
            new_val = value.lower() in ("true", "1", "yes")
        elif isinstance(old_val, int):
            new_val = int(value)
        elif isinstance(old_val, float):
            new_val = float(value)
        elif value.lower() == "null" or value == "—":
            new_val = None
        else:
            try:
                new_val = int(value)
            except ValueError:
                try:
                    new_val = float(value)
                except ValueError:
                    new_val = value
    except (ValueError, TypeError):
        new_val = value

    chip[field] = new_val

    # 若修改的是數值欄位，同步更新對應的可信度欄位
    numeric_conf_pairs = {
        "sc": "scS", "mc": "mcS",
        "r23sc": "r23scS", "r23mc": "r23mcS",
        "snl": "snlS", "sb": "sbS",
        "wle": "wleS", "cb24g": "cb24gS"
    }
    if field in numeric_conf_pairs:
        conf_field = numeric_conf_pairs[field]
        if args.confidence:
            if args.confidence not in VALID_CONFIDENCE:
                print(c_red(f"❌ 無效的可信度標記: {args.confidence}"))
                print(f"   有效值: {', '.join(VALID_CONFIDENCE)}")
                sys.exit(1)
            chip[conf_field] = args.confidence
            print(c_cyan(f"  同步更新 {conf_field} = {args.confidence}"))
        elif new_val is None:
            chip[conf_field] = "—"
            print(c_cyan(f"  數值為 null，自動設 {conf_field} = —"))

    chips[idx] = chip
    write_chips(chips)
    print(c_green(f"✅ 更新 index={idx} ('{chip.get('name', '')}') 的 {field}: {old_val} → {new_val}"))


def cmd_delete(args):
    """刪除晶片（需輸入 chip name 確認）"""
    html = read_html()
    chips = parse_chips(html)

    idx = args.index
    if idx < 0 or idx >= len(chips):
        print(c_red(f"❌ index {idx} 超出範圍（共 {len(chips)} 顆）"))
        sys.exit(1)

    chip = chips[idx]
    chip_name = chip.get("name", "")

    print(c_bold(f"\n即將刪除晶片 [{idx}]: {chip_name}"))
    print(c_yellow("⚠️  此操作無法復原（但會自動備份）"))

    confirm = input(c_yellow(f"請輸入晶片名稱確認刪除: ")).strip()
    if confirm != chip_name:
        print(c_red(f"❌ 名稱不符（輸入: '{confirm}'，期望: '{chip_name}'）"))
        sys.exit(1)

    chips.pop(idx)
    write_chips(chips)
    print(c_green(f"✅ 已刪除晶片 '{chip_name}'（剩餘 {len(chips)} 顆）"))


def cmd_report(args):
    """顯示欄位覆蓋率報告"""
    html = read_html()
    chips = parse_chips(html)
    total = len(chips)

    print(c_bold(f"\n{'='*60}"))
    print(c_bold(f"  Apple Silicon Benchmark 資料覆蓋率報告"))
    print(c_bold(f"  共 {total} 顆晶片"))
    print(c_bold(f"{'='*60}"))

    # 數值類欄位的覆蓋率
    numeric_fields = [
        ("sc", "CB2024 SC"), ("mc", "CB2024 MC"),
        ("r23sc", "R23 SC"), ("r23mc", "R23 MC"),
        ("snl", "Steel Nomad Lite"), ("sb", "Solar Bay"),
        ("wle", "Wild Life Extreme"), ("cb24g", "CB2024 GPU"),
        ("bw", "頻寬 GB/s"), ("ram", "最大 RAM"),
        ("llm", "LLM tok/s")
    ]

    print(f"\n  {'欄位':<20} {'有資料':>6} {'無資料':>6} {'填充率':>7}")
    print(f"  {'-'*20} {'-'*6} {'-'*6} {'-'*7}")

    for field, label in numeric_fields:
        vals = [c.get(field) for c in chips]
        filled = sum(1 for v in vals if v is not None)
        null_count = total - filled
        rate = filled / total * 100
        bar = "█" * int(rate / 5)
        print(f"  {label:<20} {filled:>6} {null_count:>6} {rate:>6.1f}% {bar}")

    # 依 type 統計
    print(f"\n  {'依類型分佈':}")
    print(f"  {'-'*40}")
    type_counts = {}
    for c in chips:
        t = c.get("type", "unknown")
        type_counts[t] = type_counts.get(t, 0) + 1
    for t, count in sorted(type_counts.items()):
        bar = "■" * count
        print(f"  {t:<15}: {count:>3} {bar}")

    print(c_bold(f"\n{'='*60}\n"))


def cmd_backup(args):
    """手動備份 HTML 檔案"""
    html = read_html()
    backup_name = create_backup(html)
    print(c_green(f"✅ 備份完成: backups/{backup_name}"))


def cmd_restore(args):
    """從備份檔案還原"""
    backup_path = Path(args.file)
    if not backup_path.exists():
        # 嘗試在 backups 目錄尋找
        backup_path = BACKUP_DIR / args.file
        if not backup_path.exists():
            print(c_red(f"❌ 找不到備份檔案: {args.file}"))
            sys.exit(1)

    # 驗證備份檔案是有效的 HTML
    backup_html = backup_path.read_text(encoding="utf-8")
    if "const D=[" not in backup_html:
        print(c_red("❌ 備份檔案格式不正確（找不到 D 陣列）"))
        sys.exit(1)

    print(c_bold(f"\n即將從備份還原:"))
    print(f"  來源: {backup_path}")
    print(f"  目標: {HTML_FILE}")
    print(c_yellow("⚠️  這將覆蓋目前的 HTML 檔案"))

    confirm = input(c_yellow("確認還原？[y/N]: ")).strip().lower()
    if confirm != 'y':
        print("已取消")
        return

    # 先備份目前檔案
    current_html = read_html()
    safety_backup = create_backup(current_html)
    print(c_yellow(f"💾 已備份目前版本: backups/{safety_backup}"))

    # 還原
    shutil.copy2(backup_path, HTML_FILE)
    print(c_green(f"✅ 還原完成！"))

    # 驗證還原後的語法
    restored_html = read_html()
    chips = parse_chips(restored_html)
    print(c_green(f"✅ 驗證通過，共 {len(chips)} 顆晶片"))


def cmd_validate(args):
    """驗證 HTML 內 D 陣列語法"""
    html = read_html()
    d_content, _, _ = extract_d_array(html)

    print(c_bold("\n驗證 D 陣列語法..."))

    # Node.js 語法驗證
    ok, stdout, stderr = validate_js_syntax(d_content)
    if ok:
        print(c_green(f"✅ JS 語法正確：{stdout}"))
    else:
        print(c_red(f"❌ JS 語法錯誤：{stderr}"))
        sys.exit(1)

    # Python 解析驗證
    chips = parse_chips(html)
    print(c_green(f"✅ Python 解析成功：{len(chips)} 顆晶片"))

    # 基本欄位完整性檢查
    required_fields = ["name", "gen", "type", "cpuC", "gpuC", "bw", "ram",
                       "proc", "tdp", "trans", "tops", "rel", "llm"]
    issues = []
    for i, chip in enumerate(chips):
        for f in required_fields:
            if f not in chip or chip[f] is None:
                issues.append(f"  [{i}] {chip.get('name', '?')}: 缺少/空值欄位 {f}")

    if issues:
        print(c_yellow(f"\n⚠️  發現 {len(issues)} 個欄位問題："))
        for issue in issues[:20]:
            print(issue)
        if len(issues) > 20:
            print(f"  ... 還有 {len(issues)-20} 個問題")
    else:
        print(c_green("✅ 所有必要欄位完整"))

    print()


# ── 主程式 CLI 解析 ───────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Apple Silicon Benchmark CLI 同步工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用範例:
  python sync_tool.py list
  python sync_tool.py search "M5"
  python sync_tool.py show 62
  python sync_tool.py add
  python sync_tool.py add --from chip_data.json
  python sync_tool.py edit 62 --field sc --value 208 --confidence ✅
  python sync_tool.py delete 62
  python sync_tool.py report
  python sync_tool.py backup
  python sync_tool.py restore --file apple_silicon_benchmark.backup.20260411_120000.html
  python sync_tool.py validate
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="可用指令")

    # list
    subparsers.add_parser("list", help="列出所有晶片（帶 index）")

    # search
    p_search = subparsers.add_parser("search", help="搜尋晶片")
    p_search.add_argument("query", help="搜尋關鍵字")

    # show
    p_show = subparsers.add_parser("show", help="顯示單顆晶片完整資料")
    p_show.add_argument("index", type=int, help="晶片 index")

    # add
    p_add = subparsers.add_parser("add", help="新增晶片")
    p_add.add_argument("--from", dest="from_file", metavar="FILE",
                       help="從 JSON 檔案讀取晶片資料")

    # edit
    p_edit = subparsers.add_parser("edit", help="編輯指定欄位")
    p_edit.add_argument("index", type=int, help="晶片 index")
    p_edit.add_argument("--field", required=True, help="欄位名稱（如 sc）")
    p_edit.add_argument("--value", required=True, help="新的值")
    p_edit.add_argument("--confidence", metavar="CONF",
                        help="可信度標記（✅/★/~/—）")

    # delete
    p_delete = subparsers.add_parser("delete", help="刪除晶片（需確認）")
    p_delete.add_argument("index", type=int, help="晶片 index")

    # report
    subparsers.add_parser("report", help="顯示欄位覆蓋率報告")

    # backup
    subparsers.add_parser("backup", help="手動備份 HTML 檔案")

    # restore
    p_restore = subparsers.add_parser("restore", help="從備份還原")
    p_restore.add_argument("--file", required=True, metavar="FILE",
                           help="備份檔案名稱或路徑")

    # validate
    subparsers.add_parser("validate", help="驗證 HTML 內 D 陣列語法")

    args = parser.parse_args()

    # 指令分派
    commands = {
        "list": cmd_list,
        "search": cmd_search,
        "show": cmd_show,
        "add": cmd_add,
        "edit": cmd_edit,
        "delete": cmd_delete,
        "report": cmd_report,
        "backup": cmd_backup,
        "restore": cmd_restore,
        "validate": cmd_validate,
    }

    if args.command is None:
        parser.print_help()
    elif args.command in commands:
        commands[args.command](args)
    else:
        print(c_red(f"❌ 未知指令: {args.command}"))
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
