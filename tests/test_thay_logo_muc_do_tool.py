"""Mục quỹ đạo đo bằng scripts/them_muc_quy_dao.py (1 video / mẫu quảng cáo, 08/12): icon_mat_54 (icon mặt tròn ~96 px, 54.mp4, 349 khung)
và icon_khien_107 (ô mờ + khiên xanh ~44 px, 107.mp4, 290 khung). Bảng ĐO THÔ từng khung qua thu_vien._gap_khuc, ngoài miền ⇒ từ chối,
cổng nội dung chặn luôn (ngưỡng riêng siết 08/12 theo dương thật + 39 nền ghép, lề 0,03)."""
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

# mục -> (số khung đo, cạnh khối logo đo được px, canh_moi)
MUC = {"icon_mat_54": (349, 96, 128), "icon_khien_107": (290, 44, 62)}


def _best(m, pha=0):
    return {"logo": m, "muc": m, "quy_dao": m, "bien_the": m, "quay": "+1", "pha": pha, "z": 30.0, "max": 0.3}


@pytest.mark.parametrize("m", sorted(MUC))
def test_khai_bao_du_moi_noi(m):
    n, canh, canh_moi = MUC[m]
    c = quy_dao.CAU_HINH[m]
    assert (c["loai"], c["duc"], c["cho_phep_bat"], c["goc_bu"], c["canh_moi"]) == ("mo", 0.3, True, 0.0, canh_moi)
    assert canh_moi >= canh_phu(canh)  # vùng logo mới phủ hết logo cũ
    assert m in quy_dao.ALLOWLIST and m in qdb.BAT_CHO_PHEP and m in nap.MUC_RENDER and m in quy_dao.MUC_CHAN_LUON
    assert m in TV.MUC_DO_TOOL and m in TV.BANG_THO and m in TV.BANG_DUOI_KHONG_RO and m not in TV.DUOI_KET_GIAY
    assert [x[0] for x in NH.bien_the() if x[1] == m] == [m]
    r = qdb.quyet_dinh_bat("khop", {"logo": m, "quy_dao": m}, con_lai_giay=300.0, giay_video=10.0, co_render_qd=True)
    assert (r.quyet_dinh, r.ly_do) == ("render_qd", "khop")


@pytest.mark.parametrize("m", sorted(MUC))
def test_bang_tho_tung_khung_nan_sau_mien_do(m):
    n = MUC[m][0]
    tep, fps = TV.MUC_DO_TOOL[m]
    d = json.loads((TV.THU_MUC / tep).read_text(encoding="utf-8"))
    b = next(q for q in TV.DANH_SACH if q.ten == m).ham()
    assert fps == 30.0 and len(d["T"]) == n and d["T"] == list(range(n)) and b.shape == (d["nb"], 3)
    assert np.isfinite(b[:n]).all() and np.isnan(b[n:]).all() and not np.any(b[:n, 2])
    assert b[:n, :2] == pytest.approx(np.array(d["diem"], float))
    assert (b[:n, 0] >= 0).all() and (b[:n, 0] <= 720).all() and (b[:n, 1] >= 0).all() and (b[:n, 1] <= 1280).all()


@pytest.mark.parametrize("m", sorted(MUC))
def test_trong_mien_huu_han_ngoai_mien_tu_choi(m):
    n = MUC[m][0]
    assert np.isfinite(tu_the_khung(_best(m), n, 30.0)).all()
    with pytest.raises(ValueError, match="ngoài miền"):
        tu_the_khung(_best(m), n + 1, 30.0)
    with pytest.raises(ValueError, match="ngoài miền"):
        tu_the_khung(_best(m, pha=50), n, 30.0)


# Số đo thật 08/12 (chay_kiem 12 khung, loat-261208/kiem54|107.json): z 179,3 / 59,3, cổng đạt.
THAT = {"icon_mat_54": (1.013, [1.021, 0.924, 1.001]), "icon_khien_107": (1.006, [1.036, 0.952, 0.957])}


@pytest.mark.parametrize("m", sorted(MUC))
def test_cong_duong_that_dat_bien_khong_dat(m):
    g = dict(n_khung=12, r_loi=0.99, r_mau=0.97, co_mau=True, muc_do=m, rho_du=0.08)
    k, kk = THAT[m]
    assert knd.dat_noi_dung({**g, "k_hat": k, "k_kenh": kk})
    for k2, kk2 in ((0.59, [1.0, 1.0, 1.0]), (1.41, [1.0, 1.0, 1.0]), (1.0, [1.0, 2.05, 1.0]), (1.0, [1.0, 0.5, 1.0]),
                    (float("nan"), [1.0, 1.0, 1.0]), (1.0, [1.0, 1.0])):
        assert not knd.dat_noi_dung({**g, "k_hat": k2, "k_kenh": kk2}), (k2, kk2)


