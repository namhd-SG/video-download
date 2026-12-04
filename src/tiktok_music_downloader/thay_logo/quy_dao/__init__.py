"""Nhánh QUỸ ĐẠO (v7) cho thay logo. `bong`: chạy bộ nhận, GHI NHẬT KÝ, KHÔNG đổi đầu ra (render vẫn là v2).

Cờ `THAY_LOGO_QUY_DAO` = `tat` (mặc định) | `bong` | `bat`. `bat` = nhận trước rồi `quyet_dinh.quyet_dinh_bat` chọn render_qd|v2|cho_nguoi
(P0: chưa có render quỹ đạo ⇒ rơi v2, riêng A4 ⇒ cho_nguoi). Giá trị lạ đều coi như `tat`.
`danh_gia_bong` không bao giờ ném lỗi: lỗi ⇒ `qd_trang_thai = 'loi'`, video vẫn xong như v2.
"""
from __future__ import annotations

import json
import logging
import os
import time

import cv2
import numpy as np

log = logging.getLogger(__name__)

TEN_CO = "THAY_LOGO_QUY_DAO"
Z_NGUONG, MAX_NGUONG = 16.0, 0.10
# allowlist v2 (USER-CHỐT 04/12 11:2x: đợt đầu = logo đã đạt test + A4): icon_A4/elip_a4 vào để `bong` đếm `khop` cho ROI-2.
# Khi có chế độ thay thật, A4 PHẢI thay đủ cả logo góc + nhãn đáy (đa logo) mới được bật. ho2 đục chờ nhánh Telea riêng.
ALLOWLIST = frozenset({"ho1", "icon_A3", "icon_A67", "icon_A4"})
QUY_DAO_LOAI: frozenset[str] = frozenset()
DUNG_SAI_TI_LE, CANH_NGAN_TOI_THIEU = 0.02, 360
FPS_TOI_THIEU, FPS_TOI_DA = 15.0, 61.0
LECH_BOX_PX = 80.0   # tâm box agy xa tư thế dự đoán hơn ngưỡng (toạ độ 720×1280) ⇒ "ngoài quỹ đạo"
TRANG_THAI = ("khop", "khong_khop", "ngoai_pham_vi_kho", "ngoai_pham_vi_fps", "ngoai_allowlist", "loi")


def che_do() -> str:
    v = os.environ.get(TEN_CO, "tat").strip().lower()
    if v not in ("tat", "bong", "bat"):
        if v:
            log.warning("%s=%r không hỗ trợ (chỉ tat|bong|bat) ⇒ coi như tat", TEN_CO, v)
        return "tat"
    return v


def kiem_pham_vi(rong: int, cao: int, fps: float) -> str | None:
    """None nếu trong phạm vi; ngược lại trạng thái ngoài phạm vi. Quỹ đạo học trên 9:16 ⇒ tỷ lệ khác KHÔNG giãn méo.
    Giới hạn biết trước: clip 9:16 bọc viền đen vẫn lọt cổng tỷ lệ."""
    if rong <= 0 or cao <= 0 or abs(rong / cao - 9 / 16) > DUNG_SAI_TI_LE or min(rong, cao) < CANH_NGAN_TOI_THIEU:
        return "ngoai_pham_vi_kho"
    if not (FPS_TOI_THIEU <= fps <= FPS_TOI_DA):
        return "ngoai_pham_vi_fps"
    return None


def chon_ket_qua(ket: dict) -> dict:
    """Luật nhận: best = mục z cao nhất trên MỌI logo × quỹ đạo (logo anh em cùng quỹ đạo tự loại nhau), đạt khi z ≥ 16 & max ≥ 0,10;
    rồi mới lọc allowlist/quỹ đạo loại ⇒ logo ngoài allowlist thắng thì `ngoai_allowlist` (không hạ xuống logo hạng 2).
    Trả {trang_thai, best (mục tốt nhất mọi logo), z_thu2 (z cao nhất của logo KHÁC best)}."""
    if not ket:
        return {"trang_thai": "khong_khop", "best": None, "z_thu2": None}
    best = max(ket.values(), key=lambda x: x["z"])
    khac = [x["z"] for x in ket.values() if x["logo"] != best["logo"]]
    z2 = max(khac) if khac else None
    dat = best["z"] >= Z_NGUONG and best["max"] >= MAX_NGUONG
    if not dat:
        tt = "khong_khop"
    elif best["logo"] not in ALLOWLIST or best["quy_dao"] in QUY_DAO_LOAI:
        tt = "ngoai_allowlist"
    else:
        tt = "khop"
    return {"trang_thai": tt, "best": best, "z_thu2": z2}


