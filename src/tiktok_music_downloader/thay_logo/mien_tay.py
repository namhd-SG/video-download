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

from dataclasses import replace

import cv2
import numpy as np

from .box_moi import BoxMoi
from .cong import _trung_box
from .dinh_vi import SIGMA
from .mau import BAN_KINH_CAN, _hp, dung_mau_tay
from .nguon_khung import NguonKhung
from .theo_vet import HI_TRAN

GIAY_GIUA_HAI_KHUNG = 1.0  # hai chỗ khoanh của một logo phải cách nhau ≥ 1 s (người khoanh 2 lần ở 2 cảnh)
PHU_TOI_THIEU = 0.5        # hộp vết phải phủ ≥ 50% vùng người khoanh
PHINH_TOI_DA = 2.5         # hộp vết không được to hơn 2,5× vùng khoanh (chống hộp phình nuốt nội dung xung quanh)
NAM_GON, VET_TOI_THIEU = 0.85, 0.25  # vết nằm ≥85% trong hộp khoanh lỏng và ≥25% diện tích hộp ⇒ vẫn là phủ
# Co hộp tay lỏng (R3a B1): sàn cạnh max(24 px, 40% cạnh hộp nhỏ nhất), sàn diện tích 25% hộp lớn nhất; nở tới khi khớp chéo tụt dưới
# HI_CO (cao hơn HI_TRAN để bù +10% của no_box_moi); khớp chéo sau co ≥ RAO_THU_DE (min) ⇒ được thử đè + soát.
CO_SAN_PX, CO_SAN_TI_LE, CO_SAN_DIEN_TICH, CO_BUOC = 24, 0.4, 0.25, 4
HI_CO = min(0.75, HI_TRAN + 0.08)
RAO_THU_DE = 0.45


def khung_toi_thieu(fps: float | None) -> int:
    return round(GIAY_GIUA_HAI_KHUNG * (fps or 30.0))


def la_cum_mien_tay(cum: list[BoxMoi], fps: float | None) -> bool:
    """≥2 box tay mà khung xa nhất cách khung gần nhất ≥ 1 s (tồn tại một cặp cách ≥1 s ⟺ max−min ≥ 1 s)."""
    tay = [b.khung for b in cum if b.nguon == "tay"]
    return len(tay) >= 2 and max(tay) - min(tay) >= khung_toi_thieu(fps)


def phu_vung_khoanh(t: dict, b: BoxMoi) -> bool:
    """Hộp vết `t` (x,y,w,h) phủ đúng vùng khoanh `b`: phủ ≥50% vùng khoanh, không phình >2,5×, tâm lệch ≤ 0,5 cạnh dài (như
    `cong._trung_box` ⇒ qua đây thì `cong_khop` và `duong_ong._box_duoc_phu` cũng qua — vòng hai không chạy với cụm miễn tay)."""
    dt_b, dt_t = b.w * b.h, t["w"] * t["h"]
    if dt_b <= 0 or dt_t <= 0 or dt_t > PHINH_TOI_DA * dt_b:
        return False
    iw = min(t["x"] + t["w"], b.x + b.w) - max(t["x"], b.x)
    ih = min(t["y"] + t["h"], b.y + b.h) - max(t["y"], b.y)
    if iw <= 0 or ih <= 0 or not _trung_box(t, b):
        return False
    # Vế 2 (plan luon-de R2a C2): hộp tay LỎNG (icon chỉ chiếm 36–44% hộp, job 22 162/163) ⇒ vết cỡ icon nằm GỌN trong hộp vẫn là phủ.
    return iw * ih / dt_b >= PHU_TOI_THIEU or (iw * ih >= NAM_GON * dt_t and dt_t >= VET_TOI_THIEU * dt_b)


def diem_khop_tai(nguon: NguonKhung, mau: np.ndarray, b: BoxMoi) -> float:
    """Đỉnh NCC của `mau` trong ROI neo TÂM box `b` (bán kính đủ chứa mẫu + BAN_KINH_CAN). ROI hụt / mẫu phẳng ⇒ -1 (trượt sạch)."""
    g = nguon.doc(b.khung)
    if g is None:
        return -1.0
    th, tw = mau.shape
    if float(mau.std()) < 1e-3:
        return -1.0
    sub = _roi_tam_dem(g, b, tw, th)
    return -1.0 if sub is None else float(cv2.minMaxLoc(cv2.matchTemplate(sub, _hp(mau, 4), cv2.TM_CCOEFF_NORMED))[1])


