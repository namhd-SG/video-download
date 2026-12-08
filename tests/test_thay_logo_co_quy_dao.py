"""Cờ THAY_LOGO_QUY_DAO (P0: tat|bong|bat): `tat` không gọi bộ nhận; `bong` chỉ ghi cột qd_* (đầu ra = v2); lỗi bộ nhận không làm hỏng job;
cổng phạm vi khổ/fps; luật nhận + allowlist; phiên bản thuật toán đổi khi tài nguyên quỹ đạo đổi 1 byte."""
import pytest

from tiktok_music_downloader.thay_logo import nhat_ky, quy_dao


@pytest.mark.parametrize("gt,mong", [(None, "tat"), ("tat", "tat"), ("bong", "bong"), (" BONG ", "bong"), ("bat", "bat"), ("x", "tat")])
def test_che_do(monkeypatch, gt, mong):
    if gt is None:
        monkeypatch.delenv(quy_dao.TEN_CO, raising=False)
    else:
        monkeypatch.setenv(quy_dao.TEN_CO, gt)
    assert quy_dao.che_do() == mong


@pytest.mark.parametrize("w,h,fps,mong", [
    (720, 1280, 30, None), (1080, 1920, 25, None), (360, 640, 25, None), (540, 960, 30, None), (720, 1284, 30, None),
    (720, 900, 30, "ngoai_pham_vi_kho"), (360, 450, 30, "ngoai_pham_vi_kho"), (1280, 720, 30, "ngoai_pham_vi_kho"),
    (1080, 1080, 30, "ngoai_pham_vi_kho"), (270, 480, 30, "ngoai_pham_vi_kho"), (720, 1280, 0, "ngoai_pham_vi_fps"),
    (720, 1280, 120, "ngoai_pham_vi_fps")])
def test_kiem_pham_vi(w, h, fps, mong):
    assert quy_dao.kiem_pham_vi(w, h, fps) == mong


def _m(logo, qd, z, mx):
    return {"logo": logo, "quy_dao": qd, "z": z, "max": mx}


def test_chon_ket_qua_luat_va_allowlist():
    assert quy_dao.chon_ket_qua({})["trang_thai"] == "khong_khop"
    r = quy_dao.chon_ket_qua({"a": _m("ho1", "ho1", 22.0, 0.25), "b": _m("icon_A3", "elip_5s", 5.0, 0.09)})
    assert (r["trang_thai"], r["best"]["logo"], r["z_thu2"]) == ("khop", "ho1", 5.0)
    assert quy_dao.chon_ket_qua({"a": _m("ho1", "ho1", 15.9, 0.25)})["trang_thai"] == "khong_khop"
    assert quy_dao.chon_ket_qua({"a": _m("ho1", "ho1", 30.0, 0.09)})["trang_thai"] == "khong_khop"
    assert quy_dao.chon_ket_qua({"a": _m("ho2", "elip_5s", 80.0, 0.45)})["trang_thai"] == "ngoai_allowlist"
    # A4 vào allowlist từ 04/12 (USER-CHỐT); ho2 vẫn ngoài
    assert quy_dao.chon_ket_qua({"a": _m("icon_A4", "elip_a4", 40.0, 0.3)})["trang_thai"] == "khop"
    assert quy_dao.chon_ket_qua({"a": _m("ho2", "elip_5s", 40.0, 0.3)})["trang_thai"] == "ngoai_allowlist"


def test_danh_gia_bong_khong_nem_loi(monkeypatch, tmp_path):
    from tiktok_music_downloader.thay_logo.quy_dao import nhan as N
    monkeypatch.setattr(quy_dao, "kiem_pham_vi", lambda *a: None)

    def hong(*a, **k):
        raise RuntimeError("bể")
    monkeypatch.setattr(N, "nhan", hong)
    cot = quy_dao.danh_gia_bong(str(tmp_path / "khong-co.mp4"))
    assert cot["qd_trang_thai"] == "loi" and cot["qd_giay"] >= 0


def _gia_nhan(n_mau):
    muc = {"logo": "ho1", "muc": "ho1", "quy_dao": "ho1", "bien_the": "ho1", "quay": False, "pha": 0, "z": 22.0, "max": 0.25}
    return lambda *a, **k: {"so_khung": 461, "fps": 25.0, "n_mau": n_mau, "seed": 0, "ket": {"x": muc}, "bang": {"ho1": (None, 1.0)}}


@pytest.mark.parametrize("n_mau,mong", [(40, "khop"), (12, "loi")])
def test_danh_gia_bong_hut_khung_la_loi_van_ghi_z(monkeypatch, n_mau, mong):
    # ngưỡng z ≥ 16 chỉ đúng tại K_SHIP mẫu ⇒ giải mã hụt khung không được báo `khop`
    from tiktok_music_downloader.thay_logo.quy_dao import nhan as N
    monkeypatch.setattr(quy_dao, "kiem_pham_vi", lambda *a: None)
    monkeypatch.setattr(N, "nhan", _gia_nhan(n_mau))
    cot = quy_dao.danh_gia_bong("khong-co.mp4")
    assert (cot["qd_trang_thai"], cot["qd_z"], cot["qd_n_mau"]) == (mong, 22.0, n_mau)


def test_danh_gia_bong_box_ngoai_loi_khong_xoa_ket_qua(monkeypatch):
    from tiktok_music_downloader.thay_logo.quy_dao import nhan as N
    monkeypatch.setattr(quy_dao, "kiem_pham_vi", lambda *a: None)
    monkeypatch.setattr(N, "nhan", _gia_nhan(40))

    def hong(*a, **k):
        raise ValueError("bể")
    monkeypatch.setattr(quy_dao, "ti_le_box_ngoai", hong)
    cot = quy_dao.danh_gia_bong("khong-co.mp4")
    assert (cot["qd_trang_thai"], cot["qd_z"], cot.get("qd_box_ngoai_qd")) == ("khop", 22.0, None)


