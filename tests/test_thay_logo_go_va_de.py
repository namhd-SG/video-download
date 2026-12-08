"""P1 plan R2: gỡ logo cũ + đè logo mới trên ROI có đệm, quy đổi khổ (W/720, H/1280). Dữ liệu tổng hợp, không video khách."""
import hashlib
import json
import shutil
from pathlib import Path

import cv2
import numpy as np
import pytest

from tiktok_music_downloader.thay_logo import nhat_ky
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de import nap
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de.ban_do import BanDo
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de.can_tu_the import can_tu_the, mat_na_vuong, mau_can, xam
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de.logo_moi import LogoMoi

REF = Path("/Volumes/DevSSD/offload/thay-logo-ref-261130")  # chỉ để test hồi quy ngoài repo (bỏ qua nếu vắng)
MUC = nap.MUC_RENDER
KHO = [(720, 1280), (1080, 1920), (360, 640)]


def _nguon(muc):
    return np.load(nap.THU_MUC_RENDER / f"bd_{muc}.npz", allow_pickle=False)


def tong_hop(muc, w, h, cx, cy, g, seed=0):
    """Nền mượt + nhiễu nhẹ, rồi trộn logo cũ J = a·C + (1−a)·I đúng mô hình (cx,cy theo khổ chuẩn 720×1280). Trả (I, J)."""
    z = _nguon(muc)
    ae = z["a"].mean(2)
    S = ae.shape[0]
    bd = nap.nap_ban_do(muc)
    a0 = bd.a0
    C0 = np.where(ae[..., None] > 0.05, z["aC"] / np.maximum(ae[..., None], 1e-3), 0).clip(0, 255).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    rng = np.random.default_rng(seed)
    I = np.stack([80 + 70 * xx / w, 110 + 40 * yy / h, 90 + 50 * (xx + yy) / (w + h)], -1) + rng.normal(0, 1.0, (h, w, 3))
    I = I.clip(0, 255).astype(np.uint8)
    s = w / 720
    M = cv2.getRotationMatrix2D((S / 2, S / 2), g, s)
    M[:, 2] += (cx * w / 720 - S / 2, cy * h / 1280 - S / 2)
    aw = cv2.warpAffine(a0, M, (w, h), flags=cv2.INTER_LINEAR)[..., None]
    Cw = cv2.warpAffine(C0, M, (w, h), flags=cv2.INTER_LINEAR)
    J = (aw * Cw + (1 - aw) * I.astype(np.float32)).round().clip(0, 255).astype(np.uint8)
    return I, J


def _roi_doi(truoc, sau):
    d = np.any(truoc != sau, axis=2)
    ys, xs = np.where(d)
    return (ys.min(), ys.max(), xs.min(), xs.max()) if len(ys) else None


# ---------- (i) ROI-only ----------
@pytest.mark.parametrize("muc", MUC)
def test_go_va_de_chi_doi_trong_roi(muc):
    _, J = tong_hop(muc, 720, 1280, 300, 500, 20)
    bd = nap.nap_ban_do(muc)
    r, a, roi = bd.go(J, 300, 500, 20)
    y0, y1, x0, x1 = roi
    assert (y1 - y0) * (x1 - x0) < 0.15 * J.shape[0] * J.shape[1]
    ngoai = np.ones(J.shape[:2], bool)
    ngoai[y0:y1, x0:x1] = False
    assert np.array_equal(r[ngoai], J[ngoai]), "đổi px ngoài ROI (go)"
    assert (r != J).any()
    assert a.shape == (y1 - y0, x1 - x0)
    lm = LogoMoi(111, 0.7)
    o, am, roi2 = lm.de(r, 300, 500, 20)
    y0, y1, x0, x1 = roi2
    ngoai = np.ones(J.shape[:2], bool)
    ngoai[y0:y1, x0:x1] = False
    assert np.array_equal(o[ngoai], r[ngoai]), "đổi px ngoài ROI (de)"
    assert (o != r).any()


