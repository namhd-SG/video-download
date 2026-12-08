"""Tự dò hộp logo bay (B1, không người khoanh) — dùng bởi scripts/hoc_logo.py.
Bản 1 (chỉ NCC lặp lại ở khung xa) bắt nhầm vân cảnh tĩnh (cây/áo/phụ đề) ở 107/75/76/82 ⇒ thêm dấu hiệu chuyển động.
Dấu hiệu mới: logo PHỦ chuyển động KHÁC nền quanh nó (vân cảnh trôi cùng nền), và giữ hình dạng qua các đoạn xa nhau.
- Đọc toàn video xám ½ độ phân giải. 6 đoạn × 7 khung liền nhau.
- Ứng viên: ô năng lượng thông cao cao ở khung đầu mỗi đoạn (3 cỡ).
- mot = tỉ lệ bước (6/đoạn) mà mẫu (cắt từ khung đầu, không cập nhật) khớp NCC ≥ 0,6 trong cửa sổ ±100 px VÀ
  dời mẫu khác dòng chảy (Farneback) của CẢ 4 dải nền quanh hộp > 2 px (lech_ca_bon_phia).
- xa = trung vị NCC lớn nhất toàn khung ở khung đầu các đoạn khác. Điểm = mot · xa.
Toạ độ trả về: khổ ½ đã nhân lại ⇒ khổ 720×1280 (video đọc được resize về 360×640 trước)."""
import cv2
import numpy as np
SC, NSEG, L, WIN = 0.5, 6, 7, 100
TRUNG_TOI_DA = 1   # số dải nền được phép trôi cùng ô (0 = khác cả 4 phía)


def hp(g):
    g = g.astype(np.float32)
    return g - cv2.GaussianBlur(g, (0, 0), 2)


def doc(video):
    c = cv2.VideoCapture(video); fps = c.get(5) or 30.0; G = []
    while True:
        ok, f = c.read()
        if not ok:
            break
        G.append(cv2.cvtColor(cv2.resize(f, (360, 640), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY))
    return G, fps


def ung_vien(H, s, k=60):
    e = cv2.boxFilter(H * H, -1, (s, s)); h, w = H.shape; out = []
    for _ in range(k):
        _, m, _, p = cv2.minMaxLoc(e)
        if m <= 0:
            break
        x, y = p[0] - s // 2, p[1] - s // 2
        if 0 <= x and 0 <= y and x + s <= w and y + s <= h:
            out.append((x, y))
        cv2.rectangle(e, (x, y), (x + s, y + s), -1, -1)
    return out


def lech_ca_bon_phia(F, px, py, s, dx, dy, nguong=2.0):
    """Dời (dx, dy) của ô (px, py, s) khác dòng chảy trung vị của MỌI dải nền trên/dưới/trái/phải (rộng s, sát ô) quá `nguong` px.
    Mép vật thể (quần người đi, 75) luôn có một phía là chính thân vật chuyển động cùng ⇒ trượt; logo phủ khác nền cả 4 phía.
    Dải nằm ngoài khung bị bỏ qua; không còn dải nào ⇒ False."""
    h, w = F.shape[:2]
    dai = [(px, py - s, px + s, py), (px, py + s, px + s, py + 2 * s), (px - s, py, px, py + s), (px + s, py, px + 2 * s, py + s)]
    xet = trung = 0
    for x0, y0, x1, y1 in dai:
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(w, x1), min(h, y1)
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        m = np.median(F[y0:y1, x0:x1].reshape(-1, 2), axis=0)
        xet += 1; trung += np.hypot(dx - m[0], dy - m[1]) <= nguong
    return xet > 0 and trung <= TRUNG_TOI_DA


def bam(Hs, flows, x, y, s):
    """Bám mẫu (cắt ở Hs[0]) qua các khung sau; trả tỉ lệ bước 'khớp + lệch nền'."""
    T = Hs[0][y:y + s, x:x + s]; h, w = Hs[0].shape; px, py = x, y; tot = 0
    for t in range(1, len(Hs)):
        X0, Y0 = max(0, px - WIN), max(0, py - WIN); X1, Y1 = min(w, px + s + WIN), min(h, py + s + WIN)
        m = cv2.matchTemplate(Hs[t][Y0:Y1, X0:X1], T, cv2.TM_CCOEFF_NORMED); _, v, _, p = cv2.minMaxLoc(m)
        nx, ny = X0 + p[0], Y0 + p[1]
        F = flows[t - 1]
        if v >= 0.6 and lech_ca_bon_phia(F, px, py, s, nx - px, ny - py):
            tot += 1
        if v >= 0.6:
            px, py = nx, ny
    return tot / (len(Hs) - 1)


def do_hop(G):
    n = len(G); st = [int(t) for t in np.linspace(0.08 * n, 0.92 * n - L, NSEG)]
    segs = []
    for a in st:
        Hs = [hp(G[a + i]) for i in range(L)]
        fl = [cv2.calcOpticalFlowFarneback(G[a + i], G[a + i + 1], None, 0.5, 3, 15, 3, 5, 1.2, 0) for i in range(L - 1)]
        segs.append((a, Hs, fl))
    R = []
    for si, (a, Hs, fl) in enumerate(segs):
        for s in (24, 36, 48):
            for (x, y) in ung_vien(Hs[0], s):
                if Hs[0][y:y + s, x:x + s].std() < 1:
                    continue
                mot = bam(Hs, fl, x, y, s)
                if mot < 0.5:
                    continue
                T = Hs[0][y:y + s, x:x + s]
                xa = [cv2.minMaxLoc(cv2.matchTemplate(o[1][0], T, cv2.TM_CCOEFF_NORMED))[1] for j, o in enumerate(segs) if j != si]
                R.append(dict(cx=(x + s / 2) / SC, cy=(y + s / 2) / SC, s=s / SC, mot=mot, xa=float(np.median(xa)), khung=a))
    for d in R:
        d["diem"] = d["mot"] * d["xa"]
    R.sort(key=lambda d: -d["diem"])
    return R
