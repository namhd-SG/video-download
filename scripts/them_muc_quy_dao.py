"""Dựng tài nguyên cho MỘT mục quỹ đạo mới (logo bay theo đường cố định theo số khung) từ 1+ video cùng mẫu quảng cáo.

  python scripts/them_muc_quy_dao.py <muc> <thu_muc_ra> <mau.png> x0,y0,x1,y1 <video> [<video> ...] [--canh 96]

- <mau.png> + hộp x0,y0,x1,y1: khung ảnh chứa logo trên nền đơn giản và hộp cắt mẫu (toạ độ khung 720×1280).
- Dò: khớp mẫu TM_CCOEFF_NORMED trên 3 kênh (sáng, R−G, B−G) mọi khung mọi video.
- Gộp (bảng ĐO THÔ theo số khung, không mô hình): nhiều video ⇒ khung mà mọi video trùng ≤ 1,5 px; 1 video ⇒ khung điểm ≥ 0,8.
  Khung còn lại: khớp lại trong cửa sổ ±28 px quanh nội suy; vẫn yếu (< 0,5) ⇒ nội suy (đếm và in ra để soi).
- Ước logo (a, aC) như uoc_logo_lynix: hồi quy J = aC + (1−a)·Telea vòng ngoài; dời tâm bảng về tâm khối logo (2 lượt).
- Ra <thu_muc_ra>: bang.npy, <muc>_pose.json (dạng {T, diem, nb} cho thu_vien._gap_khuc), logo_<muc>.npz (a, aC, vung), logo_<muc>.png, bao_cao.json.
Sau đó: chép pose json vào tai_nguyen/quy_dao, dong_logo_r1 ⇒ logo_<muc>.npz thư viện, thêm NGUON ở dong_goi_quy_dao_render.py, khai báo mục (xem icon_p_tim).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

S, H = 128, 64
NGUONG_TRUNG, DIEM_CHAC_1, DIEM_YEU, CUA_SO = 1.5, 0.8, 0.5, 28


def kenh(f):
    f = f.astype(np.float32)
    return [f.mean(2), f[..., 2] - f[..., 1], f[..., 0] - f[..., 1]]


def doc_khung(video):
    c = cv2.VideoCapture(str(video)); out = []
    while True:
        ok, f = c.read()
        if not ok:
            break
        out.append(f)
    return out, c.get(cv2.CAP_PROP_FPS) or 30.0


def khop(f, T, hop=None):
    """(điểm, cx, cy) tâm hộp mẫu tốt nhất; hop = (X0, Y0, X1, Y1) giới hạn vùng tìm."""
    th, tw = T[0].shape
    X0, Y0, X1, Y1 = hop or (0, 0, f.shape[1], f.shape[0])
    if X1 - X0 < tw or Y1 - Y0 < th:
        return 0.0, np.nan, np.nan
    s = sum(cv2.matchTemplate(k[Y0:Y1, X0:X1], t, cv2.TM_CCOEFF_NORMED) for k, t in zip(kenh(f), T)) / 3
    _, m, _, p = cv2.minMaxLoc(s)
    return float(m), X0 + p[0] + tw / 2, Y0 + p[1] + th / 2


def do_duong(videos_khung, T):
    """km[v] = (n,3) điểm/cx/cy; bảng gộp (n,2) + cờ nguồn (2 chắc, 1 cửa sổ, 0 nội suy)."""
    km = [np.array([khop(f, T) for f in kh]) for kh in videos_khung]
    n = min(len(k) for k in km)
    km = [k[:n] for k in km]
    if len(km) > 1:
        lech = np.max([np.hypot(k[:, 1] - km[0][:, 1], k[:, 2] - km[0][:, 2]) for k in km[1:]], axis=0)
        chac = (lech <= NGUONG_TRUNG) & (np.min([k[:, 0] for k in km], axis=0) >= 0.6)
    else:
        chac = km[0][:, 0] >= DIEM_CHAC_1
    best = np.argmax([k[:, 0] for k in km], axis=0)
    d = np.array([km[best[i]][i] for i in range(n)])
    tt = np.arange(n); nguon = chac.astype(int) * 2
    gx, gy = np.interp(tt, tt[chac], d[chac, 1]), np.interp(tt, tt[chac], d[chac, 2])
    hw, hh = T[0].shape[1] / 2, T[0].shape[0] / 2
    for i in tt[~chac]:
        tot = (0.0, gx[i], gy[i])
        for kh in videos_khung:
            f = kh[i]; X0, Y0 = int(max(gx[i] - hw - CUA_SO, 0)), int(max(gy[i] - hh - CUA_SO, 0))
            r = khop(f, T, (X0, Y0, int(min(gx[i] + hw + CUA_SO, f.shape[1])), int(min(gy[i] + hh + CUA_SO, f.shape[0]))))
            if r[0] > tot[0]:
                tot = r
        if tot[0] >= DIEM_YEU:
            d[i, 1:], nguon[i] = tot[1:], 1
        else:
            d[i, 1:] = gx[i], gy[i]
    return km, d[:, 1:], nguon


def cat(f, cx, cy):
    M = np.float32([[1, 0, H - cx], [0, 1, H - cy]])
    return cv2.warpAffine(f, M, (S, S), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def uoc_logo(videos_khung, bang, canh):
    """(a, aC, vung) theo cách uoc_logo_lynix; chỉ khung tâm đủ xa biên."""
    vung = np.zeros((S, S), np.uint8); vung[H - canh // 2:H + canh // 2, H - canh // 2:H + canh // 2] = 1
    vong = cv2.dilate(vung, np.ones((13, 13))) - vung
    SJ, SI, W = [], [], []
    for kh in videos_khung:
        for i, f in enumerate(kh[:len(bang)]):
            cx, cy = bang[i]
            if H < cx < f.shape[1] - H and H < cy < f.shape[0] - H:
                cr = cat(f, cx, cy); sd = cr[vong == 1].astype(np.float32).std(0).mean()
                SJ.append(cr.astype(np.float32)); SI.append(cv2.inpaint(cr, vung, 8, cv2.INPAINT_TELEA).astype(np.float32))
                W.append(1 / (1 + (sd / 6) ** 2))
    SJ, SI, W = np.array(SJ), np.array(SI), np.array(W)[:, None, None, None]
    w = W * np.ones_like(SJ)
    for _ in range(3):
        Wn = w / w.sum(0); Im = (Wn * SI).sum(0); Jm = (Wn * SJ).sum(0)
        Bc = (Wn * (SI - Im) * (SJ - Jm)).sum(0) / ((Wn * (SI - Im) ** 2).sum(0) + 1e-6); A = Jm - Bc * Im
        res = SJ - (A + Bc * SI); s = np.median(abs(res), axis=0) * 1.5 + 2; w = W * (1 / (1 + (res / s) ** 2))
    a = np.clip(1 - Bc, 0, 0.98); a[vung == 0] = 0; A[vung == 0] = 0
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
    np.save(ra / "bang_mau.npy", bang)
    # dời tâm: tâm mẫu ⇒ tâm khối logo (a > 0,1), 2 lượt
    dich = np.zeros(2)
    for _ in range(2):
        a, A, vung, nk = uoc_logo(vk, bang + dich, ar.canh)
        ys, xs = np.nonzero(a.mean(2) > 0.1)
        if not len(xs):
            break
        dich += ((xs.min() + xs.max()) / 2 - (S - 1) / 2, (ys.min() + ys.max()) / 2 - (S - 1) / 2)
    a, A, vung, nk = uoc_logo(vk, bang + dich, ar.canh)
    bang = bang + dich
    am = a.mean(2); ys, xs = np.nonzero(am > 0.1)
    np.save(ra / "bang.npy", bang)
    json.dump({"ghi_chu": f"{ar.muc}: bang do tho tung khung ({len(bang)} khung) tu {', '.join(Path(v).name for v in ar.videos)} (scripts/them_muc_quy_dao.py)",
               "fps_goc": float(fps[0]), "T": list(range(len(bang))), "diem": [[round(float(x), 1), round(float(y), 1)] for x, y in bang], "nb": 900},
              open(ra / f"{ar.muc}_pose.json", "w"), ensure_ascii=False, indent=1)
    np.savez(ra / f"logo_{ar.muc}.npz", a=a, aC=A, vung=vung)
    C = np.where(a > 0.05, A / np.maximum(a, 1e-3), 0)
    cv2.imwrite(str(ra / f"logo_{ar.muc}.png"), np.hstack([cv2.resize(np.dstack([am * 255] * 3).clip(0, 255).astype(np.uint8), None, fx=3, fy=3, interpolation=0),
                                                         cv2.resize(C.clip(0, 255).astype(np.uint8), None, fx=3, fy=3, interpolation=0)]))
    bc = {"muc": ar.muc, "so_video": len(vk), "so_khung": len(bang), "fps": fps, "chac": int((nguon == 2).sum()), "cua_so": int((nguon == 1).sum()),
          "noi_suy": [int(i) for i in np.nonzero(nguon == 0)[0]], "dich_tam": [round(float(v), 1) for v in dich], "khung_uoc_logo": nk,
          "logo_rong_cao": [int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)] if len(xs) else None,
          "a_p50_p90_max": [round(float(v), 3) for v in np.percentile(am[am > 0.05], [50, 90, 100])] if (am > 0.05).any() else None,
          "x_min_max": [round(float(bang[:, 0].min()), 1), round(float(bang[:, 0].max()), 1)],
          "y_min_max": [round(float(bang[:, 1].min()), 1), round(float(bang[:, 1].max()), 1)]}
    json.dump(bc, open(ra / "bao_cao.json", "w"), ensure_ascii=False, indent=1)
    print(json.dumps(bc, ensure_ascii=False))


if __name__ == "__main__":
    main()
