"""Khoanh ⇒ máy chạy lại — lớp dữ liệu (plan 261202-1120-khoanh-chay-lai §2, §3.1, §3.4, §3.5, §3.6, §3.7; AC-3 phần P2).

Cờ đọc lúc gọi; nhóm ca theo `logo_so`; ánh xạ trạng thái; `ghi_ca` chống trùng theo số logo (xxv); migration cột; quét boot
`quet_khoi_dong_lam_lai` (xiii); giữ file 180 ngày qua nhánh `OR` ở 3 hàm (xx); chặn tự áp / áp tay khi đang làm lại (vii, viii, ix).
"""
from __future__ import annotations

import logging
import sqlite3
import time

import pytest

from test_thay_logo_ap_vao_bo import A, San, _chu

from tiktok_music_downloader.thay_logo import ap_vao_bo, hang_doi, khoanh, lam_lai, nhat_ky, tai_len_phien, tu_ap_vao_bo

CO = lam_lai.TEN_CO


@pytest.fixture
def bat(monkeypatch):
    monkeypatch.setenv(CO, "bat")


@pytest.fixture
def tat(monkeypatch):
    monkeypatch.delenv(CO, raising=False)


# ---------------------------------------------------------------- cờ (§3.1)
@pytest.mark.parametrize("gia_tri, mong", [(None, False), ("", False), ("tat", False), ("bat", True), (" BAT ", True),
                                           ("1", False), ("on", False)])
def test_co_chi_bat_moi_bat_doc_luc_goi(monkeypatch, caplog, gia_tri, mong):
    if gia_tri is None:
        monkeypatch.delenv(CO, raising=False)
    else:
        monkeypatch.setenv(CO, gia_tri)
    with caplog.at_level(logging.WARNING):
        assert lam_lai.khoanh_chay_lai_bat() is mong
    assert bool([r for r in caplog.records if CO in r.getMessage()]) is (gia_tri in ("1", "on"))  # giá trị lạ ⇒ cảnh báo + tắt


# ---------------------------------------------------------------- nhóm ca theo logo + câu 409 (§3.3, O3)
def _ca(logo, khung):
    return {"logo_so": logo, "khung": khung}


def test_nhom_theo_logo_moi_logo_rieng_du_hai_khung_cach_mot_giay():
    nhom = lam_lai.nhom_theo_logo([_ca(0, 10), _ca(0, 40), _ca(1, 100), _ca(1, 120), _ca(2, 7)], 30.0)
    assert nhom == {0: {"so_ca": 2, "du_2_khung": True}, 1: {"so_ca": 2, "du_2_khung": False}, 2: {"so_ca": 1, "du_2_khung": False}}
    assert lam_lai.ly_do_chua_du(nhom) == "logo 2: khoanh thêm 1 khung khác; logo 3: khoanh thêm 1 khung khác"
    assert lam_lai.ly_do_chua_du({}) and lam_lai.ly_do_chua_du({0: {"so_ca": 2, "du_2_khung": True}}) is None
    assert lam_lai.nhom_theo_logo([_ca(0, 0), _ca(0, 29)], 30.0)[0]["du_2_khung"] is False  # 29 khung < 1 s ở 30 fps
    assert lam_lai.nhom_theo_logo([_ca(0, 0), _ca(0, 30)], None)[0]["du_2_khung"] is True   # thiếu fps ⇒ 30
    assert lam_lai.ca_theo_logo_json(nhom)["1"] == {"so_ca": 2, "du_2_khung": False}


def _hang(**k):
    r = {"trang_thai": "cho_nguoi", "lam_lai_luc": None, "lam_lai_dang_luc": None, "lam_lai_xong_luc": None, "lam_lai_ly_do": None}
    r.update(k)
    return r


