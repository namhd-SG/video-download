"""Cổng vào nhánh `THAY_LOGO_CHU=bat` cho `xu_ly_video`: nhận ⇒ (khop) dò vết + render ⇒ thay `dau_ra`; mọi lý do khác ⇒ để nguyên (v2).

Không bao giờ ném lỗi (trừ KeyboardInterrupt/SystemExit): lỗi/quá ngân sách/không đủ điều kiện ⇒ `ch_quyet_dinh='v2'` + `ch_ly_do`,
file tạm xoá, `dau_ra` của v2 giữ nguyên. Thành công: ghi file tạm rồi `os.replace` (nguyên tử) lên `dau_ra`."""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Callable

from . import danh_gia
from .chay_bat import KhongChe, chay_video
from .ngan_sach import DongHo, QuaNganSach

log = logging.getLogger(__name__)


def chay_bat(video: str, dau_ra: str, ffmpeg: str, qd_trang_thai: str | None, con_lai_giay: Callable[[], float],
             luong: int = 2, nguon_render: str | None = None) -> tuple[dict, dict | None]:
    """Trả (cột `ch_*`, khung_chu | None). khung_chu ≠ None ⇔ `dau_ra` đã là bản che chữ ({n: [{x,y,w,h}]} vùng logo cũ các khung gỡ).
    `con_lai_giay()` gọi SAU bộ nhận (nhận ăn ~80 s ngân sách chung)."""
    t0 = time.monotonic()
    cot, _ = danh_gia(video, qd_trang_thai)
    giay_nhan = cot.get("ch_giay")
    cot["ch_quyet_dinh"] = "v2"
    p = Path(dau_ra)
    tam = p.with_name(p.stem + ".chu" + p.suffix)
    khung_chu = None
    try:
        if cot["ch_trang_thai"] != "khop":
            cot["ch_ly_do"] = cot["ch_trang_thai"]
            return cot, None
        ngan = con_lai_giay()
        if ngan <= 0:
            cot["ch_ly_do"] = "qua_ngan_sach"
            return cot, None
        dh = DongHo(ngan)
        r = chay_video(video, str(tam), ffmpeg, dh, luong, nguon_render=nguon_render)
        giay = {"nhan": giay_nhan, **r["giay"]}
        moi = dict(ch_quyet_dinh="render_chu", ch_ly_do="", ch_giay_dinh_vi=round(sum(giay.get(k, 0) for k in ("dinh_vi", "lap", "khoa_co")), 1),
                   ch_giay_render=round(giay.get("uoc_k", 0) + giay.get("render", 0), 1), ch_so_khoang=len(r["khoa_co"]["doan"]),
                   ch_logo_da_thay=json.dumps({"giay": giay, "cong": r["cong"], "co_theo_doan": r["khoa_co"]["doan"], "k_p5_50_95": r["k_p5_50_95"],
                                               "khung_go": r["khung_go"], "khung_chi_de": r["khung_chi_de"], "khung_giu": r["khung_giu"]},
                                              ensure_ascii=False))
        os.replace(tam, dau_ra)   # bước CUỐI: sau đây không còn gì ném lỗi
        cot.update(moi)
        khung_chu = r["khung_chu"]
    except QuaNganSach as e:
        log.warning("thay logo chữ bat: %s ⇒ v2", e)
        cot["ch_ly_do"] = "qua_ngan_sach"
    except KhongChe as e:
        log.warning("thay logo chữ bat: không giao bản che (%s) ⇒ v2", e)
        cot["ch_ly_do"] = str(e)[:300]
    except Exception as e:  # noqa: BLE001 — nhánh chữ hỏng không được làm hỏng job: rơi v2
        log.warning("thay logo chữ bat: lỗi %s: %s ⇒ v2", type(e).__name__, e)
        cot["ch_ly_do"] = f"loi: {type(e).__name__}: {e}"[:300]
    finally:
        tam.unlink(missing_ok=True)
        cot["ch_giay"] = round(time.monotonic() - t0, 1)
    return cot, khung_chu
