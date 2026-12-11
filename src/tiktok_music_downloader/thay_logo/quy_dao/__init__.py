"""Nhánh QUỸ ĐẠO (v7) cho thay logo. `bong`: chạy bộ nhận, GHI NHẬT KÝ, KHÔNG đổi đầu ra (render vẫn là v2).

Cờ `THAY_LOGO_QUY_DAO` = `tat` (mặc định) | `bong` | `bat`. `bat` = nhận trước rồi `quyet_dinh.quyet_dinh_bat` chọn render_qd|v2|cho_nguoi
(P2: `render_quy_dao.render_quy_dao` cho 4 mục trong CAU_HINH; lỗi/quá ngân sách ⇒ v2, riêng A4 ⇒ cho_nguoi). Giá trị lạ đều coi như `tat`.
`danh_gia_bong` không bao giờ ném lỗi: lỗi ⇒ `qd_trang_thai = 'loi'`, video vẫn xong như v2.
"""
from __future__ import annotations

import json
import logging
import os
import time

import cv2
import numpy as np

from .kho_muc import kho

log = logging.getLogger(__name__)

TEN_CO = "THAY_LOGO_QUY_DAO"
Z_NGUONG, MAX_NGUONG = 16.0, 0.10
# Cổng tỉ số hạng nhì (cờ THAY_LOGO_CONG_TI_SO=1, mặc định TẮT): z dưới 16 vẫn đạt khi z ≥ Z_THAP_TI_SO VÀ z/z_thu2 ≥ TI_SO_HANG_NHI
# (cùng max ≥ MAX_NGUONG). Đo 11/12 trên 62 video độc nhất (cham-cong-ti-so.py): giả thô (bỏ logo thật rồi chọn lại) r ≤ 1,95 (A7);
# n100 z 14,52 / z2 4,84 ⇒ r 3,0. Rào (agy PHÁN R1): z2 chỉ tin được khi `ket` đủ N_LOGO_TI_SO logo khác nhau; mục phải có cấu hình
# kiểm nội dung (CAU_HINH) và ca đạt NHỜ vế tỉ số luôn qua cổng nội dung chặn (logo lạ trên quỹ đạo 1-logo: z2 rơi về nhiễu ⇒ r lớn giả).
TEN_CO_TI_SO = "THAY_LOGO_CONG_TI_SO"
Z_THAP_TI_SO, TI_SO_HANG_NHI, N_LOGO_TI_SO = 10.0, 2.5, 5
# allowlist v2 (USER-CHỐT 04/12 11:2x: đợt đầu = logo đã đạt test + A4): icon_A4/elip_a4 vào để `bong` đếm `khop` cho ROI-2.
# Khi có chế độ thay thật, A4 PHẢI thay đủ cả logo góc + nhãn đáy (đa logo) mới được bật. ho2 đục chờ nhánh Telea riêng.
# Mục khai bằng DỮ LIỆU (tai_nguyen/quy_dao/muc/*.json, kho_muc.py) tự vào allowlist/CAU_HINH/MUC_CHAN_LUON; ở đây chỉ còn mục khai bằng code.
KHO = kho()
ALLOWLIST = frozenset({"ho1", "icon_A3", "icon_A67", "icon_A4", "icon_xanh_la", "icon_lynix", "icon_p_tim", *(m.ten for m in KHO)})
QUY_DAO_LOAI: frozenset[str] = frozenset()
DUNG_SAI_TI_LE, CANH_NGAN_TOI_THIEU = 0.02, 360
FPS_TOI_THIEU, FPS_TOI_DA = 15.0, 61.0
LECH_BOX_PX = 80.0   # tâm box agy xa tư thế dự đoán hơn ngưỡng (toạ độ 720×1280) ⇒ "ngoài quỹ đạo"
# Cấu hình render quỹ đạo, khoá theo MỤC (icon_A67 và icon_A67_B3 cùng logo nhưng khác npz). `loai` mo = logo cũ bán trong suốt (gỡ đảo trộn);
# `can` = tham số `can_tu_the` (mặt nạ vuông|lõi, R px logo, canh_mep px chuẩn, dgs = ±góc, điểm tối thiểu, dịch tối đa so mô hình px chuẩn).
# icon_A4 KHÔNG có ở đây (ĐK ĐP-40): không cấu hình ⇒ không render được dù cổng sai. ho2 (đục) ngoài phạm vi P2.
_CAN_VUONG = dict(mat_na="vuong", R=4, canh_mep=100, dg=1.5, diem_min=0.3, dich_max=None)
_CAN_ICON = dict(mat_na="loi", R=5, canh_mep=80, dg=2.5, diem_min=0.45, dich_max=5.0)
CAU_HINH: dict[str, dict] = {
    "ho1": dict(loai="mo", canh_moi=111, duc=0.3, goc_bu=0.0, sm=0.0, cho_phep_bat=True, can_du_logo=("logo",), can=_CAN_VUONG),
    "icon_A3": dict(loai="mo", canh_moi=70, duc=0.3, goc_bu=45.0, sm=0.0, cho_phep_bat=True, can_du_logo=("logo",), can=_CAN_ICON),
    "icon_A67": dict(loai="mo", canh_moi=70, duc=0.3, goc_bu=45.0, sm=0.0, cho_phep_bat=True, can_du_logo=("logo",), can=_CAN_ICON),
    # icon vuông xanh lá (74/90/91): ô 115 px không xoay ⇒ canh_moi = canh_phu(115) = 150 (vùng đục 0,811·150 ≈ 122 phủ hết), mặt nạ căn vuông, không dịch quá 5 px.
    "icon_xanh_la": dict(loai="mo", canh_moi=150, duc=0.3, goc_bu=0.0, sm=0.0, cho_phep_bat=True, can_du_logo=("logo",),
                         can=dict(mat_na="vuong", R=4, canh_mep=100, dg=0.0, diem_min=0.3, dich_max=5.0)),
    # icon Lynix đỏ (61/100/81): ô ~72 px không xoay ⇒ canh_moi = canh_phu(72) = 97; 5 s cuối là màn kết không icon (thu_vien.DUOI_KET_GIAY).
    "icon_lynix": dict(loai="mo", canh_moi=97, duc=0.3, goc_bu=0.0, sm=0.0, cho_phep_bat=True, can_du_logo=("logo",),
                       can=dict(mat_na="vuong", R=4, canh_mep=100, dg=0.0, diem_min=0.3, dich_max=5.0)),
    # chữ P tím (82/83): 64×82 px không xoay ⇒ canh_moi = canh_phu(82) = 109 (vùng đục 0,811·109 ≈ 88 phủ hết), cả video có logo (không màn kết).
    "icon_p_tim": dict(loai="mo", canh_moi=109, duc=0.3, goc_bu=0.0, sm=0.0, cho_phep_bat=True, can_du_logo=("logo",),
                       can=dict(mat_na="vuong", R=4, canh_mep=100, dg=0.0, diem_min=0.3, dich_max=5.0)),
    # mục đo bằng scripts/them_muc_quy_dao.py (54, 107, 75, mat_76…): cấu hình + lý do nằm trong manifest muc/<mục>.json (kho_muc.py).
    **{m.ten: m.cau_hinh for m in KHO},
    # B3: logo cũ HIỆN DẦN ở ~10 khung đầu (k ước từng khung trên video dev B3, v7 `cong_B3_thu_vien.json:k_hien_dan`, fps 30; khung 0–1 chưa hiện ⇒ k=0 ⇒ không thay).
    # Chỉ 1 video dev ⇒ nợ: soi mắt ở R3 xem các ca B3 khác có cùng nhịp hiện dần không.
    "icon_A67_B3": dict(loai="mo", canh_moi=82, duc=0.3, goc_bu=45.0, sm=1.0, cho_phep_bat=True, can_du_logo=("logo",), can=_CAN_ICON,
                        k_dau={0: 0.0, 1: 0.0, 2: 0.089, 3: 0.124, 4: 0.255, 5: 0.158, 6: 0.546, 7: 0.295, 8: 0.34, 9: 0.884, 10: 1.0}, k_dau_fps=30.0),
}
TRANG_THAI = ("khop", "khong_khop", "ngoai_pham_vi_kho", "ngoai_pham_vi_fps", "ngoai_allowlist", "loi", "lech_noi_dung")
# Cổng kiểm NỘI DUNG (plan 261204-1606): luôn ĐO + ghi `qd_noi_dung` khi `khop` và mục có bản đồ; chỉ ĐỔI trạng thái ⇒ `lech_noi_dung`
# khi cờ này = 1 (ĐK ĐP-c7: đi bong ghi số trước, bật chặn là bước riêng ĐP gật). Lỗi trong cổng ⇒ coi như KHÔNG ĐẠT (không mở cửa khi hỏng).
TEN_CO_CHAN = "THAY_LOGO_CHAN_NOI_DUNG"
# Mục CHẶN LUÔN khi cổng không đạt, bất kể cờ: mục mới chưa qua bong, cổng lỗi = hỏng hình thấy được (lộ logo cũ ở màn kết / đè lên
# màn kết sạch — agy R1b Q1/Q2). Không đạt ⇒ `lech_noi_dung` ⇒ rơi v2 (an toàn).
MUC_CHAN_LUON: frozenset[str] = frozenset({"icon_lynix", "icon_p_tim", *(m.ten for m in KHO if m.chan_luon)})


