"""
TarkovOffline - Batch Steam Screenshot Scanner (100% Safe, Zero BattlEye Risk)
Reads Escape from Tarkov Steam screenshots (app id 3932890) via local RapidOCR,
extracts game mode/version/level, active & completed trader tasks, and objective progress,
and exports a TarkovOffline v2.0 backup JSON ready for import or Google Drive sync.

Usage:
  py scripts/scan_steam_screenshots.py
  py scripts/scan_steam_screenshots.py --dir "C:\\path\\to\\screenshots"
  py scripts/scan_steam_screenshots.py --merge old_save.json --out my_save.json
"""

import argparse
import collections
import difflib
import glob
import json
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "public", "data")
STEAM_APP_ID = "3932890"


def find_steam_screenshot_dirs() -> List[str]:
    candidates = [
        rf"C:\Program Files (x86)\Steam\userdata\*\760\remote\{STEAM_APP_ID}\screenshots",
        rf"C:\Program Files\Steam\userdata\*\760\remote\{STEAM_APP_ID}\screenshots",
        rf"D:\Steam\userdata\*\760\remote\{STEAM_APP_ID}\screenshots",
        rf"E:\Steam\userdata\*\760\remote\{STEAM_APP_ID}\screenshots",
    ]
    found = []
    for pat in candidates:
        found.extend(glob.glob(pat))
    return sorted(set(found))


def norm_text(s: str) -> str:
    s = (s or "").lower().strip()
    s = re.sub(r"[\s…\.。·,，:：!！?？\-_—–\"'“”‘’()（）\[\]【】]", "", s)
    return s


def box_bounds(box: List[List[float]]) -> Tuple[float, float, float, float]:
    xs = [p[0] for p in box]
    ys = [p[1] for p in box]
    return min(xs), min(ys), max(xs), max(ys)


def load_databases() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    with open(os.path.join(DATA_DIR, "tasks.json"), "r", encoding="utf-8") as f:
        tasks = json.load(f).get("tasks", [])
    with open(os.path.join(DATA_DIR, "hideout.json"), "r", encoding="utf-8") as f:
        stations = json.load(f).get("stations", [])
    return tasks, stations


