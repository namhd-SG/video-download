"""Soát sau đè → đè lại (user 09/12 12:0x: "logo trình ình ra mà không đè được thì chịu… trừ khi không đè được"). CHỈ chạy cho vết
`thu_de` (vết logo đã được khoanh mà trước đây bị chặn cứng vì nhảy loạn / khớp chéo yếu); vết thường không qua đây ⇒ byte-giống.

Soát làm TRÊN KHUNG GỐC, trước render (không cần file ra), sửa `track` tại chỗ:
- lượt 0: mỗi khung dò mẫu toàn khung (`soat_de_hinh.do_toan_khung`). (a) "sót" = có đỉnh ≥ θ_co mà ô đè của khung (vùng tô lấp) che
  < 90% phần logo trong khung. Khung bị CỔNG NỘI DUNG chặn (phụ đề/tương phản/vành/nét lạ) ngay tại đỉnh đó không tính sót (cố ý
  không đè). (b) "dán nhầm" = ô đang đè mà điểm mẫu tại ô < θ_khong.
- lượt 1: khung sót ⇒ dời ô tới đỉnh (cỡ vết trung vị); khung dán nhầm (không sót) ⇒ bỏ. Cổng nội dung đã bỏ (USER-QUYET:2420).
- lượt 2: khung còn sót ⇒ dò 3 tỉ lệ quanh đỉnh, nới ô +4 px mỗi phía.
Đạt ⟺ còn khung render, qua cổng khớp, sót ≤ 2% số khung có logo, đoạn sót liền ≤ max(2, 0,2 s), bỏ vì dán nhầm ≤ 25% số ô ban đầu.
Trượt ⇒ `cho_nguoi` với lý do có "gợi ý học logo". Đặc tả: plan 261209-thay-logo-luon-de (R2a + R3a + R3b, agy KHÉP 09/12).
"""
from __future__ import annotations

import time

import numpy as np

from . import cong
from .chu_phu_de import chu_trong_tam_nen, thong_cao_xoa_chu
from .dinh_vi import SIGMA
from .kiem_hinh import san_hinh
from .nguon_khung import NguonKhung
from .soat_de_hinh import anh_dem, diem_nham, do_da_ti_le, do_phu, do_toan_khung, dung_mau_soat

PHU_SACH = 0.90
SOT_TOI_DA = 0.02
DOAN_SOT_GIAY = 0.2
BO_TOI_DA = 0.25
NOI_LUOT2 = 4
SO_LUOT = 2
NHAN_GOI_Y = "gợi ý học logo"
# Cờ của các đường gỡ/đè cũ: ô dời chỗ là ô MỚI, cờ cũ không còn đúng
CO_CU = ("hinh_hut", "chan_cu", "go_hinh", "giu_chan", "de_khi_biet", "de_chu", "qua_chu", "qua_chu_khop", "plate_pad", "vanh",
         "net_la", "diem_xoa_chu", "soat_bo")


def nguong_soat(track: list[dict], nen95: float) -> tuple[float, float]:
    """(θ_co, θ_khong) tương đối theo vết (R2a C4 + R2b B4)."""
    d = [e["score"] for e in track if e.get("state") == "detected" and e.get("score") is not None]
    med = float(np.median(d)) if d else 0.0
    th_co = float(np.clip(max(nen95 + 0.10, 0.55 * med), 0.35, 0.70))
    san = san_hinh(track)
    th_khong = float(np.clip(min(0.35 if san is None else san, nen95 + 0.05), 0.20, 0.35))
    return round(th_co, 3), round(th_khong, 3)


def _sot(dinh: list[tuple], e: dict, tw: int, th: int, W: int, H: int) -> list[tuple]:
    """Đỉnh chưa được che. Ô đang đè ⇒ đo phủ vùng tô lấp; ô bị cổng nội dung chặn đúng tại đỉnh ⇒ cố ý không đè, không tính sót."""
    phu = e if e.get("state") in cong.DA_CHAC else None
    chan = e if e.get("state") in cong.CAC_CONG_NOI_DUNG and "x" in e else None
    return [p for p in dinh if do_phu(p, tw, th, phu, W, H) < PHU_SACH
            and not (chan is not None and do_phu(p, tw, th, chan, W, H) >= PHU_SACH)]


