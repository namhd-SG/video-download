"""Kiểm TRƯỚC render (vùng nào thay được) + kiểm SAU render (bản ra đã sạch đủ 4 vùng). Mỗi hàm 1 lượt đọc tuần tự video.

kiem_truoc ⇒ `da_thay` ⊆ {icon_goc, nhan_day, chu_bay} (icon_bay do bộ nhận quyết: `khop`). Ngưỡng đặt từ số đo 09/12 trên 155/157/158/dev
+ 5 video không phải A4 job 21 (scripts/do_a4_nguong.py in số, ghi ở plan 261209 mục "Số đo ngưỡng").
"""
from __future__ import annotations

import numpy as np
import cv2

from ..tu_the_khung import tu_the_khung
from . import hang as H
from .can_bay import can_bay
from .chong import BoKhi, chong_bay, chong_chu
from .chu_bay import NGUONG_RO, chon_chu_ky, do_khung, mau_do, thong_cao
from .tai_nguyen_a4 import nap
from .vung_tinh import mau_moi_720, ncc_mau, ncc_moi, tim_dich, ve_720

T_TINH, TI_TINH = 0.80, 0.95        # vùng tĩnh có mẫu cũ: NCC ≥ 0,80 ở ≥ 95 % khung đo VÀ mọi khung đo 1 s đầu/cuối
T_CHU, BIEN_CHU, N_CHU_MIN, N_RO_MIN = 0.50, 0.30, 30, 20   # đo 09/12: A4 ti_le 0,74–1,0 (P kia ≤0,02); âm 0
T_TINH_SAU, T_MOI_SAU = 0.30, 0.80  # sau: |NCC mẫu cũ| < 0,30 và NCC logo mới ≥ 0,80 ở MỌI khung đo (360×640: 0,88 do co giãn)
T_CHONG_TRUOC, T_CON_LAI = 0.50, 0.20   # chồng ảnh (chong.py): trước gỡ |NCC| ≥ 0,50 (đo thấy lớp phủ); sau: |biên độ sau / trước| < 0,20
N_BAY_MIN = 30                       # khung icon bay chồng tối thiểu (video thật 91–116 s: ~600–800)
VUNG_TINH = ("icon_goc", "nhan_day")


def _trong_bang(cx: float, cy: float, noi: float = H.NOI_BANG + H.CANH_BAY / 2) -> bool:
    x, y, w, h = H.HOP_DAY
    return x - noi <= cx <= x + w + noi and y - noi <= cy <= y + h + noi


def _p85_ngoai_tinh(g720: np.ndarray) -> float:
    m = np.ones(g720.shape, bool)
    for x, y, w, h in (H.HOP_GOC, H.HOP_DAY):
        m[y - H.DEM:y + h + H.DEM, x - H.DEM:x + w + H.DEM] = False
    return float(np.percentile(g720[::4, ::4][m[::4, ::4]], 85))


def _doc(video: str, chon, han=None):
    """Đọc tuần tự; `chon(i, n)` ⇒ có cần khung i (grab bỏ qua khung không cần). Sinh (i, n, khung 720×1280)."""
    cap = cv2.VideoCapture(video)
    try:
        if not cap.isOpened():
            raise ValueError(f"không mở được video: {video}")
        n, i = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), 0
        while cap.grab():
            if han is not None and i % 30 == 0:
                han()
            if chon(i, n):
                ok, f = cap.retrieve()
                if not ok:
                    break
                yield i, n, ve_720(f)
            i += 1
        yield i, n, None   # khung kết: i = số khung đọc được
    finally:
        cap.release()


def _co_tinh(i, n):
    return i % H.BUOC_TINH == 0 or ((i < H.FPS or i >= n - H.FPS) and i % H.BUOC_DO == 0)


