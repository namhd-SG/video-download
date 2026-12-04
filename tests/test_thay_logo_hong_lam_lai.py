"""Vá 3 (plan 261204-1800): Hỏng ⇒ hoàn tác RIÊNG video trong bộ ⇒ Chờ người / giữ gốc; ≤3 lần; một nguồn đếm; chặn áp bản lỗi.
Dùng Sân Drive GIẢ + DB file thật của test_thay_logo_ap_vao_bo (bất biến "không lúc nào bộ có cả G lẫn M" kiểm sau mỗi thao tác)."""
import pytest
from test_thay_logo_ap_vao_bo import BAN, F1, TEN, A, San, _chu

from tiktok_music_downloader.thay_logo import ap_vao_bo, hang_doi, hong_lam_lai, nhat_ky, tu_ap_vao_bo


@pytest.fixture
def san(tmp_path, monkeypatch):
    monkeypatch.setenv(hong_lam_lai.TEN_CO, "bat")
    monkeypatch.setenv(ap_vao_bo.ENV_BAT, "1")
    return San(tmp_path)


def _hong(san, i=0, loai="sot_watermark"):
    conn = san.mo()
    try:
        log_id = conn.execute("SELECT video_log_id FROM tl_job_video WHERE id=?", (san.vids[i],)).fetchone()[0]
        return hong_lam_lai.nhan_hong(conn, san.vids[i], log_id, A, loai)
    finally:
        conn.close()


def _v(san, i=0):
    conn = san.mo()
    try:
        return dict(conn.execute("SELECT * FROM tl_job_video WHERE id=?", (san.vids[i],)).fetchone())
    finally:
        conn.close()


def _dem_hong(san, i=0):
    conn = san.mo()
    try:
        return conn.execute("SELECT count(*) FROM tl_danh_gia WHERE job_video_id=? AND ket_qua='hong'", (san.vids[i],)).fetchone()[0]
    finally:
        conn.close()


def _ve_xong(san, i=0):
    """Giả lượt làm lại thành công: video về `xong` (như `_nhan_ket_qua` của worker làm lại)."""
    conn = san.mo()
    try:
        conn.execute("UPDATE tl_job_video SET trang_thai='xong', bo_qua_luc=NULL WHERE id=?", (san.vids[i],))
        conn.commit()
    finally:
        conn.close()


def test_chua_ap_hong_ve_cho_nguoi_ngay(san):
    kq = _hong(san)
    v = _v(san)
    assert kq["hong_hoan_tac"] == "khong_can" and kq["can_chay_ap"] is None
    assert v["trang_thai"] == "cho_nguoi" and v["hong_lan"] == 1 and v["bo_qua_luc"] is None and "Hỏng lần 1/3" in v["hong_ly_do"]
    assert _v(san, 1)["trang_thai"] == "xong"


def test_da_ap_hong_giu_xong_toi_khi_hoan_tac_xong_roi_moi_cho_nguoi(san):
    san.ap(); san.chay()
    kq = _hong(san)
    assert kq == {**kq, "hong_hoan_tac": "cho", "trang_thai": "xong", "can_chay_ap": san.job}  # chưa hoàn tác ⇒ CHƯA cho_nguoi
    san.chay()
    v = _v(san)
    assert v["trang_thai"] == "cho_nguoi" and v["hong_hoan_tac"] == "xong"
    assert san.drive.muc[BAN[1]]["parents"] == [F1]                  # G video 1 về bộ
    assert len(san.ban_moi_trong_bo()) == 1                           # M video 2 VẪN trong bộ (không hoàn tác cả bộ)
    assert [(h["chieu"], h["buoc"]) for h in san.hang()] == [("hoan_tac", "da_hoan_tac"), ("ap", "xong")]
    assert san.vi_pham == []


def test_hoan_tac_truot_thi_khong_cho_nguoi_va_nhin_thay_duoc(san):
    san.ap(); san.chay()
    _hong(san)
    san.drive.loi[("liet_ke_con", F1)] = TimeoutError("treo")
    san.chay()
    v = _v(san)
    assert v["trang_thai"] == "xong" and v["hong_hoan_tac"] == "truot"
    with pytest.raises(hong_lam_lai.LoiHong):  # đang trượt ⇒ không ghi Hỏng lần 2
        _hong(san)
    san.drive.loi.clear()
    san.quet()                                 # khởi động lại / Tiếp tục ⇒ chạy tiếp ⇒ chốt
    assert _v(san)["trang_thai"] == "cho_nguoi" and _v(san)["hong_hoan_tac"] == "xong"


def test_hong_gui_hai_lan_409_khong_cong_hai(san):
    san.ap(); san.chay()
    _hong(san)
    with pytest.raises(hong_lam_lai.LoiHong) as e:
        _hong(san)
    assert e.value.ma == 409 and _v(san)["hong_lan"] == 1 == _dem_hong(san)


def test_ba_lan_hong_thi_giu_goc_va_dem_khop_mot_nguon(san):
    for lan in (1, 2, 3):
        kq = _hong(san)
        v = _v(san)
        assert v["hong_lan"] == lan == _dem_hong(san)
        if lan < 3:
            assert kq["nhanh"] == "khoanh_lo" and v["bo_qua_luc"] is None
            _ve_xong(san)
    assert kq["nhanh"] == "giu_goc" and v["bo_qua_luc"] is not None and v["bo_qua_boi"] == "hong"
    with pytest.raises(hong_lam_lai.LoiHong):
        _hong(san)
    assert _dem_hong(san) == 3


