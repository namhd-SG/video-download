"""DEV-ONLY: dựng tài nguyên A4 (`tai_nguyen/quy_dao/a4/`) từ các video A4 mẫu + in số đo. Không chạy trên ca-n.

Dùng: python scripts/dung_a4_tai_nguyen.py --icon-npz do-a4/icon_bay_a4.npz --ra <thư mục> V1.mp4 V2.mp4 ...
 - a4_icon_bay.npz   : a, aC icon bay (học sẵn 01/12 từ màn kết video dev, `do-a4/uoc_bay_a4.py`).
 - a4_tinh_goc.png / a4_tinh_day.png : mẫu lớp phủ ĐỤC cũ (BGRA: trung vị theo thời gian, alpha = điểm ảnh lệch chuẩn thời gian thấp ở MỌI video;
   điểm ảnh ngoài lớp phủ = 0 ⇒ không lưu nội dung video khách).
 - a4_bang_moi.png   : băng mới ĐỤC (trắng bo góc + khỉ + ASTRONEX, công thức bản thử `do-a4/render_a4_mo30.py`, USER chốt D1=A 09/12).
 - a4_chu.npz        : a, aC chữ bay "AI LANGUAGE LEARNING & TUTOR" trên khung W×H tâm (W/2, H/2) (hồi quy J−I = aC − a·I, I = nền Telea).
 - a4_chu_quy_dao.json : {"P": {"288": [[x,y],...], "360": [...]}} tâm chữ theo pha (gộp video cùng chu kỳ, trung vị + làm mượt).
 - MANIFEST.json     : sha256 từng tệp.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

GOC = Path(__file__).resolve().parents[1] / "src" / "tiktok_music_downloader" / "thay_logo"
HOP_GOC, HOP_DAY, DEM = (597, 16, 97, 98), (32, 1148, 373, 89), 6   # đo M1 (x, y, w, h) khổ 720×1280
W_CHU, H_CHU = 170, 30
CHU_KY = (288, 360)
NOI_BANG_MOI = 7                     # băng mới = hộp cũ nới 7 px mỗi phía (bo góc r=22 ⇒ nới 5 hở 2 px ở góc khi kiểm nới 3)


def hp(g):
    g = g.astype(np.float32)
    return g - cv2.GaussianBlur(g, (0, 0), 3)


def doc_mau(v, so=120):
    c = cv2.VideoCapture(v)
    n = int(c.get(cv2.CAP_PROP_FRAME_COUNT))
    F = []
    for k in np.linspace(0, n - 1, so).astype(int):
        c.set(cv2.CAP_PROP_POS_FRAMES, int(k))
        ok, f = c.read()
        if ok:
            F.append(f)
    return np.array(F)


def mau_tinh(videos, hop):
    x, y, w, h = hop
    x0, y0, x1, y1 = x - DEM, y - DEM, x + w + DEM, y + h + DEM
    meds, sds = [], []
    for v in videos:
        F = doc_mau(v)[:, y0:y1, x0:x1].astype(np.float32)
        meds.append(np.median(F, 0))
        sds.append(F.std(0).max(2))
    med = np.median(np.array(meds), 0)
    m = (np.array(sds).max(0) < 10).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    giu = np.zeros_like(m)
    for j in range(1, n):
        if st[j, 4] > 150:
            giu[lab == j] = 1
    giu = cv2.morphologyEx(giu, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    bgra = np.dstack([np.where(giu[..., None] > 0, med, 0).astype(np.uint8), giu * 255])
    print(f"mẫu tĩnh {hop}: ô {bgra.shape[1]}x{bgra.shape[0]} tại ({x0},{y0}), px lớp phủ {int(giu.sum())}, "
          f"lệch giữa video p95 {np.percentile(np.abs(np.array(meds) - med).max(3)[:, giu > 0], 95):.1f}")
    return bgra, (x0, y0)


def logo_vuong(L, c):
    return cv2.resize(cv2.resize(L, (c * 4, c * 4), interpolation=cv2.INTER_AREA), (c, c), interpolation=cv2.INTER_AREA).astype(np.float32)


def bang_moi(gw, gh):
    """Băng mới đúng công thức bản thử mo30 (r=22, khỉ cạnh gh−8, chữ ASTRONEX màu (40,30,25))."""
    L = cv2.imread(str(GOC / "tai_nguyen/quy_dao/render/LOGO_vuong.png"), -1)
    B = np.zeros((gh, gw, 4), np.float32)
    r = 22
    cv2.rectangle(B, (r, 0), (gw - r, gh), (255, 255, 255, 255), -1)
    cv2.rectangle(B, (0, r), (gw, gh - r), (255, 255, 255, 255), -1)
    for cx, cy in ((r, r), (gw - r, r), (r, gh - r), (gw - r, gh - r)):
        cv2.circle(B, (cx, cy), r, (255, 255, 255, 255), -1, lineType=cv2.LINE_AA)
    k = logo_vuong(L, gh - 8)
    ka = k[..., 3:] / 255
    B[4:4 + k.shape[0], 10:10 + k.shape[1], :3] = k[..., :3] * ka + B[4:4 + k.shape[0], 10:10 + k.shape[1], :3] * (1 - ka)
    T = cv2.imread(str(GOC / "tai_nguyen/chu/logo_chu_tran.png"), -1)
    tw = gw - (10 + k.shape[1]) - 22
    th = int(round(T.shape[0] * tw / T.shape[1]))
    T = cv2.resize(T, (tw, th), interpolation=cv2.INTER_AREA).astype(np.float32)
    ta, x1, y1 = T[..., 3:] / 255, 10 + k.shape[1] + 10, (gh - th) // 2
    B[y1:y1 + th, x1:x1 + tw, :3] = np.array([40, 30, 25], np.float32) * ta + B[y1:y1 + th, x1:x1 + tw, :3] * (1 - ta)
    return B.round().clip(0, 255).astype(np.uint8)


def subpx(r, x, y):
    def p(a, b, c):
        d = a - 2 * b + c
        return 0.5 * (a - c) / d if d < 0 else 0.0
    dx = p(r[y, x - 1], r[y, x], r[y, x + 1]) if 0 < x < r.shape[1] - 1 else 0.0
    dy = p(r[y - 1, x], r[y, x], r[y + 1, x]) if 0 < y < r.shape[0] - 1 else 0.0
    return x + dx, y + dy


def do_chu(v, T):
    """[(i, ncc, cx, cy)] mọi khung (tâm chữ khổ 720×1280)."""
    c = cv2.VideoCapture(v)
    out, i = [], 0
    while True:
        ok, f = c.read()
        if not ok:
            break
        r = cv2.matchTemplate(hp(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)), T, cv2.TM_CCOEFF_NORMED)
        _, mx, _, (x, y) = cv2.minMaxLoc(r)
        sx, sy = subpx(r, x, y)
        out.append((i, float(mx), sx + T.shape[1] / 2, sy + T.shape[0] / 2))
        i += 1
    return out


def bang_pha(dos, P, nguong=0.55):
    """Trung vị tâm theo pha i%P (pha 0 tại khung 0, M1) + nội suy vòng cho pha thiếu."""
    xs = [[] for _ in range(P)]
    ys = [[] for _ in range(P)]
    for do in dos:
        for i, s, x, y in do:
            if s >= nguong:
                xs[i % P].append(x)
                ys[i % P].append(y)
    co = np.array([len(a) > 0 for a in xs])
    bang = np.full((P, 2), np.nan)
    bang[co] = [(np.median(a), np.median(b)) for a, b in zip(xs, ys) if a]
    k = np.arange(P)
    for j in (0, 1):
        bang[:, j] = np.interp(k, np.concatenate([k[co] - P, k[co], k[co] + P]), np.tile(bang[co, j], 3))
    # KHÔNG làm mượt: đường nảy có góc gấp, làm mượt 5 khung bo góc lệch 7 px ở pha 0 (soi 157 khung 0, 09/12)
    print(f"bảng pha P={P}: pha có đo {int(co.sum())}/{P}")
    return bang


def hoc_chu(videos_dos, bang_cua):
    """Hồi quy mỗi điểm ảnh J−I = aC − a·I (a chung 3 kênh) trên khung chữ rõ; I = Telea trên vùng chữ."""
    rows = []
    vung = None
    crops = []
    for v, do in videos_dos:
        P = bang_cua[v]
        tot = {i: (x, y) for i, s, x, y in do if s >= 0.6}
        c = cv2.VideoCapture(v)
        i = 0
        while True:
            ok, f = c.read()
            if not ok:
                break
            if i in tot:
                x, y = tot[i]
                M = np.float32([[1, 0, W_CHU / 2 - x], [0, 1, H_CHU / 2 - y]])
                crops.append(cv2.warpAffine(f, M, (W_CHU, H_CHU), flags=cv2.INTER_LINEAR).astype(np.float32))
            i += 1
    C = np.array(crops)
    g = C.mean(3)
    vung = (np.median(g - np.array([cv2.GaussianBlur(x, (0, 0), 3) for x in g]), 0) > 1.5).astype(np.uint8)
    vung = cv2.dilate(vung, np.ones((5, 5), np.uint8))
    S = np.zeros((H_CHU, W_CHU, 3)); SI = np.zeros((H_CHU, W_CHU, 3)); SII = np.zeros((H_CHU, W_CHU)); SD = np.zeros((H_CHU, W_CHU, 3)); SID = np.zeros((H_CHU, W_CHU))
    n = len(C)
    for J in C:
        I = cv2.inpaint(J.astype(np.uint8), vung, 3, cv2.INPAINT_TELEA).astype(np.float32)
        D = J - I
        SI += I; SII += (I * I).sum(2); SD += D; SID += (I * D).sum(2)
    # mô hình D_c = b_c − a·I_c ⇒ chuẩn tắc: b_c = (SD_c + a·SI_c)/n ; a từ đạo hàm theo a
    num = -(SID - (SI * SD).sum(2) / n)
    den = SII - (SI * SI).sum(2) / n
    a = np.clip(num / np.maximum(den, 1e-6), 0, 0.95) * vung
    aC = np.clip((SD + a[..., None] * SI) / n, 0, 255) * vung[..., None]
    print(f"chữ: {n} khung, a p50/p90/max {np.percentile(a[vung > 0], [50, 90, 100]).round(3)}, "
          f"C trung vị (a>0,08) {np.median(aC[a > 0.08] / a[a > 0.08][:, None], 0).round(0)}")
    return a.astype(np.float32), aC.astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--icon-npz", required=True)
    ap.add_argument("--ra", default=str(GOC / "tai_nguyen/quy_dao/a4"))
    ap.add_argument("--mau-chu", required=True, help="video lấy mẫu dò chữ (157), khung 15 hộp (114,904,150,20)")
    ap.add_argument("videos", nargs="+")
    a = ap.parse_args()
    ra = Path(a.ra)
    ra.mkdir(parents=True, exist_ok=True)
    z = np.load(a.icon_npz)
    np.savez_compressed(ra / "a4_icon_bay.npz", a=z["a"].astype(np.float32), aC=z["aC"].astype(np.float32))
    for ten, hop in (("goc", HOP_GOC), ("day", HOP_DAY)):
        bgra, xy = mau_tinh(a.videos, hop)
        cv2.imwrite(str(ra / f"a4_tinh_{ten}.png"), bgra)
        print(f"  {ten} góc trái-trên ô = {xy}")
    x, y, w, h = HOP_DAY
    cv2.imwrite(str(ra / "a4_bang_moi.png"), bang_moi(w + 2 * NOI_BANG_MOI, h + 2 * NOI_BANG_MOI))
    c = cv2.VideoCapture(a.mau_chu)
    c.set(cv2.CAP_PROP_POS_FRAMES, 15)
    _, f0 = c.read()
    T = hp(cv2.cvtColor(f0, cv2.COLOR_BGR2GRAY))[904:924, 114:264].copy()
    dos = {v: do_chu(v, T) for v in a.videos}
    # chu kỳ mỗi video: P cho khớp nhiều nhất giữa khung i và i+P
    bang_cua = {}
    for v, do in dos.items():
        d = {i: (x, y) for i, s, x, y in do if s >= 0.55}
        diem = {P: np.mean([np.hypot(*np.subtract(d[i], d[i + P])) < 8 for i in d if i + P in d] or [0]) for P in CHU_KY}
        bang_cua[v] = max(diem, key=diem.get)
        print(f"{v}: chu kỳ {bang_cua[v]} (khớp {diem}), khung rõ ≥0,55: {len(d)}/{len(do)}")
    bang = {str(P): bang_pha([dos[v] for v in dos if bang_cua[v] == P], P).round(2).tolist() for P in CHU_KY}
    (ra / "a4_chu_quy_dao.json").write_text(json.dumps({"P": bang}, separators=(",", ":")), encoding="utf-8")
    al, aC = hoc_chu(list(dos.items()), bang_cua)
    np.savez_compressed(ra / "a4_chu.npz", a=al, aC=aC)
    man = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(ra.glob("a4_*"))}
    (ra / "MANIFEST.json").write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8")
    print("xong:", list(man))


if __name__ == "__main__":
    main()