def test_anh_xa_trang_thai_lam_lai():
    assert lam_lai.trang_thai(_hang()) is None
    assert lam_lai.trang_thai(_hang(lam_lai_luc=1)) == {"trang_thai": "cho", "ly_do": None}
    assert lam_lai.trang_thai(_hang(lam_lai_luc=1, lam_lai_dang_luc=2)) == {"trang_thai": "dang", "ly_do": None}
    assert lam_lai.trang_thai(_hang(trang_thai="xong", lam_lai_luc=1, lam_lai_xong_luc=3)) == {"trang_thai": "xong", "ly_do": None}
    assert lam_lai.trang_thai(_hang(lam_lai_luc=1, lam_lai_xong_luc=3, lam_lai_ly_do="mat_goc")) == {"trang_thai": "truot",
                                                                                                    "ly_do": "mat_goc"}
    assert lam_lai.dang_giu(_hang(lam_lai_luc=1)) and not lam_lai.dang_giu(_hang(lam_lai_luc=1, lam_lai_xong_luc=3))


# ---------------------------------------------------------------- migration + ghi_ca (§2, xxv)
def test_ghi_ca_chong_trung_theo_ca_so_logo(tmp_path):
    """(xxv) cùng khung, cùng ô, KHÁC số logo ⇒ hai ca; cùng số logo ⇒ một ca."""
    conn = nhat_ky.mo(tmp_path / "l.db")
    v = nhat_ky.bat_dau_video(conn, nguon_video="x")
    kw = dict(video_log_id=v, job_video_id=1, member="a", khung=5, vung=(1, 1, 9, 9), mau_loi="may_khong_thay", chan_cu=None,
              box_may=None)
    a, b = khoanh.ghi_ca(conn, **kw), khoanh.ghi_ca(conn, **kw, logo_so=1)
    assert a != b and khoanh.ghi_ca(conn, **kw, logo_so=1) == b and khoanh.ghi_ca(conn, **kw) == a
    assert [tuple(r) for r in conn.execute("SELECT id, logo_so FROM tl_ca_khoanh ORDER BY id")] == [(a, 0), (b, 1)]


def test_migration_them_logo_so_va_cot_lam_lai_vao_bang_cu(tmp_path):
    db = tmp_path / "cu.db"
    with sqlite3.connect(db) as c:  # bảng `tl_ca_khoanh` / `tl_job_video` dạng trước khi có tính năng, đã có dữ liệu
        c.execute("CREATE TABLE tl_video (id INTEGER PRIMARY KEY, job_id INTEGER, nguon_video TEXT NOT NULL, phien_ban TEXT NOT NULL, "
                  "bat_dau REAL NOT NULL)")
        c.execute("CREATE TABLE tl_ca_khoanh (id INTEGER PRIMARY KEY, video_log_id INTEGER NOT NULL, job_video_id INTEGER NOT NULL, "
                  "member TEXT NOT NULL, khung INTEGER NOT NULL, x INTEGER, y INTEGER, w INTEGER, h INTEGER, mau_loi TEXT NOT NULL, "
                  "chan_cu TEXT, box_may TEXT, phien_ban TEXT NOT NULL, luc REAL NOT NULL, trang_thai TEXT NOT NULL DEFAULT 'cho')")
        c.execute("INSERT INTO tl_ca_khoanh (video_log_id, job_video_id, member, khung, mau_loi, phien_ban, luc) "
                  "VALUES (1, 1, 'a', 5, 'may_khong_thay', 'p', 0)")
    conn = nhat_ky.mo(db)
    hang_doi.khoi_tao(conn)
    hang_doi.tao_job(conn, "a", [{"kieu": "drive", "file_id": "F"}])
    assert conn.execute("SELECT logo_so FROM tl_ca_khoanh").fetchone()[0] == 0
    r = conn.execute("SELECT * FROM tl_job_video").fetchone()
    assert {k: r[k] for k in lam_lai.COT} == {"lam_lai_luc": None, "lam_lai_dang_luc": None, "lam_lai_xong_luc": None,
                                              "lam_lai_ly_do": None, "lam_lai_so_lan_thu": 0}
    nhat_ky._them_cot_con_thieu(conn)  # chạy lại (tiến trình khác đã thêm) ⇒ không lỗi
    hang_doi.khoi_tao(conn)


