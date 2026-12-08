"""P3 plan R2: R3 ảnh thử ở `bong` — render thử ≤3 khung lẻ bằng `thay_khung` (không ffmpeg), lưu crop ROI trước/sau.
Video TỔNG HỢP ngắn. Ca biên đánh số theo plans/261204-1135-r2-port-go-de-logo-vao-tool/p3-ca-bien.md (#n)."""
import json
import time
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
from test_thay_logo_render_quy_dao import BEST_B3, BEST_HO1, FF, MUC, _best_json, _chay, _ghi_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import nhat_ky, quy_dao, xu_ly_video  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import anh_thu as AT  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_khung  # noqa: E402

COT = ("qd_anh_thu_duong_dan", "qd_anh_thu_ms_khung", "qd_anh_thu_uoc_giay_render", "qd_anh_thu_ly_do")
BEST_A3 = {"logo": "icon_A3", "muc": "icon_A3", "quy_dao": "elip_5s", "bien_the": "elip_5s", "quay": "+1", "pha": 7, "z": 30.0, "max": 0.3}
BEST_A67 = {**BEST_A3, "logo": "icon_A67", "muc": "icon_A67"}
BEST_XL = {"logo": "icon_xanh_la", "muc": "icon_xanh_la", "quy_dao": "icon_xanh_la", "bien_the": "icon_xanh_la", "quay": "+1", "pha": 0, "z": 30.0, "max": 0.3}
BEST_PT = {**BEST_XL, "logo": "icon_p_tim", "muc": "icon_p_tim", "quy_dao": "icon_p_tim", "bien_the": "icon_p_tim"}
BEST_THEO_MUC = {"ho1": BEST_HO1, "icon_A3": BEST_A3, "icon_A67": BEST_A67, "icon_A67_B3": BEST_B3, "icon_xanh_la": BEST_XL, "icon_p_tim": BEST_PT,
                 **{m: {**BEST_XL, "logo": m, "muc": m, "quy_dao": m, "bien_the": m} for m in ("icon_mat_54", "icon_khien_107")}}
# icon_lynix: 5 s cuối là màn kết (không thay) ⇒ clip 60 khung không có khung hợp lệ; ảnh thử Lynix ở test_thay_logo_icon_lynix.py
MUC_CLIP_NGAN = tuple(m for m in MUC if m != "icon_lynix")
pytestmark_ff = pytest.mark.skipif(FF is None, reason="không có ffmpeg")


def _cap(duong):
    c = cv2.VideoCapture(str(duong))
    return [c.read()[1] for _ in range(int(c.get(cv2.CAP_PROP_FRAME_COUNT)))]


def _cap_ghi_khung(monkeypatch):
    """Gián điệp `thay_khung`: ghi lại bản sao khung đầu vào mỗi lần gọi."""
    goc, da = AT.thay_khung, []

    def gd(f, p, ctx, k=1.0):
        da.append(f.copy())
        return goc(f, p, ctx, k)
    monkeypatch.setattr(AT, "thay_khung", gd)
    return da


def _chi_so(da, tat_ca):
    return [next(i for i, g in enumerate(tat_ca) if np.array_equal(g, f)) for f in da]


def _file_cap(kq):
    return [p for cap in json.loads(kq["qd_anh_thu_duong_dan"]) for p in cap]


def _khong_file_la(thu_muc, kq):
    """Không file nào ngoài các file được báo trong cột (không nửa cặp, không rác)."""
    co = {str(p) for p in Path(thu_muc).glob("*") if p.is_file()}
    bao = set(_file_cap(kq)) if kq["qd_anh_thu_duong_dan"] else set()
    return co == bao


