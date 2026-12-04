"""Căn tư thế từng khung + cổng kiểm có số (port viết lại từ loi/can_va_cong.py).

can_tu_the(): quanh tư thế mô hình (cx,cy,g) KHỔ CHUẨN — thử góc g+dg, matchTemplate có mặt nạ (thông cao) trong cửa ±R, parabol dưới điểm ảnh.
  Mẫu/mặt nạ ở toạ độ logo (S×S, không đổi theo khổ): khung được warp thẳng vào ô SS×SS của TOẠ ĐỘ LOGO (phóng 1/s) ⇒ R, mẫu, thông cao đều "px logo",
  chỉ canh_mep nhân s. Trả (cx,cy,g,điểm) khổ chuẩn hoặc None (logo chạm mép khung / điểm thấp).
lech_sang_loi / giu_van / px_loi: cổng đo, nhận MẢNG CẮT ROI (f[roi], r[roi], a) — không đụng toàn khung.
"""
from __future__ import annotations

import cv2
import numpy as np

from .khung import he_so

xam = lambda im: cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)


def thong_cao(g, s=2):
    g = g.astype(np.float32)
    return g - cv2.GaussianBlur(g, (0, 0), s)


def mau_can(bd, s_hp=2):
    """Mẫu căn (xám của aC, thông cao) trong toạ độ logo của BanDo `bd`."""
    return thong_cao(xam(np.clip(bd.aC, 0, 255).astype(np.uint8)), s_hp)


def mat_na_vuong(S, nua=46):
    """Mặt nạ vuông cạnh 2·nua giữa ô S×S (ho1: 92)."""
    m, h = np.zeros((S, S), np.float32), S // 2
    m[h - nua:h + nua, h - nua:h + nua] = 1
    return m


def mat_na_loi(bd, ti=0.5, co=3):
    """Mặt nạ lõi: a0 > ti·AM, co `co`×`co` (B3)."""
    return cv2.erode((bd.a0 > ti * bd.AM).astype(np.uint8), np.ones((co, co), np.uint8)).astype(np.float32)


def _parab(r, p, ax):
    i = p[ax]
    n = r.shape[1 - ax]
    if 0 < i < n - 1:
        a = r[p[1], p[0] - 1] if ax == 0 else r[p[1] - 1, p[0]]
        b = r[p[1], p[0]]
        c = r[p[1], p[0] + 1] if ax == 0 else r[p[1] + 1, p[0]]
        d = a - 2 * b + c
        return 0.5 * (a - c) / d if d < 0 else 0.0
    return 0.0


def can_tu_the(G, mau, mat_na, cx, cy, g, R=4, dgs=np.arange(-1.5, 1.51, 0.5), canh_mep=100, diem_min=0.3, s_hp=2):
    """G: khung xám float [H,W]; mau, mat_na: S×S toạ độ logo (mẫu đã thông cao). R theo px logo; canh_mep theo px chuẩn."""
    H, W = G.shape
    sx, sy, s = he_so(H, W)
    fx, fy = cx * sx, cy * sy
    b = cv2.boxPoints(((fx, fy), (canh_mep * s, canh_mep * s), -g))
    if b[:, 0].min() < 0 or b[:, 0].max() > W or b[:, 1].min() < 0 or b[:, 1].max() > H:
        return None
    S = mau.shape[0]
    SS = S + 2 * R
    hs = SS / 2
    best = None
    for dg in dgs:
        M = cv2.getRotationMatrix2D((fx, fy), -(g + dg), 1.0 / s)
        M[:, 2] += (hs - fx, hs - fy)
        Lc = thong_cao(cv2.warpAffine(G, M, (SS, SS), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT), s_hp)
        r = cv2.matchTemplate(Lc, mau, cv2.TM_CCORR_NORMED, mask=mat_na)
        r[~np.isfinite(r)] = -1
        _, mv, _, p = cv2.minMaxLoc(r)
        if best is None or mv > best[0]:
            best = (mv, dg, p, r)
    mv, dg, p, r = best
    if mv < diem_min:
        return None
    dx = p[0] - R + _parab(r, p, 0)
    dy = p[1] - R + _parab(r, p, 1)
    th = np.deg2rad(g + dg)
    ux, uy = np.cos(th) * dx + np.sin(th) * dy, -np.sin(th) * dx + np.cos(th) * dy  # dời px logo ⇒ px khung = ·s ⇒ khổ chuẩn = ·s/sx|sy
    return cx + ux * s / sx, cy + uy * s / sy, g + dg, float(mv)


def lech_sang_loi(f, r, a, a_loi, nguong_phang=6.0, dien_tich_min=0):
    """Trả (lệch sau gỡ, lệch trước gỡ) hoặc None nếu vòng ngoài không phẳng. f, r, a: cắt ROI; a = alpha logo cũ (đã chia k); lõi = a >= a_loi."""
    m = (a > 0.02).astype(np.uint8)
    if m.sum() <= dien_tich_min:
        return None
    vong = cv2.dilate(m, np.ones((11, 11))) - m
    if not vong.sum() or f[vong == 1].astype(np.float32).std(0).mean() >= nguong_phang:
        return None
    Ih = cv2.inpaint(f, cv2.dilate(m, np.ones((5, 5))), 5, cv2.INPAINT_TELEA)
    lo = a >= a_loi
    if not lo.any():
        return None
    return float((xam(r) - xam(Ih))[lo].mean()), float((xam(f) - xam(Ih))[lo].mean())


def px_loi(mat_na_cu, alpha_moi, nguong=0.99):
    return int((mat_na_cu & (alpha_moi < nguong)).sum())


def giu_van(f, r, a, a_loi):
    """Tỉ lệ độ lệch chuẩn Laplacian lõi logo sau gỡ / vòng ngoài khung gốc (~1 giữ vân; ≪1 bị tô trơn). Mảng cắt ROI."""
    m = (a > 0.02).astype(np.uint8)
    lo = a >= a_loi
    vong = (cv2.dilate(m, np.ones((15, 15))) - m) == 1
    if not lo.any() or not vong.any():
        return None
    L = lambda im: cv2.Laplacian(xam(im).astype(np.float32), cv2.CV_32F)
    sd = float(L(f)[vong].std())
    return round(float(L(r)[lo].std()) / sd, 3) if sd > 1 else None