# ---------------------------------------------------------------- quét boot (§3.5, ĐK-4, xiii)
def _hd(tmp_path):
    conn = nhat_ky.mo(tmp_path / "l.db")
    hang_doi.khoi_tao(conn)
    j = hang_doi.tao_job(conn, "a@x", [{"kieu": "drive", "file_id": f"F{i}"} for i in range(3)])
    return conn, [r[0] for r in conn.execute("SELECT id FROM tl_job_video WHERE job_id=? ORDER BY id", (j,))]


def _jv(conn, vid):
    return dict(conn.execute("SELECT * FROM tl_job_video WHERE id=?", (vid,)).fetchone())


def test_quet_khoi_dong_lam_lai_dem_lan_thu_va_het_luot(tmp_path):
    conn, (dang, cho, xong) = _hd(tmp_path)
    for v in (dang, cho, xong):
        hang_doi.dat(conn, v, "cho_nguoi", so_lan_thu=1)
    conn.execute("UPDATE tl_job_video SET lam_lai_luc=1, lam_lai_dang_luc=2 WHERE id=?", (dang,))
    conn.execute("UPDATE tl_job_video SET lam_lai_luc=1 WHERE id=?", (cho,))
    conn.execute("UPDATE tl_job_video SET lam_lai_luc=1, lam_lai_dang_luc=2, lam_lai_xong_luc=3 WHERE id=?", (xong,))
    conn.commit()
    truoc = {v: _jv(conn, v) for v in (dang, cho, xong)}
    assert hang_doi.quet_khoi_dong_lam_lai(conn) == {"cho_lai": 1, "het_luot": 0}
    r = _jv(conn, dang)
    assert (r["lam_lai_dang_luc"], r["lam_lai_so_lan_thu"], r["lam_lai_xong_luc"]) == (None, 1, None)
    assert (r["so_lan_thu"], r["trang_thai"], r["cap_nhat_luc"]) == (1, "cho_nguoi", truoc[dang]["cap_nhat_luc"])  # ĐK-4
    assert _jv(conn, cho) == truoc[cho] and _jv(conn, xong) == truoc[xong]
    for _ in range(2):  # chết giữa chừng thêm 2 lần ⇒ chạm SO_LAN_THU_TOI_DA = 3 ⇒ trượt
        conn.execute("UPDATE tl_job_video SET lam_lai_dang_luc=5 WHERE id=?", (dang,))
        conn.commit()
        hang_doi.quet_khoi_dong_lam_lai(conn)
    r = _jv(conn, dang)
    assert (r["lam_lai_so_lan_thu"], r["lam_lai_dang_luc"], r["lam_lai_ly_do"], r["so_lan_thu"]) == (3, None, "qua_so_lan_thu", 1)
    assert r["lam_lai_xong_luc"] is not None and lam_lai.trang_thai(r)["trang_thai"] == "truot"


def test_quet_khoi_dong_cu_khong_doi_dict_va_khong_dung_lam_lai(tmp_path):
    conn, (v, *_) = _hd(tmp_path)
    hang_doi.dat(conn, v, "dang_chay")
    conn.execute("UPDATE tl_job_video SET lam_lai_luc=1, lam_lai_dang_luc=2 WHERE id=?", (v,))
    conn.commit()
    assert hang_doi.quet_khoi_dong(conn) == {"lam_lai": 1, "het_luot": 0}
    r = _jv(conn, v)
    assert (r["lam_lai_dang_luc"], r["lam_lai_so_lan_thu"]) == (2, 0)