def _dat_o(e: dict, x: int, y: int, w: int, h: int, diem: float, W: int, H: int, luot: int) -> bool:
    """Ghi ô mới (kẹp khung; còn < 4 px ⇒ không đặt). Ô cứu được là khung `detected` có điểm (R2b B3)."""
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return False
    for k in CO_CU:
        e.pop(k, None)
    e.update(x=int(x0), y=int(y0), w=int(x1 - x0), h=int(y1 - y0), state="detected", score=round(float(diem), 3))
    e["soat"] = {"luot": luot, "kq": "doi", "diem": round(float(diem), 3)}
    return True


def _doc_chon(nguon: NguonKhung, chon: set[int]):
    """Đọc tuần tự, chỉ trả các khung trong `chon` (cấm seek từng khung — mau.py:127, R2b P7)."""
    if not chon:
        return
    cuoi = max(chon)
    for i, g in enumerate(nguon.doc_tuan_tu()):
        if i in chon:
            yield i, g
        if i >= cuoi:
            break


def _doan_dai_nhat(khung: set[int]) -> int:
    dai = run = 0
    truoc = None
    for k in sorted(khung):
        run = run + 1 if truoc is not None and k == truoc + 1 else 1
        dai, truoc = max(dai, run), k
    return dai


def soat_va_de_lai(nguon: NguonKhung, track: list[dict], mau: np.ndarray, nen95: float) -> dict:
    """Chạy lượt 0–2 trên `track` (sửa tại chỗ). Trả thống kê (python thuần, vào `thong_tin["soat"]`) gồm `sot_cuoi` (tập khung còn
    sót), `bo` (số ô bỏ vì dán nhầm), `o_truoc` (số ô đè trước soát). Không chấm đạt/trượt — xem `ket_luan`."""
    t0 = time.monotonic()
    W, H = nguon.rong, nguon.cao
    o = [e for e in track if e.get("state") in cong.DA_CHAC and "x" in e]
    tt: dict = {"o_truoc": len(o), "bo": 0, "luot1_doi": 0, "luot2_doi": 0, "sot0": 0, "nham0": 0}
    if not o:
        tt.update(sot_cuoi=[], loi="vết không còn ô đè nào")
        return tt
    w_med, h_med = int(np.median([e["w"] for e in o])), int(np.median([e["h"] for e in o]))
    m = dung_mau_soat(mau, w_med, h_med)
    if m is None:
        tt.update(sot_cuoi=[], loi="mẫu quá nhỏ hoặc phẳng để soát")
        return tt
    th_co, th_khong = nguong_soat(track, nen95)
    tt.update(th_co=th_co, th_khong=th_khong, w=w_med, h=h_med)

    # Lượt 0: một lượt đọc tuần tự cả video
    dinh: dict[int, list[tuple]] = {}
    sot: dict[int, list[tuple]] = {}
    nham: set[int] = set()
    for i, g in enumerate(nguon.doc_tuan_tu()):
        if i >= len(track):
            break
        e = track[i]
        gfp, px, py = anh_dem(g, m)
        dinh[i] = do_toan_khung(g, gfp, px, py, m, th_co)
        s = _sot(dinh[i], e, m.tw, m.th, W, H)
        if s:
            sot[i] = s
        if e.get("state") in cong.DA_CHAC and "x" in e and not e.get("quy_dao") and not e.get("ai"):
            if chu_trong_tam_nen(g, e):  # chữ phụ đề trong tấm nền làm tụt điểm logo thật ⇒ chấm trên thông cao đã xoá chữ
                gf = thong_cao_xoa_chu(g, SIGMA)
                gfp = np.pad(gf, ((py, py), (px, px)))
            d = diem_nham(gfp, px, py, e, m, gfp[py:py + H, px:px + W], W, H)
            # Ô đã che phần lớn một đỉnh mạnh (≥ θ_co) thì đang nằm trên logo, không phải dán nhầm — ô lấp trễ vài px làm ROI ±4 px
            # hụt đỉnh và điểm tụt 0,87 → 0,07 (đo job 22 162 k285–304: 10 ô đúng chỗ bị bỏ ⇒ lộ 20 khung)
            if d < th_khong and not any(do_phu(p, m.tw, m.th, e, W, H) >= 0.5 for p in dinh[i]):
                nham.add(i)
                e["soat"] = {"luot": 0, "kq": "nham", "diem": d}
    tt["sot0"], tt["nham0"] = len(sot), len(nham)

    # Lượt 1: dời ô tới đỉnh sót (ưu tiên hơn bỏ khi khung vừa sót vừa dán nhầm); dán nhầm thuần ⇒ bỏ
    for i in nham - set(sot):
        e = track[i]
        e["state"], e["soat_bo"] = "hidden", True
        e["soat"]["kq"] = "bo"
        tt["bo"] += 1
    for luot in range(1, SO_LUOT + 1):
        if not sot:
            break
        # Ô đang đè đã phủ sạch một đỉnh ⇒ đang nằm trên logo; dời sang đỉnh khác sẽ lộ logo này (review PR #160 #2) ⇒ giữ, khung vẫn tính sót
        doi = {i for i in sot if not (track[i].get("state") in cong.DA_CHAC
                                      and any(do_phu(q, m.tw, m.th, track[i], W, H) >= PHU_SACH for q in dinh[i]))}
        if not doi:
            break
        for i, g in _doc_chon(nguon, doi):
            e, p = track[i], sot[i][0]
            if luot == 1:
                ok = _dat_o(e, p[0] + (m.tw - w_med) // 2, p[1] + (m.th - h_med) // 2, w_med, h_med, p[2], W, H, luot)
            else:
                gfp, px, py = anh_dem(g, m)
                b = do_da_ti_le(gfp, px, py, p, m)
                ok = b is not None and _dat_o(e, b[0] - NOI_LUOT2, b[1] - NOI_LUOT2, b[2] + 2 * NOI_LUOT2, b[3] + 2 * NOI_LUOT2,
                                             max(b[4], p[2]), W, H, luot)
            if ok:  # ô mới KHÔNG qua lại cổng nội dung (đã bỏ — USER-QUYET:2420)
                tt[f"luot{luot}_doi"] += 1
        sot = {i: s for i in sot if (s := _sot(dinh[i], track[i], m.tw, m.th, W, H))}
    for i, s in sot.items():
        track[i]["soat"] = dict(track[i].get("soat") or {}, kq="sot", dinh=[int(s[0][0]), int(s[0][1])], diem=float(s[0][2]))
    cong.chuan_pad_vet(track)
    tt.update(sot_cuoi=sorted(int(i) for i in sot), giay=round(time.monotonic() - t0, 1))
    return tt


def ket_luan(tt: dict, khung_render: list[dict], qua_cong: bool, fps: float) -> str:
    """Rỗng nếu đạt; không thì lý do (tiếng Việt, có `NHAN_GOI_Y`) cho người duyệt."""
    if tt.get("loi"):
        return f"máy không soát được sau khi đè ({tt['loi']}) — {NHAN_GOI_Y}"
    sot = set(tt["sot_cuoi"])
    co_logo = sot | {e["frame"] for e in khung_render}
    ti_le = len(sot) / max(1, len(co_logo))
    doan = _doan_dai_nhat(sot)
    doan_max = max(2, round(DOAN_SOT_GIAY * (fps or 30.0)))
    tt.update(n_logo=len(co_logo), ti_le_sot=round(ti_le, 4), doan_sot=doan)
    if not khung_render or not qua_cong:
        return f"đè thử {SO_LUOT} lượt nhưng không còn chỗ nào khớp logo đã khoanh — {NHAN_GOI_Y}"
    if tt["bo"] > BO_TOI_DA * max(1, tt["o_truoc"]):
        return f"đè thử thấy {tt['bo']}/{tt['o_truoc']} chỗ đè không có logo (dễ dán sai chỗ) — {NHAN_GOI_Y}"
    if ti_le > SOT_TOI_DA or doan > doan_max:
        mau_k = ", ".join(str(k) for k in sorted(sot)[:8])
        return (f"đè {SO_LUOT} lượt vẫn còn lộ logo cũ ở {len(sot)}/{len(co_logo)} khung ({100 * ti_le:.1f}%, đoạn lộ dài nhất "
                f"{doan} khung; khung {mau_k}) — {NHAN_GOI_Y}")
    return ""
