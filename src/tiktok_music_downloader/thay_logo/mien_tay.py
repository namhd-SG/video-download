"""Luật "miễn tay" (plan khoanh-chay-lai v5 §3.2): người khoanh ≥2 khung của CÙNG một logo ⇒ máy được tự render vết dù cụm nhỏ hơn
CUM_LON, nhưng chỉ khi chỗ khoanh tự nhất quán với nhau. Chỉ pha làm-lại (`xu_ly_video(..., mien_tay=True)`) gọi tới đây; đường prod
mặc định (`mien_tay=False`) không đổi.

Ba phép thử, đều thuần (không ghi gì):
- `la_cum_mien_tay`: cụm có ≥2 box `tay` ở các khung cách nhau ≥ 1,0 s.
- `khop_cheo_bo_mot`: với MỖI box i, mẫu dựng từ các box ≠ i phải bắt được chính hình ở box i (NCC ≥ HI_TRAN). Hai cảnh không liên
  quan (A⊥B) có NCC ≈ 0 ⇒ chặn người khoanh nhầm; khác với trung bình 2 crop `(A+B)/2` vốn khớp cả hai cảnh ở 1/√2 ≈ 0,71.
- `vet_phu_moi_box`: vết render phải có khung `detected` (không `quy_dao`, không `filled`) trùng chỗ khoanh qua `phu_vung_khoanh`.
`phu_vung_khoanh` cũng là tiêu chí kiểm phủ kết quả ở worker (§3.6) — MỘT công thức cho cả hai chỗ.
"""
from __future__ import annotations

import cv2
import numpy as np

from .box_moi import BoxMoi
from .cong import _trung_box
from .mau import BAN_KINH_CAN, _hp, cat_roi_tam, dung_mau_tay
from .nguon_khung import NguonKhung
from .theo_vet import HI_TRAN

GIAY_GIUA_HAI_KHUNG = 1.0  # hai chỗ khoanh của một logo phải cách nhau ≥ 1 s (người khoanh 2 lần ở 2 cảnh)
PHU_TOI_THIEU = 0.5        # hộp vết phải phủ ≥ 50% vùng người khoanh
PHINH_TOI_DA = 2.5         # hộp vết không được to hơn 2,5× vùng khoanh (chống hộp phình nuốt nội dung xung quanh)


def khung_toi_thieu(fps: float | None) -> int:
    return round(GIAY_GIUA_HAI_KHUNG * (fps or 30.0))


def la_cum_mien_tay(cum: list[BoxMoi], fps: float | None) -> bool:
    """≥2 box tay mà khung xa nhất cách khung gần nhất ≥ 1 s (tồn tại một cặp cách ≥1 s ⟺ max−min ≥ 1 s)."""
    tay = [b.khung for b in cum if b.nguon == "tay"]
    return len(tay) >= 2 and max(tay) - min(tay) >= khung_toi_thieu(fps)


def phu_vung_khoanh(t: dict, b: BoxMoi) -> bool:
    """Hộp vết `t` (x,y,w,h) phủ đúng vùng khoanh `b`: phủ ≥50% vùng khoanh, không phình >2,5×, tâm lệch ≤ 0,5 cạnh dài (như
    `cong._trung_box` ⇒ qua đây thì `cong_khop` và `duong_ong._box_duoc_phu` cũng qua — vòng hai không chạy với cụm miễn tay)."""
    dt_b = b.w * b.h
    if dt_b <= 0 or t["w"] * t["h"] > PHINH_TOI_DA * dt_b:
        return False
    iw = min(t["x"] + t["w"], b.x + b.w) - max(t["x"], b.x)
    ih = min(t["y"] + t["h"], b.y + b.h) - max(t["y"], b.y)
    return iw > 0 and ih > 0 and iw * ih / dt_b >= PHU_TOI_THIEU and _trung_box(t, b)


def diem_khop_tai(nguon: NguonKhung, mau: np.ndarray, b: BoxMoi) -> float:
    """Đỉnh NCC của `mau` trong ROI neo TÂM box `b` (bán kính đủ chứa mẫu + BAN_KINH_CAN). ROI hụt / mẫu phẳng ⇒ -1 (trượt sạch)."""
    g = nguon.doc(b.khung)
    if g is None:
        return -1.0
    th, tw = mau.shape
    sub = cat_roi_tam(g, b, tw, th)
    if sub is None or float(mau.std()) < 1e-3:
        return -1.0
    return float(cv2.minMaxLoc(cv2.matchTemplate(_hp(sub, 4), _hp(mau, 4), cv2.TM_CCOEFF_NORMED))[1])


def khop_cheo_bo_mot(nguon: NguonKhung, cum: list[BoxMoi]) -> tuple[bool, list[float]]:
    """Mỗi box i: mẫu từ các box ≠ i (1 box ⇒ crop đơn; ≥2 ⇒ trung vị đã căn) phải khớp ≥ HI_TRAN tại box i. Trả (qua, điểm từng box)."""
    diem = []
    for i, b in enumerate(cum):
        khac = cum[:i] + cum[i + 1:]
        mau = dung_mau_tay(nguon, khac)
        diem.append(round(diem_khop_tai(nguon, mau, b), 3) if mau is not None else -1.0)
    return bool(diem) and all(d >= HI_TRAN for d in diem), diem


def vet_phu_moi_box(track: list[dict], cum: list[BoxMoi]) -> bool:
    """MỌI box khoanh có khung `detected` (bộ dò bắt thật, không lấp `filled`, không bám lại `quy_dao`) trong khung ±1 qua
    `phu_vung_khoanh`. `filled` bị loại vì lấp nội suy bắc cầu qua cắt cảnh (cảnh B ngắn giữa hai cảnh A) mà không kiểm hình."""
    by = {e["frame"]: e for e in track}
    return all(any(f in by and by[f].get("state") == "detected" and not by[f].get("quy_dao") and "x" in by[f]
                   and phu_vung_khoanh(by[f], b) for f in (b.khung - 1, b.khung, b.khung + 1)) for b in cum)


__all__ = ["BAN_KINH_CAN", "khung_toi_thieu", "la_cum_mien_tay", "phu_vung_khoanh", "diem_khop_tai", "khop_cheo_bo_mot",
           "vet_phu_moi_box"]

LY_DO_THIEU_KHUNG = "logo này mới được khoanh ở dưới 2 khung cách nhau ≥1 giây — khoanh thêm 1 khung khác của cùng logo"
LY_DO_KHONG_KHOP_CHEO = ("các chỗ khoanh của logo này không giống nhau (khoanh nhầm chỗ, hoặc logo khác nhau) — máy không tự thay")
LY_DO_KHONG_PHU = "vết dò được không trùng mọi chỗ đã khoanh — máy không tự thay"
