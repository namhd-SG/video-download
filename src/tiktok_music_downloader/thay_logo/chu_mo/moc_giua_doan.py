"""TÌM MỐC GIỮA ĐOẠN TRỐNG bằng VỆT (tracklet) rồi BÁM TỪ MỐC — lấp đoạn mà bám từ mép không tới (logo nhảy chỗ giữa đoạn).

Trong đoạn nền khó không khung nào đạt ngưỡng nhận riêng lẻ, nhưng logo thật cho đỉnh 0,25–0,30 LIỀN MẠCH qua nhiều khung và TRÔI;
đỉnh giả (mép nút UI, phụ đề) thì ĐỨNG YÊN hoặc chập chờn. Mỗi đoạn trống ≥ MIN_DOAN khung:
 1. Mỗi khung: NCC full-res các cỡ trong dải cỡ khung biết kề đoạn (±0,08) ⇒ top-K đỉnh (NMS 10px).
 2. Nối đỉnh n → n+1 nếu cách ≤ LIEN px, cỡ ±0,04 ⇒ vệt (cho phép hụt 1 khung).
 3. Vệt hợp lệ: dài ≥ L, điểm tb ≥ TM, KHÔNG đứng yên (dời ròng ≥ DICH px), không trùng đỉnh đứng yên dai dẳng của đoạn.
 4. Mốc = khung điểm cao nhất của vệt tốt nhất; bám xuôi/ngược trong đoạn; lặp cho phần còn trống (tối đa VONG).
Port `moc_giua_doan.py` lab (bỏ --kiem)."""
from __future__ import annotations

from collections import Counter

import cv2
import numpy as np

from .dau_hp import bam_tu_moc
from .doan_trong import doan_trong
from .ngan_sach import DongHo

K, LIEN, L_MIN, TM, DICH, T_BAM, MIN_DOAN, VONG = 8, 6.0, 8, 0.26, 4.0, 0.25, 8, 3


class MocGiuaDoan:
    def __init__(self, vt, khung, mau, dong_ho: DongHo | None = None):
        self.vt, self.khung, self.mau, self.dong_ho = vt, khung, mau, dong_ho
        self.N, self.f = len(vt), np.round(vt[:, 3])
        self.cache: dict = {}

    def dinh(self, n, SC):
        """top-K đỉnh toàn khung n trên các cỡ SC: [(điểm, cx, cy, s)] sau NMS 10px (cache theo (n, SC))."""
        k = (n, tuple(SC))
        if k in self.cache:
            return self.cache[k]
        if self.dong_ho:
            self.dong_ho.kiem("(mốc giữa đoạn)")
        H, U = self.khung(n), []
        for s in SC:
            TF, ox, oy = self.mau(s)
            R = cv2.matchTemplate(H, TF, cv2.TM_CCOEFF_NORMED)
            for _ in range(K):
                _, mx, _, ml = cv2.minMaxLoc(R)
                if mx < 0.15:
                    break
                U.append((float(mx), ml[0] + ox, ml[1] + oy, float(s)))
                x, y = ml
                R[max(y - 8, 0):y + 9, max(x - 8, 0):x + 9] = -1
        U.sort(reverse=True)
        out = []
        for u in U:
            if all(np.hypot(u[1] - o[1], u[2] - o[2]) > 10 for o in out):
                out.append(u)
            if len(out) >= K:
                break
        if len(self.cache) > 600:
            self.cache.pop(next(iter(self.cache)))
        self.cache[k] = out
        return out

    def vet(self, a, b, SC):
        """Các vệt hợp lệ trong [a,b] xếp theo điểm·√dài giảm dần: [(xếp hạng, vệt, điểm tb, dời ròng)]."""
        D = {n: self.dinh(n, SC) for n in range(a, b + 1)}
        cnt = Counter((round(u[1] / 3), round(u[2] / 3)) for n in D for u in D[n])
        tinh = {k for k, c in cnt.items() if c >= max(0.4 * (b - a + 1), 6)}   # đỉnh đứng yên dai dẳng: ≥40% khung đoạn
        V, mo = [], []
        for n in range(a, b + 1):
            dung, moi = set(), []
            for v in mo:
                ln = v[-1]
                if n - ln[0] > 2:
                    V.append(v)
                    continue
                best = None
                for i, u in enumerate(D[n]):
                    if i in dung:
                        continue
                    if np.hypot(u[1] - ln[1], u[2] - ln[2]) <= LIEN * (n - ln[0]) and abs(u[3] - ln[3]) <= 0.041:
                        if best is None or u[0] > D[n][best][0]:
                            best = i
                if best is not None:
                    dung.add(best)
                    u = D[n][best]
                    v.append((n, u[1], u[2], u[3], u[0]))
                moi.append(v)
            for i, u in enumerate(D[n]):
                if i not in dung:
                    moi.append([(n, u[1], u[2], u[3], u[0])])
            mo = moi
        V += mo
        tot = []
        for v in V:
            if len(v) < L_MIN:
                continue
            P = np.array(v)
            d = P[:, 4].mean()
            rong = np.hypot(*(P[-1, 1:3] - P[0, 1:3]))
            if d >= TM and rong >= DICH and (round(P[:, 1].mean() / 3), round(P[:, 2].mean() / 3)) not in tinh:   # rung tại chỗ = đỉnh giả mép UI
                tot.append((d * np.sqrt(len(v)), v, d, rong))
        tot.sort(key=lambda t: -t[0])
        return tot

    def dai_co(self, a, b):
        k = [n for n in (a - 1, b + 1) if 0 <= n < self.N and self.f[n] < 3]
        s = np.median(self.vt[k, 2]) if k else 0.96
        return np.round(np.arange(max(0.8, s - 0.08), min(1.12, s + 0.081), 0.04), 2)

    def lap(self, a, b, kq):
        """Lấp đoạn [a,b] (khung trống), ghi vào kq {n: (x, y, s, điểm)}."""
        for _ in range(VONG):
            con = [n for n in range(a, b + 1) if n not in kq]
            if len(con) < MIN_DOAN:
                return
            g, st, pv = [], con[0], con[0]
            for n in con[1:] + [None]:
                if n is None or n != pv + 1:
                    g.append((st, pv))
                    st = n
                pv = n if n is not None else pv
            aa, bb = max(g, key=lambda t: t[1] - t[0])      # đoạn con liền dài nhất
            if bb - aa + 1 < MIN_DOAN:
                return
            tot = self.vet(aa, bb, self.dai_co(aa, bb))
            if not tot:
                return
            m = max(tot[0][1], key=lambda r: r[4])
            kq[m[0]] = m[1:]
            for huong, gioi in ((1, bb + 1), (-1, aa - 1)):
                for r in bam_tu_moc(self.khung, self.mau, m[1:4], m[0], huong, gioi, T_BAM, 8, 3, 400):
                    if r[0] not in kq or r[4] > kq[r[0]][3]:
                        kq[r[0]] = r[1:]


def lap_moc_giua(vt, khung, mau, dong_ho: DongHo | None = None) -> np.ndarray:
    """Trả vt mới: đoạn trống ≥ MIN_DOAN được lấp bằng vệt + bám, cờ 2."""
    m = MocGiuaDoan(vt, khung, mau, dong_ho)
    ra = vt.copy()
    for a, b in doan_trong(m.f >= 3):
        if b - a + 1 < MIN_DOAN:
            continue
        kq: dict = {}
        m.lap(a, b, kq)
        for n, r in kq.items():
            ra[n] = (r[0], r[1], r[2], 2)
    return ra
