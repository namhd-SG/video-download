"""Nhánh `THAY_LOGO_CHU=bat` (PR-2): cờ, mô hình dùng chung, dò vết/lấp/khoá cỡ trên clip tổng hợp nhỏ, render (vùng logo cũ đổi, khung
chưa biết giữ nguyên byte, tiếng/ống ffmpeg), rơi v2 khi lỗi/quá ngân sách/không nhận, phiên bản đổi khi tài nguyên đổi byte.
Clip tổng hợp 360×640: alpha learna (mô hình go) × nền trôi cosin, có khe không logo + một lần nhảy chỗ — không cần video thật."""
import json
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
from tiktok_music_downloader.thay_logo import chu_mo, nhat_ky  # noqa: E402
from tiktok_music_downloader.thay_logo.chu_mo import bat, chay_bat, cong_chu, go_chu, khoa_co, lien_mach, mo_hinh, render_chu, vet_viterbi  # noqa: E402
from tiktok_music_downloader.thay_logo.chu_mo.ngan_sach import DongHo, QuaNganSach  # noqa: E402

N, W, H = 90, 360, 640
KHE = range(30, 35)   # không logo


def _vi_tri(t):
    """(cx, cy) tâm canvas; nhảy chỗ ở khung 60."""
    return (120.0 + 2.0 * t, 250.0 + 0.5 * t) if t < 60 else (200.0 + 1.5 * (t - 60), 420.0 - 0.4 * (t - 60))


def _nen(t):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    return 50 + 12 * np.cos(0.05 * x + 0.02 * t) + 10 * np.cos(0.04 * y - 0.03 * t)


def _khung(t, co_logo=True):
    g = _nen(t)
    f = np.dstack([g, g, g])
    if co_logo:
        a, b = mo_hinh.nap("go").alpha_beta(f.shape, *_vi_tri(t), 1.0)
        f = f * (1 - a[..., None]) + b
    return np.clip(np.round(f), 0, 255).astype(np.uint8)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    d = tmp_path_factory.mktemp("chu_bat")
    p = d / "goc.mp4"
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (W, H))
    for t in range(N):
        out.write(_khung(t, t not in KHE))
    out.release()
    return str(p)


# ---------- 1. cờ ----------
@pytest.mark.parametrize("gt,mong", [(None, "tat"), ("tat", "tat"), ("bong", "bong"), ("bat", "bat"), (" BAT ", "bat"), ("x", "tat"), ("", "tat")])
def test_che_do(monkeypatch, gt, mong):
    monkeypatch.delenv(chu_mo.TEN_CO, raising=False) if gt is None else monkeypatch.setenv(chu_mo.TEN_CO, gt)
    assert chu_mo.che_do() == mong


# ---------- 2. mô hình ----------
def test_mo_hinh_dung_chung():
    ch = mo_hinh.nap("go")
    assert mo_hinh.nap("go") is ch and mo_hinh.nap("do") is not ch                  # nạp một lần, hai kênh
    assert 0.69 < ch.a_max < 0.71 and 0.59 < mo_hinh.nap("do").a_max < 0.61
    assert np.allclose(ch.F[..., 1], mo_hinh.C_GO * ch.F[..., 0])                  # aC = C·a
    s = []
    for cx, cy in ((100.0, 100.0), (103.3, 98.7)):                                 # dịch dưới điểm ảnh: tổng alpha bảo toàn
        ix, iy, al, be = ch.hop2(cx, cy, 1.0)
        s.append(float(al.sum()))
    assert abs(s[0] - s[1]) / s[0] < 0.01
    assert 110 < ch.rong < 130                                                      # chữ ~119 px rộng (a>0,1) ở tỉ lệ 1
    with pytest.raises(ValueError):
        mo_hinh.Chu2("la")


# ---------- 3. dò vết / lấp / khoá cỡ ----------
@pytest.fixture(scope="module")
def vt_do(clip):
    return vet_viterbi.dinh_vi(clip)


def test_dinh_vi_bam_sai_so_nho(vt_do):
    assert vt_do.shape == (N, 4)
    co = [t for t in range(N) if t not in KHE and t < N - 2 and vt_do[t, 3] < 3]
    assert len(co) >= 0.8 * (N - len(KHE) - 2)
    e = [np.hypot(*(vt_do[t, :2] - _vi_tri(t))) for t in co]
    assert np.percentile(e, 95) <= 2.0 and max(e) <= 3.0                            # bám ≤ 2 px (p95)


