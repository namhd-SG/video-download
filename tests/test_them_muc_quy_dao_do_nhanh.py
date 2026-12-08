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


def _C(n, s_that, s_gia, tat, K=3):
    """Ứng viên tổng hợp: logo thật đi ngang 10 px/khung; vật thể giả đứng ở (550, 1000); khung trong `tat` logo vắng (điểm 0,22)."""
    C = np.zeros((n, K, 3))
    for i in range(n):
        C[i, 0] = (0.22 if i in tat else s_that, 100 + 10 * i, 300)
        C[i, 1] = (s_gia, 550, 1000)
        C[i, 2] = (0.1, 50, 50)
    return C


@pytest.mark.parametrize("dai", [1, 4, 20])
def test_dp_logo_vang_khong_bi_vat_gia_yeu_bat_coc(dai):
    tat = set(range(50, 50 + dai))
    v = tm.duong_dp(_C(100, 0.8, 0.30, tat))           # vật giả 0,30 < DIEM_TAT
    assert not (v[:, 2] == 1000).any()
    assert all(not np.isfinite(v[i, 1]) or v[i, 1] == 100 + 10 * i for i in range(100))


def test_dp_vat_gia_manh_bi_danh_dau_nghi_ngo():
    tat = set(range(50, 54))
    v = tm.duong_dp(_C(100, 0.8, 0.55, tat))           # vật giả 0,55 > DIEM_TAT ⇒ DP có thể nhảy sang, nhưng phải được BÁO
    gia = [i for i in range(100) if v[i, 2] == 1000]
    assert set(gia) <= set(tm.nghi_ngo(v))


def _doan(idx):
    """Gom chỉ số khung liền nhau thành các đoạn (đầu, cuối)."""
    out = []
    for i in idx:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return out


@pytest.mark.parametrize("s_gia", [0.38, 0.55])
@pytest.mark.parametrize("tat", [range(50, 63), range(50, 70), range(0, 20), range(80, 100)],
                         ids=["giua13", "giua20", "dau20", "cuoi20"])
def test_dp_vat_gia_dai_hoac_dau_cuoi_luon_duoc_bao(s_gia, tat):
    """agy R2b Q5c: logo vắng 13/20 khung (giữa, đầu, cuối video) + vật giả 0,38–0,55 ⇒ khung bị kéo KHÔNG được im lặng:
    đoạn giữa nằm trọn trong nghi_ngo, và mọi đoạn bị kéo có hai biên (trừ biên video) trong nhay_lon."""
    n = 100
    v = tm.duong_dp(_C(n, 0.8, s_gia, set(tat)))
    gia = [i for i in range(n) if v[i, 2] == 1000]
    nl, ng = set(tm.nhay_lon(v)), set(tm.nghi_ngo(v))
    for a, b in _doan(gia):
        assert a == 0 or a in nl, (a, b)
        assert b == n - 1 or b in nl, (a, b)
        if a > 0 and b < n - 1:
            assert set(range(a, b + 1)) <= ng
    # logo thật không bao giờ bị dời khỏi đường của nó
    assert all(not np.isfinite(v[i, 1]) or v[i, 2] == 1000 or v[i, 1] == 100 + 10 * i for i in range(n))


def test_dp_qua_doan_tat_khong_phat_oan_logo_nhanh():
    """Logo đi 30 px/khung (< VAN_MEM) tắt 10 khung: ra khỏi TẮT cách 330 px nhưng chỉ ~30 px/khung ⇒ không nhảy lớn, không vật giả."""
    n, C = 60, np.zeros((60, 2, 3))
    for i in range(n):
        C[i, 0] = (0.22 if 20 <= i < 30 else 0.8, 50 + 30 * i, 300)
        C[i, 1] = (0.1, 700, 1200)
    v = tm.duong_dp(C)
    assert tm.nhay_lon(v) == [] and not (v[:, 2] == 1200).any()
