"""Cổng tỉ số hạng nhì (cờ THAY_LOGO_CONG_TI_SO=1, mặc định TẮT) trong `quy_dao.chon_ket_qua` + rào agy PHÁN R1.

Fixture `fixtures/thay_logo_cong_ti_so_ket.json`: kết quả bộ nhận thật trên 62 video ĐỘC NHẤT (bỏ trùng md5) đo 11/12; mỗi video giữ
mục z cao nhất của từng logo (đủ để tính best / z_thu2 / cặp giả thô). `that` = logo thật ([] = video âm, None = chưa nhãn).
Cặp giả thô = bỏ logo thật khỏi kết quả rồi chọn lại ⇒ logo khác thắng; vế tỉ số KHÔNG được làm cặp nào đổi kết quả so với luật cũ.
Ca "logo lạ trên quỹ đạo 1-logo" (bỏ cả logo anh em cùng quỹ đạo) có thể đạt nhờ vế tỉ số ⇒ PHẢI mang cờ `nho_ti_so` để
`danh_gia_bong` buộc qua cổng nội dung chặn (A3→icon_A67, A7→icon_A3 đo thật: dat=False ⇒ lech_noi_dung).
"""
import json
from pathlib import Path

import pytest

from tiktok_music_downloader.thay_logo import quy_dao

DU_LIEU = json.loads((Path(__file__).parent / "fixtures" / "thay_logo_cong_ti_so_ket.json").read_text())
# logo đệm z thấp (nhiễu nền) để `ket` đủ N_LOGO_TI_SO logo như bộ nhận thật (12–13 logo/video)
DEM = [{"logo": f"dem{i}", "muc": f"dem{i}", "quy_dao": f"dem{i}", "z": 1.0 + i * 0.1, "max": 0.05} for i in range(4)]


def _m(logo, z, mx, qd=None, muc=None):
    return {"logo": logo, "muc": muc or logo, "quy_dao": qd or logo, "z": z, "max": mx}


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
N100 = [_m("icon_lynix", 14.52, 0.2), _m("ho2", 4.84, 0.12, "elip_5s"), *DEM]


def test_n100_tat_khong_khop(tat):
    r = quy_dao.chon_ket_qua(_ket(N100))
    assert (r["trang_thai"], r["nho_ti_so"]) == ("khong_khop", False)


def test_n100_bat_khop_va_danh_dau_nho_ti_so(bat):
    r = quy_dao.chon_ket_qua(_ket(N100))
    assert (r["trang_thai"], r["best"]["logo"], r["z_thu2"], r["nho_ti_so"]) == ("khop", "icon_lynix", 4.84, True)


def test_luat_cu_khong_danh_dau_nho_ti_so(bat):
    r = quy_dao.chon_ket_qua(_ket([_m("ho1", 22.0, 0.25), _m("icon_A3", 20.0, 0.12, "elip_5s"), *DEM]))
    assert (r["trang_thai"], r["nho_ti_so"]) == ("khop", False)


@pytest.mark.parametrize("muc", [
    [_m("icon_lynix", 9.99, 0.2), _m("ho2", 2.0, 0.12), *DEM],              # z dưới sàn 10
    [_m("icon_lynix", 14.0, 0.2), _m("ho2", 5.61, 0.12), *DEM],             # r 2,496 < 2,5
    [_m("icon_lynix", 14.0, 0.099), _m("ho2", 2.0, 0.12), *DEM],            # max dưới 0,10
    [_m("icon_lynix", 14.0, 0.2)],                                           # không hạng nhì ⇒ không dùng vế tỉ số
    [_m("icon_lynix", 14.0, 0.2), _m("icon_lynix", 3.0, 0.2)],              # hạng nhì cùng logo không tính ⇒ không có z2
    [_m("icon_lynix", 14.0, 0.2), _m("ho2", 0.0, 0.12), *[_m(f"am{i}", -1.0 - i, 0.05) for i in range(4)]],  # z2 = 0
    [_m("icon_lynix", 14.0, 0.2), _m("ho2", 2.0, 0.12), *DEM[:2]],          # 4 logo < N_LOGO_TI_SO ⇒ z2 không đáng tin
    [_m("icon_A4", 14.0, 0.2, "elip_a4"), _m("ho2", 2.0, 0.12), *DEM],      # icon_A4 không có cấu hình kiểm nội dung
    [_m("la", 14.0, 0.2, muc="muc_la"), _m("ho2", 2.0, 0.12), *DEM],        # mục lạ ngoài CAU_HINH
    [_m("icon_A67", 14.0, 0.2, "elip_5s", muc="muc_la"), _m("ho2", 2.0, 0.12), *DEM],  # logo trong CAU_HINH nhưng MỤC lạ ⇒ xét theo muc
    [_m("icon_lynix", 14.0, 0.2), *[_m("ho2", 2.0 + i * 0.1, 0.12, f"q{i}", f"ho2_{i}") for i in range(4)]],  # 5 mục / 2 logo
    [_m("icon_lynix", 14.0, 0.2), _m("icon_A67", 2.0, 0.12, "elip_5s"), _m("icon_A67", 2.1, 0.12, "elip_5s", "icon_A67_B3"),
     _m("ho2", 2.2, 0.12), DEM[0]],                                          # 5 mục / 4 logo ⇒ đếm theo logo, không theo mục
])
def test_bat_bien_khong_dat(bat, muc):
    r = quy_dao.chon_ket_qua(_ket(muc))
    assert (r["trang_thai"], r["nho_ti_so"]) == ("khong_khop", False)


