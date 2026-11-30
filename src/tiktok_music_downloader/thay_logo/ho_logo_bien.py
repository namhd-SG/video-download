"""present(t) theo BIÊN cho logo bán trong suốt (plan 261130 §R2b-3): tương quan gradient Sobel, KHÔNG NCC trên RGB.

Lý do: logo trong suốt xoay ~30° đổi màu theo nền ⇒ NCC RGB giữa các crop dao động −0,3…0,9; còn đường biên (độ lớn gradient)
của logo giữ nguyên hình dù nền đổi. Mẫu biên = TRUNG VỊ gradient nhiều khung ⇒ nền ngẫu nhiên triệt tiêu, biên logo còn lại.
"""
from __future__ import annotations

import cv2
import numpy as np

CANH_MAU_BIEN = 48          # cạnh dài chuẩn của mẫu/crop khi so biên (đưa mọi crop về cùng cỡ)
LAM_MO_SIGMA = 1.0          # làm mờ nhẹ trước Sobel để nhiễu hạt không lấn biên
NGUONG_CO_MAT_BIEN = 0.30   # điểm gradient-NCC ≥ ngưỡng ⇒ logo có mặt; CHỈ chỉnh trên tập dev (§R2b-1)
SO_KHUNG_MAU_TOI_THIEU = 3  # dưới số khung này trung vị không triệt nổi nền ⇒ không dựng mẫu


def _xam(a: np.ndarray) -> np.ndarray:
    if a.ndim == 3:
        a = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)
    return a.astype(np.float32)


def _do_lon_gradient(crop: np.ndarray, kich_thuoc: tuple[int, int]) -> np.ndarray:
    """Độ lớn gradient Sobel của crop đã đưa về `kich_thuoc` (w, h). Độ lớn (không dấu) ⇒ bất biến đảo cực sáng/tối."""
    g = cv2.resize(_xam(crop), kich_thuoc, interpolation=cv2.INTER_AREA)
    g = cv2.GaussianBlur(g, (0, 0), LAM_MO_SIGMA)
    return cv2.magnitude(cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3))


def _kich_thuoc_chuan(w: int, h: int) -> tuple[int, int]:
    t = CANH_MAU_BIEN / max(w, h)
    return max(4, round(w * t)), max(4, round(h * t))


def dung_mau_bien(frames_crop: list[np.ndarray]) -> np.ndarray | None:
    """Mẫu biên = trung vị độ lớn gradient của nhiều crop (cùng đoạn, cùng chỗ, nền khác nhau). Cỡ chuẩn lấy theo crop trung vị.
    Ít hơn SO_KHUNG_MAU_TOI_THIEU crop hợp lệ ⇒ None (không đoán)."""
    ok = [c for c in frames_crop if c is not None and c.ndim >= 2 and c.shape[0] >= 2 and c.shape[1] >= 2]
    if len(ok) < SO_KHUNG_MAU_TOI_THIEU:
        return None
    kt = _kich_thuoc_chuan(int(np.median([c.shape[1] for c in ok])), int(np.median([c.shape[0] for c in ok])))
    return np.median(np.stack([_do_lon_gradient(c, kt) for c in ok]), axis=0).astype(np.float32)


def co_mat_bien(frame: np.ndarray, box: tuple[int, int, int, int], mau_bien: np.ndarray) -> float:
    """Điểm có mặt của logo tại `box`=(x, y, w, h) pixel: tương quan chuẩn hoá (Pearson) giữa độ lớn gradient Sobel của crop và
    `mau_bien`. Trong [−1, 1]; so với NGUONG_CO_MAT_BIEN. Box ngoài khung / rỗng / crop phẳng ⇒ 0.0 (coi là không có bằng chứng)."""
    x, y, w, h = box
    cao, rong = frame.shape[:2]
    x0, y0, x1, y1 = max(0, x), max(0, y), min(rong, x + w), min(cao, y + h)
    if x1 - x0 < 2 or y1 - y0 < 2 or mau_bien is None:
        return 0.0
    gm = _do_lon_gradient(frame[y0:y1, x0:x1], (mau_bien.shape[1], mau_bien.shape[0]))
    a, b = gm - gm.mean(), mau_bien - mau_bien.mean()
    mau = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / mau) if mau > 1e-6 else 0.0


def bien_co_mat(frame: np.ndarray, box: tuple[int, int, int, int], mau_bien: np.ndarray) -> bool:
    return co_mat_bien(frame, box, mau_bien) >= NGUONG_CO_MAT_BIEN