# ---------------------------------------------------------------- #1 #6 #12 #13 chọn khung + cột
@pytest.mark.parametrize("muc", MUC_CLIP_NGAN)
def test_ba_cap_cung_khung_dung_cot(tmp_path, monkeypatch, muc):  # #1
    _ghi_clip(tmp_path / "g.mp4", n=60)
    da = _cap_ghi_khung(monkeypatch)
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_THEO_MUC[muc], tmp_path / "at")
    assert set(kq) == set(COT) and kq["qd_anh_thu_ly_do"] is None
    cap = json.loads(kq["qd_anh_thu_duong_dan"])
    assert len(cap) == 3 and all(len(c) == 2 and Path(c[0]).exists() and Path(c[1]).exists() for c in cap)
    for truoc, sau in cap:  # cùng khung ⇒ cùng cỡ crop; sau khác trước
        a, b = cv2.imread(truoc), cv2.imread(sau)
        assert a.shape == b.shape and (a != b).any()
    assert kq["qd_anh_thu_ms_khung"] > 0 and kq["qd_anh_thu_uoc_giay_render"] > 0
    # #13 ước = ms/khung × số khung video / 1000 (chưa gồm mã hoá)
    assert kq["qd_anh_thu_uoc_giay_render"] == pytest.approx(kq["qd_anh_thu_ms_khung"] * 60 / 1000, rel=0.02, abs=0.01)
    assert len(da) == 3 and _khong_file_la(tmp_path / "at", kq)


@pytest.mark.parametrize("muc", MUC_CLIP_NGAN)
def test_chon_khung_huu_han_k_duong_rai_25_50_75(tmp_path, monkeypatch, muc):  # #6 #12
    n = 60
    _ghi_clip(tmp_path / "g.mp4", n=n)
    tat_ca, da = _cap(tmp_path / "g.mp4"), _cap_ghi_khung(monkeypatch)
    best = BEST_THEO_MUC[muc]
    AT.anh_thu(str(tmp_path / "g.mp4"), best, tmp_path / "at")
    chi = _chi_so(da, tat_ca)  # #12 khung thay_khung nhận = khung đọc tuần tự ở đúng chỉ số đó
    p = tu_the_khung(best, n, 30.0)
    assert len(set(chi)) == len(chi) == 3 and chi == sorted(chi)
    for i, muc_tieu in zip(chi, (0.25, 0.5, 0.75)):
        assert np.all(np.isfinite(p[i])) and quy_dao.CAU_HINH[muc] and AT.k_khung(muc, i, 30.0) > 0
        assert abs(i / n - muc_tieu) < 0.2


def test_it_hon_3_khung_hop_le_lay_so_co(tmp_path, monkeypatch):  # #6
    _ghi_clip(tmp_path / "g.mp4", n=40)
    nan = np.full((40, 3), np.nan)
    nan[[10, 30]] = (360.0, 640.0, 5.0)
    monkeypatch.setattr(AT, "tu_the_khung", lambda *a, **k: nan)
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    assert len(json.loads(kq["qd_anh_thu_duong_dan"])) == 2 and _khong_file_la(tmp_path / "at", kq)


def test_khong_khung_hop_le_0_file(tmp_path, monkeypatch):  # #6
    _ghi_clip(tmp_path / "g.mp4", n=40)
    monkeypatch.setattr(AT, "tu_the_khung", lambda *a, **k: np.full((40, 3), np.nan))
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    assert kq["qd_anh_thu_ly_do"] == "khong_khung_hop_le" and kq["qd_anh_thu_duong_dan"] is None
    assert not list((tmp_path / "at").glob("*")) if (tmp_path / "at").exists() else True


def test_roi_rong_moi_khung_co_ly_do_khong_roi(tmp_path, monkeypatch):  # rà soát #1
    _ghi_clip(tmp_path / "g.mp4", n=60)
    monkeypatch.setattr(AT, "thay_khung", lambda f, p, ctx, k=1.0: (f, []))
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    assert kq["qd_anh_thu_ly_do"] == "khong_roi" and kq["qd_anh_thu_duong_dan"] is None


