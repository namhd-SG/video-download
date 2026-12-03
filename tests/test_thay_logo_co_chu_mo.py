"""Cờ THAY_LOGO_CHU (PR-1: tat|bong): `tat` không gọi bộ nhận; `bong` chỉ ghi cột ch_* (đầu ra = v2); lỗi bộ nhận không làm hỏng job;
cổng phạm vi khổ/fps; luật nhận 1 logo thắng; bỏ qua khi quỹ đạo đã khớp / có vết cũ / box tay; phiên bản đổi khi tài nguyên chữ đổi."""
import pytest

from tiktok_music_downloader.thay_logo import chu_mo, nhat_ky


@pytest.mark.parametrize("gt,mong", [(None, "tat"), ("tat", "tat"), ("bong", "bong"), (" BONG ", "bong"), ("bat", "tat"), ("x", "tat")])
def test_che_do(monkeypatch, gt, mong):
    if gt is None:
        monkeypatch.delenv(chu_mo.TEN_CO, raising=False)
    else:
        monkeypatch.setenv(chu_mo.TEN_CO, gt)
    assert chu_mo.che_do() == mong


@pytest.mark.parametrize("w,h,fps,mong", [
    (720, 1280, 30, None), (720, 900, 30, None), (360, 450, 30, None), (1080, 1920, 25, None), (720, 1284, 30, None),
    (1280, 720, 30, "ngoai_pham_vi_kho"), (1080, 1080, 30, "ngoai_pham_vi_kho"), (270, 480, 30, "ngoai_pham_vi_kho"),
    (288, 360, 30, "ngoai_pham_vi_kho"), (0, 0, 30, "ngoai_pham_vi_kho"),
    (720, 1280, 22, "ngoai_pham_vi_fps"), (720, 1280, 23, None), (720, 1280, 61, None), (720, 1280, 120, "ngoai_pham_vi_fps")])
def test_kiem_pham_vi(w, h, fps, mong):
    assert chu_mo.kiem_pham_vi(w, h, fps) == mong


def test_chon_ket_qua_luat_mot_logo_thang():
    T = chu_mo.T_NHAN
    assert chu_mo.chon_ket_qua(T, {"chu_B8": 0.05}) == "khop"                 # đúng ngưỡng ⇒ nhận
    assert chu_mo.chon_ket_qua(T - 1e-4, {"chu_B8": 0.0}) == "khong_khop"
    assert chu_mo.chon_ket_qua(0.20, {"chu_B8": 0.20}) == "ngoai_allowlist"     # đối thủ hoà ⇒ không nhận
    assert chu_mo.chon_ket_qua(0.05, {"chu_B1": 0.30}) == "ngoai_allowlist"
    assert chu_mo.chon_ket_qua(0.05, {"chu_B1": 0.06}) == "khong_khop"
    assert chu_mo.chon_ket_qua(0.20, {}) == "khop"


def test_danh_gia_bong_khong_nem_loi(monkeypatch, tmp_path):
    from tiktok_music_downloader.thay_logo.chu_mo import nhan as N
    monkeypatch.setattr(chu_mo, "kiem_pham_vi", lambda *a: None)

    def hong(*a, **k):
        raise RuntimeError("bể")
    monkeypatch.setattr(N, "nhan", hong)
    cot = chu_mo.danh_gia_bong(str(tmp_path / "khong-co.mp4"))
    assert cot["ch_trang_thai"] == "loi" and cot["ch_giay"] >= 0


def _gia_nhan(n_mau, s2=0.15, doi_thu=None):
    L = {"C": 215.0, "bien_p75": 0.09, "ty_le_bien": 0.6, "s2": s2, "lien": 0.5, "s_p50": 1.0, "n_tinh": 1, "cham_tran": False}
    return lambda *a, **k: {"learna": L, "doi_thu": doi_thu or {"chu_B1": 0.01, "chu_B8": 0.04, "fravix_A5": 0.0}, "n_mau": n_mau, "seed": 0}


