"""Cổng tỉ số hạng nhì (cờ THAY_LOGO_CONG_TI_SO=1, mặc định TẮT) trong `quy_dao.chon_ket_qua`.

Fixture `fixtures/thay_logo_cong_ti_so_ket.json`: kết quả bộ nhận thật trên tập đo 11/12 (mỗi video giữ mục z cao nhất của từng logo,
đủ để tính best / z_thu2 / cặp giả thô). `that` = logo thật của video ([] = video âm, không logo trong thư viện).
Cặp giả thô = bỏ logo thật khỏi kết quả rồi chọn lại ⇒ logo khác thắng; vế tỉ số KHÔNG được làm cặp nào đổi kết quả so với luật cũ.
"""
import json
from pathlib import Path

import pytest

from tiktok_music_downloader.thay_logo import quy_dao

DU_LIEU = json.loads((Path(__file__).parent / "fixtures" / "thay_logo_cong_ti_so_ket.json").read_text())


def _m(logo, z, mx, qd=None):
    return {"logo": logo, "quy_dao": qd or logo, "z": z, "max": mx}


def _ket(muc):
    return {f"{x['logo']}#{i}": x for i, x in enumerate(muc)}


@pytest.fixture
def bat(monkeypatch):
    monkeypatch.setenv(quy_dao.TEN_CO_TI_SO, "1")


@pytest.fixture
def tat(monkeypatch):
    monkeypatch.delenv(quy_dao.TEN_CO_TI_SO, raising=False)


@pytest.mark.parametrize("gt,mong", [(None, False), ("", False), ("0", False), ("bat", False), ("1", True), (" 1 ", True)])
def test_co_mac_dinh_tat(monkeypatch, gt, mong):
    if gt is None:
        monkeypatch.delenv(quy_dao.TEN_CO_TI_SO, raising=False)
    else:
        monkeypatch.setenv(quy_dao.TEN_CO_TI_SO, gt)
    assert quy_dao.cong_ti_so() is mong


# kiểu n100: icon_lynix z 14,52, hạng nhì 4,84 (r 3,0)
N100 = [_m("icon_lynix", 14.52, 0.2), _m("ho2", 4.84, 0.12, "elip_5s")]


def test_n100_tat_khong_khop(tat):
    assert quy_dao.chon_ket_qua(_ket(N100))["trang_thai"] == "khong_khop"


def test_n100_bat_khop(bat):
    r = quy_dao.chon_ket_qua(_ket(N100))
    assert (r["trang_thai"], r["best"]["logo"], r["z_thu2"]) == ("khop", "icon_lynix", 4.84)


@pytest.mark.parametrize("muc", [
    [_m("icon_lynix", 9.99, 0.2), _m("ho2", 2.0, 0.12)],             # z dưới sàn 10
    [_m("icon_lynix", 14.0, 0.2), _m("ho2", 5.61, 0.12)],            # r 2,496 < 2,5
    [_m("icon_lynix", 14.0, 0.099), _m("ho2", 2.0, 0.12)],           # max dưới 0,10
    [_m("icon_lynix", 14.0, 0.2)],                                    # không hạng nhì ⇒ không dùng vế tỉ số
    [_m("icon_lynix", 14.0, 0.2), _m("icon_lynix", 3.0, 0.2)],       # hạng nhì cùng logo không tính ⇒ không có z2
    [_m("icon_lynix", 14.0, 0.2), _m("ho2", 0.0, 0.12)],             # z2 = 0
    [_m("icon_lynix", 14.0, 0.2), _m("ho2", -3.0, 0.12)],            # z2 âm
])
def test_bat_bien_khong_dat(bat, muc):
    assert quy_dao.chon_ket_qua(_ket(muc))["trang_thai"] == "khong_khop"


def test_bat_van_loc_allowlist(bat):
    r = quy_dao.chon_ket_qua(_ket([_m("ho2", 14.0, 0.3, "elip_5s"), _m("icon_A3", 4.0, 0.12, "elip_5s")]))
    assert r["trang_thai"] == "ngoai_allowlist"