def test_chon_khung_loai_k_bang_0_du_gan_muc_tieu_nhat(monkeypatch):  # rà soát #2
    n, poses = 60, np.tile((360.0, 640.0, 5.0), (60, 1))
    for muc_tieu in (0.25, 0.5, 0.75):
        loai = round(muc_tieu * n)  # khung sát đúng mục tiêu nhưng k == 0
        monkeypatch.setattr(AT, "k_khung", lambda m, i, f, loai=loai: 0.0 if i == loai else 1.0)
        chon = AT.chon_khung("icon_A3", poses, n, 30.0)
        assert loai not in chon and len(chon) == 3


# ---------------------------------------------------------------- #2 cổng A4 / ngoài cấu hình
@pytest.mark.parametrize("best", [{**BEST_HO1, "logo": "icon_A4", "muc": "icon_A4", "bien_the": "elip_a4"}, {**BEST_HO1, "muc": "la_hoac"}, {}, None])
def test_ngoai_cau_hinh_khong_render_khong_file(tmp_path, monkeypatch, best):  # #2
    _ghi_clip(tmp_path / "g.mp4")
    monkeypatch.setattr(AT, "thay_khung", lambda *a, **k: pytest.fail("không được render"))
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), best, tmp_path / "at")
    assert kq["qd_anh_thu_ly_do"] == "ngoai_cau_hinh" and kq["qd_anh_thu_duong_dan"] is None
    assert not (tmp_path / "at").exists()


# ---------------------------------------------------------------- #7 video lạ
def test_video_ngan_hoac_khong_mo_khong_nem(tmp_path):  # #7
    _ghi_clip(tmp_path / "g.mp4", n=4)
    assert AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")["qd_anh_thu_ly_do"] == "video_ngan"
    assert AT.anh_thu(str(tmp_path / "khong_co.mp4"), BEST_HO1, tmp_path / "at2")["qd_anh_thu_ly_do"] == "khong_mo_video"
    assert not (tmp_path / "at").exists() and not (tmp_path / "at2").exists()


def test_fps_la_khong_nem(tmp_path, monkeypatch):  # #7
    _ghi_clip(tmp_path / "g.mp4")
    goc = cv2.VideoCapture

    class CapFps0:
        def __init__(s, *a): s.c = goc(*a)
        def get(s, k): return 0.0 if k == cv2.CAP_PROP_FPS else s.c.get(k)
        def __getattr__(s, t): return getattr(s.c, t)
    monkeypatch.setattr(AT.cv2, "VideoCapture", CapFps0)
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    assert kq["qd_anh_thu_duong_dan"] is None or kq["qd_anh_thu_ly_do"] is None  # fps 0 ⇒ mặc định 30, không ném


