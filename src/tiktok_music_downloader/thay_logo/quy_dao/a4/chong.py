"""Phép kiểm CHỒNG ẢNH cho lớp phủ mờ bay (icon bay a ≤ 0,27, chữ a ≤ 0,2): cộng dồn ảnh thông cao quanh đúng vị trí lớp phủ qua hàng trăm
khung ⇒ nội dung video (đổi theo khung) triệt tiêu, lớp phủ cũ (giống nhau mọi khung) còn sót sẽ nổi lên. |NCC| chồng với mẫu cũ:
trước gỡ: |NCC| cao (thấy lớp phủ); sau gỡ: biên độ còn lại / biên độ trước ≈ 0 (gỡ thiếu ⇒ dương, gỡ thừa ⇒ âm). NCC từng khung yếu trên nền rối (đo 09/12: p50 0,17–0,36) nên không dùng.
"""
from __future__ import annotations

import cv2
import numpy as np

from ..go_va_de import LogoMoi
from .chu_bay import thong_cao
from .vung_tinh import ncc


class Chong:
    def __init__(self, a: np.ndarray, aC: np.ndarray, noi: int):
        """a [h,w], aC [h,w,3] lớp phủ cũ (tâm = tâm ô). Mẫu = thông cao của lớp phủ trên nền xám 128; mặt nạ = a>0,02 nới `noi` px."""
        self.mau = thong_cao(aC.mean(2) + (1 - a) * 128)
        self.mn = cv2.dilate((a > 0.02).astype(np.uint8), np.ones((2 * noi + 1,) * 2, np.uint8)) > 0
        self.tong = np.zeros(a.shape, np.float64)
        self.n = 0

    def them(self, g720: np.ndarray, cx: float, cy: float) -> bool:
        h, w = self.mau.shape
        x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
        if x0 < 0 or y0 < 0 or x0 + w > g720.shape[1] or y0 + h > g720.shape[0]:
            return False
        self.tong += thong_cao(g720[y0:y0 + h, x0:x0 + w])
        self.n += 1
        return True

    def ncc(self) -> float | None:
        """|NCC| ảnh chồng với mẫu: lớp phủ có NHÌN THẤY được không (chỉ dùng cho 'trước gỡ')."""
        return round(abs(ncc(self.tong[self.mn], self.mau[self.mn])), 3) if self.n else None

    def bien_do(self) -> float | None:
        """Biên độ mẫu trong ảnh chồng TB (hệ số hồi quy lên mẫu, đã trừ TB): 'sau / trước' = phần lớp phủ cũ CÒN LẠI (0 sạch,
        1 chưa gỡ, âm = gỡ quá tay). NCC không tính độ lớn ⇒ vệt rất nhỏ cùng hình vẫn cho NCC cao (đo 09/12) nên 'sau' dùng tỉ lệ này."""
        if not self.n:
            return None
        t, m = self.tong[self.mn] / self.n, self.mau[self.mn]
        t, m = t - t.mean(), m - m.mean()
        return float((t * m).sum() / max((m * m).sum(), 1e-9))


def chong_bay(tn) -> Chong:
    return Chong(tn.bd_bay.a0, np.asarray(tn.bd_bay.aC, np.float32), 3)


def chong_chu(tn) -> Chong:
    return Chong(tn.chu_a, tn.chu_aC, 2)


class BoKhi:
    """Tháo logo mới mờ (khỉ, đè ở tư thế mô hình) khỏi khung ra 720×1280 ⇒ ảnh sau-gỡ để chồng: R = (J − c)/(1 − α)."""

    def __init__(self, canh: int, duc: float):
        self.lm = LogoMoi(canh, duc)

    def __call__(self, f720: np.ndarray, cx: float, cy: float) -> np.ndarray:
        """Ảnh XÁM float32 của khung ra, vùng logo mới đã tháo."""
        g = cv2.cvtColor(f720, cv2.COLOR_BGR2GRAY).astype(np.float32)
        c, a, (y0, y1, x0, x1) = self.lm.de(np.zeros((1280, 720, 3), np.uint8), cx, cy, 0.0)
        if y1 > y0:
            cg = cv2.cvtColor(c[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY).astype(np.float32)
            g[y0:y1, x0:x1] = (g[y0:y1, x0:x1] - cg) / np.maximum(1 - a * self.lm.duc, 0.05)
        return g