def test_lap_lien_mach_khoa_co_khong_bat_tat(clip, vt_do):
    from tiktok_music_downloader.thay_logo.chu_mo.doc_khung import DocKhung
    from tiktok_music_downloader.thay_logo.chu_mo.lap_bam import lap_bam
    mau = mo_hinh.MauChu(mo_hinh.nap("do"))
    kh = DocKhung(clip, 230.0, 8.0)
    try:
        vt = lien_mach.lien_mach(lap_bam(vt_do, kh, mau), kh, mau)
    finally:
        kh.dong()
    assert (np.round(vt[:, 3]) != 3).all()                                          # mọi khung trống được lấp (4/5/6)
    vt2, kc = khoa_co.khoa_co(vt, clip, mau, 230.0)
    assert khoa_co.doi_co_trong_doan(vt2) == 0 and kc["doan"]
    for d in kc["doan"]:
        assert abs(d["co"] - 1.0) <= 0.04                                           # cỡ thật 1,0
    c = cong_chu.do_cong(vt2)
    assert c["bat_tat"] == 0 and cong_chu.ly_do_roi_v2(c) is None
    for t in KHE:                                                                   # khe không logo vẫn được liền mạch (không tắt)
        assert vt2[t, 3] != 3


def test_lien_mach_noi_suy_va_dau_cuoi():
    vt = np.array([[0, 0, 1.0, 3]] * 2 + [[10, 10, 1.0, 0]] + [[0, 0, 1.0, 3]] * 2 + [[16, 10, 1.0, 0]] + [[0, 0, 1.0, 3]] * 2, float)
    ra = lien_mach.lien_mach(vt, None, None)
    assert list(np.round(ra[:, 3])) == [6, 6, 0, 4, 4, 0, 6, 6]
    assert np.allclose(ra[3, :2], [12, 10]) and np.allclose(ra[4, :2], [14, 10])    # nội suy tuyến tính
    assert np.allclose(ra[0, :2], [10, 10]) and np.allclose(ra[7, :2], [16, 10])    # đầu/cuối giữ vị trí gần nhất


def test_cong_chu_va_loai_co():
    vt = np.array([[1, 1, 1.0, 0], [1, 1, 1.0, 1], [1, 1, 1.30, 2], [1, 1, 1.0, 3], [1, 1, 1.0, 0]], float)
    ra, n = cong_chu.loai_co_ngoai_ti_le(vt)
    assert n == 1 and round(ra[2, 3]) == 3 and round(vt[2, 3]) == 2                 # không sửa mảng vào
    c = cong_chu.do_cong(ra)
    assert c["bat_tat"] == 2 and cong_chu.ly_do_roi_v2(c).startswith("logo_moi_bat_tat")
    assert cong_chu.ly_do_roi_v2(cong_chu.do_cong(np.array([[0, 0, 1, 3]] * 4, float))) == "khong_co_khung_go"
    assert cong_chu.ly_do_roi_v2(cong_chu.do_cong(np.array([[0, 0, 1, 6]] * 4, float))) == "khong_co_khung_go"   # chỉ đè ≠ gỡ


def test_lien_mach_cuoi_video_dai_la_ngoai_noi_dung_khong_bat_tat():
    vt = np.array([[0, 0, 1.0, 3]] * 70 + [[10, 10, 1.0, 0]] * 5 + [[0, 0, 1.0, 3]] * 61, float)   # đầu 70 khung, cuối 61 khung: > 60
    ra = lien_mach.lien_mach(vt, None, None)
    assert (np.round(ra[:70, 3]) == 3).all() and (np.round(ra[75:, 3]) == 3).all()
    c = cong_chu.do_cong(ra)
    assert c["bat_tat"] == 0 and cong_chu.ly_do_roi_v2(c) is None and c["khong_logo"] == 131


# ---------- 4. render ----------
class _OngGia:
    """Thay ống ffmpeg: giữ khung thô để so từng byte."""

    def __init__(self):
        self.khung, self.stdin, self.stderr = [], self, self

    def write(self, b):
        self.khung.append(bytes(b))

    def close(self):
        pass

    def read(self):
        return b""

    def poll(self):
        return 0

    def wait(self):
        return 0

    def kill(self):
        pass


