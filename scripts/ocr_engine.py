"""
TarkovOffline - Unified cross-platform OCR engine (RapidOCR 3.10.1 / PP-OCRv6-small).
Default MNN backend with automatic ORT CPU (8 threads) fallback; no CoreML EP, no VLM.
Lazy ko/ru recognition routes to PP-OCRv5 rec weights only on demand.
"""
import os
import re
import threading
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np
from rapidocr import RapidOCR
from rapidocr.utils.typings import EngineType, ModelType, OCRVersion

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(BASE_DIR, "data", "models")

V6_DET_MNN = os.path.join(MODEL_DIR, "PP-OCRv6_det_small.mnn")
V6_REC_MNN = os.path.join(MODEL_DIR, "PP-OCRv6_rec_small.mnn")
V6_DET_ONNX = os.path.join(MODEL_DIR, "PP-OCRv6_det_small.onnx")
V6_REC_ONNX = os.path.join(MODEL_DIR, "PP-OCRv6_rec_small.onnx")
V6_DICT = os.path.join(MODEL_DIR, "ppocrv6_dict.txt")

V5_REC = {
    "ko": ("korean", os.path.join(MODEL_DIR, "korean_PP-OCRv5_rec_mobile.onnx")),
    "ru": ("eslav", os.path.join(MODEL_DIR, "eslav_PP-OCRv5_rec_mobile.onnx")),
}

VER_RE = re.compile(r"\d+\.\d+\.\d+(?:\.\d+)+")


def _build_params(engine: str) -> Dict[str, Any]:
    p: Dict[str, Any] = {
        "Global.use_cls": False,
        "Global.log_level": "warning",
        "Det.ocr_version": OCRVersion.PPOCRV6,
        "Rec.ocr_version": OCRVersion.PPOCRV6,
        "Det.model_type": ModelType.SMALL,
        "Rec.model_type": ModelType.SMALL,
        "Det.lang_type": "ch",
        "Rec.lang_type": "ch",
        "Det.engine_type": EngineType(engine),
        "Rec.engine_type": EngineType(engine),
        "Rec.rec_batch_num": 1,
    }
    if engine == "mnn":
        if os.path.isfile(V6_DET_MNN):
            p["Det.model_path"] = V6_DET_MNN
        if os.path.isfile(V6_REC_MNN):
            p["Rec.model_path"] = V6_REC_MNN
        if os.path.isfile(V6_DICT):
            p["Rec.rec_keys_path"] = V6_DICT
    else:
        if os.path.isfile(V6_DET_ONNX):
            p["Det.model_path"] = V6_DET_ONNX
        if os.path.isfile(V6_REC_ONNX):
            p["Rec.model_path"] = V6_REC_ONNX
        p["EngineConfig.onnxruntime.use_coreml"] = False
        p["EngineConfig.onnxruntime.intra_op_num_threads"] = 8
        p["EngineConfig.onnxruntime.inter_op_num_threads"] = 1
    return p


