"""Hình học LƯỚI KHUNG gửi agy (plan 261130 §P1 gạch 1): 1 ảnh/video ghép ≤24 khung lấy 1 fps, 5 cột × 5 hàng CỐ ĐỊNH (ô thừa đen),
đánh số ô 1..25 trái→phải, trên→dưới. Thuần số học, KHÔNG import cv2 ⇒ relay máy dev dùng chung được.

Giao thức hộp thư giữ nguyên: lưới là MỘT ảnh JPEG (một UUID); relay đổi box agy từ toạ độ Ô sang toạ độ LƯỚI (0–1000 trên cả ảnh) để
đi qua đúng schema cũ; mini đổi ngược lưới → ô → khung gốc (ô xác định bằng tâm box). Lượng tử hoá: 1 đơn vị lưới = 5 đơn vị ô (±0,5% cạnh khung).
"""
from __future__ import annotations

import math

COT = 5
HANG = 5
TRAN_O = 24            # ≤ 24 khung/video (ô 25 luôn để trống)
RONG_O = 270           # px/ô; ảnh lưới rộng COT*RONG_O = 1350
RONG_LUOI = COT * RONG_O
FPS_LUOI = 1.0
FPS_DAY = 4.0          # lượt 2 dày cục bộ
GIAY_QUANH_HIT = 1.0


def chon_khung_luoi(so_khung: int, fps: float) -> list[int]:
    """Chỉ số khung lấy 1 fps (giữa mỗi giây); video > 24 giây ⇒ giãn đều đúng 24 khung. Không bao giờ vượt `so_khung`."""
    if so_khung <= 0:
        return []
    fps = fps if fps and fps > 0 else 30.0
    n = max(1, math.ceil(so_khung / fps))
    if n > TRAN_O:
        return [min(so_khung - 1, int((k + 0.5) * so_khung / TRAN_O)) for k in range(TRAN_O)]
    return sorted({min(so_khung - 1, int((k + 0.5) * fps)) for k in range(n)})


def chon_khung_day(khung_hit: list[int], so_khung: int, fps: float, da_co: set[int] | None = None) -> list[int]:
    """Lượt 2 "dày cục bộ" (CHỈ cho video lẻ thiếu hit): ±1 s quanh MỖI khung hit, bước 4 fps; bỏ khung đã có (`da_co`); hợp các cửa sổ,
    tăng dần, ≤ TRAN_O (nhiều hơn ⇒ giãn đều). Chưa nối vào luồng — lane chính dùng sau."""
    fps = fps if fps and fps > 0 else 30.0
    buoc = max(1, round(fps / FPS_DAY))
    nua = int(GIAY_QUANH_HIT * fps)
    ra: set[int] = set()
    for h in khung_hit:
        lech = {0, nua, -nua} | {s * k * buoc for k in range(1, nua // buoc + 1) for s in (1, -1)}  # đối xứng quanh hit, kèm 2 mút ±1 s
        ra.update(i for i in (h + d for d in lech) if 0 <= i < so_khung)
    ra -= da_co or set()
    ds = sorted(ra)
    if len(ds) > TRAN_O:
        ds = [ds[int((k + 0.5) * len(ds) / TRAN_O)] for k in range(TRAN_O)]
    return ds


def o_to_vi_tri(so: int) -> tuple[int, int] | None:
    """Số ô 1..COT*HANG ⇒ (hàng, cột) từ 0; ngoài khoảng ⇒ None."""
    if not isinstance(so, int) or isinstance(so, bool) or not 1 <= so <= COT * HANG:
        return None
    return (so - 1) // COT, (so - 1) % COT


def box_o_sang_luoi(so: int, box: list[int]) -> list[int] | None:
    """Box `[ymin,xmin,ymax,xmax]` 0–1000 TRONG ô `so` ⇒ cùng khuôn 0–1000 trên cả lưới. Sai khuôn/ô ngoài khoảng ⇒ None."""
    vt = o_to_vi_tri(so)
    if vt is None or len(box) != 4 or not (0 <= box[0] < box[2] <= 1000 and 0 <= box[1] < box[3] <= 1000):
        return None
    h, c = vt
    y0, x0, y1, x1 = box
    out = [round((h * 1000 + y0) / HANG), round((c * 1000 + x0) / COT), round((h * 1000 + y1) / HANG), round((c * 1000 + x1) / COT)]
    return out if out[0] < out[2] and out[1] < out[3] else None  # lượng tử hoá làm box mỏng thành rỗng ⇒ bỏ


def box_luoi_sang_o(box: list[int]) -> tuple[int, list[int]] | None:
    """Ngược lại: box toạ độ lưới ⇒ (chỉ số ô 0-based theo thứ tự đọc, box trong ô 0–1000). Ô theo TÂM box; phần tràn sang ô kề bị cắt về 0–1000."""
    if len(box) != 4:
        return None
    y0, x0, y1, x1 = box
    h = min(HANG - 1, max(0, int((y0 + y1) / 2 * HANG // 1000)))
    c = min(COT - 1, max(0, int((x0 + x1) / 2 * COT // 1000)))
    loc = [min(1000, max(0, v)) for v in (y0 * HANG - h * 1000, x0 * COT - c * 1000, y1 * HANG - h * 1000, x1 * COT - c * 1000)]
    return (h * COT + c, loc) if loc[0] < loc[2] and loc[1] < loc[3] else None


def rong_jpeg(du_lieu: bytes) -> int | None:
    """Đọc chiều rộng từ marker SOF của JPEG (không cần cv2) — relay nhận ra ảnh lưới (rộng đúng RONG_LUOI) với ảnh khung rời (360)."""
    i, n = 2, len(du_lieu)
    if du_lieu[:2] != b"\xff\xd8":
        return None
    while i + 9 < n:
        if du_lieu[i] != 0xFF:
            i += 1
            continue
        m = du_lieu[i + 1]
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7 or m == 0xFF:
            i += 1 if m == 0xFF else 2
            continue
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return int.from_bytes(du_lieu[i + 7:i + 9], "big")
        i += 2 + int.from_bytes(du_lieu[i + 2:i + 4], "big")
    return None