def test_danh_gia_bong_ngoai_kho_khong_chay_bo_nhan(monkeypatch, tmp_path):
    pytest.importorskip("cv2")
    from tiktok_music_downloader.thay_logo.quy_dao import nhan as N
    monkeypatch.setattr(N, "nhan", lambda *a, **k: pytest.fail("không được chạy bộ nhận"))
    cot = quy_dao.danh_gia_bong(str(tmp_path / "khong-co.mp4"))  # 0×0 ⇒ ngoài phạm vi khổ
    assert cot["qd_trang_thai"] == "ngoai_pham_vi_kho"


def test_cot_qd_ghi_vao_nhat_ky(tmp_path):
    conn = nhat_ky.mo(tmp_path / "log.db")
    vid = nhat_ky.bat_dau_video(conn, nguon_video="drive:q")
    nhat_ky.cap_nhat_video(conn, vid, qd_trang_thai="khop", qd_z=22.5, qd_max=0.21, qd_z_thu2=5.1, qd_ket_qua='{"logo":"ho1"}',
                           qd_box_ngoai_qd=0.0, qd_giay=70.2, qd_n_mau=40, qd_seed=0)
    r = conn.execute("SELECT qd_trang_thai, qd_z, qd_n_mau, qd_seed FROM tl_video WHERE id=?", (vid,)).fetchone()
    assert tuple(r) == ("khop", 22.5, 40, 0)
    assert nhat_ky.mo(tmp_path / "log.db")  # mở lại DB đã có cột: không lỗi


def test_phien_ban_doi_khi_tai_nguyen_quy_dao_doi_mot_byte(monkeypatch, tmp_path):
    (tmp_path / "nhat_ky.py").write_text("K = 1")
    (tmp_path / "quy_dao").mkdir()
    (tmp_path / "quy_dao" / "nhan.py").write_text("Z = 16")
    tn = tmp_path / "tai_nguyen" / "quy_dao"
    tn.mkdir(parents=True)
    (tn / "elip_5s.json").write_bytes(b'{"P": 150}')
    monkeypatch.setattr(nhat_ky, "__file__", str(tmp_path / "nhat_ky.py"))
    a = nhat_ky.phien_ban_thuat_toan()
    (tn / "elip_5s.json").write_bytes(b'{"P": 151}')
    b = nhat_ky.phien_ban_thuat_toan()
    (tmp_path / "quy_dao" / "nhan.py").write_text("Z = 15")
    assert len({a, b, nhat_ky.phien_ban_thuat_toan()}) == 3  # gói con quy_dao/ cũng tính


def test_tai_nguyen_quy_dao_di_kem_package():
    from tiktok_music_downloader.thay_logo.quy_dao import thu_vien as TV
    np = pytest.importorskip("numpy")
    logo = TV.doc_logo()
    assert set(logo) == {"ho1", "icon_A3", "icon_A67", "icon_A67_B3", "ho2", "icon_A4", "cam_A1", "icon_xanh_la", "icon_lynix", "icon_p_tim", "icon_mat_54", "icon_khien_107", "icon_75", "icon_mat_76"}
    assert logo["icon_A67_B3"]["logo"] == "icon_A67"
    assert TV.elip_5s().shape == (150, 3) and TV.ho1().shape[1] == 3 and np.isnan(TV.ho1()).any()
    assert {q.ten: q.fps_goc for q in TV.DANH_SACH} == {"ho1": 25.0, "icon_xanh_la": 30.0, "icon_lynix": 30.0, "icon_p_tim": 30.0, "icon_mat_54": 30.0, "icon_khien_107": 30.0, "icon_75": 30.0, "icon_mat_76": 30.0, "elip_5s": 30.0, "elip_a4": 30.0, "lissajous_a1": 30.0}


def test_xu_ly_tat_khong_goi_bong_ghi_cot_va_dau_ra_y_het(monkeypatch, tmp_path):
    cv2 = pytest.importorskip("cv2")
    from thay_logo_tong_hop import tao_clip

    from tiktok_music_downloader.thay_logo import xu_ly_video
    from tiktok_music_downloader.watermark import find_ffmpeg
    ff = find_ffmpeg()
    if ff is None:
        pytest.skip("không có ffmpeg")
    clip = tao_clip(n=40)
    p = tmp_path / "goc.mp4"
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(40):
        out.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    out.release()
    goi = []
    monkeypatch.setattr(quy_dao, "danh_gia_bong", lambda v, b=(): goi.append(v) or {"qd_trang_thai": "khong_khop", "qd_giay": 1.0})
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = {}
    for che_do in ("tat", "bong"):
        monkeypatch.setenv(quy_dao.TEN_CO, che_do)
        kq[che_do] = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / f"ra_{che_do}.mp4"), conn,
                                       tmp_path / f"f_{che_do}", nguon_video="drive:x", ffmpeg=ff)
        assert len(goi) == (che_do == "bong")
    assert kq["tat"]["trang_thai"] == kq["bong"]["trang_thai"] == "render"
    assert (tmp_path / "ra_tat.mp4").read_bytes() == (tmp_path / "ra_bong.mp4").read_bytes()
    hang = {r["id"]: r for r in conn.execute("SELECT id, qd_trang_thai FROM tl_video")}
    assert hang[kq["tat"]["video_log_id"]]["qd_trang_thai"] is None
    assert hang[kq["bong"]["video_log_id"]]["qd_trang_thai"] == "khong_khop"
