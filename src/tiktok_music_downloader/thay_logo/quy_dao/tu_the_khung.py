"""Tư thế logo cũ từng khung của video, từ kết quả NHẬN (`best`: bien_the, pha, quay [+w, g0]) — cùng công thức bộ nhận `nhan.nhan`.

Chỉ số bảng = khung × fps_goc/fps + pha (nội suy khi lẻ, `nhan.tu_the`); chiều quay ±1 nhân góc bảng; `quay` tự do: góc = g0 + w·khung
(w độ/khung, khung = chỉ số THÔ — đúng cách bộ nhận chấm). Khung không có tư thế hữu hạn (NaN ho1/outro) ⇒ hàng NaN ⇒ render giữ nguyên điểm ảnh.
"""
from __future__ import annotations

import numpy as np

from . import thu_vien as TV
from .nhan import bien_the, tu_the


def tu_the_khung(best: dict, n: int, fps: float) -> np.ndarray:
    """(n, 3) float: (cx, cy, góc) KHỔ CHUẨN 720×1280 cho khung 0..n-1. Biến thể lạ / fps ≤ 0 ⇒ ValueError."""
    if fps <= 0 or n <= 0:
        raise ValueError(f"n={n}, fps={fps} không hợp lệ")
    ban = {x[0]: x for x in bien_the()}
    x = ban.get(best["bien_the"])
    if x is None:
        raise ValueError(f"biến thể quỹ đạo lạ: {best['bien_the']!r}")
    bang, fps_goc = x[4], x[7]
    ks = np.arange(n, dtype=float) * (fps_goc / fps)
    t = ks + int(best["pha"])  # pha o = dịch chỉ số bảng
    # màn kết không logo (DUOI_KET_GIAY): m khung cuối ⇒ NaN (render giữ nguyên điểm ảnh), không tính vào miền đo
    m = min(n, int(round(TV.DUOI_KET_GIAY.get(x[1], 0.0) * fps)))
    co_logo = np.arange(n) < n - m
    if x[1] in TV.BANG_DUOI_KHONG_RO:
        # không quấn vòng `% nb`, không bỏ qua khung NaN: phần ngoài miền đo chưa biết logo ở đâu ⇒ từ chối cả video
        huu_han = np.flatnonzero(np.isfinite(bang[:, 0]))
        if not co_logo.any():
            raise ValueError(f"{x[1]}: video {n} khung không dài hơn màn kết {m} khung")
        if t[co_logo].min() < huu_han[0] or t[co_logo].max() > huu_han[-1]:
            raise ValueError(f"{x[1]}: khung ngoài miền quỹ đạo đã đo (chỉ số {t[co_logo].min():.0f}..{t[co_logo].max():.0f} ∉ {huu_han[0]}..{huu_han[-1]})")
    p = np.array(tu_the(bang, t)[0], float)
    if isinstance(bang, np.ndarray) and not np.allclose(t, np.rint(t)):
        # khác fps ⇒ chỉ số lẻ: `tu_the` nội suy góc tuyến tính, sai khi góc vòng qua 0°/360° (0,9 ↔ 357 ⇒ 298°); ở đây nội suy theo cung ngắn
        t0, nb = np.floor(t).astype(int), len(bang)
        g0, g1 = bang[t0 % nb, 2], bang[(t0 + 1) % nb, 2]
        p[:, 2] = g0 + (t - t0) * ((g1 - g0 + 180.0) % 360.0 - 180.0)
    p[~co_logo] = np.nan
    if x[1] in TV.BANG_DUOI_KHONG_RO and not np.isfinite(p[co_logo, :2]).all():
        # biên đúng mốc cuối khi chỉ số lẻ (vd 60 fps, t=507,0: nội suy 1·b[507] + 0·NaN = NaN) ⇒ vẫn là khung không biết ⇒ từ chối (agy R2b)
        raise ValueError(f"{x[1]}: {int((~np.isfinite(p[co_logo, :2]).all(1)).sum())} khung ngoài miền quỹ đạo đã đo")
    q = best.get("quay")
    if q == "quay":
        p[:, 2] = float(best["g0"]) + float(best["w"]) * np.arange(n)
    elif q in ("+1", "-1"):
        p[:, 2] *= int(q)
    return p


def so_khung_ket(best: dict, fps: float) -> int:
    """Số khung màn kết (DUOI_KET_GIAY · fps) của quỹ đạo trong `best`; 0 nếu quỹ đạo không có màn kết."""
    x = {b[0]: b for b in bien_the()}.get(best["bien_the"])
    return 0 if x is None else int(round(TV.DUOI_KET_GIAY.get(x[1], 0.0) * fps))


def tu_the_ngoai_suy(best: dict, khung, fps: float) -> np.ndarray:
    """(len(khung), 3) tư thế theo công thức đường bay KHÔNG cắt miền đo (TV.NGOAI_SUY), kể cả khung màn kết — chỉ để ĐO ranh màn kết.
    Quỹ đạo không có hàm ngoại suy ⇒ ValueError."""
    x = {b[0]: b for b in bien_the()}.get(best["bien_the"])
    if x is None or x[1] not in TV.NGOAI_SUY:
        raise ValueError(f"quỹ đạo {best['bien_the']!r} không có hàm ngoại suy")
    return TV.NGOAI_SUY[x[1]](np.asarray(khung, float) * (x[7] / fps) + int(best["pha"]))
