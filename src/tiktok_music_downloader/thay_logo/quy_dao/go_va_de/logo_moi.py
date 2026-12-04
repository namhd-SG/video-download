"""Logo MỚI (LOGO_vuong.png: khỉ + ASTRONEX trên nền trắng bo góc, vùng ĐỤC = 0,811·cạnh, tâm vùng đục lệch LÊN 14/1080 cạnh), đè chỉ trên ROI.

LogoMoi(canh, duc).de(f, cx, cy, g, ti_le): TÂM VÙNG ĐỤC trùng (cx,cy) KHỔ CHUẨN 720×1280, xoay g, phóng ti_le; cạnh `canh` cũng theo khổ chuẩn
(khung khác ⇒ nhân (W/720)). duc=1 ⇒ che đục; duc<1 ⇒ logo mờ đè lên chỗ đã gỡ. canh_phu: cạnh cần để vùng đục phủ hết logo cũ.
"""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

from .khung import he_so, roi_quanh

TI_DUC = 0.811
LECH_TAM = 14 / 1080


def canh_phu(canh_cu, le=3):
    return int(np.ceil((canh_cu + 2 * le) / TI_DUC))


class LogoMoi:
    def __init__(self, canh, duc=0.3, duong=None):  # 0,3 = USER-CHỐT mọi logo
        if duong is None:
            from .nap import DUONG_LOGO_MOI  # nạp muộn: nap.py nhập module này
            duong = DUONG_LOGO_MOI
        L = cv2.imread(str(Path(duong)), cv2.IMREAD_UNCHANGED)
        if L is None or L.ndim != 3 or L.shape[2] != 4:
            raise FileNotFoundError(f"không đọc được logo mới RGBA: {duong}")
        self.L, self.canh, self.duc, self._ls_cache = L, canh, duc, {}

    def _ls(self, c: int):
        """LOGO_vuong thu về c×c (siêu mẫu ×4 rồi AREA như bản gốc), nhớ theo c."""
        if c not in self._ls_cache:
            x = cv2.resize(self.L, (c * 4, c * 4), interpolation=cv2.INTER_AREA)
            self._ls_cache[c] = cv2.resize(x, (c, c), interpolation=cv2.INTER_AREA).astype(np.float32)
        return self._ls_cache[c]

    def roi(self, h, w, cx, cy, ti_le=1.0):
        sx, sy, s = he_so(h, w)
        c = self.canh * s
        return roi_quanh(h, w, cx * sx, cy * sy, (c / math.sqrt(2) + LECH_TAM * c) * ti_le + 2)

    def de(self, f, cx, cy, g=0.0, ti_le=1.0):
        """Trả (khung đã đè uint8, alpha logo mới trong ROI [rh,rw] trước hệ số duc, ROI). Ngoài khung ⇒ (f nguyên, mảng rỗng, ROI rỗng)."""
        H, W = f.shape[:2]
        sx, sy, s = he_so(H, W)
        y0, y1, x0, x1 = roi = self.roi(H, W, cx, cy, ti_le)
        if y1 <= y0:
            return f, np.zeros((0, 0), np.float32), roi
        c = max(2, round(self.canh * s))
        Ls, DY, hc = self._ls(c), LECH_TAM * c, c / 2
        # tâm vùng đục nằm TRÊN tâm ảnh DY (đo: alpha>=250 bbox tâm y=526/1080); ts bù làm tròn c
        M = cv2.getRotationMatrix2D((hc, hc - DY), g, ti_le * self.canh * s / c)
        M[:, 2] += (cx * sx - x0 - hc, cy * sy - y0 - hc + DY)
        r = cv2.warpAffine(Ls, M, (x1 - x0, y1 - y0), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
        a = r[..., 3] / 255
        ad = a[..., None] * self.duc
        out = f.copy()
        out[y0:y1, x0:x1] = (r[..., :3] * ad + f[y0:y1, x0:x1].astype(np.float32) * (1 - ad)).clip(0, 255).astype(np.uint8)
        return out, a, roi
