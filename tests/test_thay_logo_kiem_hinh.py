"""Kiểm hình trước khi dán + gỡ chặn theo hình, trên clip TỔNG HỢP có ground truth. Mỗi tính năng có đột biến chứng minh fixture
phân định được (tắt tính năng ⇒ lỗi cũ quay lại)."""
import numpy as np
import pytest

pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

from thay_logo_tong_hop import tao_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import qua_chu as qua_chu_mod  # noqa: E402
from tiktok_music_downloader.thay_logo import cong, duong_ong, kiem_hinh  # noqa: E402
from tiktok_music_downloader.thay_logo.nguon_khung import NguonKhungMang  # noqa: E402

A, B = (30, 60), (230, 520)
VANG = set(range(35, 45))  # logo TẮT 10 khung giữa hai lần hiện ở hai chỗ khác nhau


def _clip_nhay_co_vang():
    return tao_clip(n=70, duong_di=lambda i: A if i < 35 else B, vang_khung=VANG)


def _vet(clip, khung=(5, 27, 50)):
    kq = duong_ong.xu_ly_video(clip.nguon, clip.box_moi(khung=khung))
    assert len(kq.vet) == 1, [v.ly_do for v in kq.vet]
    return kq.vet[0]


def test_lo_qua_buoc_nhay_logo_tat_khong_dan_vao_cho_trong():
    """test_2: lấp lỗ giữ chỗ cũ nửa đầu lỗ, chỗ mới nửa sau, không nhìn ảnh ⇒ dán logo lên nền trống khi logo tắt. Kiểm hình bác."""
    v = _vet(_clip_nhay_co_vang())
    ren = {e["frame"] for e in v.khung_render}
    assert not ren & VANG
    assert set(range(5, 33)) <= ren and set(range(47, 68)) <= ren  # hai chỗ thật vẫn được che


def test_dot_bien_tat_kiem_hinh_thi_dan_vao_cho_trong(monkeypatch):
    monkeypatch.setattr(duong_ong, "kiem_hinh_truoc_dan", lambda nguon, track, mau: {})
    v = _vet(_clip_nhay_co_vang())
    assert {e["frame"] for e in v.khung_render} & VANG


def _e(f, st, score=0.9):
    return {"frame": f, "state": st, "score": score, "x": 10, "y": 10, "w": 40, "h": 20}


def test_go_theo_hinh_chi_go_tuong_phan_va_vanh_khi_hinh_khop_va_khong_net_la():
    """Vùng tối Test3: khung bị cổng tương phản chặn mà hình khớp + không nét lạ ⇒ che lại, tấm nền hẹp. Cổng phụ đề / nét lạ không
    gỡ; hình dưới sàn hoặc có nét lạ ⇒ giữ chặn. (Tích hợp trên video thật: v01/v04/v05 — xem nghiệm thu.)"""
    tr = [_e(0, "detected"), _e(1, cong.CHAN_TUONG_PHAN), _e(2, cong.CHAN_VANH), _e(3, cong.CHAN_PHU_DE), _e(4, cong.CHAN_NET),
          _e(5, cong.CHAN_TUONG_PHAN, 0.3), _e(6, cong.CHAN_VANH), _e(7, "detected")]
    net = {1: 0.0, 2: 0.01, 3: 0.0, 4: 0.0, 5: 0.0, 6: 0.2}
    assert cong.go_chan_theo_hinh(tr, net, san=0.6) == 2
    assert [e["state"] for e in tr] == ["detected", "detected", "detected", cong.CHAN_PHU_DE, cong.CHAN_NET,
                                        cong.CHAN_TUONG_PHAN, cong.CHAN_VANH, "detected"]
    assert tr[1]["plate_pad"] == cong.PAD_CHAT and tr[1]["chan_cu"] == cong.CHAN_TUONG_PHAN and tr[1]["go_hinh"]


def test_go_mot_phan_doan_chan_thi_go_chan_le_khong_go_an_theo_manh_con_lai():
    """Đoạn chặn 6 khung bị gỡ 4 ⇒ còn mẩu 2 khung (đã xét, trượt): go_chan_le (gỡ đoạn ≤3) không được gỡ chúng."""
    tr = [_e(0, "detected")] + [_e(i, cong.CHAN_VANH) for i in range(1, 7)] + [_e(7, "detected")]
    net = {i: (0.5 if i in (3, 4) else 0.0) for i in range(1, 7)}
    assert cong.go_chan_theo_hinh(tr, net, san=0.6) == 4
    cong.go_chan_le(tr)
    assert tr[3]["state"] == cong.CHAN_VANH and tr[4]["state"] == cong.CHAN_VANH