def kiem_truoc(video: str, best: dict, han=None) -> dict:
    """{da_thay, ly_do{vùng}, dich{vùng}, chu{P,pha,ti_le,ti_le_khac,n_tot,khung_ro}, chu_ro{i: (x,y)}, man_ket_tu, so_khung, fps,
    bay_khung[i], bay_tam{i: (x,y) đã căn}, so{...}}. `bay_khung`/`bay_tam`/`chu_ro` = tập khung kiem_sau chồng lại ĐÚNG những khung này (cùng vị trí) để so trước/sau."""
    tn = nap()
    md = mau_do(tn)
    cap = cv2.VideoCapture(video)
    fps, n0 = cap.get(cv2.CAP_PROP_FPS) or 0.0, int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    if best.get("bien_the") != H.BIEN_THE or abs(fps - H.FPS) > H.LECH_FPS:   # biến thể co giãn / fps lạ ⇒ không vùng nào (cho_nguoi)
        ly = f"ngoai_pham_vi: bien_the={best.get('bien_the')!r} fps={fps:.2f}"
        return {"da_thay": [], "ly_do": {v: ly for v in (*VUNG_TINH, "chu_bay")}, "dich": {v: [0, 0] for v in VUNG_TINH},
                "chu": {"P": None, "pha": None, "ti_le": 0.0, "ti_le_khac": 0.0, "n_tot": 0, "khung_ro": []},
                "chu_ro": {}, "man_ket_tu": n0, "so_khung": n0, "fps": float(fps), "bay_khung": [], "bay_tam": {}, "so": {}}
    poses = tu_the_khung(best, max(n0, 1), fps)   # n0 = số khung khai báo; khung đọc thêm (n > n0) không đo icon
    dos, sang, bay, tinh, cat_chu, bay_tam = [], [], [], {v: [] for v in VUNG_TINH}, {}, {}
    cb, cc = chong_bay(tn), chong_chu(tn)
    dau, dich, n = [], {}, 0
    mau = {"icon_goc": tn.goc, "nhan_day": tn.day}
    for i, n, f in _doc(video, lambda i, n: i % H.BUOC_DO == 0 or _co_tinh(i, n), han):
        if f is None:
            n = i
            break
        g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        if i % H.BUOC_DO == 0:
            dos.append((i, *do_khung(thong_cao(g), md)))
            sang.append((i, _p85_ngoai_tinh(g)))
            if dos[-1][1] >= NGUONG_RO:   # giữ ô thông cao quanh chữ để chồng "trước" trên đúng tập khung rõ (sau khi chọn chu kỳ)
                c1 = chong_chu(tn)
                if c1.them(g, dos[-1][2], dos[-1][3]):
                    cat_chu[i] = (dos[-1][2], dos[-1][3], c1.tong)
            if i < len(poses) and np.all(np.isfinite(poses[i, :2])) and not _trong_bang(*poses[i, :2]):
                tam = can_bay(tn, f, *poses[i, :2])   # chồng ở ĐÚNG tâm render sẽ gỡ (can_bay.py), không ở tư thế mô hình
                if cb.them(g, *tam):
                    bay.append(i)
                    bay_tam[i] = tam
        if _co_tinh(i, n):
            if not dich:
                dau.append((i, f))
                if len(dau) < 8:
                    continue
                dich = {v: tim_dich([x for _, x in dau], mau[v])[0] for v in VUNG_TINH}
                for j, x in dau:
                    for v in VUNG_TINH:
                        tinh[v].append((j, ncc_mau(x, mau[v], dich[v])))
                continue
            for v in VUNG_TINH:
                tinh[v].append((i, ncc_mau(f, mau[v], dich[v])))
    # màn kết: đoạn ĐUÔI liên tục tối (L6); ngắn hơn 1 s ⇒ coi như không có
    man_ket_tu = n
    for i, s in reversed(sang):
        if s >= H.MAN_KET_SANG:
            break
        man_ket_tu = i
    if n - man_ket_tu < H.MAN_KET_MIN_GIAY * H.FPS:
        man_ket_tu = n
    da, ly_do, so = [], {}, {}
    for v in VUNG_TINH:
        x = np.array([s for _, s in tinh[v]]) if tinh[v] else np.zeros(0)
        bien = [s for j, s in tinh[v] if j < H.FPS or j >= n - H.FPS]
        ti = float((x >= T_TINH).mean()) if len(x) else 0.0
        so[v] = {"ti_le": round(ti, 3), "p05": round(float(np.percentile(x, 5)), 3) if len(x) else None, "n": len(x),
                 "bien_min": round(min(bien), 3) if bien else None, "dich": list(dich.get(v, (0, 0)))}
        if len(x) >= 10 and ti >= TI_TINH and bien and min(bien) >= T_TINH:
            da.append(v)
        else:
            ly_do[v] = f"ti_le {ti:.2f} bien_min {so[v]['bien_min']}"
    ck = chon_chu_ky([d for d in dos if d[0] < man_ket_tu], tn)
    ck["khung_ro"] = [i for i in ck["khung_ro"] if i in cat_chu]
    for i in ck["khung_ro"]:
        cc.tong += cat_chu[i][2]
        cc.n += 1
    so["icon_bay"] = {"chong_truoc": cb.ncc(), "bien_do": cb.bien_do(), "n": cb.n}
    so["chu_bay"] = {"chong_truoc": cc.ncc(), "bien_do": cc.bien_do(), "n": cc.n}
    if ck["P"] and ck["n_tot"] >= N_CHU_MIN and ck["ti_le"] >= T_CHU and ck["ti_le"] - ck["ti_le_khac"] >= BIEN_CHU and len(ck["khung_ro"]) >= N_RO_MIN:
        da.append("chu_bay")
    else:
        ly_do["chu_bay"] = f"P {ck['P']} ti_le {ck['ti_le']} khac {ck['ti_le_khac']} n_tot {ck['n_tot']} ro {len(ck['khung_ro'])}"
    return {"da_thay": da, "ly_do": ly_do, "dich": {v: list(dich.get(v, (0, 0))) for v in VUNG_TINH}, "chu": ck,
            "chu_ro": {i: cat_chu[i][:2] for i in ck["khung_ro"]}, "man_ket_tu": int(man_ket_tu), "so_khung": int(n), "fps": float(fps),
            "bay_khung": bay, "bay_tam": bay_tam, "so": so}


