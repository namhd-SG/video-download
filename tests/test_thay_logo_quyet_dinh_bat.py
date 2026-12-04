"""P0 R2: chế độ `bat` — hàm thuần `quyet_dinh_bat` (thứ tự cổng, A4 chặn bằng code) + móc trong `xu_ly()` (cho_nguoi không render/chay_loi,
v2 tái dùng kết quả nhận). P0 CHƯA có render quỹ đạo ⇒ nhánh `render_qd` rơi v2 (trừ A4 ⇒ cho_nguoi)."""
import json

import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

from thay_logo_tong_hop import tao_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import nhat_ky, quy_dao, xu_ly_video  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import quyet_dinh as qdb  # noqa: E402
from tiktok_music_downloader.watermark import find_ffmpeg  # noqa: E402

FFMPEG = find_ffmpeg()
BAY, GOC, DAY = "icon_bay", "icon_goc", "nhan_day"


def _best(logo="ho1", qd="ho1"):
    return {"logo": logo, "quy_dao": qd}


A4 = _best("icon_A4", "elip_a4")
RONG = dict(con_lai_giay=300.0, giay_video=56.0)


def _q(tt, best, **kw):
    return qdb.quyet_dinh_bat(tt, best, **{**RONG, **kw})


# ---- cổng A4 (thứ tự 1: trước mọi cổng khác) ----
@pytest.mark.parametrize("da_thay", [(), (GOC,), (BAY,), (DAY,), (BAY, GOC), (BAY, DAY), (GOC, DAY)])
def test_a4_chua_du_logo_cho_nguoi(da_thay):
    r = _q("khop", A4, da_thay=da_thay, co_render_qd=True)
    assert (r.quyet_dinh, r.ly_do) == ("cho_nguoi", "a4_chua_du_logo")


def test_a4_nhan_theo_quy_dao_elip_a4_du_logo_khac_ten():
    assert _q("khop", _best("khac", "elip_a4")).quyet_dinh == "cho_nguoi"


def test_a4_mien_tay_van_kiem_cho_nguoi():  # ĐP Q1 chốt (b) 04/12: làm lại khoanh tay trên A4 vẫn kiểm, chưa đủ 3 vùng ⇒ cho_nguoi
    r = _q("khop", A4, mien_tay=True)
    assert (r.quyet_dinh, r.ly_do) == ("cho_nguoi", "a4_chua_du_logo")
    assert _q("ngoai_allowlist", A4, mien_tay=True, box_tay=True).quyet_dinh == "cho_nguoi"


def test_a4_cong_truoc_ngan_sach_va_cac_luat_khac():
    r = _q("khop", A4, con_lai_giay=0.0, vet_cu=True, box_tay=True)
    assert (r.quyet_dinh, r.ly_do) == ("cho_nguoi", "a4_chua_du_logo")


def test_a4_du_3_vung_van_khong_vao_bat_cho_phep_nen_khong_render_qd():
    assert "icon_A4" not in qdb.BAT_CHO_PHEP
    r = _q("khop", A4, da_thay=(BAY, GOC, DAY), co_render_qd=True)
    assert r.quyet_dinh == "cho_nguoi" and r.ly_do != "a4_chua_du_logo"  # không v2: v2 chỉ che icon bay


def test_a4_du_logo_qua_ngan_sach_cho_nguoi_khong_v2():
    assert _q("khop", A4, da_thay=(BAY, GOC, DAY), con_lai_giay=1.0, co_render_qd=True).quyet_dinh == "cho_nguoi"


def test_a4_ngoai_le_trong_nhanh_cho_nguoi():
    assert _q("khop", A4, da_thay=(BAY, GOC, DAY), ngoai_le=True, co_render_qd=True).quyet_dinh == "cho_nguoi"


def test_a4_khong_khop_z_thap_la_v2_khong_oan_cho_nguoi():  # R2b mục 3(a)
    for tt in ("khong_khop", "loi", "ngoai_pham_vi_kho", "ngoai_pham_vi_fps"):
        assert _q(tt, A4).quyet_dinh == "v2", tt
    assert _q("khong_khop", A4).ly_do == "khong_khop"


def test_a4_ngoai_allowlist_van_cho_nguoi():  # R2b mục 3(b): ai rút nhầm A4 khỏi allowlist cũng không lọt v2
    assert "icon_A4" in quy_dao.ALLOWLIST
    assert _q("ngoai_allowlist", A4).quyet_dinh == "cho_nguoi"


# ---- cổng 2/3 + rơi v2 (logo thường) ----
@pytest.mark.parametrize("tt", ["khong_khop", "loi", "ngoai_pham_vi_kho", "ngoai_pham_vi_fps", "ngoai_allowlist"])
def test_khong_khop_hoac_ngoai_pham_vi_la_v2(tt):
    r = _q(tt, _best(), co_render_qd=True)
    assert (r.quyet_dinh, r.ly_do) == ("v2", tt)


