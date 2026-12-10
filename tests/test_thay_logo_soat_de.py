"""Luôn đè → soát → đè lại (plan 261209-thay-logo-luon-de, agy KHÉP R3b): vết logo đã khoanh mà nhảy loạn không còn bị chặn cứng;
`soat_de` soát trên khung gốc, đè lại ≤ 2 lượt, trượt ⇒ `cho_nguoi` + "gợi ý học logo". Mỗi test cô lập một lớp (R2a C6)."""
from __future__ import annotations

import numpy as np
import pytest

pytest.importorskip("cv2")

import cv2  # noqa: E402
from thay_logo_tong_hop import tam_lech, tao_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import cong, duong_ong, soat_de  # noqa: E402
from tiktok_music_downloader.thay_logo import soat_de_hinh as sh  # noqa: E402

CHO = [(40, 60), (200, 500), (60, 300), (220, 150), (120, 420)]


def _nhay(i: int) -> tuple[int, int]:
    """Logo đổi chỗ mỗi 7 khung giữa 5 chỗ xa nhau (kiểu icon chân dung job 22): > TI_LE_NHAY_LOAN bước nhảy."""
    return CHO[(i // 7) % len(CHO)]


# ---- đường ống: nhảy loạn ⇒ thử đè (cụm agy ≥ CUM_LON); cụm nhỏ giữ chặn cứng; vết thường không qua soát

def test_vet_nhay_loan_cum_lon_duoc_de_qua_soat():
    clip = tao_clip(70, duong_di=_nhay)
    v = duong_ong.xu_ly_video(clip.nguon, clip.box_moi()).vet[0]
    assert v.trang_thai == "render", v.ly_do
    assert "soat" in v.thong_tin and v.thong_tin["soat"]["sot_cuoi"] == []
    assert len(v.khung_render) >= 66 and max(tam_lech(e, clip.hop_that[e["frame"]]) for e in v.khung_render) <= 3


def test_vet_nhay_loan_khi_tat_soat_thi_van_cho_nguoi(monkeypatch):
    """Đột biến: tắt nới nhảy loạn (coi như luật cũ) ⇒ chính clip trên bị chặn cứng — chứng minh test trên đo đúng lớp mới."""
    monkeypatch.setattr(duong_ong, "CUM_THU_DE", 99)
    clip = tao_clip(70, duong_di=_nhay)
    v = duong_ong.xu_ly_video(clip.nguon, clip.box_moi()).vet[0]
    assert v.trang_thai == "cho_nguoi" and v.ly_do.startswith(duong_ong.LY_DO_NHAY_LOAN)


def test_cum_mot_box_nhay_loan_bo_im_khong_soat(monkeypatch):
    """R5a CHẶN-1: cụm 1 box nhảy loạn ⇒ `bo_cum_yeu` ngay (không gọi soat_de — đốt thời gian, đánh trượt ca ĐẠT), không chặn video."""
    monkeypatch.setattr(soat_de, "soat_va_de_lai", lambda *a, **k: pytest.fail("cụm 1 box nhảy loạn không được soát"))
    clip = tao_clip(70, duong_di=_nhay)
    kq = duong_ong.xu_ly_video(clip.nguon, clip.box_moi(khung=(5,)))
    v = kq.vet[0]
    assert v.trang_thai == duong_ong.BO_CUM_YEU and v.ly_do.startswith(duong_ong.LY_DO_NHAY_LOAN)
    assert v.khung_render == [] and v.khung_chan == [] and kq.vet_bi_bo == []


def test_cum_hai_box_nhay_loan_di_duong_thuong_khong_soat(monkeypatch):
    """R5a CHẶN-1: cụm 2 box nhảy loạn ⇒ không chặn cứng vì nhảy loạn, không ép soát — đi tiếp đường thường (giữ n70 v0 tới S3)."""
    monkeypatch.setattr(soat_de, "soat_va_de_lai", lambda *a, **k: pytest.fail("cụm 2 box không được ép soát"))
    clip = tao_clip(70, duong_di=_nhay)
    v = duong_ong.xu_ly_video(clip.nguon, clip.box_moi(khung=(5, 15))).vet[0]
    assert not v.ly_do.startswith(duong_ong.LY_DO_NHAY_LOAN) and "cat_som" not in v.thong_tin


def test_vet_thuong_khong_qua_soat(monkeypatch):
    """thu_de=False ⇒ soat_de không chạy ⇒ đường cũ byte-giống."""
    monkeypatch.setattr(soat_de, "soat_va_de_lai", lambda *a, **k: pytest.fail("vết thường không được soát"))
    v = duong_ong.xu_ly_video(tao_clip().nguon, tao_clip().box_moi()).vet[0]
    assert v.trang_thai == "render" and "soat" not in v.thong_tin


# ---- soat_va_de_lai trên track dựng tay

def _vet_lech(n: int = 40, cu: set[int] = frozenset({7, 8}), mat: set[int] = frozenset({14}), vang: set[int] = frozenset()):
    """Clip logo nhảy + track ĐÚNG mọi khung trừ `cu` (ô còn ở chỗ cũ trước cú nhảy, không có logo) và `mat` (không ô)."""
    clip = tao_clip(n, duong_di=_nhay, vang_khung=set(vang))
    x, y, w, h = clip.hop_that[3]
    mau = clip.nguon.doc(3)[y:y + h, x:x + w].astype(np.float32)
    track = []
    for i, (x, y, w, h) in enumerate(clip.hop_that):
        if i in mat or i in vang:
            track.append({"frame": i, "state": "hidden"})
            continue
        if i in cu:
            x, y = clip.hop_that[6][:2]
        track.append({"frame": i, "state": "detected", "x": x, "y": y, "w": w, "h": h, "score": 0.9})
    return clip, track, mau


def test_soat_doi_o_cu_va_them_o_mat_khong_tinh_dan_nham():
    """Khung vừa sót (logo ở chỗ mới) vừa dán nhầm (ô ở chỗ cũ không logo) ⇒ DỜI, không bỏ (R2b B2 iii)."""
    clip, track, mau = _vet_lech()
    tt = soat_de.soat_va_de_lai(clip.nguon, track, mau, 0.3)
    assert tt["sot_cuoi"] == [] and tt["bo"] == 0 and tt["luot1_doi"] == 3
    for i in (7, 8, 14):
        assert track[i]["state"] == "detected" and tam_lech(track[i], clip.hop_that[i]) <= 3, (i, track[i])


def test_soat_khong_dan_len_doan_khong_logo():
    """Đoạn logo tắt (màn kết sạch) ⇒ 0 ô đè ở đó (R2a C6-3)."""
    vang = set(range(30, 40))
    clip, track, mau = _vet_lech(vang=vang)
    soat_de.soat_va_de_lai(clip.nguon, track, mau, 0.3)
    assert all(track[i]["state"] == "hidden" for i in vang)


def test_soat_bo_o_dan_nham_thuan():
    """Ô đè nằm chỗ không có logo, khung đó logo tắt ⇒ bỏ ô (không render), đếm vào `bo`."""
    clip, track, mau = _vet_lech(vang={20})
    track[20] = {"frame": 20, "state": "detected", "x": 150, "y": 50, "w": 80, "h": 20, "score": 0.9}
    tt = soat_de.soat_va_de_lai(clip.nguon, track, mau, 0.3)
    assert track[20]["state"] == "hidden" and track[20]["soat_bo"] and tt["bo"] == 1


def test_khung_bi_cong_noi_dung_chan_tai_dinh_khong_tinh_sot():
    """Khung bị cổng nội dung chặn ĐÚNG chỗ logo ⇒ cố ý không đè, không tính sót, không dời."""
    clip, track, mau = _vet_lech(cu=set(), mat=set())
    track[10]["state"] = cong.CHAN_PHU_DE
    tt = soat_de.soat_va_de_lai(clip.nguon, track, mau, 0.3)
    assert tt["sot_cuoi"] == [] and track[10]["state"] == cong.CHAN_PHU_DE and "soat" not in track[10]


# ---- hình học: logo cắt mép, ô nới +4 px (R2b B2, R3b lưu ý 1)

def _khung_logo(x: int, y: int, W: int = 240, H: int = 200, seed: int = 3) -> tuple[np.ndarray, np.ndarray]:
    r = np.random.default_rng(seed)
    mau = cv2.GaussianBlur(r.uniform(0, 255, (66, 62)).astype(np.float32), (0, 0), 1.2)
    g = np.full((H, W), 90, np.float32) + r.normal(0, 3, (H, W)).astype(np.float32)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + 62), min(H, y + 66)
    g[y0:y1, x0:x1] = mau[y0 - y:y1 - y, x0 - x:x1 - x]
    return np.clip(g, 0, 255).astype(np.uint8), mau


@pytest.mark.parametrize("x,y", [(100, -12), (-12, -12), (-15, 80)])
def test_logo_cat_mep_o_kep_khung_la_sach_va_khong_dan_nham(x, y):
    g, mau = _khung_logo(x, y)
    H, W = g.shape
    m = sh.dung_mau_soat(mau, 62, 66)
    gfp, px, py = sh.anh_dem(g, m)
    dinh = sh.do_toan_khung(g, gfp, px, py, m, 0.5)
    assert dinh and abs(dinh[0][0] - x) <= 2 and abs(dinh[0][1] - y) <= 2, dinh
    e = {"x": max(0, x), "y": max(0, y), "w": min(W, x + 62) - max(0, x), "h": min(H, y + 66) - max(0, y)}
    assert sh.do_phu(dinh[0], m.tw, m.th, e, W, H) >= soat_de.PHU_SACH
    assert sh.diem_nham(gfp, px, py, e, m, gfp[py:py + H, px:px + W], W, H) >= 0.7


def test_o_noi_4px_van_khong_dan_nham():
    g, mau = _khung_logo(90, 60)
    H, W = g.shape
    m = sh.dung_mau_soat(mau, 62, 66)
    gfp, px, py = sh.anh_dem(g, m)
    e = {"x": 86, "y": 56, "w": 70, "h": 74}
    assert sh.diem_nham(gfp, px, py, e, m, gfp[py:py + H, px:px + W], W, H) >= 0.8


def test_logo_det_khong_sinh_dinh_ngoai_khung():
    """Mẫu dẹt 200×30: đệm theo trục ⇒ mọi đỉnh có phần trong khung > 0 (R3b lưu ý 1)."""
    r = np.random.default_rng(5)
    mau = cv2.GaussianBlur(r.uniform(0, 255, (30, 200)).astype(np.float32), (0, 0), 1.2)
    g = np.clip(np.full((240, 320), 90.0) + r.normal(0, 20, (240, 320)), 0, 255).astype(np.uint8)
    m = sh.dung_mau_soat(mau, 200, 30)
    gfp, px, py = sh.anh_dem(g, m)
    for x, y, _ in sh.do_toan_khung(g, gfp, px, py, m, -1.0):
        assert sh._phan_trong(x, y, 200, 30, 320, 240) > 0


# ---- ngưỡng + kết luận

def test_nguong_tran_070_khi_nen_roi():
    """nen95 = 0,52: trần 0,55 (R2a) cho θ_co < nen95 + 0,10 ⇒ dán giả lên nền; trần 0,70 giữ θ_co = 0,62 (R2b B4)."""
    track = [{"state": "detected", "score": 0.8} for _ in range(20)]
    th_co, th_khong = soat_de.nguong_soat(track, 0.52)
    assert th_co == pytest.approx(0.62) and 0.20 <= th_khong <= 0.35
    assert soat_de.nguong_soat(track, 0.30)[0] == pytest.approx(0.44)


def _kr(n):
    return [{"frame": i} for i in range(n)]


def test_ket_luan_dat_va_cac_nhanh_truot_co_goi_y():
    tt = {"sot_cuoi": [5], "bo": 0, "o_truoc": 100}
    assert soat_de.ket_luan(dict(tt), _kr(100), True, 30) == ""
    for tt2, kr, qua in ((dict(tt, sot_cuoi=[1, 2, 3, 40]), _kr(100), True),           # 4% > 2%
                         (dict(tt, sot_cuoi=list(range(500, 508))), _kr(1000), True),  # đoạn 8 > 6 khung
                         (dict(tt, bo=30), _kr(100), True),                           # bỏ 30% > 25%
                         (dict(tt), [], True), (dict(tt), _kr(100), False),
                         ({"loi": "x"}, _kr(10), True)):
        ly = soat_de.ket_luan(tt2, kr, qua, 30)
        assert soat_de.NHAN_GOI_Y in ly, (tt2, ly)


def test_ly_do_may_web_co_dong_goi_y_hoc_logo():
    from pathlib import Path
    js = (Path(__file__).resolve().parents[1] / "web/static/thay-logo-chung.js").read_text(encoding="utf-8")
    assert "/gợi ý học logo/" in js



def test_soat_khong_doi_o_dang_phu_logo_sang_dinh_thu_hai(monkeypatch):
    """Review PR #160 #2: khung có ô đang phủ đúng logo + một đỉnh thứ hai (logo lặp/nội dung giống) ⇒ GIỮ ô (không dời làm lộ logo),
    khung vẫn tính sót. Đột biến "dời theo đỉnh sót bất kể ô đang phủ" ⇒ ô chạy sang đỉnh 2 ⇒ đỏ."""
    clip, track, mau = _vet_lech(cu=set(), mat=set())
    goc, dem = soat_de.do_toan_khung, {"i": -1}

    def them_dinh(*a, **k):
        dem["i"] += 1
        d = goc(*a, **k)
        return d + [(CHO[3][0], CHO[3][1], 0.95)] if dem["i"] == 10 else d
    monkeypatch.setattr(soat_de, "do_toan_khung", them_dinh)
    monkeypatch.setattr(soat_de, "SO_LUOT", 1)  # lượt 2 có thể dời ngược về logo cũ, che mất lỗi lượt 1 ⇒ khoá 1 lượt
    tt = soat_de.soat_va_de_lai(clip.nguon, track, mau, 0.3)
    assert tam_lech(track[10], clip.hop_that[10]) <= 3, track[10]
    assert 10 in tt["sot_cuoi"]
