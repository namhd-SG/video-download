"""Lõi thay logo trên clip TỔNG HỢP có ground truth: đường ống chạy đúng, và mỗi lớp an toàn có ĐỘT BIẾN chứng minh nó đang chặn.

Mẫu mỗi test an toàn: (1) có lớp ⇒ không khung nguy hiểm nào được render; (2) gỡ đúng lớp đó bằng monkeypatch ⇒ khung nguy hiểm
LỌT vào danh sách render. Vế (2) là bằng chứng fixture có sức phân định — thiếu nó thì vế (1) xanh cũng không nói lên gì.

Các test "phụ đề / khối chữ không bao giờ được render" là hợp đồng của LỚP CỔNG khi TẮT đè-khi-biết-chỗ (`duong_ong.DE_KHI_BIET`).
User đã thay bất biến đó cho ca máy BIẾT chỗ logo (USER-QUYET 16/10 11:29 "đề lên chữ dc mà đừng sợ"; 21/10 16:32 "đè lên gì cung dc")
⇒ khi bật (mặc định), khung bị cổng nội dung chặn mà biết chỗ được đè lại — hợp đồng đó ở test_thay_logo_de_khi_biet_cho.py.
"""
import pytest

pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless (chưa có trong deps chính tới bước tích hợp)")

import cv2  # noqa: E402
from thay_logo_tong_hop import tam_lech, tao_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import qua_chu as qua_chu_mod  # noqa: E402
from tiktok_music_downloader.thay_logo import cong, dinh_vi as dinh_vi_mod, duong_ong, mau as mau_mod  # noqa: E402
from tiktok_music_downloader.thay_logo.box_moi import BoxMoi  # noqa: E402


def _vet(clip):
    kq = duong_ong.xu_ly_video(clip.nguon, clip.box_moi())
    assert len(kq.vet) == 1
    return kq.vet[0]


def test_watermark_chu_troi_duoc_dinh_vi_va_render_dung_cho():
    clip = tao_clip()
    v = _vet(clip)
    assert v.trang_thai == "render"
    assert v.khop["qua_cong"] and v.khop["lech"] == 0
    assert len(v.khung_render) >= 50
    assert max(tam_lech(e, clip.hop_that[e["frame"]]) for e in v.khung_render) <= 3


def test_cum_hai_box_tu_render_cum_mot_box_troi_bi_bo_im():
    """USER-QUYET:2411/:2421 bỏ cổng ≥3 ô: cụm 2 box tự render đúng chỗ. Cụm 1 box mà vết TRÔI (không đứng yên) ⇒ rào S1 bỏ im
    (`bo_cum_yeu`: không đè, không chặn video, `khung_chan=[]`); video 0 vết render ⇒ `cho_nguoi` có lý do đọc được."""
    clip = tao_clip()
    kq = duong_ong.xu_ly_video(clip.nguon, clip.box_moi(khung=(5, 15), nguon="tay"))
    v = kq.vet[0]
    assert kq.trang_thai == "render" and v.trang_thai == "render" and len(v.khung_render) >= 50
    assert max(tam_lech(e, clip.hop_that[e["frame"]]) for e in v.khung_render) <= 3
    kq = duong_ong.xu_ly_video(clip.nguon, clip.box_moi(khung=(30,), nguon="tay"))
    v = kq.vet[0]
    assert v.trang_thai == duong_ong.BO_CUM_YEU and v.khung_render == [] and v.khung_chan == []
    assert kq.trang_thai == "cho_nguoi" and kq.vet_bi_bo == [] and kq.ly_do.startswith("0/1 vết đủ điều kiện render")
    assert duong_ong.LY_DO_CUM_YEU in kq.ly_do


