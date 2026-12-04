"""`dinh_vi`: lọc thông cao cả khung (`_hp(g, SIGMA)`) chỉ MỘT lần mỗi khung, dùng chung cho dò toàn khung và dò quanh neo.
Đầu ra phải TRÙNG KHỚP cách cũ (tính hai lần) — đây là vá hiệu năng, 0 đổi hành vi (agy R3b bước 2a)."""
import numpy as np

from tiktok_music_downloader.thay_logo import dinh_vi as dv
from tiktok_music_downloader.thay_logo.nguon_khung import NguonKhungMang

H, W = 320, 180


def _mau():
    m = np.zeros((24, 40), np.uint8)
    m[4:20, 4:36] = 230
    m[8:16, 10:30] = 40
    return m


def _khung(n=6, seed=7):
    rng = np.random.default_rng(seed)
    mau, out = _mau(), []
    for i in range(n):
        g = rng.integers(60, 120, (H, W), dtype=np.uint8)
        x, y = 20 + 3 * i, 40 + 2 * i
        g[y:y + 24, x:x + 40] = mau
        out.append(g)
    return out, mau


NEO = [(20, 40, 40, 24, 0, 3), (100, 200, 40, 24, 2, 5)]


def _cach_cu(khung, mau, neo):
    """Tái hiện đúng vòng cũ: `_ung_vien_khung` tự tính gf, `_ung_vien_neo` nhận `_hp(g, SIGMA)` tính lại."""
    med = np.clip(mau, 0, 255).astype(np.uint8)
    half = dv.cv2.resize(med, None, fx=0.5, fy=0.5, interpolation=dv.cv2.INTER_AREA)
    tho = [(s, dv._hp(dv.cv2.resize(half, None, fx=s, fy=s, interpolation=dv.cv2.INTER_LINEAR), dv.SIGMA / 2)) for s in dv.TI_LE_THO]
    ti_le_tinh = np.round(np.arange(0.90, 1.2001, dv.TINH_BUOC), 2)
    tinh = {float(s): dv._hp(dv.cv2.resize(med, None, fx=s, fy=s, interpolation=dv.cv2.INTER_LINEAR), dv.SIGMA) for s in ti_le_tinh}
    out = []
    for i, g in enumerate(khung):
        uv, bi_loc = dv._ung_vien_khung(g, tho, tinh, ti_le_tinh, True)
        dv._ung_vien_neo(g, dv._hp(g, dv.SIGMA), tinh, neo, uv, True, i)
        out.append((uv, bi_loc))
    return out


def test_dau_ra_trung_cach_cu():
    khung, mau = _khung()
    assert dv.dinh_vi(NguonKhungMang(khung), mau, neo=NEO) == _cach_cu(khung, mau, NEO)


def test_loc_ca_khung_mot_lan_moi_khung(monkeypatch):
    """ĐỘT BIẾN: trả lại `_ung_vien_neo(g, _hp(g, SIGMA), …)` hoặc bỏ `gf=gf` ⇒ 2 lần/khung ⇒ ĐỎ."""
    khung, mau = _khung()
    goc, dem = dv._hp, []

    def dem_hp(g, s):
        if s == dv.SIGMA and g.shape == (H, W):
            dem.append(1)
        return goc(g, s)
    monkeypatch.setattr(dv, "_hp", dem_hp)
    dv.dinh_vi(NguonKhungMang(khung), mau, neo=NEO)
    assert len(dem) == len(khung)
