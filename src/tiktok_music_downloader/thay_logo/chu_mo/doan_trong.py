"""Tiện ích đoạn liền của mặt nạ (khung trống) — dùng chung bám/mốc/liền mạch."""
from __future__ import annotations


def doan_trong(mask) -> list[tuple[int, int]]:
    """[(a, b)] (b gồm) các đoạn liền mà mask[n] đúng."""
    g, st, N = [], None, len(mask)
    for n in range(N + 1):
        x = n < N and bool(mask[n])
        if x and st is None:
            st = n
        if not x and st is not None:
            g.append((st, n - 1))
            st = None
    return g