def test_cum_gia_mot_box_bi_bo_im_video_van_render():
    """Một watermark thật + một box agy gọi nhầm nội dung (1 box): cụm giả KHÔNG biến mất — nằm trong `vet_bo_qua` (`bo_cum_yeu`), không
    dán logo, không chặn video (R4a S1/S2: 1-box trượt ⇒ bỏ im)."""
    clip = tao_clip()
    kq = duong_ong.xu_ly_video(clip.nguon, clip.box_moi(cum=1) + [clip.box_gia(cum=2)])
    assert [v.trang_thai for v in kq.vet] == ["render", duong_ong.BO_CUM_YEU]
    assert kq.trang_thai == "render" and kq.vet_bi_bo == [] and kq.ly_do == ""
    assert [b["nhan"] for b in kq.vet_bo_qua] == ["cụm 2"] and kq.vet[1].khung_render == [] and kq.vet[1].khung_chan == []


def test_chi_cum_gia_thi_khong_co_khung_nao_duoc_render():
    clip = tao_clip()
    kq = duong_ong.xu_ly_video(clip.nguon, [clip.box_gia()])
    assert kq.trang_thai == "cho_nguoi" and all(not v.khung_render for v in kq.vet)


def test_khong_co_box_thi_cho_nguoi_co_ly_do():
    kq = duong_ong.xu_ly_video(tao_clip().nguon, [])
    assert kq.vet == [] and kq.trang_thai == "cho_nguoi" and kq.ly_do


def test_gom_vet_theo_cum_va_vi_tri_khong_theo_co():
    from tiktok_music_downloader.thay_logo.box_moi import gom_vet
    # cùng số cụm, cỡ lệch >35% (agy lúc rộng lúc hẹp) ⇒ vẫn MỘT cụm; khác số cụm ở chỗ khác ⇒ cụm riêng
    a = [BoxMoi(i, 10 + 40 * i, 10, 100 - 25 * (i % 2), 30, cum=1) for i in range(4)]
    b = [BoxMoi(i, 50, 300, 220, 70, cum=2) for i in range(3)]
    cum = gom_vet(a + b)
    assert sorted(len(c) for c in cum) == [3, 4]
    assert {z.cum for c in cum for z in c if len(c) == 4} == {1}


def test_gom_vet_cung_cho_chong_nhau_khong_nhan_la_mot_cum():
    from tiktok_music_downloader.thay_logo.box_moi import gom_vet
    cum = gom_vet([BoxMoi(0, 100, 100, 80, 30), BoxMoi(9, 104, 102, 70, 28)])
    assert len(cum) == 1


def test_gom_vet_giong_hinh_gop_du_khac_cho():
    """Không nhãn, không chồng vị trí, nhưng crop GIỐNG nhau (logo trôi) ⇒ một cụm; crop nền khác hẳn ⇒ cụm riêng."""
    from tiktok_music_downloader.thay_logo.box_moi import gom_vet
    clip = tao_clip()
    t = [clip.box_moi(khung=(5, 45))[0], clip.box_moi(khung=(5, 45))[1], clip.box_gia(25)]
    cum = gom_vet(t, clip.nguon)
    assert sorted(len(c) for c in cum) == [1, 2]


def test_khung_filled_duoc_render_con_predicted_thi_khong():
    track = [{"frame": 0, "state": "detected"}, {"frame": 1, "state": "filled"}, {"frame": 2, "state": "predicted"},
             {"frame": 3, "state": "hidden"}, {"frame": 4, "state": "hidden_sub"}]
    assert [e["frame"] for e in cong.khung_duoc_render(track, True)] == [0, 1]
    assert cong.khung_duoc_render(track, False) == []
    assert [e["frame"] for e in cong.khung_con_watermark_khong_thay([dict(e, x=0) for e in track])] == [4]


def test_cong_khop_mot_box_mo_sai_khong_giet_vet_dung():
    track = [{"frame": i, "x": 100, "y": 100, "w": 50, "h": 20, "state": "detected"} for i in range(10)]
    dung = [BoxMoi(i, 100, 100, 50, 20) for i in (1, 3, 5)]
    sai = BoxMoi(7, 300, 400, 50, 20)
    assert cong.cong_khop(track, dung + [sai])["qua_cong"]
    assert not cong.cong_khop(track, [dung[0], sai, BoxMoi(8, 320, 420, 50, 20)])["qua_cong"]