@pytest.mark.parametrize("kw,ly_do", [({"vet_cu": True}, "vet_cu"), ({"box_tay": True}, "box_tay"), ({"mien_tay": True}, "mien_tay")])
def test_vet_cu_box_tay_la_v2(kw, ly_do):
    r = _q("khop", _best(), co_render_qd=True, **kw)
    assert (r.quyet_dinh, r.ly_do) == ("v2", ly_do)


def test_logo_ngoai_bat_cho_phep_la_v2():
    assert "ho2" not in qdb.BAT_CHO_PHEP
    assert _q("khop", _best("ho2", "elip_5s"), co_render_qd=True).quyet_dinh == "v2"


def test_qua_ngan_sach_la_v2():
    r = _q("khop", _best(), co_render_qd=True, con_lai_giay=100.0, giay_video=56.0)  # cần ≥ max(60, 112)
    assert (r.quyet_dinh, r.ly_do) == ("v2", "qua_ngan_sach")
    assert _q("khop", _best(), co_render_qd=True, con_lai_giay=59.0, giay_video=10.0).ly_do == "qua_ngan_sach"  # sàn 60 s
    assert _q("khop", _best(), co_render_qd=True, con_lai_giay=60.0, giay_video=10.0).quyet_dinh == "render_qd"


def test_ngoai_le_logo_thuong_la_v2():
    r = _q("khop", _best(), co_render_qd=True, ngoai_le=True)
    assert (r.quyet_dinh, r.ly_do) == ("v2", "loi")


def test_p0_chua_co_render_qd_thi_roi_v2():
    r = _q("khop", _best(), co_render_qd=False)
    assert (r.quyet_dinh, r.ly_do) == ("v2", "chua_co_render_qd")


def test_khop_hop_le_co_render_la_render_qd():
    assert _q("khop", _best("icon_A3", "elip_5s"), co_render_qd=True).quyet_dinh == "render_qd"


def test_ham_thuan_khong_doi_dau_vao():
    da = (GOC,)
    _q("khop", A4, da_thay=da)
    assert da == (GOC,)


# ---- cờ ----
@pytest.mark.parametrize("gt", ["tat", "zzz"])
def test_co_tat_hoac_la_khong_goi_bo_nhan(monkeypatch, gt):
    monkeypatch.setenv(quy_dao.TEN_CO, gt)
    assert quy_dao.che_do() == "tat"
    assert quy_dao.che_do() != "bat"


def test_co_bat_duoc_nhan(monkeypatch):
    monkeypatch.setenv(quy_dao.TEN_CO, "bat")
    assert quy_dao.che_do() == "bat"


# ---- xu_ly(): móc nhánh bat ----
pytestmark_xl = pytest.mark.skipif(FFMPEG is None, reason="không tìm thấy ffmpeg")


@pytest.fixture(scope="module")
def clip_file(tmp_path_factory):
    d = tmp_path_factory.mktemp("qdb")
    clip = tao_clip(n=40)
    p = d / "goc.mp4"
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(40):
        out.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    out.release()
    return clip, p


def _cot(logo, qd, tt="khop"):
    return {"qd_trang_thai": tt, "qd_giay": 1.0, "qd_z": 30.0, "qd_max": 0.3,
            "qd_ket_qua": json.dumps({"logo": logo, "quy_dao": qd, "muc": logo, "bien_the": "x", "quay": "", "pha": 0, "z": 30.0, "max": 0.3})}


@pytestmark_xl
def test_xu_ly_a4_cho_nguoi_khong_chay_loi_khong_ghi_file(clip_file, tmp_path, monkeypatch):
    clip, p = clip_file
    monkeypatch.setenv(quy_dao.TEN_CO, "bat")
    monkeypatch.setattr(quy_dao, "danh_gia_bong", lambda v, boxes=(): _cot("icon_A4", "elip_a4"))
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: pytest.fail("A4 cho_nguoi không được chạy lõi v2"))
    monkeypatch.setattr(xu_ly_video.render, "render_video", lambda *a, **k: pytest.fail("không render"))
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / "ra.mp4"), conn, tmp_path / "f",
                           nguon_video="drive:a4", ffmpeg=FFMPEG)
    assert (kq["trang_thai"], kq["dau_ra"]) == ("cho_nguoi", None) and "a4_chua_du_logo" in kq["ly_do"]
    assert kq["vet_bi_bo"] == [] and not (tmp_path / "ra.mp4").exists()
    v = dict(conn.execute("SELECT * FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone())
    assert (v["trang_thai"], v["qd_quyet_dinh"], v["qd_ly_do"], v["qd_che_do"]) == ("cho_nguoi", "cho_nguoi", "a4_chua_du_logo", "bat")
    assert v["qd_trang_thai"] == "khop" and v["giay_xu_ly"] is not None and "a4_chua_du_logo" in v["loi_text"]
    assert conn.execute("SELECT count(*) FROM tl_box_moi WHERE video_id=?", (kq["video_log_id"],)).fetchone()[0] == 5
    assert cv2.imread(v["duong_dan_truoc"]) is not None and v["duong_dan_sau"] is None  # vẫn có truoc.jpg


@pytestmark_xl
def test_xu_ly_mien_tay_a4_van_goi_bo_nhan_va_cho_nguoi(clip_file, tmp_path, monkeypatch):  # ĐP Q1 (b)
    clip, p = clip_file
    monkeypatch.setenv(quy_dao.TEN_CO, "bat")
    goi = []
    monkeypatch.setattr(quy_dao, "danh_gia_bong", lambda v, boxes=(): goi.append(1) or _cot("icon_A4", "elip_a4"))
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: pytest.fail("A4 mien_tay không được chạy lõi v2"))
    monkeypatch.setattr(xu_ly_video.render, "render_video", lambda *a, **k: pytest.fail("không render"))
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / "ra.mp4"), conn, tmp_path / "f",
                           nguon_video="drive:a4", ffmpeg=FFMPEG, mien_tay=True)
    assert goi == [1] and (kq["trang_thai"], kq["dau_ra"]) == ("cho_nguoi", None) and "a4_chua_du_logo" in kq["ly_do"]
    assert not (tmp_path / "ra.mp4").exists()