def che_do() -> str:
    v = os.environ.get(TEN_CO, "tat").strip().lower()
    if v not in ("tat", "bong", "bat"):
        if v:
            log.warning("%s=%r không hỗ trợ (chỉ tat|bong|bat) ⇒ coi như tat", TEN_CO, v)
        return "tat"
    return v


def cong_ti_so() -> bool:
    return os.environ.get(TEN_CO_TI_SO, "").strip() == "1"


def chan_noi_dung() -> bool:
    return os.environ.get(TEN_CO_CHAN, "").strip() == "1"


def kiem_noi_dung_khop(video: str, best: dict, cot: dict, *, bat_buoc: bool = False) -> None:
    """Đo nội dung logo tại tư thế quỹ đạo ⇒ `cot['qd_noi_dung']` (JSON số đo + `dat`); (bat_buoc — ca đạt nhờ vế tỉ số — HOẶC cờ chặn bật HOẶC mục ∈ MUC_CHAN_LUON) và không đạt ⇒ `lech_noi_dung` (bong: thống kê nhận lynix phải gom cả trạng thái này). Không ném."""
    if best.get("muc") not in CAU_HINH:
        if bat_buoc:  # không có bản đồ kiểm nội dung ⇒ không chứng được ⇒ chặn (chon_ket_qua đã rào, đây là lưới thứ hai)
            cot["qd_trang_thai"] = "lech_noi_dung"
        return
    try:
        from .kiem_noi_dung import dat_noi_dung, do_noi_dung
        so = do_noi_dung(video, best)
        so["dat"] = dat_noi_dung(so)
    except Exception as e:  # noqa: BLE001 — hỏng ⇒ KHÔNG đạt (an toàn), ghi lý do
        log.warning("thay logo quỹ đạo: cổng nội dung lỗi %s: %s", type(e).__name__, e)
        so = {"dat": False, "loi": f"{type(e).__name__}: {e}"[:300]}
    cot["qd_noi_dung"] = json.dumps(so, ensure_ascii=False)
    if (bat_buoc or chan_noi_dung() or best.get("muc") in MUC_CHAN_LUON) and not so["dat"]:
        cot["qd_trang_thai"] = "lech_noi_dung"


