"""Hai vùng TĨNH đục của A4 (icon góc phải-trên + băng nhãn đáy): đo mẫu cũ (NCC BGR trên điểm ảnh lớp phủ) + đè ĐỤC logo mới.

Đo trên khung đã quy về 720×1280 (`ve_720`); đè trên khung thật (quy đổi he_so). Logo mới phủ hết lớp phủ cũ nới 3 px (assert lúc nạp).
"""
from __future__ import annotations

import cv2
import numpy as np

from ..go_va_de import LogoMoi
from ..go_va_de.khung import he_so
from . import hang as H
from .tai_nguyen_a4 import MauTinh, TaiNguyenA4


def ve_720(f: np.ndarray) -> np.ndarray:
    """Khung bất kỳ ⇒ 720×1280 (chỉ để ĐO; đè luôn trên khung thật)."""
    return f if f.shape[:2] == (1280, 720) else cv2.resize(f, (720, 1280), interpolation=cv2.INTER_AREA)


def ncc(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a.astype(np.float32).ravel(), b.astype(np.float32).ravel()
    a, b = a - a.mean(), b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / d) if d > 1e-6 else 0.0


def ncc_mau(f720: np.ndarray, m: MauTinh, dich=(0, 0)) -> float:
    """NCC giữa mẫu cũ `m` và khung (đã 720×1280) tại dịch (dx, dy), chỉ trên điểm ảnh lớp phủ."""
    h, w = m.mn.shape
    x0, y0 = m.x0 + dich[0], m.y0 + dich[1]
    if x0 < 0 or y0 < 0 or x0 + w > 720 or y0 + h > 1280:
        return 0.0
    return ncc(f720[y0:y0 + h, x0:x0 + w][m.mn], m.bgr[m.mn])


def tim_dich(cac_khung: list[np.ndarray], m: MauTinh, r: int = H.DICH_MAX) -> tuple[tuple[int, int], float]:
    """Dịch (dx, dy) ∈ [−r, r]² cho NCC trung bình cao nhất trên vài khung đầu (lớp phủ tĩnh ⇒ một dịch cho cả video)."""
    tot, diem = (0, 0), -2.0
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            s = float(np.mean([ncc_mau(f, m, (dx, dy)) for f in cac_khung]))
            if s > diem:
                tot, diem = (dx, dy), s
    return tot, diem


def dan_bgra(f: np.ndarray, im: np.ndarray, x0: float, y0: float) -> np.ndarray:
    """Dán ảnh BGRA float `im` (toạ độ khổ chuẩn, góc trái-trên (x0, y0)) lên khung thật f (quy đổi he_so)."""
    Hh, W = f.shape[:2]
    sx, sy, _s = he_so(Hh, W)
    if (sx, sy) != (1.0, 1.0):
        im = cv2.resize(im, (max(1, round(im.shape[1] * sx)), max(1, round(im.shape[0] * sy))), interpolation=cv2.INTER_AREA)
    X, Y = round(x0 * sx), round(y0 * sy)
    xa, ya, xb, yb = max(X, 0), max(Y, 0), min(X + im.shape[1], W), min(Y + im.shape[0], Hh)
    if xb <= xa or yb <= ya:
        return f
    s = im[ya - Y:yb - Y, xa - X:xb - X]
    a = s[..., 3:] / 255
    o = f.copy()
    o[ya:yb, xa:xb] = (s[..., :3] * a + f[ya:yb, xa:xb].astype(np.float32) * (1 - a)).clip(0, 255).astype(np.uint8)
    return o


class DeTinh:
    """Đè ĐỤC logo mới lên 2 vùng tĩnh (D1=A): LOGO_vuong ở góc, băng mới ở đáy — vẽ SAU CÙNG (băng nằm trên icon bay như gốc)."""

    def __init__(self, tn: TaiNguyenA4):
        self.lm, self.bang = LogoMoi(H.CANH_GOC, 1.0), tn.bang

    def __call__(self, f: np.ndarray) -> np.ndarray:
        o, _a, _roi = self.lm.de(f, *H.TAM_GOC)
        return dan_bgra(o, self.bang, *H.O_BANG)


def mau_moi_720(tn: TaiNguyenA4) -> dict[str, tuple[np.ndarray, np.ndarray, int, int]]:
    """Ảnh logo mới kỳ vọng ở 2 vùng (khổ chuẩn): {vùng: (bgr, mặt nạ alpha≥0,99, x0, y0)} — để kiem_sau đo NCC 'có logo mới'."""
    from .tai_nguyen_a4 import alpha_moi_720
    nen = DeTinh(tn)(np.full((1280, 720, 3), 128, np.uint8))
    al = alpha_moi_720(tn.bang) >= 0.99
    out = {}
    for ten, m in (("icon_goc", tn.goc), ("nhan_day", tn.day)):
        h, w = m.mn.shape
        out[ten] = (nen[m.y0:m.y0 + h, m.x0:m.x0 + w].astype(np.float32), al[m.y0:m.y0 + h, m.x0:m.x0 + w] & m.mn, m.x0, m.y0)
    return out


def ncc_moi(f720: np.ndarray, mm, dich=(0, 0)) -> float:
    bgr, mn, x0, y0 = mm
    h, w = mn.shape
    return ncc(f720[y0 + dich[1]:y0 + dich[1] + h, x0 + dich[0]:x0 + dich[0] + w][mn], bgr[mn])
