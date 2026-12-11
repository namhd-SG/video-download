"""icon_A4 thay ĐỦ 4 vùng: icon bay (elip_a4) + icon góc tĩnh + băng nhãn đáy tĩnh + chữ mờ bay (plan 261209-thay-logo-a4-du-3-vung).

Cách ly khỏi đường quỹ đạo chung: KHÔNG có trong `CAU_HINH` / `MUC_RENDER` (render_quy_dao + anh_thu vẫn từ chối A4); tài nguyên riêng
`tai_nguyen/quy_dao/a4/` (MANIFEST riêng). Bất biến: chỉ ra file khi CẢ 4 vùng qua kiểm trước + kiểm sau; còn lại ⇒ cho_nguoi.
"""
from .hang import CAC_VUNG
from .xu_ly_a4 import TEN_CO_A4, KetA4, bat_a4, la_nhanh_a4, xu_ly_a4

__all__ = ["CAC_VUNG", "TEN_CO_A4", "KetA4", "bat_a4", "la_nhanh_a4", "xu_ly_a4"]
