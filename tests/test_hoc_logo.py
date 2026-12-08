"""scripts/hoc_logo.py + hoc_logo_do_hop.py (B1, 08/12): tự dò hộp logo bay không người khoanh.
Bản 1 (chỉ NCC lặp ở khung xa) bắt nhầm vân cảnh ⇒ bản 2 đòi logo chuyển động KHÁC nền quanh nó."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="cần opencv-python-headless")
_SD = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(_SD))


def _nap(ten):
    spec = importlib.util.spec_from_file_location(ten, _SD / f"{ten}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


DH = _nap("hoc_logo_do_hop")
HL = _nap("hoc_logo")

N, L = 80, 22   # khung, cạnh logo (khổ ½ = 360×640)


def _canh(seed=1):
    """Nền vân ngẫu nhiên LỚN trôi đều sang phải 3 px/khung (máy quay lia) + logo bay chéo 9 px/khung, nảy ở mép.
    Thêm một ô vân TĨNH trên nền (trôi cùng nền) — bản 1 dễ bắt nhầm loại này."""
    r = np.random.default_rng(seed)
    nen = cv2.GaussianBlur(r.integers(0, 255, (640, 360 + 3 * N), dtype=np.uint8), (0, 0), 1.5)
    logo = cv2.GaussianBlur(r.integers(0, 255, (L, L), dtype=np.uint8), (0, 0), 1.0)
    G, vet = [], []
    x, y, vx, vy = 60.0, 100.0, 9.0, 7.0
    for i in range(N):
        f = nen[:, 3 * N - 3 * i: 3 * N - 3 * i + 360].copy()
        xi, yi = int(x), int(y)
        f[yi:yi + L, xi:xi + L] = (0.8 * logo + 0.2 * f[yi:yi + L, xi:xi + L]).astype(np.uint8)
        G.append(f); vet.append((xi + L / 2, yi + L / 2))
        if not 0 <= x + vx <= 360 - L:
            vx = -vx
        if not 0 <= y + vy <= 640 - L:
            vy = -vy
        x += vx; y += vy
    return G, np.array(vet)


def test_do_hop_bat_logo_bay_khong_bat_van_nen():
    G, vet = _canh()
    R = DH.do_hop(G)
    assert R, "phải có ứng viên"
    d = R[0]
    cx, cy = vet[d["khung"]]
    assert np.hypot(d["cx"] / 2 - cx, d["cy"] / 2 - cy) < d["s"] / 2, (d, vet[d["khung"]])
    assert d["mot"] >= 0.5


def test_do_hop_nen_tinh_khong_logo_khong_ung_vien_manh():
    """Không có gì chuyển động khác nền ⇒ không ứng viên điểm cao (mot ≥ 0,5 bị lọc)."""
    r = np.random.default_rng(2)
    nen = cv2.GaussianBlur(r.integers(0, 255, (640, 360 + 3 * N), dtype=np.uint8), (0, 0), 1.5)
    G = [nen[:, 3 * N - 3 * i: 3 * N - 3 * i + 360].copy() for i in range(N)]
    assert all(d["diem"] < 0.5 for d in DH.do_hop(G))


def test_ung_vien_rieng_bo_trung_cung_khung():
    R = [dict(cx=100, cy=100, s=48, khung=5), dict(cx=110, cy=100, s=48, khung=5), dict(cx=110, cy=100, s=48, khung=9),
         dict(cx=140, cy=100, s=48, khung=5), dict(cx=400, cy=100, s=48, khung=5)]
    out = HL.ung_vien_rieng(R, 3)
    assert [(d["cx"], d["khung"]) for d in out] == [(100, 5), (110, 9), (140, 5), (400, 5)]   # 140 cách 40 ≥ 24 ⇒ giữ (76)


@pytest.mark.parametrize("hop,canh", [((0, 0, 48, 48), 66), ((0, 0, 30, 30), 64), ((0, 0, 96, 96), 100)])
def test_canh_uoc_kep(hop, canh):
    assert HL.canh_uoc(hop) == canh


def test_kiem_vet_chan_vet_dung_va_vet_nhay():
    t = np.arange(100.0)
    bay = np.c_[100 + 3 * t, 200 + 2 * t]
    dung = np.c_[np.full(100, 300.0), np.full(100, 500.0)]
    assert HL.kiem_vet(bay, None, [], [5, 6])[2] is True                 # logo thật: bay, ít nghi
    assert HL.kiem_vet(dung, None, [], [])[0] == "dung"                   # bám nhầm vật tĩnh (76)
    assert HL.kiem_vet(dung, None, [], [])[2] is False
    dung_nhay = dung.copy(); dung_nhay[30:60] = (40.0, 60.0); dung_nhay[70:] = (450.0, 900.0)   # nhảy giữa vài chỗ tĩnh (76) vẫn là đứng
    assert HL.kiem_vet(dung_nhay, None, [], [])[0] == "dung"
    assert HL.kiem_vet(bay, None, list(range(30)), list(range(20, 40)))[2] is False   # 40% khung nghi ∪ nhảy (75: 67%)
    assert HL.kiem_vet(bay, None, list(range(10)), list(range(5, 20)))[1] == pytest.approx(0.2)   # hợp, không cộng trùng


@pytest.mark.parametrize("qua,ty,kq", [(True, 0.95, "dat"), (True, 0.7, "can_duyet"), (True, 0.5, "can_dev"), (False, 1.0, "can_dev")])
def test_goi_y_chac_cao_ma_truot_cong_van_can_dev(qua, ty, kq):
    """% chắc 100% không đủ: vết sai cũng đạt 98–100% (mẫu lượt 2 dựng từ chính vết)."""
    assert HL.goi_y(qua, ty) == kq


def test_ghi_anh_chon_moi_ung_vien_mot_hang(tmp_path):
    AC = _nap("hoc_logo_anh_chon")
    kh = [np.full((1280, 720, 3), i, np.uint8) for i in range(50)]
    vet = np.c_[np.linspace(0, 719, 50), np.linspace(0, 1279, 50)]   # chạm cả 2 mép ⇒ ô phải đệm, không lỗi
    thu = [{"ty_chac": 1.0, "ty_nghi": 0.0, "loai": "bay", "qua_cong": True}, {"ty_chac": None}]
    AC.ghi_anh_chon(tmp_path / "uv.jpg", kh, thu, [vet, None])        # hàng 2: mẫu không bắt được ⇒ ô đen
    im = cv2.imread(str(tmp_path / "uv.jpg"))
    assert im.shape == (2 * AC.O, 220 + 4 * AC.O, 3)


def _bc(a_tb, goi_y="dat"):
    return {"so_video": 1, "so_khung": 90, "fps": (30.0,), "logo_rong_cao": [44, 45], "a_p50_p90_max": [a_tb, a_tb, a_tb],
            "hoc_logo": {"goi_y": goi_y, "ty_chac": 1.0, "ty_nghi": 0.1}}


@pytest.mark.parametrize("a_tb,loai", [(0.5, "mo"), (0.97, "kin")])
def test_ghi_goi_qua_bo_doc_kho_logo_prod(tmp_path, a_tb, loai):
    """Gói <ra>/goi/ phải đọc được bằng ĐÚNG kho_muc.doc_manifest của prod (mục mờ có render, mục đục phủ kín không)."""
    from tiktok_music_downloader.thay_logo.quy_dao.kho_muc import doc_manifest
    GOI = _nap("hoc_logo_goi")
    muc = "thu_hoc_logo"
    a = np.zeros((128, 128, 3), np.float32); a[40:88, 40:88] = a_tb
    np.savez(tmp_path / f"logo_{muc}.npz", a=a, aC=a * 200, vung=np.ones((128, 128), np.uint8))
    (tmp_path / f"{muc}_pose.json").write_text('{"T": [0, 1], "diem": [[1, 2], [3, 4]], "nb": 900}')
    goi = GOI.ghi_goi(muc, tmp_path, _bc(a_tb))
    doc_manifest(goi / "muc" / f"{muc}.json", goi)
    m = json.loads((goi / "muc" / f"{muc}.json").read_text())
    assert m["cau_hinh"]["loai"] == loai and m["co_render"] is (loai == "mo")
    assert (goi / "render" / f"bd_{muc}.npz").exists() is (loai == "mo")
    lib = np.load(goi / f"logo_{muc}.npz")
    assert lib["L0"].shape == lib["a"].shape == (128, 128) and str(lib["logo"]) == muc


def test_ghi_goi_chi_bat_khi_dat(tmp_path):
    GOI = _nap("hoc_logo_goi")
    assert GOI.manifest("m", _bc(0.5, "dat"), "x")["bat_cho_phep"] is True
    assert GOI.manifest("m", _bc(0.5, "can_duyet"), "x")["bat_cho_phep"] is False