# ---------- (ii) khổ khác ----------
@pytest.mark.parametrize("w,h", KHO)
def test_go_va_de_theo_ty_le_khung(w, h):
    cx, cy, g = 330, 610, 35
    I, J = tong_hop("ho1", w, h, cx, cy, g)
    bd = nap.nap_ban_do("ho1")
    r, a, roi = bd.go(J, cx, cy, g)
    s = w / 720
    sx, sy = w / 720, h / 1280
    # vùng đổi nằm quanh (cx·sx, cy·sy), cỡ ∝ s
    bb = _roi_doi(J, r)
    assert bb is not None
    ym, xm = (bb[0] + bb[1]) / 2, (bb[2] + bb[3]) / 2
    assert abs(xm - cx * sx) < 3 * s + 1 and abs(ym - cy * sy) < 3 * s + 1
    rong = bb[3] - bb[2] + 1
    assert 0.6 * 84 * s < rong < 1.45 * bd.S * s * 1.05
    d = np.abs(r.astype(int) - I.astype(int))[roi[0]:roi[1], roi[2]:roi[3]].mean()
    assert d < 3.0, d
    # căn tư thế: lệch tâm đúng tỷ lệ, kết quả trả theo khổ chuẩn
    G = xam(J)
    mau, mk = mau_can(bd), mat_na_vuong(bd.S)
    cn = can_tu_the(G, mau, mk, cx + 1.5, cy - 1.0, g + 1.0)
    assert cn is not None
    assert abs(cn[0] - cx) < 0.7 and abs(cn[1] - cy) < 0.7, cn
    # đè: tâm vùng đục mới trùng (cx,cy) theo khổ
    o, am, roi2 = LogoMoi(111, 1.0).de(r, cx, cy, g)
    bb2 = _roi_doi(r, o)
    assert abs((bb2[2] + bb2[3]) / 2 - cx * sx) < 0.08 * 111 * s + 2
    assert 0.5 * 111 * s < (bb2[3] - bb2[2] + 1) < 1.35 * 111 * s


# ---------- (iii) tràn mép ----------
@pytest.mark.parametrize("cx,cy", [(5, 5), (715, 1275), (360, 3), (-150, 640), (900, 1500), (2, 640)])
@pytest.mark.parametrize("w,h", [(720, 1280), (360, 640)])
def test_logo_tran_mep_khong_loi(cx, cy, w, h):
    rng = np.random.default_rng(1)
    f = rng.integers(0, 255, (h, w, 3), dtype=np.uint8)
    for muc in MUC:
        bd = nap.nap_ban_do(muc)
        r, a, roi = bd.go(f, cx, cy, 45, 1.0, sm=1.0)
        assert r.shape == f.shape and r.dtype == np.uint8
        o, _, _ = LogoMoi(111, 0.3).de(r, cx, cy, 45, 1.2)
        assert o.shape == f.shape
        G = xam(f)
        cn = can_tu_the(G, mau_can(bd), mat_na_vuong(bd.S), cx, cy, 45)
        if cx < 60 or cy < 60 or cx > 660 or cy > 1220:
            assert cn is None  # chạm mép ⇒ không căn
    # logo hoàn toàn ngoài khung ⇒ giữ nguyên
    r, a, roi = nap.nap_ban_do("ho1").go(f, -500, -500, 0)
    assert np.array_equal(r, f)


