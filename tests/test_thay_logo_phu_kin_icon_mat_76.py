"""icon_mat_76 (08/12): icon mặt người ô bo góc ~73 px bán trong suốt (a ~0,55), bay nhanh dọc mép, KHÔNG xoay (76.mp4, 312 khung).
Gỡ kiểu "mo" lộ chữ "AI" ⇒ chế độ PHỦ KÍN như icon_75 (dán logo mới đục, không gỡ). Bảng đo thô bằng scripts/them_muc_quy_dao.py (302/312 khung chắc)."""
import json

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

from tiktok_music_downloader.thay_logo import quy_dao  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import quyet_dinh as qdb  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import render_quy_dao as rqd  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import thu_vien as TV  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.tu_the_khung import tu_the_khung  # noqa: E402

M, N, CANH_CU, LE = "icon_mat_76", 312, 73, 3
BEST = {"logo": M, "muc": M, "quy_dao": M, "bien_the": M, "quay": "+1", "pha": 0, "z": 30.0, "max": 0.3}


def test_khai_bao_phu_kin():
    c = quy_dao.CAU_HINH[M]
    assert c["phu_kin"] and c["duc"] == 1.0 and c["goc_bu"] == 0.0 and c["cho_phep_bat"] and c["can"] is None
    assert M in quy_dao.ALLOWLIST and M in qdb.BAT_CHO_PHEP and M in quy_dao.MUC_CHAN_LUON
    assert M in TV.MUC_DO_TOOL and M in TV.BANG_DUOI_KHONG_RO
    # vùng đục (code dùng 0,811 cạnh, thận trọng) phủ ô vuông logo cũ + lề ≥ LE px mỗi phía (không xoay ⇒ ô, không phải đĩa)
    assert 0.811 * c["canh_moi"] >= CANH_CU + 2 * LE
    # logo bán trong suốt ⇒ cổng NCC trên thông cao (xám thô 0,49 trượt; thông cao 0,70); icon_75 (kín) giữ xám thô
    assert c["ncc_thong_cao"] and not quy_dao.CAU_HINH["icon_75"].get("ncc_thong_cao")


def test_bang_khong_goc_du_khung():
    d = json.loads((TV.THU_MUC / "icon_mat_76_pose.json").read_text(encoding="utf-8"))
    b = TV._gap_khuc("icon_mat_76_pose.json")
    assert len(d["T"]) == N and "goc_do" not in d
    assert np.isfinite(b[:N]).all() and not np.any(b[:N, 2])


def test_ngoai_mien_tu_choi():
    assert np.isfinite(tu_the_khung(BEST, N, 30.0)).all()
    with pytest.raises(ValueError, match="ngoài miền"):
        tu_the_khung(BEST, N + 1, 30.0)


def test_logo_thu_vien_co_khoi_73():
    a = TV.doc_logo()[M]["a"]
    ys, xs = np.where(a > 0.05)
    assert abs((xs.max() - xs.min() + 1) - CANH_CU) <= 2 and abs((ys.max() - ys.min() + 1) - CANH_CU) <= 2


@pytest.mark.parametrize("cx,cy", [(300.0, 500.0), (40.0, 40.0), (683.0, 1243.6)])  # giữa + sát mép (đo thật: x 35,7–683, y 36,2–1243,6)
def test_thay_khung_dan_duc_phu_kin_logo_cu(cx, cy):
    ctx = rqd.BoiCanh(M)
    assert ctx.phu_kin and ctx.bd is None
    f = np.random.default_rng(0).integers(0, 255, (1280, 720, 3), dtype=np.uint8)
    o, rois = rqd.thay_khung(f, (cx, cy, 0.0), ctx)
    assert len(rois) == 1
    r = CANH_CU / 2 + LE
    yy, xx = np.mgrid[0:1280, 0:720]
    o_cu = (np.abs(xx - cx) <= r) & (np.abs(yy - cy) <= r)
    assert (o[o_cu] != f[o_cu]).any(axis=1).mean() > 0.99             # ô logo cũ + lề bị đè hết
    y0, y1, x0, x1 = rois[0]
    ngoai = np.ones((1280, 720), bool); ngoai[y0:y1, x0:x1] = False
    assert np.array_equal(o[ngoai], f[ngoai])                          # 0 px ngoài ROI đổi
