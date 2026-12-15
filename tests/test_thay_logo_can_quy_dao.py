"""Lô job 23 (15/12): căn quỹ đạo theo video + kiểm-sau phần sót logo cũ trong render quỹ đạo. Video TỔNG HỢP, không video khách."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from tiktok_music_downloader.thay_logo.quy_dao import can_quy_dao as CQ  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import render_quy_dao as RQ  # noqa: E402
from tiktok_music_downloader.watermark import find_ffmpeg  # noqa: E402

FF = find_ffmpeg()


def _poses(n=60):
    t = np.arange(n, dtype=float)
    return np.column_stack([360 + 100 * np.cos(t / 10), 640 + 150 * np.sin(t / 10), 10 + 0 * t])


# ---------------------------------------------------------------- can_poses (thuần số)
def test_can_poses_lech_hang_ap_cho_moi_khung_huu_han():
    P = _poses()
    P[50:] = np.nan  # màn kết không logo
    k = list(range(0, 50, 2))
    lech = np.tile([20.0, -5.0, 1.0], (len(k), 1))
    out, tk = CQ.can_poses(P, lech, k, so_do=25)
    assert tk["tin"] and tk["so_tin"] == 25
    np.testing.assert_allclose(out[:50] - P[:50], np.tile([20.0, -5.0, 1.0], (50, 1)), atol=1e-6)
    assert np.isnan(out[50:]).all()


def test_can_poses_bo_ngoai_lai():
    P = _poses()
    k = list(range(0, 60, 2))
    lech = np.tile([10.0, 0.0, 0.0], (len(k), 1))
    lech[7] = (90.0, 90.0, 0.0)  # khớp nhầm 1 khung
    out, tk = CQ.can_poses(P, lech, k, so_do=30)
    assert tk["so_tin"] == 29
    np.testing.assert_allclose(out[14, :2] - P[14, :2], [10.0, 0.0], atol=1e-6)


def test_can_poses_it_khung_tin_giu_mo_hinh():
    P = _poses()
    out, tk = CQ.can_poses(P, np.array([[30.0, 0, 0], [30.0, 0, 0]]), [0, 2], so_do=30)
    assert not tk["tin"] and out is P


def test_can_poses_lech_bien_thien_noi_suy():
    P = _poses()
    k = list(range(0, 60, 2))
    lech = np.column_stack([np.linspace(0, 29, len(k)), np.zeros(len(k)), np.zeros(len(k))])
    out, _ = CQ.can_poses(P, lech, k, so_do=30)
    assert abs((out[31, 0] - P[31, 0]) - 15.5) < 1.5  # giữa 2 khung đo


# ---------------------------------------------------------------- kiem_sau (thuần số)
@pytest.mark.parametrize("sot, dat", [
    ([], True),
    ([None, None], True),
    ([0.15] * 20, True),                        # sạch
    ([0.2] * 14 + [0.5] * 6, True),             # 30 % khung sót, trung vị thấp: chưa trượt
    ([0.2] * 13 + [0.5] * 7, True),             # 35 % khung sót, trung vị thấp: sạch kiểu icon_xanh_la 74 (0,28) không rơi v2 oan
    ([0.2] * 10 + [0.5] * 10, False),           # > 45 % khung sót (A6 lệch 0,61)
    ([0.35] * 20, False),                       # trung vị ≥ 0,33 (gỡ lệch chỗ kiểu A7 cũ)
])
def test_kiem_sau_nguong(sot, dat):
    assert RQ.kiem_sau(sot)["dat"] is dat


# ---------------------------------------------------------------- video tổng hợp: logo cũ lệch mô hình 20 px
def _ghi_video_lech(duong, ctx, P, dx, n=40):
    """Nền vân ngẫu nhiên + logo cũ (bản đồ icon_A67) trộn a·C tại tư thế mô hình dời (dx, 0)."""
    rng = np.random.default_rng(0)
    nen = cv2.GaussianBlur(rng.integers(60, 200, (1280, 720, 3)).astype(np.uint8), (0, 0), 3)
    bd = ctx.bd
    C0 = np.where(bd.a0[..., None] > 0.05, bd.aC / np.maximum(bd.a0[..., None], 1e-3), 0).clip(0, 255).astype(np.float32)
    out = cv2.VideoWriter(str(duong), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (720, 1280))
    for i in range(n):
        cx, cy, g = P[i]
        A = bd._dat(bd.a0, cx + dx, cy, g, 1.0, (720, 1280))[..., None]
        C = bd._dat(C0, cx + dx, cy, g, 1.0, (720, 1280))
        out.write((nen * (1 - A) + C * A).clip(0, 255).astype(np.uint8))
    out.release()


@pytest.mark.skipif(FF is None, reason="cần ffmpeg")
def test_do_lech_tim_dung_logo_lech_20px(tmp_path):
    ctx = RQ.BoiCanh("icon_A67")
    P = _poses(40)
    _ghi_video_lech(tmp_path / "g.mp4", ctx, P, 20.0)
    cap = cv2.VideoCapture(str(tmp_path / "g.mp4"))
    try:
        lech, khung = CQ.do_lech(cap, P, ctx)
    finally:
        cap.release()
    assert len(khung) >= 15
    assert abs(np.median(lech[:, 0]) - 20.0) < 2.0 and abs(np.median(lech[:, 1])) < 2.0


@pytest.mark.skipif(FF is None, reason="cần ffmpeg")
def test_render_kiem_sau_truot_xoa_dau_ra(tmp_path, monkeypatch):
    """Phần sót cao ⇒ KiemSauTruot, không để file ra (nhánh gọi rơi v2)."""
    from thay_logo_tong_hop import tao_clip
    clip = tao_clip(n=40)
    out = cv2.VideoWriter(str(tmp_path / "g.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(40):
        out.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    out.release()
    monkeypatch.setattr(RQ, "diem_sot", lambda r, p, ctx: 0.6)
    best = {"logo": "ho1", "muc": "ho1", "quy_dao": "ho1", "bien_the": "ho1", "quay": "+1", "pha": 0, "z": 22.0, "max": 0.25}
    with pytest.raises(RQ.KiemSauTruot):
        RQ.render_quy_dao(str(tmp_path / "g.mp4"), str(tmp_path / "ra.mp4"), FF, best)
    assert not (tmp_path / "ra.mp4").exists()
