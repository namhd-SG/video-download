"""Cổng kiểm nội dung sau `khop` (plan 261204-1606): số đo trên khung tổng hợp, luật ngưỡng, nối vào danh_gia_bong / quyet_dinh_bat,
lỗi trong cổng ⇒ KHÔNG đạt, ho1 đục 0,3."""
from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from tiktok_music_downloader.thay_logo import quy_dao
from tiktok_music_downloader.thay_logo.quy_dao import kiem_noi_dung as knd
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de import nap_ban_do
from tiktok_music_downloader.thay_logo.quy_dao.quyet_dinh import quyet_dinh_bat


class _Ctx:
    def __init__(self, muc):
        self.bd = nap_ban_do(muc)


def _nen(rng, H=1280, W=720):
    """Nền có vân (nhiễu làm mịn) + màu ngẫu nhiên — mỗi khung khác nhau."""
    n = cv2.GaussianBlur(rng.normal(0, 40, (H, W, 3)).astype(np.float32), (0, 0), 6)
    return np.clip(n * 3 + rng.uniform(60, 190, 3), 0, 255).astype(np.uint8)


def _tron(f, bd, cx, cy, g, k=1.0, doi_mau=None):
    """J = a·C + (1−a)·I với logo của `bd` tại (cx, cy, g) khổ chuẩn; doi_mau(C_bgr) ⇒ logo khác màu/hình cùng độ đục."""
    C = cv2.cvtColor(np.clip(bd.Cy0, 0, 255).astype(np.uint8), cv2.COLOR_YCrCb2BGR)
    if doi_mau is not None:
        C = doi_mau(C)
    H, W = f.shape[:2]
    a = bd._dat(bd.a0 * k, cx, cy, g, 1.0, (W, H))[..., None]
    Cw = bd._dat(C.astype(np.float32), cx, cy, g, 1.0, (W, H))
    return np.clip(a * Cw + (1 - a) * f.astype(np.float32), 0, 255).astype(np.uint8)


def _do(muc_khung, muc_do, n=10, doi_mau=None, k=1.0, seed=0):
    rng = np.random.default_rng(seed)
    bdk = nap_ban_do(muc_khung)
    frames, poses = [], []
    for i in range(n):
        cx, cy, g = 200 + 30 * i, 400 + 50 * i, 20.0 * i
        frames.append(_tron(_nen(rng), bdk, cx, cy, g, k, doi_mau))
        poses.append((cx, cy, g))
    return knd.do_tren_khung(frames, _Ctx(muc_do), poses, [k] * n)


def test_logo_dung_r_cao():
    so = _do("icon_A3", "icon_A3")
    assert so["n_khung"] == 10 and so["r_loi"] > 0.8 and so["co_mau"] and so["r_mau"] > 0.7
    assert 0.8 < so["k_hat"] < 1.2 and knd.dat_noi_dung(so)


def test_logo_dung_mo_dan_van_dat():
    so = _do("icon_A3", "icon_A3", k=0.4)
    assert so["r_loi"] > 0.7 and knd.dat_noi_dung(so)


def test_logo_khac_cung_o_toi_r_thap():
    """Logo A67 (cùng khuôn ô tối) đo bằng mẫu A3 ⇒ không đạt — đúng kiểu nhận nhầm job 19."""
    so = _do("icon_A67", "icon_A3")
    assert so["r_loi"] < knd.R_LOI_MIN and not knd.dat_noi_dung(so)


def test_logo_doi_mau_khong_dat():
    so = _do("icon_A3", "icon_A3", doi_mau=lambda C: C[..., ::-1].copy())  # đổi BGR ⇒ RGB: cùng sáng-tối, sai màu
    assert not knd.dat_noi_dung(so)


def test_loi_co_vao_bo_canh():
    loi, vanh, a0, _ = knd._o_logo(nap_ban_do("icon_A3"))
    assert loi.sum() < 0.8 * (a0 > 0.05).sum() and not (loi & vanh).any()


@pytest.mark.parametrize("so, mong", [
    ({"n_khung": 12, "r_loi": knd.R_LOI_MIN + 0.01, "co_mau": False}, True),
    ({"n_khung": 12, "r_loi": knd.R_LOI_MIN - 0.01, "co_mau": False}, False),
    ({"n_khung": 12, "r_loi": 0.9, "co_mau": True, "r_mau": knd.R_MAU_MIN + 0.01}, True),
    ({"n_khung": 12, "r_loi": 0.9, "co_mau": True, "r_mau": knd.R_MAU_MIN - 0.01}, False),
    ({"n_khung": 12, "r_loi": 0.9, "co_mau": True, "r_mau": None}, False),
    ({"n_khung": knd.KHUNG_TOI_THIEU - 1, "r_loi": 0.9, "co_mau": False}, False),
    ({"n_khung": 0}, False),
])
def test_luat_nguong(so, mong):
    assert knd.dat_noi_dung(so) is mong


