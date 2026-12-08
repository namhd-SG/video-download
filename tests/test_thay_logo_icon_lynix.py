"""Mục quỹ đạo `icon_lynix` (icon Lynix đỏ mờ ~72 px, 61/100/81 07/12): đường dội tường kiểu DVD theo số khung, màn kết 5 s cuối KHÔNG thay,
miền đo tới khung 680 (ngoài ⇒ từ chối video), nhận bỏ màn kết khi chấm z, cổng nội dung riêng (96 khung, k_hat 0,4–1,4, kênh Y/Cr/Cb ≥ 0,1/0,5/0, Cr ≥ 0,6·Y, cận trên, ranh màn kết đúng chỗ)."""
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


RANH_THAT = {61: dict(e=681, m=150, n_than=12, k_than=1.341, n_ket=12, k_ket=0.019),
             100: dict(e=407, m=150, n_than=12, k_than=0.846, n_ket=12, k_ket=0.103),
             81: dict(e=387, m=150, n_than=12, k_than=1.411, n_ket=12, k_ket=0.006)}


def test_cong_noi_dung_icon_lynix():
    """Số đo thật 07/12 (do_noi_dung, gộp 96 khung): 61/100/81 đạt; kênh đổi dấu, k_hat thấp (nền không logo), logo đậm hơn, NaN ⇒ không đạt."""
    goc = dict(n_khung=96, r_loi=0.7, r_mau=0.7, co_mau=True, muc_do=MUC)
    that = {61: (0.773, [0.743, 0.94, 0.453]), 100: (0.719, [0.637, 0.999, 0.82]), 81: (0.67, [0.595, 0.962, 0.234])}
    for v, (k, kk) in that.items():
        assert knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk, "ranh_ket": RANH_THAT[v]}), v
    rk = RANH_THAT[61]
    khong = {"kenh_doi_dau": (0.8, [1.0, 1.2, -0.3]), "k_thap": (0.2, [0.3, 0.4, 0.2]), "dam_x2": (2.0, [2.1, 1.9, 2.0]),
             "kenh_vuot": (1.2, [2.5, 1.0, 1.0]), "k_hat_vuot": (1.8, [1.8, 1.7, 1.9]), "nan": (float("nan"), [1.0, 1.0, 1.0]), "thieu_kenh": (1.0, [1.0, 1.0])}
    for ten, (k, kk) in khong.items():
        assert not knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk, "ranh_ket": rk}), ten
    assert not knd.dat_noi_dung({**goc, "k_hat": 1.0, "k_kenh": [1.0, 1.0, 1.0], "r_loi": float("nan"), "ranh_ket": rk})
    # icon_xanh_la giữ luật cũ: kênh 0,3 vẫn không đạt (cận kênh = K_HAT_MIN 0,6), không cần ranh màn kết
    assert not knd.dat_noi_dung({**goc, "muc_do": "icon_xanh_la", "k_hat": 1.0, "k_kenh": [1.0, 1.0, 0.3]})
    assert knd.dat_noi_dung({**goc, "muc_do": "icon_xanh_la", "k_hat": 1.0, "k_kenh": [1.0, 1.0, 0.9]})


# agy R1b Q2: logo lạ bay CÙNG đường (ghép tổng hợp lên goc/v15, v25; do 96 khung, 07/12 lane plans-b5). Mọi ca phải KHÔNG đạt.
BIEN_THE_LOT_R1B = {
    "v15_desat_S0.4_a2.0": (1.458, [1.608, 0.343, 0.124]), "v25_desat_S0.4_a2.0": (1.315, [1.843, 0.273, 0.167]),
    "v15_desat_S0.5_a1.5": (1.148, [1.245, 0.426, 0.245]), "v25_desat_S0.5_a1.5": (1.058, [1.382, 0.421, 0.325]),
    "v15_desat_S0.5_a2.0": (1.545, [1.67, 0.609, 0.413]), "v25_desat_S0.5_a2.0": (1.421, [1.857, 0.562, 0.459]),
    "v15_dark_V0.5_a2.0": (1.96, [2.141, 0.606, 0.418]), "v25_dark_V0.5_a2.0": (1.051, [1.303, 0.556, 0.473]),
    "v15_desat_S0.6_a1.5": (1.214, [1.293, 0.625, 0.464]), "v25_desat_S0.6_a1.5": (1.141, [1.398, 0.636, 0.549]),
    "v15_alpha_a1.5": (1.473, [1.481, 1.421, 1.334]), "v25_alpha_a1.5": (1.462, [1.446, 1.501, 1.433]),
    "v15_hue_-15": (0.948, [0.966, 0.869, -0.299]), "v25_hue_-15": (0.901, [0.932, 0.955, -0.185]),
    "v15_hue_+25": (0.836, [0.873, 0.478, 1.974]), "v25_hue_+25": (0.846, [0.922, 0.536, 2.09]),
    "v15_desat_S0.3": (0.664, [0.757, -0.023, -0.199]),
}


