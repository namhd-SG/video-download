"""Khoanh ⇒ máy chạy lại — route (plan 261202-1120-khoanh-chay-lai §3.1, §3.3, §3.7; ĐK-2/ĐK-3; AC-2; AC-3 phần P2).

`POST /lam-lai` đúng thứ tự cổng; 409 theo TỪNG số logo (xxiv); khoá áp vào bộ không 500 / bắt khoá quét (xi); bấm lại sau trượt reset
(xiv); `/bo-qua` + `/khoanh` 409 khi đang làm lại (x); `/dai ca_theo_logo` khớp hệt cổng 409 (ĐK-3); `/videos` không rò cột thô (xxi);
cờ tắt ⇒ y như cũ kể cả còn dòng treo (AC-2).
"""
from __future__ import annotations

import gzip
import json
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")
pytest.importorskip("cv2")  # `nhom_theo_logo` dùng `mien_tay.khung_toi_thieu` của lõi
from fastapi import FastAPI, Request  # noqa: E402
from test_thay_logo_relay import _Client  # noqa: E402
from thay_logo_may_chu import MayChu  # noqa: E402

from tiktok_music_downloader.thay_logo import ap_vao_bo, hang_doi, khoanh, lam_lai, nhat_ky  # noqa: E402
from web import thay_logo_routes  # noqa: E402

CO = lam_lai.TEN_CO
FOLDER = "FOLDERBO1" + "f" * 12


class _W:
    ly_do_khong_nhan = None


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    db = tmp_path / "tl.db"
    monkeypatch.setenv(CO, "bat")
    monkeypatch.delenv(ap_vao_bo.ENV_BAT, raising=False)

    def require_user(request: Request) -> str:
        return request.headers["x-user"]
    app = FastAPI()
    worker = {"w": _W()}
    thay_logo_routes.dang_ky_route_member(app, lambda: db, require_user, lambda e: e == "sep@x", lambda: worker["w"],
                                          lambda email, ids: set())
    mc = MayChu(app)
    c = _Client(mc)
    c.worker, c.db = worker, db
    yield c
    mc.dung()


def _h(u="a@x"):
    return {"x-user": u}


def _video(db, tmp_path, trang_thai="cho_nguoi", nguon=None, fps=30.0):
    """Lượt 1 video `trang_thai`, kết quả máy có vết rỗng (khung 64×96, 200 khung)."""
    conn = nhat_ky.mo(db)
    hang_doi.khoi_tao(conn)
    j = hang_doi.tao_job(conn, "a@x", [nguon or {"kieu": "drive", "file_id": "F" * 20}])
    vid = conn.execute("SELECT id FROM tl_job_video WHERE job_id=?", (j,)).fetchone()[0]
    log_id = nhat_ky.bat_dau_video(conn, nguon_video="x")
    tp = tmp_path / f"track-{log_id}.json.gz"
    with gzip.open(tp, "wt") as f:
        json.dump([], f)
    conn.execute("UPDATE tl_video SET kho='64x96', fps=?, so_khung=200, duong_dan_track=? WHERE id=?", (fps, str(tp), log_id))
    conn.commit()
    hang_doi.dat(conn, vid, trang_thai, video_log_id=log_id)
    conn.close()
    return vid, log_id


def _ca(db, vid, log_id, khung, logo=0, mau="may_khong_thay", x=10):
    conn = nhat_ky.mo(db)
    try:
        return khoanh.ghi_ca(conn, video_log_id=log_id, job_video_id=vid, member="a@x", khung=khung, vung=(x, 10, 20, 20), mau_loi=mau,
                             chan_cu=None, box_may=None, logo_so=logo)
    finally:
        conn.close()


def _sql(db, sql, *tham):
    conn = nhat_ky.mo(db)
    hang_doi.khoi_tao(conn)
    try:
        r = conn.execute(sql, tham)
        out = r.fetchall()
        conn.commit()
        return out
    finally:
        conn.close()


def _jv(db, vid):
    return dict(_sql(db, "SELECT * FROM tl_job_video WHERE id=?", vid)[0])


def _lam_lai(c, vid, u="a@x"):
    return c.post(f"/api/thay-logo/videos/{vid}/lam-lai", headers=_h(u))


# ---------------------------------------------------------------- thứ tự cổng (ĐK-3)
def test_co_tat_404_truoc_moi_thu(ctx, monkeypatch, tmp_path):
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    monkeypatch.setenv(CO, "tat")
    assert _lam_lai(ctx, vid).status_code == 404
    assert _lam_lai(ctx, 99999).status_code == 404
    assert _jv(ctx.db, vid)["lam_lai_luc"] is None


