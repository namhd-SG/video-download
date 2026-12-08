"""Đọc khung hp có dấu theo chỉ số, truy cập ngẫu nhiên nhưng ưu tiên đọc tuần tự (seek h264 đắt) + cache nhỏ (RAM 16 GB)."""
from __future__ import annotations

import cv2

from .dau_hp import hp_dau_px

NHAY_TOI_DA = 24   # lùi/tiến ít hơn số này khung thì đọc bỏ qua thay vì seek


class DocKhung:
    def __init__(self, video: str, C: float = 230.0, tanh: float = 8.0, cache: int = 48):
        self.ca = cv2.VideoCapture(video)
        if not self.ca.isOpened():
            raise ValueError(f"không mở được video: {video}")
        self.C, self.tanh, self.cache, self.vt, self.KH = C, tanh, cache, 0, {}   # vt = chỉ số khung đọc kế tiếp

    def anh(self, n: int):
        """Khung BGR thứ n (không cache). Không đọc được ⇒ IOError."""
        if n != self.vt:
            if self.vt < n <= self.vt + NHAY_TOI_DA:
                while self.vt < n and self.ca.grab():
                    self.vt += 1
            if n != self.vt:
                self.ca.set(cv2.CAP_PROP_POS_FRAMES, n)
                self.vt = n
        ok, f = self.ca.read()
        if not ok:
            raise IOError(f"không đọc được khung {n}")
        self.vt = n + 1
        return f

    def __call__(self, n: int):
        """hp_dau_px(khung n) có cache."""
        if n not in self.KH:
            self.KH[n] = hp_dau_px(self.anh(n), self.C, self.tanh)
            if len(self.KH) > self.cache:
                self.KH.pop(next(iter(self.KH)))
        return self.KH[n]

    def dong(self) -> None:
        self.ca.release()