class OcrEngine:
    """Backward-compatible OCR facade exposing (lines, elapse) and crop/watermark helpers."""

    def __init__(self, engine: Optional[str] = None):
        want = (engine or os.environ.get("TARKOV_OCR_ENGINE") or "mnn").strip().lower()
        if want not in ("mnn", "onnxruntime"):
            want = "mnn"
        self.requested_engine = want
        self.engine = want
        self._lock = threading.RLock()
        self._alternate: Dict[str, RapidOCR] = {}
        if want == "mnn":
            try:
                import MNN  # noqa: F401
                self.ocr = RapidOCR(params=_build_params("mnn"))
            except Exception:
                self.engine = "onnxruntime"
                self.ocr = RapidOCR(params=_build_params("onnxruntime"))
        else:
            self.ocr = RapidOCR(params=_build_params("onnxruntime"))
        self._ensure_rec_ready()

    @property
    def name(self) -> str:
        return f"ppocrv6-small/{self.engine}"

    def _ensure_rec_ready(self) -> None:
        with self._lock:
            self.ocr.recognize_txt([np.zeros((24, 48, 3), dtype=np.uint8)])
            if self.ocr.text_rec is not None:
                self.ocr.text_rec.rec_batch_num = 1

    def _get_lang_engine(self, lang: str) -> RapidOCR:
        key = lang.lower()
        if key not in V5_REC:
            return self.ocr
        with self._lock:
            if key not in self._alternate:
                rec_lang, rec_path = V5_REC[key]
                p = _build_params(self.engine)
                p["Rec.ocr_version"] = OCRVersion.PPOCRV5
                p["Rec.lang_type"] = rec_lang
                p["Rec.model_type"] = ModelType.MOBILE
                p["Rec.engine_type"] = EngineType.ONNXRUNTIME
                if os.path.isfile(rec_path):
                    p["Rec.model_path"] = rec_path
                p["EngineConfig.onnxruntime.use_coreml"] = False
                p["EngineConfig.onnxruntime.intra_op_num_threads"] = 8
                p["EngineConfig.onnxruntime.inter_op_num_threads"] = 1
                self._alternate[key] = RapidOCR(params=p)
                self._alternate[key].recognize_txt([np.zeros((24, 48, 3), dtype=np.uint8)])
                if self._alternate[key].text_rec is not None:
                    self._alternate[key].text_rec.rec_batch_num = 1
            return self._alternate[key]

    def __call__(self, img_np: np.ndarray, lang: Optional[str] = None) -> Tuple[list, float]:
        """Return ([(box, text, score), ...], elapse_seconds) compatible with legacy callers."""
        engine = self._get_lang_engine(lang) if lang else self.ocr
        raw = engine(img_np)
        lines = []
        if raw is not None and raw.boxes is not None and raw.txts is not None:
            boxes = np.asarray(raw.boxes)
            for i, txt in enumerate(raw.txts):
                score = float(raw.scores[i]) if raw.scores is not None else 0.0
                lines.append((boxes[i].tolist(), str(txt), score))
        return lines, float(getattr(raw, "elapse", 0.0) or 0.0)

    def recognize_crop(self, crop_np: np.ndarray) -> Tuple[str, float]:
        """1x direct text_rec (no det, no cls, rec_batch_num=1, no upscaling/CLAHE)."""
        if crop_np is None or crop_np.size == 0:
            return "", 0.0
        with self._lock:
            if self.ocr.text_rec is not None:
                self.ocr.text_rec.rec_batch_num = 1
            out = self.ocr.recognize_txt([crop_np])
        if out is None or not out.txts:
            return "", 0.0
        return str(out.txts[0]).strip(), float(out.scores[0]) if out.scores else 0.0

    def recognize_watermark_roi(self, img_np: np.ndarray) -> Dict[str, Optional[str]]:
        """6.5ms split-ROI pure text_rec watermark reader (C2 validated 8/8)."""
        empty: Dict[str, Optional[str]] = {"version": None, "mode": None}
        h, w = img_np.shape[:2]
        if w < 1000 or h < 600:
            return empty
        y1, y2 = int(h * 0.935), int(h * 0.968)
        x2 = int(w * 0.14)
        roi = img_np[y1:y2, 0:x2]
        if roi.size == 0:
            return empty
        rw = roi.shape[1]
        v_crop = cv2.resize(roi[:, :int(rw * 0.44)], None, fx=2.0, fy=2.0,
                            interpolation=cv2.INTER_LANCZOS4)
        m_crop = cv2.resize(roi[:, int(rw * 0.48):int(rw * 0.70)], None, fx=2.0, fy=2.0,
                            interpolation=cv2.INTER_LANCZOS4)
        vt, _ = self.recognize_crop(v_crop)
        mt, _ = self.recognize_crop(m_crop)
        vm = VER_RE.search(vt)
        version = vm.group(0) if vm else None
        clean = re.sub(r"[^a-z]", "", mt.lower())
        mode = None
        if "pvps" in clean:
            mode = "pvps"
        elif "pve" in clean:
            mode = "pve"
        elif "pvp" in clean:
            mode = "pvp"
        return {"version": version, "mode": mode}


_ENGINE_SINGLETON: Optional[OcrEngine] = None
_ENGINE_LOCK = threading.Lock()


def get_ocr_engine() -> OcrEngine:
    global _ENGINE_SINGLETON
    if _ENGINE_SINGLETON is None:
        with _ENGINE_LOCK:
            if _ENGINE_SINGLETON is None:
                _ENGINE_SINGLETON = OcrEngine()
    return _ENGINE_SINGLETON
