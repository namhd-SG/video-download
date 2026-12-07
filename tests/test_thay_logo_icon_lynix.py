"""Mục quỹ đạo `icon_lynix` (icon Lynix đỏ mờ ~72 px, 61/100/81 07/12): đường dội tường kiểu DVD theo số khung, màn kết 5 s cuối KHÔNG thay,
miền đo tới khung 680 (ngoài ⇒ từ chối video), nhận bỏ màn kết khi chấm z, cổng nội dung riêng (k_hat ≥ 0,4, kênh không đổi dấu, cận trên)."""
import json

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

from test_thay_logo_render_quy_dao import FF, _ghi_clip  # noqa: E402
from tiktok_music_downloader.thay_logo import quy_dao  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import anh_thu as AT  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import kiem_noi_dung as knd  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import nhan as NH  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import quyet_dinh as qdb  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import thu_vien as TV  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de import nap  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de.logo_moi import canh_phu  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_khung  # noqa: E402

MUC = "icon_lynix"
BEST = {"logo": MUC, "muc": MUC, "quy_dao": MUC, "bien_the": MUC, "quay": "+1", "pha": 0, "z": 30.0, "max": 0.3}


def test_cau_hinh_allowlist_bat_cho_phep_va_render():
    c = quy_dao.CAU_HINH[MUC]
    assert (c["loai"], c["duc"], c["cho_phep_bat"], c["goc_bu"]) == ("mo", 0.3, True, 0.0)
    assert c["canh_moi"] >= canh_phu(72)  # vùng đục logo mới phủ hết ô cũ ~72 px
    assert MUC in quy_dao.ALLOWLIST and MUC in qdb.BAT_CHO_PHEP and MUC in nap.MUC_RENDER
    r = qdb.quyet_dinh_bat("khop", {"logo": MUC, "quy_dao": MUC}, con_lai_giay=300.0, giay_video=20.0, co_render_qd=True)
    assert (r.quyet_dinh, r.ly_do) == ("render_qd", "khop")


def test_bang_doi_tuong_khop_so_do_va_nan_sau_mien_do():
    b = TV.icon_lynix()
    d = json.loads((TV.THU_MUC / "icon_lynix_pose.json").read_text(encoding="utf-8"))
    km = d["k_max"]
    assert b.shape == (d["nb"], 3) and np.isfinite(b[:km + 1]).all() and np.isnan(b[km + 1:]).all() and not np.any(b[:km + 1, 2])
    # x0 khớp được nằm 0,45 px ngoài tường phải ⇒ khung 0 phản xạ vào trong (đúng công thức khop_doi_tuong.py)
    assert b[0, :2] == pytest.approx((min(d["x0"], 2 * d["x_max"] - d["x0"]), d["y0"]), abs=1e-6)
    assert b[1, :2] == pytest.approx((d["x0"] - d["vx"], d["y0"] - d["vy"]), abs=1e-6)  # đi chiều âm trước
    assert (b[:km + 1, 0].min(), b[:km + 1, 0].max()) == pytest.approx((d["x_min"], d["x_max"]), abs=d["vx"])  # dội đủ 2 tường
    assert (b[:km + 1, 1].min(), b[:km + 1, 1].max()) == pytest.approx((d["y_min"], d["y_max"]), abs=d["vy"])
    assert np.abs(np.diff(b[:km + 1, :2], axis=0)).max(0) == pytest.approx((d["vx"], d["vy"]), abs=1e-6)  # tốc độ không đổi
    assert MUC in TV.BANG_THO and MUC in TV.BANG_DUOI_KHONG_RO and TV.DUOI_KET_GIAY[MUC] == 5.0
    assert [x[0] for x in NH.bien_the() if x[1] == MUC] == [MUC]  # không nhịp đều, không co giãn


@pytest.mark.parametrize("n,fps", [(831, 30.0), (557, 30.0), (537, 30.0), (1110, 60.0)])
def test_man_ket_5s_cuoi_nan_phan_con_lai_huu_han(n, fps):
    p = tu_the_khung(BEST, n, fps)
    m = int(round(5.0 * fps))
    assert np.isnan(p[n - m:]).all() and np.isfinite(p[:n - m]).all()


@pytest.mark.parametrize("n,fps,pha", [(832, 30.0, 0), (1000, 30.0, 0), (700, 25.0, 0), (600, 30.0, 300), (150, 30.0, 0), (100, 30.0, 0)])
def test_tu_choi_khi_ngoai_mien_do_hoac_chi_co_man_ket(n, fps, pha):
    """Phần có logo vượt khung 680 đã đo (video dài, fps thấp, pha lệch) hoặc video ≤ 5 s (toàn màn kết) ⇒ ValueError ⇒ rơi v2."""
    with pytest.raises(ValueError):
        tu_the_khung({**BEST, "pha": pha}, n, fps)


def test_video_chi_co_man_ket_bao_ro_ly_do():
    with pytest.raises(ValueError, match="màn kết"):
        tu_the_khung(BEST, 150, 30.0)


