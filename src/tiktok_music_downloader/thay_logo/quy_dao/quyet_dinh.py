"""Quyết định nhánh `bat` (R2 P0): sau khi bộ NHẬN chạy, chọn `render_qd` | `v2` | `cho_nguoi` kèm lý do. Hàm THUẦN, không I/O.

Thứ tự cổng:
 1. A4 — nhận ra icon_A4/elip_a4 (đã qua nhận: `khop` hoặc `ngoai_allowlist`) mà chưa thay đủ `CAN_DU_LOGO_A4` ⇒ `cho_nguoi`
    (v2 chỉ che icon bay ⇒ video nửa thay). Chạy TRƯỚC mọi cổng khác. `khong_khop`/`loi`/ngoài phạm vi KHÔNG chạm cổng này
    (`best` vẫn có khi z thấp ⇒ nếu xét thì dương giả).
 2. luật khớp: `khop`, không vết cũ/box tay/miền tay, logo ∈ BAT_CHO_PHEP ⇒ sai thì v2.
 3. ngân sách: `con_lai ≥ max(60, 2·giay_video)` ⇒ sai thì v2.
 4. có render quỹ đạo (P0 chưa có ⇒ v2) và không ngoại lệ (ngoại lệ ⇒ v2).
Mọi đường rơi v2 ở trên, riêng với A4 ⇒ `cho_nguoi` (A4 không bao giờ rơi v2).
"""
from __future__ import annotations

from typing import NamedTuple

from .kho_muc import kho

# Logo bật render quỹ đạo (khoá theo `logo`). P0 chưa có render nên chưa dùng thật; icon_A4 KHÔNG BAO GIỜ ở đây (ĐK ĐP-40).
BAT_CHO_PHEP: frozenset[str] = frozenset({"ho1", "icon_A3", "icon_A67", "icon_xanh_la", "icon_lynix", "icon_p_tim", *(m.ten for m in kho() if m.bat_cho_phep)})
# A4 phải thay đủ 3 vùng mới coi là xong; cổng kiểm `da_thay ⊇ CAN_DU_LOGO_A4`, độc lập allowlist nhận.
CAN_DU_LOGO_A4: tuple[str, ...] = ("icon_bay", "icon_goc", "nhan_day")
TRANG_THAI_DA_NHAN = frozenset({"khop", "ngoai_allowlist"})
NGAN_SACH_SAN_GIAY, NGAN_SACH_HE_SO = 60.0, 2.0


class QuyetDinh(NamedTuple):
    quyet_dinh: str  # render_qd | v2 | cho_nguoi
    ly_do: str


def _la_a4(best: dict | None) -> bool:
    return bool(best) and (best.get("logo") == "icon_A4" or best.get("quy_dao") == "elip_a4")


def quyet_dinh_bat(qd_trang_thai: str | None, best: dict | None, *, con_lai_giay: float, giay_video: float,
                   vet_cu: bool = False, box_tay: bool = False, mien_tay: bool = False, da_thay=(),
                   co_render_qd: bool = False, ngoai_le: bool = False) -> QuyetDinh:
    a4 = qd_trang_thai in TRANG_THAI_DA_NHAN and _la_a4(best)
    if a4 and not set(CAN_DU_LOGO_A4) <= set(da_thay):
        return QuyetDinh("cho_nguoi", "a4_chua_du_logo")

    def roi(ly_do: str) -> QuyetDinh:  # A4 không bao giờ rơi v2
        return QuyetDinh("cho_nguoi" if a4 else "v2", ly_do)

    if qd_trang_thai != "khop":
        return roi(str(qd_trang_thai or "khong_khop"))
    if vet_cu:
        return roi("vet_cu")
    if box_tay:
        return roi("box_tay")
    if mien_tay:
        return roi("mien_tay")
    if a4 or not best or best.get("logo") not in BAT_CHO_PHEP:
        return roi("ngoai_bat_cho_phep")
    if con_lai_giay < max(NGAN_SACH_SAN_GIAY, NGAN_SACH_HE_SO * giay_video):
        return roi("qua_ngan_sach")
    if ngoai_le:
        return roi("loi")
    if not co_render_qd:
        return roi("chua_co_render_qd")
    return QuyetDinh("render_qd", "khop")
