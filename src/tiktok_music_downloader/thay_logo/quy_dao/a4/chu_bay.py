"""Chữ mờ bay A4 "AI LANGUAGE LEARNING & TUTOR" (~150×20 px, trắng mờ a ≤ 0,2): dò, chọn chu kỳ + pha, GỠ (không đè — D2=A).

Đường bay gấp khúc nảy cùng hình ở mọi video, 2 tốc độ: P = 288 | 360 khung (30 fps). Bảng pha `a4_chu_quy_dao.json` = tâm chữ theo i % P.
Dò = NCC ảnh thông cao với mẫu thông cao của aC (`mau_do`). Gỡ = đảo trộn `chu_mo.go_chu.dao` (a, aC học riêng cho A4) trên ROI.
"""
from __future__ import annotations

import cv2
import numpy as np

from ...chu_mo.go_chu import dao
from ..go_va_de.khung import he_so
from . import hang as H
from .tai_nguyen_a4 import TaiNguyenA4

NGUONG_DO = 0.5      # đỉnh NCC ≥ 0,5 = khung thấy chữ (M1: 30–46% khung)
NGUONG_RO = 0.6      # tập khung chữ RÕ cho kiem_sau
KHOP_PX = 8.0        # đỉnh dò cách bảng pha ≤ 8 px ⇒ khớp


def thong_cao(g: np.ndarray) -> np.ndarray:
    g = g.astype(np.float32)
    return g - cv2.GaussianBlur(g, (0, 0), 3)


def mau_do(tn: TaiNguyenA4) -> tuple[np.ndarray, float, float]:
    """(mẫu thông cao, lệch tâm x, y của mẫu so với tâm chữ) — mẫu = bbox a>0,02 của aC xám đặt trên nền 128."""
    a = tn.chu_a
    ys, xs = np.where(a > 0.02)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    J = (tn.chu_aC.mean(2) + (1 - a) * 128)[y0:y1, x0:x1]
    h, w = a.shape
    return thong_cao(J), (x0 + x1) / 2 - w / 2, (y0 + y1) / 2 - h / 2


def do_khung(g720_hp: np.ndarray, md) -> tuple[float, float, float]:
    """(đỉnh NCC, cx, cy) tâm chữ trên khung thông cao 720×1280."""
    T, ox, oy = md
    r = cv2.matchTemplate(g720_hp, T, cv2.TM_CCOEFF_NORMED)
    _, mx, _, (x, y) = cv2.minMaxLoc(r)
    return float(mx), x + T.shape[1] / 2 - ox, y + T.shape[0] / 2 - oy


def chon_chu_ky(dos: list[tuple[int, float, float, float]], tn: TaiNguyenA4) -> dict:
    """dos = [(khung, ncc, cx, cy)] ⇒ {P, pha, ti_le, ti_le_khac, n_tot, khung_ro}: (P, pha) khớp nhiều đỉnh dò nhất.
    ti_le = phần đỉnh tốt (≥ NGUONG_DO) nằm cách bảng ≤ KHOP_PX; ti_le_khac = tốt nhất của chu kỳ CÒN LẠI."""
    tot = np.array([(i, x, y) for i, s, x, y in dos if s >= NGUONG_DO], float).reshape(-1, 3)
    kq = {"P": None, "pha": None, "ti_le": 0.0, "ti_le_khac": 0.0, "n_tot": len(tot), "khung_ro": []}
    if len(tot) == 0:
        return kq
    diem = {}
    for P, bang in tn.bang_chu.items():
        idx = (tot[:, :1].astype(int) + np.arange(P)[None, :]) % P            # (n, P): pha thử
        d = np.hypot(bang[idx, 0] - tot[:, 1:2], bang[idx, 1] - tot[:, 2:3])
        khop = (d <= KHOP_PX).mean(0)
        pha = int(np.argmax(khop))
        diem[P] = (float(khop[pha]), pha)
    P = max(diem, key=lambda k: diem[k][0])
    ti, pha = diem[P]
    khac = max((v[0] for k, v in diem.items() if k != P), default=0.0)
    bang = tn.bang_chu[P]
    ro = [i for i, s, x, y in dos if s >= NGUONG_RO and np.hypot(*(bang[(i + pha) % P] - (x, y))) <= KHOP_PX]
    kq.update(P=P, pha=pha, ti_le=round(ti, 3), ti_le_khac=round(khac, 3), khung_ro=ro)
    return kq


