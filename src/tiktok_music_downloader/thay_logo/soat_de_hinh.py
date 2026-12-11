"""Hình học của bước soát sau đè (`soat_de`): dò mẫu TOÀN KHUNG có đệm mép, độ phủ của ô đè lên logo cũ, điểm "dán nhầm".

Một thang điểm với `dinh_vi`/`kiem_hinh`: NCC trên ảnh thông cao σ = `dinh_vi.SIGMA` (½ độ phân giải dùng SIGMA/2). Ảnh được đệm 0
SAU khi lọc thông cao (đệm trên ảnh gốc sinh biên giả — agy R3b đo góc tụt 0,566 → 0,414), đệm theo từng trục (tw//2, th//2) để logo
cắt mép (bay ra ngoài khung một phần) vẫn có đỉnh, và logo dẹt không sinh đỉnh có phần trong khung rỗng.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .dinh_vi import SIGMA, _dinh_nms, _hp
from .kiem_hinh import diem_tai

TOP_K = 5           # số đỉnh lấy ở ½ độ phân giải mỗi khung (NMS bán kính nửa mẫu)
TINH_PX = 4         # tinh full-res ±4 px quanh đỉnh thô
BAN_KINH_NHAM = 4   # ROI chấm "dán nhầm" = ô đè ± max(4, PAD_TAM_NEN)
PAD_TO = 3          # = render.PAD_TO: vùng tô lấp quanh ô đè (không nhập render để lõi khỏi kéo ffmpeg/IO)


@dataclass
class MauSoat:
    """Mẫu ở cỡ vết trung vị (tw × th): bản full-res và ½-res đã lọc thông cao, cùng ảnh xám để chấm `diem_tai`."""
    u8: np.ndarray
    full: np.ndarray
    nua: np.ndarray

    @property
    def tw(self) -> int:
        return self.full.shape[1]

    @property
    def th(self) -> int:
        return self.full.shape[0]


def dung_mau_soat(mau: np.ndarray, w: int, h: int) -> MauSoat | None:
    u8 = np.clip(mau, 0, 255).astype(np.uint8)
    if w < 8 or h < 8:
        return None
    full = _hp(cv2.resize(u8, (w, h), interpolation=cv2.INTER_LINEAR), SIGMA)
    nua = _hp(cv2.resize(u8, (w // 2, h // 2), interpolation=cv2.INTER_AREA), SIGMA / 2)
    if float(full.std()) < 1e-3 or float(nua.std()) < 1e-3:
        return None
    return MauSoat(u8, full, nua)


def anh_dem(g: np.ndarray, m: MauSoat) -> tuple[np.ndarray, int, int]:
    """Thông cao full-res của khung, đệm 0 mỗi trục nửa mẫu. Trả (ảnh, đệm x, đệm y)."""
    px, py = m.tw // 2, m.th // 2
    return cv2.copyMakeBorder(_hp(g, SIGMA), py, py, px, px, cv2.BORDER_CONSTANT, value=0), px, py


def do_toan_khung(g: np.ndarray, gfp: np.ndarray, px: int, py: int, m: MauSoat, nguong: float) -> list[tuple[int, int, float]]:
    """Đỉnh mẫu trong cả khung (toạ độ góc trên-trái full-res, có thể âm khi logo cắt mép), điểm ≥ `nguong`, giảm dần, không trùng."""
    H, W = g.shape
    gh = _hp(cv2.resize(g, (W // 2, H // 2), interpolation=cv2.INTER_AREA), SIGMA / 2)
    hx, hy = m.nua.shape[1] // 2, m.nua.shape[0] // 2
    ghp = cv2.copyMakeBorder(gh, hy, hy, hx, hx, cv2.BORDER_CONSTANT, value=0)
    if ghp.shape[0] < m.nua.shape[0] or ghp.shape[1] < m.nua.shape[1]:
        return []
    out: list[tuple[int, int, float]] = []
    for x, y, _ in _dinh_nms(cv2.matchTemplate(ghp, m.nua, cv2.TM_CCOEFF_NORMED), TOP_K, *m.nua.shape):
        X, Y = 2 * (x - hx), 2 * (y - hy)  # góc trên-trái full-res (toạ độ khung)
        x0, y0 = max(0, X + px - TINH_PX), max(0, Y + py - TINH_PX)
        x1, y1 = min(gfp.shape[1], X + px + m.tw + TINH_PX), min(gfp.shape[0], Y + py + m.th + TINH_PX)
        if x1 - x0 < m.tw or y1 - y0 < m.th:
            continue
        _, s, _, (lx, ly) = cv2.minMaxLoc(cv2.matchTemplate(gfp[y0:y1, x0:x1], m.full, cv2.TM_CCOEFF_NORMED))
        xx, yy = x0 + lx - px, y0 + ly - py
        if s >= nguong and _phan_trong(xx, yy, m.tw, m.th, W, H) > 0 and all(
                abs(xx - o[0]) > m.tw // 2 or abs(yy - o[1]) > m.th // 2 for o in out):
            out.append((int(xx), int(yy), round(float(s), 3)))
    return sorted(out, key=lambda o: -o[2])


def _phan_trong(x: int, y: int, w: int, h: int, W: int, H: int) -> int:
    return max(0, min(W, x + w) - max(0, x)) * max(0, min(H, y + h) - max(0, y))


def do_phu(dinh: tuple, tw: int, th: int, e: dict | None, W: int, H: int) -> float:
    """Phần logo TRONG KHUNG tại `dinh` được vùng tô lấp của ô `e` (box ± PAD_TO, kẹp khung) che: ∩ / phần trong khung. Logo cắt mép
    được đo trên phần nhìn thấy (agy R2b B2: tính trên cả mẫu thì logo cắt mép tối đa 0,818 < 0,90 ⇒ sót vĩnh viễn)."""
    x, y = dinh[0], dinh[1]
    vis = _phan_trong(x, y, tw, th, W, H)
    if vis <= 0:
        return 1.0
    if e is None or "x" not in e:
        return 0.0
    vx0, vy0 = max(0, e["x"] - PAD_TO), max(0, e["y"] - PAD_TO)
    vx1, vy1 = min(W, e["x"] + e["w"] + PAD_TO), min(H, e["y"] + e["h"] + PAD_TO)
    tx0, ty0, tx1, ty1 = max(0, x), max(0, y), min(W, x + tw), min(H, y + th)
    iw, ih = min(vx1, tx1) - max(vx0, tx0), min(vy1, ty1) - max(vy0, ty0)
    return 0.0 if iw <= 0 or ih <= 0 else iw * ih / vis


def _roi_truc(a: int, l: int, t: int, n: int, r: int) -> tuple[int, int]:
    """Khoảng ROI một trục quanh ô [a, a+l) bán kính r, nới thêm phần thiếu so với mẫu (t − l) VỀ PHÍA MÉP khi ô chạm mép khung (logo
    bị cắt ở đó), chia đôi khi ô ở giữa (agy R3b lưu ý 1)."""
    d = max(0, t - l)
    if a <= r:
        return a - r - d, a + l + r
    if a + l >= n - r:
        return a - r, a + l + r + d
    return a - r - d // 2, a + l + r + (d - d // 2)


def diem_nham(gfp: np.ndarray, px: int, py: int, e: dict, m: MauSoat, gf_khong_dem: np.ndarray, W: int, H: int,
              ban_kinh: int = BAN_KINH_NHAM) -> float:
    """Điểm logo cũ tại ô đè `e` = max(dò mẫu cỡ GỐC trong ROI có đệm mép; `diem_tai` đổi cỡ mẫu về ô). Dò cỡ gốc giữ điểm khi ô
    được nới +4 px hoặc bị cắt mép (resize mẫu theo ô làm logo thật tụt 0,85 → 0,25 — agy R2b B2)."""
    x0, x1 = _roi_truc(e["x"], e["w"], m.tw, W, ban_kinh)
    y0, y1 = _roi_truc(e["y"], e["h"], m.th, H, ban_kinh)
    x0, x1 = max(0, x0 + px), min(gfp.shape[1], x1 + px)
    y0, y1 = max(0, y0 + py), min(gfp.shape[0], y1 + py)
    goc = -1.0
    if x1 - x0 >= m.tw and y1 - y0 >= m.th:
        goc = float(cv2.minMaxLoc(cv2.matchTemplate(gfp[y0:y1, x0:x1], m.full, cv2.TM_CCOEFF_NORMED))[1])
    doi_co = diem_tai(gf_khong_dem, m.u8, e["x"], e["y"], e["w"], e["h"])[0]
    return round(max(goc, doi_co), 3)


def do_da_ti_le(gfp: np.ndarray, px: int, py: int, dinh: tuple, m: MauSoat, ti_le=(0.9, 1.0, 1.1),
                ban_kinh: int = 8) -> tuple[int, int, int, int, float] | None:
    """Lượt 2: dò mẫu ở 3 tỉ lệ quanh đỉnh (±ban_kinh). Trả (x, y, w, h, điểm) tốt nhất, toạ độ khung."""
    best = None
    for s in ti_le:
        w, h = max(8, round(m.tw * s)), max(8, round(m.th * s))
        t = _hp(cv2.resize(m.u8, (w, h), interpolation=cv2.INTER_LINEAR), SIGMA)
        cx, cy = dinh[0] + m.tw // 2, dinh[1] + m.th // 2
        x0, y0 = max(0, cx - w // 2 - ban_kinh + px), max(0, cy - h // 2 - ban_kinh + py)
        x1, y1 = min(gfp.shape[1], cx + w - w // 2 + ban_kinh + px), min(gfp.shape[0], cy + h - h // 2 + ban_kinh + py)
        if x1 - x0 < w or y1 - y0 < h or float(t.std()) < 1e-3:
            continue
        _, sc, _, (lx, ly) = cv2.minMaxLoc(cv2.matchTemplate(gfp[y0:y1, x0:x1], t, cv2.TM_CCOEFF_NORMED))
        if best is None or sc > best[4]:
            best = (x0 + lx - px, y0 + ly - py, w, h, float(sc))
    return best
