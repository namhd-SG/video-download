"""Chắn mép xuyên vùng chữ: sau gỡ (đảo trộn+Telea), giữ lại điểm ảnh GỐC trên các mép mạnh của khung mà chạy XUYÊN ra ngoài vùng chữ
(viền điện thoại, mép nút, phụ đề) — Telea vá qua những mép này gây đốm/nhoè. Mép của chính chữ logo nằm gọn trong vùng a>0.02 (nới 3px)
nên không bị chắn. Port `chan_mep.py` lab."""
from __future__ import annotations

import cv2
import numpy as np


def chan_mep(f, r, a, T=250.0, NGOAI=30):
    vung = cv2.dilate((a > 0.02).astype(np.uint8), np.ones((7, 7)))
    if not vung.any():
        return r
    ys, xs = np.where(vung)
    y0, y1, x0, x1 = max(0, ys.min() - 20), ys.max() + 21, max(0, xs.min() - 20), xs.max() + 21
    fc = f[y0:y1, x0:x1]
    g = cv2.cvtColor(cv2.GaussianBlur(fc, (0, 0), 1.0), cv2.COLOR_BGR2GRAY).astype(np.float32)
    gm = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    n, lab, _, _ = cv2.connectedComponentsWithStats((gm > T).astype(np.uint8), connectivity=8)
    vc = vung[y0:y1, x0:x1]
    giu = np.zeros(n, bool)
    for i in range(1, n):
        m = lab == i
        if (m & (vc == 1)).any() and (m & (vc == 0)).sum() >= NGOAI:   # mép đi qua vùng chữ VÀ có phần ngoài
            giu[i] = True
    E = giu[lab].astype(np.uint8) & vc
    if not E.any():
        return r
    E = cv2.GaussianBlur(cv2.dilate(E, np.ones((5, 5))).astype(np.float32), (0, 0), 1.2)[..., None]
    o = r.copy()
    o[y0:y1, x0:x1] = (r[y0:y1, x0:x1].astype(np.float32) * (1 - E) + fc.astype(np.float32) * E).astype(np.uint8)
    return o
