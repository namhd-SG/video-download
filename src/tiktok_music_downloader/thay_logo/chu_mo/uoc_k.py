"""Hệ số hiện diện k TỪNG KHUNG (logo mờ/đậm dần) — lượt 1 của render (port `render_chu.py` lab, khối `k_khung`).

k đo trên chính video (không học). Để vừa ngân sách: đo mỗi BUOC_K khung, trung vị trượt (±NUA_CUA_SO khung) trong ĐOẠN liền
(cùng vị trí không nhảy >12px và đều là khung gỡ). Khung không đủ tín hiệu (nan) lấy k khung tin được gần nhất cùng đoạn, và chỉ ≤1
(gỡ thiếu để logo mới đục 0,3 che; gỡ lố thì thủng nền màu). Dải k p5–p95 < K_HEP ⇒ k=1 (k ước chỉ là nhiễu)."""
from __future__ import annotations

import cv2
import numpy as np

from .dau_hp import uoc_k
from .mo_hinh import Chu2
from .ngan_sach import DongHo

BUOC_K, NUA_CUA_SO, K_HEP = 3, 6, 0.1
K_MIN, K_MAX = 0.3, 1.8
CO_GO = (0, 1, 2, 4, 5)   # cờ gỡ+đè: 0–2 định vị, 4 nội suy, 5 hai giả thuyết; 3 = bỏ, 6 = chỉ đè


def la_go(co) -> bool:
    return round(float(co)) in CO_GO


def uoc_k_khung(ch: Chu2, f, cx, cy, sc) -> float:
    ix, iy, al, be = ch.hop2(cx, cy, sc)
    a = np.zeros(f.shape[:2], np.float32)
    ch.dat(a, al, ix, iy)
    m = (a > 0.05).astype(np.uint8)
    if m.sum() < 30:
        return float("nan")
    b = np.zeros(f.shape, np.float32)
    ch.dat(b, be, ix, iy)
    yb = 0.299 * b[..., 2] + 0.587 * b[..., 1] + 0.114 * b[..., 0]
    return uoc_k(f, a, yb, cv2.dilate(m, np.ones((5, 5))))


def doan_lien(vt):
    """Chỉ số đoạn từng khung: tách khi khung không phải gỡ hoặc nhảy >12px."""
    seg, sid = np.zeros(len(vt), int), 0
    for n in range(1, len(vt)):
        if not (la_go(vt[n, 3]) and la_go(vt[n - 1, 3])) or np.hypot(*(vt[n, :2] - vt[n - 1, :2])) > 12:
            sid += 1
        seg[n] = sid
    return seg


def lam_muot_k(vt, kr, mau_do):
    """kr (nan = không đủ tín hiệu hoặc không đo), mau_do (đã đo). Trả KK (N,) theo luật trên."""
    N, KK, seg = len(vt), np.ones(len(vt)), doan_lien(vt)
    for n in range(N):
        if not la_go(vt[n, 3]):
            continue
        lo, hi = max(0, n - NUA_CUA_SO), min(N, n + NUA_CUA_SO + 1)
        w = kr[lo:hi][(seg[lo:hi] == seg[n]) & ~np.isnan(kr[lo:hi])]
        if len(w):
            KK[n] = np.median(w)
        else:
            cung = np.where((seg == seg[n]) & ~np.isnan(kr))[0]
            if len(cung):
                KK[n] = kr[cung[np.argmin(np.abs(cung - n))]]
        if mau_do[n] and np.isnan(kr[n]):
            KK[n] = min(KK[n], 1.0)
    return KK


def uoc_k_ca_video(video, vt, ch: Chu2, dong_ho: DongHo | None = None):
    """Trả (KK (N,), [p5, p50, p95] của k trên khung có logo)."""
    N = len(vt)
    kr, do = np.full(N, np.nan), np.zeros(N, bool)
    ca = cv2.VideoCapture(video)
    try:
        for n in range(N):
            if n % BUOC_K or not la_go(vt[n, 3]):
                if not ca.grab():
                    break
                continue
            ok, f = ca.read()
            if not ok:
                break
            kr[n], do[n] = uoc_k_khung(ch, f, *vt[n, :3]), True
            if dong_ho and n % 150 == 0:
                dong_ho.kiem("(ước k)")
    finally:
        ca.release()
    kr = np.clip(kr, K_MIN, K_MAX)
    KK = lam_muot_k(vt, kr, do)
    q = np.percentile(KK[vt[:, 3] < 3], [5, 50, 95]) if (vt[:, 3] < 3).any() else np.ones(3)
    if q[2] - q[0] < K_HEP:
        KK[:] = 1.0
    return KK, [round(float(x), 3) for x in q]
