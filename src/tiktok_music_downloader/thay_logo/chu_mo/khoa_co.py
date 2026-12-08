"""KHOÁ CỠ LOGO THEO ĐOẠN (port `loi/khoa_co_theo_doan.py` lab).

Bộ dò/bám chọn cỡ s TỪNG KHUNG trên lưới rời 0,04; cỡ thật nằm GIỮA hai mắt lưới (B4: 116 lần đổi cỡ) ⇒ logo mới thu phóng/nhấp nháy.
Luật: logo in sẵn trong một clip có MỘT cỡ; chỉ đổi khi sang clip khác ⇒ cỡ là hằng số theo đoạn.
 - Đoạn = khung liền (cờ ≠3, không nhảy vị trí >NHAY px). Đổi cỡ bền vững bên trong (≥TACH, hai phía nhất quán) ⇒ tách đoạn.
 - Cỡ đoạn = argmax đường cong NCC cộng dồn trên lưới mịn 0,01 (≤N_MAU khung tin cậy). Thiếu khung ⇒ mọi khung gỡ; vẫn thiếu ⇒ mượn đoạn kề.
 - Rồi tinh vị trí ở cỡ đã khoá (khung cờ 0–2): đỉnh NCC ±R px + parabol dưới px."""
from __future__ import annotations

import cv2
import numpy as np

from .dau_hp import hp_dau_px
from .ngan_sach import DongHo

LUOI = np.round(np.arange(0.70, 1.301, 0.01), 2)


def chia_doan(vt, nhay=12.0):
    """[(a, b)) các đoạn khung liền: cờ ≠3 và không nhảy tâm > nhay px giữa hai khung kề."""
    fo, D, a = np.round(vt[:, 3]), [], None
    for n in range(len(vt)):
        if fo[n] == 3:
            if a is not None:
                D.append((a, n))
                a = None
            continue
        if a is None:
            a = n
        elif np.hypot(*(vt[n, :2] - vt[n - 1, :2])) > nhay:
            D.append((a, n))
            a = n
    if a is not None:
        D.append((a, len(vt)))
    return D


def doi_co_trong_doan(vt, nhay=12.0):
    """Cổng: số lần cỡ đổi giữa hai khung kề CÙNG đoạn liền (phải = 0 sau khoá)."""
    return sum(int((np.abs(np.diff(vt[a:b, 2])) > 1e-6).sum()) for a, b in chia_doan(vt, nhay))


def _diem(H, mau, cx, cy, s, R):
    TF, ox, oy = mau(s)
    th, tw = TF.shape
    x0, y0 = int(round(cx - ox)) - R, int(round(cy - oy)) - R
    if x0 < 0 or y0 < 0 or x0 + tw + 2 * R > H.shape[1] or y0 + th + 2 * R > H.shape[0]:
        return None
    return cv2.matchTemplate(H[y0:y0 + th + 2 * R, x0:x0 + tw + 2 * R], TF, cv2.TM_CCOEFF_NORMED), x0 + ox, y0 + oy


def _duyet(video, can):
    """Đọc TUẦN TỰ (không giữ khung trong RAM), yield (n, khung) cho n thuộc tập can."""
    can = {int(n) for n in can}
    c = cv2.VideoCapture(video)
    try:
        n, m = 0, max(can) if can else -1
        while n <= m:
            if n in can:
                ok, f = c.read()
                if not ok:
                    break
                yield n, f
            elif not c.grab():
                break
            n += 1
    finally:
        c.release()


def _tinh_vi_tri(Rm, bx, by):
    """Đỉnh NCC + parabol dưới px ⇒ (nx, ny) hoặc None nếu đỉnh nằm ở biên cửa sổ."""
    _, _, _, (x, y) = cv2.minMaxLoc(Rm)
    if not (0 < x < Rm.shape[1] - 1 and 0 < y < Rm.shape[0] - 1):
        return None

    def pb(l, c_, r_):
        return 0.0 if (l - 2 * c_ + r_) >= 0 else float(np.clip(0.5 * (l - r_) / (l - 2 * c_ + r_), -0.5, 0.5))

    return bx + x + pb(Rm[y, x - 1], Rm[y, x], Rm[y, x + 1]), by + y + pb(Rm[y - 1, x], Rm[y, x], Rm[y + 1, x])


