"""NHẬN logo cũ theo QUỸ ĐẠO bay — port bản BẢN ĐỒ v7 (thay-logo-ref-261130/loi/nhan_quy_dao_ban_do.py, 01/12).

Ý tưởng: logo MỜ (a≈0,2–0,3) không nhận được trên từng khung, nhưng bay theo quỹ đạo lặp lại ⇒ cộng dồn NCC tại tư thế dự đoán
trên K khung: với mỗi độ lệch pha o, S(o) = trung bình_k NCC(mẫu xoay theo góc bảng, tại (cx, cy) bảng[(k+o) % nb]).
Quỹ đạo + logo đúng ⇒ một pha nổi hẳn ⇒ z = (max S − trung vị S) / (1,4826·MAD S).
Mỗi khung tính MỘT LẦN bản đồ NCC toàn khung cho NA góc (nửa độ phân giải); mọi biến thể (quỹ đạo × nhịp × co giãn × pha × quay)
chỉ là TRA BẢNG ⇒ chi phí ~ số mẫu × NA × K lần matchTemplate, không phụ thuộc số biến thể.

Khác v7 (R3b/R4b-agy KHÉP 01/12):
- LẤY KHUNG = phân tầng lệch tất định (không np.linspace): khung cách đều cộng hưởng với chu kỳ quỹ đạo (elip_5s nb 150 ⇒ 9,1%
  độ dài 5–50 s sụp còn ≤25/40 pha độc nhất, trúng 14/15/20/21/30/35/42 s; ho1 n=461 dính bán chu kỳ ~66 khung). Đo R4a:
  biên ho1 17–19 → 20–29, âm tính ≤ 6,58. SEED_KHUNG chọn KHÔNG nhìn dữ liệu.
- Video 9:16 khác 720×1280 ⇒ khung xám co về 720×1280 trước khi lọc (toạ độ bảng + cỡ mẫu giữ nguyên).
- Video khác fps gốc của quỹ đạo ⇒ chỉ số bảng = k × fps_goc / fps (nội suy tuyến tính giữa 2 hàng; cùng fps ⇒ y hệt v7).
"""
from __future__ import annotations

import cv2
import numpy as np

from . import thu_vien as TV

K_SHIP = 40          # số khung mẫu — ngưỡng z ≥ 16 chỉ đúng với K này (z phụ thuộc K, không đơn điệu)
SEED_KHUNG = 0       # seed lấy mẫu phân tầng; đổi seed = đổi tập khung = đổi z ⇒ là một phần phiên bản thuật toán
SIG = 1.5            # sigma lọc thông cao
BUOC_PHA = 1         # bước pha ≤ dung sai / tốc độ bay (B3 ~19 px/khung) ⇒ 1 khung
THU = 0.5            # nửa độ phân giải cho bản đồ NCC
NA, BUOC_GOC = 36, 10  # 36 góc × 10°
R_TIM = 4            # dung sai vị trí ±4 px nửa cỡ = ±8 px gốc (quỹ đạo thư viện lệch đường thật 4–8 px/khung)
W_DO = (0, 1, -1, 2, -2, 3, -3, 4, -4, 6, -6)  # độ/khung cho quay tự do g0 + w·t


def hp(g: np.ndarray) -> np.ndarray:
    return g - cv2.GaussianBlur(g, (0, 0), SIG)