# Job 2 (20/10, "Test 03_12"): logo trong suốt trôi; cụm 0 gom 3 box agy ở 3 chỗ, vết bám má/mắt. Toạ độ thật từ tl_box_moi + track.json.
_CUM_JOB2 = [BoxMoi(115, 192, 97, 61, 53), BoxMoi(192, 97, 110, 54, 56), BoxMoi(422, 182, 79, 43, 30)]


def _track_job2(k115: dict) -> list[dict]:
    return [dict({"frame": 115, "x": 215, "y": 225, "w": 60, "h": 52, "score": 0.324}, **k115),  # má, cách box mồi ~130 px
            {"frame": 192, "state": "hidden"},  # vết không phủ khung này
            {"frame": 422, "state": "detected", "x": 166, "y": 79, "w": 68, "h": 59, "score": 0.776}]  # trùng box (logo đè mắt)


def test_cong_khop_khung_box_bi_chan_ma_vet_lech_thi_dem_lech():
    """Vết bám mặt qua cổng chỉ nhờ 1 box khớp khi box kia rơi vào khung bị cổng nội dung chặn ⇒ phải trượt cổng — kể cả khi ô đó
    mang `giu_chan` (đoạn chặn bị gỡ một phần, hoặc nối qua chữ mà hai đầu cùng nằm trên mặt)."""
    for k115 in ({"state": cong.CHAN_NET}, {"state": cong.CHAN_NET, "giu_chan": True}):
        kq = cong.cong_khop(_track_job2(k115), _CUM_JOB2)
        assert (kq["khop"], kq["lech"], kq["track_vang"]) == (1, 1, 1)
        assert not kq["qua_cong"]
    assert not cong.cong_khop(_track_job2({"state": "detected"}), _CUM_JOB2)["qua_cong"]  # đối chứng: đúng như prod 20/10


def _track_chan(k: int, **o) -> list[dict]:
    track = [{"frame": i, "x": 100, "y": 100, "w": 50, "h": 20, "state": "detected", "score": 0.8} for i in range(10)]
    for i in (k - 1, k, k + 1):
        track[i] = dict(track[i], state=cong.CHAN_NET, x=300)  # bị chặn và lệch box
    track[k] = dict(track[k], **o)
    return track


@pytest.mark.parametrize("o", [
    {"x": 100},  # một ô trong ±1 trùng box: vết có mặt đúng chỗ, chỉ bị chặn
    {"state": "filled"},  # ô DA_CHAC xét trước như cũ ⇒ không vào nhánh chặn
], ids=["mot-o-trung", "da-chac-truoc"])
def test_cong_khop_o_bi_chan_khong_lam_hong_vet_dung(o):
    boxes = [BoxMoi(1, 100, 100, 50, 20), BoxMoi(5, 100, 100, 50, 20)]
    track = _track_chan(5, **o)
    if o.get("state") == "filled":
        track[5]["x"] = 100
    kq = cong.cong_khop(track, boxes)
    assert kq["lech"] == 0 and kq["qua_cong"]


@pytest.mark.parametrize("o", [
    {"score": None},  # ô lấp mù: toạ độ giữ góc cũ, bộ dò không bắt gì ở đó
    {"state": "hidden_hinh"},  # kiểm hình đã bác: không có logo ở đó
    {"giu_chan": True, "qua_chu_khop": True},  # nối qua chữ, đường nối đi qua box ⇒ ô lệch là dò sai dưới chữ
], ids=["lap-mu", "kiem-hinh-bac", "qua-chu-khop"])
def test_cong_khop_o_bi_chan_khong_phai_bang_chung_thi_la_vang(o):
    boxes = [BoxMoi(1, 100, 100, 50, 20), BoxMoi(5, 100, 100, 50, 20)]
    track = _track_chan(5, **o)
    for i in (4, 6):
        track[i] = dict(track[i], **o)
    kq = cong.cong_khop(track, boxes)
    assert (kq["khop"], kq["lech"], kq["track_vang"]) == (1, 0, 1) and kq["qua_cong"]