def match_task_title(
    text: str,
    tasks: List[Dict[str, Any]],
    preferred_trader: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    q = norm_text(text)
    if len(q) < 2:
        return None

    best = None
    best_score = 0.0

    for t in tasks:
        t_norm = norm_text(t["title"])
        if not t_norm:
            continue

        # Also compare without leading [UNTAR 管控] prefix so partial OCR hits still match cleanly
        t_short = re.sub(r"^untar管控", "", t_norm)
        q_short = re.sub(r"^untar管控", "", q)

        if q == t_norm or (len(q_short) >= 2 and q_short == t_short):
            score = 1.0
        else:
            score = difflib.SequenceMatcher(None, q, t_norm).ratio()
            if t_short and q_short and len(q_short) >= 2:
                score = max(score, difflib.SequenceMatcher(None, q_short, t_short).ratio())
            # Boost exact prefix/substring for truncated long titles
            if len(q) >= 4 and (q in t_norm or t_norm in q):
                score = max(score, 0.86)

        if preferred_trader and t.get("trader") == preferred_trader:
            score += 0.08

        if score > best_score:
            best_score = score
            best = t

    if best and best_score >= 0.82:
        return best
    return None


def detect_checkbox_checked(img_np: np.ndarray, label_box: List[List[float]]) -> bool:
    """
    Heuristic: check the small square checkbox immediately to the left of the OCR label '显示已完成'.
    In EFT 1.4 dark UI, an unchecked box is dark grey border with black interior;
    a checked box contains a bright white/light-grey checkmark inside.
    """
    h, w = img_np.shape[:2]
    x1, y1, x2, y2 = box_bounds(label_box)
    box_h = max(12.0, y2 - y1)
    cx2 = int(max(0, x1 - 4))
    cx1 = int(max(0, cx2 - box_h * 1.4))
    cy1 = int(max(0, y1 - 2))
    cy2 = int(min(h, y2 + 2))
    if cx2 <= cx1 or cy2 <= cy1:
        return False

    patch = img_np[cy1:cy2, cx1:cx2]
    # Look at the interior of the checkbox region (exclude outer border pixels)
    if patch.shape[0] < 8 or patch.shape[1] < 8:
        return False
    inner = patch[3:-3, 3:-3]
    if inner.size == 0:
        return False
    lum = inner.mean(axis=2)
    bright_ratio = float((lum > 140).mean())
    return bright_ratio > 0.12


def is_green_or_completed_row(img_np: np.ndarray, box: List[List[float]]) -> bool:
    """Check if the task row left badge/icon has EFT's green/cyan completed highlight."""
    h, w = img_np.shape[:2]
    x1, y1, x2, y2 = box_bounds(box)
    ix1 = int(max(0, x1 - (y2 - y1) * 1.8))
    ix2 = int(max(0, x1 - 2))
    iy1 = int(max(0, y1))
    iy2 = int(min(h, y2))
    if ix2 <= ix1 or iy2 <= iy1:
        return False
    patch = img_np[iy1:iy2, ix1:ix2]
    if patch.size == 0:
        return False
    r, g, b = patch[:, :, 0].astype(float), patch[:, :, 1].astype(float), patch[:, :, 2].astype(float)
    green_pixels = ((g - r) > 35) & ((g - b) > 15) & (g > 110)
    return float(green_pixels.mean()) > 0.12


def parse_screenshot(
    img_path: str,
    ocr: RapidOCR,
    tasks: List[Dict[str, Any]],
    stations: List[Dict[str, Any]],
    img_input: Optional[Image.Image] = None,
) -> Dict[str, Any]:
    img = (img_input if img_input is not None else Image.open(img_path)).convert("RGB")
    img_np = np.array(img)
    h, w = img_np.shape[:2]

    res, _ = ocr(img_np)
    lines = []
    if res:
        for box, txt, score in res:
            lines.append({
                "box": box,
                "bounds": box_bounds(box),
                "text": txt.strip(),
                "score": float(score),
            })

    full_text = "\n".join(l["text"] for l in lines)
    info: Dict[str, Any] = {
        "file": os.path.basename(img_path),
        "screen_type": "unknown",
        "version": None,
        "mode": None,
        "player_level": None,
        "trader": None,
        "show_completed_checked": None,
        "active_tasks": [],
        "completed_tasks": [],
        "daily_tasks": [],
        "unmatched_left_rows": [],
        "objective_progress": {},
        "hideout_levels": {},
    }

    # 1. Extract version & mode (bottom-left: supports "1.4.0.1.49629 | PvP S", "PvPS", "PvE", "PvP")
    ver_m = re.search(r"(\d+\.\d+\.\d+(?:\.\d+)+)\s*\|?\s*(PvP\s*S|PvE|PvP)", full_text, re.IGNORECASE)
    if ver_m:
        info["version"] = ver_m.group(1)
        info["mode"] = re.sub(r"\s+", "", ver_m.group(2)).lower()
    else:
        for l in lines:
            x1, y1, _, _ = l["bounds"]
            if y1 > h * 0.88 and x1 < w * 0.30:
                m2 = re.search(r"(PvP\s*S|PvE|PvP)", l["text"], re.IGNORECASE)
                if m2:
                    info["mode"] = re.sub(r"\s+", "", m2.group(1)).lower()

    # 2. Extract player level (top-right PMC level badge or '商人当前态度' row, NOT '下一信任度等级')
    for l in lines:
        x1, y1, _, _ = l["bounds"]
        if y1 < h * 0.16:
            txt_s = l["text"].strip()
            # 'LVL 12' on the current attitude row (y ~ 0.10-0.145)
            lm = re.search(r"(?:LVL|Lv\.?)\s*(\d{1,2})", txt_s, re.IGNORECASE)
            if lm and x1 > w * 0.65 and "下一" not in txt_s:
                lvl_val = int(lm.group(1))
                if 1 <= lvl_val <= 79:
                    if info["player_level"] is None or lvl_val > info["player_level"]:
                        info["player_level"] = lvl_val
        # Also detect standalone PMC level badge next to portrait (top-right, ~x=0.89-0.93, y<0.10)
        if y1 < h * 0.10 and w * 0.87 < x1 < w * 0.94 and re.fullmatch(r"\d{1,2}", l["text"].strip()):
            lvl_val = int(l["text"].strip())
            if 1 <= lvl_val <= 79:
                info["player_level"] = lvl_val

    # 3. Classify screen type
    if any(k in full_text for k in ("当前经验值", "剩余经验值", "专精")):
        info["screen_type"] = "skills"
        # Level big badge on left side of skills bar
        if info["player_level"] is None:
            for l in lines:
                x1, y1, _, _ = l["bounds"]
                if y1 < h * 0.22 and x1 < w * 0.22 and re.fullmatch(r"\d{1,2}", l["text"].strip()):
                    info["player_level"] = int(l["text"].strip())
        return info

    is_task_screen = any(k in full_text for k in ("显示已完成", "显示未解锁", "信任度等级", "核心任务", "行动任务"))
    if is_task_screen:
        info["screen_type"] = "trader_tasks"

        # Detect '显示已完成' checkbox state
        for l in lines:
            if "显示已完成" in l["text"]:
                info["show_completed_checked"] = detect_checkbox_checked(img_np, l["box"])
                break

        # Collect left-column rows sorted top-to-bottom (skip top trader strip & footer)
        left_rows = [
            l for l in lines
            if l["bounds"][0] < w * 0.29 and h * 0.27 < l["bounds"][1] < h * 0.90
        ]
        left_rows.sort(key=lambda l: l["bounds"][1])

        in_daily_section = False
        candidate_titles = []
        skip_prefixes = ("显示已完成", "显示未解锁", "信任度等级", "核心任务", "完成", "更换")

        for l in left_rows:
            txt = l["text"].strip()
            if not txt:
                continue
            if "行动任务" in txt:
                in_daily_section = True
                continue
            if any(k in txt for k in ("信任度等级", "核心任务")):
                in_daily_section = False
                continue
            if any(txt.startswith(p) for p in skip_prefixes):
                continue
            # Ignore timer rows like 23:14:03
            if re.search(r"\d{1,2}:\d{2}:\d{2}", txt):
                continue
            # Strip trailing arrow symbols
            clean_txt = re.sub(r"[\s>›»·]+$", "", txt).strip()
            if len(clean_txt) < 2:
                continue
            if in_daily_section:
                info["daily_tasks"].append(clean_txt)
                continue
            candidate_titles.append((clean_txt, l["box"]))

        # First pass: infer active trader by majority vote of unambiguous matches
        trader_votes = collections.Counter()
        for txt, _ in candidate_titles:
            m = match_task_title(txt, tasks)
            if m:
                trader_votes[m["trader"]] += 1
        if trader_votes:
            info["trader"] = trader_votes.most_common(1)[0][0]

        # Second pass: match tasks preferring inferred trader
        seen_ids = set()
        for txt, box in candidate_titles:
            m = match_task_title(txt, tasks, preferred_trader=info["trader"])
            if not m:
                info["unmatched_left_rows"].append(txt)
                continue
            tid = m["id"]
            if tid in seen_ids:
                continue
            seen_ids.add(tid)

            entry = {
                "id": tid,
                "title": m["title"],
                "trader": m["trader"],
                "ocr_text": txt,
            }
            if info["show_completed_checked"] and is_green_or_completed_row(img_np, box):
                info["completed_tasks"].append(entry)
            else:
                info["active_tasks"].append(entry)

        # Parse active task title & objective fractions in the right panel
        right_rows = [
            l for l in lines
            if l["bounds"][0] >= w * 0.29 and h * 0.20 < l["bounds"][1] < h * 0.88
        ]
        right_rows.sort(key=lambda l: l["bounds"][1])

        detail_task = None
        for l in right_rows:
            if l["bounds"][1] < h * 0.28:
                m = match_task_title(l["text"], tasks, preferred_trader=info["trader"])
                if m:
                    detail_task = m
                    break

        if detail_task:
            obj_progress = []
            for l in right_rows:
                if l["bounds"][1] < h * 0.42:
                    continue
                if l["text"].strip() in ("奖励", "Rewards"):
                    break
                fm = re.search(r"(\d+)\s*/\s*(\d+)", l["text"])
                if fm:
                    cur_v, max_v = int(fm.group(1)), int(fm.group(2))
                    obj_progress.append({
                        "text": l["text"].strip(),
                        "current": cur_v,
                        "total": max_v,
                        "done": cur_v >= max_v and max_v > 0,
                    })
            if obj_progress:
                info["objective_progress"][detail_task["id"]] = obj_progress

        return info

    # 4. Hideout screen fallback (if screenshot shows station names + levels)
    if "藏身处" in full_text and any(st["name"] in full_text for st in stations[:10]):
        info["screen_type"] = "hideout"
        for st in stations:
            name = st["name"]
            for l in lines:
                if name in l["text"]:
                    # Search nearby text on same line for level number
                    lm = re.search(r"(?:Lv\.?|等级)\s*(\d)", l["text"], re.IGNORECASE)
                    if lm:
                        info["hideout_levels"][st["id"]] = int(lm.group(1))
        return info

    return info


def main():
    parser = argparse.ArgumentParser(description="Batch scan Steam Tarkov screenshots into TarkovOffline v2.0 JSON")
    parser.add_argument("--dir", type=str, default=None, help="Path to Steam screenshots folder")
    parser.add_argument("--out", type=str, default=None, help="Output backup JSON path")
    parser.add_argument("--merge", type=str, default=None, help="Optional existing backup JSON to merge into")
    parser.add_argument("--since", type=str, default=None, help="Only scan files named >= YYYYMMDD")
    args = parser.parse_args()

    target_dir = args.dir
    if not target_dir:
        dirs = find_steam_screenshot_dirs()
        if not dirs:
            print("[ERROR] 未自动找到 Steam 塔科夫截图目录 (3932890)，请使用 --dir 指定路径。")
            return
        target_dir = dirs[0]

    imgs = sorted(
        p for p in glob.glob(os.path.join(target_dir, "*"))
        if os.path.splitext(p)[1].lower() in (".jpg", ".jpeg", ".png", ".webp")
    )
    if args.since:
        key = args.since.replace("-", "")
        imgs = [p for p in imgs if os.path.basename(p)[:8] >= key]

    if not imgs:
        print(f"[INFO] 目录中没有找到截图: {target_dir}")
        return

    print("=" * 64)
    print(f" 逃离塔科夫 Steam 截图批量识别工具 (100% 本地 OCR · 零封号)")
    print(f" 目录: {target_dir}  (共 {len(imgs)} 张)")
    print("=" * 64)

    tasks, stations = load_databases()
    ocr = RapidOCR()

    # Load existing backup if merging
    merged_backup: Dict[str, Any] = {
        "version": "2.0",
        "exportedAt": datetime.now().isoformat(),
        "tasks": {"completed": {}, "objectives": {}, "mode": "pve", "faction": "all"},
        "hideout": {"stations": {}, "items": {}},
        "stash": {},
        "scanMeta": {
            "source": "steam_screenshots",
            "gameVersion": None,
            "playerLevel": None,
            "activeTasks": {},
            "objectiveProgress": {},
            "warnings": [],
        },
    }
    if args.merge and os.path.exists(args.merge):
        with open(args.merge, "r", encoding="utf-8") as f:
            old = json.load(f)
        if old.get("tasks"):
            merged_backup["tasks"].update(old["tasks"])
        if old.get("hideout"):
            merged_backup["hideout"].update(old["hideout"])
        if old.get("stash"):
            merged_backup["stash"].update(old["stash"])

    any_unchecked_warning = False
    completed_count = 0
    active_map: Dict[str, List[str]] = collections.defaultdict(list)
    unmatched_all = []

    for idx, p in enumerate(imgs, 1):
        res = parse_screenshot(p, ocr, tasks, stations)
        print(f"\n[{idx}/{len(imgs)}] {res['file']} -> 类型: {res['screen_type']}", end="")
        if res["version"]:
            merged_backup["scanMeta"]["gameVersion"] = res["version"]
            print(f" | 版本: {res['version']}", end="")
        if res["mode"]:
            merged_backup["tasks"]["mode"] = res["mode"]
            print(f" | 模式: {res['mode'].upper()}", end="")
        if res["player_level"] is not None:
            cur_lvl = merged_backup["scanMeta"]["playerLevel"]
            if cur_lvl is None or res["player_level"] > cur_lvl:
                merged_backup["scanMeta"]["playerLevel"] = res["player_level"]
            print(f" | 等级: Lv.{res['player_level']}", end="")
        if res["trader"]:
            print(f" | 商人: {res['trader']}", end="")
        print()

        if res["screen_type"] == "trader_tasks":
            if res["show_completed_checked"] is False:
                any_unchecked_warning = True
                print("  [!] 提示: 该截图未勾选「显示已完成」，仅记录进行中任务与子目标进度。")

            if res["active_tasks"]:
                names = [t["title"] for t in res["active_tasks"]]
                print(f"  进行中 ({len(names)}): {', '.join(names)}")
                for t in res["active_tasks"]:
                    active_map[t["trader"]].append(t["title"])
                    merged_backup["scanMeta"]["activeTasks"][t["id"]] = t["title"]

            if res["completed_tasks"]:
                names = [t["title"] for t in res["completed_tasks"]]
                print(f"  已完成 ({len(names)}): {', '.join(names)}")
                for t in res["completed_tasks"]:
                    merged_backup["tasks"]["completed"][t["id"]] = True
                    completed_count += 1

            if res["daily_tasks"]:
                print(f"  日常行动任务 (已跳过导入): {', '.join(res['daily_tasks'])}")

            if res["objective_progress"]:
                for tid, progs in res["objective_progress"].items():
                    merged_backup["scanMeta"]["objectiveProgress"][tid] = progs
                    # Mark completed sub-objectives if progress matches task objectives
                    p_str = ", ".join(f"{x['current']}/{x['total']}" for x in progs)
                    print(f"  子目标进度 [{tid}]: {p_str}")

            if res["unmatched_left_rows"]:
                unmatched_all.extend(res["unmatched_left_rows"])
                print(f"  [?] 未匹配文本: {', '.join(res['unmatched_left_rows'])}")

        elif res["screen_type"] == "hideout" and res["hideout_levels"]:
            merged_backup["hideout"]["stations"].update(res["hideout_levels"])
            print(f"  藏身处设施等级: {res['hideout_levels']}")

    if any_unchecked_warning:
        merged_backup["scanMeta"]["warnings"].append(
            "部分商人截图未勾选「显示已完成」，因此未自动勾选已完成任务；请勾选后重新 F12 截图再扫一次即可同步完成状态。"
        )

    out_path = args.out or os.path.join(
        BASE_DIR,
        f"tarkov_steam_scan_save_{datetime.now().strftime('%Y-%m-%d')}.json",
    )
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(merged_backup, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 64)
    print(f"[OK] 扫描完成！")
    print(f"     模式: {merged_backup['tasks']['mode'].upper()} | 版本: {merged_backup['scanMeta']['gameVersion'] or '未知'} | 等级: Lv.{merged_backup['scanMeta']['playerLevel'] or '?'}")
    print(f"     识别进行中任务: {len(merged_backup['scanMeta']['activeTasks'])} 项 | 识别已完成任务: {completed_count} 项")
    if unmatched_all:
        print(f"     未匹配行: {', '.join(dict.fromkeys(unmatched_all))}")
    if any_unchecked_warning:
        print("     [!] 提醒: 下次截图请勾选左上角「显示已完成」，即可一键导出完整已完成任务进度。")
    print(f"     输出文件: {out_path}")
    print("     使用方法: 打开网页「💾 进度与备份」->「📂 导入本地战术进度备份 JSON」导入即可。")
    print("=" * 64)


if __name__ == "__main__":
    main()
