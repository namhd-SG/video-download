"""Video A4 TỔNG HỢP cho test nhánh A4 (không dùng video khách): nền màu trôi + nhiễu ⇒ dán các lớp phủ A4 cũ từ CHÍNH tài nguyên repo
(mẫu góc/băng đục, icon bay a/aC theo quỹ đạo elip_a4, chữ bay a/aC theo bảng pha). Mỗi lớp bật/tắt được để thử thiếu vùng.
"""
from __future__ import annotations

import subprocess
from functools import lru_cache

import cv2
import numpy as np

from tiktok_music_downloader.thay_logo.quy_dao.a4.tai_nguyen_a4 import nap
from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_khung

BEST = {"logo": "icon_A4", "muc": "icon_A4", "quy_dao": "elip_a4", "bien_the": "elip_a4", "quay": "0", "pha": 0, "z": 50.0, "max": 0.3}


@lru_cache(maxsize=4)
def _luoi(rong: int, cao: int):
    return np.mgrid[0:cao, 0:rong].astype(np.float32) * (720 / rong)


def nen(i: int, rong=720, cao=1280, hat=0) -> np.ndarray:
    yy, xx = _luoi(rong, cao)
    b = 90 + 45 * np.sin((xx + 6 * i) / 53.0) * np.cos((yy - 4 * i) / 71.0) + 0.04 * yy
    g = 80 + 40 * np.cos((xx - 3 * i) / 67.0 + yy / 90.0)
    r = 100 + 35 * np.sin((yy + 5 * i) / 47.0)
    f = np.dstack([b, g, r]) + np.random.default_rng(hat * 100003 + i).normal(0, 3, (cao, rong, 3))
    return np.clip(f, 0, 255).astype(np.float32)


def _tron(f, a, aC, cx, cy, s):
    """J = aC + (1−a)·I, a/aC đặt tâm (cx, cy) khổ chuẩn, phóng s."""
    h, w = a.shape
    M = np.float32([[s, 0, cx * s - s * w / 2], [0, s, cy * s - s * h / 2]])
    sz = (f.shape[1], f.shape[0])
    A = cv2.warpAffine(a, M, sz)[..., None]
    return f * (1 - A) + cv2.warpAffine(aC, M, sz)


def _dan(f, m, s):
    sh = (round(m.mn.shape[1] * s), round(m.mn.shape[0] * s))
    bgr, mn = cv2.resize(m.bgr, sh, interpolation=cv2.INTER_AREA), cv2.resize(m.mn.astype(np.float32), sh) > 0.5
    x0, y0 = round(m.x0 * s), round(m.y0 * s)
    f[y0:y0 + sh[1], x0:x0 + sh[0]][mn] = bgr[mn]
    return f


def khung_a4(i: int, *, rong=720, cao=1280, goc=True, day=True, bay=True, chu=True, P=288, bang_chu=None, poses=None, hat=0,
             toi_tu=None) -> np.ndarray:
    """toi_tu: từ khung này là MÀN KẾT tối (nền ~6, không chữ bay; icon bay + 2 vùng tĩnh vẫn có — như video thật)."""
    tn = nap()
    s = rong / 720
    ket = toi_tu is not None and i >= toi_tu
    f = np.full((cao, rong, 3), 6, np.float32) if ket else nen(i, rong, cao, hat)
    if chu and not ket:
        b = bang_chu if bang_chu is not None else tn.bang_chu[P]
        x, y = b[i % len(b)]
        f = _tron(f, tn.chu_a, tn.chu_aC, x, y, s)
    if bay:
        p = poses[i] if poses is not None else tu_the_khung(BEST, i + 1, 30.0)[i]
        a = tn.bd_bay.a0
        f = _tron(f, a, np.asarray(tn.bd_bay.aC, np.float32), p[0], p[1], s)
    if goc:
        f = _dan(f, tn.goc, s)
    if day:
        f = _dan(f, tn.day, s)
    return np.clip(f, 0, 255).astype(np.uint8)


def ghi(duong: str, ffmpeg: str, n: int, *, fps=30.0, rong=720, cao=1280, **kw) -> str:
    """Ghi n khung (libx264 crf 12, gần không mất) ⇒ đường dẫn."""
    poses = tu_the_khung(BEST, n, fps) if kw.get("bay", True) else None
    p = subprocess.Popen([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{rong}x{cao}", "-r", str(fps), "-i", "-",
                          "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-pix_fmt", "yuv420p", duong], stdin=subprocess.PIPE)
    for i in range(n):
        p.stdin.write(khung_a4(i, rong=rong, cao=cao, poses=poses, **kw).tobytes())
    p.stdin.close()
    assert p.wait() == 0
    return duong