def test_render_chu_vung_logo_doi_khung_chua_biet_giu_byte(monkeypatch, clip, tmp_path):
    ong = _OngGia()
    monkeypatch.setattr(render_chu.render, "mo_ong_ffmpeg", lambda *a, **k: ong)
    vt = np.array([[*_vi_tri(t), 1.0, 0 if t >= 10 else 3] for t in range(N)])
    ch = mo_hinh.nap("go")
    r = render_chu.render_chu(clip, str(tmp_path / "x.mp4"), "ffmpeg", vt, np.ones(N), ch)
    assert (r["so_khung"], r["khung_giu"], r["khung_go"]) == (N, 10, N - 10) and len(ong.khung) == N
    cap = cv2.VideoCapture(clip)
    src = [cap.read()[1] for _ in range(N)]
    for t in range(10):                                                              # cờ 3: giữ nguyên byte
        assert ong.khung[t] == src[t].tobytes()
    logo = go_chu.Logo(int(round(ch.rong)))
    for t in (12, 45, 75):
        out = np.frombuffer(ong.khung[t], np.uint8).reshape(H, W, 3)
        mong = logo.phu(_khung(t, False), _vi_tri(t)[0] + ch.cx, _vi_tri(t)[1] + ch.cy)   # nền sạch + logo mới đục 0,3
        cx, cy = _vi_tri(t)
        y0, x0 = int(cy - 25), int(cx - 75)
        sl = (slice(y0, y0 + 50), slice(x0, x0 + 150))
        d_sau = np.abs(out[sl].astype(float) - mong[sl]).mean()
        d_truoc = np.abs(src[t][sl].astype(float) - mong[sl]).mean()
        assert d_sau < 0.35 * d_truoc and d_sau < 6.0
        assert np.abs(out.astype(float) - src[t]).max() > 20                         # vùng logo cũ đã đổi


def test_render_chu_qua_ngan_sach_xoa_file(monkeypatch, clip, tmp_path):
    ong = _OngGia()
    monkeypatch.setattr(render_chu.render, "mo_ong_ffmpeg", lambda *a, **k: ong)
    dh = DongHo(0.0)
    vt = np.array([[*_vi_tri(t), 1.0, 0] for t in range(N)])
    with pytest.raises(QuaNganSach):
        render_chu.render_chu(clip, str(tmp_path / "x.mp4"), "ffmpeg", vt, np.ones(N), mo_hinh.nap("go"), dh)


def test_render_chu_ffmpeg_that_giu_tieng_va_khung(clip, tmp_path):
    from tiktok_music_downloader.watermark import find_ffmpeg
    ff = find_ffmpeg()
    if ff is None:
        pytest.skip("không có ffmpeg")
    vt = np.array([[*_vi_tri(t), 1.0, 0] for t in range(N)])
    ra = tmp_path / "ra.mp4"
    r = render_chu.render_chu(clip, str(ra), ff, vt, np.ones(N), mo_hinh.nap("go"))
    cap = cv2.VideoCapture(str(ra))
    assert r["so_khung"] == N and int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) == N and (int(cap.get(3)), int(cap.get(4))) == (W, H)


# ---------- 5. rơi v2 ----------
def _nhan_khop(monkeypatch):
    monkeypatch.setattr(bat, "danh_gia", lambda v, qd=None: ({"ch_trang_thai": "khop", "ch_giay": 5.0}, None))


def _chay(tmp_path, *, qd=None, con_lai=lambda: 300.0):
    ra = tmp_path / "ra.mp4"
    ra.write_bytes(b"v2")
    cot, khung = bat.chay_bat("goc.mp4", str(ra), "ffmpeg", qd, con_lai)
    return cot, khung, ra


@pytest.mark.parametrize("loi,ly", [
    (RuntimeError("bể"), "loi: RuntimeError: bể"), (QuaNganSach("x"), "qua_ngan_sach"), (chay_bat.KhongChe("logo_moi_bat_tat_3"), "logo_moi_bat_tat_3"),
    (ValueError("không mở được"), "loi: ValueError: không mở được")])
