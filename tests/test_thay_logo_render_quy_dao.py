"""P2 plan R2: render video theo quỹ đạo (4 mục) + nối nhánh `bat` + hợp đồng downstream. Video TỔNG HỢP ngắn, không video khách.
Hồi quy ngoài repo (B3/ho1/A3 trên video dev) bỏ qua khi vắng thư mục."""
import gzip
import json
import os
import stat
import time
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
from thay_logo_tong_hop import tao_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import nhat_ky, quy_dao, render, soi_nhanh, xu_ly_video  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import quyet_dinh, render_quy_dao as RQ, thu_vien as TV  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de import nap  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_khung  # noqa: E402
from tiktok_music_downloader.watermark import find_ffmpeg  # noqa: E402

FF = find_ffmpeg()
MUC = ("ho1", "icon_A3", "icon_A67", "icon_A67_B3", "icon_xanh_la", "icon_lynix", "icon_p_tim", "icon_mat_54", "icon_khien_107")
BEST_HO1 = {"logo": "ho1", "muc": "ho1", "quy_dao": "ho1", "bien_the": "ho1", "quay": "+1", "pha": 0, "z": 22.0, "max": 0.25}
BEST_B3 = {"logo": "icon_A67", "muc": "icon_A67_B3", "quy_dao": "elip_5s", "bien_the": "elip_5s", "quay": "+1", "pha": 7, "z": 30.0, "max": 0.3}


def _ghi_clip(duong, n=40, fps=30.0):
    clip = tao_clip(n=n)
    out = cv2.VideoWriter(str(duong), cv2.VideoWriter_fourcc(*"mp4v"), fps, (360, 640))
    for i in range(n):
        out.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    out.release()
    return clip


def _best_json(best):
    return {"qd_trang_thai": "khop", "qd_giay": 1.0, "qd_ket_qua": json.dumps(best)}


# ---------------------------------------------------------------- cấu hình
def test_cau_hinh_khoa_theo_muc_a4_khong_co():
    assert set(quy_dao.CAU_HINH) == set(MUC) | {"icon_xanh_la", "icon_75", "icon_mat_76"}  # icon_75: phủ kín (test_thay_logo_phu_kin_icon_75.py); icon_xanh_la: mục thứ 5 (test riêng: test_thay_logo_icon_xanh_la.py)
    assert "icon_A4" not in quy_dao.CAU_HINH and "icon_A4" not in quyet_dinh.BAT_CHO_PHEP
    for c in quy_dao.CAU_HINH.values():
        assert {"loai", "canh_moi", "duc", "goc_bu", "sm", "cho_phep_bat", "can_du_logo"} <= set(c) and c["cho_phep_bat"]
    assert quy_dao.CAU_HINH["icon_A67"]["sm"] == 0 < quy_dao.CAU_HINH["icon_A67_B3"]["sm"]
    with pytest.raises(ValueError):  # A4 không có cấu hình ⇒ không render được dù cổng sai
        RQ.render_quy_dao("x.mp4", "y.mp4", "ffmpeg", {"muc": "icon_A4"})


def test_a67_va_b3_nap_dung_bd():
    a, b = RQ.BoiCanh("icon_A67"), RQ.BoiCanh("icon_A67_B3")
    assert a.bd is nap.nap_ban_do("icon_A67") and b.bd is nap.nap_ban_do("icon_A67_B3") and a.bd is not b.bd
    for ctx, m in ((a, "icon_A67"), (b, "icon_A67_B3")):
        z = np.load(nap.THU_MUC_RENDER / f"bd_{m}.npz")
        assert np.array_equal(ctx.bd.aC, z["aC"])
    assert not np.array_equal(a.bd.aC, b.bd.aC)


# ---------------------------------------------------------------- tư thế theo fps
def _mong_doi(bang, fps_goc, fps, pha, i):
    t = i * fps_goc / fps + pha
    t0 = int(np.floor(t))
    nb = len(bang)
    if abs(t - round(t)) < 1e-9:
        return bang[round(t) % nb]
    w = t - t0
    g0, g1 = bang[t0 % nb, 2], bang[(t0 + 1) % nb, 2]
    return np.r_[(1 - w) * bang[t0 % nb, :2] + w * bang[(t0 + 1) % nb, :2], g0 + w * ((g1 - g0 + 180) % 360 - 180)]