def test_du_5_logo_thi_dat(bat):
    assert quy_dao.chon_ket_qua(_ket([_m("icon_lynix", 14.0, 0.2), _m("ho2", 2.0, 0.12), *DEM[:3]]))["trang_thai"] == "khop"


# ---------- lưới thứ hai trong kiem_noi_dung_khop (bat_buoc) ----------

def test_bat_buoc_muc_ngoai_cau_hinh_chan(monkeypatch):
    monkeypatch.delenv(quy_dao.TEN_CO_CHAN, raising=False)
    cot = {"qd_trang_thai": "khop"}
    quy_dao.kiem_noi_dung_khop("khong-co.mp4", {"muc": "muc_la", "logo": "icon_A67"}, cot, bat_buoc=True)
    assert cot["qd_trang_thai"] == "lech_noi_dung"
    cot = {"qd_trang_thai": "khop"}
    quy_dao.kiem_noi_dung_khop("khong-co.mp4", {"muc": "muc_la", "logo": "icon_A67"}, cot)
    assert cot["qd_trang_thai"] == "khop"  # không bắt buộc ⇒ hành vi cũ


def test_bat_buoc_do_noi_dung_loi_thi_chan(monkeypatch):
    from tiktok_music_downloader.thay_logo.quy_dao import kiem_noi_dung as KN
    monkeypatch.delenv(quy_dao.TEN_CO_CHAN, raising=False)
    monkeypatch.setattr(KN, "do_noi_dung", lambda video, best: (_ for _ in ()).throw(RuntimeError("hong")))
    cot = {"qd_trang_thai": "khop"}
    quy_dao.kiem_noi_dung_khop("khong-co.mp4", {"muc": "icon_A67", "logo": "icon_A67"}, cot, bat_buoc=True)
    assert cot["qd_trang_thai"] == "lech_noi_dung" and '"dat": false' in cot["qd_noi_dung"]


# ---------- tích hợp danh_gia_bong: ca đạt nhờ vế tỉ số buộc qua cổng nội dung chặn ----------

def _chay_bong(monkeypatch, ket, dat_nd, *, chan=False):
    from tiktok_music_downloader.thay_logo.quy_dao import kiem_noi_dung as KN
    from tiktok_music_downloader.thay_logo.quy_dao import nhan as N
    monkeypatch.setattr(quy_dao, "kiem_pham_vi", lambda *a: None)
    monkeypatch.setattr(N, "nhan", lambda *a, **k: {"n_mau": N.K_SHIP, "seed": 0, "ket": _ket(ket), "bang": {}})
    monkeypatch.setattr(KN, "do_noi_dung", lambda video, best: {"k_hat": 0.0})
    monkeypatch.setattr(KN, "dat_noi_dung", lambda so: dat_nd)
    if chan:
        monkeypatch.setenv(quy_dao.TEN_CO_CHAN, "1")
    else:
        monkeypatch.delenv(quy_dao.TEN_CO_CHAN, raising=False)
    return quy_dao.danh_gia_bong("khong-co.mp4")


# A3 (thật icon_A3) bỏ logo thật + anh em cùng elip_5s, chỉ giữ icon_A67: z 15,73, z2 3,86 (r 4,08) — agy R1 phản chứng
A3_GIA = [_m("icon_A67", 15.73, 0.1453, "elip_5s"), _m("cam_A1", 3.86, 0.18, "lissajous_a1"), *DEM]


def test_tich_hop_logo_la_qua_ti_so_bi_cong_noi_dung_chan_du_co_chan_tat(monkeypatch, bat):
    cot = _chay_bong(monkeypatch, A3_GIA, dat_nd=False, chan=False)
    assert cot["qd_trang_thai"] == "lech_noi_dung"


def test_tich_hop_n100_noi_dung_dat_van_khop(monkeypatch, bat):
    cot = _chay_bong(monkeypatch, N100, dat_nd=True)
    assert cot["qd_trang_thai"] == "khop"


def test_tich_hop_luat_cu_khong_bi_buoc_cong_noi_dung(monkeypatch, bat):
    """Ca đạt luật cũ (z≥16) của mục ngoài MUC_CHAN_LUON, cờ chặn tắt: giữ hành vi cũ (nội dung chỉ ghi số, không chặn)."""
    cot = _chay_bong(monkeypatch, [_m("icon_A67", 20.0, 0.15, "elip_5s"), *DEM], dat_nd=False, chan=False)
    assert cot["qd_trang_thai"] == "khop"


def test_tich_hop_tat_co_khong_doi(monkeypatch, tat):
    assert _chay_bong(monkeypatch, A3_GIA, dat_nd=True)["qd_trang_thai"] == "khong_khop"


