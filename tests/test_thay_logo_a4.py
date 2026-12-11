"""Nhánh A4 thay ĐỦ 4 vùng (plan 261209-thay-logo-a4-du-3-vung): video tổng hợp từ tài nguyên repo (a4_tong_hop), không video khách.

Nhóm (agy R1b L8): cách ly trong xu_ly (bat + chữ bat), kiem_truoc chọn vùng/chu kỳ + tập âm, kiem_sau bắt đột biến, nguyên tử/lỗi/ngân sách
⇒ cho_nguoi không file, phòng thủ chiều sâu (A4 ngoài CAU_HINH/MUC_RENDER), khổ/fps/màn kết, tài nguyên (MANIFEST + băm phiên bản).
"""
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

import a4_tong_hop as T  # noqa: E402

from tiktok_music_downloader.thay_logo import chu_mo, nhat_ky, quy_dao, xu_ly_video  # noqa: E402
from tiktok_music_downloader.thay_logo.box_moi import BoxMoi  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import a4  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.a4 import kiem, render_a4 as R, tai_nguyen_a4 as TN, vung_tinh  # noqa: E402
from tiktok_music_downloader.watermark import find_ffmpeg  # noqa: E402

FFMPEG = find_ffmpeg()
pytestmark = pytest.mark.skipif(FFMPEG is None, reason="không tìm thấy ffmpeg")
N = 150
COT = {"qd_trang_thai": "khop", "qd_giay": 1.0, "qd_z": 50.0, "qd_max": 0.3, "qd_ket_qua": json.dumps(T.BEST)}


@pytest.fixture(scope="module")
def vd(tmp_path_factory):
    """Các video tổng hợp dùng chung (ghi 1 lần/module)."""
    d = tmp_path_factory.mktemp("a4")
    cache = {}

    def lay(ten, **kw):
        if ten not in cache:
            cache[ten] = T.ghi(str(d / f"{ten}.mp4"), FFMPEG, kw.pop("n", N), **kw)
        return cache[ten]
    return lay


def _xl(v, ra, **kw):
    return a4.xu_ly_a4(v, str(ra), FFMPEG, dict(COT), giay_video=N / 30, ngan_sach=kw.pop("ngan_sach", 300.0), **kw)


# ---- kiem_truoc: vùng nào thay được, chu kỳ chữ, tập âm ----
def test_kiem_truoc_du_3_vung_va_chu_ky_288(vd):
    kt = kiem.kiem_truoc(vd("du"), T.BEST)
    assert kt["da_thay"] == ["icon_goc", "nhan_day", "chu_bay"] and kt["chu"]["P"] == 288 and kt["chu"]["pha"] == 0
    assert kt["so_khung"] == N and kt["man_ket_tu"] == N


def test_kiem_truoc_chu_ky_360_va_pha_lech(vd):
    tn = TN.nap()
    b = np.roll(tn.bang_chu[360], -77, axis=0)   # video bắt đầu ở pha 77
    kt = kiem.kiem_truoc(vd("p360", bang_chu=b), T.BEST)
    assert "chu_bay" in kt["da_thay"] and (kt["chu"]["P"], kt["chu"]["pha"]) == (360, 77)


def test_kiem_truoc_chu_ky_la_khong_nhan_chu(vd):
    b288 = TN.nap().bang_chu[288]
    k = np.linspace(0, 288, 200, endpoint=False)   # cùng hình, chu kỳ 200 khung (lạ)
    b = np.stack([np.interp(k, np.arange(289), np.r_[b288[:, j], b288[0, j]]) for j in (0, 1)], 1)
    kt = kiem.kiem_truoc(vd("p200", bang_chu=b, n=240), T.BEST)
    assert "chu_bay" not in kt["da_thay"] and {"icon_goc", "nhan_day"} <= set(kt["da_thay"])


@pytest.mark.parametrize("thieu", ["goc", "day", "chu"])
def test_kiem_truoc_thieu_tung_vung(vd, thieu):
    kt = kiem.kiem_truoc(vd(f"thieu_{thieu}", **{thieu: False}), T.BEST)
    ten = {"goc": "icon_goc", "day": "nhan_day", "chu": "chu_bay"}[thieu]
    assert ten not in kt["da_thay"] and len(kt["da_thay"]) == 2 and ten in kt["ly_do"]


def test_tap_am_khong_lop_phu_A4_khong_vung_nao(vd):
    kt = kiem.kiem_truoc(vd("am", goc=False, day=False, bay=False, chu=False), T.BEST)
    assert kt["da_thay"] == []