@pytest.mark.parametrize("fps", [24.0, 25.0, 30.0, 60.0])
@pytest.mark.parametrize("best,bang,fg", [(BEST_B3, TV.elip_5s, 30.0), (BEST_HO1, TV.ho1, 25.0)])
def test_tu_the_dung_pha_theo_fps(best, bang, fg, fps):
    b = bang()
    p = tu_the_khung(best, 70, fps)
    assert p.shape == (70, 3)
    for i in (0, 1, 13, 29, 69):
        m = _mong_doi(b, fg, fps, best["pha"], i)
        if np.all(np.isfinite(m)):
            assert np.allclose(p[i], m, atol=1e-6), (i, p[i], m)
        else:
            assert not np.all(np.isfinite(p[i]))


def test_tu_the_chieu_quay_va_quay_tu_do():
    cung = tu_the_khung(BEST_B3, 20, 30.0)
    am = tu_the_khung({**BEST_B3, "quay": "-1"}, 20, 30.0)
    assert np.allclose(am[:, 2], -cung[:, 2]) and np.allclose(am[:, :2], cung[:, :2])
    q = tu_the_khung({**BEST_B3, "quay": "quay", "w": -4, "g0": 30}, 20, 30.0)
    assert np.allclose(q[:, 2], 30 - 4 * np.arange(20))
    with pytest.raises(ValueError):
        tu_the_khung({**BEST_B3, "bien_the": "lạ"}, 10, 30.0)


# ---------------------------------------------------------------- một khung
@pytest.mark.parametrize("muc", MUC)
@pytest.mark.parametrize("kho", [(720, 1280), (1080, 1920)])
def test_0px_ngoai_mat_na_doi(muc, kho):
    w, h = kho
    f = np.random.default_rng(1).integers(40, 200, (h, w, 3), dtype=np.uint8)
    ctx = RQ.BoiCanh(muc)
    out, rois = RQ.thay_khung(f, (360.0, 640.0, 12.0), ctx, 1.0)
    assert rois and out.shape == f.shape and (out != f).any()
    mat_na = np.zeros((h, w), bool)
    for y0, y1, x0, x1 in rois:
        mat_na[y0:y1, x0:x1] = True
    assert not (out != f)[~mat_na].any()


@pytest.mark.parametrize("p", [(np.nan, np.nan, np.nan), (360.0, np.nan, 3.0), (360.0, 640.0, np.inf)])
def test_khung_nan_giu_nguyen_diem_anh(p):
    f = np.random.default_rng(2).integers(0, 255, (1280, 720, 3), dtype=np.uint8)
    out, rois = RQ.thay_khung(f, p, RQ.BoiCanh("ho1"), 1.0)
    assert rois == [] and np.array_equal(out, f)


def test_b3_khung_dau_chua_hien_logo_khong_thay():
    assert [RQ.k_khung("icon_A67_B3", i, 30.0) for i in (0, 1)] == [0.0, 0.0] and RQ.k_khung("icon_A67_B3", 99, 30.0) == 1.0
    assert RQ.k_khung("icon_A3", 0, 30.0) == 1.0 and RQ.k_khung("ho1", 0, 25.0) == 1.0
    f = np.random.default_rng(4).integers(0, 255, (1280, 720, 3), dtype=np.uint8)
    out, rois = RQ.thay_khung(f, (360.0, 640.0, 5.0), RQ.BoiCanh("icon_A67_B3"), 0.0)
    assert rois == [] and np.array_equal(out, f)


def test_ho1_khung_ngoai_bang_la_nan_khong_doi():
    p = tu_the_khung(BEST_HO1, 40, 25.0)
    nan = [i for i in range(40) if not np.all(np.isfinite(p[i]))]
    assert nan, "bảng ho1 phải có khung NaN (outro/intro)"
    f = np.random.default_rng(3).integers(0, 255, (1280, 720, 3), dtype=np.uint8)
    ctx = RQ.BoiCanh("ho1")
    for i in nan[:3]:
        out, rois = RQ.thay_khung(f, p[i], ctx, 1.0)
        assert rois == [] and np.array_equal(out, f)