def test_quyen_truoc_worker_roi_worker(ctx, tmp_path):
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    ctx.worker["w"] = None  # tính năng tắt: người lạ vẫn chỉ thấy 403/404, không 409
    assert _lam_lai(ctx, vid, "b@x").status_code == 403
    assert _lam_lai(ctx, 99999).status_code == 404
    assert _lam_lai(ctx, vid).status_code == 409
    w = _W()
    w.ly_do_khong_nhan = "cấm"
    ctx.worker["w"] = w
    assert _lam_lai(ctx, vid).status_code == 409
    assert _jv(ctx.db, vid)["lam_lai_luc"] is None


def test_chi_video_may_khong_chac_chua_bo_qua(ctx, tmp_path):
    vid, log_id = _video(ctx.db, tmp_path, trang_thai="xong")
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    assert _lam_lai(ctx, vid).status_code == 409
    vid2, log2 = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid2, log2, 10), _ca(ctx.db, vid2, log2, 50)
    _sql(ctx.db, "UPDATE tl_job_video SET bo_qua_luc=1 WHERE id=?", vid2)
    assert _lam_lai(ctx, vid2).status_code == 409


def test_du_khung_202_roi_bam_lai_khong_tao_luot_moi(ctx, tmp_path):
    vid, log_id = _video(ctx.db, tmp_path)
    assert _lam_lai(ctx, vid).status_code == 409  # chưa khoanh gì
    _ca(ctx.db, vid, log_id, 10)
    r = _lam_lai(ctx, vid)
    assert r.status_code == 409 and r.json() == {"detail": "logo 1: khoanh thêm 1 khung khác"}
    _ca(ctx.db, vid, log_id, 30)  # 20 khung < 1 s
    assert _lam_lai(ctx, vid).status_code == 409
    _ca(ctx.db, vid, log_id, 45)
    r = _lam_lai(ctx, vid)
    assert r.status_code == 202 and r.json() == {"lam_lai": {"trang_thai": "cho", "ly_do": None}}
    luc = _jv(ctx.db, vid)["lam_lai_luc"]
    assert luc is not None
    r2 = _lam_lai(ctx, vid)
    assert r2.status_code == 202 and r2.json()["lam_lai"]["trang_thai"] == "cho" and _jv(ctx.db, vid)["lam_lai_luc"] == luc
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_dang_luc=? WHERE id=?", time.time(), vid)
    assert _lam_lai(ctx, vid).json() == {"lam_lai": {"trang_thai": "dang", "ly_do": None}}


def test_ca_khong_tinh_che_nham_da_sua_hay_ket_qua_khac(ctx, tmp_path):
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10)
    _ca(ctx.db, vid, log_id, 50, mau="che_nham")
    da_sua = _ca(ctx.db, vid, log_id, 90, x=30)
    _sql(ctx.db, "UPDATE tl_ca_khoanh SET trang_thai='da_sua' WHERE id=?", da_sua)
    _, log_khac = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_khac, 80)  # ca của kết quả khác (lượt cũ) không tính
    assert _lam_lai(ctx, vid).status_code == 409
    assert ctx.get(f"/api/thay-logo/videos/{vid}/dai", headers=_h()).json()["ca_theo_logo"] == {"0": {"so_ca": 1, "du_2_khung": False}}


def test_bam_lai_sau_truot_reset_luot(ctx, tmp_path):
    """(xiv) lượt trước trượt (có xong_luc, ly_do, đã thử 2 lần) ⇒ bấm lại là lượt MỚI sạch."""
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_luc=1, lam_lai_xong_luc=2, lam_lai_ly_do='bi_chan_tai_khung_khoanh', "
                 "lam_lai_so_lan_thu=2 WHERE id=?", vid)
    r = _lam_lai(ctx, vid)
    assert r.status_code == 202 and r.json()["lam_lai"]["trang_thai"] == "cho"
    j = _jv(ctx.db, vid)
    assert j["lam_lai_luc"] > 2 and (j["lam_lai_dang_luc"], j["lam_lai_xong_luc"], j["lam_lai_ly_do"], j["lam_lai_so_lan_thu"]) == \
        (None, None, None, 0)