def test_lop_phu_tinh_chi_o_giay_dau_khong_tinh(vd, tmp_path):
    """Lớp phủ tĩnh mất ở 1 s cuối (outro sạch) ⇒ vùng đó không đạt dù ≥ 95 % khung có (L4)."""
    import subprocess
    p = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "720x1280", "-r", "30", "-i", "-",
                          "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(tmp_path / "o.mp4")], stdin=subprocess.PIPE)
    for i in range(N):
        p.stdin.write(T.khung_a4(i, goc=i < N - 20).tobytes())
    p.stdin.close()
    assert p.wait() == 0
    kt = kiem.kiem_truoc(str(tmp_path / "o.mp4"), T.BEST)
    assert "icon_goc" not in kt["da_thay"] and kt["so"]["icon_goc"]["bien_min"] < kiem.T_TINH


def test_kiem_truoc_ngoai_pham_vi_bien_the_va_fps(vd):
    assert kiem.kiem_truoc(vd("du"), {**T.BEST, "bien_the": "elip_a4_co"})["da_thay"] == []
    assert kiem.kiem_truoc(vd("fps25", fps=25.0), T.BEST)["da_thay"] == []


def test_man_ket_toi_chu_khong_go_vung_tinh_van_thay(vd, tmp_path):
    v = vd("ket", n=180, toi_tu=140)
    kt = kiem.kiem_truoc(v, T.BEST)
    assert 135 <= kt["man_ket_tu"] <= 141 and set(kt["da_thay"]) == {"icon_goc", "nhan_day", "chu_bay"}
    k = _xl(v, tmp_path / "ra.mp4")
    assert k.quyet_dinh == "render_qd", k.ly_do
    assert json.loads(k.cot["qd_logo_da_thay"])["render"]["khung_chu"] == kt["man_ket_tu"]


# ---- render + kiem_sau đủ 4 vùng ----
def test_xu_ly_a4_du_4_vung_render(vd, tmp_path):
    k = _xl(vd("du"), tmp_path / "ra.mp4")
    assert (k.quyet_dinh, k.ly_do, k.ra) == ("render_qd", "a4_du_4_vung", str(tmp_path / "ra.mp4"))
    so = json.loads(k.cot["qd_logo_da_thay"])
    assert so["da_thay"] == ["icon_bay", "icon_goc", "nhan_day", "chu_bay"] and so["render"]["so_khung"] == N
    assert not list(tmp_path.glob("*.a4.mp4")) and len(k.khung) > N // 2


@pytest.mark.parametrize("kho", [(360, 640), (1080, 1920)])
def test_khac_kho_quy_doi(vd, tmp_path, kho):
    v = vd(f"kho{kho[0]}", rong=kho[0], cao=kho[1], n=120 if kho[0] > 720 else N)
    kt = kiem.kiem_truoc(v, T.BEST)
    assert set(kt["da_thay"]) == {"icon_goc", "nhan_day", "chu_bay"}, kt["ly_do"]
    if kho[0] < 720:   # render 1080p tốn thời gian: chỉ render khổ nhỏ
        k = _xl(v, tmp_path / "ra.mp4")
        assert k.quyet_dinh == "render_qd", k.ly_do


@pytest.mark.parametrize("dot_bien", ["bo_goc", "bo_bang", "bo_go_icon", "bo_go_chu", "goc_lech", "thieu_khung"])
def test_kiem_sau_bat_dot_bien_render(vd, tmp_path, monkeypatch, dot_bien):
    """Render bị làm hỏng từng kiểu ⇒ kiem_sau KHÔNG đạt ⇒ cho_nguoi, không file ra, không file tạm."""
    TAM = R.H.TAM_GOC

    class Lech(vung_tinh.DeTinh):   # đột biến chỉ trong RENDER (kiem_sau dựng ảnh kỳ vọng bằng DeTinh gốc)
        def __call__(self, f):
            if dot_bien == "bo_goc":
                return vung_tinh.dan_bgra(f, self.bang, *R.H.O_BANG)
            if dot_bien == "bo_bang":
                return self.lm.de(f, *TAM)[0]
            if dot_bien == "goc_lech":
                return vung_tinh.dan_bgra(self.lm.de(f, TAM[0] - 40, TAM[1] + 30)[0], self.bang, *R.H.O_BANG)
            return super().__call__(f)
    monkeypatch.setattr(R, "DeTinh", Lech)
    if dot_bien == "bo_go_icon":
        monkeypatch.setattr(TN.BanDo, "go", lambda self, f, *a, **k: (f, np.zeros((0, 0), np.float32), (0, 0, 0, 0)))
    elif dot_bien == "bo_go_chu":
        monkeypatch.setattr(R, "go_chu", lambda f, tn, cx, cy: (f, (0, 0, 0, 0)))
    elif dot_bien == "thieu_khung":
        goc = kiem._doc

        def doc_thieu(video, chon, han=None):
            for i, n, f in goc(video, chon, han):
                yield (i - 1, n, f) if f is None and video.endswith(".a4.mp4") else (i, n, f)
        monkeypatch.setattr(kiem, "_doc", doc_thieu)
    k = _xl(vd("du"), tmp_path / "ra.mp4")
    assert k.quyet_dinh == "cho_nguoi" and k.ly_do.startswith("a4_kiem_sau"), (dot_bien, k.ly_do)
    assert not (tmp_path / "ra.mp4").exists() and not list(tmp_path.glob("*.a4.mp4"))


