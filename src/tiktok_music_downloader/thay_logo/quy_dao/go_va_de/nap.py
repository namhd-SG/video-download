"""Nạp tài nguyên render (stub)."""
from pathlib import Path

MUC_RENDER = ("ho1", "icon_A3", "icon_A67", "icon_A67_B3")
THU_MUC_RENDER = Path(__file__).resolve().parents[2] / "tai_nguyen" / "quy_dao" / "render"
DUONG_LOGO_MOI = THU_MUC_RENDER / "LOGO_vuong.png"


def nap_ban_do(muc):
    raise NotImplementedError


def k_ho1_tai(n, fps, fps_goc=25.0):
    raise NotImplementedError
