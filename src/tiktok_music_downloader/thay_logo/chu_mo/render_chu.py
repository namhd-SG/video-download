"""Render nhánh `bat`: gỡ chữ mờ (go_chu) + chắn mép + đè logo chữ mới tại tâm chữ cũ; cờ 3 giữ nguyên khung, cờ 6 chỉ đè.
Ống ffmpeg dùng chung v2 (`render.mo_ong_ffmpeg`, crf 16 như lab) + tiếng gốc copy. Ghi ra `dau_ra` (file tạm do nhánh gọi đặt tên);
quá ngân sách / lỗi ⇒ xoá file dở rồi ném lỗi."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from .. import render
from ..quy_dao.render_quy_dao import _don
from .chan_mep import chan_mep
from .go_chu import Logo, go2
from .mo_hinh import Chu2
from .ngan_sach import DongHo
from .uoc_k import la_go

CHU_KY_KIEM = 30   # khung
CRF = 16


def render_chu(video: str, dau_ra: str, ffmpeg: str, vt: np.ndarray, KK: np.ndarray, ch: Chu2, dong_ho: DongHo | None = None,
               luong: int = 2) -> dict:
    """Trả {so_khung, khung_go, khung_chi_de, khung_giu, khung_chu: {n: [{x,y,w,h}]}} (vùng logo cũ các khung gỡ, cho ảnh trước/sau)."""
    cap = cv2.VideoCapture(video)
    try:
        if not cap.isOpened():
            raise ValueError(f"không mở được video: {video}")
        W, H = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        rong = max(1, int(round(ch.rong)))
        logos: dict[int, Logo] = {}
        proc = render.mo_ong_ffmpeg(ffmpeg, video, dau_ra, W, H, fps, luong, CRF)
        n, go, de, giu, hong, khung_chu = 0, 0, 0, 0, True, {}
        vo_ong = False   # ffmpeg đóng stdin trước khi hết khung nguồn
        try:
            while True:
                if n % CHU_KY_KIEM == 0 and dong_ho:
                    dong_ho.kiem(f"(render khung {n})")
                ok, f = cap.read()
                if not ok:
                    break
                if n >= len(vt) or round(vt[n, 3]) == 3:   # chưa biết vị trí chữ: giữ nguyên khung
                    o, giu = f, giu + 1
                else:
                    cx, cy, sc, co = vt[n]
                    if la_go(co):
                        r, a = go2(ch, f, cx, cy, sc, KK[n])
                        o, go = chan_mep(f, r, a), go + 1
                        w_ = ch.rong * sc
                        khung_chu[n] = [{"x": int(cx + ch.cx * sc - w_ / 2), "y": int(cy + ch.cy * sc - ch.cao * sc / 2), "w": int(w_), "h": int(ch.cao * sc)}]
                    else:
                        o, de = f, de + 1                  # cờ 6: CHỈ ĐÈ để logo mới liền mặt
                    wl = int(round(rong * sc))
                    if wl not in logos:
                        logos[wl] = Logo(wl)
                    o = logos[wl].phu(o, cx + ch.cx * sc, cy + ch.cy * sc)
                try:
                    proc.stdin.write(o.tobytes())
                except BrokenPipeError:   # ffmpeg chết sớm ⇒ lỗi thật lấy từ rc + stderr ở `_don`
                    vo_ong = True
                    break
                n += 1
            hong = False
        finally:
            loi = _don(proc, dau_ra, hong)
        if vo_ong:   # rc=0 mà chưa nhận hết khung (review 08/12 #9) ⇒ file cụt: xoá, ném để nhánh gọi rơi v2
            Path(dau_ra).unlink(missing_ok=True)
            raise RuntimeError(f"ffmpeg đóng ống sớm ở khung {n} (rc=0): {loi[-300:]}")
    finally:
        cap.release()
    if n == 0:
        raise ValueError("không đọc được khung nào để render")
    return dict(so_khung=n, khung_go=go, khung_chi_de=de, khung_giu=giu, khung_chu=khung_chu)
