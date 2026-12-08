"""Dò + bám logo CHỮ MỜ di động (bán trong suốt, xám C, a ≈ 0,2–0,4) trên nền bất kỳ — port lõi `loi/do_chu_mo.py` của lab.

Vật lý: f = nền + k·a·(C − nền). Chữ SÁNG hơn nền tối, TỐI hơn nền sáng hơn C; nền sáng ≈ C thì gần như vô hình.
 - hp_dau_px(): thông cao có dấu THEO TỪNG PX (dấu & độ tin = clip((C − nền cục bộ)/25, ±1)) + nén tanh. KHÁC `nhan.hp_co_dau` (bộ nhận).
 - do_cuc_bo(): NCC quanh (cx,cy) ±R px, cỡ s±0,04 ⇒ (điểm, cx, cy, s).
 - bam_tu_moc(): bám xuôi/ngược từ khung chắc tới khi trượt `dung` khung liền.
 - uoc_k(): hệ số hiện diện từng khung (logo đậm/nhạt dần).
Ngưỡng: điểm ≥ 0,25 khi bám (từ mốc)."""
from __future__ import annotations

import cv2
import numpy as np

Q_MAX_K = 3.0   # ngưỡng dư/tín hiệu của uoc_k; vượt ⇒ nan


def hp_dau_px(f, C=230.0, tanh=8.0):
    g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
    H = g - cv2.GaussianBlur(g, (0, 0), 1.5)
    dC = C - cv2.GaussianBlur(g, (0, 0), 6)
    if tanh > 0:
        H = tanh * np.tanh(H / tanh)
    return H * np.clip(dC / 25.0, -1, 1)


def do_cuc_bo(H, mau, cx, cy, s, R=8, co=(0.8, 1.12)):
    best = (-1.0, cx, cy, s)
    for s2 in (s - 0.04, s, s + 0.04):
        if not co[0] <= s2 <= co[1]:
            continue
        TF, ox, oy = mau(s2)
        th, tw = TF.shape
        x0, y0 = int(round(cx - ox)) - R, int(round(cy - oy)) - R
        if x0 < 0 or y0 < 0 or x0 + tw + 2 * R > H.shape[1] or y0 + th + 2 * R > H.shape[0]:
            continue
        Rm = cv2.matchTemplate(H[y0:y0 + th + 2 * R, x0:x0 + tw + 2 * R], TF, cv2.TM_CCOEFF_NORMED)
        _, mx, _, ml = cv2.minMaxLoc(Rm)
        if mx > best[0]:
            best = (float(mx), x0 + ml[0] + ox, y0 + ml[1] + oy, round(s2, 2))
    return best


def bam_tu_moc(lay_H, mau, moc_xys, n0, huong, gioi, T=0.25, R=8, dung=3, toi_da=400):
    """lay_H(n) → hp của khung n. Bám từ khung n0 (moc_xys=(cx,cy,s)) theo huong ±1 tới gioi (không gồm). Trả [(n,cx,cy,s,điểm)]."""
    cx, cy, s = moc_xys
    out, truot, n = [], 0, n0 + huong
    while n != gioi and len(out) < toi_da:
        d, x, y, s2 = do_cuc_bo(lay_H(n), mau, cx, cy, s, R)
        if d >= T:
            out.append((n, x, y, s2, d))
            cx, cy, s, truot = x, y, s2, 0
        else:
            truot += 1
            if truot >= dung:
                break
        n += huong
    return out


def uoc_k(f, a, yb, mt):
    """k: hp(Y_f) ≈ k·hp(yb − a·nền) trên vùng mt (nền = Telea quanh mt). a, yb (= a·C luma), mt cùng cỡ f. nan nếu không đủ tín hiệu.
    Nền gần màu C ⇒ X≈0, hồi quy phình k ⇒ q = rms(dư)/rms(X) > Q_MAX_K ⇒ nan (lab 01/12)."""
    if mt.sum() < 30:
        return float("nan")
    ys, xs = np.where(mt)
    y0, y1, x0, x1 = max(ys.min() - 12, 0), ys.max() + 13, max(xs.min() - 12, 0), xs.max() + 13
    fc = f[y0:y1, x0:x1]

    def Yc(im):
        return cv2.cvtColor(im, cv2.COLOR_BGR2YCrCb)[..., 0].astype(np.float32)

    Ih = Yc(cv2.inpaint(fc, cv2.dilate(mt[y0:y1, x0:x1].astype(np.uint8), np.ones((5, 5))), 5, cv2.INPAINT_TELEA))

    def hp(g):
        return g - cv2.GaussianBlur(g, (0, 0), 2.0)

    w = mt[y0:y1, x0:x1] > 0
    X = hp(yb[y0:y1, x0:x1] - a[y0:y1, x0:x1] * Ih)[w]
    Yh = hp(Yc(fc))[w]
    k = float((Yh * X).sum() / max((X * X).sum(), 1e-6))
    q = float(np.sqrt(((Yh - k * X) ** 2).mean()) / max(np.sqrt((X * X).mean()), 1e-6))
    return float("nan") if q > Q_MAX_K else k