@pytest.mark.parametrize("n_mau,mong", [(72, "khop"), (60, "loi")])
def test_danh_gia_bong_hut_khung_la_loi_van_ghi_diem(monkeypatch, n_mau, mong):
    from tiktok_music_downloader.thay_logo.chu_mo import nhan as N
    monkeypatch.setattr(chu_mo, "kiem_pham_vi", lambda *a: None)
    monkeypatch.setattr(N, "nhan", _gia_nhan(n_mau))
    cot = chu_mo.danh_gia_bong("khong-co.mp4")
    assert (cot["ch_trang_thai"], cot["ch_diem"], cot["ch_n_mau"], cot["ch_seed"]) == (mong, 0.15, n_mau, 0)
    assert '"doi_thu"' in cot["ch_muc"] and cot.get("ch_box_ngoai") is None


def test_danh_gia_bong_bo_qua_khi_quy_dao_khop(monkeypatch):
    from tiktok_music_downloader.thay_logo.chu_mo import nhan as N
    monkeypatch.setattr(N, "nhan", lambda *a, **k: pytest.fail("không được chạy bộ nhận"))
    assert chu_mo.danh_gia_bong("khong-co.mp4", qd_trang_thai="khop")["ch_trang_thai"] == "bo_qua_quy_dao"


def test_danh_gia_bong_ngoai_kho_khong_chay_bo_nhan(monkeypatch, tmp_path):
    pytest.importorskip("cv2")
    from tiktok_music_downloader.thay_logo.chu_mo import nhan as N
    monkeypatch.setattr(N, "nhan", lambda *a, **k: pytest.fail("không được chạy bộ nhận"))
    cot = chu_mo.danh_gia_bong(str(tmp_path / "khong-co.mp4"))  # 0×0 ⇒ ngoài phạm vi khổ
    assert cot["ch_trang_thai"] == "ngoai_pham_vi_kho"


def test_cot_ch_ghi_vao_nhat_ky(tmp_path):
    conn = nhat_ky.mo(tmp_path / "log.db")
    vid = nhat_ky.bat_dau_video(conn, nguon_video="drive:q")
    nhat_ky.cap_nhat_video(conn, vid, ch_trang_thai="khop", ch_diem=0.15, ch_diem_p75=0.09, ch_ty_le_bien=0.6, ch_muc='{"logo":"learna"}',
                           ch_box_ngoai=None, ch_giay=80.0, ch_n_mau=72, ch_seed=0)
    r = conn.execute("SELECT ch_trang_thai, ch_diem, ch_n_mau, ch_seed FROM tl_video WHERE id=?", (vid,)).fetchone()
    assert tuple(r) == ("khop", 0.15, 72, 0)
    assert nhat_ky.mo(tmp_path / "log.db")  # mở lại DB đã có cột: không lỗi


def test_phien_ban_doi_khi_tai_nguyen_chu_doi_mot_byte(monkeypatch, tmp_path):
    (tmp_path / "nhat_ky.py").write_text("K = 1")
    (tmp_path / "chu_mo").mkdir()
    (tmp_path / "chu_mo" / "nhan.py").write_text("T = 0.11525")
    tn = tmp_path / "tai_nguyen" / "chu"
    tn.mkdir(parents=True)
    (tn / "learna.npz").write_bytes(b"\x00\x01")
    monkeypatch.setattr(nhat_ky, "__file__", str(tmp_path / "nhat_ky.py"))
    a = nhat_ky.phien_ban_thuat_toan()
    (tn / "learna.npz").write_bytes(b"\x00\x02")
    b = nhat_ky.phien_ban_thuat_toan()
    (tmp_path / "chu_mo" / "nhan.py").write_text("T = 0.12")
    assert len({a, b, nhat_ky.phien_ban_thuat_toan()}) == 3


def test_tai_nguyen_chu_di_kem_package():
    pytest.importorskip("numpy")
    from tiktok_music_downloader.thay_logo.chu_mo import nhan as N
    assert N.doc_mau("learna").shape == (52, 152)
    assert {t: N.doc_mau(t).shape for t, _ in N.DOI_THU} == {"chu_B1": (70, 185), "chu_B8": (64, 132), "fravix_A5": (40, 129)}