# ---------------------------------------------------------------- #8 khổ 1080×1920
def test_1080x1920_luu_crop_roi_nho_hon_khung(tmp_path):  # #8
    rng = np.random.default_rng(5)
    w = cv2.VideoWriter(str(tmp_path / "g.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (1080, 1920))
    for _ in range(20):
        w.write(rng.integers(40, 200, (1920, 1080, 3), dtype=np.uint8))
    w.release()
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    cap = json.loads(kq["qd_anh_thu_duong_dan"])
    assert cap
    for truoc, sau in cap:
        a = cv2.imread(truoc)
        assert 0 < a.shape[0] < 1920 / 2 and 0 < a.shape[1] < 1080 / 2 and cv2.imread(sau).shape == a.shape


# ---------------------------------------------------------------- #9 #18 imwrite False
def test_imwrite_false_o_anh_sau_cap_2_xoa_nua_cap(tmp_path, monkeypatch):  # #9 #18
    _ghi_clip(tmp_path / "g.mp4", n=60)
    goc, dem = cv2.imwrite, []

    def iw(p, img, *a):
        dem.append(p)
        return False if len(dem) == 4 else goc(p, img, *a)  # ảnh "sau" của cặp 2
    monkeypatch.setattr(AT.cv2, "imwrite", iw)
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    assert "imwrite" in kq["qd_anh_thu_ly_do"] and len(json.loads(kq["qd_anh_thu_duong_dan"])) == 2
    assert _khong_file_la(tmp_path / "at", kq) and len(list((tmp_path / "at").glob("*"))) == 4


def test_imwrite_false_het_ra_0_file(tmp_path, monkeypatch):  # #18 đĩa đầy
    _ghi_clip(tmp_path / "g.mp4", n=60)
    monkeypatch.setattr(AT.cv2, "imwrite", lambda *a, **k: False)
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    assert "imwrite" in kq["qd_anh_thu_ly_do"] and kq["qd_anh_thu_duong_dan"] is None and not list((tmp_path / "at").glob("*"))


# ---------------------------------------------------------------- #10 lỗi thay_khung/BoiCanh
@pytest.mark.parametrize("cho", ["thay_khung", "BoiCanh"])
def test_loi_thay_khung_hoac_boi_canh_bat_het(tmp_path, monkeypatch, cho):  # #10
    _ghi_clip(tmp_path / "g.mp4")

    def boom(*a, **k):
        raise RuntimeError("npz hỏng")
    monkeypatch.setattr(AT, cho, boom)
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    assert kq["qd_anh_thu_ly_do"].startswith("loi: ") and "npz hỏng" in kq["qd_anh_thu_ly_do"] and kq["qd_anh_thu_duong_dan"] is None
    assert not list((tmp_path / "at").glob("*")) if (tmp_path / "at").exists() else True


# ---------------------------------------------------------------- #11 quá ngân sách
def test_qua_tran_giay_xoa_cap_do_job_khong_tre(tmp_path, monkeypatch):  # #11
    _ghi_clip(tmp_path / "g.mp4", n=60)
    goc = AT.thay_khung
    monkeypatch.setattr(AT, "thay_khung", lambda *a, **k: (time.sleep(0.2), goc(*a, **k))[1])
    t = time.monotonic()
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at", tran_giay=0.3)
    assert time.monotonic() - t < 1.5
    assert kq["qd_anh_thu_ly_do"] == "qua_ngan_sach" and len(json.loads(kq["qd_anh_thu_duong_dan"])) < 3
    assert _khong_file_la(tmp_path / "at", kq)


def test_ngan_sach_cung_dung_o_pha_doc_khung(tmp_path, monkeypatch):  # rà soát #3
    _ghi_clip(tmp_path / "g.mp4", n=60)
    goc, grabs = cv2.VideoCapture, []

    class CapDem:
        def __init__(s, *a): s.c = goc(*a)
        def grab(s): grabs.append(1); return s.c.grab()
        def __getattr__(s, t): return getattr(s.c, t)
    monkeypatch.setattr(AT.cv2, "VideoCapture", CapDem)
    monkeypatch.setattr(AT, "thay_khung", lambda *a, **k: pytest.fail("hết giờ từ pha đọc: không được thay"))
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at", tran_giay=-1.0)
    assert kq["qd_anh_thu_ly_do"] == "qua_ngan_sach" and kq["qd_anh_thu_duong_dan"] is None
    assert not grabs  # dừng ngay ở khung 0, không đọc tới khung đích
    assert not list((tmp_path / "at").glob("*")) if (tmp_path / "at").exists() else True


def test_dem_roi_nhan_theo_be_rong_1080(tmp_path, monkeypatch):  # rà soát #4
    rng = np.random.default_rng(5)
    w = cv2.VideoWriter(str(tmp_path / "g.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (1080, 1920))
    for _ in range(20):
        w.write(rng.integers(40, 200, (1920, 1080, 3), dtype=np.uint8))
    w.release()
    monkeypatch.setattr(AT, "thay_khung", lambda f, p, ctx, k=1.0: (f.copy(), [(900, 1000, 400, 500)]))
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    d = round(AT.DEM_ROI_PX * 1080 / 720)  # 36, không phải 24
    assert d == 36
    for truoc, _ in json.loads(kq["qd_anh_thu_duong_dan"]):
        assert cv2.imread(truoc).shape[:2] == (100 + 2 * d, 100 + 2 * d)


@pytest.mark.parametrize("cach", ["ngoai_cau_hinh", "video_ngan", "khong_khung_hop_le"])
def test_thoat_som_van_xoa_anh_cu(tmp_path, monkeypatch, cach):  # rà soát #6
    n = 4 if cach == "video_ngan" else 40
    _ghi_clip(tmp_path / "g.mp4", n=n)
    if cach == "khong_khung_hop_le":
        monkeypatch.setattr(AT, "tu_the_khung", lambda *a, **k: np.full((n, 3), np.nan))
    (tmp_path / "at").mkdir()
    cu = tmp_path / "at" / "anh_thu_0_truoc.jpg"
    cu.write_bytes(b"cu")
    khac = tmp_path / "at" / "khac.txt"
    khac.write_text("giu")
    best = {**BEST_HO1, "muc": "la_hoac"} if cach == "ngoai_cau_hinh" else BEST_HO1
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), best, tmp_path / "at")
    assert kq["qd_anh_thu_ly_do"] == cach and not cu.exists() and khac.exists()


# ---------------------------------------------------------------- #15 chạy lại
def test_chay_lai_ghi_de_khong_rac(tmp_path, monkeypatch):  # #15
    _ghi_clip(tmp_path / "g.mp4", n=60)
    k1 = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    (tmp_path / "at" / "anh_thu_9_truoc.jpg").write_bytes(b"rac cu")  # file thừa từ lượt trước
    k2 = AT.anh_thu(str(tmp_path / "g.mp4"), BEST_HO1, tmp_path / "at")
    assert k1["qd_anh_thu_duong_dan"] == k2["qd_anh_thu_duong_dan"] and _khong_file_la(tmp_path / "at", k2)


# ---------------------------------------------------------------- #17 migrate
def test_migrate_them_4_cot_idempotent(tmp_path):  # #17
    conn = nhat_ky.mo(tmp_path / "l.db")
    for c in COT:
        conn.execute(f"ALTER TABLE tl_video DROP COLUMN {c}")  # giả DB cũ
    conn.close()
    for _ in range(2):
        conn = nhat_ky.mo(tmp_path / "l.db")
        assert set(COT) <= {r[1] for r in conn.execute("PRAGMA table_info(tl_video)")}
        conn.close()


# ---------------------------------------------------------------- xu_ly_video: #3 #4 #5 #14 #16
def _khong_goi(monkeypatch):
    monkeypatch.setattr(xu_ly_video, "anh_thu", lambda *a, **k: pytest.fail("không được gọi ảnh thử"))


@pytestmark_ff
def test_bong_khop_ghi_cot_giu_dau_ra_va_trang_thai(monkeypatch, tmp_path):  # #1 #5
    kq_tat, _, _ = _chay(monkeypatch, tmp_path, "tat", {}, "tat")
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bong", _best_json(BEST_HO1), "bong")
    assert Path(kq["dau_ra"]).read_bytes() == Path(kq_tat["dau_ra"]).read_bytes()  # v2 byte-giống
    assert hang["qd_trang_thai"] == "khop" and hang["qd_anh_thu_ly_do"] is None
    cap = json.loads(hang["qd_anh_thu_duong_dan"])
    assert len(cap) == 3 and all(Path(p).exists() for c in cap for p in c) and hang["qd_anh_thu_ms_khung"] > 0
    assert hang["qd_anh_thu_uoc_giay_render"] > 0


@pytestmark_ff
@pytest.mark.parametrize("tt", ["khong_khop", "ngoai_pham_vi_kho", "ngoai_pham_vi_fps", "loi", "ngoai_allowlist"])
def test_bong_khong_khop_khong_goi(monkeypatch, tmp_path, tt):  # #3
    _khong_goi(monkeypatch)
    _, hang, _ = _chay(monkeypatch, tmp_path, "bong", {"qd_trang_thai": tt, "qd_giay": 1.0}, "x")
    assert all(hang[c] is None for c in COT)


@pytestmark_ff
@pytest.mark.parametrize("che", ["tat", "bat"])
def test_tat_va_bat_khong_goi(monkeypatch, tmp_path, che):  # #4
    _khong_goi(monkeypatch)
    _, hang, _ = _chay(monkeypatch, tmp_path, che, _best_json(BEST_HO1), "x")
    assert all(hang[c] is None for c in COT)


@pytestmark_ff
def test_bong_khop_nhung_a4_ngoai_cau_hinh(monkeypatch, tmp_path):  # #2
    best = {**BEST_HO1, "logo": "icon_A4", "muc": "icon_A4", "quy_dao": "elip_a4", "bien_the": "elip_a4"}
    _, hang, _ = _chay(monkeypatch, tmp_path, "bong", _best_json(best), "a4")
    assert (hang["qd_trang_thai"], hang["qd_anh_thu_ly_do"], hang["qd_anh_thu_duong_dan"]) == ("khop", "ngoai_cau_hinh", None)
    assert not list((tmp_path / "f_a4").rglob("anh_thu*"))


@pytestmark_ff
@pytest.mark.parametrize("kw", [{"vet_cu": [{}]}, {"mien_tay": True}])
def test_lam_lai_khong_anh_thu(monkeypatch, tmp_path, kw):  # #14
    _khong_goi(monkeypatch)
    from thay_logo_tong_hop import tao_clip
    _ghi_clip(tmp_path / "goc.mp4")
    monkeypatch.setenv(quy_dao.TEN_CO, "bong")
    monkeypatch.setattr(quy_dao, "danh_gia_bong", lambda v, b=(): dict(_best_json(BEST_HO1)))
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: __import__("tiktok_music_downloader.thay_logo.duong_ong", fromlist=["x"]).KetQuaVideo(vet=[], so_box=0, so_cum=0))
    conn = nhat_ky.mo(tmp_path / "l.db")
    kq = xu_ly_video.xu_ly(str(tmp_path / "goc.mp4"), tao_clip(n=40).box_moi(khung=(5, 12)), str(tmp_path / "ra.mp4"), conn, tmp_path / "f",
                           nguon_video="drive:x", ffmpeg=FF, **kw)
    hang = conn.execute("SELECT * FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone()
    assert all(hang[c] is None for c in COT)


@pytestmark_ff
def test_anh_thu_ne_bat_buoc_job_van_xong(monkeypatch, tmp_path):  # #10 lớp ngoài
    def boom(*a, **k):
        raise RuntimeError("bất ngờ")
    monkeypatch.setattr(xu_ly_video, "anh_thu", boom)
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bong", _best_json(BEST_HO1), "bong")
    assert kq["trang_thai"] == "render" and hang["qd_trang_thai"] == "khop" and hang["qd_anh_thu_ly_do"].startswith("loi: ")


@pytestmark_ff
def test_don_dep_xoa_anh_thu_va_cot_null(monkeypatch, tmp_path):  # #16
    kq, hang, conn = _chay(monkeypatch, tmp_path, "bong", _best_json(BEST_HO1), "bong")
    files = [Path(p) for c in json.loads(hang["qd_anh_thu_duong_dan"]) for p in c]
    assert files and all(p.exists() for p in files)
    nhat_ky.don_dep(conn, tmp_path / "f_bong", bay_gio=time.time() + 400 * 86400)
    assert not any(p.exists() for p in files)
    row = conn.execute(f"SELECT {', '.join(COT)} FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone()
    assert all(row[c] is None for c in COT)  # đủ 4 cột, kể cả ms/ước/lý do
