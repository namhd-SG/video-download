"""Luật miễn tay (plan khoanh-chay-lai v5 §3.2): người khoanh ≥2 khung của cùng logo ⇒ máy tự render; khoanh nhầm ⇒ KHÔNG đè.

Mỗi test cô lập một lớp phòng vệ (như tests/test_thay_logo_duong_ong.py): lớp khác bị tắt bằng monkeypatch khi cần để đột biến
của lớp đang xét thật sự đỏ (AC-3).
"""
from __future__ import annotations

import numpy as np
import pytest

from tests.thay_logo_tong_hop import RONG, CAO, tao_clip
from tiktok_music_downloader.thay_logo import cong, duong_ong
from tiktok_music_downloader.thay_logo import mien_tay as mt
from tiktok_music_downloader.thay_logo.box_moi import BoxMoi, gom_vet
from tiktok_music_downloader.thay_logo.mau import dung_mau_tay, no_box_moi
from tiktok_music_downloader.thay_logo.nguon_khung import NguonKhungMang


def _hai_canh(n_moi: int = 100, seed_a: int = 1, seed_b: int = 2) -> NguonKhungMang:
    """Hai cảnh tĩnh KHÔNG liên quan (A⊥B), mỗi cảnh n_moi khung, nhiễu nhẹ theo khung; không có logo nào."""
    rng = np.random.default_rng(0)
    canh = []
    for s in (seed_a, seed_b):
        r = np.random.default_rng(s)
        nen = r.uniform(30, 220, (CAO // 8, RONG // 8)).astype(np.float32)
        canh.append(np.kron(nen, np.ones((8, 8), np.float32)) + r.normal(0, 25, (CAO, RONG)).astype(np.float32))
    khung = [np.clip(c + rng.normal(0, 2, c.shape), 0, 255).astype(np.uint8) for c in canh for _ in range(n_moi)]
    return NguonKhungMang(khung)


def _tay(b: BoxMoi, logo: int = 0) -> BoxMoi:
    return BoxMoi(b.khung, b.x, b.y, b.w, b.h, nguon="tay", cum=logo)


# ---- logo thật: khoanh đúng 2 khung cách ≥1 s ⇒ render

def test_logo_that_hai_khung_cach_mot_giay_thi_render():
    clip = tao_clip(60)
    boxes = [_tay(b) for b in clip.box_moi(khung=(5, 45))]
    kq = duong_ong.xu_ly_video(clip.nguon, boxes, mien_tay=True)
    assert kq.trang_thai == "render", kq.ly_do
    assert len(kq.vet[0].khung_render) > 30


# ---- (iii) một box tay / (ii) nhiều box nhưng cách < 1 s

def test_mot_box_tay_khong_duoc_mien():
    clip = tao_clip(60)
    kq = duong_ong.xu_ly_video(clip.nguon, [_tay(clip.box_moi(khung=(5,))[0])], mien_tay=True)
    assert kq.trang_thai == "cho_nguoi" and kq.vet[0].ly_do == mt.LY_DO_THIEU_KHUNG


def test_ba_box_tay_cach_duoi_mot_giay_khong_ve_duong_cu():
    clip = tao_clip(60)
    kq = duong_ong.xu_ly_video(clip.nguon, [_tay(b) for b in clip.box_moi(khung=(10, 11, 12))], mien_tay=True)
    assert kq.trang_thai == "cho_nguoi" and kq.vet[0].ly_do == mt.LY_DO_THIEU_KHUNG


def test_moi_logo_so_rieng_phai_du_hai_khung():
    clip = tao_clip(60)
    b = clip.box_moi(khung=(5, 45))
    kq = duong_ong.xu_ly_video(clip.nguon, [_tay(b[0], 0), _tay(b[1], 1)], mien_tay=True)
    assert kq.trang_thai == "cho_nguoi"


# ---- (iv-b) mẫu k=2 là crop đơn, không trung bình; E2E A⊥B không đè

def test_mau_hai_box_la_crop_don_cua_box_som_hon():
    nguon = _hai_canh()
    b0, b1 = BoxMoi(150, 100, 300, 120, 40, "tay", 0), BoxMoi(50, 100, 300, 120, 40, "tay", 0)
    mau = dung_mau_tay(nguon, [b0, b1])
    x, y, w, h = no_box_moi(b1, RONG, CAO)
    assert np.array_equal(mau, nguon.doc(50)[y:y + h, x:x + w].astype(np.float32))


def test_hai_canh_truc_giao_khong_de_khi_tat_khop_cheo(monkeypatch):
    """Cô lập vế mẫu + vế phủ: tắt khớp chéo bỏ-một (vế a). Mẫu crop đơn cảnh A không bắt được cảnh B ⇒ 0 khung render."""
    nguon = _hai_canh()
    monkeypatch.setattr(mt, "khop_cheo_bo_mot", lambda ng, cl: (True, [1.0] * len(cl)))
    boxes = [BoxMoi(50, 100, 300, 120, 40, "tay", 0), BoxMoi(150, 100, 300, 120, 40, "tay", 0)]
    kq = duong_ong.xu_ly_video(nguon, boxes, mien_tay=True)
    assert sum(len(v.khung_render) for v in kq.vet) == 0


def test_hai_canh_truc_giao_bi_khop_cheo_chan():
    nguon = _hai_canh()
    boxes = [BoxMoi(50, 100, 300, 120, 40, "tay", 0), BoxMoi(150, 100, 300, 120, 40, "tay", 0)]
    qua, diem = mt.khop_cheo_bo_mot(nguon, boxes)
    assert not qua and max(diem) < 0.65
    kq = duong_ong.xu_ly_video(nguon, boxes, mien_tay=True)
    assert sum(len(v.khung_render) for v in kq.vet) == 0 and kq.vet[0].ly_do == mt.LY_DO_KHONG_KHOP_CHEO


# ---- (iv-c) vế phủ chỉ tính khung detected

def test_vet_phu_khong_tinh_khung_filled_hay_quy_dao():
    b = BoxMoi(40, 100, 300, 120, 40, "tay", 0)
    o = {"frame": 40, "x": 100, "y": 300, "w": 120, "h": 40}
    assert mt.vet_phu_moi_box([dict(o, state="detected")], [b])
    assert not mt.vet_phu_moi_box([dict(o, state="filled")], [b])
    assert not mt.vet_phu_moi_box([dict(o, state="detected", quy_dao=True)], [b])


# ---- (iv-d) một công thức phủ, nhất quán với _trung_box / _box_duoc_phu

def test_phu_vung_khoanh_nhat_quan_voi_trung_box():
    b = BoxMoi(10, 100, 100, 110, 40, "tay", 0)
    t_lech = {"x": 100, "y": 100, "w": 242, "h": 40}  # B nằm trong T, T rộng 2,2× lệch về một mép
    assert not mt.phu_vung_khoanh(t_lech, b) and not cong._trung_box(t_lech, b)
    t_trong = {"x": 126, "y": 106, "w": 88, "h": 33}  # T nằm trong B, nhỏ hơn 2,2× diện tích
    assert mt.phu_vung_khoanh(t_trong, b)  # phủ 2904/4400 = 0,66 ≥ 0,5, tâm lệch 15 ≤ 55
    b2 = BoxMoi(10, 100, 100, 140, 45, "tay", 0)
    assert mt.phu_vung_khoanh(t_trong, b2)  # 2904/6300 = 0,46 < 0,5 NHƯNG vết nằm gọn 100% trong hộp lỏng, ≥25% hộp (luon-de C2)
    t_ra_ngoai = {"x": 200, "y": 106, "w": 88, "h": 33}  # 40/88 bề rộng ra ngoài hộp: nằm trong < 85% và phủ < 50% ⇒ không phủ
    assert not mt.phu_vung_khoanh(t_ra_ngoai, b2)
    t_ti_hon = {"x": 160, "y": 110, "w": 30, "h": 20}  # gọn trong hộp nhưng chỉ 600/6300 < 25% ⇒ không phủ (vết bám vụn)
    assert not mt.phu_vung_khoanh(t_ti_hon, b2)
    t_dung = {"x": 102, "y": 101, "w": 106, "h": 38}
    assert mt.phu_vung_khoanh(t_dung, b) and cong._trung_box(t_dung, b)


def test_phu_vung_khoanh_chan_hop_phinh():
    b = BoxMoi(10, 100, 100, 40, 20, "tay", 0)
    assert not mt.phu_vung_khoanh({"x": 80, "y": 90, "w": 80, "h": 40}, b)  # 3200 > 2,5×800


# ---- (iv-e) ROI neo tâm chịu chênh cỡ; mẫu phẳng trượt sạch

@pytest.mark.parametrize("nho_truoc", [True, False])
def test_khop_cheo_chiu_hai_box_chenh_co(nho_truoc):
    clip = tao_clip(60)
    x, y, w, h = clip.hop_that[5]
    nho = BoxMoi(5, x, y, w, h, "tay", 0)
    x2, y2, w2, h2 = clip.hop_that[45]
    to = BoxMoi(45, x2 - w2 // 4, y2 - h2 // 4, w2 * 3 // 2, h2 * 3 // 2, "tay", 0)  # 2,25× diện tích, cùng tâm
    boxes = [nho, to] if nho_truoc else [BoxMoi(5, x - w // 4, y - h // 4, w * 3 // 2, h * 3 // 2, "tay", 0),
                                          BoxMoi(45, x2, y2, w2, h2, "tay", 0)]
    qua, diem = mt.khop_cheo_bo_mot(clip.nguon, boxes)
    assert qua, diem


def test_mau_phang_tra_truot_khong_nem_loi():
    nguon = NguonKhungMang([np.full((CAO, RONG), 128, np.uint8)] * 40)
    assert mt.diem_khop_tai(nguon, np.full((20, 40), 128.0, np.float32), BoxMoi(5, 100, 100, 40, 20)) == -1.0


# ---- (v-b) logo_so gộp logo trôi mờ thành 1 cụm

def test_logo_so_gop_hai_cho_khoanh_xa_nhau_thanh_mot_cum():
    """Logo trôi/nhảy xa + nền khác: không có số logo thì `gom_vet` tách 2 cụm 1 box (⇒ không bao giờ đủ 2 khung); cùng logo_so ⇒ 1 cụm."""
    nguon = _hai_canh()
    a, b = BoxMoi(50, 40, 420, 110, 40, "tay"), BoxMoi(150, 220, 100, 110, 40, "tay")
    assert len(gom_vet([a, b], nguon)) == 2
    assert len(gom_vet([BoxMoi(z.khung, z.x, z.y, z.w, z.h, "tay", 0) for z in (a, b)], nguon)) == 1


# ---- (v) không đường gỡ chặn nào chạy với cụm miễn tay

def test_mien_tay_khong_goi_duong_go_chan(monkeypatch):
    def cam(*a, **k):
        raise AssertionError("đường gỡ chặn bị gọi trong pha miễn tay")
    for ten in ("go_chan_le", "go_chan_theo_hinh", "de_khi_biet_cho"):
        monkeypatch.setattr(cong, ten, cam)
    monkeypatch.setattr(duong_ong, "lap_qua_chu", cam)
    monkeypatch.setattr(duong_ong, "bam_lai_doan_mat", cam)
    monkeypatch.setattr(duong_ong, "_logo_de_chu", cam)
    monkeypatch.setattr(duong_ong, "mau_giong_phu_de", cam)
    monkeypatch.setattr(duong_ong, "DE_KHI_BIET", True)
    clip = tao_clip(60, phu_de_vien_den=range(20, 30))
    duong_ong.xu_ly_video(clip.nguon, [_tay(b) for b in clip.box_moi(khung=(5, 45))], mien_tay=True)


# ---- CLI tiến trình con: --mien-tay truyền xuống lõi; thiếu cờ = False (prod không đổi)

@pytest.mark.parametrize("co, mong", [([], False), (["--mien-tay"], True)])
def test_chay_mot_video_truyen_co_mien_tay(tmp_path, monkeypatch, co, mong):
    from tiktok_music_downloader.thay_logo import chay_mot_video
    nhan = {}
    monkeypatch.setattr(chay_mot_video, "xu_ly", lambda *a, **k: nhan.update(k) or {"trang_thai": "cho_nguoi"})
    (tmp_path / "b.json").write_text("[]")
    goi = ["--video", "v", "--boxes", str(tmp_path / "b.json"), "--out", "o", "--db", str(tmp_path / "l.db"), "--files", "f",
           "--nguon-video", "drive", "--ffmpeg", "ffmpeg"]
    assert chay_mot_video.main(goi + co) == 0 and nhan["mien_tay"] is mong


# ---- luôn đè (plan 261209-thay-logo-luon-de R2a C2 + R3a B1): hộp tay lỏng ⇒ co hộp; logo sát mép ⇒ ROI đệm mép

def test_khop_cheo_logo_sat_mep_phai():
    """Logo cách mép phải 2 px (job 22 162 k36): ROI kẹp mép làm mẫu nới 10% không trượt tới chỗ ⇒ 0,18; ROI đệm mép ⇒ qua."""
    w = tao_clip(1).hop_that[0][2]
    clip = tao_clip(60, duong_di=lambda i: (RONG - w - 2, 300) if i >= 40 else (100 + i, 200))
    cl = []
    for i in (5, 25, 50):
        x, y, ww, hh = clip.hop_that[i]
        cl.append(BoxMoi(i, x - 3, y - 3, min(RONG, x + ww + 3) - (x - 3), hh + 6, "tay", 0))
    qua, diem = mt.khop_cheo_bo_mot(clip.nguon, cl)
    assert qua and min(diem) >= 0.85, diem


def test_co_hop_tim_o_logo_chung_trong_hop_long():
    clip = tao_clip(60)

    def long(i, l, t, r, b):
        x, y, w, h = clip.hop_that[i]
        return BoxMoi(i, x - l, y - t, w + l + r, h + t + b, "tay", 0)

    cl = [long(5, 30, 25, 20, 20), long(30, 10, 30, 40, 15), long(55, 25, 10, 25, 35)]
    co = mt.co_hop(clip.nguon, cl)
    lech = {(b.x - clip.hop_that[b.khung][0], b.y - clip.hop_that[b.khung][1], b.w, b.h) for b in co}
    assert len(lech) == 1  # cùng một ô logo ở mọi khung (căn lệch đúng)
    dx, dy, w, h = lech.pop()
    lw, lh = clip.hop_that[5][2:]
    assert w * h >= mt.CO_SAN_DIEN_TICH * max(b.w * b.h for b in cl)
    assert abs(dx) <= 0.2 * lw and dx + w >= 0.8 * lw  # ô bắt đầu sát mép trái logo và phủ phần lớn bề ngang
    qua, _ = mt.khop_cheo_bo_mot(clip.nguon, co)
    kq = duong_ong.xu_ly_video(clip.nguon, cl, mien_tay=True)
    assert qua and kq.trang_thai == "render" and len(kq.vet[0].khung_render) > 50  # vế phủ trên hộp GỐC qua (vế "nằm gọn")


def test_hai_canh_truc_giao_hai_muoi_seed_khong_de():
    """A⊥B 20 cặp seed: co hộp + rào min(diem) ≥ 0,45 + soát + vế phủ ⇒ 0 khung render (R3b lưu ý 3: kiểm E2E, không kiểm điểm)."""
    for k in range(20):
        nguon = _hai_canh(seed_a=1 + 2 * k, seed_b=2 + 2 * k)
        boxes = [BoxMoi(50, 100, 300, 120, 40, "tay", 0), BoxMoi(150, 100, 300, 120, 40, "tay", 0)]
        kq = duong_ong.xu_ly_video(nguon, boxes, mien_tay=True)
        assert sum(len(v.khung_render) for v in kq.vet) == 0, k


def test_co_hop_khop_yeu_duoi_rao_thi_khong_khop_cheo(monkeypatch):
    """Co hộp xong khớp chéo vẫn < RAO_THU_DE ⇒ giữ LY_DO_KHONG_KHOP_CHEO, không dò."""
    nguon = _hai_canh()
    boxes = [BoxMoi(50, 100, 300, 120, 40, "tay", 0), BoxMoi(150, 100, 300, 120, 40, "tay", 0)]
    monkeypatch.setattr(duong_ong, "xu_ly_vet", lambda *a, **k: pytest.fail("không được dò"))
    kq = duong_ong.xu_ly_video(nguon, boxes, mien_tay=True)
    assert kq.vet[0].ly_do == mt.LY_DO_KHONG_KHOP_CHEO and "khop_cheo_co" in kq.vet[0].thong_tin


def test_hop_tay_long_kieu_162_co_hop_cuu_va_render():
    """Hộp tay lỏng gấp đôi (logo nhỏ trong hộp to, kiểu job 22 video 162): khớp chéo hộp gốc TRƯỢT, co hộp cứu ⇒ render. Đột biến vô hiệu
    `co_hop` hoặc bỏ nhánh co hộp trong `_xu_ly_cum_mien_tay` ⇒ đỏ (R4a đột biến 162; R5a giữ nguyên `_xu_ly_cum_mien_tay`)."""
    clip = tao_clip(60)

    def long(i, l, t, r, b):
        x, y, w, h = clip.hop_that[i]
        return BoxMoi(i, max(0, x - l), max(0, y - t), w + l + r, h + t + b, "tay", 0)

    cl = [long(5, 60, 50, 40, 40), long(30, 20, 60, 80, 30), long(55, 50, 20, 50, 70)]
    qua, _ = mt.khop_cheo_bo_mot(clip.nguon, cl)
    kq = duong_ong.xu_ly_video(clip.nguon, cl, mien_tay=True)
    assert not qua and kq.trang_thai == "render" and len(kq.vet[0].khung_render) > 50
    assert kq.vet[0].thong_tin.get("co_hop")
