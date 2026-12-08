"""Mục quỹ đạo `icon_p_tim` (chữ P tím 64×82 px, đục 0,6–0,8, 82/83 08/12): dội tường kiểu DVD nhảy BẬC không đều ⇒ bảng ĐO THÔ từng khung
0..293 (cùng pha 82/83), ngoài miền đo ⇒ từ chối video, không màn kết, cổng nội dung riêng luôn chặn (k_hat 0,6–1,4, Y 0,75–2,0, Cr/Cb 0,75–1,3)."""
import json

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
from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_khung  # noqa: E402

MUC = "icon_p_tim"
BEST = {"logo": MUC, "muc": MUC, "quy_dao": MUC, "bien_the": MUC, "quay": "+1", "pha": 0, "z": 30.0, "max": 0.3}
GOC = dict(n_khung=12, r_loi=0.97, r_mau=0.98, co_mau=True, muc_do=MUC)


def test_cau_hinh_allowlist_bat_cho_phep_va_render():
    c = quy_dao.CAU_HINH[MUC]
    assert (c["loai"], c["duc"], c["cho_phep_bat"], c["goc_bu"]) == ("mo", 0.3, True, 0.0)
    assert c["canh_moi"] >= canh_phu(82)  # vùng đục logo mới phủ hết chữ P cao 82 px
    assert MUC in quy_dao.ALLOWLIST and MUC in qdb.BAT_CHO_PHEP and MUC in nap.MUC_RENDER and MUC in quy_dao.MUC_CHAN_LUON
    r = qdb.quyet_dinh_bat("khop", {"logo": MUC, "quy_dao": MUC}, con_lai_giay=300.0, giay_video=10.0, co_render_qd=True)
    assert (r.quyet_dinh, r.ly_do) == ("render_qd", "khop")


def test_bang_tho_tung_khung_luoi_bac_va_nan_sau_mien_do():
    b = TV.icon_p_tim()
    d = json.loads((TV.THU_MUC / "icon_p_tim_pose.json").read_text(encoding="utf-8"))
    n = len(d["T"])
    assert n == 294 and d["T"] == list(range(n)) and b.shape == (d["nb"], 3)
    assert np.isfinite(b[:n]).all() and np.isnan(b[n:]).all() and not np.any(b[:n, 2])
    assert b[:n, :2] == pytest.approx(np.array(d["diem"], float))  # mốc = mọi khung ⇒ không nội suy
    # nhảy bậc: mỗi khung dời 0–2 bậc (8 px ngang; khung đo 1 video/cửa sổ hẹp lệch lưới ≤ 2 px); chữ P nằm trọn trong khung 720×1280
    dx = np.abs(np.diff(b[:n, 0]))
    assert dx.max() <= 18 and (b[:n, 0] >= 32).all() and (b[:n, 0] <= 688).all() and (b[:n, 1] >= 41).all() and (b[:n, 1] <= 1239).all()
    assert MUC in TV.BANG_THO and MUC in TV.BANG_DUOI_KHONG_RO and MUC not in TV.DUOI_KET_GIAY
    assert [x[0] for x in NH.bien_the() if x[1] == MUC] == [MUC]  # không nhịp đều, không co giãn


def test_bang_xanh_la_khong_doi_sau_tach_ham_gap_khuc():
    b = TV.icon_xanh_la()
    assert b.shape == (900, 3) and b[0, :2] == pytest.approx((57.5, 1222.5)) and b[112, :2] == pytest.approx((662.5, 57.5))
    assert np.isfinite(b[:508]).all() and np.isnan(b[508:]).all()


@pytest.mark.parametrize("n,fps", [(294, 30.0), (200, 30.0), (586, 60.0), (245, 25.0)])
def test_trong_mien_do_huu_han(n, fps):
    assert np.isfinite(tu_the_khung(BEST, n, fps)).all()


@pytest.mark.parametrize("n,fps,pha", [(295, 30.0, 0), (400, 30.0, 0), (300, 25.0, 0), (200, 30.0, 100)])
def test_tu_choi_khi_ngoai_mien_do(n, fps, pha):
    """Video dài hơn 294 khung đã đo (hoặc pha đẩy ra ngoài) ⇒ ValueError ⇒ rơi v2."""
    with pytest.raises(ValueError, match="ngoài miền"):
        tu_the_khung({**BEST, "pha": pha}, n, fps)


# Số đo thật 08/12 (do_noi_dung 12 khung) + biên bốc 12 khung ×2000 (p-tim-261208/kiem, cong/thi_p.py).
THAT = {"82": (1.027, [1.027, 1.06, 0.989]), "83": (1.054, [1.082, 1.049, 0.901]),
        "bien_duoi_83": (0.952, [0.947, 0.881, 0.847]), "bien_tren_82": (1.144, [1.219, 1.115, 1.068]),
        "ghep_v14": (1.024, [1.328, 1.024, 0.989]), "ghep_v11": (0.941, [0.869, 1.008, 0.982])}


@pytest.mark.parametrize("ten", sorted(THAT))
def test_cong_p_tim_duong_dat(ten):
    k, kk = THAT[ten]
    assert knd.dat_noi_dung({**GOC, "k_hat": k, "k_kenh": kk})


