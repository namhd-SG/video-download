"""Sửa 4 lỗi bảng đo thử v3 (plan R4a + R5a, agy KHÉP R5b 10/12): rào S1 cụm 1 box, bỏ im `bo_cum_yeu`/`bo_trung_vet` (S2), gỡ đè
chồng giữa các vết (S3), độ đục logo 0,3 (S4), khoá cỡ ô theo vết. Mỗi test khoá một mũi đột biến trong R4a."""
from __future__ import annotations

import numpy as np

from tiktok_music_downloader.thay_logo import duong_ong, render, trung_vet
from tiktok_music_downloader.thay_logo.box_moi import BoxMoi
from tiktok_music_downloader.thay_logo.duong_ong import BO_CUM_YEU, BO_TRUNG_VET, KetQuaVet, KetQuaVideo


def _vet(x, y, khung, box_cum=1, diem=0.9, w=40, h=20, n_an=0, trang_thai="render"):
    """Vết render đứng yên tại (x, y) trên `khung`; `n_an` khung hidden điểm thấp (logo hiện ít trong video)."""
    o = [{"frame": f, "state": "detected", "score": diem, "x": x, "y": y, "w": w, "h": h} for f in khung]
    an = [{"frame": 10_000 + i, "state": "hidden", "diem_tot": 0.1, "score": 0.1} for i in range(n_an)]
    return KetQuaVet(trang_thai, box_cum, track=o + an, khung_render=list(o) if trang_thai == "render" else [],
                     khung_chan=[{"frame": 9_999, "state": "hidden_hinh", "x": x, "y": y, "w": w, "h": h}])


def _chay_cum(monkeypatch, cum_va_vet):
    """xu_ly_video với gom_vet/xu_ly_vet giả: mỗi cụm (list box) → KetQuaVet cho sẵn."""
    bang = {id(c): v for c, v in cum_va_vet}
    cum = [c for c, _ in cum_va_vet]
    lan = []
    monkeypatch.setattr(duong_ong, "gom_vet", lambda boxes, nguon: [] if lan.append(1) or len(lan) > 1 else cum)  # vòng hai: không cụm
    monkeypatch.setattr(duong_ong, "xu_ly_vet", lambda nguon, cl, *a, **k: bang[id(cl)])
    return duong_ong.xu_ly_video(object(), [b for c in cum for b in c])


def _box(n, x, cum):
    return [BoxMoi(k * 10, x, 10, 40, 20, cum=cum) for k in range(n)]


# ---- hợp đồng KetQuaVideo (R5a CHẶN-2)

def test_video_render_khi_con_vet_render_va_moi_vet_khac_bo_im():
    v = KetQuaVideo([_vet(10, 10, range(60)), duong_ong._bo_vet(_vet(300, 10, range(60)), BO_CUM_YEU, "yếu")], 2, 2)
    assert v.trang_thai == "render" and v.ly_do == "" and v.vet_bi_bo == [] and len(v.vet_bo_qua) == 1


def test_video_khong_vet_render_toan_bo_im_thi_cho_nguoi_ly_do_doc_duoc():
    """Đột biến "video 0 vết render ra xong" ⇒ đỏ; `ly_do` không được ra chuỗi hỏng "0/N …: " rỗng lý do."""
    v = KetQuaVideo([duong_ong._bo_vet(_vet(10, 10, range(5)), BO_CUM_YEU, "lý do A"),
                     duong_ong._bo_vet(_vet(99, 10, range(5)), BO_TRUNG_VET, "lý do B")], 2, 2)
    assert v.trang_thai == "cho_nguoi" and v.vet_bi_bo == []
    assert v.ly_do.startswith("0/2 vết đủ điều kiện render") and "lý do A" in v.ly_do and "lý do B" in v.ly_do


def test_bo_vet_xoa_ca_khung_chan():
    v = duong_ong._bo_vet(_vet(10, 10, range(60)), BO_CUM_YEU, "x")
    assert v.khung_render == [] and v.khung_chan == [] and v.trang_thai == BO_CUM_YEU


