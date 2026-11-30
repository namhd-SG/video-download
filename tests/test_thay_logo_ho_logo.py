"""Unit ho_logo: gom họ, quỹ đạo, cổng họ, present theo biên (dữ liệu tổng hợp)."""
import cv2
import numpy as np

from tiktok_music_downloader.thay_logo.box_moi import BoxMoi
from tiktok_music_downloader.thay_logo.ho_logo import (
    VideoHo, bo_sung_box_ho, cong_cum_ho, gom_ho, quy_dao_ho, co_mat_bien, dung_mau_bien, bien_co_mat, NGUONG_CO_MAT_BIEN)

FPS, W, H = 30.0, 1000, 1000
CHO_A, CHO_B, CHO_C = (100, 100, 100, 100), (600, 200, 100, 100), (300, 700, 120, 100)
# Lịch trình chung của họ: (giây, chỗ). Đoạn 1 quanh 2 s ở A, đoạn 2 quanh 6 s ở B, đoạn 3 quanh 9 s ở C.
LICH = [(2.0, CHO_A), (2.4, CHO_A), (6.0, CHO_B), (6.4, CHO_B), (9.0, CHO_C)]


def vid(id_, lich, so_khung=360, fps=FPS, dt=0.0):
    boxes = tuple(BoxMoi(round((t + dt) * fps), *b) for t, b in lich)
    return VideoHo(id_, fps, so_khung, boxes, W, H)


def ten(ho):
    return sorted(sorted(v.id for v in h) for h in ho)


def test_gom_dung_ho_va_tach_video_le():
    # mỗi video chỉ thấy vài hit rải rác của lịch chung, nhưng đủ 2 đoạn trùng nhau
    v1, v2 = vid("v1", [LICH[0], LICH[2], LICH[4]]), vid("v2", [LICH[1], LICH[3]], dt=0.1)
    v3 = vid("v3", [(2.0, CHO_B), (6.0, CHO_C)])  # lịch khác hẳn, cùng thời lượng/fps
    assert ten(gom_ho([v1, v2, v3])) == [["v1", "v2"], ["v3"]]


def test_chi_khop_mot_doan_khong_gop_tru_khi_co_moc_bien():
    v1, v2 = vid("v1", [LICH[0], LICH[2]]), vid("v2", [LICH[1], (9.0, CHO_C)])
    assert ten(gom_ho([v1, v2])) == [["v1"], ["v2"]]
    assert ten(gom_ho([v1, v2], khop_bien=lambda a, b: True)) == [["v1", "v2"]]
    assert ten(gom_ho([v1, v2], khop_bien=lambda a, b: False)) == [["v1"], ["v2"]]


def test_nhieu_hit_cung_mot_doan_chi_tinh_mot():
    v1, v2 = vid("v1", [LICH[0], LICH[1]]), vid("v2", [LICH[0], LICH[1]], dt=0.05)
    assert len(gom_ho([v1, v2])) == 2


def test_video_lech_lich_trinh_bi_tach():
    v1 = vid("v1", LICH)
    v2 = vid("v2", LICH, dt=1.2)  # lịch giống nhưng lệch 1,2 s > 0,5
    assert len(gom_ho([v1, v2])) == 2


def test_cung_thoi_luong_khac_lich_khong_gop_va_khac_thoi_luong_khong_gop():
    v1 = vid("v1", LICH)
    v_khac_lich = vid("v2", [(1.0, CHO_C), (4.0, CHO_B), (8.0, CHO_A)])
    v_khac_tl = vid("v3", LICH, so_khung=360 + 30)  # lịch y hệt nhưng dài hơn 1 s
    v_khac_fps = vid("v4", LICH, fps=24.0, so_khung=288)  # cùng 12 s, khác fps
    assert ten(gom_ho([v1, v_khac_lich])) == [["v1"], ["v2"]]
    assert ten(gom_ho([v1, v_khac_tl])) == [["v1"], ["v3"]]
    assert ten(gom_ho([v1, v_khac_fps])) == [["v1"], ["v4"]]


def test_quy_dao_gop_theo_giay_khi_fps_khac_nhau():
    v1 = vid("v1", [LICH[0], LICH[2]])
    v2 = vid("v2", [LICH[1], LICH[3]], so_khung=288, fps=24.0)
    q = quy_dao_ho([v1, v2])
    assert [(round(d.t0, 1), round(d.t1, 1), len(d.hits)) for d in q] == [(2.0, 2.4, 2), (6.0, 6.4, 2)]