# ---------------------------------------------------------------- render + ffmpeg
pytestmark_ff = pytest.mark.skipif(FF is None, reason="không có ffmpeg")


@pytestmark_ff
def test_render_quy_dao_ra_video_dung_so_khung(tmp_path):
    _ghi_clip(tmp_path / "g.mp4")
    kq = RQ.render_quy_dao(str(tmp_path / "g.mp4"), str(tmp_path / "ra.mp4"), FF, BEST_HO1)
    c = cv2.VideoCapture(str(tmp_path / "ra.mp4"))
    assert int(c.get(cv2.CAP_PROP_FRAME_COUNT)) == 40 and kq["so_khung"] == 40 and 0 < kq["khung_thay"] < 40
    assert kq["giay_can_tu_the"] >= 0


@pytestmark_ff
def test_n_nho_hon_5_nem_loi_khong_de_file(tmp_path):
    _ghi_clip(tmp_path / "g.mp4", n=4)
    with pytest.raises(ValueError):
        RQ.render_quy_dao(str(tmp_path / "g.mp4"), str(tmp_path / "ra.mp4"), FF, BEST_HO1)
    assert not (tmp_path / "ra.mp4").exists()


def _ffmpeg_hong(tmp_path):
    s = tmp_path / "ffmpeg_hong.sh"
    s.write_text('#!/bin/sh\nfor a in "$@"; do last="$a"; done\necho dở > "$last"\nhead -c 200000 > /dev/null\necho boom >&2\nexit 1\n')
    s.chmod(s.stat().st_mode | stat.S_IEXEC)
    return str(s)


@pytestmark_ff
def test_ffmpeg_loi_giua_chung_xoa_dau_ra_do(tmp_path):
    _ghi_clip(tmp_path / "g.mp4")
    with pytest.raises(RuntimeError, match="ffmpeg rc=1"):
        RQ.render_quy_dao(str(tmp_path / "g.mp4"), str(tmp_path / "ra.mp4"), _ffmpeg_hong(tmp_path), BEST_HO1)
    assert not (tmp_path / "ra.mp4").exists()


@pytestmark_ff
def test_qua_ngan_sach_giua_vong_xoa_file_tam_va_dong_ffmpeg(tmp_path, monkeypatch):
    _ghi_clip(tmp_path / "g.mp4", n=100)
    goc = RQ.thay_khung
    monkeypatch.setattr(RQ, "thay_khung", lambda *a, **k: (time.sleep(0.03), goc(*a, **k))[1])
    procs = []
    mo = render.mo_ong_ffmpeg
    monkeypatch.setattr(render, "mo_ong_ffmpeg", lambda *a, **k: procs.append(mo(*a, **k)) or procs[-1])
    with pytest.raises(RQ.QuaNganSach):
        RQ.render_quy_dao(str(tmp_path / "g.mp4"), str(tmp_path / "ra.mp4"), FF, BEST_HO1, ngan_sach_giay=0.5)
    assert procs and procs[0].poll() is not None and not (tmp_path / "ra.mp4").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["g.mp4"]


