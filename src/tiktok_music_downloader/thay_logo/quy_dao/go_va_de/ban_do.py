"""Bản đồ logo CŨ bán trong suốt + GỠ bằng đảo trộn, chỉ trên ROI (port viết lại từ loi/ban_do_logo_cu.py).

Mô hình: J = aC + (1−a)·I (J khung có logo, I nền, a độ đục, C màu logo). Đảo trong YCrCb: Y dùng a đầy đủ, Cr/Cb dùng a nhoè nửa phân giải
(video 4:2:0), rồi vá Telea dải mép a thấp. Khác bản gốc: warp/đảo/vá chỉ ROI quanh hộp xoay của logo (+ đệm), quy đổi cỡ theo (W/720, H/1280).
Không ước bản đồ ở đây (uoc_ban_do là script học offline).
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .khung import he_so, nua_canh_xoay, roi_quanh

DEM = 16  # đệm ROI (px chuẩn) quanh hộp xoay: ≥ pad cắt 4 + bán kính inpaint + lan toả làm mịn/giữ vân


def _le(s: float) -> int:
    """Cỡ nhân 3×3 (kernel nở/co) theo tỉ lệ, lẻ, tối thiểu 3."""
    return max(3, 2 * round(s) + 1)


class BanDo:
    def __init__(self, a, aC, a_hang_loi=None, loi=0.6, max_a=0.95):
        """a [S,S] hoặc [S,S,3] (3 kênh ⇒ TB), aC [S,S,3] trong toạ độ logo. a_hang_loi: a>ngưỡng gán = trung vị (logo độ đục đều, bớt nhiễu ước).
        loi: tỉ lệ a/max dưới đó coi là mép ⇒ vá Telea."""
        ae = np.float32(a.mean(2) if a.ndim == 3 else a)
        self.S = ae.shape[0]
        self.h = self.S / 2
        self.aC = np.asarray(aC, np.float32)
        if a_hang_loi is not None:
            self.AM = float(np.median(ae[ae > a_hang_loi]))
            a0 = np.where(ae > a_hang_loi, self.AM, ae)
        else:
            a0, self.AM = ae, float(ae.max())
        self.a0 = np.float32(np.clip(a0, 0, max_a))
        self.loi = loi
        C0 = np.where(ae[..., None] > 0.05, self.aC / np.maximum(ae[..., None], 1e-3), 0).clip(0, 255).astype(np.uint8)
        self.Cy0 = cv2.cvtColor(C0, cv2.COLOR_BGR2YCrCb).astype(np.float32)

    def _dat(self, img, fx, fy, g, s, sz):
        """Ảnh toạ độ logo ⇒ ô `sz`=(w,h), tâm logo tại (fx,fy) TRONG ô, xoay g, phóng s."""
        M = cv2.getRotationMatrix2D((self.h, self.h), g, s)
        M[:, 2] += (fx - self.h, fy - self.h)
        return cv2.warpAffine(img, M, sz, flags=cv2.INTER_LINEAR)

    def roi(self, h, w, cx, cy, g=0.0):
        """ROI (y0,y1,x0,x1) của logo đặt tại (cx,cy) KHỔ CHUẨN, xoay g, trên khung h×w."""
        sx, sy, s = he_so(h, w)
        return roi_quanh(h, w, cx * sx, cy * sy, nua_canh_xoay(self.S * s, g) + math.ceil(DEM * s))

    def go(self, f, cx, cy, g=0.0, k=1.0, sm=0.0):
        """Gỡ logo cũ khỏi khung f (BGR uint8). (cx,cy,g): tư thế khổ chuẩn. k: hệ số mờ dần/hiện dần (a thật = k·a bản đồ).
        sm>0: làm mịn nhẹ chỉ trong lõi vùng gỡ (nhiễu bị đảo trộn khuếch đại ~1,8×; SM của B3).
        Trả (khung mới, a trong ROI [rh,rw] đã nhân k, ROI). Logo ngoài khung/không có điểm a ⇒ (f nguyên, mảng rỗng, ROI rỗng). 0 px ngoài ROI đổi."""
        H, W = f.shape[:2]
        sx, sy, s = he_so(H, W)
        y0, y1, x0, x1 = roi = self.roi(H, W, cx, cy, g)
        if y1 <= y0:
            return f, np.zeros((0, 0), np.float32), roi
        sz, fx, fy = (x1 - x0, y1 - y0), cx * sx - x0, cy * sy - y0
        a = self._dat(self.a0, fx, fy, g, s, sz) * k
        ys, xs = np.where(a > 0.005)
        if len(ys) == 0:
            return f, a, roi
        C = self._dat(self.Cy0, fx, fy, g, s, sz)
        p = max(4, math.ceil(4 * s))
        yy = slice(max(0, ys.min() - p), ys.max() + p + 1)
        xx = slice(max(0, xs.min() - p), xs.max() + p + 1)
        R = f[y0:y1, x0:x1].copy()
        Y = cv2.cvtColor(R[yy, xx], cv2.COLOR_BGR2YCrCb).astype(np.float32)
        A, Cc = a[yy, xx], C[yy, xx]
        hh, ww = A.shape
        hb = lambda im: cv2.resize(cv2.resize(im, (max(1, ww // 2), max(1, hh // 2)), interpolation=cv2.INTER_AREA), (ww, hh), interpolation=cv2.INTER_LINEAR)
        Ac = hb(A)
        Y[..., 0] = (Y[..., 0] - A * Cc[..., 0]) / (1 - A)
        for kc in (1, 2):
            Y[..., kc] = (Y[..., kc] - hb(A * Cc[..., kc])) / (1 - Ac)
        R[yy, xx] = cv2.cvtColor(np.clip(Y, 0, 255).astype(np.uint8), cv2.COLOR_YCrCb2BGR)
        ngoai = (a > 0.02 * k).astype(np.uint8)
        loi = (a >= self.loi * self.AM * k).astype(np.uint8)
        ke = np.ones((_le(s),) * 2)
        bien = cv2.dilate(ngoai, ke) & (1 - cv2.erode(loi, ke))
        R = cv2.inpaint(R, bien, max(3, round(3 * s)), cv2.INPAINT_TELEA)
        if sm > 0:
            w_ = cv2.GaussianBlur(np.clip(a / max(k, 0.02) / self.AM, 0, 1), (0, 0), 2.0 * s)[..., None]
            R = (cv2.GaussianBlur(R, (0, 0), sm * s) * w_ + R * (1 - w_)).clip(0, 255).astype(np.uint8)
        r = f.copy()
        r[y0:y1, x0:x1] = R
        return r, a, roi