def kiem_sau(ra: str, best: dict, kt: dict, han=None) -> dict:
    """Bản ra đạt ⟺ 4 vùng sạch: tĩnh hai chiều (hết cũ + có mới) ở MỌI khung đo; icon bay + chữ: chồng ảnh trên ĐÚNG tập khung của
    kiem_truoc (icon: sau khi tháo logo mới mờ) có |NCC| < T_CHONG_SAU, và phép đo trước gỡ đã thấy lớp phủ (≥ T_CHONG_TRUOC)."""
    tn = nap()
    moi = mau_moi_720(tn)
    bay_k, ro = set(kt["bay_khung"]), kt["chu_ro"]
    mau = {"icon_goc": tn.goc, "nhan_day": tn.day}
    cu, mo, n = {v: [] for v in VUNG_TINH}, {v: [] for v in VUNG_TINH}, 0
    poses = tu_the_khung(best, kt["so_khung"], kt["fps"])
    cb, cc, bo_khi = chong_bay(tn), chong_chu(tn), BoKhi(H.CANH_BAY, H.DUC_BAY)
    for i, n, f in _doc(ra, lambda i, n: _co_tinh(i, n) or i in bay_k or i in ro, han):
        if f is None:
            n = i
            break
        if _co_tinh(i, n):
            for v in VUNG_TINH:
                cu[v].append(ncc_mau(f, mau[v], tuple(kt["dich"][v])))
                mo[v].append(ncc_moi(f, moi[v]))
        if i in bay_k:   # tháo logo mới ở tư thế MÔ HÌNH (chỗ render đè), chồng ở tâm ĐÃ CĂN của kiem_truoc (chỗ render gỡ)
            cb.them(bo_khi(f, *poses[i, :2]), *kt.get("bay_tam", {}).get(i, poses[i, :2]))
        if i in ro:
            cc.them(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), *ro[i])
    loi = []
    if n != kt["so_khung"]:
        loi.append(f"so_khung {n}≠{kt['so_khung']}")
    so = {}
    for v in VUNG_TINH:
        so[v] = {"cu_max": round(max(map(abs, cu[v]), default=1.0), 3), "moi_min": round(min(mo[v], default=0.0), 3)}
        if not cu[v] or so[v]["cu_max"] >= T_TINH_SAU or so[v]["moi_min"] < T_MOI_SAU:
            loi.append(f"{v} {so[v]}")
    for v, c, n_min in (("icon_bay", cb, N_BAY_MIN), ("chu_bay", cc, N_RO_MIN)):
        tr = kt["so"].get(v, {})
        bd = c.bien_do()
        con = round(bd / tr["bien_do"], 3) if bd is not None and tr.get("bien_do") else None
        so[v] = {"chong_truoc": tr.get("chong_truoc"), "con_lai": con, "chong_sau": c.ncc(), "n": c.n}
        if c.n < n_min or tr.get("chong_truoc") is None or tr["chong_truoc"] < T_CHONG_TRUOC or con is None or abs(con) >= T_CON_LAI:
            loi.append(f"{v} {so[v]}")
    return {"dat": not loi, "ly_do": "; ".join(loi)[:300], "so": so}
