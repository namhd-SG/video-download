"""CỘNG DỒN CÓ BÙ VẬN TỐC — định vị logo chữ mờ khi từng khung quá yếu (port `loi/cong_don_van_toc.py` lab).

Ca gốc (B4 1059–1105): logo trôi chậm trên thẻ UI trắng ⇒ biên độ ~4 mức sáng, mép chữ UI cuộn qua mạnh hơn nhiều ⇒ điểm từng khung ~0,05–0,2.
Ý: logo đi ĐỀU, UI cuộn NHANH ⇒ cộng hp các khung dọc một quỹ đạo vận tốc đều thì logo cộng hưởng, UI triệt tiêu.
Ngưỡng TỰ HIỆU CHỈNH theo chính đoạn: điểm quỹ đạo từ mốc thật phải vượt điểm cao nhất của K mốc giả ngẫu nhiên + BIEN."""
from __future__ import annotations

import cv2
import numpy as np

LUOI_V = np.arange(-3, 3.01, 0.125)


def _diem_co_dinh(Hs, mau, p0, s, v, j0):
    """Điểm cộng dồn dọc quỹ đạo CỐ ĐỊNH p0 + v·j, chỉ khung j ≥ j0."""
    TF, ox, oy = mau(s)
    th, tw = TF.shape
    acc = None
    for j, H in enumerate(Hs, 1):
        if j < j0:
            continue
        x0, y0 = p0[0] + v[0] * j - ox, p0[1] + v[1] * j - oy
        if x0 < 2 or y0 < 2 or x0 + tw + 2 > H.shape[1] or y0 + th + 2 > H.shape[0]:
            return -1.0
        c = cv2.getRectSubPix(H, (tw, th), (x0 + tw / 2 - 0.5, y0 + th / 2 - 0.5))
        acc = c if acc is None else acc + c
    return float(cv2.matchTemplate(acc.astype(np.float32), TF, cv2.TM_CCOEFF_NORMED)[0, 0])


def diem_quy_dao(Hs, mau, p0, s, V=LUOI_V, TOP=6, MIN=0.05, R=0.25):
    """Điểm = NCC(mẫu, tổng hp cắt dọc p0 + v·j). THÔ→MỊN: lấy TOP ô thô, tinh chỉnh ±R bước MIN."""
    tho = sorted(((_diem_co_dinh(Hs, mau, p0, s, (vx, vy), 1), float(vx), float(vy)) for vx in V for vy in V), reverse=True)
    best = (tho[0][0], (tho[0][1], tho[0][2]))
    F = np.arange(-R, R + 1e-6, MIN)
    for d0, vx0, vy0 in tho[:TOP]:
        if d0 < -0.5:
            break
        for dx in F:
            for dy in F:
                r = _diem_co_dinh(Hs, mau, p0, s, (vx0 + dx, vy0 + dy), 1)
                if r > best[0]:
                    best = (r, (round(vx0 + dx, 3), round(vy0 + dy, 3)))
    return best


def _diem_nhieu_co(Hs, mau, p0, s, CO):
    """Dò cả cỡ s+δ (δ ∈ CO): cỡ mốc từ bộ bám có thể lệch 4%. Trả (điểm, (vx, vy), cỡ)."""
    best = (-1.0, (0.0, 0.0), s)
    for d in CO:
        s2 = round(s + d, 2)
        r, v = diem_quy_dao(Hs, mau, p0, s2)
        if r > best[0]:
            best = (r, v, s2)
    return best


def dinh_vi_doan(Hs, mau, p0, s, K=12, BIEN=0.05, seed=0, CO=(-0.04, 0.0, 0.04)):
    """Nhận quỹ đạo từ mốc p0 khi CẢ HAI: (1) điểm cả đoạn ≥ max K mốc giả (lệch ≥60px) + BIEN; (2) NỬA SAU quỹ đạo ≥ max điểm nửa sau
    của mốc giả + BIEN (khung sát mốc có logo thật nên quỹ đạo SAI qua mốc vẫn ăn điểm phần đầu).
    Trả (nhận, vx, vy, điểm, giả_max, điểm_nửa_sau, giả_nửa_sau, cỡ)."""
    d, v, sc = _diem_nhieu_co(Hs, mau, p0, s, CO)
    h = len(Hs) // 2
    d2 = _diem_co_dinh(Hs, mau, p0, sc, v, h + 1)
    rng = np.random.default_rng(seed)
    gia, gia2, H0, tries = [], [], Hs[0], 0
    while len(gia) < K and tries < 10 * K:
        tries += 1
        q = (rng.uniform(80, H0.shape[1] - 80), rng.uniform(80, H0.shape[0] - 80))
        if np.hypot(q[0] - p0[0], q[1] - p0[1]) < 60:
            continue
        g = _diem_nhieu_co(Hs, mau, q, s, CO)[0]
        g2 = _diem_nhieu_co(Hs[h:], mau, q, s, CO)[0]
        if g > -1:
            gia.append(g)
            gia2.append(g2)
    gm = max(gia) if gia else 1.0
    gm2 = max(gia2) if gia2 else 1.0
    return (d >= gm + BIEN and d2 >= gm2 + BIEN), v[0], v[1], d, gm, d2, gm2, sc