# --- Lớp: bộ lọc ứng viên phụ đề trong C (chữ trắng viền đen) ---

def test_logo_de_len_phu_de_vien_den():
    """USER-QUYET:2420: "dán lên người hoặc phụ đề không quan trọng, logo thì chắc chắn phải đè" ⇒ khung có phụ đề viền đen đè lên
    logo VẪN được thay (không cổng/lọc phụ đề nào chặn)."""
    clip = tao_clip(phu_de_vien_den=range(20, 30))
    v = _vet(clip)
    assert {e["frame"] for e in v.khung_render} & clip.khung_phu_de


# --- Lớp: cổng vành ngang (phụ đề trắng BÓNG MỜ, không viền đen — lỗ Test 02 _3) ---

def test_logo_de_len_phu_de_bong_mo():
    clip = tao_clip(phu_de_bong_mo=range(20, 30))
    v = _vet(clip)
    assert {e["frame"] for e in v.khung_render} & clip.khung_phu_de


# --- Lớp: cổng tương phản HỌC theo video (icon đặc không được bị giết) ---

def test_icon_dac_tuong_phan_cao_van_duoc_render():
    clip = tao_clip(icon_dac=True)
    v = _vet(clip)
    assert v.trang_thai == "render" and v.dem_chan[cong.CHAN_TUONG_PHAN] == 0


def test_icon_trang_tren_nen_den_duoc_render_nho_tat_loc_phu_de_khi_mau_giong_phu_de():
    """Nét >215 sát nền <45 trùng định nghĩa 'phụ đề' của bộ lọc ứng viên + cổng phụ đề. Trước đây watermark trắng-trên-đen bị loại
    hết (an toàn nhưng vô ích: Helixa, v30 của Test 03). Nay mẫu CHÍNH NÓ giống phụ đề ⇒ lọc/cổng phụ đề không phân định được ⇒ tắt
    cho vết đó; vẫn phải khớp mẫu mạnh + qua cổng khớp mồi mới được render."""
    clip = tao_clip(icon_dac=True, icon_nen=20.0, icon_tam=240.0)
    v = _vet(clip)
    assert v.trang_thai == "render" and len(v.khung_render) >= 50
    assert max(tam_lech(e, clip.hop_that[e["frame"]]) for e in v.khung_render) <= 3


# --- Lớp: cổng tương phản chặn nội dung tương phản cao nằm trong box ---

# --- Lớp: cổng khớp box mồi (mẫu sai tự nhất quán) ---

def _track_lech(clip, dx=120):
    return [{"frame": i, "x": x + dx, "y": y, "w": w, "h": h, "state": "detected"}
            for i, (x, y, w, h) in enumerate(clip.hop_that)]


def test_track_lech_box_moi_bi_cong_khop_chan():
    clip = tao_clip()
    mau = mau_mod.dung_mau_sach(clip.nguon, clip.box_moi()[0], clip.box_moi())
    kq = duong_ong.ap_moi_cong(clip.nguon, _track_lech(clip), mau, clip.box_moi())
    assert kq.khop["lech"] >= 3 and kq.khung_render == [] and kq.trang_thai == "cho_nguoi"


def test_dot_bien_bo_cong_khop_thi_render_len_noi_dung(monkeypatch):
    clip = tao_clip()
    mau = mau_mod.dung_mau_sach(clip.nguon, clip.box_moi()[0], clip.box_moi())
    monkeypatch.setattr(cong, "cong_khop", lambda track, boxes, can=3: {"qua_cong": True})
    kq = duong_ong.ap_moi_cong(clip.nguon, _track_lech(clip), mau, clip.box_moi())
    assert kq.khung_render and min(tam_lech(e, clip.hop_that[e["frame"]]) for e in kq.khung_render) > 100