def vi_tri(tn: TaiNguyenA4, P: int, pha: int, i: int) -> tuple[float, float]:
    x, y = tn.bang_chu[P][(i + pha) % P]
    return float(x), float(y)


def can_chu(f: np.ndarray, md, cx: float, cy: float, r: int = H.R_CHU) -> tuple[float, float, float]:
    """Căn tâm chữ ±r px quanh (cx, cy) khổ chuẩn trên khung thật: (cx', cy', ncc). Ngoài khung ⇒ (cx, cy, 0)."""
    T, ox, oy = md
    Hh, W = f.shape[:2]
    sx, sy, _s = he_so(Hh, W)
    th, tw = T.shape
    x0, y0 = int(round(cx + ox - tw / 2)) - r, int(round(cy + oy - th / 2)) - r
    if x0 < 0 or y0 < 0 or x0 + tw + 2 * r > 720 or y0 + th + 2 * r > 1280:
        return cx, cy, 0.0
    X0, Y0, X1, Y1 = int(x0 * sx), int(y0 * sy), int(np.ceil((x0 + tw + 2 * r) * sx)), int(np.ceil((y0 + th + 2 * r) * sy))
    g = cv2.cvtColor(f[Y0:Y1, X0:X1], cv2.COLOR_BGR2GRAY)
    if (sx, sy) != (1.0, 1.0):
        g = cv2.resize(g, (tw + 2 * r, th + 2 * r), interpolation=cv2.INTER_AREA)
    res = cv2.matchTemplate(thong_cao(g), T, cv2.TM_CCOEFF_NORMED)
    _, mx, _, (x, y) = cv2.minMaxLoc(res)
    nx, ny = x0 + x + tw / 2 - ox, y0 + y + th / 2 - oy   # tâm tuyệt đối (không cộng dồn sai số làm tròn của ô cắt)
    if abs(nx - cx) < 1 and abs(ny - cy) < 1:
        return cx, cy, float(mx)   # lệch dưới 1 px ⇒ giữ vị trí bảng (lẻ điểm ảnh)
    return nx, ny, float(mx)


def go_chu(f: np.ndarray, tn: TaiNguyenA4, cx: float, cy: float) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Gỡ chữ tâm (cx, cy) khổ chuẩn khỏi khung thật f ⇒ (khung mới, ROI (y0,y1,x0,x1)). 0 px ngoài ROI đổi."""
    Hh, W = f.shape[:2]
    sx, sy, s = he_so(Hh, W)
    h, w = tn.chu_a.shape
    X, Y = cx * sx, cy * sy
    x0, y0 = max(0, int(X - w * s / 2) - 4), max(0, int(Y - h * s / 2) - 4)
    x1, y1 = min(W, int(np.ceil(X + w * s / 2)) + 5), min(Hh, int(np.ceil(Y + h * s / 2)) + 5)
    if x1 <= x0 or y1 <= y0:
        return f, (0, 0, 0, 0)
    M = np.float32([[s, 0, X - x0 - s * w / 2], [0, s, Y - y0 - s * h / 2]])
    a = np.clip(cv2.warpAffine(tn.chu_a, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR), 0, 0.95)
    b = cv2.warpAffine(tn.chu_aC, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR)
    r, _a = dao(f[y0:y1, x0:x1], a, b)
    o = f.copy()
    o[y0:y1, x0:x1] = r
    return o, (y0, y1, x0, x1)
