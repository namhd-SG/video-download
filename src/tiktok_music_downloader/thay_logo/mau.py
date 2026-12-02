"""Mẫu sạch của watermark: dựng từ box mồi, rồi tự học từ chính các khung chắc của video.

Chép từ `p0b_build_clean_template.py` (căn lặp + trung vị nửa crop khớp tốt nhất) và `p0b_self_train_template.py`.
Sửa theo plan §5c.1 (kongming): crop tự học CHỈ lấy khung đã qua mọi cổng; mẫu mới lệch xa mẫu cũ ⇒ giữ mẫu cũ + gắn cờ.
"""
from __future__ import annotations

import cv2
import numpy as np

from .box_moi import BoxMoi
from .nguon_khung import NguonKhung

BAN_KINH_CAN = 24  # px quanh box mồi khi căn lại vị trí (box agy 360px làm tròn lệch ~±6px full-res, để dư)
SO_VONG_CAN = 4
TU_HOC_TOI_DA = 120
NCC_TU_HOC_TOI_THIEU = 0.7  # ngưỡng ĐỀ XUẤT (plan §5c.1), chưa hiệu chỉnh; sai hướng chỉ làm giữ mẫu cũ ⇒ ít khung hơn


def _hp(g: np.ndarray, s: float) -> np.ndarray:
    g = g.astype(np.float32)
    return g - cv2.GaussianBlur(g, (0, 0), s)


