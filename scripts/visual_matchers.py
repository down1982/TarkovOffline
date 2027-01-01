"""
TarkovOffline - Visual Icon & Container Grid Matchers
100% local OpenCV + NumPy template matching fused with RapidOCR text labels:
  1. Hideout 3D overview floating hexagonal badges + bottom station carousel bar.
  2. Container popup window (Lucky Scav Junkbox, Item Case, Meds Case, etc.)
     grid detection, multi-cell item segmentation, RGBA template matching,
     and official Chinese shortName cross-verification.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

import cv2
import numpy as np
from PIL import Image

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DATA_DIR = os.path.join(PUBLIC_DIR, "data")

# Approximate EFT inventory slot background tints by tarkov.dev backgroundColor
BG_COLORS: Dict[str, np.ndarray] = {
    "blue": np.array([21.0, 29.0, 34.0], dtype=np.float32),
    "violet": np.array([34.0, 24.0, 37.0], dtype=np.float32),
    "grey": np.array([24.0, 25.0, 26.0], dtype=np.float32),
    "yellow": np.array([34.0, 31.0, 18.0], dtype=np.float32),
    "orange": np.array([36.0, 24.0, 16.0], dtype=np.float32),
    "red": np.array([38.0, 19.0, 19.0], dtype=np.float32),
    "green": np.array([21.0, 32.0, 22.0], dtype=np.float32),
    "black": np.array([15.0, 16.0, 17.0], dtype=np.float32),
}
DEFAULT_BG = np.array([22.0, 29.0, 34.0], dtype=np.float32)

# Non-tracked seasonal/special/event shortName markers to skip cleanly in containers
SKIP_LABEL_FRAGMENTS = ("S1", "S2", "SHYSHKA", "MS2000", "Sudak", "H2O2", "H202")


def norm_label(s: str) -> str:
    return re.sub(r"[\s\.。·,，:：\-_—–\"'“”‘’()（）\[\]【】]+", "", (s or "").lower())


def _longest_run_segments(mask_1d: np.ndarray, min_len: int = 180) -> List[Tuple[int, int]]:
    idx = np.where(mask_1d)[0]
    if idx.size < min_len:
        return []
    segs: List[Tuple[int, int]] = []
    start = int(idx[0])
    prev = int(idx[0])
    for x in idx[1:]:
        xi = int(x)
        if xi - prev > 3:
            if prev - start + 1 >= min_len:
                segs.append((start, prev))
            start = xi
        prev = xi
    if prev - start + 1 >= min_len:
        segs.append((start, prev))
    return segs


# Downsampled template cell resolution (32px/cell = 4x smaller vectors, ~300x faster batched GEMM)
TPL_CELL = 32


def _slot_mask(wc: int, hc: int) -> np.ndarray:
    """Boolean mask inside a TPL_CELL*wc x TPL_CELL*hc EFT slot excluding border, label, FIR icon & SPEC tag."""
    w, h = TPL_CELL * wc, TPL_CELL * hc
    m = np.ones((h, w), dtype=bool)
    m[:1, :] = False
    m[-1:, :] = False
    m[:, :1] = False
    m[:, -1:] = False
    # Top-right shortName label region (~top 7px on right side at 32px/cell)
    m[:7, max(3, w - 30):] = False
    # Bottom-right FIR checkmark / stack count / durability
    m[max(0, h - 8):, max(0, w - 10):] = False
    # Bottom-left SPEC tag
    m[max(0, h - 6):, :13] = False
    return m


def _build_vec(rgb_arr: np.ndarray, mask: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    v = rgb_arr[mask].astype(np.float32).reshape(-1)
    vc = v - v.mean()
    vn = vc / (float(np.linalg.norm(vc)) + 1e-6)
    return vn, v


class VisualMatcher:
    """Preloaded OpenCV/NumPy templates for Hideout badges and Container inventory items."""

    def __init__(self, public_dir: str = PUBLIC_DIR):
        self.public_dir = public_dir
        self.data_dir = os.path.join(public_dir, "data")

        self.stations: List[Dict[str, Any]] = []
        self.station_name_map: Dict[str, str] = {}
        self.hideout_item_ids: Set[str] = set()
        self.hideout_templates: Dict[str, Tuple[str, int, np.ndarray]] = {}

        self.collection_items: List[Dict[str, Any]] = []
        self.collection_by_id: Dict[str, Dict[str, Any]] = {}
        self.grid_meta: Dict[str, Dict[str, Any]] = {}

        self.tracked_short_by_size: Dict[Tuple[int, int], Dict[str, List[str]]] = {}
        self.nontracked_short_by_size: Dict[Tuple[int, int], Set[str]] = {}
        self.masks_by_size: Dict[Tuple[int, int], np.ndarray] = {}
        self.item_buckets: Dict[Tuple[int, int], Dict[str, Any]] = {}

        self._load_hideout_assets()
        self._load_container_assets()

    def _load_hideout_assets(self) -> None:
        hd_path = os.path.join(self.data_dir, "hideout.json")
        if not os.path.exists(hd_path):
            return
        with open(hd_path, "r", encoding="utf-8") as f:
            self.stations = json.load(f).get("stations", [])

        for s in self.stations:
            sid = s["id"]
            self.station_name_map[sid] = s["name"]
            for lv in s.get("levels", []):
                for it in lv.get("items", []):
                    if it.get("id"):
                        self.hideout_item_ids.add(str(it["id"]))

            rel = (s.get("icon") or f"./uploads/hideout/{sid}.webp").lstrip("./").replace("/", os.sep)
            ip = os.path.join(self.public_dir, rel)
            if not os.path.exists(ip):
                continue
            rgba = np.array(Image.open(ip).convert("RGBA"))
            a = rgba[:, :, 3].astype(np.float32) / 255.0
            g = cv2.cvtColor(rgba[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
            comp = (g * a).astype(np.uint8)
            self.hideout_templates[sid] = (s["name"], int(s.get("max_level") or 1), comp)

    def _load_container_assets(self) -> None:
        col_path = os.path.join(self.data_dir, "collection.json")
        if not os.path.exists(col_path):
            return
        with open(col_path, "r", encoding="utf-8") as f:
            self.collection_items = json.load(f).get("items", [])
        self.collection_by_id = {it["id"]: it for it in self.collection_items}

        meta_path = os.path.join(self.data_dir, "item_grid_meta.json")
        if os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as f:
                self.grid_meta = json.load(f)

        tracked_ids = set(self.collection_by_id.keys())
        for iid, gm in self.grid_meta.items():
            ns = norm_label(gm.get("s", ""))
            if not ns:
                continue
            w, h = int(gm.get("w") or 1), int(gm.get("h") or 1)
            sizes = {(w, h)} | ({(h, w)} if w != h else set())
            if iid in tracked_ids:
                for sz in sizes:
                    self.tracked_short_by_size.setdefault(sz, {}).setdefault(ns, []).append(iid)
            else:
                for sz in sizes:
                    self.nontracked_short_by_size.setdefault(sz, set()).add(ns)

        tmp_buckets: Dict[Tuple[int, int], List[Tuple[str, str, str, bool, np.ndarray]]] = {}
        for it in self.collection_items:
            iid = it["id"]
            rel = (it.get("icon") or f"./uploads/base/{iid}-base-image.webp").lstrip("./").replace("/", os.sep)
            ip = os.path.join(self.public_dir, rel)
            if not os.path.exists(ip):
                continue
            im = Image.open(ip)
            gm = self.grid_meta.get(iid, {})
            tw, th = im.size
            wc = int(gm.get("w") or max(1, int(round((tw - 1) / 63.0))))
            hc = int(gm.get("h") or max(1, int(round((th - 1) / 63.0))))
            bg = BG_COLORS.get(gm.get("bg", ""), DEFAULT_BG)
            rgba = np.array(im.convert("RGBA")).astype(np.float32)
            if im.mode == "RGBA":
                a = rgba[:, :, 3:4] / 255.0
                comp = (rgba[:, :, :3] * a + bg * (1.0 - a)).astype(np.uint8)
            else:
                comp = rgba[:, :, :3].astype(np.uint8)

            r_rgb = cv2.resize(comp, (TPL_CELL * wc, TPL_CELL * hc), interpolation=cv2.INTER_AREA)
            sname = norm_label(gm.get("s", ""))
            tmp_buckets.setdefault((wc, hc), []).append((iid, it["name"], sname, False, r_rgb))
            if wc != hc:
                rot = cv2.rotate(r_rgb, cv2.ROTATE_90_CLOCKWISE)
                tmp_buckets.setdefault((hc, wc), []).append((iid, it["name"], sname, True, rot))

        for sz, entries in tmp_buckets.items():
            m = _slot_mask(*sz)
            self.masks_by_size[sz] = m
            t_norm, t_raw, meta = [], [], []
            for iid, name, sname, rot, img_s in entries:
                vn, vr = _build_vec(img_s, m)
                t_norm.append(vn)
                t_raw.append(vr)
                meta.append((iid, name, sname, rot))
            self.item_buckets[sz] = {
                "meta": meta,
                "T_norm": np.stack(t_norm, axis=0),
                "T_raw": np.stack(t_raw, axis=0),
            }

    # ------------------------------------------------------------------
    # 1. Hideout 3D Overview + Bottom Bar Recognition
    # ------------------------------------------------------------------
    def parse_hideout_screen(
        self,
        img_np: np.ndarray,
        lines: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        h, w = img_np.shape[:2]
        found: Dict[str, int] = {}

        # A. Bottom carousel bar (y in 0.885..0.972)
        bar_lines = [l for l in lines if l["bounds"][1] >= h * 0.885 and l["bounds"][3] <= h * 0.972]
        locked_boxes = [
            l["bounds"] for l in bar_lines
            if "锁定" in l["text"] or "locked" in l["text"].lower()
        ]
        digit_boxes = []
        for l in bar_lines:
            m = re.fullmatch(r"0?([1-6])", l["text"].strip())
            if m:
                digit_boxes.append((l["bounds"], int(m.group(1))))

        for l in bar_lines:
            txt = l["text"].strip()
            if len(txt) < 2 or "锁定" in txt:
                continue
            matched_st = next(
                (s for s in self.stations if s["name"] == txt or (len(s["name"]) >= 2 and s["name"] in txt)),
                None,
            )
            if not matched_st:
                continue
            x1, y1, x2, y2 = l["bounds"]
            is_locked = any(
                abs(lb[0] - x1) < w * 0.025 and 0 < (lb[1] - y1) < h * 0.035
                for lb in locked_boxes
            )
            if is_locked:
                continue

            lv: Optional[int] = None
            for db, val in digit_boxes:
                if (x1 - w * 0.038) <= db[0] <= (x1 + w * 0.015) and (y1 + h * 0.008) <= db[1] <= (y1 + h * 0.048):
                    lv = val
                    break

            # Fallback for leftmost station whose '01' merges into version text (e.g. '1.4.0.1.49629 /01E')
            # or 1-level stations without digits (e.g. 圣诞树): verify white hex icon immediately to the left
            hx1 = max(0, int(x1 - w * 0.046))
            hx2 = max(hx1 + 4, int(x1 - w * 0.003))
            hy1 = max(0, int(y1 - h * 0.022))
            hy2 = min(h, int(y2 + h * 0.022))
            hpatch = img_np[hy1:hy2, hx1:hx2]
            white_bright = float((hpatch.mean(axis=2) > 170).mean()) if hpatch.size else 0.0

            if lv is not None and lv <= int(matched_st.get("max_level") or 1):
                found[matched_st["id"]] = max(found.get(matched_st["id"], 0), lv)
            elif white_bright > 0.035:
                # Check if leftmost version line contains '/0X' or '0X' digit near the icon
                inferred = 1
                for bl in bar_lines:
                    if bl["bounds"][0] < x1 and bl["bounds"][1] > y1 + h * 0.01:
                        vm = re.search(r"[/|\s]0([1-4])[A-Za-z]?$", bl["text"].strip())
                        if vm:
                            inferred = min(int(vm.group(1)), int(matched_st.get("max_level") or 1))
                            break
                found[matched_st["id"]] = max(found.get(matched_st["id"], 0), inferred)

        # B. 3D overview floating hexagonal badges anchored on OCR '01'..'06' digits (y < 0.88)
        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        for l in lines:
            x1, y1, x2, y2 = l["bounds"]
            if y2 > h * 0.88 or x1 < w * 0.06:
                continue
            raw_d = l["text"].strip().replace("O", "0").replace("o", "0").replace("I", "1").replace("l", "1")
            m = re.fullmatch(r"0?([1-6])", raw_d)
            if not m:
                continue
            lv_val = int(m.group(1))
            bh = max(10.0, y2 - y1)
            est_icon = bh * 3.1
            rx1 = max(0, int(x1 - est_icon * 1.45))
            ry1 = max(0, int(y1 - est_icon * 1.45))
            rx2 = min(w, int(x2 + est_icon * 0.35))
            ry2 = min(h, int(y2 + est_icon * 0.25))
            if rx2 - rx1 < 24 or ry2 - ry1 < 24:
                continue
            roi = gray[ry1:ry2, rx1:rx2]
            if float(np.percentile(roi, 99)) < 160:
                continue

            best_sid: Optional[str] = None
            best_sc = -1.0
            for sid, (sname, max_lv, tpl) in self.hideout_templates.items():
                if lv_val > max_lv:
                    continue
                for mult in (0.78, 0.90, 1.02, 1.15):
                    ts = max(16, int(round(est_icon * mult)))
                    if ts >= roi.shape[0] or ts >= roi.shape[1]:
                        continue
                    t_rs = cv2.resize(tpl, (ts, ts), interpolation=cv2.INTER_AREA)
                    r = cv2.matchTemplate(roi, t_rs, cv2.TM_CCOEFF_NORMED)
                    _, mv, _, _ = cv2.minMaxLoc(r)
                    if mv > best_sc:
                        best_sc = float(mv)
                        best_sid = sid
            if best_sid and best_sc >= 0.52:
                found[best_sid] = max(found.get(best_sid, 0), lv_val)

        # C. Special check for Christmas Tree (max_level=1, displays no digit on 3D map)
        xmas_id = "5df8a81f8f77747fcf5f5702"
        if xmas_id not in found and xmas_id in self.hideout_templates:
            sc = 1080.0 / h
            g1080 = cv2.resize(gray, (int(round(w * sc)), 1080), interpolation=cv2.INTER_AREA)
            roi1080 = g1080[:int(1080 * 0.87), 100:]
            tpl = self.hideout_templates[xmas_id][2]
            best_xm = -1.0
            best_loc = None
            for ts in (46, 52, 58):
                t_rs = cv2.resize(tpl, (ts, ts), interpolation=cv2.INTER_AREA)
                r = cv2.matchTemplate(roi1080, t_rs, cv2.TM_CCOEFF_NORMED)
                _, mv, _, ml = cv2.minMaxLoc(r)
                if mv > best_xm:
                    best_xm = float(mv)
                    best_loc = (ml[0] + 100, ml[1], ts)
            if best_xm >= 0.78 and best_loc:
                px, py, ts = best_loc
                patch = g1080[py:py + ts, px:px + ts]
                if float(np.percentile(patch, 98)) >= 160:
                    found[xmas_id] = 1

        return {
            "stations": found,
            "matched_names": {self.station_name_map.get(k, k): v for k, v in found.items()},
        }

    # ------------------------------------------------------------------
    # 2. Container Popup Grid Detection & Item Icon Template Matching
    # ------------------------------------------------------------------
    def _detect_container_grid(
        self,
        im1080: np.ndarray,
    ) -> Optional[Tuple[int, int, int, int, int, int, Tuple[int, int, int, int]]]:
        r = im1080[:, :, 0].astype(np.int16)
        g = im1080[:, :, 1].astype(np.int16)
        b = im1080[:, :, 2].astype(np.int16)
        # Crisp 1px khaki-gold outer border of EFT popup container windows: RGB ~(111, 101, 79)
        frame = (
            (r >= 85) & (r <= 145)
            & (g >= 75) & (g <= 135)
            & (b >= 55) & (b <= 115)
            & ((r - b) >= 14) & ((r - b) <= 48)
            & ((r - g) >= 0) & ((r - g) <= 24)
        )

        h_lines: List[Tuple[int, int, int]] = []
        for y in np.where(frame.sum(axis=1) >= 180)[0]:
            for x1, x2 in _longest_run_segments(frame[y], 180):
                h_lines.append((int(y), x1, x2))

        if len(h_lines) < 2:
            return None

        # Keep top 16 longest contiguous horizontal khaki borders -> O(1) instant check!
        h_lines.sort(key=lambda s: s[2] - s[1], reverse=True)
        top_lines = sorted(h_lines[:16], key=lambda s: s[0])

        best = None
        best_area = 0
        for i, (y1, x1a, x2a) in enumerate(top_lines):
            for y2, x1b, x2b in top_lines[i + 1:]:
                if y2 - y1 < 180:
                    continue
                if abs(x1a - x1b) > 6 or abs(x2a - x2b) > 6:
                    continue
                ox1 = max(x1a, x1b)
                ox2 = min(x2a, x2b)
                if ox2 - ox1 < 180:
                    continue
                lft = float(frame[y1:y2 + 1, ox1].mean())
                rgt = float(frame[y1:y2 + 1, ox2].mean())
                if min(lft, rgt) >= 0.85:
                    area = (ox2 - ox1) * (y2 - y1)
                    if area > best_area:
                        best_area = area
                        best = (ox1, y1, ox2, y2)

        if not best:
            return None

        ox1, oy1, ox2, oy2 = best
        gx1 = ox1 + 4
        gx2 = ox2 - 4
        gy2 = oy2 - 5
        cols = max(1, int(round((gx2 - gx1 - 1) / 63.0)))
        rows = max(1, int(round((gy2 - (oy1 + 27) - 1) / 63.0)))
        # Sanity check: grid must align cleanly to EFT's 63px pitch
        if abs((gx2 - gx1 - 1) - cols * 63) > 8 or abs((gy2 - (oy1 + 27) - 1) - rows * 63) > 12:
            return None
        gy1 = gy2 - rows * 63
        if gy1 < oy1 + 16:
            return None
        return (gx1, gy1, gx1 + cols * 63, gy2, cols, rows, best)

    def _segment_grid_items(
        self,
        im1080: np.ndarray,
        gx1: int,
        gy1: int,
        cols: int,
        rows: int,
    ) -> Tuple[List[Tuple[int, int, int, int]], int]:
        gray = cv2.cvtColor(im1080, cv2.COLOR_RGB2GRAY)
        occ = np.zeros((rows, cols), dtype=bool)
        for r in range(rows):
            for c in range(cols):
                y0, x0 = gy1 + r * 63, gx1 + c * 63
                patch = gray[y0 + 6:y0 + 57, x0 + 6:x0 + 57]
                if patch.size and (float(np.percentile(patch, 95)) > 36 or float(patch.std()) > 8.0):
                    occ[r, c] = True

        def has_v_wall(r_idx: int, cb: int) -> bool:
            x = gx1 + cb * 63
            y0 = gy1 + r_idx * 63
            best_v = 0.0
            for dx in (0, 1, -1):
                xx = x + dx
                mid = gray[y0 + 6:y0 + 57, xx].astype(np.float32)
                l2 = gray[y0 + 6:y0 + 57, xx - 2].astype(np.float32)
                r2 = gray[y0 + 6:y0 + 57, xx + 2].astype(np.float32)
                v = float(((mid >= 44) & (mid <= 115) & ((mid - np.minimum(l2, r2)) >= 10)).mean())
                if v > best_v:
                    best_v = v
            return best_v >= 0.65

        def has_h_wall(rb: int, c_idx: int) -> bool:
            y = gy1 + rb * 63
            x0 = gx1 + c_idx * 63
            best_v = 0.0
            for dy in (0, 1, -1):
                yy = y + dy
                mid = gray[yy, x0 + 6:x0 + 57].astype(np.float32)
                u2 = gray[yy - 2, x0 + 6:x0 + 57].astype(np.float32)
                d2 = gray[yy + 2, x0 + 6:x0 + 57].astype(np.float32)
                v = float(((mid >= 44) & (mid <= 115) & ((mid - np.minimum(u2, d2)) >= 10)).mean())
                if v > best_v:
                    best_v = v
            return best_v >= 0.65

        parent = {(r, c): (r, c) for r in range(rows) for c in range(cols) if occ[r, c]}

        def find(a: Tuple[int, int]) -> Tuple[int, int]:
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        for r in range(rows):
            for c in range(cols):
                if not occ[r, c]:
                    continue
                if c + 1 < cols and occ[r, c + 1] and not has_v_wall(r, c + 1):
                    ra, rb = find((r, c)), find((r, c + 1))
                    if ra != rb:
                        parent[ra] = rb
                if r + 1 < rows and occ[r + 1, c] and not has_h_wall(r + 1, c):
                    ra, rb = find((r, c)), find((r + 1, c))
                    if ra != rb:
                        parent[ra] = rb

        groups: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}
        for cell in parent:
            groups.setdefault(find(cell), []).append(cell)

        boxes: List[Tuple[int, int, int, int]] = []
        for cells in groups.values():
            rs = [x[0] for x in cells]
            cs = [x[1] for x in cells]
            r0, r1, c0, c1 = min(rs), max(rs), min(cs), max(cs)
            boxes.append((c0, r0, c1 - c0 + 1, r1 - r0 + 1))
        boxes.sort(key=lambda b: (b[1], b[0]))
        return boxes, int(occ.sum())

    @staticmethod
    def _extract_cell_label(
        ocr_1080: List[Tuple[float, float, float, float, str]],
        x0: int,
        y0: int,
        x1: int,
    ) -> str:
        """
        Extract top-right OCR label inside an item slot (y in [y0-2, y0+22]).
        Handles merged horizontal OCR strings spanning two adjacent cells (e.g. '分析仪坏掉的LCD')
        by slicing text proportionally to the horizontal overlap inside [x0, x1].
        """
        parts: List[Tuple[float, str]] = []
        for ox1, oy1, ox2, oy2, txt in ocr_1080:
            ocy = (oy1 + oy2) * 0.5
            if not ((y0 - 3) <= ocy <= (y0 + 22)):
                continue
            ov_l = max(float(x0), ox1)
            ov_r = min(float(x1), ox2)
            ov_w = ov_r - ov_l
            box_w = max(1.0, ox2 - ox1)
            if ov_w <= 6.0:
                continue
            if ov_w / box_w >= 0.65:
                parts.append((ox1, txt))
            elif len(txt) >= 3 and ov_w >= 14.0:
                # OCR box merged two adjacent cell labels -> slice proportionally
                n = len(txt)
                s_idx = max(0, min(n, int(round(((ov_l - ox1) / box_w) * n))))
                e_idx = max(s_idx, min(n, int(round(((ov_r - ox1) / box_w) * n))))
                sub = txt[s_idx:e_idx].strip()
                if sub:
                    parts.append((ov_l, sub))
        parts.sort(key=lambda p: p[0])
        return "".join(p[1] for p in parts).strip()

    @staticmethod
    def _ocr_single_cell_label(
        img_np: np.ndarray,
        sc: float,
        x0: int,
        y0: int,
        x1: int,
        ocr: Any,
    ) -> str:
        """
        Fallback for 1-character Chinese shortNames (e.g. '药', '盐', '碱', '书', '钟')
        that full-screen text detection occasionally skips on 4K screenshots.
        Crops only the native top-right label bar of this cell and runs text_recognizer (~4ms).
        """
        rec_fn = (
            getattr(ocr, "text_rec", None)
            or getattr(ocr, "text_recognizer", None)
            if ocr is not None
            else None
        )
        if rec_fn is None:
            return ""
        h, w = img_np.shape[:2]
        # Top-right label sits inside top ~22% of the first row height, right half of cell width
        nx1 = max(0, int(round((x0 + max(8, (x1 - x0) * 0.45)) / sc)))
        nx2 = min(w, int(round((x1 - 1) / sc)))
        ny1 = max(0, int(round((y0 + 1) / sc)))
        ny2 = min(h, int(round((y0 + 18) / sc)))
        if nx2 - nx1 < 12 or ny2 - ny1 < 8:
            return ""
        crop = img_np[ny1:ny2, nx1:nx2]
        # Skip quickly if no bright white label pixels exist in the top-right strip
        if float(np.percentile(crop, 98)) < 115:
            return ""
        try:
            rec_res, _ = rec_fn([crop])
            if rec_res and len(rec_res) > 0:
                txt, conf = str(rec_res[0][0]).strip(), float(rec_res[0][1])
                if txt and conf >= 0.40:
                    return txt
            # Secondary attempt with dark-on-white inverted padded crop for busy icon backgrounds
            gray_c = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
            inv_c = cv2.cvtColor(255 - gray_c, cv2.COLOR_GRAY2RGB)
            pad_c = cv2.copyMakeBorder(inv_c, 6, 6, 12, 12, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            rec_res2, _ = rec_fn([pad_c])
            if rec_res2 and len(rec_res2) > 0:
                txt2, conf2 = str(rec_res2[0][0]).strip(), float(rec_res2[0][1])
                if txt2 and conf2 >= 0.40:
                    return txt2
        except Exception:
            pass
        return ""

    def parse_container_screen(
        self,
        img_np: np.ndarray,
        lines: List[Dict[str, Any]],
        ocr: Any = None,
    ) -> Optional[Dict[str, Any]]:
        h, w = img_np.shape[:2]
        if h < 480 or w < 640 or not self.item_buckets:
            return None

        sc = 1080.0 / float(h)
        im1080 = cv2.resize(img_np, (int(round(w * sc)), 1080), interpolation=cv2.INTER_AREA)
        grid = self._detect_container_grid(im1080)
        if not grid:
            return None

        gx1, gy1, gx2, gy2, cols, rows, (ox1, oy1, ox2, oy2) = grid
        boxes, occupied_cells = self._segment_grid_items(im1080, gx1, gy1, cols, rows)
        if not boxes:
            return None

        ocr_1080 = [
            (l["bounds"][0] * sc, l["bounds"][1] * sc, l["bounds"][2] * sc, l["bounds"][3] * sc, l["text"].strip())
            for l in lines
            if l["text"].strip()
        ]

        # Extract container popup title from header bar (exclude right-side sort/close buttons)
        title_parts = []
        for lx1, ly1, lx2, ly2, txt in ocr_1080:
            lcy = (ly1 + ly2) * 0.5
            if (oy1 - 2) <= lcy <= (gy1 + 2) and (ox1 - 4) <= lx1 <= (ox2 - 72):
                cleaned = re.sub(r"[\s↑↓▲▼×✕]+", "", txt).strip()
                if cleaned:
                    title_parts.append((lx1, cleaned))
        title_parts.sort(key=lambda x: x[0])
        container_name = " ".join(x[1] for x in title_parts).strip() or f"容器 ({cols}x{rows})"

        # Group boxes by (wc, hc) so each grid size runs ONE batched BLAS matmul!
        boxes_by_size: Dict[Tuple[int, int], List[Tuple[int, int, int, int, str, str]]] = {}
        for (c, r, wc, hc) in boxes:
            sz = (wc, hc)
            if sz not in self.item_buckets:
                continue
            y0, x0 = gy1 + r * 63, gx1 + c * 63
            x1 = x0 + wc * 63

            raw_lbl = self._extract_cell_label(ocr_1080, x0, y0, x1)
            if not raw_lbl and ocr is not None:
                raw_lbl = self._ocr_single_cell_label(img_np, sc, x0, y0, x1, ocr)
            nlbl = norm_label(raw_lbl)

            if any(frag in raw_lbl for frag in SKIP_LABEL_FRAGMENTS):
                continue

            tracked_for_sz = self.tracked_short_by_size.get(sz, {})
            nontracked_for_sz = self.nontracked_short_by_size.get(sz, set())
            if nlbl and nlbl in nontracked_for_sz and nlbl not in tracked_for_sz:
                continue

            boxes_by_size.setdefault(sz, []).append((c, r, wc, hc, raw_lbl, nlbl))

        matched_counts: Dict[str, int] = {}
        shifts = ((0, 0), (-1, 0), (1, 0), (0, -1), (0, 1))
        n_shifts = len(shifts)

        for sz, grp in boxes_by_size.items():
            bkt = self.item_buckets[sz]
            m = self.masks_by_size[sz]
            wc, hc = sz
            tw, th = TPL_CELL * wc, TPL_CELL * hc
            tracked_for_sz = self.tracked_short_by_size.get(sz, {})
            nontracked_for_sz = self.nontracked_short_by_size.get(sz, set())

            # Build single stacked query matrix (len(grp) * n_shifts, D)
            all_vecs = []
            all_raws = []
            valid_entries = []
            for entry in grp:
                c, r, _, _, raw_lbl, nlbl = entry
                y0, x0 = gy1 + r * 63, gx1 + c * 63
                e_vecs, e_raws = [], []
                for dy, dx in shifts:
                    yy, xx = y0 + dy, x0 + dx
                    patch = im1080[yy:yy + hc * 63, xx:xx + wc * 63]
                    if patch.shape[0] == hc * 63 and patch.shape[1] == wc * 63:
                        p_rs = cv2.resize(patch, (tw, th), interpolation=cv2.INTER_AREA)
                        vn, vr = _build_vec(p_rs, m)
                        e_vecs.append(vn)
                        e_raws.append(vr)
                if e_vecs:
                    start_i = len(all_vecs)
                    all_vecs.extend(e_vecs)
                    all_raws.extend(e_raws)
                    valid_entries.append((entry, start_i, len(e_vecs)))

            if not valid_entries:
                continue

            # ONE batched matrix multiply for ALL boxes of this grid size!
            ncc_all = np.stack(all_vecs, axis=0) @ bkt["T_norm"].T

            for (c, r, _, _, raw_lbl, nlbl), start_i, cnt_s in valid_entries:
                sub_ncc = ncc_all[start_i:start_i + cnt_s]
                best_s = np.argmax(sub_ncc, axis=0)
                best_ncc = sub_ncc[best_s, np.arange(sub_ncc.shape[1])]

                top_k = list(np.argsort(best_ncc)[-10:][::-1])
                if nlbl and nlbl in tracked_for_sz:
                    for ki, (_, _, sname, _) in enumerate(bkt["meta"]):
                        if sname == nlbl and ki not in top_k:
                            top_k.append(ki)

                best_cand = None
                best_final = -1.0
                for ki in top_k:
                    si = int(best_s[ki])
                    ncc = float(best_ncc[ki])
                    l1 = float(np.mean(np.abs(all_raws[start_i + si] - bkt["T_raw"][ki]))) / 255.0
                    iid, name, sname, _ = bkt["meta"][ki]
                    score = ncc - 0.55 * max(0.0, l1 - 0.05)

                    lbl_match = False
                    exact_unique = False
                    if nlbl and sname:
                        if nlbl == sname:
                            score += 0.22
                            lbl_match = True
                            if len(tracked_for_sz.get(nlbl, [])) == 1 and nlbl not in nontracked_for_sz:
                                exact_unique = True
                        elif len(nlbl) >= 2 and (nlbl in sname or sname in nlbl):
                            score += 0.14
                            lbl_match = True
                        elif len(nlbl) >= 2 and nlbl in norm_label(name):
                            score += 0.12
                            lbl_match = True
                        else:
                            score -= 0.10

                    if score > best_final:
                        best_final = score
                        best_cand = (iid, name, ncc, l1, score, lbl_match, exact_unique)

                if not best_cand:
                    continue

                iid, name, ncc, l1, fsc, lbl_m, exact_unique = best_cand
                has_disagreeing_lbl = bool(nlbl) and not lbl_m
                accepted = (
                    (exact_unique and ncc >= 0.15)
                    or (lbl_m and fsc >= 0.72 and ncc >= 0.48)
                    or (not nlbl and fsc >= 0.77 and ncc >= 0.75)
                    or (has_disagreeing_lbl and fsc >= 0.82 and ncc >= 0.85)
                )
                if accepted:
                    matched_counts[iid] = matched_counts.get(iid, 0) + 1

        matched_named = [
            {
                "id": iid,
                "name": self.collection_by_id[iid]["name"],
                "count": cnt,
                "requires_fir": bool(self.collection_by_id[iid].get("requires_fir", False)),
                "total_need": int(self.collection_by_id[iid].get("total_need", 0)),
            }
            for iid, cnt in sorted(
                matched_counts.items(),
                key=lambda kv: (-kv[1], self.collection_by_id[kv[0]]["name"]),
            )
            if iid in self.collection_by_id
        ]

        return {
            "container_name": container_name,
            "grid_size": [cols, rows],
            "occupied_cells": occupied_cells,
            "total_items": len(boxes),
            "matched_counts": matched_counts,
            "matched_named": matched_named,
        }


_MATCHER_SINGLETON: Optional[VisualMatcher] = None


def get_visual_matcher() -> VisualMatcher:
    global _MATCHER_SINGLETON
    if _MATCHER_SINGLETON is None:
        _MATCHER_SINGLETON = VisualMatcher()
    return _MATCHER_SINGLETON