def test_go_theo_hinh_khong_cat_khung_phu_de_lien_ke_thanh_doan_le_cho_go_chan_le():
    """Đoạn chặn liền: 2 khung phụ đề + 10 khung tương phản gỡ được theo hình. Trước khi có gỡ theo hình, go_chan_le thấy đoạn 12 khung
    ⇒ giữ chặn. Gỡ 10 khung tương phản không được biến 2 khung phụ đề thành đoạn lẻ ≤3 rồi bị gỡ ăn theo (dán đè chữ chưa xác nhận)."""
    tr = [_e(0, "detected"), _e(1, cong.CHAN_PHU_DE), _e(2, cong.CHAN_PHU_DE)] + \
         [_e(i, cong.CHAN_TUONG_PHAN) for i in range(3, 13)] + [_e(13, "detected")]
    net = {i: 0.0 for i in range(1, 13)}
    assert cong.go_chan_theo_hinh(tr, net, san=0.6) == 10
    cong.go_chan_le(tr)
    assert tr[1]["state"] == cong.CHAN_PHU_DE and tr[2]["state"] == cong.CHAN_PHU_DE


def test_doan_chan_khong_go_duoc_khung_nao_van_theo_go_chan_le_cu():
    tr = [_e(0, "detected"), _e(1, cong.CHAN_VANH, 0.1), _e(2, cong.CHAN_VANH, 0.1), _e(3, "detected")]
    assert cong.go_chan_theo_hinh(tr, {1: 0.0, 2: 0.0}, san=0.6) == 0
    assert cong.go_chan_le(tr) == 2


MO = set(range(30, 60))


def _clip_mo():
    """Logo trôi đều, giữa đường MỜ hẳn 30 khung (alpha 0,05): lõi cũ mất dấu, lấp lỗ di chuyển thì kiểm hình bác (hình quá yếu)."""
    return tao_clip(n=90, duong_di=lambda i: (40 + 2 * i, 300 + i), mo_khung=MO, alpha_mo=0.05)


def test_logo_mo_troi_qua_doan_kho_duoc_bam_lai_hai_chieu():
    """v04 Test3: logo bán trong suốt qua nền sáng/rối, điểm từng khung ≈ nhiễu. Hai bộ bám xuôi/ngược gặp nhau ⇒ nhận, đúng chỗ."""
    clip = _clip_mo()
    v = _vet(clip, khung=(5, 15, 75))
    ren = {e["frame"]: e for e in v.khung_render}
    assert MO <= set(ren)
    assert max(abs(ren[i]["x"] - clip.hop_that[i][0]) + abs(ren[i]["y"] - clip.hop_that[i][1]) for i in MO) <= 8
    assert v.thong_tin["bam_hai_chieu"]["khung_nhan"] >= len(MO)


def test_dot_bien_tat_bam_hai_chieu_thi_doan_mo_lo(monkeypatch):
    monkeypatch.setattr(qua_chu_mod, "GAP_MAX", -1)  # kiểm RIÊNG lớp cổng: tắt che qua chữ (có test riêng ở test_thay_logo_qua_chu.py)
    monkeypatch.setattr(duong_ong, "bam_lai_doan_mat", lambda nguon, det, mau: (det, {}))
    monkeypatch.setattr(cong, "de_khi_biet_cho", lambda track: 0)  # kiểm RIÊNG lớp bám hai chiều: tắt đè khung kẹp (08/12)
    v = _vet(_clip_mo(), khung=(5, 15, 75))
    assert not MO & {e["frame"] for e in v.khung_render}


def test_tat_bam_hai_chieu_van_che_doan_mo_nho_de_khung_kep(monkeypatch):
    """User chốt 08/12 ("che được là chính"): bám hai chiều tắt, đoạn mờ bị kiểm hình chặn vẫn KẸP giữa hai neo sạch
    ⇒ de_khi_biet_cho đè lại đúng chỗ (logo trôi đều ⇒ nội suy trúng)."""
    monkeypatch.setattr(qua_chu_mod, "GAP_MAX", -1)
    monkeypatch.setattr(duong_ong, "bam_lai_doan_mat", lambda nguon, det, mau: (det, {}))
    clip = _clip_mo()
    v = _vet(clip, khung=(5, 15, 75))
    ren = {e["frame"]: e for e in v.khung_render}
    assert MO <= set(ren)
    assert max(abs(ren[i]["x"] - clip.hop_that[i][0]) + abs(ren[i]["y"] - clip.hop_that[i][1]) for i in MO) <= 8


