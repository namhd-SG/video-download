"""Mục quỹ đạo `icon_xanh_la` (icon vuông xanh lá mờ, 74/90/91 07/12): cấu hình, allowlist + BAT_CHO_PHEP, bảng tư thế theo số khung (không tuần hoàn),
nạp tài nguyên, quyết định `render_qd`, gỡ+đè trên khung tổng hợp (gồm sát mép), cổng nội dung (đạt khi có logo, không đạt khi nền trơn)."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

from tiktok_music_downloader.thay_logo import quy_dao  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import kiem_noi_dung as knd  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import nhan as NH  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import quyet_dinh as qdb  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import thu_vien as TV  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de import nap  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de.logo_moi import canh_phu  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.render_quy_dao import BoiCanh, thay_khung  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_khung  # noqa: E402

MUC = "icon_xanh_la"
BEST = {"logo": MUC, "muc": MUC, "quy_dao": MUC, "bien_the": MUC, "quay": "+1", "pha": 0}
GOC_BANG = {0: (57.5, 1222.5), 112: (662.5, 57.5), 183: (57.5, 57.5), 291: (662.5, 1222.5), 402: (662.5, 57.5), 507: (57.5, 1222.5)}


def test_cau_hinh_allowlist_bat_cho_phep_va_render():
    c = quy_dao.CAU_HINH[MUC]
    assert (c["loai"], c["duc"], c["cho_phep_bat"], c["goc_bu"]) == ("mo", 0.3, True, 0.0)
    assert c["canh_moi"] >= canh_phu(115)  # vùng đục logo mới phủ hết ô cũ 115 px
    assert MUC in quy_dao.ALLOWLIST and MUC in qdb.BAT_CHO_PHEP and MUC in nap.MUC_RENDER
    assert quy_dao.chon_ket_qua({"a": {"logo": MUC, "quy_dao": MUC, "z": 24.0, "max": 0.15}})["trang_thai"] == "khop"
    assert quy_dao.chon_ket_qua({"a": {"logo": MUC, "quy_dao": MUC, "z": 15.9, "max": 0.3}})["trang_thai"] == "khong_khop"
    assert quy_dao.chon_ket_qua({"a": {"logo": MUC, "quy_dao": MUC, "z": 40.0, "max": 0.09}})["trang_thai"] == "khong_khop"


def test_quyet_dinh_render_qd_cho_muc_moi_va_roi_v2_khi_khong_cho_phep(monkeypatch):
    kw = dict(con_lai_giay=300.0, giay_video=16.0, co_render_qd=True)
    r = qdb.quyet_dinh_bat("khop", {"logo": MUC, "quy_dao": MUC}, **kw)
    assert (r.quyet_dinh, r.ly_do) == ("render_qd", "khop")
    assert qdb.quyet_dinh_bat("lech_noi_dung", {"logo": MUC, "quy_dao": MUC}, **kw).quyet_dinh == "v2"
    monkeypatch.setattr(qdb, "BAT_CHO_PHEP", qdb.BAT_CHO_PHEP - {MUC})
    r = qdb.quyet_dinh_bat("khop", {"logo": MUC, "quy_dao": MUC}, **kw)
    assert (r.quyet_dinh, r.ly_do) == ("v2", "ngoai_bat_cho_phep")


def test_bang_tu_the_theo_so_khung_khong_tuan_hoan():
    b = TV.icon_xanh_la()
    assert b.shape == (900, 3) and not np.any(b[:508, 2]) and np.isfinite(b[:508]).all()
    for k, (x, y) in GOC_BANG.items():
        assert b[k, :2] == pytest.approx((x, y), abs=1e-6), k
    assert b[12, :2] == pytest.approx((122.3, 1097.7), abs=0.5)  # đo thật: (122,5; 1097,5)
    assert np.isnan(b[508:]).all()  # sau khung 507 không biết ⇒ NaN (không đoán, không lặp)
    q = {x.ten: x for x in TV.DANH_SACH}[MUC]
    assert (q.cac_muc, q.fps_goc) == ((MUC,), 30.0) and MUC in TV.BANG_THO


def test_bien_the_khong_co_nhip_deu_va_co_gian():
    ten = [x[0] for x in NH.bien_the() if x[1] == MUC]
    assert ten == [MUC]  # bảng thô như ho1: không "~deu", không "@0.87/@1.15"


def test_tu_the_khung_pha_0_va_doi_fps():
    p = tu_the_khung(BEST, 508, 30.0)  # khung cuối 507 = mốc cuối bảng ⇒ còn trong miền đo
    assert p[112, :2] == pytest.approx((662.5, 57.5), abs=1e-6) and np.isfinite(p).all()
    p60 = tu_the_khung(BEST, 1000, 60.0)  # 60 fps: khung 224 = giây 3,73 = khung 112 của 30 fps
    assert p60[224, :2] == pytest.approx((662.5, 57.5), abs=1e-6)
    assert p60[1, :2] == pytest.approx(0.5 * (p[0, :2] + p[1, :2]), abs=1e-6)  # nội suy tuyến tính khi chỉ số lẻ



@pytest.mark.parametrize("n,fps,pha", [(509, 30.0, 0), (600, 30.0, 0), (960, 30.0, 0), (1000, 30.0, 0), (479, 25.0, 0), (450, 30.0, 90), (1015, 60.0, 0)])
def test_tu_the_khung_tu_choi_khi_ngoai_mien_do(n, fps, pha):
    """agy R1b Q1: khung vượt T[-1]=507 (video dài, fps thấp, pha lệch) ⇒ ValueError, không bỏ qua NaN (lộ logo cũ mà báo xong)
    và không quấn vòng `% nb` (đè sai chỗ ở khung ≥ 900). ValueError ⇒ cổng nội dung không đạt + render rơi v2."""
    with pytest.raises(ValueError, match="ngoài miền"):
        tu_the_khung({**BEST, "pha": pha}, n, fps)


def test_tu_the_khung_ho1_van_giu_nan_la_logo_tat():
    """ho1 KHÔNG thuộc BANG_DUOI_KHONG_RO: NaN = logo tắt thật ⇒ không ném (giữ hành vi cũ)."""
    assert "ho1" not in TV.BANG_DUOI_KHONG_RO and MUC in TV.BANG_DUOI_KHONG_RO
    b = {"logo": "ho1", "muc": "ho1", "quy_dao": "ho1", "bien_the": "ho1", "quay": "+1", "pha": 0}
    assert tu_the_khung(b, 2000, 25.0).shape == (2000, 3)


def test_cong_noi_dung_icon_xanh_la_doi_k_hat_va_k_tung_kenh():
    """agy R1b/R2b Q2: logo cùng hình khác màu đạt r_loi/r_mau; k_hat gộp lọt vàng/lục lam ⇒ đòi k_hat VÀ k từng kênh (Y,Cr,Cb) ≥ 0,6.
    Số đo thật (v25 nền thật + 3 video prod, 07/12). Mục khác không bị ngưỡng k (giữ hành vi cũ)."""
    goc = dict(n_khung=12, r_loi=0.7, r_mau=0.5, co_mau=True, muc_do=MUC)
    gia = {"do": (-0.107, [1.096, -0.701, 0.566]), "xanh_duong": (-0.033, [0.578, 0.279, -1.708]), "xam": (0.234, [1.025, 0.111, -0.238]),
           "vang": (0.621, [1.905, -0.022, 1.352]), "luc_lam": (0.821, [1.704, 0.978, -0.637])}
    for ten, (k, kk) in gia.items():
        assert not knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk}), ten
    that = {74: (1.061, [1.111, 0.982, 0.994]), 90: (1.068, [1.219, 0.872, 1.223]), 91: (1.164, [1.509, 0.898, 0.923])}
    for v, (k, kk) in that.items():
        assert knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk}), v
    assert not knd.dat_noi_dung({**goc, "k_hat": 1.0})                     # thiếu k_kenh ⇒ không mở cửa
    assert not knd.dat_noi_dung({**goc, "k_kenh": [1.0, 1.0, 1.0]})       # thiếu k_hat ⇒ không mở cửa
    assert knd.dat_noi_dung({**goc, "k_hat": -0.07, "k_kenh": [1.0, -0.7, 0.5], "muc_do": "icon_A3"})
    # R3b: logo lạ đậm hơn (kể cả sai màu) vượt cận dưới ⇒ cận trên; NaN/inf không mở cửa
    dam = {"xanh_duc_x2": (1.972, [2.314, 1.862, 1.959]), "xanh_duc_x3": (2.958, [3.169, 2.889, 2.962]), "vang_x2.5": (1.776, [3.178, 0.939, 3.087]),
           "vang_dam_x3.5": (2.279, [4.048, 1.168, 4.205]), "xanh_chuoi_x2": (1.776, [2.812, 1.204, 2.565]), "xanh_ngoc_x2": (1.950, [2.052, 2.270, 0.796]),
           "xanh_nhat_x2": (1.459, [2.896, 1.181, 0.823]), "gan_xam_x3.5": (2.156, [5.059, 1.728, 0.658])}
    for ten, (k, kk) in dam.items():
        assert not knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk}), ten
    for k, kk in ((float("nan"), [1.0, 1.0, 1.0]), (1.0, [1.0, float("nan"), 1.0]), (float("inf"), [1.0, 1.0, 1.0]), (1.0, [1.0, 1.0])):
        assert not knd.dat_noi_dung({**goc, "k_hat": k, "k_kenh": kk})
    assert knd.dat_noi_dung({**goc, "k_hat": 1.144, "k_kenh": [1.812, 1.044, 1.132]})  # biên trên dương thật (38 nền goc/v*)


def test_do_tren_khung_tra_k_tung_kenh():
    ctx = BoiCanh(MUC)
    cs = [(150 + 40 * i, 300 + 60 * i) for i in range(8)]
    frames = [_khung_co_logo(ctx.bd, cx, cy, seed=i)[0] for i, (cx, cy) in enumerate(cs)]
    so = knd.do_tren_khung(frames, ctx, [(float(cx), float(cy), 0.0) for cx, cy in cs], [1.0] * 8)
    assert len(so["k_kenh"]) == 3 and min(so["k_kenh"]) >= knd.K_HAT_MIN[MUC]


def test_nap_tai_nguyen_ban_do_va_logo_thu_vien():
    bd = nap.nap_ban_do(MUC)
    assert bd.S == 128 and bd.aC.shape == (128, 128, 3) and 0.15 < bd.AM < 0.35
    lg = TV.doc_logo()[MUC]
    assert lg["logo"] == MUC and lg["L0"].shape == lg["L1"].shape == lg["a"].shape == (128, 128)
    assert float(np.abs(lg["L1"] - lg["L0"]).max()) > 100  # logo bán trong suốt: L0 ≠ L1 (nền đen vs trắng)
    z = np.load(nap.THU_MUC_RENDER / f"bd_{MUC}.npz", allow_pickle=False)
    assert float(np.abs(lg["a"] - z["a"].mean(2)).max()) < 1e-6  # thư viện nhận khớp bản đồ render


def _khung_co_logo(bd, cx, cy, W=720, H=1280, seed=3):
    """(J có logo cũ, I nền): nền mượt + nhiễu nhẹ; J = aC + (1−a)·I đặt tâm (cx,cy) (đúng mô hình trộn). Tâm nguyên để ô khớp từng điểm ảnh."""
    r = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    I = np.stack([60 + 0.05 * x, 90 + 0.03 * y, 110 + 0.02 * (x + y)], -1) + r.normal(0, 2, (H, W, 3)).astype(np.float32)
    I = I.clip(0, 255)
    J, S = I.copy(), bd.S
    x0, y0 = int(cx) - S // 2, int(cy) - S // 2
    ys, xs = slice(max(y0, 0), min(y0 + S, H)), slice(max(x0, 0), min(x0 + S, W))
    a = np.asarray(bd.a0)[..., None]
    sub = (slice(ys.start - y0, ys.stop - y0), slice(xs.start - x0, xs.stop - x0))
    J[ys, xs] = bd.aC[sub] + (1 - a[sub]) * I[ys, xs]
    return J.clip(0, 255).astype(np.uint8), I.astype(np.uint8)


@pytest.mark.parametrize("cx,cy", [(300, 600), (662, 58), (58, 1222)])  # giữa khung + sát mép trên-phải / dưới-trái (đường bay chạm mép)
def test_go_va_de_giam_manh_logo_cu_ke_ca_sat_mep(cx, cy):
    ctx = BoiCanh(MUC)
    J, I = _khung_co_logo(ctx.bd, cx, cy)
    out, rois = thay_khung(J, (float(cx), float(cy), 0.0), ctx)
    assert rois, "phải đụng ROI"
    S = ctx.bd.S
    m = np.zeros(J.shape[:2], bool)
    m[max(cy - 40, 0):cy + 40, max(cx - 40, 0):cx + 40] = True  # lõi
    truoc = float(np.abs(J.astype(np.float32) - I)[m].mean())
    r, _a, _roi = ctx.bd.go(J, float(cx), float(cy), 0.0, 1.0, ctx.cfg["sm"])  # chỉ gỡ (không đè logo mới)
    sau = float(np.abs(r.astype(np.float32) - I)[m].mean())
    assert truoc > 8 and sau < 0.35 * truoc, (truoc, sau)
    y0, x0 = max(cy - S, 0), max(cx - S, 0)
    xa = np.ones(J.shape[:2], bool)
    xa[max(cy - 160, 0):cy + 160, max(cx - 160, 0):cx + 160] = False  # xa ROI: giữ nguyên từng điểm ảnh
    assert np.array_equal(out[xa], J[xa])


def test_khung_ngoai_duong_bay_giu_nguyen():
    ctx = BoiCanh(MUC)
    J, _ = _khung_co_logo(ctx.bd, 300, 600)
    out, rois = thay_khung(J, (np.nan, np.nan, np.nan), ctx)  # sau khung 507: NaN ⇒ không đổi
    assert rois == [] and np.array_equal(out, J)


def test_cong_noi_dung_dat_khi_co_logo_va_khong_khi_nen_tron():
    ctx = BoiCanh(MUC)
    cs = [(150 + 40 * i, 300 + 60 * i) for i in range(8)]
    frames_co = [_khung_co_logo(ctx.bd, cx, cy, seed=i)[0] for i, (cx, cy) in enumerate(cs)]
    frames_khong = [_khung_co_logo(ctx.bd, cx, cy, seed=i)[1] for i, (cx, cy) in enumerate(cs)]
    poses = [(float(cx), float(cy), 0.0) for cx, cy in cs]
    so = knd.do_tren_khung(frames_co, ctx, poses, [1.0] * 8)
    assert so["r_loi"] >= 0.8 and so["r_mau"] >= 0.8 and knd.dat_noi_dung({**so, "n_khung": so["n_khung"]})
    so0 = knd.do_tren_khung(frames_khong, ctx, poses, [1.0] * 8)
    assert so0["r_loi"] < knd.R_LOI_MIN and not knd.dat_noi_dung(so0)  # r có dấu: nền dốc cố định cho r âm