def test_409_theo_tung_so_logo(ctx, tmp_path):
    """(xxiv) 1 ca logo 0 @k10 + 1 ca logo 1 @k100: toàn video có 2 ca cách ≥1 s nhưng MỖI logo chỉ 1 ⇒ 409; đủ cả hai ⇒ 202."""
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10, logo=0), _ca(ctx.db, vid, log_id, 100, logo=1)
    r = _lam_lai(ctx, vid)
    assert r.status_code == 409 and r.json()["detail"] == "logo 1: khoanh thêm 1 khung khác; logo 2: khoanh thêm 1 khung khác"
    _ca(ctx.db, vid, log_id, 50, logo=0)
    assert _lam_lai(ctx, vid).json()["detail"] == "logo 2: khoanh thêm 1 khung khác"
    _ca(ctx.db, vid, log_id, 140, logo=1)
    assert _lam_lai(ctx, vid).status_code == 202


# ---------------------------------------------------------------- khoá áp vào bộ (xi)
def test_co_ap_tat_khong_dung_bang_ap_bo(ctx, tmp_path):
    """(xi-a) `TL_AP_VAO_BO` tắt trên DB mới: không đọc/tạo `tl_ap_bo*` ⇒ 202 (không 500)."""
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    assert _lam_lai(ctx, vid).status_code == 202
    assert not _sql(ctx.db, "SELECT name FROM sqlite_master WHERE name LIKE 'tl_ap_bo%'")


def test_co_ap_bat_db_moi_khoi_tao_truoc_giao_dich(ctx, tmp_path, monkeypatch):
    """(xi-b, ĐK-3) `TL_AP_VAO_BO=1` trên DB chưa có bảng áp: 403/404 không chạy DDL; hợp lệ ⇒ tự `khoi_tao` TRƯỚC BEGIN IMMEDIATE ⇒ 202."""
    monkeypatch.setenv(ap_vao_bo.ENV_BAT, "1")
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    assert _lam_lai(ctx, vid, "b@x").status_code == 403
    assert _lam_lai(ctx, 99999).status_code == 404
    assert not _sql(ctx.db, "SELECT name FROM sqlite_master WHERE name LIKE 'tl_ap_bo%'")  # 403/404 không chạy DDL
    trong_gd: list[bool] = []
    goc = ap_vao_bo.khoi_tao

    def boc(conn):
        trong_gd.append(conn.in_transaction)
        goc(conn)
    monkeypatch.setattr(ap_vao_bo, "khoi_tao", boc)
    assert _lam_lai(ctx, vid).status_code == 202
    assert trong_gd == [False]  # gọi TRƯỚC BEGIN IMMEDIATE


def test_nguon_khong_phai_vao_bo_chi_loc_khoa_theo_job_id(ctx, tmp_path, monkeypatch):
    """ĐK-3: nguồn `drive` (không phải `vao_bo`) ⇒ khoá `KHOA_QUET=0` trên folder không chặn; khoá cùng `job_id` mới 409."""
    monkeypatch.setenv(ap_vao_bo.ENV_BAT, "1")
    vid, log_id = _video(ctx.db, tmp_path)  # nguồn mặc định: drive
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    conn = nhat_ky.mo(ctx.db)
    ap_vao_bo.khoi_tao(conn)
    conn.close()
    _sql(ctx.db, "INSERT INTO tl_ap_bo_khoa (folder_id, job_id, luc) VALUES (?, ?, ?)", FOLDER, ap_vao_bo.KHOA_QUET, time.time())
    assert _lam_lai(ctx, vid).status_code == 202
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_luc=NULL WHERE id=?", vid)
    _sql(ctx.db, "UPDATE tl_ap_bo_khoa SET job_id=?", _jv(ctx.db, vid)["job_id"])
    assert _lam_lai(ctx, vid).status_code == 409


def _vao_bo(ctx, tmp_path):
    vid, log_id = _video(ctx.db, tmp_path, nguon={"kieu": "vao_bo", "file_id": "B" * 20, "folder_id": FOLDER, "video_id": "V1"})
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    conn = nhat_ky.mo(ctx.db)
    ap_vao_bo.khoi_tao(conn)
    conn.close()
    return vid


def test_khoa_quet_cung_bo_chan_409(ctx, tmp_path, monkeypatch):
    """(xi-c) khoá quét khởi động (`job_id=KHOA_QUET=0`, chỉ mang folder) trên bộ của lượt ⇒ 409; bộ khác ⇒ 202."""
    monkeypatch.setenv(ap_vao_bo.ENV_BAT, "1")
    vid = _vao_bo(ctx, tmp_path)
    _sql(ctx.db, "INSERT INTO tl_ap_bo_khoa (folder_id, job_id, luc) VALUES (?, ?, ?)", FOLDER, ap_vao_bo.KHOA_QUET, time.time())
    assert _lam_lai(ctx, vid).status_code == 409
    _sql(ctx.db, "UPDATE tl_ap_bo_khoa SET folder_id='KHAC'")
    assert _lam_lai(ctx, vid).status_code == 202