# ---- S1/S2: chỉ cụm 1 box (không miễn tay) bị bỏ im

def test_cum_mot_box_truot_cong_khop_bo_im_khi_vet_chinh_render(monkeypatch):
    """R3b biến thể B: 1-box trượt cong_khop ⇒ `bo_cum_yeu`, video vẫn render (đột biến giữ `cho_nguoi` ⇒ đỏ)."""
    chinh = _vet(10, 10, range(60), box_cum=3)
    truot = KetQuaVet("cho_nguoi", 1, khop={"qua_cong": False}, ly_do="vết không khớp box mồi")
    kq = _chay_cum(monkeypatch, [(_box(3, 10, 0), chinh), (_box(1, 300, 1), truot)])
    assert kq.vet[1].trang_thai == BO_CUM_YEU and kq.trang_thai == "render"


def test_cum_hai_box_truot_van_cho_nguoi(monkeypatch):
    """Đột biến "cụm ≥2 box trượt thành bo_cum_yeu" ⇒ đỏ."""
    chinh = _vet(10, 10, range(60), box_cum=3)
    truot = KetQuaVet("cho_nguoi", 2, khop={"qua_cong": False}, ly_do="vết không khớp box mồi")
    chay = _vet(300, 10, [], box_cum=2)
    chay.khung_render = [{"frame": f, "x": 300 + 3 * f, "y": 10, "w": 40, "h": 20} for f in range(60)]  # 2 box di chuyển: không qua S1
    kq = _chay_cum(monkeypatch, [(_box(3, 10, 0), chinh), (_box(2, 300, 1), truot)])
    assert kq.vet[1].trang_thai == "cho_nguoi" and kq.trang_thai == "cho_nguoi"
    kq = _chay_cum(monkeypatch, [(_box(3, 10, 0), _vet(10, 10, range(60), box_cum=3)), (_box(2, 300, 1), chay)])
    assert kq.vet[1].trang_thai == "render"


def test_s1_dung_p50_cua_chinh_vet_giu_logo_hien_it_trong_video(monkeypatch):
    """Fixture n61-like: logo 1 box đứng yên 60 khung trong video 400 khung (< 50% thời lượng), điểm dò của vết cao ⇒ render. Đột biến
    "p50 toàn video thay p50_det" (khung hidden điểm thấp chiếm đa số) ⇒ đỏ."""
    v = _vet(300, 200, range(duong_ong.DUNG_YEN_KHUNG_MIN), n_an=340)
    kq = _chay_cum(monkeypatch, [(_box(1, 300, 1), v)])
    assert kq.vet[0].trang_thai == "render" and kq.trang_thai == "render"
    assert duong_ong.p50_det(v) == 0.9


def test_s1_giu_watermark_tinh_thu_hai_mot_box(monkeypatch):
    """Video 2 watermark tĩnh thật, cái thứ 2 agy chỉ khoanh 1 box ⇒ giữ cả hai (đột biến "S1 giết watermark tĩnh thứ 2" ⇒ đỏ)."""
    kq = _chay_cum(monkeypatch, [(_box(3, 10, 0), _vet(10, 10, range(80), box_cum=3)), (_box(1, 400, 1), _vet(400, 300, range(80)))])
    assert [v.trang_thai for v in kq.vet] == ["render", "render"] and kq.trang_thai == "render"


# ---- S3 tầng VẾT

def test_s3_vet_thap_cham_vet_cao_tu_40_phan_tram_bi_bo_im_video_van_render():
    cao = _vet(100, 100, range(100), box_cum=3)
    thap = _vet(130, 100, range(100), box_cum=1)  # chồng một phần ô cao trên mọi khung
    vet = [thap, cao]
    duong_ong.xu_ly_trung_vet(vet)
    assert cao.trang_thai == "render" and thap.trang_thai == BO_TRUNG_VET
    assert thap.khung_render == [] and thap.khung_chan == []
    assert KetQuaVideo(vet, 4, 2).trang_thai == "render"  # đột biến "tầng VẾT gán cho_nguoi" ⇒ đỏ


