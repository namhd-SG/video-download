"""Phía MINI của "agy học mẫu" (job 2 pha, ĐP-1495): pha 1 trích khung thưa ⇒ đặt vào hộp thư ⇒ job đứng `cho_agy`;
pha 2 đọc toạ độ máy dev nộp ⇒ box mồi cho lõi.

Bảng UUID ↔ chỉ số khung chỉ nằm ở mini (`khung.json`, KHÔNG phục vụ qua route) — máy dev chỉ thấy job_id + UUID (§3e).
Khung trích (mặc định, plan 261130): LƯỚI 1 fps ≤24 khung ghép 1 ảnh (xem `luoi_khung`) + 1 khung gần cuối (vai cờ màn kết).
Đường cũ (THAY_LOGO_LUOI=0): 6 khung đều + 1 khung gần cuối, mỗi khung 1 ảnh.
"""
from __future__ import annotations

import json
import os

import cv2
import numpy as np

from .box_moi import BoxMoi, box_tu_box_2d
from .hop_thu import HopThu
from .luoi_khung import COT, HANG, RONG_LUOI, RONG_O, TRAN_O, box_luoi_sang_o, chon_khung_luoi
from .nguon_khung import NguonKhung

SO_KHUNG_HOC = 6
RONG_ANH_AGY = 360  # cỡ ảnh khung rời (đường cũ)
GIAY_TRUOC_CUOI = 0.3
LUOI_MAC_DINH = os.environ.get("THAY_LOGO_LUOI", "1") != "0"  # "0" ⇒ đường cũ 6+1 khung rời (relay tự nhận lưới theo bề rộng ảnh)


def chon_khung(so_khung: int, fps: float) -> list[tuple[int, str]]:
    """Đường cũ: 6 khung đều + 1 khung màn kết."""
    hoc = [int((k + 0.5) * so_khung / SO_KHUNG_HOC) for k in range(SO_KHUNG_HOC)]
    return [(i, "hoc_mau") for i in hoc] + [(_khung_cuoi(so_khung, fps), "man_ket")]


def _khung_cuoi(so_khung: int, fps: float) -> int:
    return max(0, so_khung - 1 - int(GIAY_TRUOC_CUOI * fps))


