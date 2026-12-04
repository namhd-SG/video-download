"""R3 (P3 plan R2) — ẢNH THỬ ở chế độ `bong`: với video `khop` thuộc CAU_HINH, thay thử ≤3 khung lẻ bằng `render_quy_dao.thay_khung`
(KHÔNG ffmpeg, KHÔNG render cả video) rồi lưu crop ROI quanh logo trước/sau (jpg) để người soi mắt trước khi bàn bật `bat`.
Không đụng `dau_ra`, không đổi `qd_trang_thai`.

`anh_thu` KHÔNG BAO GIỜ ném: lỗi ⇒ cột `qd_anh_thu_ly_do`, không để file dở (mỗi cặp trước/sau lưu đủ hoặc xoá cả cặp).
Cột trả về (khớp `nhat_ky`): `qd_anh_thu_duong_dan` (JSON [[truoc, sau], …] hoặc None), `qd_anh_thu_ms_khung` (ms/khung TRUNG BÌNH của `thay_khung`),
`qd_anh_thu_uoc_giay_render` (= ms_khung × số khung của video / 1000 — chỉ là ƯỚC phần thay logo; CHƯA gồm giải mã/mã hoá ffmpeg, vì không chạy ffmpeg),
`qd_anh_thu_ly_do` (None = trọn vẹn | 'ngoai_cau_hinh' | 'khong_mo_video' | 'video_ngan' | 'khong_khung_hop_le' | 'doc_khung' | 'imwrite' | 'khong_roi' | 'qua_ngan_sach' | 'loi: …').
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import cv2
import numpy as np

from . import CAU_HINH
from .render_quy_dao import SO_KHUNG_TOI_THIEU, BoiCanh, k_khung, thay_khung
from .tu_the_khung import tu_the_khung

log = logging.getLogger(__name__)
SO_CAP_TOI_DA = 3
MUC_TIEU = (0.25, 0.5, 0.75)  # rải theo tỉ lệ độ dài video
DEM_ROI_PX = 24               # đệm quanh ROI, khổ chuẩn 720 (nhân W/720 khi lưu)
CHU_KY_KIEM_TRAN = 30         # khung grab giữa hai lần kiểm đồng hồ
CHAT_LUONG_JPG = 90


class _QuaNganSach(Exception):
    pass


class _LoiDoc(Exception):
    pass


def _cot(duong_dan=None, ms=None, uoc=None, ly_do=None) -> dict:
    return {"qd_anh_thu_duong_dan": json.dumps(duong_dan) if duong_dan else None, "qd_anh_thu_ms_khung": ms,
            "qd_anh_thu_uoc_giay_render": uoc, "qd_anh_thu_ly_do": ly_do}


def chon_khung(muc: str, poses: np.ndarray, n: int, fps: float) -> list[int]:
    """≤3 chỉ số khung CÓ tư thế hữu hạn và k > 0 (loại NaN/outro, B3 khung chưa hiện logo), mỗi mục tiêu 25/50/75% lấy khung hợp lệ gần nhất chưa chọn."""
    hop = [i for i in range(min(n, len(poses))) if np.all(np.isfinite(poses[i])) and k_khung(muc, i, fps) > 0]
    chon: list[int] = []
    for t in MUC_TIEU:
        con = [i for i in hop if i not in chon]
        if con:
            chon.append(min(con, key=lambda i: abs(i - t * n)))
    return sorted(chon)


def _doc_khung(cap, can: list[int], het_gio) -> dict[int, np.ndarray]:
    """Đọc TUẦN TỰ tới từng khung đích (không seek: VFR/keyframe làm seek lệch) ⇒ cùng một khung cho trước và sau."""
    kq, i = {}, 0
    for dich in can:
        while i <= dich:
            if i % CHU_KY_KIEM_TRAN == 0 and het_gio():
                raise _QuaNganSach()
            if not cap.grab():
                raise _LoiDoc(f"không đọc được khung {i}")
            i += 1
        ok, f = cap.retrieve()
        if not ok or f is None:
            raise _LoiDoc(f"không giải mã được khung {dich}")
        kq[dich] = f
    return kq


def _crop(rois, f_truoc, f_sau):
    """Crop CÙNG hộp (hợp các ROI + đệm) từ khung trước và sau."""
    H, W = f_truoc.shape[:2]
    d = max(1, round(DEM_ROI_PX * W / 720))
    y0, y1 = max(0, min(r[0] for r in rois) - d), min(H, max(r[1] for r in rois) + d)
    x0, x1 = max(0, min(r[2] for r in rois) - d), min(W, max(r[3] for r in rois) + d)
    return f_truoc[y0:y1, x0:x1], f_sau[y0:y1, x0:x1]


def _luu_cap(truoc: Path, sau: Path, a: np.ndarray, b: np.ndarray) -> bool:
    """Lưu đủ cả cặp hoặc không file nào."""
    try:
        ok = all(cv2.imwrite(str(p), im, [cv2.IMWRITE_JPEG_QUALITY, CHAT_LUONG_JPG]) for p, im in ((truoc, a), (sau, b)))
    except Exception:  # noqa: BLE001 — ghi hỏng nửa chừng vẫn phải dọn
        ok = False
        log.warning("thay logo ảnh thử: imwrite ném lỗi", exc_info=True)
    if not ok:
        truoc.unlink(missing_ok=True)
        sau.unlink(missing_ok=True)
    return ok


def _xoa_anh_cu(thu_muc: Path) -> None:
    """Chạy lại cùng video: không để cặp lượt trước (có thể nhiều hơn lượt này). Không tạo thư mục; không bao giờ ném."""
    try:
        for cu in thu_muc.glob("anh_thu_*.jpg"):
            cu.unlink(missing_ok=True)
    except OSError:
        log.warning("thay logo ảnh thử: không dọn được ảnh cũ ở %s", thu_muc, exc_info=True)


def anh_thu(video: str, best: dict | None, thu_muc, *, tran_giay: float = 20.0) -> dict:
    """Xem docstring module. `best` = kết quả nhận (`qd_ket_qua` đã parse). `tran_giay` = trần đồng hồ tường cho cả đọc + thay; quá ⇒ giữ các cặp đủ."""
    muc = (best or {}).get("muc")
    thu_muc = Path(thu_muc)
    _xoa_anh_cu(thu_muc)  # trước mọi lối thoát sớm
    if muc not in CAU_HINH:  # A4 (và mục lạ) KHÔNG BAO GIỜ tới đây: không cấu hình ⇒ không render thử
        return _cot(ly_do="ngoai_cau_hinh")
    t0 = time.monotonic()
    het_gio = lambda: time.monotonic() - t0 > tran_giay  # noqa: E731
    cap_ok, ms, ly_do, n = [], [], None, 0
    cap = None
    try:
        cap = cv2.VideoCapture(video)
        if not cap.isOpened():
            return _cot(ly_do="khong_mo_video")
        n, fps = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), float(cap.get(cv2.CAP_PROP_FPS) or 0) or 30.0
        if n < SO_KHUNG_TOI_THIEU:
            return _cot(ly_do="video_ngan")
        poses = tu_the_khung(best, n, fps)
        chon = chon_khung(muc, poses, n, fps)
        if not chon:
            return _cot(ly_do="khong_khung_hop_le")
        ctx = BoiCanh(muc)
        khung = _doc_khung(cap, chon, het_gio)
        thu_muc.mkdir(parents=True, exist_ok=True)
        for j, i in enumerate(chon):
            if het_gio():
                raise _QuaNganSach()
            t = time.perf_counter()
            moi, rois = thay_khung(khung[i], poses[i], ctx, k_khung(muc, i, fps))
            dt = (time.perf_counter() - t) * 1000
            if het_gio():  # cặp này chưa lưu ⇒ không có gì dở để xoá
                raise _QuaNganSach()
            if not rois:
                continue
            ms.append(dt)
            a, b = _crop(rois, khung[i], moi)
            truoc, sau = thu_muc / f"anh_thu_{j}_truoc.jpg", thu_muc / f"anh_thu_{j}_sau.jpg"
            if _luu_cap(truoc, sau, a, b):
                cap_ok.append([str(truoc), str(sau)])
            else:
                ly_do = "imwrite"
        if not cap_ok and ly_do is None:  # mọi khung chọn đều không đụng ROI nào
            ly_do = "khong_roi"
    except _QuaNganSach:
        ly_do = "qua_ngan_sach"
    except _LoiDoc:
        ly_do = "doc_khung"
    except Exception as e:  # noqa: BLE001 — ảnh thử không được làm hỏng job `bong`
        log.warning("thay logo ảnh thử lỗi %s: %s", type(e).__name__, e)
        ly_do = f"loi: {type(e).__name__}: {e}"[:300]
    finally:
        if cap is not None:
            cap.release()
    ms_tb = round(float(np.mean(ms)), 2) if ms else None
    uoc = round(float(np.mean(ms)) * n / 1000, 2) if ms else None
    return _cot(cap_ok, ms_tb, uoc, ly_do)