def test_cong_khop_box_ma_track_vang_khong_tinh_lech():
    track = [{"frame": 0, "state": "hidden"}, {"frame": 1, "x": 0, "y": 0, "w": 10, "h": 10, "state": "detected"}]
    track[1]["frame"] = 5
    kq = cong.cong_khop(track, [BoxMoi(0, 500, 500, 10, 10), BoxMoi(5, 0, 0, 10, 10)], can=1)
    assert kq == {"khop": 1, "lech": 0, "track_vang": 1, "qua_cong": True}


# --- Lớp: từ chối mẫu tự học trôi sang nội dung ---

def test_tu_hoc_tu_choi_mau_moi_lech_mau_cu(monkeypatch):
    clip = tao_clip()
    mau = mau_mod.dung_mau_sach(clip.nguon, clip.box_moi()[0], clip.box_moi())
    track_nen = _track_lech(clip, dx=150)  # khung "chắc" nằm trên nền trơn ⇒ trung vị crop là nền
    moi, nhan = mau_mod.tu_hoc_mau(clip.nguon, track_nen, mau)
    assert not nhan and moi is mau
    monkeypatch.setattr(mau_mod, "NCC_TU_HOC_TOI_THIEU", -1.0)
    moi, nhan = mau_mod.tu_hoc_mau(clip.nguon, track_nen, mau)
    assert nhan and moi is not mau


# --- Lớp: cổng NÉT LẠ (§5c.2) — khối chữ nằm GỌN trong box mà C vẫn "chắc" ---

def test_logo_de_len_khoi_chu_trong_box():
    from thay_logo_tong_hop import dan_khoi_trong_box
    clip = tao_clip()
    dan_khoi_trong_box(clip, range(30, 37))
    v = _vet(clip)
    assert {e["frame"] for e in v.khung_render} & clip.khung_phu_de


@pytest.mark.parametrize("kw", [{}, {"icon_dac": True}])
def test_cong_net_la_khong_chan_watermark_sach(kw):
    v = _vet(tao_clip(**kw))
    assert v.dem_chan[cong.CHAN_NET] == 0 and not v.net_la_pho_bien


def test_net_la_pho_bien_chi_gan_co_khong_tu_nang_trang_thai():
    track = [{"frame": i, "state": "detected"} for i in range(10)] + [{"frame": 10, "state": "hidden_ring"}]
    ti_le = {i: 0.2 for i in range(11)}
    assert cong.cong_net_la(track, ti_le) is True
    assert track[10]["state"] == "hidden_ring"  # cổng chỉ HẠ khung detected, không bao giờ nâng


def test_vet_vong_hai_tu_box_sot_duoc_do_lai_qua_rao_s1_khong_box_nao_roi_mat(monkeypatch):
    """Box mà vết vòng một không phủ ⇒ vòng hai DÒ LẠI và tự render (USER-QUYET:2421). Vết vòng hai 1 box không đứng yên ⇒ rào S1 bỏ im
    (`bo_cum_yeu`), không dán khung nào; box sót vẫn có dấu vết riêng."""
    a = [BoxMoi(k, 10, 10, 40, 20, cum=0) for k in (0, 5, 10)]
    sot = BoxMoi(15, 300, 200, 40, 20, cum=0)  # cùng số cụm nhưng ở chỗ khác: vết của cụm 0 không phủ
    goi = []

    def gom_gia(boxes, nguon):
        return [list(boxes)]

    def vet_gia(nguon, cl, moi_box=None):
        goi.append(list(cl))
        dau = cl[0]
        return duong_ong.KetQuaVet("render", len(cl), track=[{"frame": f, "x": dau.x, "y": dau.y, "w": dau.w, "h": dau.h} for f in range(20)],
                                   khung_render=[{"frame": f} for f in range(20)])
    monkeypatch.setattr(duong_ong, "gom_vet", gom_gia)
    monkeypatch.setattr(duong_ong, "xu_ly_vet", vet_gia)
    kq = duong_ong.xu_ly_video(object(), a + [sot])
    assert [len(c) for c in goi] == [4, 1]  # vòng hai dò lại box sót
    vong_hai = kq.vet[1]
    assert vong_hai.trang_thai == duong_ong.BO_CUM_YEU and vong_hai.khung_render == [] and vong_hai.khung_chan == []
    assert len(kq.vet) == 2 and vong_hai.box_cum == 1 and kq.trang_thai == "render"


