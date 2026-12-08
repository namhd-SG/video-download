"""Nạp tài nguyên render từ `tai_nguyen/quy_dao/render/` (đường dẫn theo `Path(__file__)`, không đường cứng).

Chỉ mục có bản đồ render (`bd_<mục>.npz`): 7 mục khai bằng code (ho1, icon_A3, icon_A67, icon_A67_B3, icon_xanh_la, icon_lynix, icon_p_tim) + mục manifest có `co_render` (icon_mat_54, icon_khien_107) — khoá theo MỤC (icon_A67 và icon_A67_B3 khác npz).
KHÔNG có icon_A4 / learna: mục lạ ⇒ ValueError (phòng thủ chiều sâu ⇒ A4 không có tài nguyên render).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

from ..kho_muc import kho
from .ban_do import BanDo
from .logo_moi import LogoMoi

MUC_RENDER = ("ho1", "icon_A3", "icon_A67", "icon_A67_B3", "icon_xanh_la", "icon_lynix", "icon_p_tim", *(m.ten for m in kho() if m.co_render))
THU_MUC_RENDER = Path(__file__).resolve().parents[2] / "tai_nguyen" / "quy_dao" / "render"
DUONG_LOGO_MOI = THU_MUC_RENDER / "LOGO_vuong.png"
FPS_GOC_HO1 = 25.0  # fps video đã học bảng k_ho1 (cùng `ho1_pose.json`, xem thu_vien.fps_goc)
A_HANG_LOI, LOI = 0.2, 0.6  # tham số BanDo của mọi mục (đúng script v7: a>0,2 gán hằng = trung vị)


@lru_cache(maxsize=None)
def nap_ban_do(muc: str) -> BanDo:
    """BanDo (a 3 kênh TB, aC nguồn) của mục `muc`. Dùng chung 1 đối tượng ⇒ coi là chỉ-đọc."""
    if muc not in MUC_RENDER:
        raise ValueError(f"mục {muc!r} không có bản đồ render (chỉ {MUC_RENDER})")
    z = np.load(THU_MUC_RENDER / f"bd_{muc}.npz", allow_pickle=False)
    return BanDo(z["a"], z["aC"], a_hang_loi=A_HANG_LOI, loi=LOI)


def nap_logo_moi(canh: int, duc: float = 0.3) -> LogoMoi:
    return LogoMoi(canh, duc, DUONG_LOGO_MOI)


@lru_cache(maxsize=1)
def _bang_k_ho1() -> np.ndarray:
    """Bảng k(n) dày theo chỉ số khung ở FPS_GOC_HO1; khung không có trong bảng = 1,0."""
    d = {int(k): float(v) for k, v in json.loads((THU_MUC_RENDER / "k_ho1.json").read_text(encoding="utf-8")).items()}
    k = np.ones(max(d) + 1)
    for n, v in d.items():
        k[n] = v
    return k


def k_ho1_tai(n: int, fps: float, fps_goc: float = FPS_GOC_HO1) -> float:
    """Hệ số mờ dần/hiện dần logo cũ ho1 tại khung `n` của video `fps`: nội suy bảng theo THỜI GIAN (t = n/fps), ngoài bảng = 1,0."""
    if n < 0 or fps <= 0:
        raise ValueError(f"n={n}, fps={fps} không hợp lệ")
    k = _bang_k_ho1()
    x = n / fps * fps_goc
    return float(np.interp(x, np.arange(len(k)), k, right=1.0)) if x < len(k) - 1 else 1.0
