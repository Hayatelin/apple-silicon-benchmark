#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
researcher_tool.py — Agent Researcher：從網路採集晶片 Benchmark 數據
使用方式：python researcher_tool.py <command> [options]

支援來源：
  nanoreview.net   → Cinebench 2024 SC/MC、R23 SC/MC（可信度 ★）
  topcpu.net       → Cinebench R23 比較數據（可信度 ★）
  3dmark.com       → Steel Nomad Lite、Solar Bay、Wild Life Extreme（可信度 ★）
  notebookcheck.net→ TDP、RAM、製程、發布年（可信度 ★）
"""

import re
import sys
import json
import time
import argparse
import requests
from pathlib import Path
from datetime import datetime
from typing import Optional
from urllib.parse import quote_plus

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False

# ── Windows UTF-8 輸出設定 ───────────────────────────────────────────────────
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ── 路徑設定 ─────────────────────────────────────────────────────────────────
BASE_DIR    = Path(__file__).parent
CACHE_DIR   = BASE_DIR / "research_cache"
CACHE_DIR.mkdir(exist_ok=True)
API_BASE    = "http://localhost:8765"

# ── 顯示顏色工具 ──────────────────────────────────────────────────────────────
def c_green(s):  return f"\033[92m{s}\033[0m"
def c_red(s):    return f"\033[91m{s}\033[0m"
def c_yellow(s): return f"\033[93m{s}\033[0m"
def c_cyan(s):   return f"\033[96m{s}\033[0m"
def c_bold(s):   return f"\033[1m{s}\033[0m"
def c_dim(s):    return f"\033[2m{s}\033[0m"

# ── 通用 HTTP 標頭（模擬瀏覽器，降低被 block 機率）────────────────────────────
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# ── 各來源的 URL 模板與說明 ───────────────────────────────────────────────────
SOURCES = {
    "nanoreview": {
        "name": "NanoReview",
        "url_template": "https://nanoreview.net/en/chip/{slug}",
        "slug_hint": "apple-m5-pro、snapdragon-x-elite、core-ultra-9-285h 等（小寫連字號格式）",
        "fields": ["sc", "mc", "r23sc", "r23mc", "bw", "ram", "proc", "tdp", "rel"],
        "confidence": "★",
        "note": "涵蓋大多數 Apple Silicon 與 Qualcomm，資料來自多平台測試彙整",
    },
    "topcpu": {
        "name": "TopCPU",
        "url_template": "https://topcpu.net/cpu-c/{slug}",
        "slug_hint": "Apple-M5-Pro、Core-Ultra-9-285H 等（首字大寫連字號格式）",
        "fields": ["r23sc", "r23mc", "sc", "mc"],
        "confidence": "★",
        "note": "CPU 效能比較，主要有 Cinebench R23，部分有 CB2024",
    },
    "3dmark": {
        "name": "3DMark",
        "url_template": "https://www.3dmark.com/search#advanced?test=pcmark10&cpuId=&gpuId=&gpuCount=0&deviceType=NOTEBOOK&storageModel=ALL&osId=ALL&ramId=ALL&displayResolutionId=ALL&powerSourceId=ALL&displaySize=0&order=DESC&freeTextStorage=",
        "slug_hint": "直接搜尋設備名稱，如 MacBook Pro M5 Max",
        "fields": ["snl", "sb", "wle"],
        "confidence": "★",
        "note": "3DMark 官方排行榜，需搜尋設備名稱",
    },
    "notebookcheck": {
        "name": "NotebookCheck",
        "url_template": "https://www.notebookcheck.net/Apple-M5-Pro-Processor-Benchmarks-and-Specs.html",
        "slug_hint": "在搜尋頁面搜尋晶片名稱",
        "fields": ["tdp", "proc", "rel", "trans", "tops", "cpuC", "gpuC"],
        "confidence": "★",
        "note": "最詳細的規格資料，含 TDP、製程、電晶體數",
    },
}

# ── NanoReview 解析器 ─────────────────────────────────────────────────────────

def fetch_nanoreview(slug: str) -> dict:
    """
    從 nanoreview.net 抓取晶片 benchmark 數據。
    slug 格式：apple-m5-pro、snapdragon-x-elite 等
    """
    url = f"https://nanoreview.net/en/chip/{slug}"
    print(c_dim(f"  → 抓取 {url}"))

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(c_red(f"  ✗ 抓取失敗：{e}"))
        return {"source": "nanoreview", "url": url, "error": str(e), "data": {}}

    if not BS4_AVAILABLE:
        print(c_yellow("  ⚠️  beautifulsoup4 未安裝，僅回傳原始 URL"))
        return {"source": "nanoreview", "url": url, "data": {}, "raw_available": True}

    soup = BeautifulSoup(resp.text, "html.parser")
    data = {}

    # ── 嘗試解析各 benchmark 分數 ──
    # NanoReview 的數值通常在帶有 data-benchmark 屬性的元素或特定 class 中
    # 以下使用多重策略確保解析成功

    # 策略1：找所有數字卡片（NanoReview 常見的 .benchmark-score 類結構）
    score_items = soup.select(".benchmark-item, .score-item, [class*='benchmark'], [class*='score']")
    for item in score_items:
        label_el = item.select_one(".label, .name, .title, h3, h4")
        value_el = item.select_one(".value, .score, .points, strong, b")
        if label_el and value_el:
            label = label_el.get_text(strip=True).lower()
            value_text = value_el.get_text(strip=True).replace(",", "").replace(" ", "")
            try:
                value = float(value_text)
                # 映射到欄位名稱
                if "cinebench 2024" in label and "single" in label:
                    data["sc"] = value
                elif "cinebench 2024" in label and "multi" in label:
                    data["mc"] = value
                elif ("cinebench r23" in label or "r23" in label) and "single" in label:
                    data["r23sc"] = value
                elif ("cinebench r23" in label or "r23" in label) and "multi" in label:
                    data["r23mc"] = value
                elif "memory bandwidth" in label or "bandwidth" in label:
                    data["bw"] = value
            except ValueError:
                pass

    # 策略2：解析規格表格（spec table）
    spec_tables = soup.select("table, .specs-table, .spec-table, [class*='spec']")
    for table in spec_tables:
        rows = table.select("tr")
        for row in rows:
            cells = row.select("td, th")
            if len(cells) >= 2:
                key_text = cells[0].get_text(strip=True).lower()
                val_text = cells[1].get_text(strip=True)
                _parse_spec_row(key_text, val_text, data)

    # 策略3：找頁面中的 JSON-LD 結構化資料
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            ld = json.loads(script.string or "")
            if isinstance(ld, dict):
                _extract_from_ld(ld, data)
        except (json.JSONDecodeError, AttributeError):
            pass

    # 策略4：解析 Open Graph / meta 標籤取得名稱和基本資訊
    og_title = soup.find("meta", property="og:title")
    if og_title and "name" not in data:
        data["_page_title"] = og_title.get("content", "")

    return {
        "source": "nanoreview",
        "url": url,
        "fetched_at": datetime.now().isoformat(),
        "data": data,
    }


def _parse_spec_row(key: str, val: str, data: dict):
    """解析規格列，將已知欄位映射到 data dict"""
    val_clean = val.strip().replace(",", "")

    mappings = {
        # CPU 核心
        ("cpu cores", "processor cores", "核心"): "cpuC",
        # GPU 核心
        ("gpu cores", "graphics cores", "gpu"): "gpuC",
        # 製程
        ("process", "node", "製程", "technology"): "proc",
        # TDP
        ("tdp", "power", "watt", "功耗"): "tdp",
        # 電晶體
        ("transistor", "電晶體"): "trans",
        # 發布年
        ("release", "year", "announced", "發布"): "rel",
        # 記憶體頻寬
        ("memory bandwidth", "bandwidth", "頻寬"): "bw",
        # 最大 RAM
        ("max memory", "max ram", "maximum memory"): "ram",
    }

    for keys, field in mappings.items():
        if any(k in key for k in keys):
            # 嘗試提取數字
            nums = re.findall(r"\d+\.?\d*", val_clean)
            if nums and field not in data:
                try:
                    data[field] = float(nums[0]) if "." in nums[0] else int(nums[0])
                except ValueError:
                    pass
            # 字串欄位直接存
            if field in ("proc", "cpuC") and field not in data:
                data[field] = val.strip()
            break


def _extract_from_ld(ld: dict, data: dict):
    """從 JSON-LD 結構化資料提取有用欄位"""
    if "name" in ld and "name" not in data:
        data["_ld_name"] = ld["name"]
    if "description" in ld:
        # 嘗試從描述中提取數值
        desc = ld["description"].lower()
        year_match = re.search(r"\b(202[0-9])\b", desc)
        if year_match and "rel" not in data:
            data["rel"] = int(year_match.group(1))


# ── TopCPU 解析器 ─────────────────────────────────────────────────────────────

def fetch_topcpu(slug: str) -> dict:
    """從 topcpu.net 抓取 Cinebench 分數"""
    url = f"https://topcpu.net/cpu-c/{slug}"
    print(c_dim(f"  → 抓取 {url}"))

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(c_red(f"  ✗ 抓取失敗：{e}"))
        return {"source": "topcpu", "url": url, "error": str(e), "data": {}}

    if not BS4_AVAILABLE:
        return {"source": "topcpu", "url": url, "data": {}, "raw_available": True}

    soup = BeautifulSoup(resp.text, "html.parser")
    data = {}

    # TopCPU 通常有特定的分數顯示結構
    # 嘗試找到 Cinebench R23 和 CB2024 分數
    for el in soup.select(".benchmark-score, .score, [class*='result'], [class*='bench']"):
        text = el.get_text(strip=True)
        parent_text = (el.parent.get_text(strip=True) if el.parent else "").lower()

        try:
            val = float(text.replace(",", "").strip())
            if "r23" in parent_text or "cinebench r" in parent_text:
                if "single" in parent_text or "sc" in parent_text:
                    data.setdefault("r23sc", val)
                elif "multi" in parent_text or "mc" in parent_text:
                    data.setdefault("r23mc", val)
            elif "2024" in parent_text or "cb24" in parent_text:
                if "single" in parent_text:
                    data.setdefault("sc", val)
                elif "multi" in parent_text:
                    data.setdefault("mc", val)
        except ValueError:
            pass

    # 也嘗試從表格中取得
    for row in soup.select("tr"):
        cells = [c.get_text(strip=True) for c in row.select("td, th")]
        if len(cells) >= 2:
            _parse_spec_row(cells[0].lower(), cells[1], data)

    return {
        "source": "topcpu",
        "url": url,
        "fetched_at": datetime.now().isoformat(),
        "data": data,
    }


# ── 通用搜尋（搜尋引擎輔助）────────────────────────────────────────────────────

def search_duckduckgo(chip_name: str) -> list[dict]:
    """
    用 DuckDuckGo HTML 搜尋找到相關頁面，
    回傳 [{title, url, snippet}, ...] 的列表
    """
    query = f"{chip_name} benchmark cinebench site:nanoreview.net OR site:topcpu.net OR site:notebookcheck.net"
    url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
    print(c_dim(f"  → 搜尋 DuckDuckGo: {chip_name}"))

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except requests.RequestException as e:
        print(c_red(f"  ✗ 搜尋失敗：{e}"))
        return []

    if not BS4_AVAILABLE:
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    results = []

    for result in soup.select(".result, .web-result")[:8]:
        title_el = result.select_one(".result__title, .result-title, a")
        link_el  = result.select_one("a.result__url, a[href]")
        snippet_el = result.select_one(".result__snippet, .result-snippet")

        if title_el and link_el:
            href = link_el.get("href", "")
            # DuckDuckGo 重定向 URL 處理
            if "duckduckgo.com/l/?uddg=" in href:
                try:
                    from urllib.parse import unquote, urlparse, parse_qs
                    parsed = urlparse(href)
                    qs = parse_qs(parsed.query)
                    href = unquote(qs.get("uddg", [""])[0])
                except Exception:
                    pass

            results.append({
                "title":   title_el.get_text(strip=True),
                "url":     href,
                "snippet": snippet_el.get_text(strip=True) if snippet_el else "",
            })

    return results


# ── 合併多來源資料 ─────────────────────────────────────────────────────────────

def merge_results(results: list[dict]) -> dict:
    """
    合併多個來源的資料。
    衝突時：若差異 > 10% 則標記 ~ 並記錄兩個值；否則取平均。
    """
    merged = {}
    sources_used = []

    numeric_fields = {
        "sc", "mc", "r23sc", "r23mc", "snl", "sb", "wle", "cb24g",
        "bw", "ram", "tdp", "trans", "tops", "rel", "llm", "gpuC"
    }

    for result in results:
        if "error" in result:
            continue
        source = result.get("source", "unknown")
        data   = result.get("data", {})
        if not data:
            continue
        sources_used.append(source)

        for key, val in data.items():
            if key.startswith("_"):  # 內部欄位跳過
                continue
            if key not in merged:
                merged[key] = {"values": [], "sources": []}
            merged[key]["values"].append(val)
            merged[key]["sources"].append(source)

    final = {"_sources": sources_used, "_conflicts": {}}

    for key, info in merged.items():
        vals = info["values"]
        srcs = info["sources"]

        if len(vals) == 1:
            final[key] = vals[0]
        elif key in numeric_fields:
            num_vals = [v for v in vals if isinstance(v, (int, float))]
            if len(num_vals) >= 2:
                min_v, max_v = min(num_vals), max(num_vals)
                avg = sum(num_vals) / len(num_vals)
                diff_ratio = (max_v - min_v) / avg if avg != 0 else 0
                if diff_ratio > 0.10:
                    # 差異 > 10%，標記衝突，使用較高的值（通常較新來源較準）
                    final[key] = max_v
                    final["_conflicts"][key] = {
                        "values": dict(zip(srcs, num_vals)),
                        "diff_pct": round(diff_ratio * 100, 1),
                        "confidence_downgraded": True,
                    }
                else:
                    # 差異在容忍範圍內，取平均
                    final[key] = round(avg, 1)
            elif num_vals:
                final[key] = num_vals[0]
            else:
                final[key] = vals[0]
        else:
            # 字串欄位：取第一個非空值
            final[key] = next((v for v in vals if v), vals[0])

    return final


# ── 產生符合 schema 的 JSON 草稿 ──────────────────────────────────────────────

def build_chip_draft(chip_name: str, merged: dict,
                     chip_type: str = "base", gen: int = 0) -> dict:
    """
    根據合併後的網路資料，產生符合 D 陣列 schema 的晶片 JSON 草稿。
    無法取得的欄位填 null，可信度由來源決定。
    """
    # 衝突欄位需降級為 ~
    conflicts    = merged.get("_conflicts", {})
    sources_used = merged.get("_sources", [])

    # 預設可信度：有來源 → ★；有衝突 → ~；無資料 → —
    def conf(field: str) -> str:
        if field not in merged or merged[field] is None:
            return "—"
        if field in conflicts:
            return "~"
        return "★"

    # 嘗試從名稱推斷 gen 和 type
    name_lower = chip_name.lower()
    if not gen:
        for g, kw in [(5,"m5"),(4,"m4"),(3,"m3"),(2,"m2"),(1,"m1")]:
            if kw in name_lower:
                gen = g
                break
    if chip_type == "base":
        for t, kws in [
            ("ultra", ["ultra"]),
            ("max",   ["max"]),
            ("pro",   ["pro"]),
            ("base",  ["base","air","mini"]),
            ("mobile",["iphone","a17","a18","a19","snapdragon 8","dimensity"]),
            ("win-arm",["snapdragon x"]),
            ("win-intel",["core ultra","core i","lunar lake","meteor lake","arrow lake","raptor"]),
            ("win-amd",["ryzen"]),
            ("gpu-nvidia",["rtx","gtx","nvidia"]),
            ("intel",["i5-","i7-","i9-"]),
        ]:
            if any(kw in name_lower for kw in kws):
                chip_type = t
                break

    def get(field, default=None):
        v = merged.get(field, default)
        return v if not str(field).startswith("_") else default

    draft = {
        "name":    chip_name,
        "gen":     gen,
        "type":    chip_type,
        "cpuC":    get("cpuC", "待補充"),
        "gpuC":    int(get("gpuC", 0)) if get("gpuC") else 0,
        # CB2024
        "sc":      get("sc"),
        "scS":     conf("sc"),
        "mc":      get("mc"),
        "mcS":     conf("mc"),
        # R23
        "r23sc":   get("r23sc"),
        "r23scS":  conf("r23sc"),
        "r23mc":   get("r23mc"),
        "r23mcS":  conf("r23mc"),
        # 3DMark
        "snl":     get("snl"),
        "snlS":    conf("snl"),
        "sb":      get("sb"),
        "sbS":     conf("sb"),
        "wle":     get("wle"),
        "wleS":    conf("wle"),
        "cb24g":   get("cb24g"),
        "cb24gS":  conf("cb24g"),
        # 規格
        "bw":      get("bw", 0),
        "ram":     int(get("ram", 16)) if get("ram") else 16,
        "proc":    get("proc", "待補充"),
        "tdp":     get("tdp", 0),
        "trans":   get("trans", 0),
        "tops":    get("tops", 0),
        "rel":     int(get("rel", datetime.now().year)) if get("rel") else datetime.now().year,
        # LLM（通常無法從網路直接取得，先用 null）
        "llm":     get("llm", 0),
        "ltag":    "lx",
        "lnote":   f"資料來源：{', '.join(sources_used) or '未知'}",
    }

    return draft


# ── 快取管理 ──────────────────────────────────────────────────────────────────

def save_cache(slug: str, data: dict):
    """儲存搜尋結果到 research_cache/{slug}.json"""
    path = CACHE_DIR / f"{slug}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(c_dim(f"  💾 快取已儲存：research_cache/{slug}.json"))


def load_cache(slug: str) -> Optional[dict]:
    """載入快取（存在且未過期則回傳，否則回傳 None）"""
    path = CACHE_DIR / f"{slug}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        cached_at = data.get("_cached_at", "")
        # 快取有效期：7 天
        if cached_at:
            from datetime import timedelta
            cached_dt = datetime.fromisoformat(cached_at)
            if datetime.now() - cached_dt < timedelta(days=7):
                return data
    except Exception:
        pass
    return None


# ── CLI 指令實作 ──────────────────────────────────────────────────────────────

def cmd_sources(args):
    """列出支援的資料來源"""
    print(c_bold("\n支援的資料來源：\n"))
    for key, info in SOURCES.items():
        print(f"  {c_cyan(key.ljust(16))} {info['name']}")
        print(f"  {'':16} 欄位：{', '.join(info['fields'])}")
        print(f"  {'':16} URL：{info['url_template'][:60]}...")
        print(f"  {'':16} slug 格式：{info['slug_hint']}")
        print(f"  {'':16} {c_dim(info['note'])}")
        print()


def cmd_fetch(args):
    """從指定來源抓取單一晶片數據"""
    source = args.source.lower()
    slug   = args.slug

    if source == "nanoreview":
        result = fetch_nanoreview(slug)
    elif source == "topcpu":
        result = fetch_topcpu(slug)
    else:
        print(c_red(f"❌ 不支援的來源：{source}"))
        print(f"   支援：nanoreview、topcpu")
        sys.exit(1)

    print(c_bold(f"\n來源：{result.get('source')} | URL：{result.get('url')}"))
    if "error" in result:
        print(c_red(f"❌ 錯誤：{result['error']}"))
    else:
        data = result.get("data", {})
        if data:
            print(c_green(f"✅ 找到 {len(data)} 個欄位："))
            for k, v in data.items():
                if not k.startswith("_"):
                    print(f"  {c_cyan(k.ljust(12))} {v}")
        else:
            print(c_yellow("⚠️  未解析到任何數值，可能需要手動查看頁面"))
    print()


def cmd_search(args):
    """搜尋晶片，嘗試多個來源"""
    chip_name = args.chip_name
    use_cache = not args.no_cache

    print(c_bold(f"\n🔍 搜尋晶片：{chip_name}\n"))

    # 產生 slug（小寫、空格換連字號）
    slug = chip_name.lower().replace(" ", "-").replace("(", "").replace(")", "").replace("/", "-")

    # 快取檢查
    cached = load_cache(slug) if use_cache else None
    if cached:
        print(c_yellow(f"  📦 使用快取（{cached.get('_cached_at','未知時間')}）"))
        _print_search_summary(chip_name, cached)
        return

    all_results = []

    # 1. DuckDuckGo 搜尋，找相關頁面 URL
    print(c_cyan("  [1/3] 搜尋 DuckDuckGo..."))
    ddg_results = search_duckduckgo(chip_name)
    if ddg_results:
        print(f"  找到 {len(ddg_results)} 個相關頁面：")
        for r in ddg_results[:4]:
            print(f"    • {r['title'][:50]} → {r['url'][:60]}")

    # 2. 嘗試 NanoReview
    print(c_cyan(f"\n  [2/3] 嘗試 NanoReview（slug: {slug}）..."))
    nr_result = fetch_nanoreview(slug)
    all_results.append(nr_result)
    if nr_result.get("data"):
        print(c_green(f"  ✅ NanoReview 找到 {len(nr_result['data'])} 個欄位"))
    else:
        print(c_yellow("  ⚠️  NanoReview 未取得數值"))

    # 3. 嘗試 TopCPU（首字大寫格式）
    topcpu_slug = "-".join(w.capitalize() for w in chip_name.split())
    print(c_cyan(f"\n  [3/3] 嘗試 TopCPU（slug: {topcpu_slug}）..."))
    time.sleep(0.5)  # 禮貌性延遲
    tc_result = fetch_topcpu(topcpu_slug)
    all_results.append(tc_result)
    if tc_result.get("data"):
        print(c_green(f"  ✅ TopCPU 找到 {len(tc_result['data'])} 個欄位"))
    else:
        print(c_yellow("  ⚠️  TopCPU 未取得數值"))

    # 合併結果
    merged = merge_results(all_results)

    # 建立快取
    cache_data = {
        "_chip_name":  chip_name,
        "_cached_at":  datetime.now().isoformat(),
        "_slug":       slug,
        "_ddg_results": ddg_results[:4],
        "raw_results": all_results,
        "merged":      merged,
    }
    save_cache(slug, cache_data)

    _print_search_summary(chip_name, cache_data)


def _print_search_summary(chip_name: str, cache_data: dict):
    """印出搜尋結果摘要"""
    merged = cache_data.get("merged", {})
    conflicts = merged.get("_conflicts", {})

    print(c_bold(f"\n{'='*55}"))
    print(c_bold(f"  搜尋結果摘要：{chip_name}"))
    print(c_bold(f"{'='*55}"))

    display_fields = [
        ("sc",    "CB2024 SC"),
        ("mc",    "CB2024 MC"),
        ("r23sc", "R23 SC"),
        ("r23mc", "R23 MC"),
        ("snl",   "Steel Nomad Lite"),
        ("sb",    "Solar Bay"),
        ("wle",   "Wild Life Extreme"),
        ("bw",    "頻寬 GB/s"),
        ("ram",   "最大 RAM GB"),
        ("proc",  "製程"),
        ("tdp",   "TDP W"),
        ("rel",   "發布年"),
        ("cpuC",  "CPU 核心"),
        ("gpuC",  "GPU 核心數"),
    ]

    any_found = False
    for field, label in display_fields:
        val = merged.get(field)
        if val is not None and not str(field).startswith("_"):
            any_found = True
            conf = "★" if field not in conflicts else c_yellow("~ (衝突)")
            conflict_info = ""
            if field in conflicts:
                c_info = conflicts[field]
                conflict_info = c_dim(f"  ← 差異 {c_info['diff_pct']}%：{c_info['values']}")
            print(f"  {label.ljust(18)} {c_green(str(val))}  [{conf}]{conflict_info}")

    if not any_found:
        print(c_yellow("  ⚠️  未從任何來源取得有效數值"))
        print(c_dim("  建議："))
        print(c_dim(f"    1. 確認 slug 格式是否正確：{cache_data.get('_slug')}"))
        print(c_dim( "    2. 嘗試手動查詢 nanoreview.net 或 topcpu.net"))
        print(c_dim( "    3. 使用 --no-cache 強制重新搜尋"))

    if conflicts:
        print(c_yellow(f"\n  ⚠️  {len(conflicts)} 個欄位有衝突，已自動降級為 ~ (估算值)"))

    sources = merged.get("_sources", [])
    print(c_dim(f"\n  使用來源：{', '.join(sources) or '無'}"))
    print(c_bold(f"{'='*55}\n"))


def cmd_suggest(args):
    """產生符合 schema 的 JSON 草稿（供 Victor 審查）"""
    chip_name = args.chip_name
    gen       = args.gen or 0
    chip_type = args.type or "base"

    slug = chip_name.lower().replace(" ", "-").replace("(", "").replace(")", "")

    # 嘗試讀取快取，沒有則先搜尋
    cached = load_cache(slug)
    if not cached:
        print(c_yellow("  快取不存在，先執行搜尋..."))
        cmd_search(args)
        cached = load_cache(slug)

    if not cached:
        print(c_red("❌ 搜尋失敗，無法產生草稿"))
        sys.exit(1)

    merged = cached.get("merged", {})
    draft  = build_chip_draft(chip_name, merged, chip_type, gen)

    print(c_bold(f"\n{'='*55}"))
    print(c_bold(f"  JSON 草稿：{chip_name}"))
    print(c_bold(f"  ⚠️  請 Victor 審查可信度標記後再提交！"))
    print(c_bold(f"{'='*55}"))
    print()
    print(json.dumps(draft, ensure_ascii=False, indent=2))
    print()

    # 儲存草稿到快取目錄
    draft_path = CACHE_DIR / f"{slug}.draft.json"
    draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    print(c_green(f"✅ 草稿已儲存：research_cache/{slug}.draft.json"))
    print(c_yellow("   確認無誤後執行：python researcher_tool.py submit \"" + chip_name + "\""))
    print()

    # 列出需要人工確認的欄位
    needs_review = []
    if draft.get("cpuC") == "待補充":
        needs_review.append("cpuC（CPU 核心配置）")
    if draft.get("proc") == "待補充":
        needs_review.append("proc（製程）")
    if draft.get("llm") == 0:
        needs_review.append("llm（LLM tok/s，需實測或查 llama.cpp 社群）")
    if draft.get("bw") == 0:
        needs_review.append("bw（記憶體頻寬，非常重要）")
    if draft.get("tops") == 0:
        needs_review.append("tops（Neural Engine TOPS）")

    if needs_review:
        print(c_yellow("  ⚠️  以下欄位需要人工補充："))
        for r in needs_review:
            print(f"    - {r}")
    print()


def cmd_submit(args):
    """完整流程：搜尋 → 格式化 → 驗證 → POST /chips"""
    chip_name = args.chip_name
    gen       = args.gen or 0
    chip_type = args.type or "base"
    slug      = chip_name.lower().replace(" ", "-").replace("(", "").replace(")", "")

    print(c_bold(f"\n🚀 提交流程：{chip_name}\n"))

    # 1. 讀取草稿（若存在）或重新 suggest
    draft_path = CACHE_DIR / f"{slug}.draft.json"
    if draft_path.exists() and not args.no_cache:
        print(c_cyan("  [1/4] 使用現有草稿..."))
        draft = json.loads(draft_path.read_text(encoding="utf-8"))
        print(c_dim("    " + json.dumps(draft, ensure_ascii=False)[:200] + "..."))
    else:
        print(c_cyan("  [1/4] 搜尋並產生草稿..."))
        cmd_suggest(args)
        if not draft_path.exists():
            print(c_red("❌ 草稿產生失敗"))
            sys.exit(1)
        draft = json.loads(draft_path.read_text(encoding="utf-8"))

    # 2. 呼叫 POST /validate 驗證格式
    print(c_cyan("\n  [2/4] 驗證格式..."))
    try:
        resp = requests.post(f"{API_BASE}/validate", json=draft, timeout=10)
        vresult = resp.json()
        if vresult.get("valid"):
            print(c_green("  ✅ 格式驗證通過"))
        else:
            print(c_red("  ❌ 格式驗證失敗："))
            for err in vresult.get("errors", []):
                print(f"     - {err}")
            print(c_yellow("  請修正草稿後重試"))
            sys.exit(1)
        if vresult.get("warnings"):
            print(c_yellow("  ⚠️  警告："))
            for w in vresult["warnings"]:
                print(f"     - {w}")
    except requests.RequestException:
        print(c_yellow("  ⚠️  無法連線 API 進行驗證，跳過（請確認 crud_server.py 已啟動）"))

    # 3. 確認提交
    print(c_bold(f"\n  即將提交晶片：{draft.get('name')}"))
    print(f"  type={draft.get('type')}, gen={draft.get('gen')}, proc={draft.get('proc')}")
    if args.yes:
        confirm = "y"
    else:
        confirm = input(c_yellow("\n  確認提交？[y/N]: ")).strip().lower()

    if confirm != "y":
        print("  已取消")
        return

    # 4. POST /chips
    print(c_cyan("\n  [4/4] 提交到 API..."))
    try:
        resp = requests.post(f"{API_BASE}/chips", json=draft, timeout=15)
        result = resp.json()
        if result.get("success"):
            print(c_green(f"  ✅ {result.get('message')}"))
            print(f"     chip_count: {result.get('chip_count')}")
            print(f"     backup: {result.get('backup')}")
        else:
            print(c_red(f"  ❌ API 回傳失敗：{result.get('detail', result)}"))
            sys.exit(1)
    except requests.RequestException as e:
        print(c_red(f"  ❌ 無法連線 API：{e}"))
        print(c_yellow("  請確認 crud_server.py 已啟動（python crud_server.py）"))
        sys.exit(1)


def cmd_update(args):
    """更新現有晶片（搜尋 → 格式化 → PUT /chips/{index}）"""
    index     = args.index
    chip_name = args.chip_name
    slug      = chip_name.lower().replace(" ", "-").replace("(", "").replace(")", "")

    print(c_bold(f"\n🔄 更新晶片 [{index}]：{chip_name}\n"))

    # 先取得現有晶片資料
    try:
        resp = requests.get(f"{API_BASE}/chips/{index}", timeout=10)
        existing = resp.json().get("chip", {})
        print(c_dim(f"  現有晶片：{existing.get('name')} (gen={existing.get('gen')}, type={existing.get('type')})"))
    except requests.RequestException:
        print(c_yellow("  ⚠️  無法連線 API 取得現有資料，將以搜尋結果為主"))
        existing = {}

    # 搜尋新資料
    args.gen  = args.gen or existing.get("gen", 0)
    args.type = args.type or existing.get("type", "base")
    cmd_suggest(args)

    draft_path = CACHE_DIR / f"{slug}.draft.json"
    if not draft_path.exists():
        print(c_red("❌ 草稿產生失敗"))
        sys.exit(1)

    draft = json.loads(draft_path.read_text(encoding="utf-8"))

    # 合併：現有資料的欄位優先（除非搜尋到新值）
    for field in ["name", "gen", "type", "cpuC", "gpuC", "ltag", "lnote"]:
        if existing.get(field) and draft.get(field) in (None, 0, "待補充", "lx"):
            draft[field] = existing[field]

    print(c_bold(f"\n  確認後執行 PUT /chips/{index}"))
    if args.yes:
        confirm = "y"
    else:
        confirm = input(c_yellow("  確認更新？[y/N]: ")).strip().lower()
    if confirm != "y":
        print("  已取消")
        return

    try:
        resp = requests.put(f"{API_BASE}/chips/{index}", json=draft, timeout=15)
        result = resp.json()
        if result.get("success"):
            print(c_green(f"  ✅ {result.get('message')}"))
        else:
            print(c_red(f"  ❌ {result.get('detail', result)}"))
    except requests.RequestException as e:
        print(c_red(f"  ❌ 無法連線 API：{e}"))
        sys.exit(1)


def cmd_audit_missing(args):
    """檢查所有晶片缺漏欄位，列出可從網路補充的項目"""
    print(c_bold("\n🔍 欄位缺漏審計\n"))

    try:
        resp = requests.get(f"{API_BASE}/chips", timeout=10)
        chips = resp.json().get("chips", [])
    except requests.RequestException:
        print(c_red("❌ 無法連線 API，請先啟動 crud_server.py"))
        sys.exit(1)

    # 可從網路補充的欄位
    web_fillable = {"sc", "mc", "r23sc", "r23mc", "snl", "sb", "wle", "cb24g"}

    print(f"  {'#':>3}  {'名稱':<35}  {'缺漏欄位'}")
    print(f"  {'-'*3}  {'-'*35}  {'-'*30}")

    count = 0
    for chip in chips:
        missing = []
        for field in web_fillable:
            if chip.get(field) is None:
                missing.append(field)
        if missing:
            count += 1
            print(f"  [{chip['index']:>2}] {chip['name']:<35}  {', '.join(missing)}")

    print(f"\n  共 {count} 顆晶片有缺漏欄位")
    print(c_dim("  使用 `python researcher_tool.py suggest \"晶片名稱\"` 嘗試從網路補充"))
    print()


def cmd_clear_cache(args):
    """清除 research_cache 目錄下的所有快取"""
    cache_files = list(CACHE_DIR.glob("*.json"))
    if not cache_files:
        print("快取目錄為空")
        return
    print(c_bold(f"\n即將刪除 {len(cache_files)} 個快取檔案"))
    confirm = input(c_yellow("確認清除？[y/N]: ")).strip().lower()
    if confirm == "y":
        for f in cache_files:
            f.unlink()
        print(c_green(f"✅ 已清除 {len(cache_files)} 個快取"))
    else:
        print("已取消")


# ── 主程式 ────────────────────────────────────────────────────────────────────

def main():
    if not BS4_AVAILABLE:
        print(c_yellow("⚠️  beautifulsoup4 未安裝，網頁解析功能將受限"))
        print(c_yellow("   請執行：pip install beautifulsoup4 lxml"))
        print()

    parser = argparse.ArgumentParser(
        description="Agent Researcher — 從網路採集晶片 Benchmark 數據",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用範例:
  python researcher_tool.py sources
  python researcher_tool.py search "M6 Pro"
  python researcher_tool.py search "M6 Pro" --no-cache
  python researcher_tool.py fetch nanoreview "apple-m6-pro"
  python researcher_tool.py suggest "M6 Pro" --gen 6 --type pro
  python researcher_tool.py submit "M6 Pro" --gen 6 --type pro --yes
  python researcher_tool.py update 61 "M5 Pro"
  python researcher_tool.py audit-missing
  python researcher_tool.py clear-cache
        """
    )

    sub = parser.add_subparsers(dest="command")

    # sources
    sub.add_parser("sources", help="列出支援的資料來源")

    # fetch
    p_fetch = sub.add_parser("fetch", help="從指定來源抓取單一晶片數據")
    p_fetch.add_argument("source", help="來源名稱（nanoreview/topcpu）")
    p_fetch.add_argument("slug",   help="晶片 slug（如 apple-m5-pro）")

    # search
    p_search = sub.add_parser("search", help="搜尋晶片，嘗試多個來源")
    p_search.add_argument("chip_name", help="晶片名稱（如 M6 Pro）")
    p_search.add_argument("--no-cache", action="store_true", help="忽略快取，強制重新搜尋")

    # suggest
    p_suggest = sub.add_parser("suggest", help="產生符合 schema 的 JSON 草稿")
    p_suggest.add_argument("chip_name", help="晶片名稱")
    p_suggest.add_argument("--gen",  type=int, default=0, help="世代編號（如 6）")
    p_suggest.add_argument("--type", default="base",      help="類型（base/pro/max/ultra 等）")
    p_suggest.add_argument("--no-cache", action="store_true")

    # submit
    p_submit = sub.add_parser("submit", help="完整流程：搜尋 → 格式化 → POST /chips")
    p_submit.add_argument("chip_name", help="晶片名稱")
    p_submit.add_argument("--gen",  type=int, default=0)
    p_submit.add_argument("--type", default="base")
    p_submit.add_argument("--no-cache", action="store_true")
    p_submit.add_argument("--yes", "-y", action="store_true", help="不詢問直接提交")

    # update
    p_update = sub.add_parser("update", help="更新現有晶片（PUT /chips/{index}）")
    p_update.add_argument("index",     type=int, help="晶片 D 陣列 index")
    p_update.add_argument("chip_name", help="晶片名稱（用於搜尋）")
    p_update.add_argument("--gen",  type=int, default=0)
    p_update.add_argument("--type", default=None)
    p_update.add_argument("--no-cache", action="store_true")
    p_update.add_argument("--yes", "-y", action="store_true")

    # audit-missing
    sub.add_parser("audit-missing", help="列出所有晶片中可從網路補充的缺漏欄位")

    # clear-cache
    sub.add_parser("clear-cache", help="清除 research_cache 目錄")

    args = parser.parse_args()

    dispatch = {
        "sources":       cmd_sources,
        "fetch":         cmd_fetch,
        "search":        cmd_search,
        "suggest":       cmd_suggest,
        "submit":        cmd_submit,
        "update":        cmd_update,
        "audit-missing": cmd_audit_missing,
        "clear-cache":   cmd_clear_cache,
    }

    if args.command is None:
        parser.print_help()
    elif args.command in dispatch:
        dispatch[args.command](args)
    else:
        print(c_red(f"❌ 未知指令：{args.command}"))
        sys.exit(1)


if __name__ == "__main__":
    main()