def test_bat_khong_doi_luat_cu(bat):
    assert quy_dao.chon_ket_qua(_ket([_m("ho1", 22.0, 0.25), _m("icon_A3", 20.0, 0.12, "elip_5s")]))["trang_thai"] == "khop"


def _chon(ket, bo=()):
    return quy_dao.chon_ket_qua(_ket([x for x in ket if x["logo"] not in bo]))


def test_du_lieu_that_co_du_ca():
    co_nhan = [v for v in DU_LIEU if v["that"] is not None]
    assert len(co_nhan) >= 40 and any(v["that"] == [] for v in co_nhan) and any(v["that"] for v in co_nhan)


def test_du_lieu_that_nham_0(bat):
    """Cờ bật: mọi video có nhãn được nhận `khop` thì logo best phải là logo thật (video âm không được khop)."""
    nham = [(v["id"], r["best"]["logo"]) for v in DU_LIEU if v["that"] is not None
            for r in [_chon(v["ket"])] if r["trang_thai"] == "khop" and r["best"]["logo"] not in v["that"]]
    assert nham == []


def test_du_lieu_that_cap_gia_tho_khong_lot_them(monkeypatch):
    """Bỏ logo thật rồi chọn lại: kết quả cờ bật == cờ tắt ở MỌI cặp giả (vế tỉ số không thêm nhận nào).
    Lỗ hổng cũ (ho2 bỏ đi ⇒ icon_A67 z 16–18,9 lọt luật z≥16) giữ nguyên, ngoài phạm vi cổng này."""
    gia = [v for v in DU_LIEU if v["that"]]
    assert gia
    monkeypatch.delenv(quy_dao.TEN_CO_TI_SO, raising=False)
    cu = [_chon(v["ket"], v["that"])["trang_thai"] for v in gia]
    monkeypatch.setenv(quy_dao.TEN_CO_TI_SO, "1")
    moi = [_chon(v["ket"], v["that"])["trang_thai"] for v in gia]
    lot_them = [v["id"] for v, a, b in zip(gia, cu, moi) if a != b]
    assert lot_them == []


def test_du_lieu_that_giu_dung(monkeypatch):
    """Mọi video luật cũ nhận đúng vẫn nhận đúng khi bật cờ."""
    co = [v for v in DU_LIEU if v["that"]]
    monkeypatch.delenv(quy_dao.TEN_CO_TI_SO, raising=False)
    dung_cu = {v["id"] for v in co if (r := _chon(v["ket"]))["trang_thai"] == "khop" and r["best"]["logo"] in v["that"]}
    monkeypatch.setenv(quy_dao.TEN_CO_TI_SO, "1")
    dung_moi = {v["id"] for v in co if (r := _chon(v["ket"]))["trang_thai"] == "khop" and r["best"]["logo"] in v["that"]}
    assert dung_cu <= dung_moi


def test_du_lieu_that_n100_duoc_nhan(monkeypatch):
    """n100 thật (icon_lynix z 14,52, hạng nhì 4,84): cờ tắt ⇒ khong_khop; cờ bật ⇒ khop đúng logo."""
    v = next(v for v in DU_LIEU if v["id"] == "n100")
    monkeypatch.delenv(quy_dao.TEN_CO_TI_SO, raising=False)
    assert _chon(v["ket"])["trang_thai"] == "khong_khop"
    monkeypatch.setenv(quy_dao.TEN_CO_TI_SO, "1")
    r = _chon(v["ket"])
    assert (r["trang_thai"], r["best"]["logo"]) == ("khop", "icon_lynix")


def test_du_lieu_that_chua_nhan_khong_doi(monkeypatch):
    """Video chưa có nhãn: bật cờ không đổi trạng thái nào (vế tỉ số chỉ thêm ca đã kiểm bằng mắt)."""
    chua = [v for v in DU_LIEU if v["that"] is None]
    assert chua
    monkeypatch.delenv(quy_dao.TEN_CO_TI_SO, raising=False)
    cu = [_chon(v["ket"])["trang_thai"] for v in chua]
    monkeypatch.setenv(quy_dao.TEN_CO_TI_SO, "1")
    assert [_chon(v["ket"])["trang_thai"] for v in chua] == cu