@pytest.mark.parametrize("hong", ["ngoai_le_render", "ong_vo", "qua_ngan_sach", "ngoai_le_kiem_truoc", "json_hong"])
def test_loi_trong_nhanh_cho_nguoi_khong_file(vd, tmp_path, monkeypatch, hong):
    kw = {}
    if hong == "ngoai_le_render":
        monkeypatch.setattr(R.BoiCanhA4, "khung", lambda *a: (_ for _ in ()).throw(RuntimeError("hỏng giữa render")))
    elif hong == "ong_vo":   # ffmpeg nhận 3 khung rồi thoát ⇒ ống vỡ giữa chừng
        import subprocess

        def ong_ngan(ff, v, ra, W, H, fps, luong, crf):
            return subprocess.Popen([ff, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-i", "-",
                                     "-frames:v", "3", ra], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        monkeypatch.setattr(R.render, "mo_ong_ffmpeg", ong_ngan)
    elif hong == "qua_ngan_sach":   # qua cổng ngân sách lúc vào (≥ 60 s) rồi hết giờ GIỮA nhánh: đồng hồ nhảy 20 s mỗi lần đọc
        import types
        import sys
        XL = sys.modules["tiktok_music_downloader.thay_logo.quy_dao.a4.xu_ly_a4"]
        t = iter(range(0, 10**6, 20))
        monkeypatch.setattr(XL, "time", types.SimpleNamespace(monotonic=lambda: float(next(t))))
        kw["ngan_sach"] = 60.0
    elif hong == "ngoai_le_kiem_truoc":
        monkeypatch.setattr(kiem, "nap", lambda: (_ for _ in ()).throw(ValueError("tài nguyên hỏng")))
    v = vd("du")
    if hong == "json_hong":
        k = a4.xu_ly_a4(v, str(tmp_path / "ra.mp4"), FFMPEG, {**COT, "qd_ket_qua": "{hỏng"}, giay_video=5, ngan_sach=300)
    else:
        k = _xl(v, tmp_path / "ra.mp4", **kw)
    assert k.quyet_dinh == "cho_nguoi" and k.ra is None and k.ly_do.startswith(("a4_loi", "a4_qua_ngan_sach")), k.ly_do
    assert not (tmp_path / "ra.mp4").exists() and not list(tmp_path.glob("*.a4.mp4"))


# ---- cách ly trong xu_ly (QUY_DAO=bat + CHU=bat) ----
def _xu_ly(v, tmp_path, monkeypatch, cot=COT):
    monkeypatch.setenv(quy_dao.TEN_CO, "bat")
    monkeypatch.setenv(chu_mo.TEN_CO, "bat")
    monkeypatch.setattr(quy_dao, "danh_gia_bong", lambda v, boxes=(): dict(cot))
    for ten, mod in (("chay_loi", xu_ly_video), ("chu_bat", xu_ly_video), ("_de_them_vet_v2", xu_ly_video), ("_thu_render_qd", xu_ly_video)):
        monkeypatch.setattr(mod, ten, lambda *a, _t=ten, **k: pytest.fail(f"nhánh A4 không được gọi {_t}"))
    monkeypatch.setattr(xu_ly_video.render, "render_video", lambda *a, **k: pytest.fail("nhánh A4 không được render v2"))
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(v, [BoxMoi(10, 600, 20, 90, 90, nguon="agy")], str(tmp_path / "ra.mp4"), conn, tmp_path / "f",
                           nguon_video="drive:a4", ffmpeg=FFMPEG)
    return kq, dict(conn.execute("SELECT * FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone())


def test_xu_ly_a4_du_vung_render_cach_ly(vd, tmp_path, monkeypatch):
    kq, v = _xu_ly(vd("du"), tmp_path, monkeypatch)
    assert (kq["trang_thai"], kq["dau_ra"]) == ("render", str(tmp_path / "ra.mp4")) and (tmp_path / "ra.mp4").exists()
    assert (v["trang_thai"], v["qd_quyet_dinh"], v["qd_ly_do"], v["qd_che_do"]) == ("render", "render_qd", "a4_du_4_vung", "bat")
    assert v["qd_trang_thai"] == "khop" and v["duong_dan_sau"] and cv2.imread(v["duong_dan_sau"]) is not None
    assert json.loads(v["qd_logo_da_thay"])["da_thay"] == ["icon_bay", "icon_goc", "nhan_day", "chu_bay"]


def test_xu_ly_a4_thieu_bang_cho_nguoi_cach_ly(vd, tmp_path, monkeypatch):
    kq, v = _xu_ly(vd("thieu_day", day=False), tmp_path, monkeypatch)
    assert (kq["trang_thai"], kq["dau_ra"]) == ("cho_nguoi", None) and not (tmp_path / "ra.mp4").exists()
    assert v["qd_quyet_dinh"] == "cho_nguoi" and v["qd_ly_do"].startswith("a4_chua_du_logo") and "nhan_day" in v["qd_ly_do"]


@pytest.mark.parametrize("tt", ["ngoai_allowlist", "lech_noi_dung"])
def test_xu_ly_a4_khong_khop_cung_cach_ly_cho_nguoi(vd, tmp_path, monkeypatch, tt):
    kq, v = _xu_ly(vd("du"), tmp_path, monkeypatch, {**COT, "qd_trang_thai": tt})
    assert (kq["trang_thai"], kq["dau_ra"]) == ("cho_nguoi", None) and v["qd_quyet_dinh"] == "cho_nguoi"


# ---- phòng thủ chiều sâu: A4 ngoài đường render quỹ đạo chung ----
def test_a4_ngoai_cau_hinh_va_ban_do_chung():
    from tiktok_music_downloader.thay_logo.quy_dao.go_va_de import nap as nap_chung
    from tiktok_music_downloader.thay_logo.quy_dao.render_quy_dao import render_quy_dao
    assert "icon_A4" not in quy_dao.CAU_HINH and "icon_A4" not in nap_chung.MUC_RENDER
    with pytest.raises(ValueError):
        render_quy_dao("x.mp4", "y.mp4", "ffmpeg", T.BEST)
    with pytest.raises(ValueError):
        nap_chung.nap_ban_do("icon_A4")


# ---- tài nguyên ----
def test_tai_nguyen_phu_hinh_hoc_va_manifest():
    tn = TN.nap()
    al = TN.alpha_moi_720(tn.bang)
    assert TN.px_ho(tn.goc, al) == 0 and TN.px_ho(tn.day, al) == 0
    man = json.loads((TN.THU_MUC / "MANIFEST.json").read_text())
    assert sorted(man) == sorted(TN.TEP)


@pytest.mark.parametrize("tep", TN.TEP)
def test_dot_bien_1_byte_doi_phien_ban_va_nap_tu_choi(tmp_path, monkeypatch, tep):
    goc = Path(nhat_ky.__file__).resolve().parent
    ban = tmp_path / "thay_logo"
    shutil.copytree(goc, ban, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(nhat_ky, "__file__", str(ban / "nhat_ky.py"))
    truoc = nhat_ky.phien_ban_thuat_toan()
    p = ban / "tai_nguyen" / "quy_dao" / "a4" / tep
    b = bytearray(p.read_bytes())
    b[len(b) // 2] ^= 1
    p.write_bytes(bytes(b))
    assert nhat_ky.phien_ban_thuat_toan() != truoc
    monkeypatch.setattr(TN, "THU_MUC", p.parent)
    TN.nap.cache_clear()
    try:
        with pytest.raises(ValueError, match="MANIFEST"):
            TN.nap()
    finally:
        TN.nap.cache_clear()


def test_pyproject_dong_goi_tai_nguyen_a4():
    goc = Path(__file__).resolve().parents[1]
    assert '"tai_nguyen/quy_dao/a4/*"' in (goc / "pyproject.toml").read_text()
