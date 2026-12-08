"""Mô hình chữ Learna DÙNG CHUNG (`tai_nguyen/chu/learna_go.npz`) — thay `chu_sr2_V.npz` học riêng từng video của lab.

Trường chính tắc siêu phân giải S× (a, aC) với aC = C·a (C = 230 xám, kiểm: `chu_sr2_B4_C230v5` có aC = 230·a CHÍNH XÁC).
Hai kênh alpha: `go` (mẫu RENDER: a_max 0,70, C=230) và `do` (mẫu DÒ: a_max 0,60 — mẫu dò khác mẫu render, như B4 v7–v10 của lab).
`Chu2.hop2(cx, cy, sc)`: dựng (ix, iy, α, β) dưới điểm ảnh, (cx, cy) = tâm canvas chính tắc trong khung, sc = tỉ lệ."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

TAI_NGUYEN = Path(__file__).resolve().parent.parent / "tai_nguyen" / "chu"
C_GO = 230.0
CAC_KENH = ("go", "do")


class Chu2:
    """Trường chính tắc có tỉ lệ; (cx, cy) = tâm canvas, `self.cx/cy` = lệch tâm chữ so với tâm canvas (px chính tắc)."""

    def __init__(self, kenh: str = "go"):
        if kenh not in CAC_KENH:
            raise ValueError(f"kênh mô hình lạ: {kenh!r}")
        with np.load(TAI_NGUYEN / "learna_go.npz") as z:
            a = z["a_" + kenh].astype(np.float32)
            self.S, self.P, self.W, self.H = int(z["S"]), int(z["P"]), int(z["W"]), int(z["H"])
            self.CW, self.CH, c = int(z["CWf"]), int(z["CHf"]), float(z["C_go"])
        self.C = c if kenh == "go" else 255.0   # C của kênh dò chỉ là chiều nền (không dùng làm màu gỡ)
        self.F = np.dstack([a, a * self.C, a * self.C, a * self.C]).astype(np.float32)
        ys, xs = np.where(a > 0.1)
        S = self.S
        self.rong = (xs.max() + 1 - xs.min()) / S
        self.cao = (ys.max() + 1 - ys.min()) / S
        self.cx = ((xs.min() + xs.max() + 1) / 2) / S - self.CW / 2
        self.cy = ((ys.min() + ys.max() + 1) / 2) / S - self.CH / 2
        self.a_max = float(a.max())

    def hop2(self, cx, cy, sc):
        S = self.S
        ix, iy = int(np.floor(cx - self.CW / 2)), int(np.floor(cy - self.CH / 2))
        M = np.float32([[sc, 0, -S * (ix - cx) - sc * S * self.CW / 2], [0, sc, -S * (iy - cy) - sc * S * self.CH / 2]])
        o = cv2.warpAffine(self.F, M, (self.CW * S, self.CH * S), flags=cv2.INTER_LINEAR)
        o = cv2.resize(o, (self.CW, self.CH), interpolation=cv2.INTER_AREA)
        return ix, iy, np.clip(o[..., 0], 0, 0.95), o[..., 1:]

    @staticmethod
    def dat(dst, src, ix, iy):
        """Dán `src` vào `dst` tại (ix, iy), cắt phần ra ngoài khung."""
        H, W = dst.shape[:2]
        y0, x0 = max(iy, 0), max(ix, 0)
        y1, x1 = min(iy + src.shape[0], H), min(ix + src.shape[1], W)
        if y1 > y0 and x1 > x0:
            dst[y0:y1, x0:x1] = src[y0 - iy:y1 - iy, x0 - ix:x1 - ix]

    def alpha_beta(self, shape, cx, cy, sc, k=1.0):
        """(a, b) toàn khung nhân hệ số hiện diện k: a (H,W), b (H,W,3)."""
        ix, iy, al, be = self.hop2(cx, cy, sc)
        a = np.zeros(shape[:2], np.float32)
        self.dat(a, np.clip(al * k, 0, 0.95), ix, iy)
        b = np.zeros((*shape[:2], 3), np.float32)
        self.dat(b, be * k, ix, iy)
        return a, b


@lru_cache(maxsize=None)
def nap(kenh: str = "go") -> Chu2:
    """Mô hình dùng chung, nạp một lần (chỉ đọc ⇒ an toàn dùng lại giữa các video)."""
    return Chu2(kenh)


class MauChu:
    """Bộ nhớ mẫu hp(alpha) theo cỡ: (TF, ox, oy) — (ox, oy) = tâm canvas so với góc trái-trên mẫu."""

    def __init__(self, ch: Chu2):
        self.ch, self.M = ch, {}

    def __call__(self, sc):
        sc = round(float(sc), 2)
        if sc not in self.M:
            ix, iy, al, _ = self.ch.hop2(400.0, 400.0, sc)
            ys, xs = np.where(al > 0.02)
            y0, y1, x0, x1 = ys.min() - 2, ys.max() + 3, xs.min() - 2, xs.max() + 3
            a = al[y0:y1, x0:x1].astype(np.float32)
            self.M[sc] = (a - cv2.GaussianBlur(a, (0, 0), 1.5), 400.0 - ix - x0, 400.0 - iy - y0)
        return self.M[sc]