def test_khoa_theo_job_chan_409(ctx, tmp_path, monkeypatch):
    monkeypatch.setenv(ap_vao_bo.ENV_BAT, "1")
    vid = _vao_bo(ctx, tmp_path)
    job = _jv(ctx.db, vid)["job_id"]
    _sql(ctx.db, "INSERT INTO tl_ap_bo_khoa (folder_id, job_id, luc) VALUES ('KHAC', ?, ?)", job, time.time())
    assert _lam_lai(ctx, vid).status_code == 409


# ---------------------------------------------------------------- /bo-qua, /khoanh khi đang làm lại (x)
_KHOANH = {"khung": 20, "vung": {"x": 0.1, "y": 0.1, "w": 0.3, "h": 0.2}}


def test_bo_qua_va_khoanh_409_khi_dang_lam_lai(ctx, tmp_path):
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10), _ca(ctx.db, vid, log_id, 50)
    assert _lam_lai(ctx, vid).status_code == 202
    assert ctx.post(f"/api/thay-logo/videos/{vid}/bo-qua", headers=_h()).status_code == 409
    assert ctx.post(f"/api/thay-logo/videos/{vid}/khoanh", headers=_h(), json=_KHOANH).status_code == 409
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_dang_luc=1 WHERE id=?", vid)  # đang làm cũng vậy
    assert ctx.post(f"/api/thay-logo/videos/{vid}/khoanh", headers=_h(), json=_KHOANH).status_code == 409
    assert len(_sql(ctx.db, "SELECT id FROM tl_ca_khoanh")) == 2 and _jv(ctx.db, vid)["bo_qua_luc"] is None
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_xong_luc=2, lam_lai_ly_do='may_chua_lam_duoc' WHERE id=?", vid)  # trượt
    r = ctx.post(f"/api/thay-logo/videos/{vid}/khoanh", headers=_h(), json={**_KHOANH, "logo_so": 3})
    assert r.status_code == 201 and _sql(ctx.db, "SELECT logo_so FROM tl_ca_khoanh WHERE id=?", r.json()["id"])[0][0] == 3
    assert ctx.post(f"/api/thay-logo/videos/{vid}/bo-qua", headers=_h()).status_code == 204


def test_khoanh_logo_so_ngoai_mien_422(ctx, tmp_path):
    vid, _ = _video(ctx.db, tmp_path)
    for so in (-1, 101):
        assert ctx.post(f"/api/thay-logo/videos/{vid}/khoanh", headers=_h(), json={**_KHOANH, "logo_so": so}).status_code == 422


def test_khoanh_trung_trong_giao_dich_khong_giu_khoa(ctx, tmp_path):
    """ĐK-2: `ghi_ca` trả sớm khi trùng (không commit) ⇒ route nhả khoá; ghi ngay sau đó không chờ."""
    vid, _ = _video(ctx.db, tmp_path)
    a = ctx.post(f"/api/thay-logo/videos/{vid}/khoanh", headers=_h(), json=_KHOANH).json()["id"]
    assert ctx.post(f"/api/thay-logo/videos/{vid}/khoanh", headers=_h(), json=_KHOANH).json()["id"] == a
    import sqlite3
    c = sqlite3.connect(ctx.db, timeout=0.2)
    try:
        c.execute("BEGIN IMMEDIATE")
        c.rollback()
    finally:
        c.close()


# ---------------------------------------------------------------- /dai khớp hệt cổng 409 (ĐK-3)
@pytest.mark.parametrize("cac_ca, fps", [
    ([], 30.0), ([(10, 0)], 30.0), ([(10, 0), (25, 0)], 30.0), ([(10, 0), (40, 0)], 30.0),
    ([(10, 0), (40, 0), (100, 1)], 30.0), ([(10, 0), (40, 0), (100, 1), (160, 1)], 30.0),
    ([(10, 0), (39, 0), (41, 0)], 30.0), ([(10, 0), (50, 0)], 60.0), ([(10, 0), (75, 0)], 60.0),
])
def test_dai_ca_theo_logo_khop_cong_409(ctx, tmp_path, cac_ca, fps):
    vid, log_id = _video(ctx.db, tmp_path, fps=fps)
    for i, (k, logo) in enumerate(cac_ca):
        _ca(ctx.db, vid, log_id, k, logo=logo, x=10 + i)
    dai = ctx.get(f"/api/thay-logo/videos/{vid}/dai", headers=_h()).json()
    du = bool(dai["ca_theo_logo"]) and all(v["du_2_khung"] for v in dai["ca_theo_logo"].values())
    assert sorted(dai["ca_theo_logo"]) == sorted({str(logo) for _, logo in cac_ca})
    assert dai["lam_lai"] is None
    assert _lam_lai(ctx, vid).status_code == (202 if du else 409)
    assert ctx.get(f"/api/thay-logo/videos/{vid}/dai", headers=_h()).json()["lam_lai"] == (
        {"trang_thai": "cho", "ly_do": None} if du else None)


