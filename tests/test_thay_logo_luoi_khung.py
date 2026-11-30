"""Lưới khung gửi agy (plan 261130 §P1 gạch 1): chọn khung 1 fps ≤24, ghép lưới, map ô↔khung, đổi toạ độ ô↔lưới↔khung, relay đường lưới."""
import json

import pytest

cv2 = pytest.importorskip("cv2", reason="cần opencv")
import numpy as np  # noqa: E402

from tiktok_music_downloader.thay_logo import hoc_mau_agy, luoi_khung as lk, relay_may_dev  # noqa: E402
from tiktok_music_downloader.thay_logo.hop_thu import HopThu  # noqa: E402
from tiktok_music_downloader.thay_logo.nguon_khung import NguonKhungMang  # noqa: E402


def _nguon(n, fps=30.0, hong=frozenset()):
    class N(NguonKhungMang):
        def doc(self, i):
            return None if i in hong else super().doc(i)
    return N([np.full((64, 36), 10 + i % 200, np.uint8) for i in range(n)], fps=fps)


@pytest.mark.parametrize("n,fps,dem", [(1, 30, 1), (30, 30, 1), (31, 30, 2), (300, 30, 10), (720, 30, 24), (721, 30, 24),
                                       (3000, 30, 24), (50, 25, 2)])
def test_chon_khung_luoi_dem_va_tran(n, fps, dem):
    ds = lk.chon_khung_luoi(n, fps)
    assert len(ds) == dem <= lk.TRAN_O and ds == sorted(set(ds)) and 0 <= ds[0] and ds[-1] < n


def test_video_ngan_lay_1_fps_giua_giay_va_dai_gian_deu():
    assert lk.chon_khung_luoi(150, 30) == [15, 45, 75, 105, 135]
    dai = lk.chon_khung_luoi(6000, 30)  # 200 s ⇒ 24 khung giãn đều, phủ đầu→cuối
    assert len(dai) == 24 and dai[0] < 6000 / 24 and dai[-1] > 6000 * 23 / 24 and max(b - a for a, b in zip(dai, dai[1:])) <= 6000 / 24 + 1
    assert lk.chon_khung_luoi(0, 30) == []


