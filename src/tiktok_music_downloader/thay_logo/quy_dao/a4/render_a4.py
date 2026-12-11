"""Render A4 MỘT lượt đọc/ghi: mỗi khung gỡ icon bay (chừa hộp băng) → gỡ chữ bay → đè khỉ mờ 0,3 → đè ĐỤC icon góc + băng mới (trên cùng).

Ghi ra `tam` (file tạm do nhánh gọi đặt); hỏng/ống vỡ/đọc thiếu khung/quá ngân sách ⇒ xoá `tam` rồi ném. Ống ffmpeg dùng chung (`render.mo_ong_ffmpeg`).
"""
from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np

from ... import render
from ..go_va_de import LogoMoi
from ..go_va_de.can_tu_the import can_tu_the, xam
from ..go_va_de.khung import he_so
from ..render_quy_dao import SO_KHUNG_TOI_THIEU, _don
from ..tu_the_khung import tu_the_khung
from . import hang as H
from .chu_bay import NGUONG_DO, can_chu, go_chu, mau_do, vi_tri
from .kiem import _trong_bang
from .tai_nguyen_a4 import TaiNguyenA4, nap
from .vung_tinh import DeTinh

CHU_KY_KIEM, CRF = 30, 18


class BoiCanhA4:
    def __init__(self, tn: TaiNguyenA4, kt: dict):
        self.tn, self.kt = tn, kt
        self.lm_bay = LogoMoi(H.CANH_BAY, H.DUC_BAY)
        self.de_tinh = DeTinh(tn)
        self.md = mau_do(tn)
        self.co_chu = "chu_bay" in kt["da_thay"]
        self.dgs = np.zeros(1)
        self.n_chu = 0   # số khung đã gỡ chữ

    def can_bay(self, f, cx, cy):
        c = H.CAN_BAY
        cn = can_tu_the(xam(f), self.tn.mau_bay, self.tn.mn_bay, cx, cy, 0.0, R=c["R"], dgs=self.dgs, canh_mep=c["canh_mep"], diem_min=c["diem_min"])
        if cn and np.hypot(cn[0] - cx, cn[1] - cy) <= c["dich_max"]:
            return cn[0], cn[1]
        return cx, cy

    def khung(self, f: np.ndarray, i: int, p) -> tuple[np.ndarray, dict | None]:
        """Một khung ⇒ (khung mới, hộp icon bay {x,y,w,h} khung thật | None)."""
        Hh, W = f.shape[:2]
        sx, sy, s = he_so(Hh, W)
        r, hop = f, None
        bay = bool(np.all(np.isfinite(p[:2])))
        if bay:
            cx, cy = float(p[0]), float(p[1])
            gx, gy = (cx, cy) if _trong_bang(cx, cy) else self.can_bay(f, cx, cy)
            r, _a, _roi = self.tn.bd_bay.go(f, gx, gy, 0.0)
            x, y, w, h = H.HOP_DAY   # icon nằm DƯỚI băng: giữ nguyên điểm ảnh gốc trong hộp băng nới 3 px (băng mới đè lên sau)
            ya, yb = max(0, int((y - H.NOI_BANG) * sy)), min(Hh, int(np.ceil((y + h + H.NOI_BANG) * sy)))
            xa, xb = max(0, int((x - H.NOI_BANG) * sx)), min(W, int(np.ceil((x + w + H.NOI_BANG) * sx)))
            if r is not f:
                r[ya:yb, xa:xb] = f[ya:yb, xa:xb]
            nua = self.tn.bd_bay.S * s / 2
            hop = {"x": int(cx * sx - nua), "y": int(cy * sy - nua), "w": int(2 * nua), "h": int(2 * nua)}
        if self.co_chu and i < self.kt["man_ket_tu"]:
            ck = self.kt["chu"]
            ux, uy = vi_tri(self.tn, ck["P"], ck["pha"], i)
            vx, vy, v = can_chu(r, self.md, ux, uy)
            r, _roi = go_chu(r, self.tn, *((vx, vy) if v >= NGUONG_DO else (ux, uy)))
            self.n_chu += 1
        if bay:
            r, _al, _roi = self.lm_bay.de(r, float(p[0]), float(p[1]), 0.0)
        return self.de_tinh(r), hop


def render_a4(video: str, tam: str, ffmpeg: str, best: dict, kt: dict, *, han=None, luong: int = 2) -> dict:
    """Ghi `tam`. Trả {so_khung, khung_bay, khung_chu, giay_render, khung: {i: [hộp icon bay]}} (khung = cho ảnh trước/sau)."""
    t0 = time.monotonic()
    tn = nap()
    cap = cv2.VideoCapture(video)
    try:
        if not cap.isOpened():
            raise ValueError(f"không mở được video: {video}")
        W, Hh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps, n = cap.get(cv2.CAP_PROP_FPS) or 30.0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if n < SO_KHUNG_TOI_THIEU:
            raise ValueError(f"video {n} khung < {SO_KHUNG_TOI_THIEU}")
        ctx = BoiCanhA4(tn, kt)
        poses = tu_the_khung(best, n, fps)
        proc = render.mo_ong_ffmpeg(ffmpeg, video, tam, W, Hh, fps, luong, CRF)
        i, nb, hong, vo_ong, khung = 0, 0, True, False, {}
        try:
            while True:
                if han is not None and i % CHU_KY_KIEM == 0:
                    han()
                ok, f = cap.read()
                if not ok:
                    break
                out, hop = ctx.khung(f, i, poses[i] if i < n else (np.nan,) * 3)
                if hop:
                    nb += 1
                    khung[i] = [hop]
                try:
                    proc.stdin.write(out.tobytes())
                except BrokenPipeError:
                    vo_ong = True
                    break
                i += 1
            hong = vo_ong or i < SO_KHUNG_TOI_THIEU or i != n or i != kt["so_khung"]
            if hong:
                raise RuntimeError(f"A4 render hỏng: vo_ong={vo_ong} đọc {i} khung, khai báo {n}, kiem_truoc {kt['so_khung']}")
        finally:
            _don(proc, tam, hong)
    finally:
        cap.release()
    if not Path(tam).exists():
        raise RuntimeError("A4 render không ra file")
    return {"so_khung": i, "khung_bay": nb, "khung_chu": ctx.n_chu, "giay_render": round(time.monotonic() - t0, 2), "khung": khung}
