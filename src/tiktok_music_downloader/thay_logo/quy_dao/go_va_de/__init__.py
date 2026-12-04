"""Gỡ logo cũ (đảo trộn) + đè logo mới, CHỈ trên ROI có đệm quanh tư thế (P1 plan R2; chưa nối vào xu_ly_video).

Mọi API nhận toạ độ/tư thế theo KHỔ CHUẨN 720×1280 (cùng bảng quỹ đạo) và tự quy đổi theo (W/720, H/1280) của khung đưa vào;
đầu ra là khung mới + (mảng alpha/mặt nạ trong ROI) + ROI `(y0, y1, x0, x1)`. 0 px ngoài ROI bị đổi.
Port + viết lại từ thay-logo-ref-261130/loi/{ban_do_logo_cu,logo_moi,can_va_cong}.py (bản gốc warp/inpaint/blur toàn khung, cứng 720×1280).
"""
from .ban_do import BanDo
from .can_tu_the import can_tu_the, mat_na_loi, mat_na_vuong, mau_can
from .logo_moi import LogoMoi, canh_phu
from .nap import MUC_RENDER, k_ho1_tai, nap_ban_do, nap_logo_moi

__all__ = ["BanDo", "LogoMoi", "MUC_RENDER", "can_tu_the", "canh_phu", "k_ho1_tai", "mat_na_loi", "mat_na_vuong", "mau_can", "nap_ban_do", "nap_logo_moi"]
