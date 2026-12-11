"""S3 — gỡ đè chồng giữa các vết render của cùng một video (plan sửa 4 lỗi R4a + R5a, agy KHÉP 10/12).

Hai vết render bám cùng một logo (agy chia một watermark thành 2 cụm, hoặc vết phụ bám mép logo chính) ⇒ hai logo mới dán chồng nhau.
Xét vết theo ƯU TIÊN giảm dần (nhiều box cụm hơn, rồi điểm dò trung vị cao hơn):

- Tầng VẾT: vết ưu tiên thấp có ≥ NGUONG_CHAM_VET số khung render chạm (hộp nới PAD_TAM_NEN) vết ưu tiên cao CÒN render ⇒ bỏ im cả vết
  (`bo_trung_vet`: không đè, không chặn video). Phần không chạm KHÔNG tách sang `khung_chan`.
- Tầng KHUNG: với vết còn lại, khung trùng vết cao hơn (IoU > IOU_KHUNG hoặc một hộp chứa ≥ CHUA_KHUNG hộp kia, hộp nới `plate_pad`)
  ⇒ chuyển khung đó từ `khung_render` sang `khung_chan` (render tô lấp thay vì dán logo thứ hai) và đặt `state="hidden_trung"` để
  khoanh/soi không vẽ khung đó. Không gộp (union) hai ô.
"""
from __future__ import annotations

from typing import Callable

from . import cong

NGUONG_CHAM_VET = 0.4
IOU_KHUNG = 0.3
CHUA_KHUNG = 0.6
TRANG_THAI_KHUNG_TRUNG = "hidden_trung"


def _hop(e: dict, pad: int) -> tuple[int, int, int, int]:
    return e["x"] - pad, e["y"] - pad, e["x"] + e["w"] + pad, e["y"] + e["h"] + pad


def _giao(a: tuple, b: tuple) -> float:
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return float(w * h) if w > 0 and h > 0 else 0.0


def _dt(a: tuple) -> float:
    return float(max(0, a[2] - a[0]) * max(0, a[3] - a[1]))


def cham(a: dict, b: dict) -> bool:
    """Hai ô chạm nhau khi nới PAD_TAM_NEN (tấm nền logo mới)."""
    return _giao(_hop(a, cong.PAD_TAM_NEN), _hop(b, cong.PAD_TAM_NEN)) > 0


def trung_khung(a: dict, b: dict) -> bool:
    """Ô trùng ô: IoU > IOU_KHUNG hoặc phần giao ≥ CHUA_KHUNG diện tích ô nhỏ hơn (hộp nới theo `plate_pad` của từng ô)."""
    ha = _hop(a, a.get("plate_pad", cong.PAD_TAM_NEN))
    hb = _hop(b, b.get("plate_pad", cong.PAD_TAM_NEN))
    g, da, db = _giao(ha, hb), _dt(ha), _dt(hb)
    if g <= 0:
        return False
    return g / (da + db - g) > IOU_KHUNG or g / max(1.0, min(da, db)) >= CHUA_KHUNG


def _o_theo_khung(v) -> dict[int, dict]:
    return {e["frame"]: e for e in v.khung_render if "x" in e}


def xu_ly_trung_vet(vet: list, uu_tien: Callable, bo_vet: Callable) -> None:
    """Sửa `vet` tại chỗ (chỉ vết `render`). `uu_tien(v)` → khoá sắp xếp (lớn = ưu tiên cao); `bo_vet(v)` bỏ im một vết."""
    song = sorted((v for v in vet if v.trang_thai == "render"), key=uu_tien, reverse=True)
    giu: list = []
    o_giu: list[dict[int, dict]] = []
    for v in song:  # tầng VẾT: chỉ so với vết cao hơn CÒN render
        o = _o_theo_khung(v)
        n_cham = sum(1 for f, e in o.items() if any(f in m and cham(e, m[f]) for m in o_giu))
        if o and o_giu and n_cham >= NGUONG_CHAM_VET * len(o):
            v.thong_tin["trung_vet"] = {"cham": n_cham, "khung": len(o)}
            bo_vet(v)
            continue
        giu.append(v)
        o_giu.append(o)
    for k in range(1, len(giu)):  # tầng KHUNG
        v, cao = giu[k], o_giu[:k]
        thua = [e for f, e in o_giu[k].items() if any(f in m and trung_khung(e, m[f]) for m in cao)]
        if not thua:
            continue
        bo = {id(e) for e in thua}
        v.khung_render = [e for e in v.khung_render if id(e) not in bo]
        for e in thua:
            e["state"] = TRANG_THAI_KHUNG_TRUNG
        v.khung_chan = list(v.khung_chan) + thua
        v.thong_tin["trung_khung"] = len(thua)
        if not v.khung_render:  # mọi khung đều trùng vết cao hơn ⇒ không còn gì để đè: bỏ im cả vết (review PR #160 #3)
            bo_vet(v)