def _roi_tam_dem(g: np.ndarray, b: BoxMoi, tw: int, th: int) -> np.ndarray | None:
    """ROI neo tâm như `cat_roi_tam` (thông cao σ4) nhưng phần tràn mép khung được ĐỆM 0 SAU lọc thông cao. Logo sát mép (job 22 162,
    k36 cách mép phải 4 px): ROI kẹp mép làm mẫu nới 10% không trượt tới đúng chỗ (phần nới thò ra ngoài khung) ⇒ khớp 0,73 → 0,18
    chỉ vì nới hộp 3 px. ROI không chạm mép ⇒ đệm 0 px ⇒ y như cũ."""
    H, W = g.shape[:2]
    cx, cy = b.x + b.w // 2, b.y + b.h // 2
    rx, ry = max(tw, b.w) // 2 + BAN_KINH_CAN, max(th, b.h) // 2 + BAN_KINH_CAN
    x0, x1, y0, y1 = cx - rx, cx + rx + 1, cy - ry, cy + ry + 1
    sub = g[max(0, y0):min(H, y1), max(0, x0):min(W, x1)]
    if sub.shape[0] < th // 2 or sub.shape[1] < tw // 2:  # phần trong khung phải còn ≥ nửa mẫu mỗi chiều
        return None
    out = cv2.copyMakeBorder(_hp(sub, 4), max(0, -y0), max(0, y1 - H), max(0, -x0), max(0, x1 - W), cv2.BORDER_CONSTANT, value=0)
    return out if out.shape[0] >= th and out.shape[1] >= tw else None


def khop_cheo_bo_mot(nguon: NguonKhung, cum: list[BoxMoi]) -> tuple[bool, list[float]]:
    """Mỗi box i: mẫu từ các box ≠ i (1 box ⇒ crop đơn; ≥2 ⇒ trung vị đã căn) phải khớp ≥ HI_TRAN tại box i. Trả (qua, điểm từng box)."""
    diem = []
    for i, b in enumerate(cum):
        khac = cum[:i] + cum[i + 1:]
        mau = dung_mau_tay(nguon, khac)
        diem.append(round(diem_khop_tai(nguon, mau, b), 3) if mau is not None else -1.0)
    return bool(diem) and all(d >= HI_TRAN for d in diem), diem


def _ncc(a: np.ndarray, b: np.ndarray) -> float:
    a, b = a - a.mean(), b - b.mean()
    d = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum()) / d if d > 1e-6 else -1.0


def _can_lech(c0: np.ndarray, c: np.ndarray) -> tuple[int, int]:
    """Dịch (dx, dy): điểm (u, v) của crop `c` ↔ (u+dx, v+dy) của `c0`. Một tương quan chéo trên `c0` đệm 0; chỉ xét dịch còn chồng
    ≥ nửa mỗi chiều (chồng vài px làm NCC chuẩn hoá vọt giả)."""
    h, w = c.shape
    h0, w0 = c0.shape
    r = cv2.matchTemplate(cv2.copyMakeBorder(c0, h, h, w, w, cv2.BORDER_CONSTANT, value=0), c, cv2.TM_CCOEFF_NORMED)
    dx = np.arange(r.shape[1]) - w
    dy = np.arange(r.shape[0]) - h
    ox = np.minimum(w0, dx + w) - np.maximum(0, dx)
    oy = np.minimum(h0, dy + h) - np.maximum(0, dy)
    r[~((oy >= min(h, h0) / 2)[:, None] & (ox >= min(w, w0) / 2)[None, :])] = -2.0
    _, _, _, (lx, ly) = cv2.minMaxLoc(r)
    return int(dx[lx]), int(dy[ly])