# Logo lạ bay CÙNG đường (ghép tổng hợp lên goc/v15, v25, v30; 12 khung, 08/12). Mọi ca phải KHÔNG đạt.
AM = {"v15_alpha_a1.5": (1.525, [1.533, 1.52, 1.512]), "v25_alpha_a1.5": (1.493, [1.494, 1.472, 1.501]), "v30_alpha_a1.5": (1.477, [1.445, 1.501, 1.507]),
      "v25_desat_S0.5_a1.5": (1.594, [1.943, 0.851, 0.855]), "v25_desat_S0.6_a1.5": (1.574, [1.856, 0.973, 0.979]),
      "v30_desat_S0.6_a1.5": (1.405, [2.009, 0.859, 0.929]), "v15_desat_S0.3": (1.1, [1.684, 0.354, 0.384]),
      "v25_dark_V0.7_a1.5": (0.799, [0.652, 1.102, 1.114]), "v15_dark_V0.7_a1.5": (0.71, [0.402, 1.076, 1.101]),
      "v15_hue_+15": (1.078, [1.176, 0.743, 1.071]), "v15_hue_-15": (1.092, [1.129, 1.331, 0.893]),
      "v15_hue_+25": (1.069, [1.238, 0.504, 1.051]), "v30_hue_+25": (0.946, [1.034, 0.609, 1.06]),
      "v25_hue_-30": (1.03, [1.06, 1.391, 0.746]), "v30_hue_-30": (0.927, [0.963, 1.192, 0.69]),
      "v15_hue_+60": (0.954, [1.411, -0.423, 0.823]), "v30_alpha_a0.4": (0.332, [0.239, 0.395, 0.417])}


@pytest.mark.parametrize("ten", sorted(AM))
def test_cong_p_tim_chan_logo_dam_nhat_toi_lech_sac(ten):
    k, kk = AM[ten]
    assert not knd.dat_noi_dung({**GOC, "k_hat": k, "k_kenh": kk})


@pytest.mark.parametrize("ten,k,kk", [("nan", float("nan"), [1.0, 1.0, 1.0]), ("thieu_kenh", 1.0, [1.0, 1.0]),
                                       ("Cr_vuot_1_3", 1.0, [1.0, 1.31, 1.0]), ("Cb_vuot_1_3", 1.0, [1.0, 1.0, 1.31]),
                                       ("Y_duoi_0_75", 1.0, [0.74, 1.0, 1.0]), ("k_hat_vuot_1_4", 1.41, [1.3, 1.2, 1.2])])
def test_cong_p_tim_bien_tung_kenh(ten, k, kk):
    assert not knd.dat_noi_dung({**GOC, "k_hat": k, "k_kenh": kk}), ten


def test_cong_muc_khac_giu_can_tren_kenh_cu():
    """K_KENH_MAX thành bộ 3 kênh: xanh lá / lynix vẫn cận 2,0 mọi kênh (Cr 1,9 đạt, 2,05 không)."""
    g = {**GOC, "muc_do": "icon_xanh_la", "k_hat": 1.0}
    assert knd.dat_noi_dung({**g, "k_kenh": [1.0, 1.9, 1.0]}) and not knd.dat_noi_dung({**g, "k_kenh": [1.0, 2.05, 1.0]})


def test_p_tim_chan_luon_bat_ke_co(monkeypatch):
    """Cổng không đạt ⇒ icon_p_tim luôn `lech_noi_dung` kể cả cờ THAY_LOGO_CHAN_NOI_DUNG tắt."""
    import tiktok_music_downloader.thay_logo.quy_dao.kiem_noi_dung as K
    monkeypatch.delenv(quy_dao.TEN_CO_CHAN, raising=False)
    monkeypatch.setattr(K, "do_noi_dung", lambda video, best: {"n_khung": 0})
    cot = {"qd_trang_thai": "khop"}
    quy_dao.kiem_noi_dung_khop("x.mp4", BEST, cot)
    assert cot["qd_trang_thai"] == "lech_noi_dung" and json.loads(cot["qd_noi_dung"])["dat"] is False


def test_nap_tai_nguyen_ban_do_va_logo_thu_vien():
    bd = nap.nap_ban_do(MUC)
    assert bd.S == 128 and bd.aC.shape == (128, 128, 3) and 0.45 < bd.AM < 0.7
    lg = TV.doc_logo()[MUC]
    assert lg["logo"] == MUC and lg["L0"].shape == lg["a"].shape == (128, 128)
    z = np.load(nap.THU_MUC_RENDER / f"bd_{MUC}.npz", allow_pickle=False)
    assert float(np.abs(lg["a"] - z["a"].mean(2)).max()) < 1e-6  # thư viện nhận khớp bản đồ render
    ys, xs = np.nonzero(lg["a"] > 0.1)  # chữ P nằm giữa ô, 62×80 px
    assert abs((xs.min() + xs.max()) / 2 - 63.5) <= 2 and abs((ys.min() + ys.max()) / 2 - 65.5) <= 2