# ---------------------------------------------------------------- giữ file 180 ngày qua lượt làm lại (§3.6, xx)
def _lam_lai_thanh_cong(conn, bay, tuoi_ngay):
    """Lượt có ca trên kết quả CŨ, máy làm lại xong ⇒ `video_log_id` của lượt = kết quả MỚI (không có ca trực tiếp)."""
    j = hang_doi.tao_job(conn, "a@x", [{"kieu": "may", "file_id": "M" * 20, "token": "t", "ten": "a.mp4"}])
    jv = conn.execute("SELECT id FROM tl_job_video WHERE job_id=?", (j,)).fetchone()[0]
    cu, moi = (nhat_ky.bat_dau_video(conn, nguon_video="x") for _ in range(2))
    khoanh.ghi_ca(conn, video_log_id=cu, job_video_id=jv, member="a@x", khung=5, vung=(1, 1, 9, 9), mau_loi="may_khong_thay",
                  chan_cu=None, box_may=None)
    conn.execute("UPDATE tl_ca_khoanh SET trang_thai='da_sua'")
    lui = bay - tuoi_ngay * 86400
    conn.execute("UPDATE tl_video SET bat_dau=?, ket_thuc=?, duong_dan_track='t' WHERE id=?", (lui, lui, moi))
    conn.commit()
    hang_doi.dat(conn, jv, "xong", video_log_id=moi)
    conn.execute("UPDATE tl_job_video SET cap_nhat_luc=? WHERE id=?", (lui, jv))
    conn.commit()
    return jv, cu, moi


def test_don_video_sua_giu_ban_lam_lai_cua_luot_co_khoanh(tmp_path):
    conn = nhat_ky.mo(tmp_path / "l.db")
    hang_doi.khoi_tao(conn)
    bay = time.time()
    _, _, moi = _lam_lai_thanh_cong(conn, bay, 8)  # 8 ngày > 7 (không khoanh) nhưng lượt có khoanh ⇒ 180
    nhat_ky.ghi_danh_gia(conn, moi, "a@x", "dat")   # Đạt + "không ca" cũng là lý do xoá sớm ⇒ phải giữ
    d = tmp_path / khoanh.THU_MUC_VIDEO / str(moi)
    d.mkdir(parents=True)
    (d / "goc.mp4").write_bytes(b"x")
    assert khoanh.don_video_sua(conn, tmp_path, bay_gio=bay, dia_trong_gb=lambda: 999)["xoa"] == 0 and d.exists()


def test_don_dep_giu_track_ban_lam_lai_cua_luot_co_khoanh(tmp_path):
    conn = nhat_ky.mo(tmp_path / "l.db")
    hang_doi.khoi_tao(conn)
    bay = time.time()
    _, _, moi = _lam_lai_thanh_cong(conn, bay, 90)  # 90 ngày > 60
    (tmp_path / "thay_logo" / str(moi)).mkdir(parents=True)
    assert nhat_ky.don_dep(conn, tmp_path / "thay_logo", bay_gio=bay)["xoa"] == 0


def test_don_dep_khong_co_hang_doi_van_chay(tmp_path):
    """Nhánh `OR` chỉ khi có bảng `tl_job_video` — nhật ký dùng riêng (không hàng đợi) vẫn dọn như cũ."""
    conn = nhat_ky.mo(tmp_path / "l.db")
    v = nhat_ky.bat_dau_video(conn, nguon_video="x")
    conn.execute("UPDATE tl_video SET bat_dau=?, duong_dan_track='t' WHERE id=?", (time.time() - 90 * 86400, v))
    conn.commit()
    (tmp_path / "thay_logo" / str(v)).mkdir(parents=True)
    assert nhat_ky.sql_ca_qua_luot(conn, "v.id") == ""
    assert nhat_ky.don_dep(conn, tmp_path / "thay_logo")["xoa"] == 1


def test_file_tai_tu_may_giu_180_ngay_khi_ca_nam_o_ket_qua_cu(tmp_path):
    conn = nhat_ky.mo(tmp_path / "l.db")
    hang_doi.khoi_tao(conn)
    bay = time.time()
    _lam_lai_thanh_cong(conn, bay, 90)
    assert not tai_len_phien._het_han_giu(conn, "M" * 20, bay)