def test_chay_bat_loi_roi_v2_giu_file_v2(monkeypatch, tmp_path, loi, ly):
    _nhan_khop(monkeypatch)

    def hong(video, tam, *a, **k):
        Path(tam).write_bytes(b"do")
        raise loi
    monkeypatch.setattr(bat, "chay_video", hong)
    cot, khung, ra = _chay(tmp_path)
    assert (cot["ch_quyet_dinh"], cot["ch_ly_do"], khung) == ("v2", ly, None)
    assert ra.read_bytes() == b"v2" and not list(tmp_path.glob("*.chu*"))         # file v2 nguyên, file tạm xoá


@pytest.mark.parametrize("tt", ["khong_khop", "ngoai_allowlist", "loi", "bo_qua_quy_dao", "ngoai_pham_vi_kho"])
def test_chay_bat_khong_nhan_thi_khong_dung_den_dau_ra(monkeypatch, tmp_path, tt):
    monkeypatch.setattr(bat, "danh_gia", lambda v, qd=None: ({"ch_trang_thai": tt, "ch_giay": 1.0}, None))
    monkeypatch.setattr(bat, "chay_video", lambda *a, **k: pytest.fail("không được dò vết khi không nhận"))
    cot, khung, ra = _chay(tmp_path)
    assert (cot["ch_quyet_dinh"], cot["ch_ly_do"], khung, ra.read_bytes()) == ("v2", tt, None, b"v2")


def test_chay_bat_het_ngan_sach_sau_nhan(monkeypatch, tmp_path):
    _nhan_khop(monkeypatch)
    monkeypatch.setattr(bat, "chay_video", lambda *a, **k: pytest.fail("hết ngân sách"))
    assert _chay(tmp_path, con_lai=lambda: -1.0)[0]["ch_ly_do"] == "qua_ngan_sach"


def test_chay_bat_thanh_cong_thay_dau_ra_va_ghi_cot(monkeypatch, tmp_path):
    _nhan_khop(monkeypatch)
    r = dict(giay={"dinh_vi": 10.0, "lap": 2.0, "khoa_co": 1.0, "uoc_k": 3.0, "render": 20.0}, cong={"bat_tat": 0}, khoa_co={"doan": [{"tu": 0, "den": 9, "co": 1.0}]},
             k_p5_50_95=[1, 1, 1], khung_go=9, khung_chi_de=0, khung_giu=1, so_khung=10, khung_chu={3: [{"x": 1, "y": 2, "w": 3, "h": 4}]})

    def tot(video, tam, *a, **k):
        Path(tam).write_bytes(b"che")
        return r
    monkeypatch.setattr(bat, "chay_video", tot)
    cot, khung, ra = _chay(tmp_path)
    assert ra.read_bytes() == b"che" and khung == r["khung_chu"] and not list(tmp_path.glob("*.chu*"))
    assert (cot["ch_quyet_dinh"], cot["ch_giay_dinh_vi"], cot["ch_giay_render"], cot["ch_so_khoang"]) == ("render_chu", 13.0, 23.0, 1)
    j = json.loads(cot["ch_logo_da_thay"])
    assert j["giay"]["nhan"] == 5.0 and j["khung_go"] == 9


def test_xu_ly_bat_roi_v2_dau_ra_y_het_tat(monkeypatch, tmp_path):
    from tiktok_music_downloader.thay_logo import xu_ly_video
    from tiktok_music_downloader.watermark import find_ffmpeg
    ff = find_ffmpeg()
    if ff is None:
        pytest.skip("không có ffmpeg")
    from thay_logo_tong_hop import tao_clip
    clip = tao_clip(n=40)
    p = tmp_path / "goc.mp4"
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(40):
        w.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    w.release()
    monkeypatch.delenv("THAY_LOGO_QUY_DAO", raising=False)
    goi = []
    monkeypatch.setattr(xu_ly_video, "chu_bat", lambda *a, **k: goi.append(a[3]) or ({"ch_quyet_dinh": "v2", "ch_ly_do": "loi: x", "ch_trang_thai": "khop"}, None))
    monkeypatch.setattr(chu_mo, "danh_gia_bong", lambda *a, **k: {"ch_trang_thai": "khong_khop", "ch_giay": 1.0})
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = {}
    for che in ("tat", "bong", "bat"):   # chỉ `bat` gọi chu_bat; `bong` byte-giống v2
        monkeypatch.setenv(chu_mo.TEN_CO, che)
        kq[che] = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / f"ra_{che}.mp4"), conn, tmp_path / f"f_{che}",
                                    nguon_video="drive:x", ffmpeg=ff)
    assert len(goi) == 1 and kq["tat"]["trang_thai"] == kq["bat"]["trang_thai"] == "render"
    assert (tmp_path / "ra_tat.mp4").read_bytes() == (tmp_path / "ra_bong.mp4").read_bytes() == (tmp_path / "ra_bat.mp4").read_bytes()
    r = conn.execute("SELECT ch_quyet_dinh, ch_ly_do FROM tl_video WHERE id=?", (kq["bat"]["video_log_id"],)).fetchone()
    assert tuple(r) == ("v2", "loi: x")