# ---------------------------------------------------------------- xu_ly: nối nhánh bat + hợp đồng downstream
def _chay(monkeypatch, tmp_path, che, cot, ten):
    clip = _ghi_clip(tmp_path / "goc.mp4") if not (tmp_path / "goc.mp4").exists() else tao_clip(n=40)
    monkeypatch.setenv(quy_dao.TEN_CO, che)
    monkeypatch.setattr(quy_dao, "danh_gia_bong", lambda v, b=(): dict(cot))
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(tmp_path / "goc.mp4"), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / f"ra_{ten}.mp4"), conn,
                           tmp_path / f"f_{ten}", nguon_video="drive:x", ffmpeg=FF)
    hang = conn.execute("SELECT * FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone()
    return kq, hang, conn


@pytestmark_ff
def test_bat_render_qd_ghi_du_hop_dong_downstream(monkeypatch, tmp_path):
    kq, hang, conn = _chay(monkeypatch, tmp_path, "bat", _best_json(BEST_HO1), "qd")
    assert kq["trang_thai"] == "render" and Path(kq["dau_ra"]).exists()
    assert (hang["qd_quyet_dinh"], hang["qd_ly_do"]) == ("render_qd", "khop") and hang["qd_giay_render"] > 0
    da_thay = json.loads(hang["qd_logo_da_thay"])
    assert da_thay["muc"] == "ho1" and da_thay["khung_thay"] > 0
    # hợp đồng: tl_vet render, track.json.gz (state + box x,y,w,h), ảnh trước/sau, sheet
    tt = {r["vet"]: r["trang_thai"] for r in conn.execute("SELECT vet, trang_thai FROM tl_vet WHERE video_id=?", (kq["video_log_id"],))}
    assert tt and set(tt.values()) == {"render"}
    track = json.loads(gzip.open(hang["duong_dan_track"], "rt", encoding="utf-8").read())
    assert any(e.get("state") in ("detected", "filled") and None not in (e.get("x"), e.get("y"), e.get("w"), e.get("h")) for e in track[0])
    for cot in ("duong_dan_truoc", "duong_dan_sau", "duong_dan_sheet"):
        assert hang[cot] and Path(hang[cot]).exists(), cot
    # soi_nhanh.chon_khung đủ 3 khung trên output render_qd, đọc được từ file ra
    ch = soi_nhanh.chon_khung(track, tt, "render", hang["so_khung"], hang["kho"])
    assert len(ch) == 3 and all(c["ban"] == "ra" and c["cat"] for c in ch)
    cap = cv2.VideoCapture(kq["dau_ra"])
    for c in ch:
        cap.set(cv2.CAP_PROP_POS_FRAMES, c["khung"])
        assert cap.read()[0]


@pytestmark_ff
def test_bat_render_qd_khac_v2_o_vung_logo(monkeypatch, tmp_path):
    kq_qd, _, _ = _chay(monkeypatch, tmp_path, "bat", _best_json(BEST_HO1), "qd")
    kq_tat, _, _ = _chay(monkeypatch, tmp_path, "tat", {}, "tat")
    assert Path(kq_qd["dau_ra"]).read_bytes() != Path(kq_tat["dau_ra"]).read_bytes()


@pytestmark_ff
def test_bong_tat_va_bat_roi_v2_dau_ra_byte_giong(monkeypatch, tmp_path):
    out = {}
    for ten, che, cot in (("tat", "tat", {}), ("bong", "bong", _best_json(BEST_HO1)),
                          ("bat_v2", "bat", {"qd_trang_thai": "khong_khop", "qd_giay": 1.0})):
        kq, _, _ = _chay(monkeypatch, tmp_path, che, cot, ten)
        out[ten] = Path(kq["dau_ra"]).read_bytes()
    assert out["tat"] == out["bong"] == out["bat_v2"]


@pytestmark_ff
def test_bat_render_loi_ffmpeg_roi_v2_sach(monkeypatch, tmp_path):
    hong, mo, dem = _ffmpeg_hong(tmp_path), render.mo_ong_ffmpeg, []

    def mo_ong(ff, *a, **k):  # lần 1 (render qd) dùng ffmpeg giả hỏng; lần 2 (v2) ffmpeg thật
        dem.append(1)
        return mo(hong if len(dem) == 1 else ff, *a, **k)
    monkeypatch.setattr(render, "mo_ong_ffmpeg", mo_ong)
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bat", _best_json(BEST_HO1), "loi")
    assert len(dem) == 2 and kq["trang_thai"] == "render" and cv2.VideoCapture(kq["dau_ra"]).isOpened()
    # trạng thái NHẬN giữ khop (R6 đếm), lỗi render chỉ ở qd_ly_do
    assert (hang["qd_quyet_dinh"], hang["qd_trang_thai"]) == ("v2", "khop") and hang["qd_ly_do"].startswith("loi_render") and "ffmpeg" in hang["qd_ly_do"]


@pytestmark_ff
def test_bat_render_qd_ma_loi_v2_khong_render_van_ve_quy_dao(monkeypatch, tmp_path):
    """User chốt 08/12: lõi v2 trượt (job 21 v156/v159) mà quỹ đạo đã khớp ⇒ quỹ đạo tự vẽ, video ra `render`."""
    from tiktok_music_downloader.thay_logo.duong_ong import KetQuaVideo
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: KetQuaVideo(vet=[], so_box=0, so_cum=0))
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bat", _best_json(BEST_HO1), "tk")
    assert kq["trang_thai"] == "render" and kq["dau_ra"] and cv2.VideoCapture(kq["dau_ra"]).isOpened()
    assert (hang["qd_quyet_dinh"], hang["qd_ly_do"]) == ("render_qd", "khong_can_v2")
    assert json.loads(hang["qd_logo_da_thay"])["khung_thay"] > 0