def co_hop(nguon: NguonKhung, cum: list[BoxMoi]) -> list[BoxMoi] | None:
    """Hộp khoanh tay LỎNG (logo chỉ chiếm 36–44% hộp — job 22 162/163) ⇒ ô con chung của mọi hộp, đã căn lệch, mà khớp chéo cao nhất.
    Lõi = ô sàn (cạnh ≥ max(24, 40% cạnh hộp nhỏ nhất), diện tích ≥ 25% hộp lớn nhất) khớp chéo tốt nhất; nở từng cạnh 4 px khi khớp
    chéo (NCC cặp nhỏ nhất) còn ≥ HI_CO. Không ô nào đạt HI_CO ⇒ giữ lõi tốt nhất (R3b lưu ý 3). Không dựng được ⇒ None."""
    if len(cum) < 2:
        return None
    crops = []
    for b in cum:
        g = nguon.doc(b.khung)
        c = None if g is None or b.x < 0 or b.y < 0 else g[b.y:b.y + b.h, b.x:b.x + b.w]
        if c is None or c.shape[:2] != (b.h, b.w) or b.w < 8 or b.h < 8:
            return None
        crops.append(_hp(c, SIGMA))
    lech = [(0, 0)] + [_can_lech(crops[0], c) for c in crops[1:]]
    X0 = max(max(0, dx) for dx, _ in lech)
    Y0 = max(max(0, dy) for _, dy in lech)
    X1 = min(min(crops[0].shape[1], dx + c.shape[1]) for (dx, _), c in zip(lech, crops))
    Y1 = min(min(crops[0].shape[0], dy + c.shape[0]) for (_, dy), c in zip(lech, crops))
    iw, ih = X1 - X0, Y1 - Y0
    san_w = min(iw, max(CO_SAN_PX, int(CO_SAN_TI_LE * min(b.w for b in cum))))
    san_h = min(ih, max(CO_SAN_PX, int(CO_SAN_TI_LE * min(b.h for b in cum))))
    dt = CO_SAN_DIEN_TICH * max(b.w * b.h for b in cum)
    if iw <= 0 or ih <= 0 or iw * ih < dt:
        return None
    sw = min(iw, max(san_w, int(np.ceil(np.sqrt(dt)))))
    sh = min(ih, max(san_h, int(np.ceil(dt / sw))))
    sw = min(iw, max(sw, int(np.ceil(dt / sh))))

    def diem(x0: int, y0: int, x1: int, y1: int) -> float:
        p = [c[y0 - dy:y1 - dy, x0 - dx:x1 - dx] for (dx, dy), c in zip(lech, crops)]
        return min(_ncc(p[i], p[j]) for i in range(len(p)) for j in range(i + 1, len(p)))

    o = max(((x, y, x + sw, y + sh) for y in range(Y0, Y1 - sh + 1, CO_BUOC) for x in range(X0, X1 - sw + 1, CO_BUOC)),
            key=lambda r: diem(*r))
    s = diem(*o)
    while s >= HI_CO:
        x0, y0, x1, y1 = o
        # (ô mới, dải vừa thêm). Dải thêm cũng phải khớp chéo ≥ RAO_THU_DE: nền phẳng/khác nhau quanh logo bán trong suốt không kéo tụt
        # NCC cả ô nên ô cứ nở ra nền (đo job 22 162: lệch 9 px xuống nền, khớp chéo k36 0,21) — nền đó vào mẫu và giết khớp chéo.
        ung = [(r, d) for r, d in (((max(X0, x0 - CO_BUOC), y0, x1, y1), (max(X0, x0 - CO_BUOC), y0, x0, y1)),
                                   ((x0, max(Y0, y0 - CO_BUOC), x1, y1), (x0, max(Y0, y0 - CO_BUOC), x1, y0)),
                                   ((x0, y0, min(X1, x1 + CO_BUOC), y1), (x1, y0, min(X1, x1 + CO_BUOC), y1)),
                                   ((x0, y0, x1, min(Y1, y1 + CO_BUOC)), (x0, y1, x1, min(Y1, y1 + CO_BUOC))))
               if r != o and diem(*d) >= RAO_THU_DE]
        tot = max((r for r, _ in ung), key=lambda r: diem(*r), default=None)
        if tot is None or diem(*tot) < HI_CO:
            break
        o, s = tot, diem(*tot)
    x0, y0, x1, y1 = o
    return [replace(b, x=b.x + x0 - dx, y=b.y + y0 - dy, w=x1 - x0, h=y1 - y0) for b, (dx, dy) in zip(cum, lech)]


def vet_phu_moi_box(track: list[dict], cum: list[BoxMoi]) -> bool:
    """MỌI box khoanh có khung `detected` (bộ dò bắt thật, không lấp `filled`, không bám lại `quy_dao`) trong khung ±1 qua
    `phu_vung_khoanh`. `filled` bị loại vì lấp nội suy bắc cầu qua cắt cảnh (cảnh B ngắn giữa hai cảnh A) mà không kiểm hình."""
    by = {e["frame"]: e for e in track}
    return all(any(f in by and by[f].get("state") == "detected" and not by[f].get("quy_dao") and "x" in by[f]
                   and phu_vung_khoanh(by[f], b) for f in (b.khung - 1, b.khung, b.khung + 1)) for b in cum)


__all__ = ["BAN_KINH_CAN", "khung_toi_thieu", "la_cum_mien_tay", "phu_vung_khoanh", "diem_khop_tai", "khop_cheo_bo_mot",
           "co_hop", "vet_phu_moi_box"]

LY_DO_THIEU_KHUNG = "logo này mới được khoanh ở dưới 2 khung cách nhau ≥1 giây — khoanh thêm 1 khung khác của cùng logo"
LY_DO_KHONG_KHOP_CHEO = ("các chỗ khoanh của logo này không giống nhau (khoanh nhầm chỗ, hoặc logo khác nhau) — máy không tự thay")
LY_DO_KHONG_PHU = "vết dò được không trùng mọi chỗ đã khoanh — máy không tự thay"
