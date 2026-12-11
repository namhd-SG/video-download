"""Render không được phá nội dung NGOÀI vùng thay (nghiệm thu plan p1 §6: "phá nội dung ngoài box = 0 khung").

So bản render với bản mã hoá lại KHÔNG thay gì, cùng tham số, crf 0: mọi khung không thay phải trùng từng điểm ảnh; khung có thay
chỉ được khác trong box + đệm tô lấp/tấm nền (+1px do lấy mẫu màu 2×2 của yuv420p).
"""
import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless (chưa có trong deps chính tới bước tích hợp)")

import numpy as np  # noqa: E402
from thay_logo_tong_hop import tao_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import render  # noqa: E402
from tiktok_music_downloader.watermark import find_ffmpeg  # noqa: E402

FFMPEG = find_ffmpeg()
pytestmark = pytest.mark.skipif(FFMPEG is None, reason="không tìm thấy ffmpeg")


def _ghi_video(khung, duong_dan):
    out = cv2.VideoWriter(str(duong_dan), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (khung[0].shape[1], khung[0].shape[0]))
    for g in khung:
        out.write(cv2.cvtColor(g, cv2.COLOR_GRAY2BGR))
    out.release()


def _doc(duong_dan):
    cap = cv2.VideoCapture(str(duong_dan))
    out = []
    while True:
        ok, f = cap.read()
        if not ok:
            return out
        out.append(f)


@pytest.fixture(scope="module")
def ca_render(tmp_path_factory):
    d = tmp_path_factory.mktemp("render")
    clip = tao_clip(n=30)
    goc = d / "goc.mp4"
    _ghi_video([clip.nguon.doc(i) for i in range(30)], goc)
    thay = {i: [{"frame": i, "x": x, "y": y, "w": w, "h": h}] for i, (x, y, w, h) in enumerate(clip.hop_that) if i % 2 == 0}
    dem = render.render_video(str(goc), thay, str(d / "ra.mp4"), FFMPEG, crf=0)
    render.render_video(str(goc), {}, str(d / "doi_chung.mp4"), FFMPEG, crf=0)
    return clip, thay, dem, _doc(d / "ra.mp4"), _doc(d / "doi_chung.mp4"), goc


def test_dem_khung_dung(ca_render):
    clip, thay, dem, ra, dc, _ = ca_render
    assert dem["so_khung"] == 30 == len(ra) == len(dc)
    assert dem["khung_thay"] == len(thay) == 15


def test_khung_khong_thay_trung_tung_diem_anh(ca_render):
    _, thay, _, ra, dc, _ = ca_render
    for i in range(30):
        if i not in thay:
            assert np.array_equal(ra[i], dc[i]), f"khung {i} không thay mà bị đổi"


def test_khung_thay_chi_doi_trong_box_va_dem(ca_render):
    _, thay, _, ra, dc, _ = ca_render
    bien = max(render.PAD_TO, render.PAD_TAM_NEN) + 1
    for i, es in thay.items():
        e = es[0]
        ngoai = np.ones(ra[i].shape[:2], bool)
        ngoai[max(0, e["y"] - bien):e["y"] + e["h"] + bien, max(0, e["x"] - bien):e["x"] + e["w"] + bien] = False
        assert np.array_equal(ra[i][ngoai], dc[i][ngoai]), f"khung {i}: đổi điểm ảnh NGOÀI vùng thay"
        assert not np.array_equal(ra[i][~ngoai], dc[i][~ngoai]), f"khung {i}: vùng thay không đổi gì"


def test_file_goc_khong_bi_dung(ca_render, tmp_path):
    *_, goc = ca_render
    truoc = goc.read_bytes()
    render.render_video(str(goc), {}, str(tmp_path / "x.mp4"), FFMPEG, crf=0)
    assert goc.read_bytes() == truoc


def test_ffmpeg_loi_thi_bao_loi_khong_im_lang(ca_render, tmp_path):
    *_, goc = ca_render
    with pytest.raises(RuntimeError):
        render.render_video(str(goc), {}, str(tmp_path / "khong-co-thu-muc" / "x.mp4"), FFMPEG)


def test_o_vuong_chon_logo_vuong_o_ngang_giu_a2():
    """Job 21 v153: icon app 101×99 ⇒ logo vuông; chữ Linguza 172×47 ⇒ logo A2 ngang như cũ."""
    assert render.la_o_vuong(101, 99)
    assert not render.la_o_vuong(172, 47)
    assert not render.la_o_vuong(10, 0)


def test_logo_vuong_doc_duoc_va_vuong():
    bgr, a = render.doc_logo(render.LOGO_VUONG)
    assert 0.8 <= bgr.shape[1] / bgr.shape[0] <= 1.25 and a.shape[:2] == bgr.shape[:2]


def test_dan_logo_vuong_vao_o_vuong_phu_kin_hon_a2():
    """Cùng ô 100×100: logo vuông phủ ≥ 60% diện tích, A2 ngang chỉ là vạch mỏng (< 30%) — lý do đổi."""
    def phu(logo):
        f = np.zeros((120, 120, 3), np.uint8)
        render.dan_logo_contain(f, logo, 10, 10, 100, 100)
        return (f.sum(axis=2) > 0).mean() * 120 * 120 / (100 * 100)
    assert phu(render.doc_logo(render.LOGO_VUONG)) >= 0.6
    assert phu(render.doc_logo()) < 0.3


def test_logo_ngang_mac_dinh_la_chu_tran_b():
    """User chọn B 10/12 18:2x: dải chữ ngang = chữ trần (không tấm nền) — tệp chung với nhánh che chữ; ảnh logo trên web cùng tệp."""
    assert render.LOGO_NGANG == render.LOGO_CHU_TRAN and render.LOGO_CHU_TRAN.is_file()
    bgr, a = render.doc_logo()
    b2, a2 = render.doc_logo(render.LOGO_CHU_TRAN)
    assert bgr.shape == b2.shape and np.array_equal(a, a2)
    # chữ trần: phần lớn trong suốt (đo 31% điểm có alpha); tấm nền mờ A2 phủ gần kín (đo 98%)
    assert (a > 0.05).mean() < 0.5 < (render.doc_logo(render.LOGO_A2)[1] > 0.05).mean()