@pytest.mark.parametrize("loai, nhanh", [("pha_noi_dung", "giu_goc"), ("sai_cho", "giu_goc"), ("che_phu_de", "giu_goc"),
                                         ("khac", "khoanh_lo")])
def test_nhanh_theo_loai_loi(san, loai, nhanh):
    kq = _hong(san, loai=loai)
    assert kq["nhanh"] == nhanh and (_v(san)["bo_qua_luc"] is not None) == (nhanh == "giu_goc")


def test_bo_dang_khoa_thi_409_tam_khong_ghi_gi(san):
    san.ap(); san.chay()
    conn = san.mo()
    conn.execute("INSERT INTO tl_ap_bo_khoa (folder_id, job_id, luc) VALUES (?,?,0)", (F1, 999))
    conn.commit(); conn.close()
    with pytest.raises(ap_vao_bo.LoiAp) as e:
        _hong(san)
    assert e.value.tam and _dem_hong(san) == 0 and _v(san)["hong_lan"] == 0


def test_ap_vao_bo_tat_ma_da_ap_thi_truot_ghi_ro(san, monkeypatch):
    san.ap(); san.chay()
    monkeypatch.setenv(ap_vao_bo.ENV_BAT, "0")
    kq = _hong(san)
    v = _v(san)
    assert kq["hong_hoan_tac"] == "truot" and v["trang_thai"] == "xong" and "đang tắt" in v["hong_ly_do"]


def test_ban_loi_con_trong_bo_khong_duoc_ap_lai_du_co_dat(san):
    """ĐK-3: Đạt chen vào (bề mặt khác) khi bản lỗi còn trong bộ ⇒ áp tay/tự áp vẫn bỏ qua video."""
    san.ap(); san.chay()
    _hong(san)
    san.drive.loi[("liet_ke_con", F1)] = TimeoutError("treo")
    san.chay()
    san.drive.loi.clear()
    conn = san.mo()
    try:
        nhat_ky.ghi_danh_gia(conn, _v(san)["video_log_id"], A, "dat")
        kq = ap_vao_bo.phan_loai(conn, san.job, A, _chu)
    finally:
        conn.close()
    assert san.vids[0] not in [v["id"] for v, _, _ in kq["lam"]]
    assert any(b["job_video_id"] == san.vids[0] for b in kq["bo_qua"])


def test_tu_ap_khong_chon_luot_co_ban_loi_trong_bo(tmp_path, monkeypatch):
    monkeypatch.setenv(hong_lam_lai.TEN_CO, "bat")
    monkeypatch.setenv(ap_vao_bo.ENV_BAT, "1")
    conn = nhat_ky.mo(tmp_path / "thay_logo_log.db")
    hang_doi.khoi_tao(conn)
    tu_ap_vao_bo.khoi_tao(conn)
    conn.execute("UPDATE tl_tu_ap_moc SET gia_tri=0")
    n = [{"kieu": "vao_bo", "video_id": f"V{i}", "file_id": BAN[i], "folder_id": F1, "ten": TEN[i]} for i in (1, 2)]
    job = hang_doi.tao_job(conn, A, n, ten_bo="N.1AAAA")
    vids = [r[0] for r in conn.execute("SELECT id FROM tl_job_video WHERE job_id=? ORDER BY id", (job,))]
    for vid in vids:
        lid = nhat_ky.bat_dau_video(conn, nguon_video="x")
        nhat_ky.ghi_danh_gia(conn, lid, A, "dat")
        hang_doi.dat(conn, vid, "xong", video_log_id=lid, drive_file_id_ra="R")
    assert job in tu_ap_vao_bo.moc_cac_luot(conn)
    conn.execute("UPDATE tl_job_video SET hong_hoan_tac='truot' WHERE id=?", (vids[0],))
    conn.commit()
    assert job not in tu_ap_vao_bo.moc_cac_luot(conn)


def test_ti_le_sai_dem_video_khong_dem_luot(san):
    _hong(san); _ve_xong(san); _hong(san)
    conn = san.mo()
    try:
        assert hong_lam_lai.ti_le_sai(conn, 0, 1e12) == {"tong": 2, "sai": 1, "ti_le": 0.5}
    finally:
        conn.close()


def test_ghi_danh_gia_khong_dem_hong_lan_chi_nhan_hong_dem(san):
    """hong_lan chỉ tăng trong nhan_hong: ghi_danh_gia (kể cả có job_video_id) không đụng tới."""
    conn = san.mo()
    try:
        log_id = conn.execute("SELECT video_log_id FROM tl_job_video WHERE id=?", (san.vids[0],)).fetchone()[0]
        nhat_ky.ghi_danh_gia(conn, log_id, A, "hong", "sot_watermark", job_video_id=san.vids[0])
    finally:
        conn.close()
    assert _v(san)["hong_lan"] == 0


@pytest.mark.parametrize("v", ["", "tat", "lạ"])
def test_co_tat(monkeypatch, v):
    monkeypatch.setenv(hong_lam_lai.TEN_CO, v)
    assert hong_lam_lai.dang_bat() is False
