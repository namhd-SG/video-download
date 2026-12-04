"""STUB (commit đỏ P0): luôn `render_qd` — để test cổng A4 đỏ trước khi viết luật thật."""
from __future__ import annotations

from typing import NamedTuple


class QuyetDinh(NamedTuple):
    quyet_dinh: str
    ly_do: str


BAT_CHO_PHEP: frozenset[str] = frozenset()
CAN_DU_LOGO_A4 = ("icon_bay", "icon_goc", "nhan_day")


def quyet_dinh_bat(qd_trang_thai, best, **kw) -> QuyetDinh:
    return QuyetDinh("render_qd", "stub")
