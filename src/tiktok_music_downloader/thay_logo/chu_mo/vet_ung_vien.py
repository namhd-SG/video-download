"""Ứng viên vị trí logo chữ mờ trong MỘT khung — nửa phân giải đa cỡ + chấm lại full-res (port `do_quy_dao_viterbi.ung_vien` của lab).

Điểm khớp CÓ DẤU: corr = (hp(f) ⋆ T) / (sqrt(hp(f)² ⋆ M)·‖T‖) × clip((C − nền cục bộ)/25, ±1)  (T = hp(alpha) mẫu, M = vùng chữ).
Cổng biên độ kA: logo bán trong suốt ⇒ kA ≈ ổn định; chữ đục (phụ đề, nhãn UI) cho kA lớn ⇒ loại.
Cổng phủ đục: phụ đề/nhãn đục = px rất sáng sát px rất tối; logo trong suốt không tự tạo cặp này (logo thật ≤0,009 vùng chữ, phụ đề 0,126–0,136).
Tham số cố định theo spike 08/12 (B4: phủ 87%, sai số p99 1,2px): dò bằng mẫu `do`, C=207, không dấu-px, không tanh."""
from __future__ import annotations

import cv2
import numpy as np

from .mo_hinh import Chu2

D = 2                       # hệ số nửa phân giải
C_DO = 207.0                # chiều nền của bộ dò
K_UNG_VIEN = 12
CO_DO = np.round(np.arange(0.84, 1.08, 0.04), 3)
KMIN, KMAX = 0.8, 3.6       # cổng biên độ kA
PHU_DUC = 0.04


def _hp(g):
    return g - cv2.GaussianBlur(g, (0, 0), 3 / D)


def _cat(ch: Chu2, s, dp):
    """Cửa sổ alpha cỡ s (canvas 400,400): (a cắt sát, tâm canvas so với góc trái-trên mẫu)."""
    ix, iy, al, _ = ch.hop2(400.0, 400.0, s)
    if dp > 1:
        al = cv2.resize(al, None, fx=1 / dp, fy=1 / dp, interpolation=cv2.INTER_AREA)
    ys, xs = np.where(al > 0.02)
    y0, y1, x0, x1 = ys.min() - 2, ys.max() + 3, xs.min() - 2, xs.max() + 3
    return al[y0:y1, x0:x1].astype(np.float32), ((400.0 - ix) / dp - x0, (400.0 - iy) / dp - y0)


class BoUngVien:
    """Mẫu nửa-res (T, M, off, TB) + full-res (TF, ox, oy, MF) từng cỡ — dựng một lần cho mỗi video."""

    def __init__(self, ch: Chu2):
        self.nua, self.day = [], {}
        for s in CO_DO:
            a, off = _cat(ch, s, D)
            M = (cv2.dilate((a > 0.03).astype(np.uint8), np.ones((3, 3))) > 0).astype(np.float32)
            T = _hp(a) * M
            T -= (T * M).sum() / M.sum() * M
            TB = T / (T ** 2).sum()                       # bình phương tối thiểu: biên độ A = Σ H·T / Σ T²
            self.nua.append((T / np.sqrt((T ** 2).sum()), M, off, TB))
            aF, (ox, oy) = _cat(ch, s, 1)
            self.day[float(s)] = (aF - cv2.GaussianBlur(aF, (0, 0), 1.5), ox, oy, cv2.dilate((aF > 0.03).astype(np.uint8), np.ones((5, 5))) > 0)

    def _nua_phan_giai(self, f):
        g = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), None, fx=1 / D, fy=1 / D, interpolation=cv2.INTER_AREA).astype(np.float32)
        H = _hp(g)
        H2 = H * H
        out = []
        for si, (T, M, off, TB) in enumerate(self.nua):
            th, tw = T.shape
            ax = (tw // 2, th // 2)
            num = cv2.filter2D(H, -1, T, anchor=ax, borderType=cv2.BORDER_CONSTANT)
            Amp = cv2.filter2D(H, -1, TB, anchor=ax, borderType=cv2.BORDER_CONSTANT)
            den = np.sqrt(np.maximum(cv2.filter2D(H2, -1, M, anchor=ax, borderType=cv2.BORDER_CONSTANT), 1e-3))
            nen = cv2.filter2D(g, -1, M / M.sum(), anchor=ax, borderType=cv2.BORDER_REPLICATE)
            dC = C_DO - nen
            S = num / den * np.clip(dC / 25.0, -1, 1)
            kA = Amp / np.where(np.abs(dC) < 8, np.sign(dC + 1e-6) * 8, dC)
            S = np.where((kA > KMIN) & (kA < KMAX), S, -1)
            S[:th // 2, :] = -1
            S[-(th - th // 2) + 1:, :] = -1
            S[:, :tw // 2] = -1
            S[:, -(tw - tw // 2) + 1:] = -1                 # chỉ vị trí mẫu nằm trọn trong khung
            ys, xs = np.where((S == cv2.dilate(S, np.ones((5, 5)))) & (S > 0.05))
            for y, x in zip(ys, xs):
                out.append((float(S[y, x]), (x - tw // 2 + off[0]) * D, (y - th // 2 + off[1]) * D, float(CO_DO[si])))
        out.sort(reverse=True)
        kq = []
        for o in out:                                       # NMS giữa các cỡ: cách nhau ≥8px
            if all(abs(o[1] - k[1]) > 8 or abs(o[2] - k[2]) > 8 for k in kq):
                kq.append(o)
            if len(kq) >= K_UNG_VIEN:
                break
        return kq

    def __call__(self, f):
        """[(điểm full-res, cx, cy, s, kA)] — đã qua cổng phủ đục."""
        kq = self._nua_phan_giai(f)
        if not kq:
            return []
        gF = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
        HF = gF - cv2.GaussianBlur(gF, (0, 0), 1.5)
        hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
        duc = ((gF > 225) | ((hsv[..., 2] > 225) & (hsv[..., 1] > 120))) & (cv2.dilate((gF < 45).astype(np.uint8), np.ones((5, 5))) > 0)
        moi = []
        for _, cx, cy, s in kq:
            TF, oxF, oyF, MF = self.day[s]
            th, tw = TF.shape
            x0, y0 = int(round(cx - oxF)) - 3, int(round(cy - oyF)) - 3
            if x0 < 0 or y0 < 0 or x0 + tw + 6 > HF.shape[1] or y0 + th + 6 > HF.shape[0]:
                continue
            dau = 1.0 if C_DO - gF[y0 + 3:y0 + 3 + th, x0 + 3:x0 + 3 + tw].mean() > 0 else -1.0
            _, mx, _, ml = cv2.minMaxLoc(cv2.matchTemplate(HF[y0:y0 + th + 6, x0:x0 + tw + 6], TF, cv2.TM_CCOEFF_NORMED) * dau)
            ya, xa = y0 + ml[1], x0 + ml[0]
            if (duc[ya:ya + th, xa:xa + tw] & MF).sum() / MF.sum() > PHU_DUC:
                continue
            Tz = TF - TF.mean()
            dC = C_DO - float(np.median(gF[ya:ya + th, xa:xa + tw]))
            dC = dC if abs(dC) > 8 else np.sign(dC + 1e-6) * 8
            kA = float((HF[ya:ya + th, xa:xa + tw] * Tz).sum() / (Tz * Tz).sum() / dC)
            moi.append((float(mx), xa + oxF, ya + oyF, s, kA))
        return moi