def test_cot_bat_ghi_vao_nhat_ky_va_mo_lai(tmp_path):
    conn = nhat_ky.mo(tmp_path / "log.db")
    vid = nhat_ky.bat_dau_video(conn, nguon_video="drive:q")
    nhat_ky.cap_nhat_video(conn, vid, ch_quyet_dinh="render_chu", ch_ly_do="", ch_giay_dinh_vi=90.5, ch_giay_render=60.0, ch_so_khoang=7, ch_logo_da_thay="{}")
    r = conn.execute("SELECT ch_quyet_dinh, ch_giay_dinh_vi, ch_giay_render, ch_so_khoang FROM tl_video WHERE id=?", (vid,)).fetchone()
    assert tuple(r) == ("render_chu", 90.5, 60.0, 7) and nhat_ky.mo(tmp_path / "log.db")


# ---------- 6. đột biến tài nguyên ----------
@pytest.mark.parametrize("ten", ["learna_go.npz", "logo_chu_tran.png"])
def test_phien_ban_doi_khi_tai_nguyen_bat_doi_mot_byte(monkeypatch, tmp_path, ten):
    (tmp_path / "nhat_ky.py").write_text("K = 1")
    tn = tmp_path / "tai_nguyen" / "chu"
    tn.mkdir(parents=True)
    for t in ("learna_go.npz", "logo_chu_tran.png"):
        (tn / t).write_bytes(b"\x00\x01")
    monkeypatch.setattr(nhat_ky, "__file__", str(tmp_path / "nhat_ky.py"))
    a = nhat_ky.phien_ban_thuat_toan()
    (tn / ten).write_bytes(b"\x00\x02")
    assert nhat_ky.phien_ban_thuat_toan() != a


def test_tai_nguyen_bat_di_kem_package():
    tn = mo_hinh.TAI_NGUYEN
    assert (tn / "learna_go.npz").stat().st_size > 1000 and cv2.imread(str(tn / "logo_chu_tran.png"), -1).shape[2] == 4
    assert '"tai_nguyen/chu/*.png"' in (Path(__file__).resolve().parent.parent / "pyproject.toml").read_text()


def _clip_xu_ly(tmp_path):
    from tiktok_music_downloader.watermark import find_ffmpeg
    ff = find_ffmpeg()
    if ff is None:
        pytest.skip("không có ffmpeg")
    from thay_logo_tong_hop import tao_clip
    clip = tao_clip(n=40)
    p = tmp_path / "goc.mp4"
    w = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(40):
        w.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    w.release()
    return ff, clip, p


def _chu_tot(goi, khung_chu):
    """chu_bat giả: ghi bản che chữ lên dau_ra, nhớ nguon_render đã truyền."""
    def f(video, dau_ra, *a, nguon_render=None, **k):
        goi.append(nguon_render)
        Path(dau_ra).write_bytes(b"che")
        return {"ch_quyet_dinh": "render_chu", "ch_ly_do": "", "ch_trang_thai": "khop"}, khung_chu
    return f