def test_vi_tri_cum_tat_dinh_va_trong_khoang():
    from tiktok_music_downloader.thay_logo.chu_mo import nhan as N
    a = N.vi_tri_cum(2526, N.K_SHIP, 0)
    assert a == N.vi_tri_cum(2526, N.K_SHIP, 0) and len(a) == 24 and a != N.vi_tri_cum(2526, N.K_SHIP, 1)
    assert all(int(0.02 * 2526) <= x < int(0.95 * 2526) - N.CUM * N.BUOC_CUM for x in a)


def _ghi_clip(tmp_path):
    cv2 = pytest.importorskip("cv2")
    from thay_logo_tong_hop import tao_clip
    clip = tao_clip(n=40)
    p = tmp_path / "goc.mp4"
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(40):
        out.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    out.release()
    return clip, p


def test_xu_ly_tat_khong_goi_bong_ghi_cot_va_dau_ra_y_het(monkeypatch, tmp_path):
    from tiktok_music_downloader.thay_logo import xu_ly_video
    from tiktok_music_downloader.watermark import find_ffmpeg
    ff = find_ffmpeg()
    if ff is None:
        pytest.skip("không có ffmpeg")
    clip, p = _ghi_clip(tmp_path)
    goi = []
    monkeypatch.setattr(chu_mo, "danh_gia_bong", lambda v, qd=None: goi.append((v, qd)) or {"ch_trang_thai": "khong_khop", "ch_giay": 1.0})
    monkeypatch.delenv("THAY_LOGO_QUY_DAO", raising=False)
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = {}
    for che_do in ("tat", "bong"):
        monkeypatch.setenv(chu_mo.TEN_CO, che_do)
        kq[che_do] = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / f"ra_{che_do}.mp4"), conn,
                                       tmp_path / f"f_{che_do}", nguon_video="drive:x", ffmpeg=ff)
        assert len(goi) == (che_do == "bong")
    assert goi[0][1] is None   # cờ quỹ đạo tắt ⇒ không có qd_trang_thai
    assert kq["tat"]["trang_thai"] == kq["bong"]["trang_thai"] == "render"
    assert (tmp_path / "ra_tat.mp4").read_bytes() == (tmp_path / "ra_bong.mp4").read_bytes()
    hang = {r["id"]: r for r in conn.execute("SELECT id, ch_trang_thai FROM tl_video")}
    assert hang[kq["tat"]["video_log_id"]]["ch_trang_thai"] is None
    assert hang[kq["bong"]["video_log_id"]]["ch_trang_thai"] == "khong_khop"


def test_xu_ly_bong_bo_qua_khi_co_vet_cu(monkeypatch, tmp_path):
    from tiktok_music_downloader.thay_logo import xu_ly_video
    from tiktok_music_downloader.watermark import find_ffmpeg
    ff = find_ffmpeg()
    if ff is None:
        pytest.skip("không có ffmpeg")
    clip, p = _ghi_clip(tmp_path)
    monkeypatch.setenv(chu_mo.TEN_CO, "bong")
    monkeypatch.setattr(chu_mo, "danh_gia_bong", lambda *a, **k: pytest.fail("lượt có vết cũ không chạy nhánh chữ"))
    from tiktok_music_downloader.thay_logo.duong_ong import xu_ly_video as chay_loi
    from tiktok_music_downloader.thay_logo.nguon_khung import NguonKhungVideo
    vet = chay_loi(NguonKhungVideo(str(p)), clip.box_moi(khung=(5, 12, 20, 28, 35)), None).vet
    assert vet
    conn = nhat_ky.mo(tmp_path / "log.db")
    xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(20,)), str(tmp_path / "ra2.mp4"), conn, tmp_path / "f2",
                      nguon_video="drive:x", ffmpeg=ff, vet_cu=vet)