def _jpeg(g, rong: int, chat_luong: int = 90) -> bytes | None:
    s = rong / g.shape[1]
    nho = cv2.resize(g, (rong, max(1, round(g.shape[0] * s))), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", nho, [cv2.IMWRITE_JPEG_QUALITY, chat_luong])
    return buf.tobytes() if ok else None


def ghep_luoi(cac_khung: list) -> bytes | None:
    """Ghép ≤ TRAN_O khung CÙNG cỡ thành 1 JPEG lưới COT×HANG (ô thừa đen), số ô (1..) ở giữa mép trên mỗi ô (góc hay có logo ⇒ tránh góc)."""
    if not cac_khung:
        return None
    cao_o = max(1, round(RONG_O * cac_khung[0].shape[0] / cac_khung[0].shape[1]))
    canvas = np.zeros((HANG * cao_o, RONG_LUOI), np.uint8)
    for k, g in enumerate(cac_khung[:TRAN_O]):
        h, c = divmod(k, COT)
        o = cv2.resize(g if g.ndim == 2 else cv2.cvtColor(g, cv2.COLOR_BGR2GRAY), (RONG_O, cao_o), interpolation=cv2.INTER_AREA)
        nhan = str(k + 1)
        (tw, th), _ = cv2.getTextSize(nhan, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        x = (RONG_O - tw) // 2
        cv2.rectangle(o, (x - 3, 0), (x + tw + 3, th + 8), 0, -1)
        cv2.putText(o, nhan, (x, th + 3), cv2.FONT_HERSHEY_SIMPLEX, 0.6, 255, 2, cv2.LINE_AA)
        canvas[h * cao_o:(h + 1) * cao_o, c * RONG_O:(c + 1) * RONG_O] = o
    ok, buf = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return buf.tobytes() if ok else None


def dat_viec(nguon: NguonKhung, hop: HopThu, job_id: int, luoi: bool | None = None) -> int:
    """Pha 1. Trả số ảnh đã đặt. Khung đọc trượt (video hỏng đoạn cuối) bị bỏ, không đoán.
    Lưới (mặc định): ảnh 1 = lưới ≤24 khung 1 fps (vai "luoi", `o` = chỉ số khung theo số ô), ảnh 2 = khung gần cuối (vai "man_ket")."""
    if luoi if luoi is not None else LUOI_MAC_DINH:
        return _dat_viec_luoi(nguon, hop, job_id)
    khung, anh = [], []
    for i, vai in chon_khung(nguon.so_khung(), nguon.fps):
        g = nguon.doc(i)
        if g is None:
            continue
        j = _jpeg(g, RONG_ANH_AGY)
        if j:
            khung.append((i, vai))
            anh.append(j)
    if not anh:
        return 0
    ids = hop.tao_viec(job_id, anh)
    (hop.goc / str(job_id) / "khung.json").write_text(
        json.dumps({u: {"khung": i, "vai": vai} for u, (i, vai) in zip(ids, khung)}))
    return len(ids)


def _dat_viec_luoi(nguon: NguonKhung, hop: HopThu, job_id: int) -> int:
    doc = [(i, g) for i in chon_khung_luoi(nguon.so_khung(), nguon.fps) if (g := nguon.doc(i)) is not None]
    anh_luoi = ghep_luoi([g for _, g in doc])
    if anh_luoi is None:
        return 0
    anh, bang = [anh_luoi], [{"vai": "luoi", "khung": doc[0][0], "o": [i for i, _ in doc]}]
    ic = _khung_cuoi(nguon.so_khung(), nguon.fps)
    g = nguon.doc(ic)
    j = _jpeg(g, RONG_ANH_AGY) if g is not None else None
    if j:
        anh.append(j)
        bang.append({"vai": "man_ket", "khung": ic})
    ids = hop.tao_viec(job_id, anh)
    (hop.goc / str(job_id) / "khung.json").write_text(json.dumps(dict(zip(ids, bang))))
    return len(ids)


def doc_ket_qua(nguon: NguonKhung, hop: HopThu, job_id: int, luot: int = 1) -> tuple[list[BoxMoi], bool | None] | None:
    """Pha 2. None ⇒ máy dev chưa nộp (job vẫn `cho_agy`). Trả (box mồi, cờ màn kết agy | None nếu không có ảnh cuối)."""
    kq = doc_ket_qua_co_cum(nguon, hop, job_id, luot)
    return None if kq is None else (kq[0], kq[1])


def doc_ket_qua_co_cum(nguon: NguonKhung, hop: HopThu, job_id: int,
                        luot: int = 1) -> tuple[list[BoxMoi], bool | None, list[int | None]] | None:
    """Như `doc_ket_qua` + `cum`: danh sách SONG SONG với `boxes` (cùng độ dài, cùng thứ tự); số cụm relay gán cho watermark đó
    (cùng chữ nhãn trong cùng job ⇒ cùng số) hoặc None nếu agy không trả nhãn. Số cụm cũng nằm trong `BoxMoi.cum` để lõi gom theo nó."""
    kq = hop.doc_ket_qua(job_id, luot)
    if kq is None:
        return None
    bang = json.loads((hop.thu_muc_luot(job_id, luot) / "khung.json").read_text())
    boxes, cum, man_ket = [], [], None
    for it in kq["items"]:
        k = bang.get(it["anh"])
        if k is None:
            continue
        if k["vai"] == "man_ket":
            man_ket = bool(it["man_ket"])
            continue
        if k["vai"] == "luoi":  # box ở toạ độ lưới ⇒ ô ⇒ khung gốc; ô đen/khung bị bỏ (chỉ số ≥ len(o)) ⇒ bỏ box
            for wm in it["watermarks"]:
                vt = box_luoi_sang_o(wm["box_2d"])
                if vt is None or vt[0] >= len(k["o"]):
                    continue
                b = box_tu_box_2d(vt[1], k["o"][vt[0]], nguon.rong, nguon.cao, "agy", wm.get("cum"))
                if b:
                    boxes.append(b)
                    cum.append(wm.get("cum"))
            continue
        if it["man_ket"]:  # agy nói khung này là màn kết ⇒ box trên đó không phải watermark trên nội dung
            continue
        for wm in it["watermarks"]:
            b = box_tu_box_2d(wm["box_2d"], k["khung"], nguon.rong, nguon.cao, "agy", wm.get("cum"))
            if b:
                boxes.append(b)
                cum.append(wm.get("cum"))
    return boxes, man_ket, cum
