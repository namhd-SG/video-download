"""Nạp tài nguyên A4 RIÊNG (`tai_nguyen/quy_dao/a4/`, dựng bằng scripts/dung_a4_tai_nguyen.py), kiểm MANIFEST sha256 + phủ hình học.

Tách khỏi `tai_nguyen/quy_dao/render/` + `go_va_de.nap.MUC_RENDER` (agy R2b, PA1): nạp chung vẫn từ chối icon_A4.
Hỏng (thiếu tệp, lệch sha, logo mới không phủ hết lớp phủ cũ) ⇒ ValueError ⇒ nhánh A4 về cho_nguoi.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

from ..go_va_de import BanDo, LogoMoi, mat_na_loi, mau_can
from ..go_va_de.nap import A_HANG_LOI, LOI
from . import hang as H

THU_MUC = Path(__file__).resolve().parents[2] / "tai_nguyen" / "quy_dao" / "a4"
TEP = ("a4_icon_bay.npz", "a4_tinh_goc.png", "a4_tinh_day.png", "a4_bang_moi.png", "a4_chu.npz", "a4_chu_quy_dao.json")
NOI_PHU = 3          # lớp phủ cũ nới 3 px phải nằm trọn trong alpha ≥ 0,99 của logo mới
ALPHA_PHU = 0.99


class MauTinh(NamedTuple):
    bgr: np.ndarray      # (h, w, 3) float32 — mẫu lớp phủ cũ
    mn: np.ndarray       # (h, w) bool — điểm ảnh thuộc lớp phủ
    x0: int
    y0: int


class TaiNguyenA4(NamedTuple):
    bd_bay: BanDo
    mau_bay: np.ndarray            # mẫu căn icon bay (thông cao aC)
    mn_bay: np.ndarray
    goc: MauTinh
    day: MauTinh
    bang: np.ndarray               # (h, w, 4) float32 BGRA băng mới, góc trái-trên tại H.O_BANG
    chu_a: np.ndarray              # (30, 170) a chữ, tâm (85, 15)
    chu_aC: np.ndarray             # (30, 170, 3)
    bang_chu: dict                 # P ⇒ (P, 2) tâm chữ theo pha


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _mau_tinh(ten: str, hop) -> MauTinh:
    im = cv2.imread(str(THU_MUC / ten), cv2.IMREAD_UNCHANGED)
    if im is None or im.ndim != 3 or im.shape[2] != 4:
        raise ValueError(f"mẫu tĩnh hỏng: {ten}")
    return MauTinh(im[..., :3].astype(np.float32), im[..., 3] > 127, hop[0] - H.DEM, hop[1] - H.DEM)


def alpha_moi_720(bang: np.ndarray) -> np.ndarray:
    """Alpha (1280, 720) của logo mới ĐỤC ở 2 vùng tĩnh (góc + băng) trên khổ chuẩn."""
    al = np.zeros((1280, 720), np.float32)
    _o, a, (y0, y1, x0, x1) = LogoMoi(H.CANH_GOC, 1.0).de(np.zeros((1280, 720, 3), np.uint8), *H.TAM_GOC)
    al[y0:y1, x0:x1] = np.maximum(al[y0:y1, x0:x1], a)
    bx, by = H.O_BANG
    al[by:by + bang.shape[0], bx:bx + bang.shape[1]] = np.maximum(al[by:by + bang.shape[0], bx:bx + bang.shape[1]], bang[..., 3] / 255)
    return al


def px_ho(m: MauTinh, al: np.ndarray, noi: int = NOI_PHU) -> int:
    """Số điểm ảnh lớp phủ cũ (nới `noi` px) nằm ngoài alpha ≥ 0,99 của logo mới."""
    can = np.zeros((1280, 720), np.uint8)
    can[m.y0:m.y0 + m.mn.shape[0], m.x0:m.x0 + m.mn.shape[1]] = m.mn
    can = cv2.dilate(can, np.ones((2 * noi + 1,) * 2, np.uint8))
    return int(((can > 0) & (al < ALPHA_PHU)).sum())


@lru_cache(maxsize=1)
def nap() -> TaiNguyenA4:
    man = json.loads((THU_MUC / "MANIFEST.json").read_text(encoding="utf-8"))
    for t in TEP:
        if man.get(t) != _sha(THU_MUC / t):
            raise ValueError(f"tài nguyên A4 lệch MANIFEST: {t}")
    with np.load(THU_MUC / "a4_icon_bay.npz", allow_pickle=False) as z:
        bd = BanDo(z["a"], z["aC"], a_hang_loi=A_HANG_LOI, loi=LOI)
    with np.load(THU_MUC / "a4_chu.npz", allow_pickle=False) as z:
        chu_a, chu_aC = z["a"].astype(np.float32), z["aC"].astype(np.float32)
    bang = cv2.imread(str(THU_MUC / "a4_bang_moi.png"), cv2.IMREAD_UNCHANGED)
    if bang is None or bang.ndim != 3 or bang.shape[2] != 4:
        raise ValueError("a4_bang_moi.png hỏng")
    qd = json.loads((THU_MUC / "a4_chu_quy_dao.json").read_text(encoding="utf-8"))["P"]
    bang_chu = {int(P): np.asarray(v, np.float64) for P, v in qd.items()}
    if sorted(bang_chu) != sorted(H.CHU_KY_CHU) or any(v.shape != (P, 2) for P, v in bang_chu.items()):
        raise ValueError("a4_chu_quy_dao.json sai chu kỳ/cỡ")
    tn = TaiNguyenA4(bd, mau_can(bd), mat_na_loi(bd), _mau_tinh("a4_tinh_goc.png", H.HOP_GOC), _mau_tinh("a4_tinh_day.png", H.HOP_DAY),
                     bang.astype(np.float32), chu_a, chu_aC, bang_chu)
    al = alpha_moi_720(tn.bang)
    for ten, m in (("góc", tn.goc), ("băng", tn.day)):
        if (ho := px_ho(m, al)) > 0:   # phủ hình học: 0 px lớp phủ cũ hở ngoài logo mới (agy R1b L5)
            raise ValueError(f"logo mới không phủ hết lớp phủ cũ vùng {ten}: hở {ho} px")
    return tn
