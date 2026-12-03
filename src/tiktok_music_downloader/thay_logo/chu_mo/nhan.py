"""Bộ nhận logo chữ mờ "Learna AI" — port NGUYÊN VĂN biến thể L0_F1 đã nghiệm thu (GĐ1 v4, NT seed 10–14: 325/325 sạch,
0 nhầm / 290, learna 30/30). KHÔNG đổi hằng/ngưỡng ở đây khi chưa chạy lại nghiệm thu (luật khoá trước).

Lấy mẫu L0: 24 cụm × 3 khung cách 2 (K=72), phân tầng lệch tất định theo (K, seed) trên [2%N; 95%N).
Khung thu về W_NHAN=360; sigma = 1,5·(W·thu)/720; ảnh `hp_co_dau` + tanh; mẫu 1× resize theo s_rel 0,6..1,5.
Biên khung = ncc(mẫu thật) − max ncc(lật ngang/lật dọc/xoay 180°) (đã che điểm tĩnh). Chiều C ∈ CS: giữ C có bien_p75 cao nhất.
Lọc tĩnh F1: cùng (x,y,s) thấy ở ≥2 lần rời nhau ≥ round(fps) khung và khác cụm ⇒ che; lặp ≤ VONG_TINH_TOI_DA vòng
(điểm vòng cuối được che nhưng KHÔNG áp vào biên — giữ y bản nghiệm thu).
Điểm quyết định S2 = p90 biên khung. Đối thủ (chu_B1/chu_B8/fravix_A5) chỉ dùng cho luật 1 logo thắng, C cố định.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

W_NHAN = 360
CS = (195.0, 215.0, 235.0)
S_REL = tuple(float(s) for s in np.round(np.arange(0.6, 1.51, 0.1), 2))
CUM, BUOC_CUM = 3, 2
K_SHIP = 72                     # L0 = 24 cụm × 3 khung
SEED_SHIP = 0
BIEN_DOI = (lambda T: T, lambda T: T[:, ::-1], lambda T: T[::-1, :], lambda T: T[::-1, ::-1])   # 0 = thật; 1..3 = đối chứng
NGUONG_BIEN_KHUNG = 0.05
CUM_TINH_F1 = 2
VONG_TINH_TOI_DA = 6
DOI_THU = (("chu_B1", 230.0), ("chu_B8", 250.0), ("fravix_A5", 230.0))   # (tên mẫu, C cố định) — y bản nghiệm thu

_TAI_NGUYEN = Path(__file__).resolve().parent.parent / "tai_nguyen" / "chu"


@lru_cache(maxsize=None)
def doc_mau(ten: str) -> np.ndarray:
    """Mẫu alpha float32 (đã chuẩn hoá sẵn lúc đóng gói, = `doc_mau` dev)."""
    with np.load(_TAI_NGUYEN / f"{ten}.npz") as z:
        return z["a"].astype(np.float32)


def hp_co_dau(g, sig, C):
    H = g - cv2.GaussianBlur(g, (0, 0), sig)
    dC = C - cv2.GaussianBlur(g, (0, 0), 4 * sig)
    return 8 * np.tanh(H / 8) * np.clip(dC / 25.0, -1, 1)


def mau_theo_co(a, rw, thu, sig):
    """{s_rel: [T thật, T lật ngang, T lật dọc, T xoay180]} — mẫu 1× resize trực tiếp (không canvas cố định)."""
    out = {}
    for s in S_REL:
        k = s * rw * thu
        aa = cv2.resize(a, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        if min(aa.shape) < 6:
            continue
        T = aa - cv2.GaussianBlur(aa, (0, 0), sig)
        out[s] = [np.ascontiguousarray(f(T)) for f in BIEN_DOI]
    return out


def vi_tri_cum(n, k, seed):
    """Đầu cụm: k//CUM tầng đều trên [2%N, 95%N) trừ độ dài cụm; vị trí trong tầng lệch tất định theo seed."""
    nc = max(1, k // CUM)
    lo = int(0.02 * n)
    hi = int(0.95 * n) - CUM * BUOC_CUM
    u = np.random.default_rng(1000 * seed + k).random(nc)
    w = (hi - lo) / nc
    return [int(lo + (j + u[j]) * w) for j in range(nc)]


def lay_khung(duong, k=K_SHIP, seed=SEED_SHIP):
    """Trả ([(cụm, chỉ số khung gốc, gray float32 đã thu)], N, W, H, thu, fps)."""
    ca = cv2.VideoCapture(duong)
    if not ca.isOpened():
        raise IOError(f"không mở được video: {duong}")
    try:
        n = int(ca.get(cv2.CAP_PROP_FRAME_COUNT))
        W, H = int(ca.get(cv2.CAP_PROP_FRAME_WIDTH)), int(ca.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = float(ca.get(cv2.CAP_PROP_FPS) or 0) or 30.0
        if n < 60 or W < 64:
            raise ValueError(f"video quá ngắn/nhỏ: n={n} W={W}")
        thu = min(1.0, W_NHAN / W)
        out = []
        for c, i0 in enumerate(vi_tri_cum(n, k, seed)):
            ca.set(cv2.CAP_PROP_POS_FRAMES, i0)
            for t in range(CUM * BUOC_CUM):
                ok, f = ca.read()
                if not ok:
                    break
                if t % BUOC_CUM:
                    continue
                g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
                if thu < 1:
                    g = cv2.resize(g, None, fx=thu, fy=thu, interpolation=cv2.INTER_AREA)
                out.append((c, i0 + t, g))
    finally:
        ca.release()
    if len(out) < CUM * 3:
        raise IOError(f"đọc được quá ít khung: {len(out)}")
    return out, n, W, H, thu, fps


def ban_do_khung(Hp, M):
    """Bản đồ theo TÂM mẫu: R = max_s ncc(mẫu thật), S = s đạt max, D = max_s,biến-đổi ncc(đối chứng)."""
    R = np.full(Hp.shape, -1.0, np.float32)
    S = np.zeros(Hp.shape, np.float32)
    D = np.full(Hp.shape, -1.0, np.float32)
    for s, Ts in M.items():
        if Ts[0].shape[0] >= Hp.shape[0] or Ts[0].shape[1] >= Hp.shape[1]:
            continue
        th, tw = Ts[0].shape
        oy, ox = th // 2, tw // 2
        for j, T in enumerate(Ts):
            m = cv2.matchTemplate(Hp, T, cv2.TM_CCOEFF_NORMED)
            h, w = m.shape
            if j == 0:
                v = R[oy:oy + h, ox:ox + w]
                b = m > v
                v[b] = m[b]
                S[oy:oy + h, ox:ox + w][b] = s
            else:
                v = D[oy:oy + h, ox:ox + w]
                np.maximum(v, m, out=v)
    return R, S, D


def lien_cum(dinh, rw, thu):
    """Tỷ lệ cụm mà đỉnh thật đi thẳng đều: |p3 − 2·p2 + p1| ≤ 8·rw px (toạ độ khung gốc)."""
    cum: dict = {}
    for d in dinh:
        cum.setdefault(d["c"], []).append(d)
    ok = [np.hypot(*(np.array([ds[2]["x"], ds[2]["y"]]) - 2 * np.array([ds[1]["x"], ds[1]["y"]]) + np.array([ds[0]["x"], ds[0]["y"]]))) / thu <= 8 * rw
          for ds in cum.values() if len(ds) >= 3]
    return float(np.mean(ok)) if ok else 0.0


def tim_diem_tinh_f1(dinh, rw, thu, da_co, dt_tinh, cum_tinh=CUM_TINH_F1):
    """Đếm 'lần thấy' rời nhau theo thời gian (≥dt_tinh khung, khác cụm) của cùng (x,y,s); tĩnh khi ≥ cum_tinh."""
    moi = []
    for d in dinh:
        E = sorted((e for e in dinh if abs(e["s"] - d["s"]) <= 0.1 + 1e-6 and np.hypot(e["x"] - d["x"], e["y"] - d["y"]) / thu <= 8 * rw),
                   key=lambda e: e["i"])
        dem, i_truoc, c_truoc = 0, None, None
        for e in E:
            if dem == 0 or (e["i"] - i_truoc >= dt_tinh and e["c"] != c_truoc):
                dem += 1
                i_truoc, c_truoc = e["i"], e["c"]
        if dem >= cum_tinh and not any(np.hypot(t[0] - d["x"], t[1] - d["y"]) / thu <= 8 * rw and abs(t[2] - d["s"]) <= 0.1 + 1e-6
                                       for t in da_co + moi):
            moi.append((d["x"], d["y"], d["s"]))
    return moi


def _bien(BD, che):
    dinh, bien = [], []
    for c, i, R, S, D in BD:
        Rm = np.where(che, -1.0, R)
        k = int(np.argmax(Rm))
        y, x = divmod(k, R.shape[1])
        dinh.append(dict(c=c, i=i, x=float(x), y=float(y), s=float(S[y, x])))
        bien.append(float(Rm[y, x]) - float(np.where(che, -1.0, D).max()))
    return dinh, bien


def diem_mau(KH, a, C, rw, thu, sig, fps):
    """1 mẫu, 1 C: lọc tĩnh F1 rồi biên mỗi khung ⇒ bien_p75, ty_le_bien, s2 (p90), lien, n_tinh, cham_tran."""
    M = mau_theo_co(a, rw, thu, sig)
    BD = [(c, i) + ban_do_khung(hp_co_dau(g, sig, C), M) for c, i, g in KH]
    che = np.zeros(BD[0][2].shape, bool)
    tinh: list = []
    dt = int(round(fps))
    moi: list = []
    for _ in range(VONG_TINH_TOI_DA):
        dinh, bien = _bien(BD, che)
        moi = tim_diem_tinh_f1(dinh, rw, thu, tinh, dt)
        if not moi:
            break
        for x, y, s in moi:
            hh, hw = (np.array(a.shape) * s * rw * thu / 2).astype(int) + 1
            che[max(0, int(y) - hh):int(y) + hh + 1, max(0, int(x) - hw):int(x) + hw + 1] = True
        tinh += moi
    b = np.array([round(v, 4) for v in bien])   # bản nghiệm thu chấm S2 trên biên đã làm tròn 4 số
    return dict(C=C, bien_p75=float(np.percentile(np.array(bien), 75)), ty_le_bien=float((np.array(bien) > NGUONG_BIEN_KHUNG).mean()),
                s2=float(np.percentile(b, 90)), lien=lien_cum(dinh, rw, thu), s_p50=float(np.median([d["s"] for d in dinh])),
                n_tinh=len(tinh), cham_tran=bool(moi), n_sot=len(moi))


def nhan(duong, seed=SEED_SHIP):
    """Chạy bộ nhận trên 1 video ⇒ {learna (C chọn theo bien_p75), doi_thu {tên: s2}, n_mau, seed, W, H, fps}."""
    KH, n, W, H, thu, fps = lay_khung(duong, K_SHIP, seed)
    rw, sig = W / 720.0, 1.5 * (W * thu) / 720.0
    a = doc_mau("learna")
    learna = max((diem_mau(KH, a, C, rw, thu, sig, fps) for C in CS), key=lambda r: r["bien_p75"])
    doi_thu = {ten: diem_mau(KH, doc_mau(ten), C, rw, thu, sig, fps)["s2"] for ten, C in DOI_THU}
    return dict(learna=learna, doi_thu=doi_thu, n_mau=len(KH), seed=seed, N=n, W=W, H=H, fps=fps)
