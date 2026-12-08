"""icon_75 (08/12): logo cũ = ảnh vuông KÍN ~57 px vừa XOAY (−2,4°/khung) vừa bay, chu kỳ 150 khung ⇒ chế độ PHỦ KÍN (dán logo mới đục, không gỡ).
Bảng thô 360 khung có thêm `goc_do`; cổng nội dung = NCC mẫu xoay."""
import json

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

from tiktok_music_downloader.thay_logo import quy_dao  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import kiem_noi_dung as knd  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import quyet_dinh as qdb  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import render_quy_dao as rqd  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import thu_vien as TV  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_khung  # noqa: E402

M, N, DUONG_CHEO = "icon_75", 360, 82.0
BEST = {"logo": M, "muc": M, "quy_dao": M, "bien_the": M, "quay": "+1", "pha": 0, "z": 79.0, "max": 0.63}


def test_khai_bao_phu_kin():
    c = quy_dao.CAU_HINH[M]
    assert c["phu_kin"] and c["duc"] == 1.0 and c["goc_bu"] == 0.0 and c["cho_phep_bat"] and c["can"] is None
    assert M in quy_dao.ALLOWLIST and M in qdb.BAT_CHO_PHEP and M in quy_dao.MUC_CHAN_LUON
    assert M in TV.MUC_DO_TOOL and M in TV.BANG_DUOI_KHONG_RO
    # vùng đục (alpha ≥ 250 chiếm 0,826 cạnh; code dùng 0,811 thận trọng) phủ đĩa bán kính nửa đường chéo + lề ≥ 3 px
    assert 0.811 * c["canh_moi"] / 2 >= DUONG_CHEO / 2 + 3


def test_bang_co_goc_va_chu_ky_150():
    d = json.loads((TV.THU_MUC / "icon_75_pose.json").read_text(encoding="utf-8"))
    b = TV._gap_khuc("icon_75_pose.json")
    assert len(d["T"]) == N and b.shape == (N, 3) and np.isfinite(b[:N]).all()
    assert b[:, 2] == pytest.approx(np.array(d["goc_do"]))
    assert np.polyfit(np.arange(N), b[:, 2], 1)[0] == pytest.approx(-2.4, abs=0.01)  # −360°/150 khung
    nguon = b[:150, :2]
    lech = np.hypot(*(b[150:300, :2] - nguon).T)  # lặp theo chu kỳ (trừ vài khung video lặp hình ở cuối)
    assert np.median(lech) < 1.0 and (lech < 3).mean() > 0.95


def test_bang_cu_khong_co_goc_van_goc_0():
    assert not np.any(TV._gap_khuc("icon_mat_54_pose.json")[:349, 2])


def test_ngoai_mien_tu_choi():
    assert np.isfinite(tu_the_khung(BEST, N, 30.0)).all()
    with pytest.raises(ValueError, match="ngoài miền"):
        tu_the_khung(BEST, N + 1, 30.0)


def test_thay_khung_dan_duc_phu_kin_logo_cu():
    ctx = rqd.BoiCanh(M)
    assert ctx.phu_kin and ctx.bd is None
    rng = np.random.default_rng(0)
    f = rng.integers(0, 255, (1280, 720, 3), dtype=np.uint8)
    cx, cy = 300.0, 500.0
    for g in (0.0, 33.0, 45.0, 200.0):  # góc bảng bất kỳ: logo cũ xoay, ô che vẫn thẳng
        o, rois = rqd.thay_khung(f, (cx, cy, g), ctx)
        assert len(rois) == 1
        r = DUONG_CHEO / 2 + 3
        yy, xx = np.mgrid[0:1280, 0:720]
        dia = (xx - cx) ** 2 + (yy - cy) ** 2 <= r ** 2
        assert (o[dia] != f[dia]).any(axis=1).mean() > 0.99          # đĩa phủ logo cũ bị đè hết (nhiễu ngẫu nhiên ⇒ gần như điểm nào cũng đổi)
        y0, y1, x0, x1 = rois[0]
        ngoai = np.ones((1280, 720), bool); ngoai[y0:y1, x0:x1] = False
        assert np.array_equal(o[ngoai], f[ngoai])                      # 0 px ngoài ROI đổi
    # NaN ⇒ giữ nguyên
    o, rois = rqd.thay_khung(f, (np.nan,) * 3, ctx)
    assert rois == [] and o is f


def test_cong_phu_kin():
    g = dict(phu_kin=True, n_khung=12, muc_do=M)
    assert knd.dat_noi_dung({**g, "ncc_tb": 0.83, "ti_le_khung": 1.0})   # đo thật video 75
    for tb, tl in ((0.15, 0.083), (0.49, 1.0), (0.56, 1.0), (0.83, 0.5), (None, None), (float("nan"), 1.0)):  # 107/54/76 lệch ≤ 0,15
        assert not knd.dat_noi_dung({**g, "ncc_tb": tb, "ti_le_khung": tl}), (tb, tl)
    assert not knd.dat_noi_dung({**g, "n_khung": 3, "ncc_tb": 0.9, "ti_le_khung": 1.0})