# ---------- (iv) băm tài nguyên ----------
@pytest.mark.parametrize("ten", ["LOGO_vuong.png", "bd_ho1.npz", "bd_icon_A67_B3.npz", "k_ho1.json"])
def test_dot_bien_mot_byte_doi_phien_ban(tmp_path, monkeypatch, ten):
    goc = Path(nhat_ky.__file__).resolve().parent
    bao = tmp_path / "thay_logo"
    shutil.copytree(goc, bao, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(nhat_ky, "__file__", str(bao / "nhat_ky.py"))
    truoc = nhat_ky.phien_ban_thuat_toan()
    assert nhat_ky.phien_ban_thuat_toan() == truoc
    p = bao / "tai_nguyen" / "quy_dao" / "render" / ten
    b = bytearray(p.read_bytes())
    b[len(b) // 2] ^= 0x01
    p.write_bytes(bytes(b))
    assert nhat_ky.phien_ban_thuat_toan() != truoc, ten


# ---------- (v)(vi) bd riêng, không A4 ----------
def test_a67_va_a67_b3_nap_dung_bd_rieng():
    x, y = nap.nap_ban_do("icon_A67"), nap.nap_ban_do("icon_A67_B3")
    assert x is not y
    za, zb = _nguon("icon_A67"), _nguon("icon_A67_B3")
    assert not np.array_equal(za["aC"], zb["aC"])
    assert np.array_equal(x.aC, za["aC"]) and np.array_equal(y.aC, zb["aC"])
    for m in MUC:
        z = _nguon(m)
        assert z["a"].dtype == np.float32 and z["aC"].dtype == np.float32 and z["a"].ndim == 3


def test_khong_co_bd_icon_a4():
    assert not list(nap.THU_MUC_RENDER.glob("*A4*")) and not list(nap.THU_MUC_RENDER.glob("*learna*"))
    assert "icon_A4" not in nap.MUC_RENDER
    with pytest.raises(ValueError):
        nap.nap_ban_do("icon_A4")
    assert sorted(p.name for p in nap.THU_MUC_RENDER.glob("bd_*.npz")) == sorted(f"bd_{m}.npz" for m in MUC)


def test_manifest_khop_tai_nguyen_va_khong_duong_cung():
    mf = json.loads((nap.THU_MUC_RENDER / "MANIFEST.json").read_text(encoding="utf-8"))
    for ten, m in mf["tep"].items():
        assert hashlib.sha256((nap.THU_MUC_RENDER / ten).read_bytes()).hexdigest() == m["sha256"], ten
    assert {"LOGO_vuong.png", "k_ho1.json", *(f"bd_{m}.npz" for m in MUC)} == set(mf["tep"])
    nguon = Path(nap.__file__).resolve().parent
    for p in nguon.glob("*.py"):
        assert "Volumes" not in p.read_text(encoding="utf-8"), p


def test_k_ho1_noi_suy_theo_thoi_gian():
    k = {int(a): b for a, b in json.loads((nap.THU_MUC_RENDER / "k_ho1.json").read_text()).items()}
    for n in (150, 166, 320, 5):
        assert nap.k_ho1_tai(n, 25.0) == pytest.approx(k.get(n, 1.0))
    # 50 fps: khung 2n ứng khung n của bảng 25 fps; khung lẻ = trung bình hai khung kề
    assert nap.k_ho1_tai(332, 50.0) == pytest.approx(k.get(166, 1.0))
    assert nap.k_ho1_tai(333, 50.0) == pytest.approx(0.5 * (k.get(166, 1.0) + k.get(167, 1.0)))
    assert nap.k_ho1_tai(10_000, 25.0) == 1.0


# ---------- (vii) hồi quy số ----------
@pytest.mark.parametrize("muc", MUC)
def test_go_tong_hop_sai_so_nho(muc):
    I, J = tong_hop(muc, 720, 1280, 360, 640, 50)
    r, a, roi = nap.nap_ban_do(muc).go(J, 360, 640, 50)
    y0, y1, x0, x1 = roi
    err = np.abs(r.astype(int) - I.astype(int))[y0:y1, x0:x1]
    errj = np.abs(J.astype(int) - I.astype(int))[y0:y1, x0:x1]
    # icon_xanh_la / icon_lynix mờ hơn (a ≤ 0,29 / ≤ 0,27) nên logo tổng hợp lộ ít hơn; mẫu cũ giữ ngưỡng 30 như trước
    lo_ro = 20 if muc in ("icon_xanh_la", "icon_lynix") else 30
    assert errj.max() > lo_ro and err.mean() < 0.8 and np.percentile(err, 99) <= 6, (err.mean(), np.percentile(err, 99))


@pytest.mark.skipif(not (REF / "goc" / "v10.mp4").exists(), reason="không có khung dev ngoài repo")
def test_go_khop_script_v7_cu_tren_khung_dev_that():
    """Khung ho1 thật (v10, tư thế chung pose_cuoi, gồm khung logo sát mép trái) ở 720×1280: bản ROI so script v7 cũ chạy toàn khung.
    Ngưỡng: lệch tối đa 2 mức xám/px (đo thực = 0)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("bd_cu", REF / "loi" / "ban_do_logo_cu.py")
    cu = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cu)
    P = {int(k): v for k, v in json.loads((REF / "ho1" / "pose_cuoi.json").read_text()).items()}
    z = np.load(REF / "ho1" / "logo_ho1.npz")
    bd_cu = cu.BanDo(z["a"], z["aC"], a_hang_loi=0.2, loi=0.6)
    cap = cv2.VideoCapture(str(REF / "goc" / "v10.mp4"))
    da_so = 0
    for n in (10, 90, 200, 300, 420):
        if n not in P:
            continue
        cap.set(cv2.CAP_PROP_POS_FRAMES, n)
        ok, f = cap.read()
        assert ok
        cx, cy, g = P[n][:3]
        ref, _ = bd_cu.go(f, cx, cy, g, 1.0)
        r, a, roi = nap.nap_ban_do("ho1").go(f, cx, cy, g, 1.0)
        d = np.abs(r.astype(int) - ref.astype(int))
        assert d.max() <= 2, (n, d.max())
        assert (ref != f).any()
        da_so += 1
    cap.release()
    assert da_so >= 3


@pytest.mark.skipif(not (REF / "goc" / "v10.mp4").exists(), reason="không có khung dev ngoài repo")
def test_can_tu_the_khop_script_v7_cu_va_ben_theo_khung():
    """720×1280: trùng can_va_cong.can_tu_the cũ (ngưỡng 0,01 px); 1080×1920 / 360×640 (resize khung dev): lệch ≤1 px chuẩn, ≤1° so bản 720."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("cv_cu", REF / "loi" / "can_va_cong.py")
    cu = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cu)
    P = {int(k): v for k, v in json.loads((REF / "ho1" / "pose_cuoi.json").read_text()).items()}
    z = np.load(REF / "ho1" / "logo_ho1.npz")
    mau_cu = cu.thong_cao(cu.xam(np.clip(z["aC"], 0, 255).astype(np.uint8)))
    mk = np.zeros((120, 120), np.float32)
    mk[14:106, 14:106] = 1
    bd = nap.nap_ban_do("ho1")
    cap = cv2.VideoCapture(str(REF / "goc" / "v10.mp4"))
    dem = 0
    for n in (0, 454):
        cap.set(cv2.CAP_PROP_POS_FRAMES, n)
        ok, f = cap.read()
        cx, cy, g = P[n][:3]
        cu_kq = cu.can_tu_the(cu.xam(f), mau_cu, mk, cx, cy, g)
        assert cu_kq is not None
        for w, h in KHO:
            ff = f if w == 720 else cv2.resize(f, (w, h), interpolation=cv2.INTER_AREA if w < 720 else cv2.INTER_CUBIC)
            kq = can_tu_the(xam(ff), mau_can(bd), mat_na_vuong(bd.S), cx, cy, g)
            assert kq is not None, (n, w)
            tol = 0.01 if w == 720 else 1.0
            assert abs(kq[0] - cu_kq[0]) <= tol and abs(kq[1] - cu_kq[1]) <= tol and abs(kq[2] - cu_kq[2]) <= (0.01 if w == 720 else 1.0), (n, w, kq, cu_kq)
            dem += 1
    cap.release()
    assert dem == 6