@pytestmark_ff
def test_bat_v2_khong_render_va_qd_loi_ve_cho_nguoi(monkeypatch, tmp_path):
    """v2 trượt VÀ render quỹ đạo lỗi ⇒ chờ người, không file ra; lý do lỗi render giữ ở qd_ly_do."""
    from tiktok_music_downloader.thay_logo.duong_ong import KetQuaVideo
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: KetQuaVideo(vet=[], so_box=0, so_cum=0))
    def hong(*a, **k):
        raise RuntimeError("ffmpeg hỏng")
    monkeypatch.setattr(render, "mo_ong_ffmpeg", hong)
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bat", _best_json(BEST_HO1), "tk2")
    assert kq["trang_thai"] == "cho_nguoi" and not (tmp_path / "ra_tk2.mp4").exists()
    assert hang["qd_quyet_dinh"] == "v2" and hang["qd_ly_do"].startswith("loi_render")


@pytestmark_ff
def test_bat_qua_ngan_sach_giua_vong_roi_v2(monkeypatch, tmp_path):
    goi = []
    monkeypatch.setattr(xu_ly_video, "_con_lai_qd", lambda gv, dq: goi.append(1) or (1000.0 if len(goi) == 1 else 0.0))
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bat", _best_json(BEST_HO1), "ns")
    assert kq["trang_thai"] == "render" and (hang["qd_quyet_dinh"], hang["qd_ly_do"]) == ("v2", "qua_ngan_sach")
    assert sorted(p.name for p in tmp_path.iterdir() if p.suffix == ".mp4") == ["goc.mp4", "ra_ns.mp4"]


@pytestmark_ff
def test_bat_a4_khong_bao_gio_toi_render(monkeypatch, tmp_path):
    best = {**BEST_HO1, "logo": "icon_A4", "muc": "icon_A4", "quy_dao": "elip_a4", "bien_the": "elip_a4"}
    monkeypatch.setattr(RQ, "render_quy_dao", lambda *a, **k: pytest.fail("A4 không được render"))
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bat", _best_json(best), "a4")
    assert kq["trang_thai"] == "cho_nguoi" and kq["dau_ra"] is None and hang["qd_quyet_dinh"] == "cho_nguoi"


# ---------------------------------------------------------------- hồi quy ngoài repo (bỏ qua khi vắng)
REF = Path("/Volumes/DevSSD/offload/thay-logo-ref-261130")
CA_DEV = [("ho1", REF / "goc" / "v10.mp4"), ("icon_A3", REF / "test-261201" / "goc" / "A3.mp4"), ("icon_A67_B3", REF / "test-B" / "goc" / "B3.mp4")]
NGUONG = {"ho1": (6.0, 0.3), "icon_A3": (8.0, 0.3), "icon_A67_B3": (9.9, 0.3)}
# (lệch sáng lõi p95 tối đa, giữ vân p5 tối thiểu) — ngưỡng v7; B3 = max v7 (9,82: p95 v7 8,0 nhưng bảng k hiện dần ở 10 khung đầu là số 1 video, p95 cục bộ nhảy tới 9,0)