def test_s3_vet_cham_duoi_40_phan_tram_khong_bo_chi_go_khung_trung():
    """Vết thấp chạm vết cao ở 30/100 khung ⇒ giữ vết (đột biến bỏ ngưỡng 40% ⇒ đỏ); 30 khung trùng sang tầng KHUNG, 70 khung còn lại
    (cách 1 px quá vùng nới PAD_TAM_NEN hai bên) giữ nguyên."""
    cao = _vet(100, 100, range(100), box_cum=3)
    thap = _vet(100 + 40 + 2 * 4 + 1, 100, range(100), box_cum=1)
    for e in thap.khung_render[:30]:
        e["x"] = 120
    duong_ong.xu_ly_trung_vet([cao, thap])
    assert thap.trang_thai == "render" and len(thap.khung_render) == 70 and len(thap.khung_chan) == 1 + 30


def test_s3_chi_so_voi_vet_cao_con_render():
    """A > B > C; B chạm A ⇒ B bị bỏ; C chỉ chạm B (đã bỏ) ⇒ C giữ."""
    a = _vet(100, 100, range(50), box_cum=5)
    b = _vet(120, 100, range(50), box_cum=3)
    c = _vet(150, 100, range(50), box_cum=1)  # chạm B (120..160) nhưng cách A (100..140) đủ xa? A nới 4 + C nới 4 ⇒ 144 > 146: không chạm
    duong_ong.xu_ly_trung_vet([c, b, a])
    assert (a.trang_thai, b.trang_thai, c.trang_thai) == ("render", BO_TRUNG_VET, "render")


def test_s3_uu_tien_nhieu_box_hon_roi_p50_cao_hon():
    """Đột biến "S3 đảo ưu tiên" ⇒ đỏ."""
    it_box = _vet(100, 100, range(50), box_cum=1, diem=0.99)
    nhieu_box = _vet(110, 100, range(50), box_cum=4, diem=0.6)
    duong_ong.xu_ly_trung_vet([it_box, nhieu_box])
    assert nhieu_box.trang_thai == "render" and it_box.trang_thai == BO_TRUNG_VET
    p_thap = _vet(100, 100, range(50), box_cum=2, diem=0.7)
    p_cao = _vet(110, 100, range(50), box_cum=2, diem=0.95)
    duong_ong.xu_ly_trung_vet([p_thap, p_cao])
    assert p_cao.trang_thai == "render" and p_thap.trang_thai == BO_TRUNG_VET


# ---- S3 tầng KHUNG

def _hai_vet_trung_it_khung(x_thap, y_thap=100, w=40, h=20):
    """Vết thấp trùng vết cao CHỈ ở 10/100 khung (dưới ngưỡng tầng VẾT) ⇒ chỉ tầng KHUNG xử lý."""
    cao = _vet(100, 100, range(10), box_cum=3)
    thap = _vet(500, 100, range(100), box_cum=1)
    for e in thap.khung_render[:10]:
        e.update(x=x_thap, y=y_thap, w=w, h=h)
    return cao, thap


def test_s3_khung_iou_lon_chuyen_sang_khung_chan_va_doi_state():
    cao, thap = _hai_vet_trung_it_khung(105)
    o_cao = [dict(e) for e in cao.khung_render]
    duong_ong.xu_ly_trung_vet([thap, cao])
    assert thap.trang_thai == "render" and len(thap.khung_render) == 90
    thua = [e for e in thap.khung_chan if e["frame"] < 10]
    assert len(thua) == 10 and all(e["state"] == trung_vet.TRANG_THAI_KHUNG_TRUNG for e in thua)
    assert all(e["frame"] >= 10 for e in thap.khung_render)
    assert [dict(e) for e in cao.khung_render] == o_cao  # không union: ô thắng giữ nguyên


