"""Đồng hồ ngân sách giây cho nhánh `bat`: mỗi bước dài gọi `dong_ho.kiem()`; quá ⇒ ném `QuaNganSach` để nhánh gọi rơi về v2."""
from __future__ import annotations

import time


class QuaNganSach(Exception):
    """Đồng hồ tường vượt ngân sách giữa chừng một bước."""


class DongHo:
    def __init__(self, ngan_sach_giay: float | None):
        self.han = ngan_sach_giay
        self.t0 = time.monotonic()
        self.moc: dict[str, float] = {}   # giây từng bước (bước tự ghi bằng `ghi`)
        self._t = self.t0

    def kiem(self, o: str = "") -> None:
        if self.han is not None and time.monotonic() - self.t0 > self.han:
            raise QuaNganSach(f"quá ngân sách {self.han:.0f}s {o}".strip())

    def ghi(self, ten: str) -> None:
        """Chốt bước `ten` = giây từ lần chốt trước."""
        now = time.monotonic()
        self.moc[ten] = round(now - self._t, 1)
        self._t = now
