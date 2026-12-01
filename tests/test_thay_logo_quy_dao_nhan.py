"""Bộ nhận quỹ đạo v7 (PR-1): lấy khung phân tầng lệch tất định + nhận đúng logo/quỹ đạo/pha trên video TỔNG HỢP
(dán mẫu thư viện lên nền đã biết, bay theo elip_5s) — không kèm video khách vào repo."""
import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="bộ nhận quỹ đạo cần opencv")

from tiktok_music_downloader.thay_logo.quy_dao import nhan as N  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import thu_vien as TV  # noqa: E402

PHA_THAT = 37


def test_chi_so_khung_tat_dinh_moi_tang_mot_khung():
    a = N.chi_so_khung(461)
    assert a == N.chi_so_khung(461) and len(a) == N.K_SHIP == len(set(a))
    lo, hi = int(0.02 * 461), int(0.95 * 461) - 1
    assert lo <= min(a) and max(a) <= hi and a == sorted(a)
    span = hi - lo + 1
    for i, k in enumerate(a):  # đúng 1 khung trong mỗi tầng nguyên
        assert lo + (i * span) // 40 <= k < lo + ((i + 1) * span) // 40
    assert N.chi_so_khung(461, seed=1) != a


def test_doan_ngan_hon_k_lay_het_va_video_rong():
    assert N.chi_so_khung(30) == list(range(0, 28))  # [2%·30, 95%·30 − 1] = [0, 27]
    assert N.chi_so_khung(0) == []


def test_khong_cong_huong_voi_chu_ky_150_o_do_dai_ads():
    """linspace cũ: 14 s/21 s/35 s @30fps sụp còn 15/10/6 pha độc nhất trên 40; phân tầng lệch giữ ≥ 26/40 mọi độ dài 5–50 s (đo 02/12: tệ nhất 28)."""
    xau = min(len({k % 150 for k in N.chi_so_khung(n)}) for n in range(150, 1501))
    assert xau >= 26
    for n in (420, 630, 1050):
        assert len({k % 150 for k in N.chi_so_khung(n)}) >= 30


def test_tu_the_cung_fps_y_het_bang_khac_fps_noi_suy():
    b = TV.elip_5s()
    ks = np.array([0, 10, 149])
    assert np.array_equal(N.tu_the(b, ks.astype(float))[3], b[(ks + 3) % 150])
    p = N.tu_the(b, np.array([0.5]))[0, 0]
    assert np.allclose(p, (b[0] + b[1]) / 2)


def _ghi_video(duong, n, dan_logo, rong=720, cao=1280, fps=30.0):
    rng = np.random.default_rng(5)
    nen = cv2.GaussianBlur(rng.uniform(60, 190, (cao, rong)).astype(np.float32), (0, 0), 6)
    L = TV.doc_logo()["ho2"]["L0"].astype(np.float32)
    b = TV.elip_5s()
    out = cv2.VideoWriter(str(duong), cv2.VideoWriter_fourcc(*"mp4v"), fps, (rong, cao))
    for k in range(n):
        f = nen + rng.normal(0, 6, nen.shape).astype(np.float32)
        if dan_logo:
            cx, cy, g = b[(k + PHA_THAT) % 150]
            h, w = L.shape
            M = cv2.getRotationMatrix2D((w / 2, h / 2), g, 1)
            M[:, 2] += (cx - w / 2, cy - h / 2)
            m = cv2.warpAffine(np.ones_like(L), M, (rong, cao))
            f = f * (1 - m) + cv2.warpAffine(L, M, (rong, cao)) * m
        out.write(cv2.cvtColor(np.clip(f, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR))
    out.release()


@pytest.fixture
def chi_elip(monkeypatch):
    """Thu hẹp thư viện về elip_5s (ho2 + 1 logo anh em) cho test nhanh; toán giữ nguyên."""
    monkeypatch.setattr(TV, "DANH_SACH", (TV.QuyDao("elip_5s", TV.elip_5s, ("ho2", "icon_A3"), 30.0),))


def test_nhan_dung_logo_quy_dao_pha_tren_video_tong_hop(tmp_path, chi_elip):
    p = tmp_path / "co.mp4"
    _ghi_video(p, 300, True)
    r = N.nhan(str(p))
    assert r["n_mau"] == 40 and r["seed"] == N.SEED_KHUNG
    best = max(r["ket"].values(), key=lambda x: x["z"])
    assert (best["logo"], best["quy_dao"]) == ("ho2", "elip_5s")
    assert best["z"] >= 16 and best["max"] >= 0.10 and abs(best["pha"] - PHA_THAT) <= 1


def test_khong_co_logo_thi_z_thap(tmp_path, chi_elip):
    p = tmp_path / "khong.mp4"
    _ghi_video(p, 300, False)
    r = N.nhan(str(p))
    assert max(x["z"] for x in r["ket"].values()) < 16


def test_video_9_16_nua_co_van_nhan_duoc(tmp_path, chi_elip):
    """360×640: khung co về 720×1280 trước khi lọc ⇒ toạ độ bảng + cỡ mẫu giữ nguyên."""
    p = tmp_path / "nho.mp4"
    _ghi_video(p, 300, True)
    ca, q = cv2.VideoCapture(str(p)), tmp_path / "nho360.mp4"
    out = cv2.VideoWriter(str(q), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    while True:
        ok, f = ca.read()
        if not ok:
            break
        out.write(cv2.resize(f, (360, 640), interpolation=cv2.INTER_AREA))
    out.release()
    best = max(N.nhan(str(q))["ket"].values(), key=lambda x: x["z"])
    assert best["logo"] == "ho2" and best["z"] >= 16