def _nguon_logo_o(x: int, y: int, w: int = 40, h: int = 16, rong: int = 240, cao: int = 160, n: int = 3):
    """Khung xám có cùng một mảng hoa văn (logo) ở (x, y) — đủ để dựng mẫu từ crop."""
    import numpy as np

    from tiktok_music_downloader.thay_logo.nguon_khung import NguonKhungMang

    rng = np.random.default_rng(7)
    logo = rng.integers(0, 255, (h, w), dtype=np.uint8)
    khung = []
    for _ in range(n):
        g = rng.integers(90, 110, (cao, rong), dtype=np.uint8)
        g[y:y + h, x:x + w] = logo
        khung.append(g)
    return NguonKhungMang(khung)


def test_box_moi_sat_mep_phai_duoi_van_dung_duoc_mau():
    """Test 03_22: box agy sát mép phải — nới 10% vượt khung 1 px ⇒ lát cắt hụt ⇒ 'không dựng được mẫu'. Kẹp biên ⇒ dựng được."""
    nguon = _nguon_logo_o(200, 144)  # logo chạm mép phải (240) và mép dưới (160)
    moi = BoxMoi(0, 200, 144, 40, 16)
    assert mau_mod.no_box_moi(moi) != mau_mod.no_box_moi(moi, 240, 160)  # nới thô vượt khung
    assert mau_mod.dung_mau_sach(nguon, moi, [BoxMoi(k, 200, 144, 40, 16) for k in range(3)]) is not None


def test_box_moi_giua_khung_kep_bien_khong_doi_gi():
    nguon = _nguon_logo_o(100, 60)
    moi = BoxMoi(0, 100, 60, 40, 16)
    assert mau_mod.no_box_moi(moi) == mau_mod.no_box_moi(moi, 240, 160)
    assert mau_mod.dung_mau_sach(nguon, moi, [BoxMoi(k, 100, 60, 40, 16) for k in range(3)]) is not None


# --- Dọn lỗi GĐ1: đếm box tĩnh, bỏ dò hạt giống nhỏ ---

def test_hat_giong_agy_nho_van_duoc_do(monkeypatch):
    """08/12 (user "che được là chính"): cụm < CUM_LON box agy vẫn chạy `xu_ly_vet` để vết ĐỨNG YÊN được tự thay (v159 Rythmix)."""
    goi = []
    monkeypatch.setattr(duong_ong, "xu_ly_vet", lambda nguon, cl, *a, **k: goi.append(list(cl)) or duong_ong.KetQuaVet("cho_nguoi", len(cl)))
    monkeypatch.setattr(duong_ong, "gom_vet", lambda boxes, nguon: [list(boxes)])
    agy = [BoxMoi(0, 10, 10, 40, 20, cum=4), BoxMoi(5, 10, 10, 40, 20, cum=4)]
    kq = duong_ong.xu_ly_video(object(), agy)
    assert len(goi) == 1 and kq.trang_thai == "cho_nguoi"


def _vet_render(toa_do, diem=0.9):
    khung = [{"frame": f, "state": "detected", "score": diem, "x": x, "y": y, "w": 40, "h": 20} for f, (x, y) in enumerate(toa_do)]
    return duong_ong.KetQuaVet("render", 1, track=khung, khung_render=list(khung), khung_chan=[dict(khung[0], state="hidden_hinh")])


