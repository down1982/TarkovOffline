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
from scripts.ocr_engine import get_ocr_engine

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


def detect_trader_attitude(
    img_np: np.ndarray,
    lines: List[Dict[str, Any]],
    ocr: Any,
    h: int,
    w: int,
) -> Tuple[Optional[int], Optional[float]]:
    """
    Extract current trader Loyalty Level (1..4) and reputation (e.g. 0.20, 0.90) from the
    top-right '商人当前态度:' row. Reads the Roman numeral square badge immediately to the
    right of '商人当前态度:' by cropping strictly inside the light-grey square border.
    """
    anchor = None
    for l in lines:
        x1, y1, x2, y2 = l["bounds"]
        if y1 < h * 0.18 and x1 > w * 0.62 and ("商人当前态度" in l["text"] or "standing" in l["text"].lower()):
            anchor = (x1, y1, x2, y2)
            break
    if not anchor:
        return None, None

    ax1, ay1, ax2, ay2 = anchor
    ayc = (ay1 + ay2) * 0.5
    bh = max(12.0, ay2 - ay1)

    # 1. Reputation float on the same horizontal row (e.g. '0.20', '0.90', '1.45')
    trader_rep: Optional[float] = None
    for l in lines:
        lx1, ly1, lx2, ly2 = l["bounds"]
        lyc = (ly1 + ly2) * 0.5
        if abs(lyc - ayc) <= bh * 0.9 and lx1 > ax2 and lx1 < w * 0.86:
            rm = re.fullmatch(r"([+-]?\d+\.\d{1,2})", l["text"].strip())
            if rm:
                try:
                    val = float(rm.group(1))
                    if -2.0 <= val <= 10.0:
                        trader_rep = val
                        break
                except ValueError:
                    pass

    # 2. Loyalty Level square badge immediately right of '商人当前态度:'
    trader_ll: Optional[int] = None
    try:
        import cv2
        rx1 = max(0, int(ax2 + bh * 0.12))
        rx2 = min(w, int(ax2 + bh * 1.38))
        ry1 = max(0, int(ay1 - bh * 0.18))
        ry2 = min(h, int(ay2 + bh * 0.18))
        if rx2 - rx1 >= 10 and ry2 - ry1 >= 10:
            roi = img_np[ry1:ry2, rx1:rx2]
            g = cv2.cvtColor(roi, cv2.COLOR_RGB2GRAY)
            # Check for gold/yellow LL4 crown icon (R > 165, G > 130, B < 95)
            r_ch = roi[:, :, 0].astype(float)
            g_ch = roi[:, :, 1].astype(float)
            b_ch = roi[:, :, 2].astype(float)
            gold_ratio = float(((r_ch > 160) & (g_ch > 125) & (b_ch < 95) & ((r_ch - b_ch) > 60)).mean())
            if gold_ratio > 0.08:
                trader_ll = 4
            else:
                ys, xs = np.where(g > 110)
                if ys.size >= 25:
                    by1, by2 = int(ys.min()), int(ys.max())
                    bx1, bx2 = int(xs.min()), int(xs.max())
                    sh, sw = by2 - by1, bx2 - bx1
                    if sh >= 10 and sw >= 10:
                        # Clamp width to square so neighboring LVL icon cannot bleed in
                        bx2 = min(bx2, bx1 + int(sh * 1.15))
                        sw = bx2 - bx1
                        iy1, iy2 = by1 + max(2, int(sh * 0.18)), by2 - max(2, int(sh * 0.18))
                        ix1, ix2 = bx1 + max(2, int(sw * 0.15)), bx2 - max(2, int(sw * 0.15))
                        if iy2 > iy1 and ix2 > ix1:
                            inner = g[iy1:iy2, ix1:ix2]
                            _, thr = cv2.threshold(inner, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
                            pad = cv2.copyMakeBorder(
                                cv2.cvtColor(thr, cv2.COLOR_GRAY2RGB),
                                12, 12, 20, 20, cv2.BORDER_CONSTANT, value=(255, 255, 255),
                            )
                            pad2 = cv2.resize(pad, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
                            txt = ""
                            if hasattr(ocr, "recognize_crop"):
                                txt, _ = ocr.recognize_crop(pad2)
                            norm_r = (
                                txt.strip()
                                .replace("Ⅰ", "I").replace("Ⅱ", "II").replace("Ⅲ", "III").replace("Ⅳ", "IV")
                                .replace("1", "I").replace("l", "I").replace("|", "I").upper()
                            )
                            roman_map = {"I": 1, "II": 2, "III": 3, "IV": 4}
                            if norm_r in roman_map:
                                trader_ll = roman_map[norm_r]
                            else:
                                # Fallback: count vertical dark strokes inside badge (I=1, II=2, III=3)
                                dark = (thr == 0).astype(np.uint8)
                                n_cc, _, stats_cc, _ = cv2.connectedComponentsWithStats(dark)
                                valid = [
                                    stats_cc[i] for i in range(1, n_cc)
                                    if stats_cc[i, cv2.CC_STAT_AREA] >= max(5, inner.size * 0.02)
                                ]
                                if 1 <= len(valid) <= 3:
                                    trader_ll = len(valid)
    except Exception:
        pass

    return trader_ll, trader_rep


def detect_checkbox_checked(img_np: np.ndarray, label_box: List[List[float]]) -> bool:
    """
    Check the small square checkbox immediately to the left of the OCR label '显示已完成'.
    In EFT 1.4 dark UI, the checkbox sits ~0.4..1.4*box_h to the left of the label.
    We locate its bright border box and check whether the inner core contains the checkmark.
    """
    h, w = img_np.shape[:2]
    x1, y1, x2, y2 = box_bounds(label_box)
    box_h = max(14.0, y2 - y1)
    cx2 = int(max(0, x1 - box_h * 0.25))
    cx1 = int(max(0, x1 - box_h * 1.85))
    cy1 = int(max(0, y1 - box_h * 0.25))
    cy2 = int(min(h, y2 + box_h * 0.25))
    if cx2 - cx1 < 10 or cy2 - cy1 < 10:
        return False

    patch = img_np[cy1:cy2, cx1:cx2]
    lum = patch.mean(axis=2)
    # Locate the square checkbox outline (border pixels have lum > 70)
    ys, xs = np.where(lum > 70)
    if ys.size < 12:
        return False
    by1, by2 = int(ys.min()), int(ys.max())
    bx1, bx2 = int(xs.min()), int(xs.max())
    bh, bw = by2 - by1, bx2 - bx1
    if bh < 8 or bw < 8:
        return False
    # Crop strict interior (25% inset from all 4 borders so border pixels are excluded)
    iy1 = by1 + max(2, int(bh * 0.25))
    iy2 = by2 - max(2, int(bh * 0.25))
    ix1 = bx1 + max(2, int(bw * 0.25))
    ix2 = bx2 - max(2, int(bw * 0.25))
    if iy2 <= iy1 or ix2 <= ix1:
        return False
    inner = lum[iy1:iy2, ix1:ix2]
    # Unchecked interior is near-black (~10-25); checked interior contains a grey/white checkmark (>70)
    return float((inner > 70).mean()) > 0.08


def classify_task_row(img_np: np.ndarray, box: List[List[float]]) -> str:
    """
    Classify an EFT 1.4 trader task row by its exact background tint in the left task column:
      - 'selected'  : light khaki/beige highlight (RGB ~160,158,145, lum >= 90)
      - 'completed' : deep slate-blue row (RGB ~12,23,30, B - R >= 6 and G - R >= 3)
      - 'active'    : dark warm brown/amber row (RGB ~32,22,10, R - B >= 8)
      - 'failed'    : dark crimson/red row (R - G >= 20 and R - B >= 22)
      - 'neutral'   : dark neutral grey (unaccepted/available or locked)
    """
    h, w = img_np.shape[:2]
    x1, y1, x2, y2 = box_bounds(box)
    yc = int((y1 + y2) * 0.5)
    hh = max(4, int((y2 - y1) * 0.35))
    sy1 = max(0, yc - hh)
    sy2 = min(h, yc + hh)

    # Pure background strip on the right half of the left column (avoids icon & title text)
    sx1 = max(int(x2 + 12), int(w * 0.215))
    sx2 = int(w * 0.282)
    if sx2 - sx1 < 12:
        sx1 = min(int(w * 0.26), int(x2 + 6))
        sx2 = int(w * 0.288)
    if sx2 - sx1 < 6 or sy2 <= sy1:
        # Fallback: sample strip just above the text
        sy1 = max(0, int(y1 - max(6, (y2 - y1) * 0.45)))
        sy2 = max(sy1 + 2, int(y1 - 2))
        sx1 = max(0, int(x1))
        sx2 = min(int(w * 0.285), int(max(x2, x1 + 40)))

    patch = img_np[sy1:sy2, sx1:sx2]
    if patch.size == 0:
        return "neutral"

    # Median per channel ignores stray '>' chevron or watermark edge pixels
    r = float(np.median(patch[:, :, 0]))
    g = float(np.median(patch[:, :, 1]))
    b = float(np.median(patch[:, :, 2]))
    lum = (r + g + b) / 3.0

    if lum >= 90.0:
        return "selected"
    if lum >= 10.0 and (b - r) >= 6.0 and (g - r) >= 3.0:
        return "completed"
    if lum >= 10.0 and (r - g) >= 20.0 and (r - b) >= 22.0:
        return "failed"
    if lum >= 10.0 and (r - b) >= 8.0:
        return "active"
    return "neutral"


def parse_detail_task_status(
    lines: List[Dict[str, Any]],
    img_np: np.ndarray,
    h: int,
    w: int,
) -> Optional[str]:
    """
    Determine the status of the currently selected task from the top-right status label
    directly underneath the PMC portrait (y ~ 0.21..0.27, x ~ 0.85..0.99), plus pixel color fallback.
    Returns: 'completed' | 'active' | 'available' | 'failed' | None
    """
    status_texts = []
    for l in lines:
        x1, y1, x2, y2 = l["bounds"]
        if h * 0.205 <= y1 <= h * 0.275 and x1 >= w * 0.85:
            t = l["text"].strip()
            # Ignore Roman numeral trader LL badge (I/II/III/IV)
            if t and not re.fullmatch(r"[IVX1-4]+", t):
                status_texts.append(t)

    joined = " ".join(status_texts)
    joined_low = joined.lower()

    if any(k in joined for k in ("进行中", "等待完成", "可完成")) or any(
        k in joined_low for k in ("active", "started", "ready")
    ):
        return "active"
    if "失败" in joined or "failed" in joined_low:
        return "failed"
    if any(k in joined for k in ("可接取", "未开始", "锁定")) or any(
        k in joined_low for k in ("available", "locked")
    ):
        return "available"
    if any(k in joined for k in ("完成", "已完成")) or "complete" in joined_low:
        return "completed"

    # Check top-left action button ('接受' means unaccepted/available)
    for l in lines:
        x1, y1, x2, y2 = l["bounds"]
        if h * 0.205 <= y1 <= h * 0.275 and x1 < w * 0.29:
            t = l["text"].strip()
            if t in ("接受", "Accept", "接受任务"):
                return "available"

    # Pixel fallback on top-right status text region: orange text = '进行中！' (active)
    patch = img_np[int(h * 0.222):int(h * 0.262), int(w * 0.905):int(w * 0.972)]
    if patch.size > 0:
        r = patch[:, :, 0].astype(float)
        g = patch[:, :, 1].astype(float)
        b = patch[:, :, 2].astype(float)
        orange_px = (r > 140) & (g > 85) & (b < 75) & ((r - b) > 75)
        if float(orange_px.mean()) > 0.008:
            return "active"

    return None


def is_completed_objective_bar(img_np: np.ndarray, yc: float, h: int, w: int) -> bool:
    """
    In EFT 1.4 right-side objective list, an in-progress objective bar has neutral dark grey
    background RGB ~(43, 44, 46) (B - R ~ +3), whereas a completed objective bar has EFT's
    deep slate-blue background RGB ~(17, 30, 36) (B - R ~ +19, G - R ~ +13) plus a cyan checkmark.
    """
    y = int(round(yc))
    y1 = max(0, y - max(4, int(h * 0.004)))
    y2 = min(h, y + max(4, int(h * 0.004)))
    if y2 <= y1:
        return False

    # Sample pure left bar margin (x = 0.31..0.37) and right bar margin (x = 0.91..0.96)
    for sx1_f, sx2_f in ((0.31, 0.37), (0.91, 0.96), (0.37, 0.43)):
        sx1, sx2 = int(w * sx1_f), int(w * sx2_f)
        patch = img_np[y1:y2, sx1:sx2]
        if patch.size == 0:
            continue
        r = float(np.median(patch[:, :, 0]))
        g = float(np.median(patch[:, :, 1]))
        b = float(np.median(patch[:, :, 2]))
        lum = (r + g + b) / 3.0
        if lum < 10.0:
            continue
        if (b - r) >= 8.0 and (g - r) >= 5.0:
            return True
        # Clearly neutral grey bar -> not completed
        if abs(b - r) <= 6.0 and lum >= 25.0:
            return False

    # Secondary check: bright cyan checkmark anywhere on the row (x = 0.35..0.96)
    cy1 = max(0, y - max(8, int(h * 0.008)))
    cy2 = min(h, y + max(8, int(h * 0.008)))
    row_patch = img_np[cy1:cy2, int(w * 0.35):int(w * 0.96)]
    if row_patch.size > 0:
        fr = row_patch[:, :, 0].astype(float)
        fg = row_patch[:, :, 1].astype(float)
        fb = row_patch[:, :, 2].astype(float)
        cyan_ratio = float(((fb > 160) & (fg > 130) & ((fb - fr) > 45)).mean())
        if cyan_ratio > 0.0004:
            return True
    return False


def norm_obj_text(s: str) -> str:
    s = (s or "").lower().strip()
    s = re.sub(r"\d+\s*/\s*\d+", "", s)
    s = re.sub(r"[×x\*]\s*\d+", "", s)
    s = re.sub(r"[（(]?\s*可选项?\s*[）)]?", "", s)
    s = re.sub(r"[\s…\.。·,，:：!！?？\-_—–\"'“”‘’()（）\[\]【】]", "", s)
    return s


def extract_per_objective_progress(
    detail_task: Dict[str, Any],
    right_rows: List[Dict[str, Any]],
    img_np: np.ndarray,
    h: int,
    w: int,
) -> Tuple[List[Dict[str, Any]], Dict[str, bool]]:
    """
    Extract per-objective progress (index, current, total, done) from the right detail panel
    and align each OCR row 1-to-1 with detail_task['objectives'].
    """
    task_objs = detail_task.get("objectives") or []
    if not task_objs:
        return [], {}

    # Find vertical window between '目标' header and '奖励' header
    y_start = h * 0.44
    y_end = h * 0.89
    for l in right_rows:
        t = l["text"].strip()
        if t in ("目标", "Objectives"):
            y_start = max(y_start, l["bounds"][3] + 2)
        elif t in ("奖励", "Rewards", "后续任务奖励") and l["bounds"][1] > y_start:
            y_end = min(y_end, l["bounds"][1] - 2)
            break

    # Filter OCR boxes inside the objectives window (ignore left sub-icon column < 0.31w)
    obj_boxes = [
        l for l in right_rows
        if l["bounds"][0] >= w * 0.305 and y_start <= ((l["bounds"][1] + l["bounds"][3]) * 0.5) <= y_end
    ]
    if not obj_boxes:
        return [], {}

    # Cluster boxes into visual rows by vertical center
    obj_boxes.sort(key=lambda l: ((l["bounds"][1] + l["bounds"][3]) * 0.5, l["bounds"][0]))
    row_tol = max(10.0, h * 0.017)
    visual_rows: List[List[Dict[str, Any]]] = []
    for box in obj_boxes:
        yc = (box["bounds"][1] + box["bounds"][3]) * 0.5
        if visual_rows:
            prev_yc = sum((b["bounds"][1] + b["bounds"][3]) * 0.5 for b in visual_rows[-1]) / len(visual_rows[-1])
            if abs(yc - prev_yc) <= row_tol:
                visual_rows[-1].append(box)
                continue
        visual_rows.append([box])

    parsed_rows = []
    for vrow in visual_rows:
        vrow.sort(key=lambda b: b["bounds"][0])
        yc = sum((b["bounds"][1] + b["bounds"][3]) * 0.5 for b in vrow) / len(vrow)
        raw_texts = [b["text"].strip() for b in vrow if b["text"].strip()]
        joined = " ".join(raw_texts)
        if not joined or joined in ("目标", "奖励", "初始装备"):
            continue

        cur_v: Optional[int] = None
        max_v: Optional[int] = None
        frac_str = ""
        desc_parts = []
        for rt in raw_texts:
            fm = re.fullmatch(r"(\d+)\s*/\s*(\d+)", rt)
            if fm:
                cur_v, max_v = int(fm.group(1)), int(fm.group(2))
                frac_str = f"{cur_v}/{max_v}"
            else:
                fm2 = re.search(r"(\d+)\s*/\s*(\d+)$", rt)
                if fm2 and cur_v is None:
                    cur_v, max_v = int(fm2.group(1)), int(fm2.group(2))
                    frac_str = f"{cur_v}/{max_v}"
                    desc_parts.append(rt[:fm2.start()].strip())
                else:
                    desc_parts.append(rt)

        desc_text = " ".join(p for p in desc_parts if p).strip()
        if not desc_text and not frac_str:
            continue

        bar_done = is_completed_objective_bar(img_np, yc, h, w)
        if max_v is not None and max_v > 0 and cur_v is not None and cur_v >= max_v:
            bar_done = True

        parsed_rows.append({
            "desc": desc_text,
            "norm": norm_obj_text(desc_text),
            "current": cur_v,
            "total": max_v,
            "frac": frac_str,
            "done": bar_done,
            "yc": yc,
        })

    if not parsed_rows:
        return [], {}

    # Align parsed_rows 1-to-1 with detail_task['objectives']
    task_norms = [norm_obj_text(o) for o in task_objs]
    n_rows = len(parsed_rows)
    n_objs = len(task_objs)

    # Score every (row_i, obj_j) pair
    pairs = []
    for ri, pr in enumerate(parsed_rows):
        for oj, tn in enumerate(task_norms):
            sim = difflib.SequenceMatcher(None, pr["norm"], tn).ratio() if (pr["norm"] and tn) else 0.0
            # Substring boost for concise/truncated labels
            if pr["norm"] and tn and len(pr["norm"]) >= 4 and (pr["norm"] in tn or tn in pr["norm"]):
                sim = max(sim, 0.85)
            # Item/number keyword boost (e.g. '×5' matches total=5)
            if pr["total"] is not None:
                tm = re.search(r"[×x]\s*(\d+)", task_objs[oj])
                if tm and int(tm.group(1)) == pr["total"]:
                    sim += 0.06
            # Small positional tie-breaker (crucial when e.g. 'Find x15' & 'Hand over x15' or 1-to-1 rows)
            if n_rows == n_objs and ri == oj:
                sim += 0.08
            elif abs(ri - oj) == 0:
                sim += 0.03
            pairs.append((sim, ri, oj))

    pairs.sort(key=lambda x: x[0], reverse=True)
    used_rows = set()
    used_objs = set()
    assignments: Dict[int, Dict[str, Any]] = {}
    for sim, ri, oj in pairs:
        if ri in used_rows or oj in used_objs:
            continue
        if sim < 0.32 and not (n_rows == 1 and n_objs == 1):
            continue
        used_rows.add(ri)
        used_objs.add(oj)
        assignments[oj] = parsed_rows[ri]

    # Single-objective fallback if OCR text differed slightly
    if not assignments and n_rows == 1 and n_objs == 1:
        assignments[0] = parsed_rows[0]

    prog_list: List[Dict[str, Any]] = []
    done_map: Dict[str, bool] = {}
    for oj in sorted(assignments.keys()):
        pr = assignments[oj]
        done_map[str(oj)] = bool(pr["done"])
        entry: Dict[str, Any] = {
            "index": oj,
            "done": bool(pr["done"]),
        }
        if pr["current"] is not None and pr["total"] is not None:
            entry["text"] = pr["frac"]
            entry["current"] = pr["current"]
            entry["total"] = pr["total"]
        else:
            entry["text"] = "✓" if pr["done"] else ""
            entry["current"] = 1 if pr["done"] else 0
            entry["total"] = 1
        prog_list.append(entry)

    return prog_list, done_map


def parse_screenshot(
    img_path: str,
    ocr: Any,
    tasks: List[Dict[str, Any]],
    stations: List[Dict[str, Any]],
    img_input: Optional[Image.Image] = None,
    include_crop: bool = False,
    allow_partial_grid: bool = False,
    lang: str = "",
) -> Dict[str, Any]:
    img = (img_input if img_input is not None else Image.open(img_path)).convert("RGB")
    img_np = np.array(img)
    h, w = img_np.shape[:2]

    # Pure grid crops (01/02/04) skip full-frame DBNet: grid direct 1x rec handles labels.
    direct_grid = False
    try:
        from scripts.visual_matchers import get_visual_matcher
        vm = get_visual_matcher()
        direct_grid = vm.has_direct_grid(img_np, allow_partial_grid=allow_partial_grid)
    except Exception:
        vm = None

    lines: List[Dict[str, Any]] = []
    if not direct_grid:
        res, _ = ocr(img_np, lang=lang) if lang else ocr(img_np)
        if res:
            for box, txt, score in res:
                lines.append({
                    "box": box,
                    "bounds": box_bounds(box),
                    "text": str(txt).strip(),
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
        "trader_level": None,
        "trader_rep": None,
        "show_completed_checked": None,
        "show_locked_checked": None,
        "left_list_complete": False,
        "active_tasks": [],
        "completed_tasks": [],
        "available_tasks": [],
        "inferred_completed_tasks": [],
        "daily_tasks": [],
        "unmatched_left_rows": [],
        "objective_progress": {},
        "objective_done": {},
        "hideout_levels": {},
    }

    # 1. Extract version & mode: prefer 6.5ms split-ROI pure rec (8/8 zero misjudgment on 05/06/07)
    wm = {"version": None, "mode": None}
    if hasattr(ocr, "recognize_watermark_roi"):
        try:
            wm = ocr.recognize_watermark_roi(img_np) or wm
        except Exception:
            pass
    info["version"] = wm.get("version")
    info["mode"] = wm.get("mode")
    if not info["version"] or not info["mode"]:
        ver_m = re.search(r"(\d+\.\d+\.\d+(?:\.\d+)+)\s*\|?\s*(PvP\s*S|PvE|PvP)", full_text, re.IGNORECASE)
        if ver_m:
            info["version"] = info["version"] or ver_m.group(1)
            info["mode"] = info["mode"] or re.sub(r"\s+", "", ver_m.group(2)).lower()
        if not info["mode"]:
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

    # Skip character Story tab ('剧情' / '支线任务' + '章节' / '主要目标') so story flavor text never false-matches trader tasks
    top_strip_text = " ".join(l["text"] for l in lines if l["bounds"][1] < h * 0.12)
    has_trader_task_markers = any(k in full_text for k in ("显示已完成", "显示未解锁", "信任度等级", "核心任务"))
    is_story_screen = (
        not has_trader_task_markers
        and (
            ("剧情" in top_strip_text and ("支线任务" in top_strip_text or "行动任务" in top_strip_text))
            or ("章节" in full_text and "主要目标" in full_text)
        )
    )
    if is_story_screen:
        info["screen_type"] = "story_tasks"
        return info

    is_task_screen = has_trader_task_markers
    if is_task_screen:
        info["screen_type"] = "trader_tasks"
        info["trader_level"], info["trader_rep"] = detect_trader_attitude(img_np, lines, ocr, h, w)

        # Detect '显示已完成' & '显示未解锁' checkbox states
        for l in lines:
            if "显示已完成" in l["text"] and info["show_completed_checked"] is None:
                info["show_completed_checked"] = detect_checkbox_checked(img_np, l["box"])
            elif "显示未解锁" in l["text"] and info["show_locked_checked"] is None:
                info["show_locked_checked"] = detect_checkbox_checked(img_np, l["box"])

        # Collect left-column rows sorted top-to-bottom (skip top trader strip & bottom bar)
        left_rows = [
            l for l in lines
            if l["bounds"][0] < w * 0.29 and h * 0.27 < l["bounds"][1] < h * 0.955
        ]
        left_rows.sort(key=lambda l: l["bounds"][1])

        in_daily_section = False
        candidate_titles = []
        left_header_top_visible = False
        max_left_item_y2 = 0.0
        skip_prefixes = ("显示已完成", "显示未解锁", "信任度等级", "核心任务", "完成", "更换", "主菜单", "藏身处")

        for l in left_rows:
            txt = l["text"].strip()
            if not txt:
                continue
            # Ignore bottom-left version/mode watermark (e.g. '1.4.0.1.49629 | PvE')
            if re.search(r"\d+\.\d+\.\d+(?:\.\d+)+", txt) or re.fullmatch(r"\|?\s*(?:PvE|PvP\s*S?)", txt, re.IGNORECASE):
                continue
            if l["bounds"][1] < h * 0.36 and any(k in txt for k in ("信任度等级", "核心任务")):
                left_header_top_visible = True
            if not any(txt.startswith(p) for p in ("主菜单", "藏身处")):
                max_left_item_y2 = max(max_left_item_y2, float(l["bounds"][3]))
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

        # Parse right detail panel first so we know the selected task's exact status ('进行中！' vs '完成')
        right_rows = [
            l for l in lines
            if l["bounds"][0] >= w * 0.29 and h * 0.20 < l["bounds"][1] < h * 0.90
        ]
        right_rows.sort(key=lambda l: l["bounds"][1])

        detail_task = None
        for l in right_rows:
            if l["bounds"][1] < h * 0.28 and l["bounds"][0] < w * 0.80:
                m = match_task_title(l["text"], tasks, preferred_trader=info["trader"])
                if m:
                    detail_task = m
                    break

        detail_status = parse_detail_task_status(lines, img_np, h, w)

        # Second pass: match left-column tasks and classify each row by exact UI background color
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

            row_state = classify_task_row(img_np, box)
            entry = {
                "id": tid,
                "title": m["title"],
                "trader": m["trader"],
                "ocr_text": txt,
                "row_state": row_state,
            }

            if row_state == "completed":
                info["completed_tasks"].append(entry)
            elif row_state == "active":
                info["active_tasks"].append(entry)
            elif row_state == "selected":
                # Selected row turns light grey-beige; check top-right status label below PMC portrait
                if detail_task and detail_task["id"] == tid:
                    eff_status = detail_status
                else:
                    eff_status = detail_status
                if eff_status == "completed":
                    info["completed_tasks"].append(entry)
                elif eff_status == "available":
                    info["available_tasks"].append(entry)
                elif eff_status == "failed":
                    pass
                else:
                    info["active_tasks"].append(entry)
            elif row_state == "neutral":
                # Unaccepted/available (or locked if '显示未解锁' is checked): record separately for safe DAG closure
                info["available_tasks"].append(entry)
            elif row_state == "failed":
                pass

        # Also record detail_task if it was scrolled out of the left list (e.g. Therapist '无主货物' scrolled off top)
        detail_scrolled_out = bool(detail_task and detail_task["id"] not in seen_ids)
        if detail_scrolled_out:
            entry = {
                "id": detail_task["id"],
                "title": detail_task["title"],
                "trader": detail_task["trader"],
                "ocr_text": detail_task["title"],
                "row_state": f"detail:{detail_status}",
            }
            if detail_status == "completed":
                info["completed_tasks"].append(entry)
                seen_ids.add(detail_task["id"])
            elif detail_status == "active":
                info["active_tasks"].append(entry)
                seen_ids.add(detail_task["id"])
            elif detail_status == "available":
                info["available_tasks"].append(entry)
                seen_ids.add(detail_task["id"])

        # Strict full-list visibility check: top header visible, bottom ends cleanly above 86.5% height
        # (no scroll overflow), zero OCR misses, trader identified, and selected detail not scrolled out.
        info["left_list_complete"] = bool(
            left_header_top_visible
            and 0.0 < max_left_item_y2 < (h * 0.865)
            and len(info["unmatched_left_rows"]) == 0
            and bool(info["trader"])
            and len(seen_ids) >= 1
            and not detail_scrolled_out
        )

        # Infer strictly-required completed prerequisite ancestors via tarkov-guide DAG (status == ['complete'])
        try:
            from scripts.guide_foundation import get_guide_foundation
            gf = get_guide_foundation()
            seed_ids = (
                [t["id"] for t in info["completed_tasks"]]
                + [t["id"] for t in info["active_tasks"]]
            )
            # Only treat neutral/available rows as unlock evidence when '显示未解锁' is explicitly unchecked
            if info["show_locked_checked"] is False:
                seed_ids.extend(t["id"] for t in info["available_tasks"])
            if seed_ids:
                explicit_done = {t["id"] for t in info["completed_tasks"]}
                inferred = gf.infer_completed_prereqs(seed_ids, mode=info.get("mode") or "pve")
                info["inferred_completed_tasks"] = [
                    it for it in inferred if it["id"] not in explicit_done
                ]
        except Exception:
            pass

        if detail_task and detail_status != "completed":
            obj_progress, obj_done = extract_per_objective_progress(
                detail_task, right_rows, img_np, h, w
            )
            if obj_progress:
                info["objective_progress"][detail_task["id"]] = obj_progress
            if obj_done:
                info["objective_done"][detail_task["id"]] = obj_done

        return info

    # 4. Hideout screen (3D overview floating hex badges + bottom station carousel bar)
    top_left_text = " ".join(l["text"] for l in lines if l["bounds"][1] < h * 0.12 and l["bounds"][0] < w * 0.20)
    bar_text = " ".join(l["text"] for l in lines if h * 0.88 <= l["bounds"][1] <= h * 0.97)
    station_hits_in_bar = sum(1 for st in stations if st["name"] in bar_text)
    is_hideout_screen = (
        ("藏身处" in top_left_text)
        or ("藏身处" in full_text and station_hits_in_bar >= 2)
        or (station_hits_in_bar >= 3 and ("锁定中" in bar_text or "进入" in full_text))
    )
    if is_hideout_screen:
        info["screen_type"] = "hideout"
        try:
            from scripts.visual_matchers import get_visual_matcher
            vm = get_visual_matcher()
            hd_res = vm.parse_hideout_screen(img_np, lines)
            info["hideout_levels"] = hd_res.get("stations") or {}
            info["hideout_named"] = hd_res.get("matched_names") or {}
        except Exception:
            for st in stations:
                name = st["name"]
                for l in lines:
                    if name in l["text"]:
                        lm = re.search(r"(?:Lv\.?|等级)\s*(\d)", l["text"], re.IGNORECASE)
                        if lm:
                            info["hideout_levels"][st["id"]] = int(lm.group(1))
        return info

    # 5. Container popup window / pure grid crop / frameless partial grid
    try:
        if vm is None:
            from scripts.visual_matchers import get_visual_matcher
            vm = get_visual_matcher()
        c_res = vm.parse_container_screen(
            img_np, lines, ocr=ocr, include_crop_jpeg=include_crop,
            allow_partial_grid=allow_partial_grid,
        )
        if c_res and c_res.get("total_items", 0) > 0:
            info["screen_type"] = "container" if (c_res.get("grid_size") or [0, 0])[0] >= 10 else "partial_grid"
            info["container_scan"] = c_res
            return info
    except Exception:
        pass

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
            for sid, lv in res["hideout_levels"].items():
                if int(merged_backup["hideout"]["stations"].get(sid) or 0) < int(lv):
                    merged_backup["hideout"]["stations"][sid] = int(lv)
            print(f"  藏身处设施等级 ({len(res['hideout_levels'])}): {res.get('hideout_named') or res['hideout_levels']}")

        elif res["screen_type"] == "container" and res.get("container_scan"):
            cs = res["container_scan"]
            counts = cs.get("matched_counts") or {}
            print(f"  容器清点 [{cs.get('container_name')}] ({cs.get('grid_size')}): {len(counts)} 种 / {sum(counts.values())} 件")
            for iid, cnt in counts.items():
                merged_backup["stash"][iid] = int(merged_backup["stash"].get(iid) or 0) + int(cnt)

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
