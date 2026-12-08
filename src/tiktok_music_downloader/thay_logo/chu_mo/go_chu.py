"""Gỡ chữ mờ di động bằng đảo trộn (a, aC) trong YCrCb (Y: a đầy đủ; Cr/Cb: a nhoè nửa phân giải, 4:2:0), Telea chỉ ở dải mép a<LOI,
GIỮ MÉP CẢNH (mép UI mạnh dưới logo lấy kết quả đảo trộn thô thay Telea/làm mịn) + đè logo chữ mới đục DUC tại tâm chữ cũ.
Port `go_chu_lib.Chu.dao/go2` + `Logo` của lab (MEP=150 mặc định; nhánh MEP_LO/MEP_NGOAI của lab mặc định tắt nên không port).
Mọi phép tính trên ROI cắt quanh chữ (kết quả = lab, nhanh hơn toàn khung)."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .mo_hinh import TAI_NGUYEN, Chu2

LOI, SY, SC, MEP = 0.3, 0.65, 2.5, 150.0   # dải Telea a<LOI; làm mịn sau đảo trộn: luma, sắc độ; ngưỡng gradient mép cảnh
DUC = 0.3                                  # độ đục logo mới
LOGO = TAI_NGUYEN / "logo_chu_tran.png"


def dao(f, a, b):
    """Đảo trộn: f = (1−a)·nền + b ⇒ nền. Trả (khung đã gỡ, a)."""
    ys, xs = np.where(a > 0.005)
    if len(ys) == 0:
        return f, a
    yy, xx = slice(max(0, ys.min() - 4), ys.max() + 5), slice(max(0, xs.min() - 4), xs.max() + 5)
    A, Bb = a[yy, xx], b[yy, xx]
    h, w = A.shape
    by, bg, br = Bb[..., 0], Bb[..., 1], Bb[..., 2]
    Yb = 0.299 * br + 0.587 * bg + 0.114 * by
    Crb, Cbb = (br - Yb) * 0.713 + 128 * A, (by - Yb) * 0.564 + 128 * A   # trộn tuyến tính nên cộng 128α
    Y = cv2.cvtColor(f[yy, xx], cv2.COLOR_BGR2YCrCb).astype(np.float32)

    def hb(im):
        return cv2.resize(cv2.resize(im, (max(1, w // 2), max(1, h // 2)), interpolation=cv2.INTER_AREA), (w, h), interpolation=cv2.INTER_LINEAR)

    Ac = hb(A)
    Y[..., 0] = (Y[..., 0] - Yb) / (1 - A)
    Y[..., 1] = (Y[..., 1] - hb(Crb)) / (1 - Ac)
    Y[..., 2] = (Y[..., 2] - hb(Cbb)) / (1 - Ac)
    Y0 = Y.copy()   # đảo trộn thô (chưa làm mịn) — dùng cho giữ mép cảnh
    m = np.clip((cv2.GaussianBlur(A, (0, 0), 1.0) - 0.08) / 0.25, 0, 1)   # chỉ làm mịn trong thân chữ, mép mềm
    Y[..., 0] = Y[..., 0] * (1 - m) + cv2.GaussianBlur(Y[..., 0], (0, 0), SY) * m
    for k in (1, 2):
        Y[..., k] = Y[..., k] * (1 - m) + cv2.GaussianBlur(Y[..., k], (0, 0), SC) * m
    rc = cv2.cvtColor(np.clip(Y, 0, 255).astype(np.uint8), cv2.COLOR_YCrCb2BGR)
    ngoai, loi = (A > 0.02).astype(np.uint8), (A >= LOI).astype(np.uint8)
    bien = cv2.dilate(ngoai, np.ones((3, 3))) & (1 - cv2.erode(loi, np.ones((3, 3))))
    rc = cv2.inpaint(rc, bien, 3, cv2.INPAINT_TELEA)
    g = cv2.GaussianBlur(np.clip(Y0[..., 0], 0, 255), (0, 0), 1.0)
    gm = np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1))
    E = ((gm > MEP) & (cv2.dilate(ngoai, np.ones((5, 5))) > 0)).astype(np.uint8)
    if E.any():
        E = cv2.GaussianBlur(cv2.dilate(E, np.ones((3, 3))).astype(np.float32), (0, 0), 0.8)[..., None]
        raw = cv2.cvtColor(np.clip(Y0, 0, 255).astype(np.uint8), cv2.COLOR_YCrCb2BGR).astype(np.float32)
        rc = (rc.astype(np.float32) * (1 - E) + raw * E).astype(np.uint8)
    r = f.copy()
    r[yy, xx] = rc
    return r, a


def go2(ch: Chu2, f, cx, cy, sc, k=1.0):
    """k = hệ số hiện diện khung này (logo mờ/đậm dần): đảo trộn với k·a, k·aC."""
    a, b = ch.alpha_beta(f.shape, cx, cy, sc, k)
    return dao(f, a, b)


class Logo:
    """Logo chữ mới (PNG đục), co theo bề rộng `rong`; `phu` đè đục DUC tâm (cx, cy) — chỉ dựng ROI quanh logo."""

    def __init__(self, rong: int, duc: float = DUC, duong: Path = LOGO):
        L = cv2.imread(str(duong), cv2.IMREAD_UNCHANGED)
        if L is None or L.ndim != 3 or L.shape[2] != 4:
            raise ValueError(f"logo chữ mới hỏng/thiếu kênh alpha: {duong}")
        self.rong, self.h = rong, max(1, round(L.shape[0] * rong / L.shape[1]))
        L = cv2.resize(L, (rong, self.h), interpolation=cv2.INTER_AREA)
        self.A = L[:, :, 3].astype(np.float32) / 255 * duc
        self.C = L[:, :, :3].astype(np.float32)

    def phu(self, f, cx, cy):
        H, W = f.shape[:2]
        x0, y0 = int(np.floor(cx - self.rong / 2)) - 2, int(np.floor(cy - self.h / 2)) - 2
        rw, rh = self.rong + 5, self.h + 5
        M = np.float32([[1, 0, cx - self.rong / 2 - x0], [0, 1, cy - self.h / 2 - y0]])
        a = cv2.warpAffine(self.A, M, (rw, rh))[..., None]
        c = cv2.warpAffine(self.C, M, (rw, rh))
        xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0 + rw, W), min(y0 + rh, H)
        if xb <= xa or yb <= ya:
            return f
        sa, sc_ = a[ya - y0:yb - y0, xa - x0:xb - x0], c[ya - y0:yb - y0, xa - x0:xb - x0]
        o = f.copy()
        o[ya:yb, xa:xb] = (f[ya:yb, xa:xb].astype(np.float32) * (1 - sa) + sc_ * sa).clip(0, 255).astype(np.uint8)
        return o