def test_dai_co_tat_khong_co_hai_khoa(ctx, tmp_path, monkeypatch):
    vid, log_id = _video(ctx.db, tmp_path)
    _ca(ctx.db, vid, log_id, 10)
    monkeypatch.setenv(CO, "tat")
    d = ctx.get(f"/api/thay-logo/videos/{vid}/dai", headers=_h()).json()
    assert "ca_theo_logo" not in d and "lam_lai" not in d and d["so_ca_cho"] == 1


# ---------------------------------------------------------------- /videos (§3.7, xxi) + cờ tắt y như cũ (AC-2)
def test_videos_khong_ro_cot_tho_ca_khi_co_bat(ctx, tmp_path, monkeypatch):
    vids = [_video(ctx.db, tmp_path)[0] for _ in range(5)]
    now = time.time()
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_luc=? WHERE id=?", now, vids[1])
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_luc=?, lam_lai_dang_luc=? WHERE id=?", now, now, vids[2])
    _sql(ctx.db, "UPDATE tl_job_video SET trang_thai='xong', lam_lai_luc=?, lam_lai_xong_luc=? WHERE id=?", now, now, vids[3])
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_luc=?, lam_lai_xong_luc=?, lam_lai_ly_do='mat_goc' WHERE id=?", now, now, vids[4])
    ds = {v["id"]: v for v in ctx.get("/api/thay-logo/videos", headers=_h()).json()["videos"]}
    assert all(not [k for k in v if k.startswith("lam_lai") and k != "lam_lai"] for v in ds.values())
    assert [ds[v]["lam_lai"] for v in vids] == [None, {"trang_thai": "cho", "ly_do": None}, {"trang_thai": "dang", "ly_do": None},
                                                {"trang_thai": "xong", "ly_do": None}, {"trang_thai": "truot", "ly_do": "mat_goc"}]
    monkeypatch.setenv(CO, "tat")
    ds = ctx.get("/api/thay-logo/videos", headers=_h()).json()["videos"]
    assert ds and all(not [k for k in v if k.startswith("lam_lai")] for v in ds)


def test_co_tat_dong_treo_bo_qua_va_khoanh_y_nhu_cu(ctx, tmp_path, monkeypatch):
    """AC-2: rollback cờ khi DB còn dòng `lam_lai_luc` treo ⇒ `/bo-qua`, `/khoanh` không kẹt; `/lam-lai` 404."""
    monkeypatch.setenv(CO, "tat")
    vid, _ = _video(ctx.db, tmp_path)
    _sql(ctx.db, "UPDATE tl_job_video SET lam_lai_luc=1 WHERE id=?", vid)
    r = ctx.post(f"/api/thay-logo/videos/{vid}/khoanh", headers=_h(), json={**_KHOANH, "logo_so": 2})
    assert r.status_code == 201 and _sql(ctx.db, "SELECT logo_so FROM tl_ca_khoanh")[0][0] == 0  # cờ tắt ⇒ số logo bỏ qua
    assert ctx.post(f"/api/thay-logo/videos/{vid}/bo-qua", headers=_h()).status_code == 204
    assert _lam_lai(ctx, vid).status_code == 404


def test_tinh_nang_them_khoa_khi_co_bat(monkeypatch, tmp_path):
    from web import app as app_mod
    from web import models
    models.init_db(tmp_path / "jobs.db")  # DB tạm (như tests/test_tai_anh_api.py) — không chạm DB của máy
    monkeypatch.setattr(app_mod, "DB_PATH", tmp_path / "jobs.db")
    monkeypatch.delenv(CO, raising=False)
    cu = app_mod.tinh_nang(nguoi_tao="a@x")
    assert "khoanh_chay_lai" not in cu
    monkeypatch.setenv(CO, "bat")
    moi = app_mod.tinh_nang(nguoi_tao="a@x")
    assert moi.pop("khoanh_chay_lai") is True and set(moi) == set(cu)
    monkeypatch.setenv(CO, "la")
    assert "khoanh_chay_lai" not in app_mod.tinh_nang(nguoi_tao="a@x")