def test_moi_box_duoc_che():
    from tiktok_music_downloader.thay_logo.box_moi import BoxMoi
    from tiktok_music_downloader.thay_logo.xu_ly_video import _moi_box_duoc_che
    b = [BoxMoi(khung=10, x=100, y=100, w=40, h=20)]
    assert _moi_box_duoc_che([], {})
    assert _moi_box_duoc_che(b, {}, {12: [{"x": 95, "y": 98, "w": 50, "h": 25}]})       # ±3 khung, phủ trọn
    assert not _moi_box_duoc_che(b, {14: [{"x": 95, "y": 98, "w": 50, "h": 25}]})       # ngoài ±3 khung
    assert not _moi_box_duoc_che(b, {10: [{"x": 130, "y": 100, "w": 40, "h": 20}]})     # phủ 25% < 50%


def test_xu_ly_bat_chu_ve_len_dau_ra_v2(monkeypatch, tmp_path):
    """Review #1: v2 đã render ⇒ chữ gỡ+đè LÊN đầu ra v2 (nguon_render = đầu ra), không render lại từ gốc làm mất vết v2."""
    from tiktok_music_downloader.thay_logo import xu_ly_video
    ff, clip, p = _clip_xu_ly(tmp_path)
    monkeypatch.delenv("THAY_LOGO_QUY_DAO", raising=False)
    monkeypatch.setenv(chu_mo.TEN_CO, "bat")
    goi = []
    monkeypatch.setattr(xu_ly_video, "chu_bat", _chu_tot(goi, {3: [{"x": 1, "y": 2, "w": 3, "h": 4}]}))
    ra = tmp_path / "ra.mp4"
    kq = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(ra), nhat_ky.mo(tmp_path / "log.db"), tmp_path / "f",
                           nguon_video="drive:x", ffmpeg=ff)
    assert goi == [str(ra)] and kq["trang_thai"] == "render" and ra.read_bytes() == b"che"


@pytest.mark.parametrize("phu, mong", [(True, "render"), (False, "cho_nguoi")])
def test_xu_ly_bat_v2_cho_nguoi_chi_render_khi_chu_phu_moi_box(monkeypatch, tmp_path, phu, mong):
    """Review #2: v2 chờ người + chữ khop ⇒ chỉ `render` khi vùng chữ phủ MỌI box; còn box ngoài (logo khác) ⇒ chờ người, không file."""
    from tiktok_music_downloader.thay_logo import xu_ly_video
    from tiktok_music_downloader.thay_logo.duong_ong import KetQuaVet, KetQuaVideo
    ff, clip, p = _clip_xu_ly(tmp_path)
    monkeypatch.delenv("THAY_LOGO_QUY_DAO", raising=False)
    monkeypatch.setenv(chu_mo.TEN_CO, "bat")
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: KetQuaVideo(vet=[KetQuaVet("cho_nguoi", 5, ly_do="x")], so_box=5, so_cum=1))
    boxes = clip.box_moi(khung=(5, 12, 20, 28, 35))
    khung_chu = {b.khung: [{"x": b.x - 2, "y": b.y - 2, "w": b.w + 4, "h": b.h + 4}] for b in (boxes if phu else boxes[:-1])}
    goi = []
    monkeypatch.setattr(xu_ly_video, "chu_bat", _chu_tot(goi, khung_chu))
    ra = tmp_path / "ra.mp4"
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(p), boxes, str(ra), conn, tmp_path / "f", nguon_video="drive:x", ffmpeg=ff)
    assert goi == [None] and kq["trang_thai"] == mong and ra.exists() == phu and (kq["dau_ra"] is not None) == phu
    if not phu:
        r = conn.execute("SELECT ch_quyet_dinh, ch_ly_do FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone()
        assert tuple(r) == ("v2", "con_box_ngoai_vung_chu")


@pytest.mark.parametrize("vet_cu, mien_tay", [(["vet_luot_truoc"], False), (None, True)])
def test_xu_ly_bat_luot_lam_lai_van_che_chu(monkeypatch, tmp_path, vet_cu, mien_tay):
    """Review #3: lượt làm lại (vet cũ / box tay) render lại từ gốc ⇒ nhánh chữ phải chạy lại, không thì Learna lộ lại."""
    from tiktok_music_downloader.thay_logo import xu_ly_video
    from tiktok_music_downloader.thay_logo.duong_ong import KetQuaVet, KetQuaVideo
    ff, clip, p = _clip_xu_ly(tmp_path)
    monkeypatch.delenv("THAY_LOGO_QUY_DAO", raising=False)
    monkeypatch.setenv(chu_mo.TEN_CO, "bat")
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: KetQuaVideo(vet=[KetQuaVet("cho_nguoi", 5, ly_do="x")], so_box=5, so_cum=1))
    boxes = clip.box_moi(khung=(5, 12, 20, 28, 35))
    goi = []
    monkeypatch.setattr(xu_ly_video, "chu_bat", _chu_tot(goi, {b.khung: [{"x": b.x - 2, "y": b.y - 2, "w": b.w + 4, "h": b.h + 4}] for b in boxes}))
    ra = tmp_path / "ra.mp4"
    kq = xu_ly_video.xu_ly(str(p), boxes, str(ra), nhat_ky.mo(tmp_path / "log.db"), tmp_path / "f", nguon_video="drive:x", ffmpeg=ff,
                           vet_cu=vet_cu, mien_tay=mien_tay)
    assert goi == [None] and kq["trang_thai"] == "render" and ra.read_bytes() == b"che"