def test_rao_s1_cum_mot_box(monkeypatch):
    """1 box agy: vết đứng yên ≥ DUNG_YEN_KHUNG_MIN khung VÀ p50_det ≥ T_DET ⇒ render; vết di chuyển (v24 L2), vết ngắn, hay điểm dò thấp
    ⇒ `bo_cum_yeu` (bỏ im, `khung_chan=[]` — không rò khung vào `che`)."""
    n = duong_ong.DUNG_YEN_KHUNG_MIN
    ca = {"yen": ([(300, 200)] * n, 0.9), "chay": ([(300 + 3 * f, 200) for f in range(n)], 0.9),
          "ngan": ([(300, 200)] * (n - 1), 0.9), "diem_thap": ([(300, 200)] * n, duong_ong.T_DET - 0.01)}
    for ten, (toa_do, diem) in ca.items():
        monkeypatch.setattr(duong_ong, "gom_vet", lambda boxes, nguon: [list(boxes)])
        monkeypatch.setattr(duong_ong, "xu_ly_vet", lambda nguon, cl, *a, _t=toa_do, _d=diem, **k: _vet_render(_t, _d))
        kq = duong_ong.xu_ly_video(object(), [BoxMoi(0, 300, 200, 40, 20, cum=1)])
        v = kq.vet[0]
        assert v.trang_thai == ("render" if ten == "yen" else duong_ong.BO_CUM_YEU), ten
        if ten != "yen":
            assert v.khung_render == [] and v.khung_chan == [] and kq.trang_thai == "cho_nguoi", ten


def test_vong_hai_box_sot_trung_vet_vong_mot_khac_van_gop_va_render(monkeypatch):
    """Cắt sớm 2c phải đứng SAU `_vet_da_giai_thich`: box sót của cụm 0 nằm đúng chỗ vết cụm 1 ⇒ gộp vào vết đó, video vẫn `render`,
    không đánh `cho_nguoi` oan và không dò thêm lượt nào."""
    a = [BoxMoi(k, 10, 10, 40, 20, cum=0) for k in (0, 5, 10)]
    b = [BoxMoi(k, 300, 200, 40, 20, cum=1) for k in (0, 5, 10)]
    sot = BoxMoi(15, 300, 200, 40, 20, cum=0)
    lan = []

    def gom_gia(boxes, nguon):
        lan.append(1)
        return [a + [sot], b] if len(lan) == 1 else [list(boxes)]

    goi = []

    def vet_gia(nguon, cl, moi_box=None):
        goi.append(list(cl))
        dau = cl[0]
        return duong_ong.KetQuaVet("render", len(cl), track=[{"frame": f, "x": dau.x, "y": dau.y, "w": dau.w, "h": dau.h} for f in range(20)],
                                   khung_render=[{"frame": f} for f in range(20)])
    monkeypatch.setattr(duong_ong, "gom_vet", gom_gia)
    monkeypatch.setattr(duong_ong, "xu_ly_vet", vet_gia)
    kq = duong_ong.xu_ly_video(object(), a + [sot] + b)
    assert [len(c) for c in goi] == [4, 3] and len(lan) == 2
    assert kq.trang_thai == "render" and len(kq.vet) == 2
    assert kq.vet[1].box_cum == 4 and kq.vet[1].thong_tin["cum_gop"] == 1


def _cam_goi(monkeypatch, *ten):
    for t in ten:
        monkeypatch.setattr(duong_ong, t, lambda *a, _t=t, **k: pytest.fail(f"cắt sớm mà vẫn gọi {_t}"))


