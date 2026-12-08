"""Nhánh CHỮ MỜ BAY (logo chữ "Learna AI" mờ, trôi).

Cờ `THAY_LOGO_CHU` = `tat` (mặc định) | `bong` | `bat`; độc lập với `THAY_LOGO_QUY_DAO`; giá trị lạ ⇒ `tat`.
 - `bong`: chạy bộ nhận, GHI NHẬT KÝ `ch_*`, KHÔNG đổi đầu ra (render vẫn là v2).
 - `bat` (`bat.py`): nhận `khop` ⇒ dò vết + render che chữ (`chay_bat.py`); lỗi/không nhận/quá ngân sách/không có khung gỡ/logo mới bật-tắt
   ⇒ rơi v2 như cũ (`ch_quyet_dinh='v2'` + `ch_ly_do`). Bỏ cổng ROI-2/lô mù theo quyết định user 08/12 ("che được là chính").
`danh_gia`/`danh_gia_bong` không bao giờ ném lỗi: lỗi ⇒ `ch_trang_thai = 'loi'`, video vẫn xong như v2.
"""
from __future__ import annotations

import json
import logging
import os
import time

import cv2

log = logging.getLogger(__name__)

TEN_CO = "THAY_LOGO_CHU"
T_NHAN = 0.11525                 # ngưỡng S2 đóng băng từ GĐ1 (không đổi khi chưa nghiệm thu lại)
DUNG_SAI_TI_LE, CANH_NGAN_TOI_THIEU = 0.02, 360
TI_LE_KHO = (9 / 16, 4 / 5)      # learna gặp ở 9:16 và 4:5 (720×900, 360×450)
FPS_TOI_THIEU, FPS_TOI_DA = 23.0, 61.0
TRANG_THAI = ("khop", "khong_khop", "ngoai_pham_vi_kho", "ngoai_pham_vi_fps", "ngoai_allowlist", "bo_qua_quy_dao", "loi")


def che_do() -> str:
    v = os.environ.get(TEN_CO, "tat").strip().lower()
    if v not in ("tat", "bong", "bat"):
        if v:
            log.warning("%s=%r không hỗ trợ (chỉ tat|bong|bat) ⇒ coi như tat", TEN_CO, v)
        return "tat"
    return v


def kiem_pham_vi(rong: int, cao: int, fps: float) -> str | None:
    """None nếu trong phạm vi; ngược lại trạng thái ngoài phạm vi (plan §4.7)."""
    if rong <= 0 or cao <= 0 or min(rong, cao) < CANH_NGAN_TOI_THIEU or all(abs(rong / cao - r) > DUNG_SAI_TI_LE for r in TI_LE_KHO):
        return "ngoai_pham_vi_kho"
    if not (FPS_TOI_THIEU <= fps <= FPS_TOI_DA):
        return "ngoai_pham_vi_fps"
    return None


def chon_ket_qua(diem: float, doi_thu: dict[str, float]) -> str:
    """Luật nhận đã nghiệm thu: `khop` ⇔ S2 learna ≥ T VÀ không đối thủ nào ≥ S2 learna (luật 1 logo thắng).
    Đối thủ thắng (≥ T và ≥ learna) ⇒ `ngoai_allowlist`; còn lại ⇒ `khong_khop`."""
    dt_max = max(doi_thu.values()) if doi_thu else None
    if diem >= T_NHAN and not (dt_max is not None and dt_max >= diem):
        return "khop"
    if dt_max is not None and dt_max >= T_NHAN and dt_max >= diem:
        return "ngoai_allowlist"
    return "khong_khop"


def danh_gia_bong(video: str, qd_trang_thai: str | None = None) -> dict:
    """Chạy bộ nhận ở chế độ `bong` ⇒ dict cột `ch_*` cho `nhat_ky.cap_nhat_video`. Không ném lỗi."""
    return danh_gia(video, qd_trang_thai)[0]


def danh_gia(video: str, qd_trang_thai: str | None = None) -> tuple[dict, dict | None]:
    """Bộ nhận ⇒ (cột `ch_*`, kết quả thô của `nhan.nhan` | None). Không ném lỗi.
    `ch_box_ngoai` để trống: ngưỡng T_hop_le/T_cuc_bo (plan §4.5) chưa chốt từ dữ liệu."""
    t0 = time.time()
    cot: dict = {"ch_trang_thai": "loi"}
    r = None
    try:
        if qd_trang_thai == "khop":   # nhánh quỹ đạo đã nhận ⇒ không chạy chữ (plan §2)
            cot["ch_trang_thai"] = "bo_qua_quy_dao"
            return cot, None
        ca = cv2.VideoCapture(video)
        try:
            rong, cao, fps = int(ca.get(cv2.CAP_PROP_FRAME_WIDTH)), int(ca.get(cv2.CAP_PROP_FRAME_HEIGHT)), float(ca.get(cv2.CAP_PROP_FPS) or 0)
        finally:
            ca.release()
        ngoai = kiem_pham_vi(rong, cao, fps)
        if ngoai:
            cot["ch_trang_thai"] = ngoai
            return cot, None
        from .nhan import K_SHIP, nhan
        r = nhan(video)
        L = r["learna"]
        cot.update(ch_n_mau=r["n_mau"], ch_seed=r["seed"], ch_diem=round(L["s2"], 4), ch_diem_p75=round(L["bien_p75"], 4),
                   ch_ty_le_bien=round(L["ty_le_bien"], 4),
                   ch_muc=json.dumps({"logo": "learna", "C": L["C"], "s_p50": L["s_p50"], "lien": round(L["lien"], 3), "n_tinh": L["n_tinh"],
                                      "cham_tran": L["cham_tran"], "doi_thu": {k: round(v, 4) for k, v in r["doi_thu"].items()}},
                                     ensure_ascii=False))
        # ngưỡng T chỉ đúng với đủ K_SHIP mẫu: giải mã hụt khung ⇒ `loi`, vẫn ghi điểm để soi
        cot["ch_trang_thai"] = chon_ket_qua(L["s2"], r["doi_thu"]) if r["n_mau"] >= K_SHIP else "loi"
    except Exception as e:  # noqa: BLE001 — bong không được làm hỏng job
        log.warning("thay logo chữ mờ (nhận) lỗi %s: %s", type(e).__name__, e)
        cot["ch_trang_thai"] = "loi"
    finally:
        cot["ch_giay"] = round(time.time() - t0, 1)
    return cot, r