def ti_le_box_ngoai(best: dict, bang_he_so, boxes, rong: int, cao: int) -> float | None:
    """Tỷ lệ box agy có tâm xa tư thế quỹ đạo dự đoán (> LECH_BOX_PX, toạ độ 720×1280) tại đúng khung của box."""
    agy = [b for b in boxes if getattr(b, "nguon", "agy") == "agy"]
    if not best or not agy:
        return None
    from .nhan import tu_the  # tránh import vòng khi chỉ dùng cờ
    bang, he_so = bang_he_so
    sx, sy = 720 / rong, 1280 / cao
    ngoai = 0
    for b in agy:
        p = tu_the(bang, np.array([b.khung * he_so], float))[best["pha"], 0]
        cx, cy = (b.x + b.w / 2) * sx, (b.y + b.h / 2) * sy
        ngoai += (not np.all(np.isfinite(p[:2]))) or float(np.hypot(cx - p[0], cy - p[1])) > LECH_BOX_PX
    return round(ngoai / len(agy), 3)


def danh_gia_bong(video: str, boxes=()) -> dict:
    """Chạy bộ nhận ở chế độ `bong` ⇒ dict cột `qd_*` cho `nhat_ky.cap_nhat_video`. Không ném lỗi."""
    t0 = time.time()
    cot: dict = {"qd_trang_thai": "loi"}
    try:
        ca = cv2.VideoCapture(video)
        try:
            rong, cao, fps = int(ca.get(cv2.CAP_PROP_FRAME_WIDTH)), int(ca.get(cv2.CAP_PROP_FRAME_HEIGHT)), float(ca.get(cv2.CAP_PROP_FPS) or 0)
        finally:
            ca.release()
        ngoai = kiem_pham_vi(rong, cao, fps)
        if ngoai:
            cot["qd_trang_thai"] = ngoai
            return cot
        from .nhan import K_SHIP, nhan
        r = nhan(video)
        cot.update(qd_n_mau=r["n_mau"], qd_seed=r["seed"])
        ch = chon_ket_qua(r["ket"])
        b = ch["best"]
        # ngưỡng z ≥ 16 chỉ đúng tại K_SHIP mẫu: giải mã hụt khung (header sai, file hỏng) ⇒ `loi`, vẫn ghi z/max để soi
        cot["qd_trang_thai"] = ch["trang_thai"] if r["n_mau"] >= K_SHIP else "loi"
        if b:
            cot.update(qd_z=b["z"], qd_max=b["max"], qd_z_thu2=ch["z_thu2"],
                       qd_ket_qua=json.dumps({k: b[k] for k in ("logo", "muc", "quy_dao", "bien_the", "quay", "pha", "z", "max")}, ensure_ascii=False))
            try:  # chỉ số phụ: hỏng thì None, không xoá kết quả nhận đã có
                cot["qd_box_ngoai_qd"] = ti_le_box_ngoai(b, r["bang"][b["bien_the"]], list(boxes), rong, cao)
            except Exception as e:  # noqa: BLE001
                log.warning("thay logo quỹ đạo (bong) qd_box_ngoai_qd lỗi %s: %s", type(e).__name__, e)
    except Exception as e:  # noqa: BLE001 — bong không được làm hỏng job
        log.warning("thay logo quỹ đạo (bong) lỗi %s: %s", type(e).__name__, e)
        cot["qd_trang_thai"] = "loi"
    finally:
        cot["qd_giay"] = round(time.time() - t0, 1)
    return cot
