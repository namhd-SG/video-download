"""Cắt outro thẻ app: dò đúng khung chuyển sang thẻ kết, chỉ cắt khi agy báo màn kết, cắt đúng số khung, lỗi không hỏng đầu ra."""
from types import SimpleNamespace

import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")
np = pytest.importorskip("numpy")

from tiktok_music_downloader.thay_logo import cat_outro, nhat_ky, xu_ly_video  # noqa: E402
from tiktok_music_downloader.watermark import find_ffmpeg  # noqa: E402

FFMPEG = find_ffmpeg()
pytestmark = pytest.mark.skipif(FFMPEG is None, reason="không tìm thấy ffmpeg")
FPS, NOI_DUNG, OUTRO = 30.0, 120, 75  # 4 s nội dung + 2,5 s thẻ kết


def _ghi(p, khung):
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (360, 640))
    for f in khung:
        out.write(f)
    out.release()
    return p


def _noi_dung(n, seed=0):
    """Cảnh động: dải sáng trôi trên nền nhiễu ⇒ mỗi khung khác khung cuối video."""
    rng = np.random.default_rng(seed)
    nen = rng.integers(60, 200, (640, 360, 3), dtype=np.uint8)
    for i in range(n):
        f = np.roll(nen, i * 7, axis=1).copy()
        cv2.rectangle(f, (0, (i * 11) % 600), (360, (i * 11) % 600 + 40), (255, 255, 255), -1)
        yield f


def _the_ket(n):
    """Thẻ kết: nền đen, icon hiện dần 5 khung đầu rồi đứng yên."""
    for i in range(n):
        f = np.zeros((640, 360, 3), np.uint8)
        a = min(1.0, (i + 1) / 5)
        cv2.rectangle(f, (130, 250), (230, 350), (int(120 * a), int(160 * a), int(250 * a)), -1)
        cv2.putText(f, "APP", (140, 420), 0, 1.5, (int(255 * a),) * 3, 3)
        yield f


@pytest.fixture(scope="module")
def co_outro(tmp_path_factory):
    return _ghi(tmp_path_factory.mktemp("co") / "goc.mp4", [*_noi_dung(NOI_DUNG), *_the_ket(OUTRO)])


@pytest.fixture(scope="module")
def khong_outro(tmp_path_factory):
    return _ghi(tmp_path_factory.mktemp("khong") / "goc.mp4", list(_noi_dung(NOI_DUNG + OUTRO, seed=1)))


def _so_khung(p):
    c = cv2.VideoCapture(str(p))
    n = int(c.get(cv2.CAP_PROP_FRAME_COUNT))
    c.release()
    return n


def test_do_dung_khung_bat_dau_the_ket(co_outro):
    khung, diem, fps = cat_outro.tim_khung_outro(str(co_outro))
    assert khung == NOI_DUNG and diem >= cat_outro.DIEM_TOI_THIEU and fps == pytest.approx(FPS)


def test_video_khong_co_the_ket_thi_khong_do_ra(khong_outro):
    assert cat_outro.tim_khung_outro(str(khong_outro))[0] is None


def test_cat_giu_dung_khung_noi_dung_va_tra_giay_cat(co_outro, tmp_path):
    ra = tmp_path / "ra.mp4"
    ra.write_bytes(co_outro.read_bytes())
    assert cat_outro.cat_neu_can(str(co_outro), str(ra), FFMPEG, True) == {"cat_giay": round(OUTRO / FPS, 2)}
    assert _so_khung(ra) == NOI_DUNG
    assert not (tmp_path / "ra.cat.mp4").exists()


@pytest.mark.parametrize("man_ket", [False, None])
def test_agy_khong_bao_man_ket_thi_khong_cat(co_outro, tmp_path, man_ket):
    ra = tmp_path / "ra.mp4"
    ra.write_bytes(co_outro.read_bytes())
    assert cat_outro.cat_neu_can(str(co_outro), str(ra), FFMPEG, man_ket) == {}
    assert _so_khung(ra) == NOI_DUNG + OUTRO


def test_co_tat_thi_khong_cat(co_outro, tmp_path, monkeypatch):
    monkeypatch.setenv(cat_outro.TEN_CO, "tat")
    ra = tmp_path / "ra.mp4"
    ra.write_bytes(co_outro.read_bytes())
    assert cat_outro.cat_neu_can(str(co_outro), str(ra), FFMPEG, True) == {}
    assert _so_khung(ra) == NOI_DUNG + OUTRO


def test_ffmpeg_loi_giu_nguyen_dau_ra_khong_nem(co_outro, tmp_path):
    ra = tmp_path / "ra.mp4"
    ra.write_bytes(co_outro.read_bytes())
    truoc = ra.read_bytes()
    assert cat_outro.cat_neu_can(str(co_outro), str(ra), "/khong/co/ffmpeg", True) == {}
    assert ra.read_bytes() == truoc and not (tmp_path / "ra.cat.mp4").exists()


def test_xu_ly_ghi_cat_giay_vao_nhat_ky(co_outro, tmp_path, monkeypatch):
    """Nối dây: `xu_ly` render xong + agy báo màn kết ⇒ đầu ra bị cắt và `tl_video.cat_giay` ghi giây cắt."""
    def gia_render(video, khung, dau_ra, ffmpeg, **_):
        with open(video, "rb") as a, open(dau_ra, "wb") as b:
            b.write(a.read())
        return {}

    kq_gia = SimpleNamespace(trang_thai="render", ly_do="", vet=[], vet_bi_bo=[])
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: kq_gia)
    monkeypatch.setattr(xu_ly_video.render, "gom_khung_render", lambda ds: {0: [{"x": 0, "y": 0, "w": 4, "h": 4}]})
    monkeypatch.setattr(xu_ly_video.render, "render_video", gia_render)
    monkeypatch.setattr(xu_ly_video, "tao_anh_soi", lambda *a, **k: None)
    monkeypatch.setattr(xu_ly_video.nhat_ky, "luu_track", lambda *a, **k: None)
    conn = nhat_ky.mo(tmp_path / "log.db")
    ra = tmp_path / "ra.mp4"
    kq = xu_ly_video.xu_ly(str(co_outro), [], str(ra), conn, tmp_path / "f", nguon_video="drive:x", ffmpeg=FFMPEG, man_ket_agy=True)
    assert kq["trang_thai"] == "render" and _so_khung(ra) == NOI_DUNG
    v = conn.execute("SELECT cat_giay FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone()
    assert v[0] == pytest.approx(OUTRO / FPS, abs=0.01)