@pytest.mark.parametrize("muc,video", CA_DEV, ids=[m for m, _ in CA_DEV])
def test_hoi_quy_v7_ca_dev(muc, video):
    if not video.exists():
        pytest.skip(f"vắng {video}")
    from tiktok_music_downloader.thay_logo.quy_dao import nhan
    from tiktok_music_downloader.thay_logo.quy_dao.go_va_de.can_tu_the import giu_van as gv, lech_sang_loi
    ch = quy_dao.chon_ket_qua(nhan.nhan(str(video))["ket"])
    assert ch["trang_thai"] == "khop" and ch["best"]["muc"] == muc, ch
    cap = cv2.VideoCapture(str(video))
    n, fps = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), cap.get(cv2.CAP_PROP_FPS)
    P = tu_the_khung(ch["best"], n, fps)
    ctx = RQ.BoiCanh(muc)
    ls, vv, i = [], [], 0
    while i < min(n, 480):
        ok, f = cap.read()
        if not ok:
            break
        if np.all(np.isfinite(P[i])) and i % 2 == 0:
            gx, gy, gg = ctx.can(f, *P[i])
            k = RQ.k_khung(muc, i, fps)
            r, a, (y0, y1, x0, x1) = ctx.bd.go(f, gx, gy, gg, k, ctx.cfg["sm"])
            if k > 0.05 and y1 > y0:
                fc, rc, ak = f[y0:y1, x0:x1], r[y0:y1, x0:x1], a / k
                x = lech_sang_loi(fc, rc, ak, 0.99 * ctx.bd.AM)
                v = gv(fc, rc, ak, 0.99 * ctx.bd.AM)
                ls += [abs(x[0])] if x else []
                vv += [v] if v is not None else []
        i += 1
    assert len(ls) >= 5, "không đủ khung nền phẳng để đo"
    assert np.percentile(ls, 95) <= NGUONG[muc][0] and (not vv or np.percentile(vv, 5) >= NGUONG[muc][1]), (np.percentile(ls, 95), np.percentile(vv, 5))


def _v2_mot_vet_render_mot_vet_cho():
    """Lõi v2 ra 1 vết lẻ render (chữ đứng yên, như job 21 v159 "app:Rythmix") + 1 vết chờ người ⇒ video v2 không `render` trọn."""
    from tiktok_music_downloader.thay_logo.duong_ong import KetQuaVet, KetQuaVideo
    kr = [{"frame": i, "x": 2, "y": 2, "w": 12, "h": 8, "state": "detected"} for i in range(30)]
    return KetQuaVideo(vet=[KetQuaVet("render", 1, track=kr, khung_render=kr), KetQuaVet("cho_nguoi", 1, ly_do="x")], so_box=2, so_cum=2)


@pytestmark_ff
def test_bat_render_qd_de_them_vet_v2_le_da_render(monkeypatch, tmp_path):
    """v2 có vết lẻ đã render mà video không render trọn ⇒ quỹ đạo tự vẽ RỒI đè thêm vết v2 lên đầu ra (trước đây vết bị bỏ)."""
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: _v2_mot_vet_render_mot_vet_cho())
    goi, that = [], render.render_video
    monkeypatch.setattr(render, "render_video", lambda vao, khung, ra, *a, **k: (goi.append((vao, ra, len(khung))), that(vao, khung, ra, *a, **k))[1])
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bat", _best_json(BEST_HO1), "them")
    assert kq["trang_thai"] == "render" and (hang["qd_quyet_dinh"], hang["qd_ly_do"]) == ("render_qd", "khong_can_v2")
    assert len(goi) == 1 and goi[0][0].endswith(".qd.mp4") and goi[0][1] == kq["dau_ra"] and goi[0][2] == 30
    assert cv2.VideoCapture(kq["dau_ra"]).isOpened() and not Path(goi[0][0]).exists()


@pytestmark_ff
def test_bat_render_qd_de_them_loi_giu_dau_ra_quy_dao(monkeypatch, tmp_path):
    """Đè thêm vết v2 lỗi ⇒ giữ nguyên đầu ra quỹ đạo, video vẫn `render`."""
    monkeypatch.setattr(xu_ly_video, "chay_loi", lambda *a, **k: _v2_mot_vet_render_mot_vet_cho())
    def hong(*a, **k):
        raise RuntimeError("ffmpeg hỏng")
    monkeypatch.setattr(render, "render_video", hong)
    kq, hang, _ = _chay(monkeypatch, tmp_path, "bat", _best_json(BEST_HO1), "them_loi")
    assert kq["trang_thai"] == "render" and cv2.VideoCapture(kq["dau_ra"]).isOpened()
    assert not Path(kq["dau_ra"]).with_suffix(".qd.mp4").exists()
