"""Dựng tài nguyên cho MỘT mục quỹ đạo mới (logo bay theo đường cố định theo số khung) từ 1+ video cùng mẫu quảng cáo.

  python scripts/them_muc_quy_dao.py <muc> <thu_muc_ra> <mau.png> x0,y0,x1,y1 <video> [<video> ...] [--canh 96]

- <mau.png> + hộp x0,y0,x1,y1: khung ảnh chứa logo trên nền đơn giản và hộp cắt mẫu (toạ độ khung 720×1280).
- Dò: khớp mẫu TM_CCOEFF_NORMED trên thông cao XÁM (đệm mép ⇒ logo cắt mép vẫn khớp), K ứng viên/khung + DP theo vết (cho phép tới ~190 px/khung), lượt 2 dùng mẫu trung vị tự dựng.
- Gộp (bảng ĐO THÔ theo số khung, không mô hình): nhiều video ⇒ trung bình bản đồ điểm các video; chắc = điểm ≥ 0,5 (khung nhảy lệch lẻ vẫn giữ: có thật).
  Khung còn lại: khớp lại trong cửa sổ ±40 px quanh nội suy; vẫn yếu (< 0,35) ⇒ nội suy (đếm và in ra để soi).
- Ước logo (a, aC) như uoc_logo_lynix: hồi quy J = aC + (1−a)·Telea vòng ngoài; dời tâm bảng về tâm khối logo (2 lượt).
- Ra <thu_muc_ra>: bang.npy, <muc>_pose.json (dạng {T, diem, nb} cho thu_vien._gap_khuc), logo_<muc>.npz (a, aC, vung), logo_<muc>.png, bao_cao.json.
Sau đó (KHO LOGO DẠNG DỮ LIỆU — KHÔNG sửa code Python; schema đầy đủ ở thay_logo/quy_dao/kho_muc.py, mẫu: tai_nguyen/quy_dao/muc/icon_mat_54.json):
  1. chép <muc>_pose.json            ⇒ src/tiktok_music_downloader/thay_logo/tai_nguyen/quy_dao/
  2. dong_logo_r1 ⇒ logo_<muc>.npz   ⇒ cùng thư mục (thư viện nhận: L0, L1, a, logo)
  3. viết manifest muc/<muc>.json    ⇒ tai_nguyen/quy_dao/muc/ (pose, fps_goc, cau_hinh, [kiem_noi_dung], co_render, nguon_render, ghi_chu)
  4. mục "mo" (gỡ được): thêm co_render=true + nguon_render, chạy scripts/dong_goi_quy_dao_render.py ⇒ render/bd_<muc>.npz + MANIFEST.json (tự nhận
     mục manifest); mục "kin" (phủ kín) bỏ qua bước này.
  Nạp: manifest sai/thiếu tệp ⇒ LoiKhoLogo lúc import (test_thay_logo_kho_logo_du_lieu.py). Chạy pytest rồi deploy (tệp đi kèm package).
  Mục cần ngoại suy (kiểu icon_lynix) hoặc bảng tuần hoàn (ho1/elip/lissajous) vẫn là code trong thu_vien.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

S, H = 128, 64
# Dò = ĐIỂM thông cao XÁM (logo bán trong suốt: kênh R−G/B−G chỉ là nhiễu ⇒ điểm TB 3 kênh ~0,45 dù đúng chỗ) + K ứng viên/khung + quy hoạch động (DP) theo vết.
K_UNG, VAN_MEM, PHAT_NHAY, PHAT_TRAN = 8, 40.0, 60.0, 0.15   # DP: vượt VAN_MEM px/khung phạt (d−VAN_MEM)/PHAT_NHAY, trần PHAT_TRAN (cho phép nhảy cắt cảnh/đỉnh nảy, tốc độ tới ~190 px/khung)
DIEM_CHAC, DIEM_YEU, CUA_SO = 0.5, 0.35, 40
# Trạng thái TẮT (logo vắng/chưa hiện) trong DP: điểm sàn DIEM_TAT, vào/ra tắt phạt PHAT_TAT ⇒ khung logo vắng không bị vật thể khác điểm < DIEM_TAT
# kéo đi (agy R1b Q5c). Vật thể giả điểm cao hơn vẫn có thể thắng ⇒ khung "nhảy đi rồi nhảy về" (đoạn ≤ DOAN_NGHI khung, ~2 s) bị ĐÁNH DẤU nghi_ngo,
# và MỌI cú nhảy vượt VAN_MEM·Δkhung giữa 2 khung bật liền nhau (kể cả vật giả đầu/cuối video, không quay về) vào nhay_lon (agy R2b Q5c) để soi mắt.
DIEM_TAT, PHAT_TAT, DOAN_NGHI = 0.35, 0.05, 60


def kenh(f):
    """Thông cao xám (σ=3): bỏ nền chậm, giữ nét mặt/viền logo."""
    g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).astype(np.float32)
    return [g - cv2.GaussianBlur(g, (0, 0), 3)]


def doc_khung(video):
    c = cv2.VideoCapture(str(video)); out = []
    while True:
        ok, f = c.read()
        if not ok:
            break
        out.append(f)
    return out, c.get(cv2.CAP_PROP_FPS) or 30.0


def _parab(s, p):
    """Dời dưới điểm ảnh (dx, dy) của đỉnh p=(x,y) trên bản đồ điểm s (parabol 3 điểm mỗi trục)."""
    d = [0.0, 0.0]
    if 0 < p[0] < s.shape[1] - 1:
        a, b, c = s[p[1], p[0] - 1], s[p[1], p[0]], s[p[1], p[0] + 1]
        d[0] = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c < 0 else 0.0
    if 0 < p[1] < s.shape[0] - 1:
        a, b, c = s[p[1] - 1, p[0]], s[p[1], p[0]], s[p[1] + 1, p[0]]
        d[1] = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c < 0 else 0.0
    return d


def ban_do_diem(hs, T, pad, gx=None, gy=None, ban_kinh=None):
    """Bản đồ điểm TM_CCOEFF_NORMED trung bình các video. hs[v] = thông cao đã ĐỆM `pad` px mỗi mép (logo cắt mép vẫn khớp được).
    Có (gx, gy, ban_kinh): chỉ tìm tâm trong ±ban_kinh quanh đó. Trả (bản đồ, toạ độ X của tâm ứng ô 0, toạ độ Y)."""
    th, tw = T.shape
    X0 = Y0 = 0
    X1, Y1 = hs[0].shape[1], hs[0].shape[0]
    if gx is not None:
        X0, Y0 = max(0, int(gx - tw / 2 + pad) - ban_kinh), max(0, int(gy - th / 2 + pad) - ban_kinh)
        X1, Y1 = min(X1, X0 + tw + 2 * ban_kinh + 2), min(Y1, Y0 + th + 2 * ban_kinh + 2)
    s = sum(cv2.matchTemplate(h[Y0:Y1, X0:X1], T, cv2.TM_CCOEFF_NORMED) for h in hs) / len(hs)
    return s, X0 - pad + tw / 2, Y0 - pad + th / 2


def ung_vien(s, ox, oy, k=K_UNG, bk=22):
    """k đỉnh cao nhất (điểm, cx, cy) dưới điểm ảnh, triệt phi cực đại bán kính bk."""
    s2, out = s.copy(), []
    for _ in range(k):
        _, m, _, p = cv2.minMaxLoc(s2)
        dx, dy = _parab(s, p)
        out.append((float(m), ox + p[0] + dx, oy + p[1] + dy))
        cv2.circle(s2, p, bk, -2, -1)
    return out


def duong_dp(C):
    """C (n,K,3) ⇒ vết (n,3) tối đa tổng điểm − phạt nhảy. Phạt trần ⇒ nhảy 1 khung (cắt cảnh) rẻ, đỉnh nảy 190 px/khung vẫn qua.
    Thêm trạng thái TẮT (cột K, điểm DIEM_TAT): khung chọn TẮT trả (0, NaN, NaN). Tắt→bật: phạt nhảy tính từ vị trí bật CUỐI trước đó."""
    n, K = C.shape[:2]
    cost, bp = np.zeros((n, K + 1)), np.zeros((n, K + 1), int)
    cuoi = np.full((n, K + 1, 3), np.nan)          # (x, y, khung) bật cuối cùng trên đường tốt nhất tới (i, trạng thái)
    cost[0, :K], cost[0, K] = -C[0, :, 0], -DIEM_TAT + PHAT_TAT
    cuoi[0, :K, :2], cuoi[0, :K, 2] = C[0, :, 1:], 0
    for i in range(1, n):
        q = cuoi[i - 1]                            # (K+1, 3): vị trí + khung bật cuối của mỗi trạng thái trước
        d = np.hypot(C[i, :, None, 1] - q[None, :, 0], C[i, :, None, 2] - q[None, :, 1])
        d = d - VAN_MEM * (i - q[None, :, 2])      # vận tốc mềm × số khung trôi qua (qua đoạn TẮT logo vẫn đi bình thường: không phạt oan)
        ph = np.where(np.isfinite(d), np.minimum(np.maximum(d, 0) / PHAT_NHAY, PHAT_TRAN), 0.0)
        ph[:, K] += PHAT_TAT                       # ra khỏi TẮT
        t = cost[i - 1][None, :] + ph
        bp[i, :K], cost[i, :K] = t.argmin(1), t.min(1) - C[i, :, 0]
        cuoi[i, :K, :2], cuoi[i, :K, 2] = C[i, :, 1:], i
        tt = cost[i - 1] + np.r_[np.full(K, PHAT_TAT), 0.0]   # vào TẮT / ở lại TẮT
        bp[i, K] = int(tt.argmin()); cost[i, K] = tt.min() - DIEM_TAT
        cuoi[i, K] = cuoi[i - 1, bp[i, K]]
    k = int(cost[-1].argmin()); p = [k]
    for i in range(n - 1, 0, -1):
        k = bp[i, k]; p.append(k)
    p = p[::-1]
    return np.array([C[i, p[i]] if p[i] < K else (0.0, np.nan, np.nan) for i in range(n)])


def nghi_ngo(vet):
    """Chỉ số khung thuộc đoạn ≤ DOAN_NGHI khung mà vết NHẢY ĐI (> VAN_MEM px) rồi NHẢY VỀ: điểm quay về cách điểm trước khi nhảy
    ≤ VAN_MEM·số khung trôi qua VÀ ≤ nửa cú nhảy đi — có thể là vật thể giả (hoặc logo nhảy lệch thật như 76 f86) ⇒ không tự loại, chỉ báo để soi mắt."""
    b = np.flatnonzero(np.isfinite(vet[:, 1]))
    out = []
    for j in range(1, len(b)):
        d_di = np.hypot(*(vet[b[j], 1:] - vet[b[j - 1], 1:]))
        if d_di <= VAN_MEM:
            continue
        for e in range(j + 1, min(j + 1 + DOAN_NGHI, len(b))):
            d_ve = np.hypot(*(vet[b[e], 1:] - vet[b[j - 1], 1:]))
            if d_ve <= min(VAN_MEM * (b[e] - b[j - 1]), 0.5 * d_di):
                out += [int(v) for v in b[j:e]]
                break
    return sorted(set(out))


def nhay_lon(vet):
    """Hai đầu mọi cú nhảy giữa 2 khung bật liền nhau (bỏ qua khung TẮT) xa hơn VAN_MEM·số khung trôi qua: bắt cả vật giả dài,
    vật giả đầu/cuối video (không có cú quay về). Nhảy thật (76 f86, cắt cảnh) cũng vào đây ⇒ chỉ báo để soi mắt, không đổi bảng."""
    b = np.flatnonzero(np.isfinite(vet[:, 1]))
    out = []
    for j in range(1, len(b)):
        if np.hypot(*(vet[b[j], 1:] - vet[b[j - 1], 1:])) > VAN_MEM * (b[j] - b[j - 1]):
            out += [int(b[j - 1]), int(b[j])]
    return sorted(set(out))


def do_vet(hs, T, pad):
    n = len(hs[0])
    C = np.array([ung_vien(*ban_do_diem([h[i] for h in hs], T, pad)) for i in range(n)])
    return duong_dp(C)


def mau_trung_vi(hs, vet, th, tw, pad):
    """Mẫu tự dựng: trung vị các mảnh thông cao quanh vị trí vết ở nửa khung điểm cao nhất ⇒ nền trôi mất, logo ở lại (không lệ thuộc nền ảnh mẫu)."""
    ok = [i for i in np.argsort(-vet[:, 0])[:max(8, len(vet) // 2)] if vet[i, 0] >= DIEM_CHAC and np.isfinite(vet[i, 1])]  # chỉ khung chắc (logo tắt nhiều không làm bẩn mẫu)
    if len(ok) < 3:
        raise ValueError(f"chỉ {len(ok)} khung điểm ≥ {DIEM_CHAC}: mẫu/hộp không bắt được logo")
    cr = []
    for i in ok:
        for h in hs:
            x0, y0 = int(round(vet[i, 1] - tw / 2)) + pad, int(round(vet[i, 2] - th / 2)) + pad
            m = h[i][y0:y0 + th, x0:x0 + tw]
            if m.shape == (th, tw):
                cr.append(m)
    return np.median(cr, axis=0).astype(np.float32)


def do_duong(videos_khung, T):
    """(km, bang (n,2), nguon (n,)): 2 lượt (mẫu người ⇒ mẫu trung vị tự dựng), DP, rồi chắc = điểm ≥ DIEM_CHAC (không loại khung nhảy lệch lẻ: có thật);
    khung còn lại khớp lại trong cửa sổ ±CUA_SO quanh nội suy; vẫn yếu (< DIEM_YEU) ⇒ nội suy. nguon: 2 chắc, 1 cửa sổ, 0 nội suy."""
    n = min(len(k) for k in videos_khung)
    th, tw = T[0].shape
    pad = max(th, tw) // 2 + 4
    hs = [[np.pad(kenh(f)[0], pad) for f in kh[:n]] for kh in videos_khung]
    T0 = T[0]
    vet = do_vet(hs, T0, pad)
    T1 = mau_trung_vi(hs, vet, th, tw, pad)
    vet = do_vet(hs, T1, pad)
    sc, x, y = vet[:, 0], vet[:, 1].copy(), vet[:, 2].copy()
    # KHÔNG loại "đốm lẻ": video 76 có khung logo nhảy lệch 1 khung thật (khung 86/257), điểm cao + soi mắt xác nhận ⇒ chỉ tin điểm
    chac = (sc >= DIEM_CHAC) & np.isfinite(x)
    if not chac.any():
        raise ValueError("không khung nào chắc: mẫu/hộp không bắt được logo")
    nguon = chac.astype(int) * 2
    tt = np.arange(n)
    gx, gy = np.interp(tt, tt[chac], x[chac]), np.interp(tt, tt[chac], y[chac])
    for i in tt[~chac]:
        s, ox, oy = ban_do_diem([h[i] for h in hs], T1, pad, gx[i], gy[i], CUA_SO)
        _, m, _, p = cv2.minMaxLoc(s)
        if m >= DIEM_YEU:
            dx, dy = _parab(s, p)
            x[i], y[i], nguon[i], sc[i] = ox + p[0] + dx, oy + p[1] + dy, 1, m
        else:
            x[i], y[i] = gx[i], gy[i]
    km = [np.c_[sc, x, y]]
    do_duong.nghi_ngo = nghi_ngo(vet)   # báo cáo (không đổi bảng)
    do_duong.nhay_lon = nhay_lon(vet)
    do_duong.tat = [int(i) for i in np.flatnonzero(~np.isfinite(vet[:, 1]) & (nguon == 0))]   # DP chọn TẮT và cửa sổ cũng không thấy ⇒ có thể logo vắng (đặt k_dau = 0)
    return km, np.c_[x, y], nguon


def cat(f, cx, cy):
    M = np.float32([[1, 0, H - cx], [0, 1, H - cy]])
    return cv2.warpAffine(f, M, (S, S), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def uoc_logo(videos_khung, bang, canh):
    """(a, aC, vung, số khung) theo cách uoc_logo_lynix; chỉ khung có vùng logo + vòng ngoài nằm hẳn trong khung."""
    vung = np.zeros((S, S), np.uint8); vung[H - canh // 2:H + canh // 2, H - canh // 2:H + canh // 2] = 1
    vong = cv2.dilate(vung, np.ones((13, 13))) - vung
    m = canh // 2 + 8   # chỉ cần vùng + vòng ngoài nằm trong khung (logo sát mép vẫn dùng được; phần phản chiếu ở xa hơn m bị mặt nạ vung/vòng loại)
    SJ, SI, W, DEN = [], [], [], []
    for kh in videos_khung:
        for i, f in enumerate(kh[:len(bang)]):
            cx, cy = bang[i]
            if m < cx < f.shape[1] - m and m < cy < f.shape[0] - m:
                cr = cat(f, cx, cy); sd = cr[vong == 1].astype(np.float32).std(0).mean()
                if cr[vong == 1].mean() < 2 and cr[vong == 1].max() < 12:   # nền ĐEN: J = aC đúng (không cần đoán nền)
                    DEN.append(cr.astype(np.float32))
                SJ.append(cr.astype(np.float32)); SI.append(cv2.inpaint(cr, vung, 8, cv2.INPAINT_TELEA).astype(np.float32))
                W.append(1 / (1 + (sd / 6) ** 2))
    if not W:
        raise ValueError(f"0 khung có vùng logo nằm trong khung (lề {m} px): không ước được logo")
    SJ, SI, W = np.array(SJ), np.array(SI), np.array(W)[:, None, None, None]
    w = W * np.ones_like(SJ)
    for _ in range(3):
        Wn = w / w.sum(0); Im = (Wn * SI).sum(0); Jm = (Wn * SJ).sum(0)
        Bc = (Wn * (SI - Im) * (SJ - Jm)).sum(0) / ((Wn * (SI - Im) ** 2).sum(0) + 1e-6); A = Jm - Bc * Im
        res = SJ - (A + Bc * SI); s = np.median(abs(res), axis=0) * 1.5 + 2; w = W * (1 / (1 + (res / s) ** 2))
    a = np.clip(1 - Bc, 0, 0.98); a[vung == 0] = 0
    if len(DEN) >= 5:   # ≥5 khung nền đen (cảnh tối / chuyển cảnh): aC = trung vị J thẳng (hồi quy chỉ còn dùng cho a) — gỡ sạch chữ/nét mảnh hơn hẳn
        A = np.median(DEN, axis=0)
    A[vung == 0] = 0
    return a.astype(np.float32), A.astype(np.float32), vung, len(W)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("muc"); ap.add_argument("ra"); ap.add_argument("mau"); ap.add_argument("hop"); ap.add_argument("videos", nargs="+")
    ap.add_argument("--canh", type=int, default=96)
    ar = ap.parse_args()
    ra = Path(ar.ra); ra.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = (int(v) for v in ar.hop.split(","))
    T = [k[y0:y1, x0:x1] for k in kenh(cv2.imread(ar.mau))]
    vk, fps = zip(*(doc_khung(v) for v in ar.videos))
    km, bang, nguon = do_duong(vk, T)
    bc = dung_va_ghi(ar.muc, ra, vk, fps, bang, nguon, ar.canh, [Path(v).name for v in ar.videos])
    print(json.dumps(bc, ensure_ascii=False))


def dung_va_ghi(muc, ra, vk, fps, bang, nguon, canh, ten_video):
    """Từ bảng vết (do_duong) ⇒ dời tâm về khối logo, ước logo, ghi bang.npy / <muc>_pose.json / logo_<muc>.npz / .png / bao_cao.json. Trả báo cáo."""
    ra = Path(ra); ra.mkdir(parents=True, exist_ok=True)
    np.save(ra / "bang_mau.npy", bang)
    # dời tâm: tâm mẫu ⇒ tâm khối logo (a > 0,1), 2 lượt
    dich = np.zeros(2)
    for _ in range(2):
        a, A, vung, nk = uoc_logo(vk, bang + dich, canh)
        ys, xs = np.nonzero(a.mean(2) > 0.1)
        if not len(xs):
            break
        dich += ((xs.min() + xs.max()) / 2 - H, (ys.min() + ys.max()) / 2 - H)   # cat() đặt (cx, cy) vào điểm ảnh H (không phải (S−1)/2: lệch +0,5 px — agy R1b)
    a, A, vung, nk = uoc_logo(vk, bang + dich, canh)
    bang = bang + dich
    am = a.mean(2); ys, xs = np.nonzero(am > 0.1)
    np.save(ra / "bang.npy", bang)
    json.dump({"ghi_chu": f"{muc}: bang do tho tung khung ({len(bang)} khung) tu {', '.join(ten_video)} (scripts/them_muc_quy_dao.py)",
               "fps_goc": float(fps[0]), "T": list(range(len(bang))), "diem": [[round(float(x), 1), round(float(y), 1)] for x, y in bang], "nb": max(900, len(bang))},
              open(ra / f"{muc}_pose.json", "w"), ensure_ascii=False, indent=1)
    np.savez(ra / f"logo_{muc}.npz", a=a, aC=A, vung=vung)
    C = np.where(a > 0.05, A / np.maximum(a, 1e-3), 0)
    cv2.imwrite(str(ra / f"logo_{muc}.png"), np.hstack([cv2.resize(np.dstack([am * 255] * 3).clip(0, 255).astype(np.uint8), None, fx=3, fy=3, interpolation=0),
                                                         cv2.resize(C.clip(0, 255).astype(np.uint8), None, fx=3, fy=3, interpolation=0)]))
    bc = {"muc": muc, "so_video": len(vk), "so_khung": len(bang), "fps": fps, "chac": int((nguon == 2).sum()), "cua_so": int((nguon == 1).sum()),
          "noi_suy": [int(i) for i in np.nonzero(nguon == 0)[0]], "nghi_ngo": getattr(do_duong, "nghi_ngo", []), "nhay_lon": getattr(do_duong, "nhay_lon", []), "tat": getattr(do_duong, "tat", []), "dich_tam": [round(float(v), 1) for v in dich], "khung_uoc_logo": nk,
          "logo_rong_cao": [int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)] if len(xs) else None,
          "a_p50_p90_max": [round(float(v), 3) for v in np.percentile(am[am > 0.05], [50, 90, 100])] if (am > 0.05).any() else None,
          "x_min_max": [round(float(bang[:, 0].min()), 1), round(float(bang[:, 0].max()), 1)],
          "y_min_max": [round(float(bang[:, 1].min()), 1), round(float(bang[:, 1].max()), 1)]}
    json.dump(bc, open(ra / "bao_cao.json", "w"), ensure_ascii=False, indent=1)
    return bc


if __name__ == "__main__":
    main()