def test_s3_khung_chua_tu_60_phan_tram_du_iou_thap():
    """Ô nhỏ nằm gọn trong ô to (IoU < 0,3) vẫn là trùng (đột biến bỏ nhánh chứa ≥60% ⇒ đỏ)."""
    cao, thap = _hai_vet_trung_it_khung(110, 102, 10, 8)
    a, b = cao.khung_render[0], thap.khung_render[0]
    hop = trung_vet._hop
    g = trung_vet._giao(hop(a, 4), hop(b, 4))
    assert g / (trung_vet._dt(hop(a, 4)) + trung_vet._dt(hop(b, 4)) - g) <= trung_vet.IOU_KHUNG
    duong_ong.xu_ly_trung_vet([thap, cao])
    assert len(thap.khung_render) == 90


def test_s3_khung_iou_tren_03_ma_khong_chua_60():
    """Hai ô cùng cỡ lệch ngang: IoU > 0,3 nhưng giao < 60% ô nhỏ ⇒ chỉ nhánh IoU bắt (đột biến bỏ nhánh IoU ⇒ đỏ)."""
    cao, thap = _hai_vet_trung_it_khung(122)
    a, b = trung_vet._hop(cao.khung_render[0], 4), trung_vet._hop(thap.khung_render[0], 4)
    g = trung_vet._giao(a, b)
    assert g / trung_vet._dt(a) < trung_vet.CHUA_KHUNG and g / (2 * trung_vet._dt(a) - g) > trung_vet.IOU_KHUNG
    duong_ong.xu_ly_trung_vet([thap, cao])
    assert len(thap.khung_render) == 90


# ---- khoá cỡ (B4) + S4

def test_khoa_co_moi_khung_cung_co_giu_tam():
    che = {0: {"x": 10, "y": 10, "w": 40, "h": 20}, 1: {"x": 50, "y": 12, "w": 44, "h": 24}, 2: {"x": 90, "y": 8, "w": 36, "h": 20}}
    tam = {k: (e["x"] + e["w"] / 2, e["y"] + e["h"] / 2) for k, e in che.items()}
    duong_ong._khoa_co(che)
    assert {(e["w"], e["h"]) for e in che.values()} == {(40, 20)}
    assert all(abs(e["x"] + e["w"] / 2 - tam[k][0]) <= 0.5 and abs(e["y"] + e["h"] / 2 - tam[k][1]) <= 0.5 for k, e in che.items())


def test_logo_moi_duc_03():
    """S4: logo trắng alpha 1 trên nền đen ⇒ điểm ảnh ≈ 0,3 × 255 (đột biến duc=1 ⇒ đỏ)."""
    assert render.DUC_LOGO == 0.3
    frame = np.zeros((20, 20, 3), np.uint8)
    logo = (np.full((10, 10, 3), 255, np.float32), np.ones((10, 10, 1), np.float32))
    render.dan_logo_contain(frame, logo, 5, 5, 10, 10)
    assert abs(int(frame[10, 10, 0]) - round(0.3 * 255)) <= 1 and frame[0, 0, 0] == 0


def test_s3_tang_khung_go_het_khung_thi_bo_im_ca_vet():
    """Review PR #160 #3: vết thấp không chạm (PAD_TAM_NEN) nhưng mọi khung trùng vết cao theo `plate_pad` lớn ⇒ tầng KHUNG gỡ hết
    khung_render ⇒ bỏ im cả vết, không để `render` với 0 khung (đột biến bỏ nhánh này ⇒ đỏ)."""
    cao = _vet(100, 100, range(50), box_cum=3)
    thap = _vet(100 + 40 + 2 * 4 + 1, 100, range(50), box_cum=1)
    for e in thap.khung_render:
        e["plate_pad"] = 200
    duong_ong.xu_ly_trung_vet([cao, thap])
    assert cao.trang_thai == "render" and thap.trang_thai == BO_TRUNG_VET and thap.khung_render == []
