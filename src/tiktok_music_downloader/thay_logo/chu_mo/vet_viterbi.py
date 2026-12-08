"""DÒ VẾT logo chữ mờ cả video bằng Viterbi THƯA (chỉ chấm ứng viên khung n % BUOC == 0) rồi nội suy lấp khung giữa.

Spike 08/12 (B4 2526 khung 720×900): 81 s (đầy đủ ~307 s), phủ 87% khung lab biết, sai số tâm p99 1,2 px, 0 khung > 8 px.
Logo chạy theo đoạn cong mượt rồi nhảy chỗ bất kỳ lúc nào ⇒ Viterbi trên ứng viên từng khung; trạng thái RỖNG (điểm TAU) cho khung không logo.
Chuyển tiếp: đi mượt (≤ VTU px/khung) gần như miễn phí; xa hơn phạt NHAY; đổi cỡ phạt trừ khi nhảy. Đỉnh ĐỨNG YÊN dai dẳng (lớp phủ tĩnh) bị trừ điểm.
Ra vt (N,4) = [cx, cy, s, cờ]: cờ 0 = khung chấm, 1 = nội suy giữa hai khung chấm liền ≤ NOI_SUY_PX, 3 = chưa biết."""
from __future__ import annotations

import cv2
import numpy as np

from .mo_hinh import nap
from .ngan_sach import DongHo
from .vet_ung_vien import BoUngVien

BUOC = 3
TAU = 0.28
NHAY = 0.5
VTU = 6.0 * BUOC          # px mỗi bước chấm (6 px/khung)
DUNG = 75 // BUOC         # nửa cửa sổ đếm đỉnh đứng yên (bước chấm)
NOI_SUY_PX = 18.0
CO_HOAN = 0.041


def _hieu_chinh_ka(UV):
    """Cổng biên độ TỰ HIỆU CHỈNH: dải kA học từ ứng viên tin chắc (NCC ≥ 0,6) của CHÍNH video; ngoài dải bị loại."""
    tin = np.array([u[4] for U in UV for u in U if u[0] >= 0.6])
    if len(tin) >= 30:
        lo, hi = np.percentile(tin, 2) * 0.9, np.percentile(tin, 98) * 1.05
        UV = [[u for u in U if lo <= u[4] <= hi] for U in UV]
    return [[u[:4] for u in U] for U in UV]


def _tru_diem_tinh(UV):
    """Trừ điểm đỉnh đứng yên dai dẳng: tỉ lệ khung trong ±DUNG có ứng viên cùng chỗ (±1,5px, cùng cỡ)."""
    N = len(UV)
    mang = [np.array([(u[1], u[2], u[3]) for u in U]).reshape(-1, 3) for U in UV]
    ra = []
    for n in range(N):
        cs = range(max(0, n - DUNG), min(N, n + DUNG + 1))
        moi = []
        for (d, x, y, s) in UV[n]:
            dem = sum(bool(len(m) and (((np.abs(m[:, 0] - x) <= 1.5) & (np.abs(m[:, 1] - y) <= 1.5)) & (m[:, 2] == s)).any()) for m in (mang[j] for j in cs))
            moi.append((d - 0.25 * max(0.0, dem / len(cs) - 0.6) / 0.4, x, y, s))
        ra.append(moi)
    return ra


def _phi(a, b):
    d = float(np.hypot(a[1] - b[1], a[2] - b[2]))
    if d <= VTU and abs(a[3] - b[3]) <= CO_HOAN:
        return 0.012 * (d / VTU) ** 2 + 0.5 * abs(a[3] - b[3])
    return NHAY


def _viterbi(UV):
    """Đường tối đa tổng điểm − phí; chỉ số == len(UV[n]) là RỖNG."""
    N = len(UV)
    best, back = [np.array([u[0] for u in UV[0]] + [TAU])], []
    for n in range(1, N):
        prev, cur, bp = UV[n - 1], UV[n], best[-1]
        nb, bk = [], []
        for c in cur + [None]:
            sc = []
            for i, p in enumerate(prev + [None]):
                cost = (0.0 if p is None else 0.02) if c is None else (NHAY * 0.5 if p is None else _phi(p, c))
                sc.append(bp[i] - cost)
            i = int(np.argmax(sc))
            bk.append(i)
            nb.append(sc[i] + (c[0] if c is not None else TAU))
        best.append(np.array(nb))
        back.append(bk)
    j = int(np.argmax(best[-1]))
    duong = [j]
    for n in range(N - 1, 0, -1):
        j = back[n - 1][j]
        duong.append(j)
    return duong[::-1]


def noi_suy(chon, so_khung):
    """chon = {n: (cx, cy, s)} các khung chấm có logo ⇒ vt (so_khung, 4)."""
    vt = np.zeros((so_khung, 4))
    vt[:, 3] = 3
    for n, (x, y, s) in chon.items():
        vt[n] = (x, y, s, 0)
    for n in sorted(chon):
        m = n + BUOC
        if m in chon and m < so_khung and np.hypot(chon[n][0] - chon[m][0], chon[n][1] - chon[m][1]) <= NOI_SUY_PX:
            for k in range(1, BUOC):
                t = k / BUOC
                vt[n + k] = [chon[n][i] * (1 - t) + chon[m][i] * t for i in range(3)] + [1]
    return vt


def dinh_vi(video: str, dong_ho: DongHo | None = None) -> np.ndarray:
    """vt (N,4) cho cả video. Không đọc được khung nào ⇒ ValueError."""
    bo = BoUngVien(nap("do"))
    ca = cv2.VideoCapture(video)
    if not ca.isOpened():
        raise ValueError(f"không mở được video: {video}")
    n_tong = int(ca.get(cv2.CAP_PROP_FRAME_COUNT))
    UV, chi_so, n = [], [], 0
    try:
        while n < n_tong:
            if n % BUOC:
                if not ca.grab():
                    break
            else:
                ok, f = ca.read()
                if not ok:
                    break
                UV.append(bo(f))
                chi_so.append(n)
                if dong_ho and len(UV) % 20 == 0:
                    dong_ho.kiem("(dò vết)")
            n += 1
    finally:
        ca.release()
    if len(UV) < 2:
        raise ValueError(f"đọc được quá ít khung để dò vết: {len(UV)}")
    UV = _tru_diem_tinh(_hieu_chinh_ka(UV))
    duong = _viterbi(UV)
    chon = {chi_so[i]: UV[i][j][1:] for i, j in enumerate(duong) if j < len(UV[i])}
    return noi_suy(chon, n)