# Biên dương ngoài cùng đo 08/12 (bootstrap thật + nền goc/v* ghép; 54 bỏ v40 trùng byte 54.mp4 — scratchpad cong54rho): (k_hat, [Y, Cr, Cb]) min / max
DUONG_BIEN = {"icon_mat_54": ((0.929, [0.915, 0.828, 0.744]), (1.099, [1.118, 1.126, 1.144])),
              "icon_khien_107": ((0.898, [0.846, 0.872, 0.808]), (1.137, [1.142, 1.156, 1.126]))}


@pytest.mark.parametrize("m", sorted(MUC))
def test_cong_siet_giu_bien_duong_chan_alpha_hue(m):
    g = dict(n_khung=12, r_loi=0.99, r_mau=0.97, co_mau=True, muc_do=m, rho_du=0.08)
    for k, kk in DUONG_BIEN[m]:
        assert knd.dat_noi_dung({**g, "k_hat": k, "k_kenh": kk}), (k, kk)
    # alpha ×1,3 (54 đo 1,319) và kênh màu lệch kiểu hue +25 (54 Cb 1,833 ở v15) / tối hơn (Y 0,75) phải bị chặn
    for k2, kk2 in ((1.319, [1.3, 1.0, 1.0]), (1.0, [1.0, 1.0, 1.833]), (1.0, [0.75, 1.0, 1.0]), (0.85, [1.0, 1.0, 1.0])):
        assert not knd.dat_noi_dung({**g, "k_hat": k2, "k_kenh": kk2}), (k2, kk2)


@pytest.mark.parametrize("m", sorted(MUC))
def test_chan_luon_bat_ke_co(m, monkeypatch):
    import tiktok_music_downloader.thay_logo.quy_dao.kiem_noi_dung as K
    monkeypatch.delenv(quy_dao.TEN_CO_CHAN, raising=False)
    monkeypatch.setattr(K, "do_noi_dung", lambda video, best: {"n_khung": 0})
    cot = {"qd_trang_thai": "khop"}
    quy_dao.kiem_noi_dung_khop("x.mp4", _best(m), cot)
    assert cot["qd_trang_thai"] == "lech_noi_dung" and json.loads(cot["qd_noi_dung"])["dat"] is False


@pytest.mark.parametrize("m", sorted(MUC))
def test_nap_ban_do_khop_logo_thu_vien(m):
    bd = nap.nap_ban_do(m)
    assert bd.S == 128 and bd.aC.shape == (128, 128, 3)
    lg = TV.doc_logo()[m]
    assert lg["logo"] == m and lg["L0"].shape == lg["a"].shape == (128, 128)
    z = np.load(nap.THU_MUC_RENDER / f"bd_{m}.npz", allow_pickle=False)
    assert float(np.abs(lg["a"] - z["a"].mean(2)).max()) < 1e-6


def test_cong_54_ha_tran_va_rho_du():
    """agy R2b Q4/Q7: 54 trần cũ 1,28 do nền v40 trùng 54.mp4; ca lọt cũ (v40 1,25, dark V0.7 rho 0,63, hue ±30 rho 0,30) giờ bị chặn; dương sạch giữ."""
    g = dict(n_khung=12, r_loi=0.99, r_mau=0.97, co_mau=True, muc_do="icon_mat_54")
    assert knd.dat_noi_dung({**g, "k_hat": 1.013, "k_kenh": [1.021, 0.924, 1.001], "rho_du": 0.211})   # thật k + rho dương cao nhất (v26)
    assert not knd.dat_noi_dung({**g, "k_hat": 1.25, "k_kenh": [1.25, 1.24, 1.25], "rho_du": 0.08})     # dán 2 lần (v40)
    for rho in (0.63, 0.30, 0.26, None, float("nan")):                                                  # dark V0.7 / hue ±30 / sát ngưỡng / thiếu
        assert not knd.dat_noi_dung({**g, "k_hat": 1.0, "k_kenh": [1.0, 1.0, 1.0], "rho_du": rho}), rho
    g107 = {**g, "muc_do": "icon_khien_107"}                                                           # 107 không có cổng rho_du
    assert knd.dat_noi_dung({**g107, "k_hat": 1.006, "k_kenh": [1.036, 0.952, 0.957]})
