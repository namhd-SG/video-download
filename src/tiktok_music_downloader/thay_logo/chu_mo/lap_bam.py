"""BÁM TỪ MỐC lấp đoạn trống (cờ 3 ⇒ cờ 2): từ khung đã chắc ở mép mỗi đoạn trống, dò cục bộ (±R px, cỡ ±0,04) từng khung xuôi/ngược;
điểm = NCC full-res của hp có dấu theo từng px. Dừng khi điểm < T trong `dung` khung liền (logo nhảy chỗ / mất).
Lý do: trong đoạn nền khó Viterbi bị đỉnh giả ĐỨNG YÊN thắng; logo thật trôi liền từ khung chắc kề bên ⇒ dò cục bộ không gặp đỉnh giả xa.
Kiểm giả trống B4 (lab): 1405 khung, 99,9% trùng ±3px. Port `bam_tu_moc.py` lab (bỏ --kiem, subprocess)."""
from __future__ import annotations

import numpy as np

from .dau_hp import bam_tu_moc
from .doan_trong import doan_trong
from .ngan_sach import DongHo

T_BAM, R_BAM, DUNG_BAM, TOI_DA = 0.25, 8, 3, 400


def lap_bam(vt: np.ndarray, khung, mau, dong_ho: DongHo | None = None) -> np.ndarray:
    """Trả vt mới: khung trống được bám lấp mang cờ 2."""
    N = len(vt)
    f = np.round(vt[:, 3])
    ra = vt.copy()

    def bam(moc, huong, gioi):
        return bam_tu_moc(khung, mau, tuple(vt[moc, :3]), moc, huong, gioi, T_BAM, R_BAM, DUNG_BAM, TOI_DA)

    for a, b in doan_trong(f >= 3):
        if dong_ho:
            dong_ho.kiem("(bám lấp)")
        lap = {}
        if a - 1 >= 0:
            lap.update({r[0]: r for r in bam(a - 1, 1, b + 1)})
        if b + 1 < N:
            for r in bam(b + 1, -1, a - 1):
                if r[0] not in lap or r[4] > lap[r[0]][4]:
                    lap[r[0]] = r
        for n, r in lap.items():
            ra[n] = (r[1], r[2], r[3], 2)
    return ra