def test_xu_ly_vet_rot_bang_chung_cat_som_khong_doc_lai_video(monkeypatch):
    """2b: `_bang_chung` chỉ chấm trên `det` sau theo_vet ⇒ rớt thì trả `cho_nguoi` NGAY, không chạy 4 lượt đọc video sau. Track tối
    thiểu thuần RAM vẫn đủ khung (track.json.gz/tl_vet cùng độ dài), `khop={}` (tl_vet.khop NULL = chưa qua cổng), cờ `cat_som`."""
    clip = tao_clip()
    ly = "điểm khớp trung vị 0.30 không tách khỏi nền nhiễu của video (0.40): có thể là nội dung"  # lỗi CỨNG (nhảy loạn giờ mềm)
    monkeypatch.setattr(duong_ong, "_bang_chung", lambda *a, **k: ly)
    _cam_goi(monkeypatch, "bo_moi_chu", "bam_lai_doan_mat", "kiem_hinh_truoc_dan", "ap_moi_cong", "gan_moc_ai", "theo_lo_trinh")
    v = duong_ong.xu_ly_vet(clip.nguon, clip.box_moi())
    assert v.trang_thai == "cho_nguoi" and v.ly_do == ly and v.khung_render == []
    assert v.khop == {} and v.thong_tin["cat_som"] is True and "nen95" in v.thong_tin
    assert len(v.track) == clip.nguon.so_khung() and v.doan and v.nhay is not None
    assert any(e.get("state") == "detected" for e in v.track)  # quỹ đạo thô còn cho nhật ký
    assert all("diem_tot" in e and "loc_pd" in e for e in v.track)
    assert v.tuong_phan_mau > 0 and v.ncc_moi != 0


def test_xu_ly_vet_cat_som_cung_quyet_dinh_voi_duong_day_du():
    """Cắt sớm không đổi quyết định: vết đủ bằng chứng (clip chuẩn) vẫn qua hết đường cũ và `render`, không có cờ `cat_som`."""
    v = duong_ong.xu_ly_vet(tao_clip().nguon, tao_clip().box_moi())
    assert v.trang_thai == "render" and "cat_som" not in v.thong_tin and v.khop


def test_xu_ly_vet_mien_tay_khong_cat_som(monkeypatch):
    """`mien_tay=True` chấm bằng chứng SAU mọi cổng (det_sau) ⇒ không được cắt sớm trên `det` thô."""
    clip = tao_clip()
    monkeypatch.setattr(duong_ong, "_bang_chung", lambda *a, **k: "rớt (giả)")
    goi = []
    that = duong_ong.ap_moi_cong
    monkeypatch.setattr(duong_ong, "ap_moi_cong", lambda *a, **k: goi.append(1) or that(*a, **k))
    v = duong_ong.xu_ly_vet(clip.nguon, clip.box_moi(), mien_tay=True)
    assert goi == [1] and v.trang_thai == "cho_nguoi" and "cat_som" not in v.thong_tin


def test_khung_render_cung_mot_co_tren_ca_vet(monkeypatch):
    """B4 khoá cỡ: mọi khung render của một vết cùng (w, h) — logo mới không phập phồng theo ô dò (đột biến bỏ `_khoa_co` ⇒ đỏ)."""
    goc = duong_ong.lap_va_lam_muot

    def phap_phong(det, n):  # ô dò to/nhỏ xen kẽ ±3 px (giữ tâm) như vết thật
        che, doan = goc(det, n)
        for t, e in che.items():
            d = 3 if t % 2 else -3
            e.update(x=e["x"] - d, y=e["y"] - d, w=e["w"] + 2 * d, h=e["h"] + 2 * d)
        return che, doan
    monkeypatch.setattr(duong_ong, "lap_va_lam_muot", phap_phong)
    v = _vet(tao_clip())
    assert v.trang_thai == "render"
    assert len({(e["w"], e["h"]) for e in v.khung_render if e["x"] > 0 and e["y"] > 0}) == 1


def test_khong_loc_ung_vien_phu_de_khi_dinh_vi(monkeypatch):
    """USER-QUYET:2420: bộ dò không loại ứng viên giống phụ đề ở mọi lượt (đột biến bật lại `loc_phu_de` ⇒ đỏ)."""
    loc = []
    goc = duong_ong.dinh_vi
    monkeypatch.setattr(duong_ong, "dinh_vi", lambda nguon, mau, neo, buoc, loc_pd, *a: loc.append(loc_pd) or goc(nguon, mau, neo, buoc, loc_pd, *a))
    clip = tao_clip()
    for mien_tay in (False, True):
        duong_ong.xu_ly_vet(clip.nguon, clip.box_moi(khung=(5, 30, 55), nguon="tay" if mien_tay else "agy"), mien_tay=mien_tay)
    assert loc and not any(loc)
