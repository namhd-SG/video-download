"""LIỀN MẠCH LOGO MỚI: lấp mọi khung chưa định vị để logo mới KHÔNG bật/tắt (nhấp nháy) giữa các đoạn (port `lien_mach_logo.py` lab).

Đoạn trống [a,b] giữa hai khung biết A=a−1, B=b+1:
 - NỘI SUY (cờ 4, gỡ + đè): hai đầu gần (≤ VMAX·(L+1) + 6 px) ⇒ nội suy tuyến tính vị trí + cỡ.
 - CHUYỂN ĐỘNG NHANH (cờ 4): hai đầu đều có vận tốc > VMAX ⇒ hai tia A, B; trùng ⇒ trộn; không ⇒ DỘI (đổi tia tại điểm gần nhất).
 - HAI GIẢ THUYẾT (cờ 5, gỡ + đè): hai đầu xa (logo nhảy trong đoạn) ⇒ đo điểm cục bộ tại A và B từng khung, cắt tại điểm tối đa tổng điểm.
 - CHỈ ĐÈ (cờ 6, không gỡ): khung không đủ tín hiệu ⇒ giữ logo mới ở vị trí theo điểm cắt để liền mặt.
 - Đầu/cuối video: giữ vị trí khung biết gần nhất (cờ 6) nếu đoạn ≤ DAU_CUOI_TOI_DA khung; dài hơn là phần ngoài nội dung (outro/khung
   đầu không logo; lab cắt `--cat`) ⇒ GIỮ cờ 3, không đè logo mới vào chỗ không có logo. Rồi cộng dồn vận tốc cho đoạn cờ 6 dài (lien_mach_cong_don)."""
from __future__ import annotations

import numpy as np

from .dau_hp import do_cuc_bo
from .doan_trong import doan_trong
from .lien_mach_cong_don import cong_don_doan
from .ngan_sach import DongHo

VMAX, T2, BIEN = 3.0, 0.22, 0.05
DAU_CUOI_TOI_DA = 60   # khung (~2 s)


def lap_doan(khung, mau, a, b, P, biet) -> None:
    """Lấp [a,b] trong P (N,4) theo hai khung biết a−1, b+1."""
    N = len(P)
    A = P[a - 1, :3] if a > 0 else None
    B = P[b + 1, :3] if b + 1 < N else None
    if A is None or B is None:   # đầu/cuối video: giữ vị trí khung biết gần nhất, chỉ đè (đoạn dài ⇒ ngoài nội dung, để cờ 3)
        if b - a + 1 > DAU_CUOI_TOI_DA:
            return
        q = B if A is None else A
        for n in range(a, b + 1):
            P[n] = (*q, 6)
        return
    L = b - a + 1
    # CHUYỂN ĐỘNG NHANH (logo chạy đều 6px/khung + dội mép): nội suy thẳng lệch p50 9px ⇒ dùng hai tia theo vận tốc hai đầu
    vA = A[:2] - P[a - 2, :2] if a >= 2 and biet[a - 2] else None
    vB = P[b + 2, :2] - B[:2] if b + 2 < N and biet[b + 2] else None
    if vA is not None and vB is not None and min(np.hypot(*vA), np.hypot(*vB)) > VMAX:
        i_ = np.arange(1, L + 1)[:, None]
        RA, RB = A[:2] + vA * i_, B[:2] - vB * (L + 1 - i_)
        dg = np.hypot(*(RA - RB).T)
        sp = max(np.hypot(*vA), np.hypot(*vB))
        ss = A[2] + (B[2] - A[2]) * i_[:, 0] / (L + 1)
        XY = None
        if dg.max() <= 2 + 0.5 * sp:
            t = i_ / (L + 1)
            XY = RA * (1 - t) + RB * t
        elif dg.min() <= 2 + sp:
            c = int(np.argmin(dg))
            XY = np.vstack([RA[:c], RB[c:]])
        if XY is not None:
            for i, n in enumerate(range(a, b + 1)):
                P[n] = (XY[i, 0], XY[i, 1], ss[i], 4)
            return
    if np.hypot(*(B[:2] - A[:2])) <= VMAX * (L + 1) + 6:   # nội suy
        for i, n in enumerate(range(a, b + 1)):
            t = (i + 1) / (L + 1)
            P[n] = (*(A * (1 - t) + B * t), 4)
        return
    # hai giả thuyết: khung a..c−1 ở A, c..b ở B, c tối đa tổng điểm
    dA = [do_cuc_bo(khung(n), mau, A[0], A[1], A[2], 2) for n in range(a, b + 1)]
    dB = [do_cuc_bo(khung(n), mau, B[0], B[1], B[2], 2) for n in range(a, b + 1)]
    sA, sB = np.array([d[0] for d in dA]), np.array([d[0] for d in dB])
    c = int(np.argmax([sA[:k].sum() + sB[k:].sum() for k in range(L + 1)]))
    for i, n in enumerate(range(a, b + 1)):
        d, ben, kia = (dA[i], sA[i], sB[i]) if i < c else (dB[i], sB[i], sA[i])
        sat = i in (c - 1, c) and 0 < c < L   # sát thời điểm nhảy: chỉ đè (hết gỡ sai)
        if ben >= T2 and ben - kia >= BIEN and not sat:
            P[n] = (d[1], d[2], d[3], 5)
        else:
            P[n] = (*(A if i < c else B), 6)


def lien_mach(vt: np.ndarray, khung, mau, dong_ho: DongHo | None = None) -> np.ndarray:
    """Trả vt mới KHÔNG còn cờ 3 (mọi khung trống thành cờ 4/5/6)."""
    biet = np.round(vt[:, 3]) < 3
    P = vt.copy()
    if not biet.any():
        return P
    for a, b in doan_trong(~biet):
        if dong_ho:
            dong_ho.kiem("(liền mạch)")
        lap_doan(khung, mau, a, b, P, biet)
    for a, b in doan_trong(np.round(P[:, 3]) == 6):
        cong_don_doan(khung, mau, P, biet, a, b, dong_ho)
    return P