def test_quy_dao_noi_dung_doan_va_noi_suy():
    ho = [vid("v1", [LICH[0], LICH[2], LICH[4]]), vid("v2", [LICH[1], LICH[3]])]
    q = quy_dao_ho(ho)
    assert [(round(d.t0, 1), round(d.t1, 1)) for d in q] == [(2.0, 2.4), (6.0, 6.4), (9.0, 9.0)]
    assert q[0].box_px(2.2, W, H) == CHO_A
    assert q[1].box_px(6.2, W, H) == CHO_B
    assert q[0].box_tai(4.0) is None and q[1].box_tai(3.0) is None  # xa hit > 1,5 s ⇒ không ngoại suy
    assert q[0].box_px(3.5, W, H) == CHO_A  # trong ±1,5 s ⇒ giữ box hit gần nhất


def test_quy_dao_noi_suy_tuyen_tinh_giua_hit_gan():
    ho = [vid("v1", [(1.0, (100, 100, 100, 100)), (1.8, (140, 100, 100, 100))])]
    (d,) = quy_dao_ho(ho)
    assert d.box_px(1.4, W, H) == (120, 100, 100, 100)


def test_quy_dao_tach_doan_khi_nhay_cho_gan_nhau_theo_thoi_gian():
    ho = [vid("v1", [(1.0, CHO_A), (1.3, CHO_B)])]
    assert len(quy_dao_ho(ho)) == 2


def test_cong_cum_ho():
    ho = [vid("v1", [LICH[0], LICH[4]]), vid("v2", [LICH[1], LICH[2]])]
    q = quy_dao_ho(ho)
    assert cong_cum_ho(q[0]) is False  # 2 hit, 2 video: thiếu hit
    một = quy_dao_ho([vid("v1", [(1.0, CHO_A), (1.2, CHO_A), (1.4, CHO_A)])])
    assert cong_cum_ho(một[0]) is False  # 3 hit nhưng chỉ 1 video
    du = quy_dao_ho([vid("v1", [(1.0, CHO_A), (1.2, CHO_A)]), vid("v2", [(1.4, CHO_A)])])
    assert cong_cum_ho(du[0]) is True


