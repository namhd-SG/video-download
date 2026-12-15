"""Render video theo QUỸ ĐẠO (R2 P2): mỗi khung có tư thế hữu hạn ⇒ GỠ logo cũ (đảo trộn, `BanDo.go`) + ĐÈ logo mới (`LogoMoi.de`) trên ROI;
khung không có tư thế hữu hạn (NaN ho1 / outro) ⇒ giữ nguyên từng điểm ảnh (luật tắt logo). Ống ffmpeg dùng chung với v2 (`render.mo_ong_ffmpeg`).

Tư thế = mô hình quỹ đạo (`tu_the_khung`); gỡ dùng tư thế CĂN lại từng khung (`can_tu_the`) khi tin được, ngược lại dùng mô hình; logo mới luôn đặt theo mô hình (mượt).
Ngân sách: kiểm đồng hồ tường mỗi 30 khung; quá ⇒ đóng ffmpeg, xoá file ra dở, ném `QuaNganSach` để nhánh gọi rơi v2.
Mọi lỗi ⇒ file ra dở bị xoá (không để v2 / người dùng gặp file hỏng). icon_A4 không có trong CAU_HINH ⇒ ValueError (A4 không bao giờ tới đây).
"""
from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np

from .. import render
from . import CAU_HINH
from .go_va_de import (k_ho1_tai, mat_na_loi, mat_na_vuong, mau_can, nap_ban_do, nap_logo_moi)
from .can_quy_dao import R_RONG, can_poses, do_lech
from .go_va_de.can_tu_the import can_tu_the, xam
from .tu_the_khung import so_khung_ket, tu_the_khung

CHU_KY_KIEM_NGAN_SACH = 30  # khung
SO_KHUNG_TOI_THIEU = 5


class QuaNganSach(Exception):
    """Đồng hồ tường vượt ngân sách giữa vòng render."""


class KiemSauTruot(Exception):
    """Sau gỡ logo cũ vẫn còn rõ (điểm khớp mẫu logo cũ cao) ⇒ bỏ bản ra, nhánh gọi rơi v2 (không giao video đè-lên-logo-cũ)."""


# Kiểm-sau (lô job 23, 15/12): đo điểm khớp mẫu logo cũ (thông cao, mặt nạ lõi) trên khung ĐÃ GỠ, chưa đè, mỗi CHU_KY_KIEM_SAU khung.
# Gỡ sạch ⇒ điểm ≈ nền (thấp); gỡ trượt chỗ / thiếu ⇒ mẫu cũ còn ⇒ điểm cao như trước gỡ. Hiệu chỉnh trên A3/A6/A7 test-261201 (xem PR).
CHU_KY_KIEM_SAU = 5
T_SOT = 0.45          # điểm khớp sau gỡ ≥ T_SOT ⇒ khung đó còn logo cũ
TI_SOT_MAX = 0.45     # > 45 % khung đo còn logo cũ ⇒ trượt (đo 15/12: sạch A3 0,21 · A6 0,10 · A7 0,00 · icon_xanh_la 74 0,28 (soát ảnh: sạch); lệch A6 0,61)
P50_MAX = 0.33        # trung vị điểm sót ≥ 0,33 ⇒ trượt (sạch A3 0,27 · A6 0,29 · A7 0,18; lệch A7 0,35 · A6 0,49)


class BoiCanh:
    """Đồ nạp một lần cho một mục: BanDo, LogoMoi, mẫu + mặt nạ căn, tham số `can_tu_the`."""

    def __init__(self, muc: str):
        self.muc, self.cfg = muc, CAU_HINH[muc]
        self.phu_kin = bool(self.cfg.get("phu_kin"))
        self.lm = nap_logo_moi(self.cfg["canh_moi"], self.cfg["duc"])
        self.giay_can = 0.0
        if self.phu_kin:  # phủ kín: không bản đồ, không căn, không gỡ
            self.bd = self.mau = self.mat_na = self.c = None
            return
        self.bd = nap_ban_do(muc)
        c = self.cfg["can"]
        self.mau = mau_can(self.bd)
        self.mat_na = mat_na_vuong(self.bd.S) if c["mat_na"] == "vuong" else mat_na_loi(self.bd)
        self.c = c

    def can(self, f, cx, cy, g):
        """(gx, gy, gg) để GỠ: tư thế căn nếu điểm ≥ ngưỡng và dịch ≤ dich_max (nếu có), ngược lại mô hình."""
        c = self.c
        t = time.perf_counter()
        try:
            cn = can_tu_the(xam(f), self.mau, self.mat_na, cx, cy, g, R=c["R"], dgs=np.arange(-c["dg"], c["dg"] + 0.01, 0.5),
                            canh_mep=c["canh_mep"], diem_min=c["diem_min"])
        finally:
            self.giay_can += time.perf_counter() - t
        if cn and (c["dich_max"] is None or np.hypot(cn[0] - cx, cn[1] - cy) <= c["dich_max"]):
            return cn[:3]
        return cx, cy, g


