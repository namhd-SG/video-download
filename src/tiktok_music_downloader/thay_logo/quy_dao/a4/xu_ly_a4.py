"""Nhánh A4 CÁCH LY trong `xu_ly` (agy R1b L1): kiem_truoc → quyet_dinh_bat → render_a4 (file tạm) → kiem_sau → os.replace.

KHÔNG BAO GIỜ ném, KHÔNG gọi lõi v2 / render v2 / đè vết v2 / nhánh chữ: mọi lỗi, thiếu vùng, quá ngân sách ⇒ `cho_nguoi` (không file ra).
Một đồng hồ ngân sách cho trọn nhánh (`ngan_sach` giây từ lúc vào nhánh, L7).
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import NamedTuple

from ..quyet_dinh import TRANG_THAI_A4, _la_a4, quyet_dinh_bat
from . import hang as H

log = logging.getLogger(__name__)
TEN_CO_A4 = "THAY_LOGO_A4"   # "1" ⇒ bật nhánh A4 trong xu_ly; mặc định TẮT ⇒ A4 đi luồng chung như main (quyet_dinh_bat ⇒ cho_nguoi)
BIEN_KIEM_SAU = 0.35   # chừa ≥ 35 % ngân sách còn lại khi vào render cho kiem_sau (kiem_sau ≈ 1 lượt giải mã)


class QuaNganSachA4(Exception):
    pass


class KetA4(NamedTuple):
    ra: str | None       # = dau_ra khi render, None khi cho_nguoi
    quyet_dinh: str      # render_qd | cho_nguoi
    ly_do: str
    cot: dict            # cột qd_* bổ sung cho nhật ký
    khung: dict          # {i: [hộp icon bay]} cho ảnh trước/sau


def bat_a4() -> bool:
    return os.environ.get(TEN_CO_A4, "").strip() == "1"


def la_nhanh_a4(cot_qd: dict) -> bool:
    """Bộ nhận ra A4 (khop | ngoai_allowlist | lech_noi_dung) ⇒ đi nhánh cách ly. JSON hỏng ⇒ không (luồng chung tự về cho_nguoi/v2)."""
    try:
        best = json.loads(cot_qd.get("qd_ket_qua") or "null")
    except (TypeError, ValueError):
        return False
    return cot_qd.get("qd_trang_thai") in TRANG_THAI_A4 and _la_a4(best)


def xu_ly_a4(video: str, dau_ra: str, ffmpeg: str, cot_qd: dict, *, giay_video: float, ngan_sach: float,
             vet_cu: bool = False, box_tay: bool = False, mien_tay: bool = False, luong: int = 2) -> KetA4:
    t0 = time.monotonic()
    tam = str(Path(dau_ra).with_suffix(".a4.mp4"))
    so: dict = {"logo": H.LOGO, "muc": H.LOGO, "da_thay": []}

    def con_lai() -> float:
        return ngan_sach - (time.monotonic() - t0)

    def han():
        if con_lai() <= 0:
            raise QuaNganSachA4(f"quá ngân sách {ngan_sach:.0f}s")

    def ket(quyet_dinh: str, ly_do: str, ra=None, khung=None) -> KetA4:
        cot = {"qd_quyet_dinh": quyet_dinh, "qd_ly_do": ly_do[:300], "qd_logo_da_thay": json.dumps(so, ensure_ascii=False, default=str)[:20000]}
        if ra:
            cot["qd_giay_render"] = round(time.monotonic() - t0, 2)
        return KetA4(ra, quyet_dinh, ly_do, cot, khung or {})

    try:
        best = json.loads(cot_qd["qd_ket_qua"])
        tt = cot_qd.get("qd_trang_thai")
        kw = dict(giay_video=giay_video, vet_cu=vet_cu, box_tay=box_tay, mien_tay=mien_tay, co_render_qd=True)
        q0 = quyet_dinh_bat(tt, best, con_lai_giay=ngan_sach, da_thay=H.CAC_VUNG, **kw)   # cổng khác hỏng ⇒ khỏi tốn kiem_truoc
        if q0.quyet_dinh != "render_qd":
            return ket("cho_nguoi", q0.ly_do)
        from .kiem import kiem_sau, kiem_truoc
        from .render_a4 import render_a4
        kt = kiem_truoc(video, best, han)
        so.update(kiem_truoc={k: kt[k] for k in ("ly_do", "dich", "man_ket_tu", "so_khung", "so")},
                  chu={k: kt["chu"][k] for k in ("P", "pha", "ti_le", "ti_le_khac", "n_tot")}, n_chu_ro=len(kt["chu"]["khung_ro"]))
        so["da_thay"] = ["icon_bay", *kt["da_thay"]] if tt == "khop" else list(kt["da_thay"])
        q = quyet_dinh_bat(tt, best, con_lai_giay=ngan_sach, da_thay=so["da_thay"], **kw)
        if q.quyet_dinh != "render_qd":
            return ket("cho_nguoi", q.ly_do + ": thiếu " + ",".join(v for v in H.CAC_VUNG if v not in so["da_thay"]))
        try:
            han_render = con_lai() * (1 - BIEN_KIEM_SAU)
            t_r = time.monotonic()

            def han_r():
                if time.monotonic() - t_r > han_render:
                    raise QuaNganSachA4(f"render quá {han_render:.0f}s")
            r = render_a4(video, tam, ffmpeg, best, kt, han=han_r, luong=luong)
            so.update(render={k: r[k] for k in ("so_khung", "khung_bay", "khung_chu", "giay_render")})
            ks = kiem_sau(tam, best, kt, han)
            so["kiem_sau"] = ks["so"]
            if not ks["dat"]:
                return ket("cho_nguoi", "a4_kiem_sau: " + ks["ly_do"])
            os.replace(tam, dau_ra)
        finally:
            Path(tam).unlink(missing_ok=True)
        return ket("render_qd", "a4_du_4_vung", ra=dau_ra, khung=r["khung"])
    except QuaNganSachA4 as e:
        log.warning("thay logo A4: %s ⇒ cho_nguoi", e)
        return ket("cho_nguoi", f"a4_qua_ngan_sach: {e}")
    except Exception as e:  # noqa: BLE001 — A4 hỏng ⇒ chờ người, không bao giờ rơi v2, không làm hỏng job
        log.warning("thay logo A4: lỗi %s: %s ⇒ cho_nguoi", type(e).__name__, e)
        return ket("cho_nguoi", f"a4_loi: {type(e).__name__}: {e}")
