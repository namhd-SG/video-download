"""Ảnh chọn ứng viên cho scripts/hoc_logo.py: mỗi ứng viên đã thử = 1 hàng, 4 ô cắt 160×160 quanh vết của nó ở 4 khung rải đều,
ghi số thứ tự + % chắc + tỉ lệ nghi + qua cổng. Người duyệt nhìn ảnh, chọn hàng đúng logo ⇒ chạy lại với --chon <số> (không phải khoanh hộp)."""
from __future__ import annotations

import cv2
import numpy as np

O = 160   # cạnh ô cắt (khổ 720×1280)


def _o(f, cx, cy):
    """Ô O×O quanh (cx, cy), đệm đen khi sát mép; vẽ chữ thập tâm."""
    if not (np.isfinite(cx) and np.isfinite(cy)):
        return np.zeros((O, O, 3), np.uint8)
    p = np.pad(f, ((O, O), (O, O), (0, 0)))
    x, y = int(round(cx)) + O - O // 2, int(round(cy)) + O - O // 2
    o = p[y:y + O, x:x + O].copy()
    cv2.drawMarker(o, (O // 2, O // 2), (0, 255, 255), cv2.MARKER_CROSS, 14, 1)
    return o


def ghi_anh_chon(duong, khung, thu_qua, vets):
    """khung: list BGR (video đầu); thu_qua[i] dict đã ghi trong bao_cao; vets[i] bảng (n, 2) hoặc None nếu mẫu không bắt được."""
    n = len(khung)
    ks = [int(k) for k in np.linspace(0.1 * n, 0.9 * n, 4)]
    hang = []
    for i, (u, b) in enumerate(zip(thu_qua, vets)):
        os_ = [_o(khung[k], *(b[k] if b is not None else (np.nan, np.nan))) for k in ks]
        nhan = np.zeros((O, 220, 3), np.uint8)
        cv2.putText(nhan, f"#{i}", (8, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
        dong = [f"chac {u.get('ty_chac')}", f"nghi {u.get('ty_nghi')}", f"{u.get('loai', '-')} {'QUA' if u.get('qua_cong') else 'truot'}"]
        for j, t in enumerate(dong):
            cv2.putText(nhan, t, (8, 75 + 28 * j), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 255, 200) if u.get("qua_cong") else (180, 180, 255), 1)
        hang.append(np.hstack([nhan, *os_]))
    if hang:
        cv2.imwrite(str(duong), np.vstack(hang))