def test_go_chan_le_khong_go_doan_ngan_canh_khung_kiem_hinh_bac():
    """v05 k921: khung lấp dời lên chữ phụ đề trùng tên logo, cổng phụ đề chặn đúng; hai bên là khung kiểm hình bác ⇒ không phải
    'chặn lẻ giữa hai khung che' ⇒ go_chan_le KHÔNG được gỡ (gỡ là dán logo đè phụ đề)."""
    tr = [_e(0, "detected"), _e(1, "hidden_hinh"), _e(2, cong.CHAN_PHU_DE), _e(3, "hidden_hinh"), _e(4, "detected")]
    cong.go_chan_le(tr)
    assert tr[2]["state"] == cong.CHAN_PHU_DE


def test_go_chan_le_van_go_chan_le_kep_giua_hai_khung_che():
    tr = [_e(0, "detected"), _e(1, cong.CHAN_PHU_DE), _e(2, "detected")]
    assert cong.go_chan_le(tr) == 1 and tr[1]["state"] == "detected"


TU, KE_TRUOC = (100, 300), (100, 100)  # chỗ đang đoán của khung lấp k3 · chỗ khung detected đạt sàn gần nhất trước nó


def _cham_lap(monkeypatch, diem_tu: float) -> dict:
    """Một khung lấp (k3) giữa hai đầu lệch xa; chấm điểm giả lập bằng bảng: vị trí kề trước có chữ, xoá chữ đẩy điểm lên 0,95 (kiểu
    Test 03_38 k300: thô 0,14 → 0,44). Trả khung k3 sau `kiem_hinh_truoc_dan` (sàn của vết = 0,75)."""
    diem = {("tho", TU): diem_tu, ("tho", KE_TRUOC): 0.3, ("xoa", KE_TRUOC): 0.95}
    monkeypatch.setattr(kiem_hinh, "_hp", lambda g, s: "tho")
    monkeypatch.setattr(kiem_hinh, "thong_cao_xoa_chu", lambda g: "xoa")
    monkeypatch.setattr(kiem_hinh, "chu_trong_tam_nen", lambda g, e: (e["x"], e["y"]) == KE_TRUOC)
    monkeypatch.setattr(kiem_hinh, "la_logo_qua_chu", lambda t, x: True)
    monkeypatch.setattr(kiem_hinh, "diem_tai", lambda gf, mau, x, y, w, h: (diem.get((gf, (x, y)), 0.1), x, y))
    track = [{"frame": k, "state": "detected", "score": 0.9, "x": KE_TRUOC[0], "y": KE_TRUOC[1], "w": 40, "h": 20} for k in range(3)]
    track += [{"frame": 3, "state": "filled", "score": None, "x": TU[0], "y": TU[1], "w": 40, "h": 20},
              {"frame": 4, "state": "detected", "score": 0.9, "x": 100, "y": 500, "w": 40, "h": 20}]
    nguon = NguonKhungMang([np.zeros((600, 400), np.uint8)] * 5)
    assert kiem_hinh.kiem_hinh_truoc_dan(nguon, track, np.zeros((20, 40)))["san"] == 0.75
    return track[3]


def test_khung_lap_tu_qua_san_giu_cho_du_vi_tri_ke_xoa_chu_diem_cao_hon(monkeypatch):
    """Test 03_38 k300–302: chỗ đang đoán đã đạt sàn mà vị trí kề cũ (cách ~20 khung, trên logo ~65 px) xoá chữ vọt điểm ⇒ vẫn giữ chỗ."""
    e = _cham_lap(monkeypatch, diem_tu=0.8)
    assert (e["state"], e["x"], e["y"], e["hinh"]) == ("filled", *TU, 0.8)


def test_khung_lap_truot_san_van_doi_sang_vi_tri_ke_dat_san_nho_xoa_chu(monkeypatch):
    """Test 03_5 k866: chỗ đang đoán trượt sàn, logo mờ thật ở vị trí kề dưới chữ phụ đề (chỉ đạt sàn sau xoá chữ) ⇒ dời sang đó."""
    e = _cham_lap(monkeypatch, diem_tu=0.5)
    assert (e["state"], e["x"], e["y"], e["hinh"]) == ("filled", *KE_TRUOC, 0.95)