def test_xu_ly_bat_giay_xu_ly_khong_tinh_nhanh_chu(monkeypatch, tmp_path):
    """Review #4: giay_xu_ly giữ nghĩa v2 (+ ảnh trước/sau như 9cbd00e); giây nhánh chữ chỉ nằm ở ch_giay*, còn ket_thuc là giờ thật."""
    import time as _t
    from tiktok_music_downloader.thay_logo import xu_ly_video
    ff, clip, p = _clip_xu_ly(tmp_path)
    monkeypatch.delenv("THAY_LOGO_QUY_DAO", raising=False)
    monkeypatch.setenv(chu_mo.TEN_CO, "bat")
    tot = _chu_tot([], {3: [{"x": 1, "y": 2, "w": 3, "h": 4}]})
    monkeypatch.setattr(xu_ly_video, "chu_bat", lambda *a, **k: (_t.sleep(1.0), tot(*a, **k))[1])
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / "ra.mp4"), conn, tmp_path / "f",
                           nguon_video="drive:x", ffmpeg=ff)
    bd, kt, gx = conn.execute("SELECT bat_dau, ket_thuc, giay_xu_ly FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone()
    assert (kt - bd) - gx >= 0.9


def test_con_lai_chu_khong_vuot_tran_job():
    """Review #6: worker giết tiến trình con ở max(600, 10 × giây video) ⇒ ngân sách chữ không được vượt phần trần còn lại."""
    from tiktok_music_downloader.thay_logo.xu_ly_video import BIEN_TRAN_JOB_GIAY, _con_lai_chu
    assert _con_lai_chu(50.0, 0.0, 0.0) == 480.0                                       # min(0,8·600, 600 − 90 − 0)
    assert _con_lai_chu(50.0, 0.0, 340.0) == 600.0 - BIEN_TRAN_JOB_GIAY - 340.0          # v2 340 s ⇒ chữ chỉ còn 170 s
    assert _con_lai_chu(50.0, 0.0, 600.0) <= 0                                           # hết trần ⇒ rơi v2
    assert _con_lai_chu(200.0, 10.0, 100.0) == 590.0                                     # video dài: trần 2000 s, chặn ở 600 − đã qua


class _OngVoSom(_OngGia):
    """ffmpeg đóng stdin sau `k` khung nhưng thoát rc=0."""

    def __init__(self, k):
        super().__init__()
        self.k = k

    def write(self, b):
        if len(self.khung) >= self.k:
            raise BrokenPipeError
        super().write(b)


def test_render_chu_ffmpeg_dong_ong_som_rc0_khong_giao_file_cut(monkeypatch, clip, tmp_path):
    """Review #9: ffmpeg rc=0 mà ống vỡ giữa chừng ⇒ không giao file cụt."""
    monkeypatch.setattr(render_chu.render, "mo_ong_ffmpeg", lambda *a, **k: _OngVoSom(5))
    ra = tmp_path / "x.mp4"
    ra.write_bytes(b"cut")
    vt = np.array([[*_vi_tri(t), 1.0, 0] for t in range(N)])
    with pytest.raises(RuntimeError, match="đóng ống sớm ở khung 5"):
        render_chu.render_chu(clip, str(ra), "ffmpeg", vt, np.ones(N), mo_hinh.nap("go"))
    assert not ra.exists()