def kiem_pham_vi(rong: int, cao: int, fps: float) -> str | None:
    """None nếu trong phạm vi; ngược lại trạng thái ngoài phạm vi. Quỹ đạo học trên 9:16 ⇒ tỷ lệ khác KHÔNG giãn méo.
    Giới hạn biết trước: clip 9:16 bọc viền đen vẫn lọt cổng tỷ lệ."""
    if rong <= 0 or cao <= 0 or abs(rong / cao - 9 / 16) > DUNG_SAI_TI_LE or min(rong, cao) < CANH_NGAN_TOI_THIEU:
        return "ngoai_pham_vi_kho"
    if not (FPS_TOI_THIEU <= fps <= FPS_TOI_DA):
        return "ngoai_pham_vi_fps"
    return None


def chon_ket_qua(ket: dict) -> dict:
    """Luật nhận: best = mục z cao nhất trên MỌI logo × quỹ đạo (logo anh em cùng quỹ đạo tự loại nhau), đạt khi z ≥ 16 & max ≥ 0,10
    (cờ THAY_LOGO_CONG_TI_SO=1: hoặc z ≥ 10 & z/z_thu2 ≥ 2,5 & max ≥ 0,10);
    rồi mới lọc allowlist/quỹ đạo loại ⇒ logo ngoài allowlist thắng thì `ngoai_allowlist` (không hạ xuống logo hạng 2).
    Trả {trang_thai, best (mục tốt nhất mọi logo), z_thu2 (z cao nhất của logo KHÁC best), nho_ti_so (đạt CHỈ nhờ vế tỉ số ⇒
    người gọi buộc qua cổng nội dung chặn)}."""
    if not ket:
        return {"trang_thai": "khong_khop", "best": None, "z_thu2": None, "nho_ti_so": False}
    best = max(ket.values(), key=lambda x: x["z"])
    khac = [x["z"] for x in ket.values() if x["logo"] != best["logo"]]
    z2 = max(khac) if khac else None
    dat = best["z"] >= Z_NGUONG and best["max"] >= MAX_NGUONG
    nho_ti_so = False
    if not dat and cong_ti_so():  # vế tỉ số: z vừa phải nhưng bỏ xa hạng nhì (logo KHÁC best); không có hạng nhì ⇒ không dùng vế này
        nho_ti_so = dat = (best["z"] >= Z_THAP_TI_SO and best["max"] >= MAX_NGUONG
                           and z2 is not None and z2 > 0 and best["z"] / z2 >= TI_SO_HANG_NHI
                           and len({x["logo"] for x in ket.values()}) >= N_LOGO_TI_SO
                           and best.get("muc", best["logo"]) in CAU_HINH)
    if not dat:
        tt = "khong_khop"
    elif best["logo"] not in ALLOWLIST or best["quy_dao"] in QUY_DAO_LOAI:
        tt = "ngoai_allowlist"
    else:
        tt = "khop"
    return {"trang_thai": tt, "best": best, "z_thu2": z2, "nho_ti_so": nho_ti_so}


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
                       qd_ket_qua=json.dumps({k: b[k] for k in ("logo", "muc", "quy_dao", "bien_the", "quay", "pha", "z", "max", "w", "g0") if k in b}, ensure_ascii=False))
            try:  # chỉ số phụ: hỏng thì None, không xoá kết quả nhận đã có
                cot["qd_box_ngoai_qd"] = ti_le_box_ngoai(b, r["bang"][b["bien_the"]], list(boxes), rong, cao)
            except Exception as e:  # noqa: BLE001
                log.warning("thay logo quỹ đạo (bong) qd_box_ngoai_qd lỗi %s: %s", type(e).__name__, e)
            if cot["qd_trang_thai"] == "khop":
                kiem_noi_dung_khop(video, b, cot, bat_buoc=ch["nho_ti_so"])
    except Exception as e:  # noqa: BLE001 — bong không được làm hỏng job
        log.warning("thay logo quỹ đạo (bong) lỗi %s: %s", type(e).__name__, e)
        cot["qd_trang_thai"] = "loi"
    finally:
        cot["qd_giay"] = round(time.time() - t0, 1)
    return cot