@pytest.mark.parametrize("ten", sorted(BIEN_THE_LOT_R1B))
def test_cong_lynix_chan_logo_nhat_toi_lech_sac(ten):
    k, kk = BIEN_THE_LOT_R1B[ten]
    so = dict(n_khung=96, r_loi=0.7, r_mau=0.7, co_mau=True, muc_do=MUC, k_hat=k, k_kenh=kk, ranh_ket=RANH_THAT[61])
    assert not knd.dat_noi_dung(so)


def test_cong_lynix_duong_ghep_logo_that_dat():
    """Biên dương thật tổng hợp (39 nền goc/v* ghép logo thật, 96 khung): k_hat 0,92–1,26, kênh ≤ 1,42, Cr ≥ 0,88, Cr/Y ≥ 0,68 ⇒ đạt."""
    goc = dict(n_khung=96, r_loi=0.7, r_mau=0.7, co_mau=True, muc_do=MUC, ranh_ket=RANH_THAT[61])
    for k, kk in [(0.92, [0.95, 0.9, 0.3]), (1.258, [1.3, 1.0, 1.418]), (1.0, [1.3, 0.885, 0.0])]:
        assert knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk}), (k, kk)


# agy R1b Q1: ranh màn kết lệch (clip dựng từ 61/81 bằng ffmpeg, do_noi_dung 07/12): A1 bỏ màn kết, A2 màn kết 2 s, B1/B2 màn kết 7 s.
RANH_LECH = {"A1_khong_man_ket": dict(e=531, m=150, n_than=12, k_than=0.923, n_ket=12, k_ket=0.988),
             "A2_man_ket_2s": dict(e=591, m=150, n_than=12, k_than=0.546, n_ket=12, k_ket=0.67),
             "B1_81_man_ket_7s": dict(e=447, m=150, n_than=12, k_than=-1.156, n_ket=12, k_ket=-0.012),
             "B2_61_man_ket_7s": dict(e=560, m=150, n_than=12, k_than=0.011, n_ket=12, k_ket=0.005)}


@pytest.mark.parametrize("ten", sorted(RANH_LECH))
def test_ranh_man_ket_lech_khong_dat(ten):
    so = dict(n_khung=96, r_loi=0.7, r_mau=0.7, co_mau=True, muc_do=MUC, k_hat=0.78, k_kenh=[0.71, 0.99, 0.82], ranh_ket=RANH_LECH[ten])
    assert not knd.dat_ranh_ket(RANH_LECH[ten]) and not knd.dat_noi_dung(so)


@pytest.mark.parametrize("rk", [None, {}, dict(RANH_THAT[61], n_than=4), dict(RANH_THAT[61], n_ket=0), dict(RANH_THAT[61], k_ket=None),
                                dict(RANH_THAT[61], k_than=float("nan")), dict(RANH_THAT[61], k_ket=float("inf"))])
def test_ranh_man_ket_thieu_so_khong_dat(rk):
    assert not knd.dat_ranh_ket(rk)


def test_ranh_man_ket_that_dat():
    assert all(knd.dat_ranh_ket(v) for v in RANH_THAT.values())


@pytest.mark.parametrize("n,fps,pha", [(831, 30.0, 0), (557, 30.0, 0), (160, 30.0, 0), (1662, 60.0, 0), (801, 30.0, 30)])
def test_do_ranh_ket_chon_dung_khung_va_tu_the_ngoai_suy(monkeypatch, n, fps, pha):
    """Thân = 12 khung bước 2 ngay trước e = n − m, màn kết = 12 khung từ e (cắt ở n, cắt ở 0); tư thế = công thức dội tường không cắt k_max."""
    from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import so_khung_ket, tu_the_ngoai_suy
    best = {**BEST, "pha": pha}
    m = so_khung_ket(best, fps)
    assert m == round(5 * fps)
    goi = []
    monkeypatch.setattr(knd, "_doc_khung", lambda cap, ctx, cs, p, ks: (goi.append((list(cs), p)), ([], [], []))[1])
    monkeypatch.setattr(knd, "do_tren_khung", lambda fr, ctx, pc, kk: {"n_khung": 0})
    rk = knd._do_ranh_ket(None, None, best, n, fps, m, tu_the_ngoai_suy)
    e = n - m
    than, ket = goi[0][0], goi[1][0]
    assert than == [i for i in range(e - 2, e - 26, -2) if i >= 0] and ket == [i for i in range(e, min(n, e + 24), 2)]
    t = np.array(ket, float) * (30.0 / fps) + pha
    assert np.allclose([goi[1][1][i] for i in ket], TV.icon_lynix_tai(t)) and np.isfinite(TV.icon_lynix_tai(t)).all()
    assert rk["e"] == e and not knd.dat_ranh_ket(rk)