def k_khung(muc: str, i: int, fps: float) -> float:
    """Hệ số mờ dần/hiện dần logo CŨ tại khung i: ho1 theo bảng k_ho1 (nội suy theo thời gian); mục có `k_dau` (B3) theo bảng đầu video; còn lại 1,0."""
    if muc == "ho1":
        return k_ho1_tai(i, fps)
    cfg = CAU_HINH[muc]
    if "k_dau" in cfg:
        ks = sorted(cfg["k_dau"])
        return float(np.interp(i / fps * cfg["k_dau_fps"], ks, [cfg["k_dau"][k] for k in ks], right=1.0))
    return 1.0


def diem_sot(r: np.ndarray, p, ctx: BoiCanh) -> float | None:
    """Điểm khớp mẫu logo cũ trên khung đã gỡ `r`, dò RỘNG ±R_RONG quanh tư thế gỡ p (gỡ trượt chỗ ⇒ logo cũ nằm lệch, cửa hẹp không thấy).
    None: logo chạm mép / mục phủ kín."""
    if ctx.phu_kin:
        return None
    c = ctx.c
    th = can_tu_the(xam(r), ctx.mau, ctx.mat_na, *p, R=R_RONG, dgs=np.array([0.0]), canh_mep=c["canh_mep"], diem_min=-1.0)
    return None if th is None else th[3]


def thay_khung(f: np.ndarray, p, ctx: BoiCanh, k: float = 1.0, sot: list | None = None) -> tuple[np.ndarray, list[tuple[int, int, int, int]]]:
    """Một khung BGR uint8 + tư thế p=(cx,cy,g) ⇒ (khung mới, [ROI (y0,y1,x0,x1) đã đụng]). p không hữu hạn ⇒ (f nguyên, []): 0 px đổi.
    k ≤ 0 (logo cũ chưa hiện) cũng giữ nguyên. Mọi điểm ảnh ngoài các ROI trả về giữ nguyên."""
    if not np.all(np.isfinite(p)) or k <= 0:
        return f, []
    cx, cy, g = (float(v) for v in p)
    if ctx.phu_kin:  # ảnh kín xoay: dán đục ô thẳng (logo mới không xoay: góc 0), bỏ qua góc bảng
        o, _al, roi_de = ctx.lm.de(f, cx, cy, ctx.cfg["goc_bu"])
        return o, [roi_de] if roi_de[1] > roi_de[0] else []
    gx, gy, gg = ctx.can(f, cx, cy, g)
    r, _a, roi_go = ctx.bd.go(f, gx, gy, gg, k, ctx.cfg["sm"])
    if sot is not None and k >= 0.5:  # đo phần sót trên khung đã gỡ, chưa đè (logo mờ dần k<0,5 ⇒ mẫu yếu, bỏ qua)
        sot.append(diem_sot(r, (gx, gy, gg), ctx))
    o, _al, roi_de = ctx.lm.de(r, cx, cy, g + ctx.cfg["goc_bu"])
    return o, [x for x in (roi_go, roi_de) if x[1] > x[0]]


def _don(proc, dau_ra: str, hong: bool) -> str:
    """Đóng ống (kill nếu hỏng), trả stderr; hỏng ⇒ xoá file ra dở."""
    try:
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    if hong and proc.poll() is None:
        proc.kill()
    loi = proc.stderr.read().decode(errors="replace")
    rc = proc.wait()
    if hong or rc != 0:
        Path(dau_ra).unlink(missing_ok=True)
    if rc != 0 and not hong:
        raise RuntimeError(f"ffmpeg rc={rc}: {loi[-500:]}")
    return loi


