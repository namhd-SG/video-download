"""Căn tư thế icon bay A4 từng khung — DÙNG CHUNG cho render (chỗ gỡ) và kiểm trước/sau (chỗ chồng ảnh).

Đo 11/12 (155/157/158): icon thật lệch tư thế mô hình tới ~7 px (158 hai mốt dy ±4). Kiểm chồng ở tư thế MÔ HÌNH trong khi render gỡ ở tư thế
ĐÃ CĂN ⇒ chồng-trước nhoè (158 |NCC| 0,18) và chồng-sau lẫn chỗ gỡ lệch ⇒ con_lai vô nghĩa. Cả ba bước phải gọi cùng hàm này.
"""
from __future__ import annotations

import numpy as np

from ..go_va_de.can_tu_the import can_tu_the, xam
from . import hang as H

DGS0 = np.zeros(1)   # A4 không xoay


def can_bay(tn, f: np.ndarray, cx: float, cy: float) -> tuple[float, float]:
    """Tâm icon bay đã căn trên khung `f` (BGR, cỡ bất kỳ; cx, cy toạ độ chuẩn 720×1280). Căn hỏng / dịch > dich_max ⇒ giữ tư thế mô hình."""
    c = H.CAN_BAY
    cn = can_tu_the(xam(f), tn.mau_bay, tn.mn_bay, cx, cy, 0.0, R=c["R"], dgs=DGS0, canh_mep=c["canh_mep"], diem_min=c["diem_min"])
    if cn and np.hypot(cn[0] - cx, cn[1] - cy) <= c["dich_max"]:
        return float(cn[0]), float(cn[1])
    return cx, cy