def test_muc_khac_khong_bi_cat_duoi():
    b = {"logo": "icon_A3", "muc": "icon_A3", "quy_dao": "elip_5s", "bien_the": "elip_5s", "quay": "+1", "pha": 7}
    assert np.isfinite(tu_the_khung(b, 300, 30.0)).all()


def test_nhan_khong_cham_khung_man_ket(monkeypatch):
    """Khung mẫu nằm trong 5 s cuối ⇒ tư thế NaN cho icon_lynix (không pha loãng z); mục khác giữ nguyên."""
    n, fps = 400, 30.0
    ks = NH.chi_so_khung(n)
    KH = {k: np.zeros((1280, 720), np.float32) for k in ks}
    monkeypatch.setattr(NH, "lay_khung", lambda *a, **k: (dict(KH), n, fps))
    seen = {}
    goc = NH.tu_the

    def ghi(b, ks_qd, *a, **k):
        out = goc(b, ks_qd, *a, **k)
        seen[len(seen)] = out
        return out
    monkeypatch.setattr(NH, "tu_the", ghi)
    monkeypatch.setattr(NH, "ban_do", lambda H, mau, goc_: np.zeros((NH.NA, 640, 360), np.float32))
    NH.nhan("x.mp4")
    BT = NH.bien_the()
    P = {x[0]: seen[i] for i, x in enumerate(BT)}
    duoi = np.array(sorted(ks)) >= n - 150
    assert duoi.any()
    assert np.isnan(P[MUC][0, duoi]).all() and np.isfinite(P[MUC][0, ~duoi]).all()
    assert np.isfinite(P["elip_5s"][:, duoi, :2]).all()


def test_cong_noi_dung_icon_lynix():
    """Số đo thật 07/12 (gộp 12 khung): 61/100/81 đạt; kênh đổi dấu, k_hat thấp (nền không logo), logo đậm hơn, NaN ⇒ không đạt."""
    goc = dict(n_khung=12, r_loi=0.7, r_mau=0.7, co_mau=True, muc_do=MUC)
    that = {61: (1.001, [1.033, 0.881, 0.901]), 100: (0.989, [1.002, 0.963, 0.711]), 81: (0.529, [0.452, 0.841, 0.173])}
    for v, (k, kk) in that.items():
        assert knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk}), v
    khong = {"kenh_doi_dau": (0.8, [1.0, 1.2, -0.3]), "k_thap": (0.2, [0.3, 0.4, 0.2]), "dam_x2": (2.0, [2.1, 1.9, 2.0]),
             "kenh_vuot": (1.2, [2.5, 1.0, 1.0]), "k_hat_vuot": (1.8, [1.8, 1.7, 1.9]), "nan": (float("nan"), [1.0, 1.0, 1.0]), "thieu_kenh": (1.0, [1.0, 1.0])}
    for ten, (k, kk) in khong.items():
        assert not knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk}), ten
    assert not knd.dat_noi_dung({**goc, "k_hat": 1.0, "k_kenh": [1.0, 1.0, 1.0], "r_loi": float("nan")})
    # icon_xanh_la giữ luật cũ: kênh 0,3 vẫn không đạt (cận kênh = K_HAT_MIN 0,6)
    assert not knd.dat_noi_dung({**goc, "muc_do": "icon_xanh_la", "k_hat": 1.0, "k_kenh": [1.0, 1.0, 0.3]})


def test_nap_tai_nguyen_ban_do_va_logo_thu_vien():
    bd = nap.nap_ban_do(MUC)
    assert bd.S == 128 and bd.aC.shape == (128, 128, 3) and 0.1 < bd.AM < 0.35
    lg = TV.doc_logo()[MUC]
    assert lg["logo"] == MUC and lg["L0"].shape == lg["a"].shape == (128, 128)
    z = np.load(nap.THU_MUC_RENDER / f"bd_{MUC}.npz", allow_pickle=False)
    assert float(np.abs(lg["a"] - z["a"].mean(2)).max()) < 1e-6  # thư viện nhận khớp bản đồ render


@pytest.mark.skipif(FF is None, reason="không có ffmpeg")
def test_anh_thu_bo_man_ket(tmp_path, monkeypatch):
    """Clip 200 khung: 150 cuối là màn kết ⇒ ảnh thử chỉ lấy trong 50 khung đầu."""
    _ghi_clip(tmp_path / "g.mp4", n=200)
    da = []
    goc = AT.thay_khung
    monkeypatch.setattr(AT, "thay_khung", lambda f, p, ctx, k=1.0: (da.append(np.asarray(p, float)), goc(f, p, ctx, k))[1])
    kq = AT.anh_thu(str(tmp_path / "g.mp4"), BEST, tmp_path / "at")
    assert kq["qd_anh_thu_ly_do"] is None and da and all(np.isfinite(p).all() for p in da)
    chon = AT.chon_khung(MUC, tu_the_khung(BEST, 200, 30.0), 200, 30.0)
    assert chon and max(chon) < 50