# ---------- present theo biên ----------
def _nen(rng):
    n = rng.integers(0, 256, (H // 5, W // 5), dtype=np.uint8)
    return cv2.GaussianBlur(cv2.resize(n, (200, 200)), (0, 0), 1.2)


def _ve_icon(nen, cx, cy, alpha=0.4):
    """Icon bán trong suốt xoay 30°: khung chữ nhật + chữ thập, trắng cộng alpha lên nền."""
    lop = np.zeros_like(nen)
    pts = cv2.boxPoints(((cx, cy), (70, 46), 30)).astype(np.int32)
    cv2.polylines(lop, [pts], True, 255, 4)
    cv2.line(lop, (cx - 20, cy), (cx + 20, cy), 255, 4)
    return np.clip(nen.astype(np.float32) * (1 - alpha * (lop > 0)) + 255 * alpha * (lop > 0), 0, 255).astype(np.uint8)


def test_co_mat_bien_phan_biet_icon_ban_trong_suot():
    rng = np.random.default_rng(7)
    box = (50, 50, 100, 100)
    crops = [_ve_icon(_nen(rng), 100, 100)[50:150, 50:150] for _ in range(9)]
    mau = dung_mau_bien(crops)
    assert mau is not None
    co = [co_mat_bien(_ve_icon(_nen(rng), 100, 100), box, mau) for _ in range(8)]
    khong = [co_mat_bien(_nen(rng), box, mau) for _ in range(8)]
    lech = [co_mat_bien(_ve_icon(_nen(rng), 160, 40), box, mau) for _ in range(8)]  # icon ở chỗ khác, box thấy nền
    assert min(co) >= NGUONG_CO_MAT_BIEN and max(khong) < NGUONG_CO_MAT_BIEN
    assert max(lech) < min(co)
    assert bien_co_mat(_ve_icon(_nen(rng), 100, 100), box, mau) and not bien_co_mat(_nen(rng), box, mau)


def test_mau_bien_va_co_mat_bien_bien_hop():
    assert dung_mau_bien([np.zeros((20, 20), np.uint8)] * 2) is None  # quá ít khung
    mau = dung_mau_bien([np.random.default_rng(1).integers(0, 255, (30, 30), dtype=np.uint8) for _ in range(5)])
    f = np.zeros((50, 50), np.uint8)
    assert co_mat_bien(f, (200, 200, 20, 20), mau) == 0.0  # ngoài khung
    assert co_mat_bien(f, (0, 0, 30, 30), mau) == 0.0  # crop phẳng


def test_bo_sung_box_ho_bom_hit_anh_em_vao_video_thieu():
    # v1 thấy đoạn A (2 hit) + B; v2 thấy A (1 hit) + B ⇒ đoạn A họ = 3 hit / 2 video qua cổng ⇒ v2 nhận 2 box A tại giây hit của v1
    v1, v2 = vid("v1", [LICH[0], LICH[1], LICH[2]]), vid("v2", [(2.2, CHO_A), LICH[3]])
    them = bo_sung_box_ho([v1, v2])
    a_v2 = sorted(b.khung for b in them["v2"] if (b.x, b.y) == CHO_A[:2])
    assert a_v2 == [round(2.0 * FPS), round(2.4 * FPS)]
    assert all((b.w, b.h) == CHO_A[2:] and b.nguon == "agy" for b in them["v2"] if (b.x, b.y) == CHO_A[:2])
    assert sorted(b.khung for b in them["v1"] if (b.x, b.y) == CHO_A[:2]) == [round(2.2 * FPS)]


def test_bo_sung_box_ho_khong_bom_khi_doan_khong_qua_cong_hoac_video_le():
    # đoạn C chỉ 1 hit cả họ ⇒ không qua cổng ⇒ không bơm C; v3 lẻ họ ⇒ không nhận gì
    v1, v2 = vid("v1", [LICH[0], LICH[2], LICH[4]]), vid("v2", [LICH[1], LICH[3]], dt=0.1)
    v3 = vid("v3", [(2.0, CHO_B), (6.0, CHO_C)])
    them = bo_sung_box_ho([v1, v2, v3])
    assert them["v3"] == []
    assert not any((b.x, b.y) == CHO_C[:2] for b in them["v1"] + them["v2"])


def test_bo_sung_box_ho_doi_toa_do_theo_co_video_va_fps():
    # cùng họ, khác độ phân giải ⇒ box bơm theo pixel của video nhận; fps khác ⇒ khung theo giây
    a = VideoHo("a", 30.0, 360, tuple(BoxMoi(round(t * 30), *b) for t, b in LICH[:4]), W, H)
    b = VideoHo("b", 30.0, 360, tuple(BoxMoi(round(t * 30), b_[0] // 2, b_[1] // 2, b_[2] // 2, b_[3] // 2)
                                      for t, b_ in [LICH[0], LICH[2]]), W // 2, H // 2)
    them = bo_sung_box_ho([a, b])
    assert {(x.khung, x.x, x.y, x.w, x.h) for x in them["b"]} == {
        (72, 50, 50, 50, 50), (192, 300, 100, 50, 50)}


def test_bo_sung_box_ho_chi_bom_box_noi_duoc_vao_cum_san_co():
    # họ v1,v2,v3; đoạn C (≥3 hit, ≥2 video) qua cổng nhưng v2 KHÔNG có box nào ở C ⇒ box C bơm vào v2 sẽ thành vết 1 box mới ⇒ bỏ.
    # v3 có box C sẵn ⇒ nhận box C (nối vào cụm C của nó). Đoạn A: v2 có sẵn ⇒ vẫn nhận.
    v1 = vid("v1", [LICH[0], LICH[1], LICH[2], LICH[3], (9.0, CHO_C), (9.4, CHO_C)])
    v2 = vid("v2", [(2.2, CHO_A), (6.2, CHO_B)])
    v3 = vid("v3", [(2.1, CHO_A), (6.1, CHO_B), (9.2, CHO_C)])
    them = bo_sung_box_ho([v1, v2, v3])
    assert not any((b.x, b.y) == CHO_C[:2] for b in them["v2"])
    assert any((b.x, b.y) == CHO_A[:2] for b in them["v2"])
    assert any((b.x, b.y) == CHO_C[:2] for b in them["v3"])
