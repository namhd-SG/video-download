"""Cổng KIỂM NỘI DUNG sau khi bộ nhận báo `khop`: logo ở tư thế quỹ đạo có ĐÚNG là logo của mẫu không (màu + hình), không chỉ "ô tối bay đúng đường".

Vì sao: bộ nhận so ảnh XÁM thông cao ⇒ logo lạ cùng khung tối + cùng đường bay (job 19 id 120/121) khớp nhầm icon_A3 (z 38–44 ≫ 16).
Cách đo (agy Cách 1, plan 261204-1606): trên M khung trong 15–85% độ dài (tư thế hữu hạn, k > 0), căn cục bộ (`can_tu_the`), warp ROI về
TOẠ ĐỘ LOGO; mô hình trộn J = a·C + (1−a)·I ⇒ Δ = J − Î ≈ k·T với T = a0·(C − Î), Î = trung vị VÀNH ngoài logo (YCrCb).
- `r_loi`: Pearson CÓ DẤU giữa Δ và T trên LÕI (a0 > 0,05 co vào ~6 px ⇒ bỏ cạnh ô tối chung), kênh [Y, 1,5·Cr, 1,5·Cb] (bù màu yếu hơn sáng).
  Gộp: Δ và T cộng dồn qua khung trước khi tính r (nền đổi chỗ theo khung ⇒ triệt tiêu; logo cộng hưởng).
- `r_mau`: như trên chỉ Cr, Cb (chỉ khi mẫu có màu). `k_hat` = <Δ,T>/<T,T>. `rho_du` = ‖Δ − k̂T‖/‖Δ‖ (cổng chỉ với mục trong RHO_DU_MAX).
- `r_khung_tb`: trung bình cắt tỉa r từng khung (đối chiếu). Khung cháy sáng (>25% lõi Y ≥ 250) bị bỏ.
Mọi hàm ở đây KHÔNG ghi đĩa; `do_noi_dung` có thể ném — nơi gọi (`danh_gia_bong`) bắt và coi như KHÔNG ĐẠT.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .go_va_de.can_tu_the import xam
from .go_va_de.khung import he_so
from .kho_muc import kho

SO_KHUNG_DO, KHUNG_TOI_THIEU = 12, 5
# Số khung đo theo mục (mặc định SO_KHUNG_DO). Lynix (a≈0,2, Cb yếu 6,5× xanh lá): 12 khung ⇒ 81 đạt chỉ 54% khi đổi bộ khung
# (agy R1b Q2); 96 khung ⇒ 81 đạt 92,8% bootstrap (đo 07/12 lane plans-b5).
SO_KHUNG_MUC: dict[str, int] = {"icon_lynix": 96}
DOAN_DO = (0.15, 0.85)           # phần độ dài video lấy khung đo (tránh intro/outro)
DEM_VANH = 12                    # đệm ô toạ độ logo (px logo) để có vành ngoài
CO_LOI, VANH_TRONG, VANH_NGOAI = 6, 3, 10
TRONG_SO = np.array([1.0, 1.5, 1.5], np.float32)  # Y, Cr, Cb
TI_MAU = 0.15                    # mẫu "có màu" khi độ lệch chuẩn T(Cr,Cb) ≥ TI_MAU·T(Y)
# Ngưỡng TẠM (ĐK ĐP-c7: chốt sau bảng hiệu chỉnh + agy phán + ĐP gật)
# k_hat tối thiểu theo mục (agy R1b 07/12 Q2): _pearson trừ trung bình kênh nên logo cùng hình KHÁC MÀU vẫn đạt r_loi/r_mau;
# k_hat (hệ số khớp biên độ) của logo thật 74/90/91 = 1,01–1,16, logo đổi màu/xám ≤ 0,35, âm v25 = 0,14 ⇒ ngưỡng 0,6.
# R2b: k_hat gộp 3 kênh vẫn lọt logo vàng/lục lam (0,61/0,82) ⇒ đòi thêm k TỪNG KÊNH (Y, Cr, Cb, không trừ TB) ≥ ngưỡng:
# đổi màu làm lệch dấu ở ít nhất một kênh màu.
K_HAT_MIN: dict[str, float] = {"icon_xanh_la": 0.6, "icon_lynix": 0.4, "icon_p_tim": 0.6}
# Cận dưới k TỪNG KÊNH (Y, Cr, Cb) (mặc định = K_HAT_MIN của mục cho cả 3). Lynix (đỏ, a≈0,2, nền bận) — agy R1b Q2:
# - Cr là kênh mạnh của logo đỏ: dương thật k_Cr ≥ 0,62 (39 nền goc/v* ghép logo thật) ⇒ đòi ≥ 0,5; logo đỏ NHẠT/TỐI đậm 1,5–2× có k_Cr 0,25–0,49.
# - Cb yếu (81 gộp 0,19, nhiễu theo bộ khung) ⇒ chỉ đòi KHÔNG ĐỔI DẤU (≥ 0): logo lệch sắc −15° có k_Cb ≤ −0,10.
# - chữ P tím (82/83, đục 0,6–0,8, nền phẳng ⇒ k ổn định): thật 82/83 bốc 12 khung ×2000: Y 0,91–1,22, Cr 0,88–1,14, Cb 0,85–1,07;
#   39 nền goc/v* ghép P thật: Y 0,87–1,33, Cr 0,93–1,07, Cb 0,97–1,02 ⇒ cửa Y ≥ 0,75 (P tối V0,7 đậm 1,5× có Y 0,09–0,65), Cr/Cb 0,75–1,3
#   (lệch sắc ≥ +25° có Cr ≤ 0,61; −30° có Cr ≥ 1,39 hoặc Cb ≤ 0,75). Lọt: lệch sắc ±15° trên 2/3 nền (gần như chính chữ P). Đo 08/12.
# 54/107 (siết 08/12, agy R1b Q4): dương = bootstrap thật + 39 nền goc/v* ghép, lề 0,03; chặn alpha ×1,3/×1,5, desat, hue ≥ 25 (54: trừ v25), xem plan.
K_KENH_MIN: dict[str, tuple[float, float, float]] = {"icon_lynix": (0.1, 0.5, 0.0), "icon_p_tim": (0.75, 0.75, 0.75)}
# Tỉ lệ k_Cr / k_Y tối thiểu (logo đỏ nhạt/tối hơn nhưng đậm hơn: Y lên, Cr tụt ⇒ tỉ lệ 0,21–0,49; thật 61/100/81 ≥ 0,85).
TI_CR_Y_MIN: dict[str, float] = {"icon_lynix": 0.6}
# R3b: k tỉ lệ với độ đục ⇒ logo lạ ĐẬM hơn (a 0,46–1,0, kể cả sai màu) đẩy mọi k vượt cận dưới ⇒ thêm CẬN TRÊN, số phải hữu hạn.
# Dương thật: 74/90/91 k_hat 1,06–1,16, k_kenh ≤ 1,51; 38 nền goc/v* đè logo thật k_hat ≤ 1,14, k_kenh ≤ 1,81. Lọt R3b: k_hat ≥ 1,46 hoặc kênh ≥ 2,05.
# lynix: dương 96 khung ≤ 1,26; cùng màu đậm 1,5× = 1,46. p_tim: dương ≤ 1,14 (thật) / 1,09 (ghép); cùng màu đậm 1,5× = 1,48–1,53.
K_HAT_MAX: dict[str, float] = {"icon_xanh_la": 1.6, "icon_lynix": 1.4, "icon_p_tim": 1.4}
# Cận trên k TỪNG KÊNH (Y, Cr, Cb).
K_KENH_MAX: dict[str, tuple[float, float, float]] = {"icon_xanh_la": (2.0,) * 3, "icon_lynix": (2.0,) * 3, "icon_p_tim": (2.0, 1.3, 1.3)}
# 54 (agy R2b Q4/Q7): nền goc/v40.mp4 TRÙNG BYTE 54.mp4 (dán logo 2 lần ⇒ k ~1,25) ⇒ bỏ khỏi dương; 38 nền sạch + bootstrap thật max k_hat 1,099,
# (Y, Cr, Cb) (1,118; 1,126; 1,144) ⇒ trần +0,03. Đo lại 08/12 scratchpad cong54rho.
# Cận trên rho_du (phần dư không giải thích bởi k̂·mẫu) — mục có khoá này BẮT BUỘC có rho_du hữu hạn. 54: dương sạch max 0,211 (v26), bootstrap 0,153;
# chặn dark V0.7 (0,63–0,67), hue ±25..±45 (0,25–0,41), desat S0.6 (0,28); còn lọt hue ±15 trên 1/4 nền (v25, 0,17–0,19).
RHO_DU_MAX: dict[str, float] = {}
# Ngưỡng riêng của mục khai bằng DỮ LIỆU (manifest muc/<mục>.json, khối `kiem_noi_dung`; lý do đo nằm ở `ghi_chu` của manifest): gộp vào các bảng trên.
for _m in kho():
    for _bang, _khoa in ((K_HAT_MIN, "k_hat_min"), (K_KENH_MIN, "k_kenh_min"), (K_HAT_MAX, "k_hat_max"), (K_KENH_MAX, "k_kenh_max"),
                         (RHO_DU_MAX, "rho_du_max"), (TI_CR_Y_MIN, "ti_cr_y_min")):
        if _khoa in _m.kiem_noi_dung:
            _bang[_m.ten] = _m.kiem_noi_dung[_khoa]
R_LOI_MIN, R_MAU_MIN = 0.25, 0.10
# RANH MÀN KẾT (agy R1b Q1): mục có màn kết cố định DUOI_KET_GIAY giả định ranh ở n − m. Video cắt đuôi (thiếu màn kết) ⇒ logo cũ lộ ở
# m khung cuối; màn kết dài hơn ⇒ gỡ + dán logo mới lên nền sạch. Đo k_hat gộp RANH_SO khung (bước 2) ngay TRƯỚC và ngay SAU ranh:
# thật 61/100/81 trước 0,85–1,41 / sau ≤ 0,10; thiếu màn kết: sau ≈ 0,98; màn kết dài: trước ≈ 0,01.
CAN_RANH_KET = frozenset({"icon_lynix"})
RANH_SO, RANH_BUOC = 12, 2
RANH_THAN_MIN, RANH_KET_MAX = 0.4, 0.3  # agy phán 04/12 18:07 (bảng hiệu chỉnh 261204-1806), vẫn TẠM: đi bong tới khi đủ ca A67 thật


def _o_logo(bd):
    """Mặt nạ (lõi, vành) + a0, Cy0 trong ô logo có đệm (S+2·DEM_VANH)."""
    p = DEM_VANH
    a0 = cv2.copyMakeBorder(bd.a0, p, p, p, p, cv2.BORDER_CONSTANT, value=0)
    Cy0 = cv2.copyMakeBorder(bd.Cy0, p, p, p, p, cv2.BORDER_CONSTANT, value=0)
    m = (a0 > 0.05).astype(np.uint8)
    loi = cv2.erode(m, np.ones((2 * CO_LOI + 1,) * 2, np.uint8)).astype(bool)
    ngoai = (a0 > 0.02).astype(np.uint8)
    vanh = (cv2.dilate(ngoai, np.ones((2 * VANH_NGOAI + 1,) * 2, np.uint8)) - cv2.dilate(ngoai, np.ones((2 * VANH_TRONG + 1,) * 2, np.uint8))).astype(bool)
    return loi, vanh, a0, Cy0


def _cat_ve_logo(f, cx, cy, g, S):
    """Khung BGR ⇒ ô (S+2·DEM)² TOẠ ĐỘ LOGO (ngược phép đặt `BanDo._dat`): tâm logo giữa ô, bỏ xoay g, co 1/s."""
    H, W = f.shape[:2]
    sx, sy, s = he_so(H, W)
    SS = S + 2 * DEM_VANH
    M = cv2.getRotationMatrix2D((cx * sx, cy * sy), -g, 1.0 / s)
    M[:, 2] += (SS / 2 - cx * sx, SS / 2 - cy * sy)
    return cv2.warpAffine(f, M, (SS, SS), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _pearson(x, y):
    """Pearson có dấu; x, y [N, C] — trừ TB từng kênh rồi nối. Phương sai ~0 ⇒ 0."""
    x = (x - x.mean(0)).ravel()
    y = (y - y.mean(0)).ravel()
    d = float(np.sqrt((x @ x) * (y @ y)))
    return float(x @ y) / d if d > 1e-9 else 0.0


def chon_khung(poses, ks, n, so_khung: int = SO_KHUNG_DO):
    """≤ so_khung chỉ số khung cách đều trong DOAN_DO có tư thế hữu hạn và k > 0."""
    a, b = int(DOAN_DO[0] * n), int(DOAN_DO[1] * n)
    ung = [i for i in range(a, max(a, b)) if np.all(np.isfinite(poses[i])) and ks[i] > 0]
    if len(ung) <= so_khung:
        return ung
    return [ung[int(j)] for j in np.linspace(0, len(ung) - 1, so_khung).round()]


def do_tren_khung(frames, ctx, poses_can, ks):
    """Số đo từ các khung đã đọc. frames: list BGR; poses_can: (cx,cy,g) đã căn; ks: hệ số k từng khung. Trả dict số đo."""
    bd = ctx.bd
    loi, vanh, a0, Cy0 = _o_logo(bd)
    w = TRONG_SO
    sD, sT, rs, bo_chay = None, None, [], 0
    for f, (cx, cy, g), k in zip(frames, poses_can, ks):
        J = cv2.cvtColor(_cat_ve_logo(f, cx, cy, g, bd.S), cv2.COLOR_BGR2YCrCb).astype(np.float32)
        if (J[..., 0][loi] >= 250).mean() > 0.25:
            bo_chay += 1
            continue
        I = np.median(J[vanh], axis=0)
        D = (J[loi] - I) * w
        T = (a0[loi, None] * (Cy0[loi] - I)) * w * k
        rs.append(_pearson(D, T))
        sD = D if sD is None else sD + D
        sT = T if sT is None else sT + T
    out = dict(n_khung=len(rs), bo_chay=bo_chay, n_loi=int(loi.sum()))
    if not rs:
        return out
    tT = sT.std(0)
    co_mau = bool(tT[1:].mean() >= TI_MAU * max(tT[0], 1e-6))
    k_hat = float((sD * sT).sum() / max((sT * sT).sum(), 1e-9))
    k_kenh = (sD * sT).sum(0) / np.maximum((sT * sT).sum(0), 1e-9)  # (Y, Cr, Cb)
    du = sD - k_hat * sT
    rr = np.sort(rs)
    cat = rr[len(rr) // 5: len(rr) - len(rr) // 5] if len(rr) >= 5 else rr
    out.update(r_loi=round(_pearson(sD, sT), 4), r_mau=round(_pearson(sD[:, 1:], sT[:, 1:]), 4) if co_mau else None, co_mau=co_mau,
               k_hat=round(k_hat, 3), k_kenh=[round(float(v), 3) for v in k_kenh], rho_du=round(float(np.linalg.norm(du) / max(np.linalg.norm(sD), 1e-9)), 4),
               r_khung_tb=round(float(cat.mean()), 4))
    return out


def dat_ranh_ket(rk: dict | None) -> bool:
    """Ranh màn kết đúng chỗ: đủ khung hai phía, số hữu hạn, logo CÒN ngay trước ranh (k_than ≥ RANH_THAN_MIN) và ĐÃ TẮT ngay sau (k_ket ≤ RANH_KET_MAX)."""
    if not rk or rk.get("n_than", 0) < KHUNG_TOI_THIEU or rk.get("n_ket", 0) < KHUNG_TOI_THIEU:
        return False
    kt, kk = rk.get("k_than"), rk.get("k_ket")
    if kt is None or kk is None or not (math.isfinite(kt) and math.isfinite(kk)):
        return False
    return kt >= RANH_THAN_MIN and kk <= RANH_KET_MAX


# Cổng PHỦ KÍN (mục `phu_kin` trong CAU_HINH, ảnh kín xoay): không có bản đồ a/aC ⇒ đo NCC (xám) của MẪU ĐÃ XOAY theo góc bảng với khung thật,
# tìm ±NCC_DICH px quanh tư thế bảng; đạt khi NCC trung bình ≥ NCC_TB_MIN và ≥ NCC_TI_LE khung có NCC ≥ NCC_KHUNG_MIN. Ngưỡng TẠM (đo 08/12 video 75: xem plan).
# NCC_TB_MIN 0,5→0,6 (agy R2b Q8): 75 không xoay (no_rotation_g0) lọt nhan + cổng 0,5 ở 0,56; dương bootstrap 12 khung min 75 0,71 / 76 0,79, 360p crf28 0,78 / 0,68.
NCC_DICH, NCC_TB_MIN, NCC_KHUNG_MIN, NCC_TI_LE = 4, 0.6, 0.45, 0.75


def _thong_cao(g: np.ndarray) -> np.ndarray:
    """Thông cao xám σ=3: bỏ nền chậm, giữ nét logo (logo BÁN TRONG SUỐT: xám thô khớp kém trên nền rối)."""
    return g - cv2.GaussianBlur(g, (0, 0), 3)


def do_noi_dung_phu_kin(video: str, best: dict, muc: str) -> dict:
    """Đo NCC mẫu xoay (thu_vien.doc_logo()[muc]['L0'], lõi 72% như bộ nhận) tại tư thế bảng trên ≤ SO_KHUNG_DO khung 15–85% độ dài. Ném ValueError nếu video hỏng.
    Khung đưa về TV.KHUNG_GOC (720×1280) như bộ nhận ⇒ mẫu/σ/±NCC_DICH đúng mọi độ phân giải 9:16 (agy R1b Q5b: 1080p từng trượt 100%).
    Mục có `ncc_thong_cao` (logo bán trong suốt, icon_mat_76): NCC trên thông cao của cả mẫu và khung, lấy max(NCC L0, NCC L1)
    (L0 = logo trên nền đen, L1 = trên nền trắng: nền sáng/tối đều khớp). `ncc_q` = nửa cạnh lõi (mặc định 36% cạnh mẫu);
    76: 30 ⇒ lõi 60 px nằm hẳn trong khối 73 px (lõi 92 px ôm viền đệm 0 ⇒ nền sáng trượt, ô trắng rỗng gần đạt — agy R1b)."""
    from . import CAU_HINH
    from . import thu_vien as TV
    from .tu_the_khung import tu_the_khung

    cfg = CAU_HINH[muc]
    hc = bool(cfg.get("ncc_thong_cao"))
    loc = _thong_cao if hc else (lambda x: x)
    lg = TV.doc_logo()[muc]
    mau = [lg["L0"].astype(np.float32)] + ([lg["L1"].astype(np.float32)] if hc else [])
    h, w = mau[0].shape
    q = int(cfg.get("ncc_q") or min(h, w) * 0.36)
    cap = cv2.VideoCapture(video)
    try:
        if not cap.isOpened():
            raise ValueError(f"không mở được video: {video}")
        fps, n = cap.get(cv2.CAP_PROP_FPS) or 30.0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if n < KHUNG_TOI_THIEU:
            raise ValueError(f"video {n} khung")
        poses = tu_the_khung(best, n, fps)
        ncc = []
        for i in chon_khung(poses, [1.0] * n, n, SO_KHUNG_DO):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
            ok, f = cap.read()
            if not ok:
                continue
            cx, cy, g = (float(v) for v in poses[i])
            gr = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
            if (gr.shape[1], gr.shape[0]) != TV.KHUNG_GOC:
                gr = cv2.resize(gr, TV.KHUNG_GOC, interpolation=cv2.INTER_AREA)
            X, Y, m = int(round(cx)), int(round(cy)), q + NCC_DICH
            gx = loc(cv2.copyMakeBorder(gr, m, m, m, m, cv2.BORDER_REPLICATE).astype(np.float32))[Y:Y + 2 * m + 1, X:X + 2 * m + 1]
            M = cv2.getRotationMatrix2D((w / 2, h / 2), g, 1)
            tot = -1.0
            for L in mau:
                r = cv2.warpAffine(L, M, (w, h), borderMode=cv2.BORDER_REFLECT)
                T = np.ascontiguousarray(loc(r)[h // 2 - q:h // 2 + q, w // 2 - q:w // 2 + q])
                tot = max(tot, float(np.nan_to_num(cv2.matchTemplate(gx, T, cv2.TM_CCOEFF_NORMED), nan=-1.0).max()))
            ncc.append(tot)
    finally:
        cap.release()
    a = np.array(ncc, float)
    return dict(phu_kin=True, n_khung=len(a), muc_do=muc, ncc_tb=round(float(a.mean()), 4) if len(a) else None,
                ti_le_khung=round(float((a >= NCC_KHUNG_MIN).mean()), 3) if len(a) else None)


def dat_noi_dung(so: dict) -> bool:
    """Luật cổng (ngưỡng TẠM): đủ khung, r_loi ≥ R_LOI_MIN (NaN ⇒ không đạt), mẫu có màu ⇒ r_mau ≥ R_MAU_MIN; mục có K_HAT_MIN thêm:
    đủ 3 k_kenh, mọi số hữu hạn, K_HAT_MIN ≤ k_hat ≤ K_HAT_MAX, K_KENH_MIN[kênh] (mặc định K_HAT_MIN) ≤ k_kenh ≤ K_KENH_MAX[kênh],
    k_Cr ≥ TI_CR_Y_MIN·k_Y (nếu mục có); mục có màn kết (CAN_RANH_KET) thêm `dat_ranh_ket`."""
    if so.get("phu_kin"):  # cổng phủ kín: NCC mẫu xoay (không có r_loi / k_hat)
        tb, tl = so.get("ncc_tb"), so.get("ti_le_khung")
        return so.get("n_khung", 0) >= KHUNG_TOI_THIEU and tb is not None and tl is not None and math.isfinite(tb) and tb >= NCC_TB_MIN and tl >= NCC_TI_LE
    if so.get("n_khung", 0) < KHUNG_TOI_THIEU or so.get("r_loi") is None:
        return False
    if not so["r_loi"] >= R_LOI_MIN:
        return False
    muc = so.get("muc_do")
    k_min = K_HAT_MIN.get(muc)
    if k_min is not None:
        k_hat, kk = so.get("k_hat"), list(so.get("k_kenh") or [])
        if len(kk) != 3 or any(v is None or not math.isfinite(v) for v in [k_hat, *kk]):  # thiếu/NaN/inf ⇒ không mở cửa
            return False
        if k_hat < k_min or any(v < lo for v, lo in zip(kk, K_KENH_MIN.get(muc, (k_min,) * 3))):
            return False
        if k_hat > K_HAT_MAX.get(muc, math.inf) or any(v > hi for v, hi in zip(kk, K_KENH_MAX.get(muc, (math.inf,) * 3))):
            return False
        if muc in TI_CR_Y_MIN and kk[1] < TI_CR_Y_MIN[muc] * kk[0]:
            return False
        if muc in RHO_DU_MAX:
            rho = so.get("rho_du")
            if rho is None or not math.isfinite(rho) or rho > RHO_DU_MAX[muc]:
                return False
    if muc in CAN_RANH_KET and not dat_ranh_ket(so.get("ranh_ket")):
        return False
    return not so.get("co_mau") or (so.get("r_mau") is not None and so["r_mau"] >= R_MAU_MIN)


def do_noi_dung(video: str, best: dict, muc: str | None = None) -> dict:
    """Đọc ≤12 khung của `video` tại tư thế quỹ đạo `best` (kết quả nhận) và đo nội dung theo bản đồ của `muc` (mặc định best['muc']).
    Ném ValueError nếu mục không có bản đồ / video hỏng."""
    from .render_quy_dao import BoiCanh, k_khung  # muộn: tránh vòng import với __init__
    from .tu_the_khung import so_khung_ket, tu_the_khung, tu_the_ngoai_suy

    muc = muc or best.get("muc")
    from . import CAU_HINH
    if CAU_HINH.get(muc, {}).get("phu_kin"):
        return do_noi_dung_phu_kin(video, best, muc)
    ctx = BoiCanh(muc)
    cap = cv2.VideoCapture(video)
    try:
        if not cap.isOpened():
            raise ValueError(f"không mở được video: {video}")
        fps, n = cap.get(cv2.CAP_PROP_FPS) or 30.0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if n < KHUNG_TOI_THIEU:
            raise ValueError(f"video {n} khung")
        poses = tu_the_khung(best, n, fps)
        ks = [k_khung(muc, i, fps) for i in range(n)]
        frames, pc, kk = _doc_khung(cap, ctx, chon_khung(poses, ks, n, SO_KHUNG_MUC.get(muc, SO_KHUNG_DO)), poses, ks)
        so = do_tren_khung(frames, ctx, pc, kk)
        if muc in CAN_RANH_KET:
            so["ranh_ket"] = _do_ranh_ket(cap, ctx, best, n, fps, so_khung_ket(best, fps), tu_the_ngoai_suy)
    finally:
        cap.release()
    so["muc_do"] = muc
    return so


def _doc_khung(cap, ctx, chi_so, poses, ks):
    """Đọc các khung `chi_so` (bỏ khung đọc hỏng), căn tư thế cục bộ ⇒ (frames, tư thế đã căn, k)."""
    frames, pc, kk = [], [], []
    for i in chi_so:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
        ok, f = cap.read()
        if not ok:
            continue
        cx, cy, g = (float(v) for v in poses[i])
        frames.append(f)
        pc.append(ctx.can(f, cx, cy, g))
        kk.append(ks[i])
    return frames, pc, kk


def _do_ranh_ket(cap, ctx, best, n, fps, m, ngoai_suy) -> dict:
    """k_hat gộp RANH_SO khung ngay trước ranh e = n − m (thân) và ngay sau (màn kết), tư thế theo công thức đường bay ngoại suy."""
    e = n - m
    than = [i for i in range(e - RANH_BUOC, e - RANH_BUOC * (RANH_SO + 1), -RANH_BUOC) if i >= 0]
    ket = [i for i in range(e, min(n, e + RANH_BUOC * RANH_SO), RANH_BUOC)]
    out = {"e": e, "m": m}
    for ten, cs in (("than", than), ("ket", ket)):
        so = {}
        if cs:
            fr, pc, kk = _doc_khung(cap, ctx, cs, dict(zip(cs, ngoai_suy(best, cs, fps))), {i: 1.0 for i in cs})
            so = do_tren_khung(fr, ctx, pc, kk)
        out[f"n_{ten}"], out[f"k_{ten}"] = so.get("n_khung", 0), so.get("k_hat")
    return out
