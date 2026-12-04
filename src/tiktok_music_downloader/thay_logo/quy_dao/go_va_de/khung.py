"""Quy đổi khổ chuẩn 720×1280 ⇒ khung thật + cắt ROI (dùng chung gỡ / đè / căn)."""
from __future__ import annotations

import math

KHO_CHUAN = (720, 1280)  # (rộng, cao)


def he_so(h: int, w: int) -> tuple[float, float, float]:
    """(sx, sy, s): sx=W/720, sy=H/1280, s = cỡ dài (TB) cho kích thước/bán kính/độ mờ."""
    sx, sy = w / KHO_CHUAN[0], h / KHO_CHUAN[1]
    return sx, sy, (sx + sy) / 2


def nua_canh_xoay(canh: float, g: float) -> float:
    """Nửa cạnh hộp bao của hình vuông cạnh `canh` xoay g độ."""
    r = math.radians(g)
    return canh / 2 * (abs(math.cos(r)) + abs(math.sin(r)))


def roi_quanh(h: int, w: int, fx: float, fy: float, nua: float) -> tuple[int, int, int, int]:
    """ROI (y0, y1, x0, x1) = hộp tâm (fx,fy) nửa cạnh `nua`, cắt vào khung. Rỗng (y1<=y0 hoặc x1<=x0) nếu ngoài khung."""
    if not all(math.isfinite(v) for v in (fx, fy, nua)):
        return 0, 0, 0, 0
    x0, x1 = max(0, math.floor(fx - nua)), min(w, math.ceil(fx + nua) + 1)
    y0, y1 = max(0, math.floor(fy - nua)), min(h, math.ceil(fy + nua) + 1)
    return (y0, y1, x0, x1) if (y1 > y0 and x1 > x0) else (0, 0, 0, 0)