def khoa_co(vt, video, mau, C, n_mau=40, R=3, nhay=12.0, tach=0.02, it_nhat=8, dong_ho: DongHo | None = None):
    """Trả (vt mới, báo cáo). vt 4 cột (cx,cy,s,cờ); `mau` = MauChu của mô hình dò."""
    vt = vt.astype(np.float64).copy()
    fo = np.round(vt[:, 3])
    doan, mau_doan = chia_doan(vt, nhay), {}
    for a, b in doan:   # khung lấy mẫu: ưu tiên cờ 0/1, thiếu thì mọi khung gỡ (0,1,2,4,5)
        idx = [n for n in range(a, b) if fo[n] <= 1]
        if len(idx) < it_nhat:
            idx = [n for n in range(a, b) if fo[n] in (0, 1, 2, 4, 5)]
        mau_doan[(a, b)] = np.array(idx)[np.linspace(0, len(idx) - 1, min(n_mau, len(idx))).astype(int)] if len(idx) else np.array([], int)
    can = set(np.concatenate([x for x in mau_doan.values() if len(x)] or [np.array([], int)]).tolist())
    ROW = {}
    for n, f in _duyet(video, can):   # lượt 1: đường cong điểm theo cỡ mịn cho khung mẫu
        if dong_ho and len(ROW) % 10 == 0:
            dong_ho.kiem("(khoá cỡ)")
        Hn = hp_dau_px(f, C)
        ROW[n] = [np.nan if (r := _diem(Hn, mau, vt[n, 0], vt[n, 1], s_, R)) is None else float(r[0].max()) for s_ in LUOI]
    ket = []

    def xu_ly(a, b, idx, sau=0):
        idx = np.array([n for n in idx if n in ROW], int)
        S = np.array([ROW[n] for n in idx])
        if len(S) < 4 or np.all(np.isnan(S)):
            ket.append([a, b, np.nan, 0])
            return
        am = LUOI[np.nanargmax(np.where(np.isnan(S), -9, S), 1)]
        if sau < 3 and len(am) >= 2 * it_nhat:   # đổi cỡ bền vững bên trong đoạn (video ghép) ⇒ tách
            best = (0, 0, None)
            for j in range(it_nhat, len(am) - it_nhat + 1):
                m1, m2 = np.median(am[:j]), np.median(am[j:])
                d = round(abs(m1 - m2), 3)
                e = np.abs(am[:j] - m1).sum() + np.abs(am[j:] - m2).sum()
                if np.percentile(np.abs(am[:j] - m1), 80) <= 0.01 and np.percentile(np.abs(am[j:] - m2), 80) <= 0.01 and (d > best[0] or (d == best[0] and e < best[1])):
                    best = (d, e, j)
            if best[0] >= tach - 1e-9:
                j = best[2]
                s1, s2 = float(np.median(am[:j])), float(np.median(am[j:]))
                khe, dd = list(range(int(idx[j - 1]), int(idx[j]) + 1)), {}   # tinh biên TỪNG KHUNG giữa hai mẫu kề
                for n, f in _duyet(video, khe):
                    Hn = hp_dau_px(f, C)
                    p = [_diem(Hn, mau, vt[n, 0], vt[n, 1], round(s_, 2), R) for s_ in (s1, s2)]
                    if p[0] is not None and p[1] is not None:
                        dd[n] = float(p[0][0].max() - p[1][0].max())
                ks = [n for n in khe if n in dd]
                m = max(range(len(ks) + 1), key=lambda i: sum(dd[n] for n in ks[:i]) - sum(dd[n] for n in ks[i:])) if ks else 0
                m = ks[m] if m < len(ks) else int(idx[j])
                xu_ly(a, m, idx[:j], sau + 1)
                xu_ly(m, b, idx[j:], sau + 1)
                return
        ket.append([a, b, float(LUOI[np.nanargmax(np.nanmean(S, 0))]), len(S)])

    for a, b in doan:
        xu_ly(a, b, mau_doan[(a, b)])
    ket.sort(key=lambda x: x[0])
    co = [k for k in ket if np.isfinite(k[2])]
    for k in ket:   # đoạn thiếu dữ liệu ⇒ mượn cỡ đoạn kề gần nhất (theo thời gian)
        if not np.isfinite(k[2]) and co:
            k[2] = min(co, key=lambda x: min(abs(x[0] - k[1]), abs(k[0] - x[1])))[2]
    for a, b, s, _ in ket:
        if np.isfinite(s):
            vt[a:b, 2] = s
    doi_tam = []
    for n, f in _duyet(video, [n for n in range(len(vt)) if fo[n] <= 2]):   # lượt 2: tinh vị trí ở cỡ đã khoá
        r = _diem(hp_dau_px(f, C), mau, vt[n, 0], vt[n, 1], round(float(vt[n, 2]), 2), R)
        if r is None or (kq := _tinh_vi_tri(*r)) is None:
            continue
        doi_tam.append(np.hypot(kq[0] - vt[n, 0], kq[1] - vt[n, 1]))
        vt[n, 0], vt[n, 1] = kq
    bc = dict(doan=[dict(tu=int(a), den=int(b - 1), co=round(float(s), 2), mau=int(nm)) for a, b, s, nm in ket],
              doi_tam_p95=round(float(np.percentile(doi_tam, 95)), 3) if doi_tam else 0)
    return vt, bc