def render_quy_dao(video: str, dau_ra: str, ffmpeg: str, best: dict, *, ngan_sach_giay: float | None = None,
                   luong: int = 2, crf: int = 18) -> dict:
    """Ghi `dau_ra` (H.264 + tiếng gốc) theo quỹ đạo `best` (kết quả nhận). Trả {so_khung, khung_thay, giay_render, giay_can_tu_the, logo, muc}.
    Lỗi ⇒ ValueError (mục lạ/video hỏng/n<5) | RuntimeError (ffmpeg) | QuaNganSach; mọi trường hợp xoá `dau_ra` dở."""
    muc = best.get("muc")
    if muc not in CAU_HINH or not CAU_HINH[muc]["cho_phep_bat"]:
        raise ValueError(f"mục {muc!r} không có cấu hình render quỹ đạo")
    t0 = time.monotonic()
    cap = cv2.VideoCapture(video)
    try:
        if not cap.isOpened():
            raise ValueError(f"không mở được video: {video}")
        W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps, n = cap.get(cv2.CAP_PROP_FPS) or 30.0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if n < SO_KHUNG_TOI_THIEU:
            raise ValueError(f"video {n} khung < {SO_KHUNG_TOI_THIEU}")
        ctx = BoiCanh(muc)
        poses = tu_the_khung(best, n, fps)
        tk_can = {"tin": False}
        if not ctx.phu_kin:  # căn quỹ đạo theo video: tư thế đã căn dùng cho CẢ gỡ lẫn đè
            het = (lambda: time.monotonic() - t0 > ngan_sach_giay) if ngan_sach_giay is not None else None
            lech, khung_do = do_lech(cap, poses, ctx, het_gio=het)
            so_do = int(sum(1 for j in range(0, n, 2) if j < len(poses) and np.all(np.isfinite(poses[j]))))
            poses, tk_can = can_poses(poses, lech, khung_do, so_do=so_do)
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        sot: list = []
        proc = render.mo_ong_ffmpeg(ffmpeg, video, dau_ra, W, H, fps, luong, crf)
        i, thay, hong, vo_ong = 0, 0, True, False
        try:
            while True:
                if i % CHU_KY_KIEM_NGAN_SACH == 0 and ngan_sach_giay is not None and time.monotonic() - t0 > ngan_sach_giay:
                    raise QuaNganSach(f"quá ngân sách {ngan_sach_giay:.0f}s ở khung {i}")
                ok, f = cap.read()
                if not ok:
                    break
                p = poses[i] if i < len(poses) else (np.nan,) * 3
                out, rois = thay_khung(f, p, ctx, k_khung(muc, i, fps), sot if i % CHU_KY_KIEM_SAU == 0 else None)
                thay += bool(rois)
                try:
                    proc.stdin.write(out.tobytes())
                except BrokenPipeError:  # ffmpeg chết sớm ⇒ lỗi thật lấy từ rc + stderr ở `_don`
                    vo_ong = True
                    break
                i += 1
            if i != n and not vo_ong and so_khung_ket(best, fps):
                # màn kết tính từ n (CAP_PROP_FRAME_COUNT): đọc được số khung khác ⇒ ranh màn kết lệch ⇒ bỏ bản ra (agy R1b Q1)
                raise ValueError(f"đọc {i} khung ≠ {n} khung khai báo, quỹ đạo có màn kết ⇒ không tin ranh")
            ks = kiem_sau(sot)
            if not ks["dat"]:
                raise KiemSauTruot(f"kiem_sau: {ks} · can {tk_can}")
            hong = False
        finally:
            _don(proc, dau_ra, hong)
    finally:
        cap.release()
    return {"so_khung": i, "khung_thay": thay, "giay_render": round(time.monotonic() - t0, 2),
            "giay_can_tu_the": round(ctx.giay_can, 2), "logo": best.get("logo"), "muc": muc, "can_quy_dao": tk_can, "kiem_sau": ks}


def kiem_sau(sot: list) -> dict:
    """Từ điểm sót các khung đo ⇒ {dat, n, ti_sot, p50, p90}. Không khung đo được (phủ kín / chạm mép hết) ⇒ đạt (không có gì để chấm)."""
    d = np.array([x for x in sot if x is not None], float)
    if not len(d):
        return {"dat": True, "n": 0}
    ti = float((d >= T_SOT).mean())
    p50 = float(np.median(d))
    return {"dat": ti <= TI_SOT_MAX and p50 < P50_MAX, "n": int(len(d)), "ti_sot": round(ti, 3),
            "p50": round(p50, 3), "p90": round(float(np.percentile(d, 90)), 3)}
