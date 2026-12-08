"""HẬU XỬ LÝ cờ 6 của liền mạch: đoạn chỉ-đè dài ≥ CD_MIN mà logo mờ trôi đều nhưng từng khung quá yếu (B4 1059–1110 trên thẻ trắng).
Cộng dồn hp dọc quỹ đạo vận tốc đều từ khung biết kề (xuôi từ A = a−1, phần còn lại ngược từ B = b+1). Nhận ⇒ cờ 4 theo quỹ đạo; không ⇒ giữ cờ 6.
Port `_thu_mot_huong` + `cong_don_doan` của `lien_mach_logo.py` lab."""
from __future__ import annotations

import numpy as np

from .cong_don_van_toc import dinh_vi_doan
from .dau_hp import do_cuc_bo
from .ngan_sach import DongHo

CD_MIN, CD_TOI_DA, BIEN = 8, 150, 0.05   # CD_TOI_DA: trần khung mỗi lượt cộng dồn (RAM: mỗi hp ~2,6 MB)
K_GIA = 8   # số mốc giả (lab 12): giữ vừa ngân sách giây — mỗi lần gọi ~0,8 s × (K+1) × 3 cỡ ở L≈50


def _thu_mot_huong(khung, mau, ns, p0, s, chan, dong_ho):
    """ns: khung theo thứ tự rời mốc p0. Thử tiền tố CẢ ĐOẠN rồi NỬA ĐOẠN (lab thử mọi bước CD_MIN: mỗi lần từ chối tốn ~30 s ở L≈35, B4 829–863
    mất 165 s mà vẫn từ chối), nhận tiền tố đầu tiên được chấp nhận; rồi cắt đuôi:
    hậu tố mà điểm tại mốc bên kia (chan) luôn ≥ điểm tại quỹ đạo và hơn tb ≥ BIEN ⇒ logo đã nhảy sang bên kia."""
    ns = ns[:CD_TOI_DA]
    for L in dict.fromkeys([len(ns), max(CD_MIN, len(ns) // 2)]):
        if L < CD_MIN:
            break
        if dong_ho:
            dong_ho.kiem("(cộng dồn)")
        nh, vx, vy, *_, sc = dinh_vi_doan([khung(n) for n in ns[:L]], mau, p0, round(float(s), 2), K=K_GIA)
        if not nh:
            continue
        XY = [(p0[0] + vx * j, p0[1] + vy * j) for j in range(1, L + 1)]
        s = sc
        if chan is not None:
            dq = np.array([do_cuc_bo(khung(ns[i]), mau, XY[i][0], XY[i][1], s, 2)[0] for i in range(L)])
            dc = np.array([do_cuc_bo(khung(ns[i]), mau, chan[0], chan[1], chan[2], 2)[0] for i in range(L)])
            hon = dc - dq
            for i in range(L):
                if (hon[i:] >= 0).all() and hon[i:].mean() >= BIEN:
                    L = i
                    break
        return L, XY[:L], s
    return 0, [], s


def cong_don_doan(khung, mau, P, biet, a, b, dong_ho: DongHo | None = None) -> None:
    """Sửa tại chỗ P (N,4) trên đoạn chỉ-đè [a,b]."""
    N = len(P)
    if b - a + 1 < CD_MIN:
        return
    A = P[a - 1, :3] if a > 0 and biet[a - 1] else None
    B = P[b + 1, :3] if b + 1 < N and biet[b + 1] else None
    # mốc so cắt đuôi: khung kề đã định vị bất kỳ cờ (≠3,6) — cờ 5 không làm mốc xuất phát nhưng cho biết logo đã sang B
    kA = P[a - 1, :3] if a > 0 and round(P[a - 1, 3]) not in (3, 6) else None
    kB = P[b + 1, :3] if b + 1 < N and round(P[b + 1, 3]) not in (3, 6) else None
    lo = a
    if A is not None:
        L, XY, sc = _thu_mot_huong(khung, mau, list(range(a, b + 1)), A[:2], A[2], kB, dong_ho)
        for i, (x, y) in enumerate(XY):
            P[a + i] = (x, y, sc, 4)
        lo = a + L
    if B is not None and b - lo + 1 >= CD_MIN:
        L, XY, sc = _thu_mot_huong(khung, mau, list(range(b, lo - 1, -1)), B[:2], B[2], kA, dong_ho)
        for i, (x, y) in enumerate(XY):
            P[b - i] = (x, y, sc, 4)