class MauXoay:
    """Mẫu thông cao xoay theo góc nguyên độ (bộ nhớ đệm); mẫu gần vuông lấy lõi giữa 72% để bỏ góc lộ khi xoay."""

    def __init__(self, m: dict):
        self.Ls = [m["L0"]] if np.allclose(m["L0"], m["L1"]) else [m["L0"], m["L1"]]
        self.M: dict[int, list[np.ndarray]] = {}

    def __call__(self, g: float) -> list[np.ndarray]:
        g = int(round(g)) % 360
        if g not in self.M:
            out = []
            for L in self.Ls:
                L = L.astype(np.float32)
                h, w = L.shape
                r = cv2.warpAffine(L, cv2.getRotationMatrix2D((w / 2, h / 2), g, 1), (w, h), borderMode=cv2.BORDER_REFLECT)
                q = int(min(h, w) * 0.36)
                T = hp(r)[h // 2 - q:h // 2 + q, w // 2 - q:w // 2 + q] if abs(h - w) <= 0.25 * w else hp(r)
                out.append(np.ascontiguousarray(T))
            self.M[g] = out
        return self.M[g]


def _z(S):
    """z = (max − trung vị)/(1,4826·MAD) trên các pha; trả (o, max, trung vị, z) hoặc None nếu < 5 pha hợp lệ."""
    S = np.array(S, float)
    ok = np.isfinite(S)
    if ok.sum() < 5:
        return None
    med = np.median(S[ok])
    mad = 1.4826 * np.median(np.abs(S[ok] - med)) + 1e-4
    o = int(np.nanargmax(S))
    return o, float(S[o]), float(med), float((S[o] - med) / mad)


def chi_so_khung(n: int, k: int = K_SHIP, seed: int = SEED_KHUNG) -> list[int]:
    """K chỉ số khung trong [2% n, 95% n − 1] (bỏ intro/outro): chia K tầng NGUYÊN rời nhau, mỗi tầng 1 khung chọn bằng PCG64(seed).
    Tất định theo (n, k, seed), bất biến qua phiên bản NumPy; đoạn ngắn hơn K ⇒ lấy hết."""
    a, b = int(0.02 * n), int(0.95 * n) - 1
    span = b - a + 1
    if span <= 0:
        return []
    if span <= k:
        return list(range(a, b + 1))
    rng = np.random.Generator(np.random.PCG64(seed))
    out = []
    for i in range(k):
        lo, hi = a + (i * span) // k, a + ((i + 1) * span) // k
        out.append(int(lo + rng.integers(0, hi - lo)))
    return out


def lay_khung(duong: str, k: int = K_SHIP, seed: int = SEED_KHUNG) -> tuple[dict[int, np.ndarray], int, float]:
    """{chỉ số: khung xám thông cao 720×1280}, số khung, fps. Đọc tuần tự (grab) cho nhanh."""
    ca = cv2.VideoCapture(duong)
    try:
        n = int(ca.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = float(ca.get(cv2.CAP_PROP_FPS) or 0.0)
        muon = set(chi_so_khung(n, k, seed))
        out: dict[int, np.ndarray] = {}
        i = 0
        while muon and i <= max(muon):
            if not ca.grab():
                break
            if i in muon:
                ok, f = ca.retrieve()
                if ok:
                    g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
                    if (g.shape[1], g.shape[0]) != TV.KHUNG_GOC:
                        g = cv2.resize(g, TV.KHUNG_GOC, interpolation=cv2.INTER_AREA)
                    out[i] = hp(g.astype(np.float32))
            i += 1
        return out, n, fps
    finally:
        ca.release()


def ban_do(H: np.ndarray, mau: MauXoay, goc) -> np.ndarray:
    """(NA, h, w) NCC đã lấy max cục bộ ±R_TIM, căn TÂM mẫu về toạ độ khung (nửa cỡ); ngoài vùng = NaN."""
    Hs = cv2.resize(H, None, fx=THU, fy=THU, interpolation=cv2.INTER_AREA)
    h0, w0 = Hs.shape
    out = np.full((NA, h0, w0), np.nan, np.float32)
    ker = cv2.getStructuringElement(cv2.MORPH_RECT, (2 * R_TIM + 1, 2 * R_TIM + 1))
    for a in goc:
        best = None
        for T in mau(a * BUOC_GOC):
            T = cv2.resize(T, None, fx=THU, fy=THU, interpolation=cv2.INTER_AREA)
            th, tw = T.shape
            r = cv2.dilate(cv2.matchTemplate(Hs, T, cv2.TM_CCOEFF_NORMED), ker)
            m = np.full((h0, w0), np.nan, np.float32)
            m[th // 2:th // 2 + r.shape[0], tw // 2:tw // 2 + r.shape[1]] = r
            best = m if best is None else np.fmax(best, m)
        out[a] = best
    return out


def bien_the() -> list[tuple]:
    """(tên, quỹ đạo gốc, nhịp, co giãn, bảng | HamTuThe, có xoay theo bảng?, các mục, fps_goc)."""
    out = []
    for q in TV.DANH_SACH:
        b00 = q.ham()
        bang_ = isinstance(b00, np.ndarray)
        nhip = [("", b00)] + ([("deu", TV.bay_deu(b00))] if bang_ and q.ten not in TV.BANG_THO else []) \
            + [(tn, f()) for tn, f in q.nhip_them]
        for tn, b0 in nhip:
            for s in ((1.0,) if q.ten in TV.BANG_THO else TV.CO_GIAN):
                if bang_:
                    b = b0 if s == 1.0 else TV.co_gian(b0, s)
                else:
                    cx0, cy0 = b00.tam
                    b = TV.HamTuThe(lambda t, b=b0, s=s, cx0=cx0, cy0=cy0: (cx0 + s * (b[t][0] - cx0), cy0 + s * (b[t][1] - cy0), b[t][2]),
                                    len(b0), (cx0, cy0))
                # có xoay = bảng có góc ≠ 0 (bỏ đuôi NaN "không biết": NaN truthy từng làm mục không xoay chạy 36 góc — agy R1b Q3)
                ten = q.ten + (f"~{tn}" if tn else "") + ("" if s == 1.0 else f"@{s:g}")
                out.append((ten, q.ten, tn, s, b, bool(bang_ and np.any(np.nan_to_num(b[:, 2]))), q.cac_muc, q.fps_goc))
    return out


def tu_the(b, ks_qd: np.ndarray, buoc_pha: int = BUOC_PHA) -> np.ndarray:
    """Tư thế (n_o, K, 3) cho mọi pha o × khung. ks_qd = chỉ số theo nhịp bảng (có thể lẻ khi khác fps ⇒ nội suy tuyến tính)."""
    nb = len(b)
    os_ = np.arange(0, nb, buoc_pha)
    if isinstance(b, np.ndarray):
        t = ks_qd[None, :] + os_[:, None]
        if np.allclose(ks_qd, np.rint(ks_qd)):
            return b[np.rint(t).astype(int) % nb]
        t0 = np.floor(t).astype(int)
        w = (t - t0)[..., None]
        return (1 - w) * b[t0 % nb] + w * b[(t0 + 1) % nb]
    return np.array([[b[float(k + o)] for k in ks_qd] for o in os_], float)


def nhan(duong: str, k: int = K_SHIP, seed: int = SEED_KHUNG) -> dict:
    """Mọi (biến thể quỹ đạo × mục logo × chiều quay) ⇒ {z, max, pha, ...}. Trả {so_khung, fps, n_mau, seed, ket, bang}."""
    KH, n, fps = lay_khung(duong, k, seed)
    ks = np.array(sorted(KH))
    TVd = TV.doc_logo()
    BT = bien_the()
    if len(ks) == 0:
        return dict(so_khung=n, fps=fps, n_mau=0, seed=seed, ket={}, bang={})
    muc_can = sorted({m for x in BT for m in x[6]})
    mau = {m: MauXoay(TVd[m]) for m in muc_can}
    goc_can = {m: range(NA) if any(x[5] for x in BT if m in x[6]) else [0] for m in muc_can}
    he_so = {x[0]: (x[7] / fps if fps > 0 else 1.0) for x in BT}
    P = {x[0]: tu_the(x[4], ks * he_so[x[0]]) for x in BT}
    for x in BT:  # màn kết không logo (thu_vien.DUOI_KET_GIAY): khung mẫu trong m khung cuối ⇒ tư thế NaN ⇒ không chấm (không pha loãng z)
        giay = TV.DUOI_KET_GIAY.get(x[1], 0.0)
        if giay > 0 and fps > 0:
            P[x[0]][:, ks >= n - int(round(giay * fps)), :] = np.nan
    # A[(biến thể, mục)] = (n_o, K, NA): NCC tại vị trí dự đoán, mọi góc — vòng ngoài là KHUNG (bản đồ dùng xong bỏ)
    A = {(x[0], m): np.full(P[x[0]].shape[:2] + (NA,), np.nan, np.float32) for x in BT for m in x[6]}
    for j, kk in enumerate(ks):
        for m in muc_can:
            M = ban_do(KH[kk], mau[m], goc_can[m])
            _, hh, ww = M.shape
            for x in BT:
                if m not in x[6]:
                    continue
                p = P[x[0]][:, j, :]
                xi, yi = np.rint(p[:, 0] * THU), np.rint(p[:, 1] * THU)
                ok = np.isfinite(xi) & np.isfinite(yi) & (xi >= 0) & (yi >= 0) & (xi < ww) & (yi < hh)
                A[(x[0], m)][ok, j, :] = M[:, yi[ok].astype(int), xi[ok].astype(int)].T
        del KH[kk]
    kq, K = {}, len(ks)
    for ten, ten0, tn, s, b, co_xoay, cac_muc, _fg in BT:
        G = P[ten][:, :, 2]
        for m in cac_muc:
            Am = A[(ten, m)]
            ra = {}
            for dau in ((1, -1) if co_xoay else (1,)):
                idx = np.where(np.isfinite(G), np.rint(dau * G / BUOC_GOC), 0).astype(int) % NA
                v = np.take_along_axis(Am, idx[:, :, None], axis=2)[:, :, 0]
                v[~np.isfinite(G)] = np.nan
                cnt = np.isfinite(v).sum(1)
                with np.errstate(all="ignore"):
                    S = np.where(cnt >= 0.3 * K, np.nanmean(v, axis=1), np.nan)
                r = _z(S)
                if r:
                    ra[f"{dau:+d}"] = (*r, {})
            if co_xoay and ten0 not in TV.BANG_THO:
                best = np.full(Am.shape[0], -np.inf)
                WG = np.zeros((Am.shape[0], 2))
                for w in W_DO:
                    idx = (np.arange(NA)[:, None] + np.rint(w * ks[None, :] / BUOC_GOC).astype(int)) % NA
                    v = Am[:, np.arange(K)[None, :], idx]
                    with np.errstate(all="ignore"):
                        mv = np.nanmean(v, axis=2)
                    mv[np.isfinite(v).sum(2) < 0.3 * K] = np.nan
                    g = np.nanargmax(np.where(np.isfinite(mv), mv, -np.inf), axis=1)
                    val = mv[np.arange(len(g)), g]
                    up = np.nan_to_num(val, nan=-np.inf) > best
                    best[up] = val[up]
                    WG[up] = np.c_[np.full(up.sum(), w), g[up] * BUOC_GOC]
                r = _z(np.where(np.isfinite(best), best, np.nan))
                if r:
                    ra["quay"] = (*r, dict(w=int(WG[r[0], 0]), g0=int(WG[r[0], 1])))
            for nh, (o, mx, med, z, phu) in ra.items():
                kq[f"{ten}|{m}|{nh}"] = dict(bien_the=ten, quy_dao=ten0, nhip=tn, co_gian=s, muc=m, logo=TVd[m]["logo"], quay=nh,
                                             pha=int(o * BUOC_PHA), max=round(mx, 4), trung_vi=round(med, 4), z=round(z, 2), **phu)
    return dict(so_khung=n, fps=fps, n_mau=K, seed=seed, ket=kq, bang={x[0]: (x[4], he_so[x[0]]) for x in BT})
