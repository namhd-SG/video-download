"""Chế độ ref của bộ đề thay logo: validate ref.json, AC1 Micro/Macro tách tập, AC2 dải 3 mốc, AC6 crop + % phủ. Video tổng hợp tự sinh."""
import importlib.util
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

S = Path(__file__).resolve().parent.parent / "scripts"
_spec = importlib.util.spec_from_file_location("bo_de_thay_logo", S / "bo_de_thay_logo.py")
bd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bd)
import sys  # noqa: E402

sys.path.insert(0, str(S))
import bo_de_thay_logo_ref as ref  # noqa: E402


def video(p: Path, giay=4, fps=10, w=160, h=120):
    vw = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    assert vw.isOpened()
    for i in range(giay * fps):
        vw.write(np.full((h, w, 3), (i * 5) % 255, np.uint8))
    vw.release()


def mk(id, tap="test", ho="h1", doan=None, **kw):
    return {"id": id, "file": f"goc/{id}.mp4", "ho": ho, "tap": tap, "da_dat_truoc": False, "nguon_nhan": "user_duyet",
            "doan": [{"t0": 1, "t1": 3, "box": [20, 20, 40, 30]}] if doan is None else doan, **kw}


def ghi_ref(tmp, vs):
    p = tmp / "ref.json"
    p.write_text(json.dumps({"phien_ban": 1, "video": vs}))
    return p


def kq(d: Path, id, tt, rc=0, mp4=True):
    (d / id).mkdir(parents=True)
    (d / id / "kq.json").write_text(json.dumps({"rc": rc, "kq": {"trang_thai": tt}}))
    if mp4:
        video(d / id / "ra.mp4")


@pytest.mark.parametrize("sua", [
    lambda v: v.update(tap="x"), lambda v: v.update(nguon_nhan="?"), lambda v: v.pop("ho"), lambda v: v.update(da_dat_truoc=1),
    lambda v: v.update(doan=[{"t0": 3, "t1": 1, "box": [1, 1, 2, 2]}]), lambda v: v.update(doan=[{"t0": 0, "t1": 1}]),
    lambda v: v.update(doan=[{"t0": 0, "t1": 1, "box": [1, 1, 0, 2]}]),
    lambda v: v.update(doan=[{"t0": 0, "t1": 1, "box": [1, 1, 2, 2], "quy_dao": []}])])
def test_validate_tu_choi_ref_sai(tmp_path, sua):
    v = mk("a")
    sua(v)
    with pytest.raises(ref.RefLoi):
        ref.doc_ref(ghi_ref(tmp_path, [v]))


def test_validate_id_trung_va_tep_hong(tmp_path):
    with pytest.raises(ref.RefLoi):
        ref.doc_ref(ghi_ref(tmp_path, [mk("a"), mk("a")]))
    (tmp_path / "x.json").write_text("{")
    with pytest.raises(ref.RefLoi):
        ref.doc_ref(tmp_path / "x.json")


def test_box_tai_noi_suy_quy_dao(tmp_path):
    v = ref.doc_ref(ghi_ref(tmp_path, [mk("a", doan=[{"t0": 0, "t1": 2, "quy_dao": [
        {"t": 2, "box": [20, 0, 10, 10]}, {"t": 0, "box": [0, 0, 10, 10]}]}])]))[0]
    assert ref.box_tai(v["doan"][0], 1) == [10, 0, 10, 10] and ref.box_tai(v["doan"][0], 5) == [20, 0, 10, 10]


def test_ac1_micro_macro_tach_dev_test_va_thieu_khong_xong(tmp_path):
    vs = [mk("a", ho="h1"), mk("b", ho="h1"), mk("c", ho="h1"), mk("d", ho="h2"), mk("e", tap="dev", ho="h3")]
    d = tmp_path / "ra"
    kq(d, "a", "render", mp4=False)
    kq(d, "b", "cho_nguoi", mp4=False)
    kq(d, "c", "render", rc=1, mp4=False)  # rc≠0 ⇒ không Xong
    kq(d, "d", "render", mp4=False)
    kq(d, "e", "loi", mp4=False)
    a = ref.ac1(ref.doc_ref(ghi_ref(tmp_path, vs)), d)
    assert a["test"]["xong"] == 2 and a["test"]["so_video"] == 4 and a["test"]["micro"] == 0.5
    assert a["test"]["macro"] == round((1 / 3 + 1) / 2, 4) and a["test"]["thieu"] == ["c"]
    assert a["dev"]["xong"] == 0 and a["dev"]["micro"] == 0.0


def test_ac1_thu_muc_thieu_la_thieu(tmp_path):
    a = ref.ac1(ref.doc_ref(ghi_ref(tmp_path, [mk("a")])), tmp_path / "khong-co")
    assert a["test"]["xong"] == 0 and a["test"]["thieu"] == ["a"]


def test_ac2_ac6_va_phu(tmp_path):
    vs = ref.doc_ref(ghi_ref(tmp_path, [mk("a"), mk("b", tap="dev", doan=[])]))
    d, ra = tmp_path / "ra", tmp_path / "bc"
    kq(d, "a", "render")
    kq(d, "b", "render")
    a2 = ref.ac2(vs, d, ra)
    img = cv2.imread(a2["a"])
    assert a2["b"] is None and img.shape[0] == ref.CAO_O and img.shape[1] > 3 * 100  # 1 đoạn = 1 hàng 3 ô
    q = ref.ac6_quet(vs, d, ra)
    assert sorted(q["a"], key=int) == ["1", "2", "3"] and "b" not in q  # giây trong [1,3]
    crop = cv2.imread(q["a"]["1"]["anh"])
    assert crop.shape[:2] == (43, 57)  # box 40x30 + lề 20% mỗi bên (+1 px làm tròn)
    assert (ra / "ac6" / "a" / "luoi.jpg").exists()
    p = ref.ac6_phu(vs, q, {"a": {"1": False, "2": True, "3": False}})["test"]
    assert p["phu"] == round(2 / 3, 4) and p["ds_lo"] == ["a@2s"] and p["chua_xac_nhan"] == 0
    p = ref.ac6_phu(vs, q, {"a": {"1": False}})["test"]
    assert p["khung_da_xac_nhan"] == 1 and p["chua_xac_nhan"] == 2 and p["phu"] == 1.0
    assert ref.ac6_phu(vs, q, {})["test"]["phu"] is None


def test_cli_ref_end_to_end_va_rc3_khi_ref_hong(tmp_path, capsys):
    p = ghi_ref(tmp_path, [mk("a")])
    d, ra = tmp_path / "ra", tmp_path / "bc"
    kq(d, "a", "render")
    xn = tmp_path / "xn.json"
    xn.write_text(json.dumps({"a": {"1": False, "2": False, "3": False}}))
    assert bd.main(["ref", str(p), "--ket-qua", str(d), "--ra", str(ra), "--xac-nhan", str(xn)]) == 0
    out = capsys.readouterr().out
    assert "AC1 [test]" in out and "AC6 [test]: phủ 100.0%" in out
    j = json.loads((ra / "bao-cao-ref.json").read_text())
    assert j["ac1"]["test"]["micro"] == 1.0 and j["ac6_phu"]["test"]["phu"] == 1.0
    p.write_text("{}")
    assert bd.main(["ref", str(p), "--ket-qua", str(d)]) == 3