def no_box_moi(b: BoxMoi, rong: int | None = None, cao: int | None = None) -> tuple[int, int, int, int]:
    """Nới box mồi 10% (box agy hay cắt hụt chữ — c09 hospital: 709 ⇒ 799 khung chắc khi nới).

    Có cỡ khung ⇒ kẹp biên phải/dưới: box agy sát mép (Test 03_22: box 677+41 > rộng 716) nới ra ngoài khung thì lát cắt hụt và
    `dung_mau_sach` trả None ⇒ cả cụm "không dựng được mẫu" dù logo nằm trọn trong khung."""
    x, y, w, h = max(0, b.x - b.w // 20), max(0, b.y - b.h // 20), b.w * 11 // 10, b.h * 11 // 10
    if rong is not None:
        w = min(w, rong - x)
    if cao is not None:
        h = min(h, cao - y)
    return x, y, w, h


def dung_mau_sach(nguon: NguonKhung, moi: BoxMoi, cum: list[BoxMoi]) -> np.ndarray | None:
    """Trung vị các crop đã căn quanh từng box của cụm ⇒ nền triệt tiêu, còn watermark. Trả ảnh xám float32 hoặc None."""
    g0 = nguon.doc(moi.khung)
    if g0 is None:
        return None
    x, y, w, h = no_box_moi(moi, g0.shape[1], g0.shape[0])
    seed = g0[y:y + h, x:x + w]
    if seed.shape != (h, w):
        return None
    tmpl = _hp(seed, 4)
    rois = []
    for b in cum:
        g = nguon.doc(b.khung)
        if g is None:
            continue
        H, W = g.shape
        x0, y0 = max(0, b.x - BAN_KINH_CAN), max(0, b.y - BAN_KINH_CAN)
        sub = g[y0:min(H, b.y + h + BAN_KINH_CAN), x0:min(W, b.x + w + BAN_KINH_CAN)]
        if sub.shape[0] >= h and sub.shape[1] >= w:
            rois.append((sub, _hp(sub, 4)))
    if not rois:
        return None
    med = seed.astype(np.float32)
    for _ in range(SO_VONG_CAN):
        crops, diem = [], []
        for sub, sub_hp in rois:
            _, s, _, (lx, ly) = cv2.minMaxLoc(cv2.matchTemplate(sub_hp, tmpl, cv2.TM_CCOEFF_NORMED))
            crops.append(sub[ly:ly + h, lx:lx + w].astype(np.float32))
            diem.append(s)
        # Chỉ nửa crop khớp tốt nhất vào trung vị: crop lệch làm nhoè mẫu, mẫu nhoè lại làm căn lệch.
        giu = np.argsort(diem)[len(diem) // 2:]
        med = np.median(np.stack([crops[i] for i in giu]), axis=0)
        tmpl = _hp(med, 4)
    return med


def cat_roi_tam(g: np.ndarray, b: BoxMoi, tw: int, th: int) -> np.ndarray | None:
    """ROI neo TÂM box `b`, mỗi chiều bán kính max(cỡ mẫu, cỡ box)//2 + BAN_KINH_CAN, kẹp vào khung. Neo tâm (không neo góc trên-trái
    như `dung_mau_sach`) để hai box khoanh tay chênh cỡ vẫn chứa trọn mẫu. ROI nhỏ hơn mẫu ⇒ None."""
    H, W = g.shape[:2]
    cx, cy = b.x + b.w // 2, b.y + b.h // 2
    rx, ry = max(tw, b.w) // 2 + BAN_KINH_CAN, max(th, b.h) // 2 + BAN_KINH_CAN
    sub = g[max(0, cy - ry):min(H, cy + ry + 1), max(0, cx - rx):min(W, cx + rx + 1)]
    return sub if sub.shape[0] >= th and sub.shape[1] >= tw else None


def dung_mau_tay(nguon: NguonKhung, cum: list[BoxMoi]) -> np.ndarray | None:
    """Mẫu từ box KHOANH TAY (pha làm-lại, plan khoanh-chay-lai §3.2-2). Seed = box khung sớm nhất (nới như `no_box_moi`).
    1–2 box ⇒ crop đơn của seed: KHÔNG trung bình 2 crop (trung vị 2 mảng = (A+B)/2 khớp cả hai cảnh A⊥B ở ~0,71, tự khẳng định).
    ≥3 box ⇒ trung vị đủ mọi crop đã căn trong ROI neo tâm (không cắt nửa như `dung_mau_sach`: crop của người đều là bằng chứng)."""
    cum = sorted(cum, key=lambda z: z.khung)
    g0 = nguon.doc(cum[0].khung) if cum else None
    if g0 is None:
        return None
    x, y, w, h = no_box_moi(cum[0], g0.shape[1], g0.shape[0])
    seed = g0[y:y + h, x:x + w].astype(np.float32)
    if seed.shape != (h, w) or h < 4 or w < 4:
        return None
    if len(cum) <= 2:
        return seed
    rois = []
    for b in cum:
        g = nguon.doc(b.khung)
        sub = cat_roi_tam(g, b, w, h) if g is not None else None
        if sub is not None:
            rois.append((sub, _hp(sub, 4)))
    if len(rois) < 3:
        return seed
    med = seed
    for _ in range(SO_VONG_CAN):
        tmpl = _hp(med, 4)
        crops = []
        for sub, sub_hp in rois:
            _, _, _, (lx, ly) = cv2.minMaxLoc(cv2.matchTemplate(sub_hp, tmpl, cv2.TM_CCOEFF_NORMED))
            crops.append(sub[ly:ly + h, lx:lx + w].astype(np.float32))
        med = np.median(np.stack(crops), axis=0)
    return med


def tu_hoc_mau(nguon: NguonKhung, track: list[dict], mau_cu: np.ndarray) -> tuple[np.ndarray, bool]:
    """Mẫu vòng sau = trung vị ≤120 crop trải đều trên khung `detected` (đã qua cổng), đưa về cỡ mẫu cũ.

    Trả (mẫu, đã_nhận). Không đủ crop hoặc NCC(mẫu cũ, mẫu mới) < ngưỡng ⇒ (mẫu cũ, False): mẫu trôi sang nội dung là
    lỗ phá nội dung mà mọi cổng phía sau đều không thấy (mẫu sai tự nhất quán)."""
    th, tw = mau_cu.shape
    chac = [e for e in track if e.get("state") == "detected"]
    chon = chac[:: max(1, len(chac) // TU_HOC_TOI_DA)][:TU_HOC_TOI_DA]
    crops = []
    can = {e["frame"]: e for e in chon}
    # Một lượt đọc tuần tự thay vì mở + seek từng khung: seek giải mã lại từ keyframe, đo 09/10 ~3,5 phút/video 17s.
    for i, g in enumerate(nguon.doc_tuan_tu() if can else ()):
        e = can.get(i)
        if e is not None:
            c = g[e["y"]:e["y"] + e["h"], e["x"]:e["x"] + e["w"]]
            if c.size:
                crops.append(cv2.resize(c, (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32))
        if i >= max(can):
            break
    if len(crops) < 3:
        return mau_cu, False
    moi = np.median(np.stack(crops), axis=0)
    ncc = float(cv2.matchTemplate(_hp(moi, 2), _hp(mau_cu, 2), cv2.TM_CCOEFF_NORMED)[0, 0])
    return (moi, True) if ncc >= NCC_TU_HOC_TOI_THIEU else (mau_cu, False)


def mat_na_va_tuong_phan(mau: np.ndarray) -> tuple[np.ndarray, float]:
    """Mặt nạ nét watermark (lệch trung vị viền mẫu > 10) và tương phản nét–nền của chính mẫu."""
    t = mau.astype(np.float32)
    vien = np.concatenate([t[:2].ravel(), t[-2:].ravel(), t[:, :2].ravel(), t[:, -2:].ravel()])
    mask = (np.abs(t - np.median(vien)) > 10).astype(np.uint8)
    if mask.sum() and (mask == 0).sum():
        return mask, float(abs(t[mask > 0].mean() - t[mask == 0].mean()))
    return mask, 0.0