# ---------------------------------------------------------------- tự áp / áp tay khi đang làm lại (§3.4; vii, viii, ix)
def _dang_lam_lai(san, xong_luc=None):
    """Video 2 của lượt `vao_bo`: máy không chắc, người đã bấm Làm lại (chưa xong / vừa trượt lúc `xong_luc`)."""
    conn = san.mo()
    try:
        hang_doi.dat(conn, san.vids[1], "cho_nguoi")
        conn.execute("UPDATE tl_job_video SET lam_lai_luc=?, lam_lai_xong_luc=?, cap_nhat_luc=cap_nhat_luc-3600 WHERE id=?",
                     (time.time() - 3600, xong_luc, san.vids[1]))
        conn.execute("UPDATE tl_job_video SET cap_nhat_luc=cap_nhat_luc-3600 WHERE id=?", (san.vids[0],))
        conn.execute("UPDATE tl_danh_gia SET luc = luc - 3600")
        tu_ap_vao_bo.khoi_tao(conn)
        conn.execute("UPDATE tl_tu_ap_moc SET gia_tri=0 WHERE khoa='bat_dau'")
        conn.commit()
    finally:
        conn.close()


def _den_han(san):
    conn = san.mo()
    try:
        return tu_ap_vao_bo.luot_den_han(conn, time.time())
    finally:
        conn.close()


def test_tu_ap_khong_ap_luot_co_video_dang_lam_lai(tmp_path, bat):
    """(vii) cờ bật: video `cho_nguoi` đang chờ làm lại ⇒ lượt chưa được tự áp."""
    san = San(tmp_path)
    _dang_lam_lai(san)
    assert _den_han(san) == []


def test_tu_ap_moc_cho_tinh_tu_luc_lam_lai_ket_thuc(tmp_path, bat):
    san = San(tmp_path)
    _dang_lam_lai(san, xong_luc=time.time() - 60)  # vừa trượt 1 phút trước ⇒ còn trong cửa sổ 5 phút
    assert _den_han(san) == []
    conn = san.mo()
    try:
        conn.execute("UPDATE tl_job_video SET lam_lai_xong_luc=? WHERE id=?", (time.time() - tu_ap_vao_bo.CHO_GIAY - 5, san.vids[1]))
        conn.commit()
    finally:
        conn.close()
    assert _den_han(san) == [(san.job, A)]


def test_co_tat_dong_lam_lai_treo_khong_chan_tu_ap(tmp_path, tat):
    """(viii) cờ tắt (rollback) + DB còn dòng `lam_lai_*` treo ⇒ tự áp y như cũ; SQL đúng nguyên câu cũ."""
    san = San(tmp_path)
    _dang_lam_lai(san)
    assert _den_han(san) == [(san.job, A)]
    assert tu_ap_vao_bo._ve_lam_lai() == {"moc_lam_lai": "", "chan_lam_lai": ""}


def _ap(san):
    conn = san.mo()
    try:
        return ap_vao_bo.dat_lich_ap(conn, san.job, A, _chu)
    finally:
        conn.close()


def test_dat_lich_ap_409_tam_khi_dang_lam_lai(tmp_path, bat):
    """(ix) áp tay / tự áp gặp lượt có video đang làm lại ⇒ 409 tạm (tự hết), không lấy khoá, không ghi chiều."""
    san = San(tmp_path)
    _dang_lam_lai(san)
    with pytest.raises(ap_vao_bo.LoiAp) as e:
        _ap(san)
    assert (e.value.ma, e.value.tam) == (409, True) and san.hang() == []
    conn = san.mo()
    try:
        assert conn.execute("SELECT count(*) FROM tl_ap_bo_khoa").fetchone()[0] == 0
    finally:
        conn.close()


def test_dat_lich_ap_co_tat_khong_chan(tmp_path, tat):
    """(viii) cờ tắt + dòng treo ⇒ áp tay chạy như cũ."""
    san = San(tmp_path)
    _dang_lam_lai(san)
    assert _ap(san)["so_video"] == 1