# ---------- dữ liệu thật ----------

def _chon(ket, bo=()):
    return quy_dao.chon_ket_qua(_ket([x for x in ket if x["logo"] not in bo]))


def test_du_lieu_that_co_du_ca():
    ids = [v["id"] for v in DU_LIEU]
    assert len(ids) == len(set(ids)) >= 60
    am = {v["id"] for v in DU_LIEU if v["that"] == []}
    assert len(am) >= 7 and {"A5", "LC7"} <= am


def test_du_lieu_that_nham_0(bat):
    """Cờ bật: video có nhãn không được ra khop/ngoai_allowlist với logo không thật (video âm không được qua cổng nhận)."""
    nham = [(v["id"], r["trang_thai"], r["best"]["logo"]) for v in DU_LIEU if v["that"] is not None
            for r in [_chon(v["ket"])] if r["trang_thai"] != "khong_khop" and r["best"]["logo"] not in v["that"]]
    assert nham == []


def _so_cu_moi(monkeypatch, vs, bo):
    monkeypatch.delenv(quy_dao.TEN_CO_TI_SO, raising=False)
    cu = [_chon(v["ket"], bo(v)) for v in vs]
    monkeypatch.setenv(quy_dao.TEN_CO_TI_SO, "1")
    return cu, [_chon(v["ket"], bo(v)) for v in vs]


def test_du_lieu_that_cap_gia_tho_khong_lot_them(monkeypatch):
    """Bỏ logo thật rồi chọn lại: trạng thái cờ bật == cờ tắt ở MỌI cặp giả (vế tỉ số không thêm nhận nào).
    Lỗ hổng cũ (ho2 bỏ đi ⇒ icon_A67 z 16–18,9 lọt luật z≥16) giữ nguyên, ngoài phạm vi cổng này."""
    gia = [v for v in DU_LIEU if v["that"]]
    cu, moi = _so_cu_moi(monkeypatch, gia, lambda v: v["that"])
    assert [v["id"] for v, a, b in zip(gia, cu, moi) if a["trang_thai"] != b["trang_thai"]] == []


def test_du_lieu_that_logo_la_quy_dao_1_logo_luon_qua_cong_noi_dung(monkeypatch):
    """Bỏ logo thật + mọi logo anh em cùng quỹ đạo (giả lập logo lạ trên quỹ đạo 1-logo): mọi ca cờ bật đạt mà cờ tắt không đạt
    PHẢI mang nho_ti_so (⇒ danh_gia_bong buộc cổng nội dung chặn)."""
    gia, so_ca = [v for v in DU_LIEU if v["that"]], 0
    for v in gia:
        qd_that = {x["quy_dao"] for x in v["ket"] if x["logo"] in v["that"]}
        for lg in {x["logo"] for x in v["ket"] if x["quy_dao"] in qd_that and x["logo"] not in v["that"]}:
            giu = {lg}
            bo = lambda v, giu=giu, qd_that=qd_that: {x["logo"] for x in v["ket"] if x["quy_dao"] in qd_that and x["logo"] not in giu}
            cu, moi = _so_cu_moi(monkeypatch, [v], bo)
            if moi[0]["trang_thai"] != cu[0]["trang_thai"]:
                assert moi[0]["nho_ti_so"], (v["id"], lg)
                so_ca += 1
    assert so_ca >= 2  # đo 11/12: A3→icon_A67, A7→icon_A3 — tránh xanh rỗng khi fixture đổi


def test_du_lieu_that_giu_dung(monkeypatch):
    """Mọi video luật cũ nhận đúng vẫn nhận đúng khi bật cờ."""
    co = [v for v in DU_LIEU if v["that"]]
    cu, moi = _so_cu_moi(monkeypatch, co, lambda v: ())
    dung = lambda rs: {v["id"] for v, r in zip(co, rs) if r["trang_thai"] == "khop" and r["best"]["logo"] in v["that"]}
    assert dung(cu) <= dung(moi)


def test_du_lieu_that_n100_duoc_nhan(monkeypatch):
    """n100 thật (icon_lynix z 14,52, hạng nhì 4,84): cờ tắt ⇒ khong_khop; cờ bật ⇒ khop đúng logo, nho_ti_so."""
    v = next(v for v in DU_LIEU if v["id"] == "n100")
    cu, moi = _so_cu_moi(monkeypatch, [v], lambda v: ())
    assert cu[0]["trang_thai"] == "khong_khop"
    assert (moi[0]["trang_thai"], moi[0]["best"]["logo"], moi[0]["nho_ti_so"]) == ("khop", "icon_lynix", True)


def test_du_lieu_that_chua_nhan_khong_doi(monkeypatch):
    """Video chưa có nhãn: bật cờ không đổi trạng thái nào (vế tỉ số chỉ thêm ca đã kiểm bằng mắt)."""
    chua = [v for v in DU_LIEU if v["that"] is None]
    assert chua
    cu, moi = _so_cu_moi(monkeypatch, chua, lambda v: ())
    assert [r["trang_thai"] for r in moi] == [r["trang_thai"] for r in cu]