def test_ghep_luoi_kich_thuoc_so_o_va_o_thua_den():
    khung = [np.full((640, 360), 200, np.uint8) for _ in range(3)]
    anh = cv2.imdecode(np.frombuffer(hoc_mau_agy.ghep_luoi(khung), np.uint8), cv2.IMREAD_GRAYSCALE)
    cao_o = round(lk.RONG_O * 640 / 360)
    assert anh.shape == (lk.HANG * cao_o, lk.RONG_LUOI)
    o = lambda h, c: anh[h * cao_o:(h + 1) * cao_o, c * lk.RONG_O:(c + 1) * lk.RONG_O]  # noqa: E731
    assert all(o(0, c)[cao_o // 2:].mean() > 150 for c in range(3))  # 3 ô đầu có hình
    assert o(0, 2)[:30].min() == 0 and o(0, 2)[:30].max() == 255  # có tag số (đen + chữ trắng) ở mép trên
    assert o(0, 3).max() <= 3 and o(4, 4).max() <= 3  # ô thừa đen
    assert len(hoc_mau_agy.ghep_luoi(khung)) < 2_000_000
    assert hoc_mau_agy.ghep_luoi([]) is None


def test_dat_viec_luoi_bang_o_khung_ngan_dai_va_khung_doc_truot(tmp_path):
    hop = HopThu(tmp_path / "hop")
    assert hoc_mau_agy.dat_viec(_nguon(150), hop, 1) == 2  # 5 s ⇒ 5 ô
    bang = json.loads((hop.goc / "1" / "khung.json").read_text())
    luoi = next(v for v in bang.values() if v["vai"] == "luoi")
    cuoi = next(v for v in bang.values() if v["vai"] == "man_ket")
    assert luoi["o"] == [15, 45, 75, 105, 135] and cuoi["khung"] == 150 - 1 - 9
    # video dài ⇒ ≤ 24 ô
    hoc_mau_agy.dat_viec(_nguon(1500), hop, 2)
    assert len(next(v for v in json.loads((hop.goc / "2" / "khung.json").read_text()).values() if v["vai"] == "luoi")["o"]) == 24
    # khung đọc trượt bị bỏ, ô dồn lại (không đoán): bảng chỉ giữ khung đọc được
    hoc_mau_agy.dat_viec(_nguon(150, hong={45, 75}), hop, 3)
    luoi3 = next(v for v in json.loads((hop.goc / "3" / "khung.json").read_text()).values() if v["vai"] == "luoi")
    assert luoi3["o"] == [15, 105, 135]
    # tất cả trượt ⇒ không đặt gì
    assert hoc_mau_agy.dat_viec(_nguon(60, hong=set(range(60))), hop, 4) == 0


def test_cuoi_khong_doc_duoc_thi_chi_con_anh_luoi(tmp_path):
    hop = HopThu(tmp_path / "hop")
    assert hoc_mau_agy.dat_viec(_nguon(150, hong={140}), hop, 1) == 1
    n = _nguon(150)
    ng = hoc_mau_agy.dat_viec(n, hop, 2)
    assert ng == 2


@pytest.mark.parametrize("so,box", [(1, [100, 100, 200, 200]), (7, [0, 0, 1000, 1000]), (24, [900, 800, 1000, 1000]), (13, [333, 444, 555, 666])])
def test_doi_toa_do_o_luoi_o_khu_hoi(so, box):
    g = lk.box_o_sang_luoi(so, box)
    h, c = lk.o_to_vi_tri(so)
    assert g and all(0 <= v <= 1000 for v in g)
    chi_so, loc = lk.box_luoi_sang_o(g)
    assert chi_so == so - 1 and all(abs(a - b) <= 5 for a, b in zip(loc, box)) and (h, c) == divmod(so - 1, lk.COT)


def test_doi_toa_do_gia_tri_hong():
    assert lk.box_o_sang_luoi(0, [1, 2, 3, 4]) is None and lk.box_o_sang_luoi(26, [1, 2, 3, 4]) is None
    assert lk.box_o_sang_luoi(True, [1, 2, 3, 4]) is None and lk.box_o_sang_luoi(1, [5, 5, 5, 9]) is None
    assert lk.box_o_sang_luoi(1, [1, 2, 3]) is None and lk.box_luoi_sang_o([1, 2, 3]) is None
    assert lk.box_o_sang_luoi(1, [0, 0, 1, 1]) is None  # mỏng hơn 1 đơn vị lưới ⇒ bỏ


def test_chon_khung_day_pm1s_4fps_chi_cho_hit():
    ds = lk.chon_khung_day([300], 900, 30)
    assert ds == [270, 276, 284, 292, 300, 308, 316, 324, 330]  # bước ≈4 fps (8 khung), đối xứng, đủ hai mút ±1 s
    assert lk.chon_khung_day([300], 900, 30, da_co={ds[0], ds[1]}) == ds[2:]
    assert min(lk.chon_khung_day([2], 900, 30)) >= 0 and lk.chon_khung_day([898], 900, 30)[-1] <= 899  # kẹp biên video
    nhieu = lk.chon_khung_day(list(range(0, 3000, 100)), 3000, 30)
    assert len(nhieu) <= lk.TRAN_O and nhieu == sorted(nhieu)
    assert lk.chon_khung_day([], 900, 30) == []


def test_rong_jpeg_nhan_ra_luoi_voi_khung_roi():
    khung = hoc_mau_agy.ghep_luoi([np.full((640, 360), 9, np.uint8)])
    assert lk.rong_jpeg(khung) == lk.RONG_LUOI
    assert lk.rong_jpeg(hoc_mau_agy._jpeg(np.zeros((640, 360), np.uint8), 360)) == 360
    assert lk.rong_jpeg(b"\xff\xd8\xff") is None and lk.rong_jpeg(b"abc") is None


# ------------------------------------------------------------------ relay: đường lưới

U = "a" * 32


def _item(cells):
    return {"items": [{"file": f"/x/{U}.jpg", "cells": cells}]}


def _wm(box, label="logo"):
    return {"label": label, "box_2d": box}


def test_ghep_ket_qua_luoi_doi_toa_do_bo_o_man_ket_o_hong_va_nhan_nha():
    ra = _item([{"so": 1, "endcard": False, "watermarks": [_wm([0, 0, 500, 500])]},
                {"so": 7, "endcard": True, "watermarks": [_wm([0, 0, 500, 500])]},     # ô màn kết ⇒ bỏ box
                {"so": 99, "endcard": False, "watermarks": [_wm([0, 0, 500, 500])]},   # ô không tồn tại
                {"so": 2, "endcard": False, "watermarks": [_wm([0, 0, 500]), _wm([0, 0, 5000, 5]),  # box hỏng
                                                          _wm([100, 100, 200, 200], "AstroNex")]},     # logo nhà
                {"so": 6, "endcard": False, "watermarks": [_wm([0, 0, 1000, 1000], "Learna")]}])
    kq = relay_may_dev.ghep_ket_qua([{"job_id": 1, "anh": [U]}], ra)
    it = kq[1]["items"][0]
    assert it["man_ket"] is False
    assert it["watermarks"] == [{"box_2d": [0, 0, 100, 100], "cum": 0}, {"box_2d": [200, 0, 400, 200], "cum": 1}]


def test_ghep_ket_qua_luoi_qua_8_watermark_rai_deu_khong_cat_duoi():
    cells = [{"so": k + 1, "endcard": False, "watermarks": [_wm([100, 100, 300, 300])]} for k in range(24)]
    wms = relay_may_dev.ghep_ket_qua([{"job_id": 1, "anh": [U]}], _item(cells))[1]["items"][0]["watermarks"]
    assert len(wms) == 8
    hang = sorted({w["box_2d"][0] // 200 for w in wms})  # phủ nhiều hàng lưới, không chỉ 8 ô đầu
    assert len(hang) >= 4


def test_goi_agy_chon_duong_theo_be_rong_anh(monkeypatch, tmp_path):
    import subprocess
    cac = []

    def gia(cmd, **k):
        cac.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, json.dumps({"status": "SUCCESS", "structured_output": {"items": [{"file": "x"}]}}), "")
    monkeypatch.setattr(relay_may_dev.subprocess, "run", gia)
    monkeypatch.setattr(relay_may_dev, "MODEL", "model-thu")
    pl, pr = tmp_path / ("1" * 32 + ".jpg"), tmp_path / ("2" * 32 + ".jpg")
    pl.write_bytes(hoc_mau_agy.ghep_luoi([np.zeros((640, 360), np.uint8)]))
    pr.write_bytes(hoc_mau_agy._jpeg(np.zeros((640, 360), np.uint8), 360))
    assert len(relay_may_dev.goi_agy([pr, pl])["items"]) == 2 and len(cac) == 2  # lô lẫn ⇒ hai lời gọi, gộp items
    schema = lambda c: json.loads(c[c.index("--json-schema") + 1])  # noqa: E731
    assert "cells" in json.dumps(schema(cac[1])) and "cells" not in json.dumps(schema(cac[0]))
    assert str(pl) in cac[1][2] and str(pr) not in cac[1][2] and "5 cot x 5 hang" in cac[1][2]
    assert all(c[c.index("--model") + 1] == "model-thu" and "--dangerously-skip-permissions" not in c for c in cac)
    cac.clear()
    relay_may_dev.goi_agy([pr])
    assert len(cac) == 1 and "cells" not in json.dumps(schema(cac[0]))  # chỉ ảnh rời ⇒ đường cũ, đúng 1 lời gọi