def test_ngoai_suy_trung_bang_trong_mien_do():
    b = TV.icon_lynix()
    k = np.arange(681)
    assert np.allclose(TV.icon_lynix_tai(k), b[:681])


def test_lynix_chan_luon_bat_ke_co(monkeypatch):
    """Cổng không đạt ⇒ icon_lynix luôn `lech_noi_dung` (kể cả cờ THAY_LOGO_CHAN_NOI_DUNG tắt); icon_xanh_la theo cờ như cũ."""
    import tiktok_music_downloader.thay_logo.quy_dao.kiem_noi_dung as K
    monkeypatch.delenv(quy_dao.TEN_CO_CHAN, raising=False)
    monkeypatch.setattr(K, "do_noi_dung", lambda video, best: {"n_khung": 0})
    for muc, tt in ((MUC, "lech_noi_dung"), ("icon_xanh_la", "khop")):
        cot = {"qd_trang_thai": "khop"}
        quy_dao.kiem_noi_dung_khop("x.mp4", {**BEST, "muc": muc}, cot)
        assert cot["qd_trang_thai"] == tt and json.loads(cot["qd_noi_dung"])["dat"] is False, muc


@pytest.mark.skipif(FF is None, reason="không có ffmpeg")
def test_render_lech_so_khung_khai_bao_bo_ban_ra(tmp_path, monkeypatch):
    """CAP_PROP_FRAME_COUNT khai 205 nhưng đọc được 200 ⇒ ranh màn kết không tin được ⇒ ValueError, không để lại bản ra."""
    from tiktok_music_downloader.thay_logo.quy_dao import render_quy_dao as RQ
    _ghi_clip(tmp_path / "g.mp4", n=200)
    goc_cap = RQ.cv2.VideoCapture

    class CapLech:
        def __init__(self, *a):
            self.c = goc_cap(*a)

        def get(self, p):
            return self.c.get(p) + (5 if p == cv2.CAP_PROP_FRAME_COUNT else 0)

        def __getattr__(self, k):
            return getattr(self.c, k)
    monkeypatch.setattr(RQ.cv2, "VideoCapture", CapLech)
    ra = tmp_path / "ra.mp4"
    with pytest.raises(ValueError, match="khung"):
        RQ.render_quy_dao(str(tmp_path / "g.mp4"), str(ra), FF, BEST)
    assert not ra.exists()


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


@pytest.mark.parametrize("ten,k,kk", [("Cr_yeu_ti_le_dat", 0.5, [0.45, 0.35, 0.5]), ("Y_gan_0", 0.6, [0.05, 0.9, 0.5])])
def test_cong_lynix_can_duoi_tung_kenh(ten, k, kk):
    """Cận dưới riêng từng kênh vẫn chặn khi tỉ lệ Cr/Y đạt: Cr < 0,5 hoặc Y < 0,1 ⇒ không đạt."""
    so = dict(n_khung=96, r_loi=0.7, r_mau=0.7, co_mau=True, muc_do=MUC, k_hat=k, k_kenh=kk, ranh_ket=RANH_THAT[61])
    assert not knd.dat_noi_dung(so), ten


def test_do_ranh_ket_cat_o_cuoi_video(monkeypatch):
    """Màn kết ngắn (m < 22 khung) ⇒ khung màn kết không vượt n."""
    from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_ngoai_suy
    goi = []
    monkeypatch.setattr(knd, "_doc_khung", lambda cap, ctx, cs, p, ks: (goi.append(list(cs)), ([], [], []))[1])
    monkeypatch.setattr(knd, "do_tren_khung", lambda fr, ctx, pc, kk: {"n_khung": 0})
    knd._do_ranh_ket(None, None, BEST, 300, 30.0, 10, tu_the_ngoai_suy)
    assert goi[1] == [290, 292, 294, 296, 298]


def test_do_noi_dung_lynix_do_96_khung(tmp_path, monkeypatch):
    """Lynix đo trên 96 khung (12 khung ⇒ 81 đạt chỉ ~54% theo bộ khung, agy R1b Q2); mục khác giữ SO_KHUNG_DO."""
    _ghi_clip(tmp_path / "g.mp4", n=200)
    so_khung = []
    monkeypatch.setattr(knd, "chon_khung", lambda poses, ks, n, sk=knd.SO_KHUNG_DO: (so_khung.append(sk), [])[1])
    so = knd.do_noi_dung(str(tmp_path / "g.mp4"), BEST)
    assert so_khung == [96] and "ranh_ket" in so and so["muc_do"] == MUC
