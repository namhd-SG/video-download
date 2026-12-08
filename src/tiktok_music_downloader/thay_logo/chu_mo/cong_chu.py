"""Cổng sau dò vết (trước render) của nhánh `bat`: số đo ghi nhật ký + lý do RƠI v2.

Rơi v2 CHỈ khi: không có khung gỡ nào, hoặc logo mới còn bật/tắt (chập chờn). Còn lại (chỉ-đè >10%, đổi cỡ trong đoạn) vẫn giao,
chỉ ghi cột (user 08/12: "che gì cũng được, quan trọng là che được"). Bỏ so lệch/giữ vân với nền (đo dev của lab)."""
from __future__ import annotations

import numpy as np

from .khoa_co import doi_co_trong_doan
from .uoc_k import la_go

CHI_DE_TOI_DA = 0.10   # ngưỡng ghi cảnh báo (không chặn)


def loai_co_ngoai_ti_le(vt: np.ndarray, le: float = 0.03) -> tuple[np.ndarray, int]:
    """Khung cờ 2 (bám lấp) có tỉ lệ ngoài [min,max] tỉ lệ khung đã chắc (cờ <2) ± `le` ⇒ coi như chưa biết (khoá nhầm lớp phủ tĩnh).
    Trả (vt mới, số khung loại). Không có khung chắc ⇒ giữ nguyên."""
    f = np.round(vt[:, 3])
    ch = vt[f < 2, 2]
    if not len(ch):
        return vt, 0
    xau = (f == 2) & ((vt[:, 2] < ch.min() - le) | (vt[:, 2] > ch.max() + le))
    ra = vt.copy()
    ra[xau, 3] = 3
    return ra, int(xau.sum())


def so_bat_tat(fo: np.ndarray) -> int:
    """Số lần logo mới bật/tắt GIỮA nội dung: bỏ cờ 3 ở đầu/cuối video (khung ngoài nội dung không phải chập chờn)."""
    co = np.where(fo != 3)[0]
    return int((np.diff((fo[co[0]:co[-1] + 1] != 3).astype(int)) != 0).sum()) if len(co) else 0


def do_cong(vt: np.ndarray) -> dict:
    fo = np.round(vt[:, 3])
    return dict(bat_tat=so_bat_tat(fo), khong_logo=int((fo == 3).sum()),
                chi_de_ty_le=round(float((fo == 6).mean()), 4), doi_co_trong_doan=doi_co_trong_doan(vt),
                khung_go=int(sum(la_go(c) for c in fo)))


def ly_do_roi_v2(c: dict) -> str | None:
    if c["khung_go"] == 0:
        return "khong_co_khung_go"
    if c["bat_tat"] > 0:
        return f"logo_moi_bat_tat_{c['bat_tat']}"
    return None
