"""Căn quỹ đạo THEO TỪNG VIDEO trước khi gỡ/đè (lô job 23, 15/12: A7 icon_A67 lệch tới 25 px so với bảng thư viện `elip_5s`).

Vì sao: bảng quỹ đạo thư viện là đường bay "trung bình" của mẫu học; video thật lệch tỉ lệ/pha vài chục px. `can_tu_the` chỉ dò ±R=5 px
logo và chỉ tin khi dịch ≤ dich_max=5 ⇒ lệch lớn hơn thì gỡ ở chỗ mô hình (sai chỗ) ⇒ logo cũ còn nguyên, logo mới đè lệch.

Cách làm (mọi mục có bản đồ, không riêng A7):
  1. Mỗi `buoc` khung có tư thế hữu hạn: dò RỘNG ±R_RONG px logo quanh tư thế mô hình (chỉ góc mô hình) rồi dò HẸP lại (đủ góc) tại chỗ tìm được.
  2. Lệch đo d = đo − mô hình trên khung đủ điểm; bỏ khung ngoại lai (cách trung vị trượt > NGOAI_LAI px).
  3. Lệch từng khung = nội suy tuyến tính giữa các khung tin được, làm mượt trung vị trượt; ngoài miền đo giữ lệch mép (hằng).
  4. Quá ít khung tin được ⇒ trả tư thế mô hình nguyên (không đoán), ghi `tin=False`.
Trả tư thế đã căn dùng cho CẢ gỡ lẫn đè ⇒ logo mới trùng chỗ logo cũ.
"""
from __future__ import annotations

import cv2
import numpy as np

from .go_va_de.can_tu_the import can_tu_the, xam

R_RONG = 40          # px logo: cửa dò rộng (A7 lệch 25 px chuẩn ≈ 25 px logo ở 720p)
BUOC = 2             # đo mỗi 2 khung
TI_TIN_MIN = 0.3     # ≥ 30 % khung đo có điểm ⇒ tin
NGOAI_LAI = 6.0      # px chuẩn
CUA_MUOT = 7         # khung đo (trung vị trượt)


def _trung_vi_truot(x: np.ndarray, w: int) -> np.ndarray:
    h = w // 2
    p = np.pad(x, (h, h), mode="edge")
    return np.array([np.median(p[i:i + w]) for i in range(len(x))])


def do_lech(cap: cv2.VideoCapture, poses: np.ndarray, ctx, *, buoc: int = BUOC, het_gio=None) -> tuple[np.ndarray, list[int]]:
    """Đọc video, đo tư thế thật ở khung i (i % buoc == 0, tư thế hữu hạn). Trả (lệch [m,3] = đo − mô hình, chỉ số khung [m]).
    `het_gio()` True ⇒ dừng sớm (ngân sách)."""
    c = ctx.c
    dgs_hep = np.arange(-c["dg"], c["dg"] + 0.01, 0.5)
    lech, khung = [], []
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    i = 0
    while True:
        ok = cap.grab()
        if not ok:
            break
        p = poses[i] if i < len(poses) else (np.nan,) * 3
        if i % buoc == 0 and np.all(np.isfinite(p)):
            if het_gio is not None and het_gio():
                break
            ok, f = cap.retrieve()
            if ok:
                G = xam(f)
                cx, cy, g = (float(v) for v in p)
                th = can_tu_the(G, ctx.mau, ctx.mat_na, cx, cy, g, R=R_RONG, dgs=np.array([0.0]), canh_mep=c["canh_mep"], diem_min=c["diem_min"])
                if th:
                    hep = can_tu_the(G, ctx.mau, ctx.mat_na, th[0], th[1], g, R=c["R"], dgs=dgs_hep, canh_mep=c["canh_mep"], diem_min=c["diem_min"])
                    if hep:
                        lech.append((hep[0] - cx, hep[1] - cy, ((hep[2] - g + 180.0) % 360.0) - 180.0))
                        khung.append(i)
        i += 1
    return np.array(lech, float).reshape(-1, 3), khung


def can_poses(poses: np.ndarray, lech: np.ndarray, khung: list[int], *, so_do: int) -> tuple[np.ndarray, dict]:
    """Áp lệch đã đo lên tư thế mô hình. Trả (tư thế đã căn, thống kê). Ít khung tin ⇒ tư thế mô hình nguyên."""
    tk = {"so_do": int(so_do), "so_tin": int(len(khung)), "tin": False}
    if so_do <= 0 or len(khung) < max(3, TI_TIN_MIN * so_do):
        return poses, tk
    k = np.asarray(khung, float)
    m = np.ones(len(k), bool)
    for j in range(2):  # ngoại lai theo x, y
        tv = _trung_vi_truot(lech[:, j], CUA_MUOT)
        m &= np.abs(lech[:, j] - tv) <= NGOAI_LAI
    if m.sum() < max(3, TI_TIN_MIN * so_do):
        return poses, tk
    k, L = k[m], lech[m]
    L = np.column_stack([_trung_vi_truot(L[:, j], CUA_MUOT) for j in range(3)])
    idx = np.arange(len(poses), dtype=float)
    out = poses.copy()
    huu_han = np.all(np.isfinite(poses), axis=1)
    for j in range(3):
        out[huu_han, j] = poses[huu_han, j] + np.interp(idx[huu_han], k, L[:, j])
    d = np.hypot(L[:, 0], L[:, 1])
    tk.update(tin=True, so_tin=int(m.sum()), lech_p50=round(float(np.median(d)), 1), lech_max=round(float(d.max()), 1))
    return out, tk
