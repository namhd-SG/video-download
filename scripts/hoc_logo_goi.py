"""Gói kho logo cho scripts/hoc_logo.py: <ra>/goi/ có ĐÚNG bố cục thay_logo/tai_nguyen/quy_dao ⇒ chép đè 1 lần là có mục mới (kho dạng dữ liệu).

  goi/<muc>_pose.json            bảng tư thế (chép từ <ra>)
  goi/logo_<muc>.npz             thư viện nhận (L0, L1, a, logo) — cùng công thức dong_logo_r1 / thu_vien_logo.tu_alpha
  goi/muc/<muc>.json             manifest (schema: thay_logo/quy_dao/kho_muc.py), tham số mặc định theo mục làm tay cùng loại
  goi/render/bd_<muc>.npz        bản đồ render a/aC (chỉ mục "mo")

Sau khi chép: dev chạy scripts/dong_goi_quy_dao_render.py để dựng lại render/MANIFEST.json (băm sha; test go_va_de kiểm).
Mặc định tham số (đo từ mục làm tay 08/12): "mo" như icon_khien_107/icon_mat_54 — canh_moi ≈ 1,4·cạnh logo, canh_mep = cạnh + 12;
logo ĐỤC (a TB ≥ DUC_KIN) như icon_75 ⇒ "kin" (phủ kín, không gỡ) canh_moi ≈ 1,53·cạnh, duc 1.
bat_cho_phep chỉ bật khi goi_y == "dat"; chan_luon luôn bật (cổng nội dung không đạt ⇒ chặn).
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import numpy as np

KHO_MAC_DINH = Path("/Volumes/DevSSD/offload/thay-logo-ref-261130")   # kho nguồn của dong_goi_quy_dao_render (nguon_render tương đối nó)
DUC_KIN = 0.9


def _lum(b):
    return 0.114 * b[..., 0] + 0.587 * b[..., 1] + 0.299 * b[..., 2]


def thu_vien_r1(a, aC, muc):
    """(L0, L1, a2, logo) như dong_logo_r1: a2 = TB 3 kênh a; L0 = độ sáng aC; L1 = L0 + (1 − a2)·255."""
    a2 = a.mean(2).astype(np.float32)
    L0 = _lum(aC).astype(np.float32)
    return dict(L0=L0, L1=(L0 + (1 - a2) * 255.0).astype(np.float32), a=a2, logo=np.array(muc))


def manifest(muc, bc, nguon_render):
    """Manifest mặc định từ báo cáo hoc_logo (bc có logo_rong_cao, a_p50_p90_max, fps, hoc_logo{goi_y, ty_chac, ty_nghi})."""
    hl = bc["hoc_logo"]
    canh = max(bc["logo_rong_cao"] or [64])
    a_tb = (bc["a_p50_p90_max"] or [0.0])[0]
    kin = a_tb >= DUC_KIN
    ghi = (f"TỰ HỌC bằng scripts/hoc_logo.py từ {bc['so_video']} video, {bc['so_khung']} khung: goi_y={hl['goi_y']}, % chắc {hl['ty_chac']}, "
           f"tỉ lệ nghi {hl['ty_nghi']}, logo ~{canh} px, a p50 {a_tb}. Tham số mặc định theo mục làm tay cùng loại — soi render trước khi bật.")
    ch = {"loai": "kin" if kin else "mo", "canh_moi": int(min(128, round(canh * (1.53 if kin else 1.4) / 2) * 2)), "duc": 1.0 if kin else 0.3,
          "goc_bu": 0.0, "sm": 0.0, "cho_phep_bat": True, "can_du_logo": ["logo"]}
    if kin:
        ch.update(phu_kin=True, can=None)
    else:
        ch["can"] = {"mat_na": "vuong", "R": 4, "canh_mep": int(min(100, canh + 12)), "dg": 0.0, "diem_min": 0.3, "dich_max": 5.0}
    m = {"muc": muc, "ghi_chu": ghi, "thu_tu": 1000, "pose": f"{muc}_pose.json", "fps_goc": float(bc["fps"][0]),
         "duoi_khong_ro": True, "duoi_ket_giay": 0, "bat_cho_phep": hl["goi_y"] == "dat", "chan_luon": True,
         "co_render": not kin, "cau_hinh": ch}
    if not kin:
        m["nguon_render"] = nguon_render
    return m


def ghi_goi(muc, ra, bc, kho=KHO_MAC_DINH):
    """Ghi <ra>/goi/ từ đầu ra dung_va_ghi (<ra>/<muc>_pose.json, <ra>/logo_<muc>.npz a/aC/vung). Trả đường thư mục gói."""
    ra = Path(ra).resolve()
    goi = ra / "goi"
    (goi / "muc").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ra / f"{muc}_pose.json", goi / f"{muc}_pose.json")
    src = ra / f"logo_{muc}.npz"
    z = np.load(src)
    a, aC = np.ascontiguousarray(z["a"], np.float32), np.ascontiguousarray(z["aC"], np.float32)
    np.savez(goi / f"logo_{muc}.npz", **thu_vien_r1(a, aC, muc))
    try:
        nguon = str(src.relative_to(kho))
    except ValueError:
        nguon = str(src)   # ngoài kho: đường tuyệt đối (kho / tuyệt đối = tuyệt đối trong dong_goi_quy_dao_render)
    m = manifest(muc, bc, nguon)
    if m["co_render"]:
        (goi / "render").mkdir(exist_ok=True)
        np.savez_compressed(goi / "render" / f"bd_{muc}.npz", a=a, aC=aC, muc=np.array(muc), logo=np.array(muc), nguon=np.array(nguon),
                            sha=np.array(hashlib.sha256(src.read_bytes()).hexdigest()))
    (goi / "muc" / f"{muc}.json").write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return goi