def test_it_khung_khong_dat():
    assert not knd.dat_noi_dung(_do("icon_A3", "icon_A3", n=3))


BEST = {"logo": "icon_A3", "muc": "icon_A3", "quy_dao": "elip_5s", "bien_the": "x", "pha": 0, "quay": "+1"}


@pytest.mark.parametrize("chan, mong", [("1", "lech_noi_dung"), ("", "khop")])
def test_loi_trong_cong_la_khong_dat(monkeypatch, chan, mong):
    monkeypatch.setenv(quy_dao.TEN_CO_CHAN, chan)
    monkeypatch.setattr(knd, "do_noi_dung", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("hỏng")))
    cot = {"qd_trang_thai": "khop"}
    quy_dao.kiem_noi_dung_khop("v.mp4", BEST, cot)
    so = json.loads(cot["qd_noi_dung"])
    assert so["dat"] is False and "hỏng" in so["loi"] and cot["qd_trang_thai"] == mong


@pytest.mark.parametrize("chan, dat, mong", [("1", False, "lech_noi_dung"), ("1", True, "khop"), ("", False, "khop"), ("0", False, "khop")])
def test_co_chan(monkeypatch, chan, dat, mong):
    monkeypatch.setenv(quy_dao.TEN_CO_CHAN, chan)
    monkeypatch.setattr(knd, "do_noi_dung", lambda *a, **k: {"n_khung": 12, "r_loi": 0.9 if dat else 0.0, "co_mau": False})
    cot = {"qd_trang_thai": "khop"}
    quy_dao.kiem_noi_dung_khop("v.mp4", BEST, cot)
    assert cot["qd_trang_thai"] == mong and json.loads(cot["qd_noi_dung"])["dat"] is dat


def test_muc_khong_ban_do_khong_do(monkeypatch):
    monkeypatch.setattr(knd, "do_noi_dung", lambda *a, **k: pytest.fail("A4 không có bản đồ ⇒ không đo"))
    cot = {"qd_trang_thai": "khop"}
    quy_dao.kiem_noi_dung_khop("v.mp4", {**BEST, "muc": "icon_A4"}, cot)
    assert cot == {"qd_trang_thai": "khop"}


def test_danh_gia_bong_goi_cong_khi_khop(monkeypatch):
    from tiktok_music_downloader.thay_logo.quy_dao import nhan as nh
    monkeypatch.setenv(quy_dao.TEN_CO_CHAN, "1")
    monkeypatch.setattr(quy_dao, "kiem_pham_vi", lambda *a: None)
    ket = {"icon_A3@elip_5s": {**BEST, "z": 40.0, "max": 0.2, "w": 0, "g0": 0}}
    monkeypatch.setattr(nh, "nhan", lambda v: {"n_mau": nh.K_SHIP, "seed": 0, "ket": ket, "bang": {}})
    monkeypatch.setattr(quy_dao, "ti_le_box_ngoai", lambda *a: None)
    monkeypatch.setattr(knd, "do_noi_dung", lambda *a, **k: {"n_khung": 12, "r_loi": 0.05, "co_mau": True, "r_mau": -0.1})
    cot = quy_dao.danh_gia_bong("khong-co.mp4")
    assert cot["qd_trang_thai"] == "lech_noi_dung" and json.loads(cot["qd_noi_dung"])["r_loi"] == 0.05


def test_quyet_dinh_bat_lech_noi_dung_roi_v2():
    qd = quyet_dinh_bat("lech_noi_dung", BEST, con_lai_giay=1e6, giay_video=10, co_render_qd=True)
    assert qd == ("v2", "lech_noi_dung")
    assert "lech_noi_dung" in quy_dao.TRANG_THAI


def test_moi_muc_duc_03():
    """USER-CHỐT 01/12: logo mới đục 0,3 cho MỌI logo (ho1 từng sai 0,7). Ngoại lệ USER-CHỐT 08/12: mục PHỦ KÍN (logo cũ kín không gỡ được) đục 1,0."""
    kin = {m for m, c in quy_dao.CAU_HINH.items() if c.get("phu_kin")}
    assert kin == {"icon_75", "icon_mat_76"}
    assert {m: c["duc"] for m, c in quy_dao.CAU_HINH.items()} == {m: 1.0 if m in kin else 0.3 for m in quy_dao.CAU_HINH}
