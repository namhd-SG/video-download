"""scripts/them_muc_quy_dao.py: dò logo bán trong suốt BAY NHANH (≤ ~100 px/khung), có khung nhảy lệch 1 khung, sát/cắt mép khung (video 76, 08/12).
Cũ: điểm TB 3 kênh ≥ 0,8 + cửa sổ ±28 px ⇒ video 76 chỉ 3/312 khung chắc; mới: thông cao xám + K ứng viên + DP + đệm mép."""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2", reason="cần opencv-python-headless")
_SP = Path(__file__).resolve().parent.parent / "scripts" / "them_muc_quy_dao.py"
spec = importlib.util.spec_from_file_location("them_muc_quy_dao", _SP)
tm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tm)

W, H, L, N = 320, 480, 40, 36


def _dung(seed=0):
    r = np.random.default_rng(seed)
    logo = cv2.GaussianBlur(r.integers(0, 255, (L, L, 3), dtype=np.uint8), (0, 0), 1.2)
    cv2.rectangle(logo, (L // 2 - 1, 0), (L // 2, L - 1), (255, 255, 255), -1)   # vạch dọc như logo thật
    vet = []
    for i in range(N):
        if i == 0:
            p = (L // 2, L // 2)                              # mép trên trái, KHÔNG cắt
        elif i == 20:
            p = (60, 400)                                     # khung nhảy lệch lẻ (có thật ở video 76)
        else:
            p = (W - L // 2 - (i * 7) % 60, 100 + (i * 37) % 340)   # bay nhanh ~37 px/khung, sát mép phải
        vet.append(p)
    khung = []
    for i, (cx, cy) in enumerate(vet):
        bg = cv2.GaussianBlur(r.integers(0, 255, (H, W, 3), dtype=np.uint8), (0, 0), 6) // 1
        bg = np.clip(bg.astype(np.float32) * 2.5 - 150, 0, 255).astype(np.uint8)
        x0, y0 = cx - L // 2, cy - L // 2
        a = 0.55
        roi = bg[y0:y0 + L, x0:x0 + L].astype(np.float32)
        bg[y0:y0 + L, x0:x0 + L] = (a * logo + (1 - a) * roi).astype(np.uint8)
        khung.append(bg)
    return khung, np.array(vet, float)


def test_do_nhanh_sat_mep_va_khung_nhay():
    khung, vet = _dung()
    T = [tm.kenh(khung[0])[0][0:L, 0:L]]
    km, bang, nguon = tm.do_duong([khung], T)
    sai = np.hypot(*(bang - vet).T)
    assert (sai <= 2.0).mean() >= 0.95, np.round(sai, 1)
    assert (nguon == 2).mean() >= 0.9       # chắc ≥ 90% (không dựa nội suy)
    assert sai[20] <= 2.0                   # khung nhảy lệch lẻ KHÔNG bị coi là đốm nhiễu rồi nội suy


def test_uoc_logo_nhan_khung_sat_mep():
    khung, vet = _dung(1)
    a, A, vung, nk = tm.uoc_logo([khung], vet, 32)
    assert nk >= 15 and a.shape == (tm.S, tm.S, 3) and np.isfinite(A).all()
    assert a.max() <= 0.98 and a[vung == 0].max() == 0   # ngoài vùng = 0 (nền ngẫu nhiên quá nhiễu để đo alpha, chỉ kiểm khuôn)