@pytest.mark.parametrize("tt,logo,qd", [("khop", "ho1", "ho1"), ("khong_khop", "icon_A4", "elip_a4"), ("ngoai_pham_vi_kho", "ho1", "ho1")])
@pytestmark_xl
def test_xu_ly_roi_v2_dung_lai_ket_qua_nhan_dau_ra_nhu_tat(clip_file, tmp_path, monkeypatch, tt, logo, qd):
    clip, p = clip_file
    boxes = clip.box_moi(khung=(5, 12, 20, 28, 35))
    monkeypatch.delenv(quy_dao.TEN_CO, raising=False)
    ra_tat = xu_ly_video.xu_ly(str(p), boxes, str(tmp_path / "tat.mp4"), nhat_ky.mo(tmp_path / "a.db"), tmp_path / "f1",
                               nguon_video="drive:t", ffmpeg=FFMPEG)
    goi = []
    monkeypatch.setenv(quy_dao.TEN_CO, "bat")
    monkeypatch.setattr(quy_dao, "danh_gia_bong", lambda v, boxes=(): goi.append(v) or _cot(logo, qd, tt))
    conn = nhat_ky.mo(tmp_path / "b.db")
    kq = xu_ly_video.xu_ly(str(p), boxes, str(tmp_path / "bat.mp4"), conn, tmp_path / "f2", nguon_video="drive:b", ffmpeg=FFMPEG)
    assert len(goi) == 1  # nhận đúng 1 lần, không gọi lại ở nhánh bong
    assert kq["trang_thai"] == ra_tat["trang_thai"] == "render" and (tmp_path / "bat.mp4").exists()
    assert (tmp_path / "bat.mp4").read_bytes() == (tmp_path / "tat.mp4").read_bytes()
    v = dict(conn.execute("SELECT * FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone())
    # P2: khop+ho1 ⇒ thử render_qd; best giả (quy_dao 'x') làm render lỗi ⇒ rơi v2 byte-giống, trạng thái nhận giữ nguyên
    assert (v["qd_quyet_dinh"], v["qd_che_do"], v["qd_trang_thai"]) == ("v2", "bat", tt)
    if tt == "khop":
        assert v["qd_ly_do"].startswith("loi_render")
    assert v["qd_ly_do"] and v["duong_dan_sheet"]


@pytestmark_xl
def test_xu_ly_tat_khong_goi_bo_nhan_va_khong_ghi_cot_moi(clip_file, tmp_path, monkeypatch):
    clip, p = clip_file
    monkeypatch.delenv(quy_dao.TEN_CO, raising=False)
    monkeypatch.setattr(quy_dao, "danh_gia_bong", lambda *a, **k: pytest.fail("tat không gọi bộ nhận"))
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / "ra.mp4"), conn, tmp_path / "f", nguon_video="drive:t", ffmpeg=FFMPEG)
    v = dict(conn.execute("SELECT * FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone())
    assert v["qd_quyet_dinh"] is None and v["qd_che_do"] is None


@pytest.mark.parametrize("cot", [m for m in ("qd_che_do", "qd_quyet_dinh", "qd_ly_do", "qd_a_sau_go", "qd_giay_render", "qd_logo_da_thay")])
def test_nhat_ky_co_cot_moi_va_mo_lai_khong_no(tmp_path, cot):
    nhat_ky.mo(tmp_path / "l.db").close()
    conn = nhat_ky.mo(tmp_path / "l.db")  # mở lần 2: cột đã có ⇒ không lỗi duplicate
    assert cot in {r[1] for r in conn.execute("PRAGMA table_info(tl_video)")}
