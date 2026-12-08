#!/usr/bin/env python3
"""DEV-ONLY (không chạy trên prod): dựng `thay_logo/tai_nguyen/quy_dao/render/` từ kho nguồn ngoài repo. Tái tạo được: chạy lại ⇒ cùng `a`/`aC`.

  python scripts/dong_goi_quy_dao_render.py [--kho /Volumes/DevSSD/offload/thay-logo-ref-261130] [--ra <thư mục render>]

Ra: bd_<mục>.npz cho 7 mục khai bằng code (NGUON dưới: ho1, icon_A3, icon_A67, icon_A67_B3, icon_xanh_la, icon_lynix, icon_p_tim; KHÔNG A4, KHÔNG learna)
+ MỌI mục manifest `tai_nguyen/quy_dao/muc/<mục>.json` có `co_render: true` (tự nhận, nguồn lấy từ `nguon_render` của manifest; thiếu ⇒ dừng) khoá a, aC (float32 [S,S,3], savez_compressed — không
uint8/float16 vì aC/max(a,1e-3) khuếch đại sai số lượng tử ở mép a≈0,05–0,2) + muc, logo, nguon, sha; LOGO_vuong.png; k_ho1.json; MANIFEST.json.
`aC` PHẢI lấy từ npz nguồn (có màu, có giá trị âm nhỏ); L0 của thư viện R1 không đủ thay.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
RA_MAC_DINH = REPO / "src/tiktok_music_downloader/thay_logo/tai_nguyen/quy_dao/render"
LIB_R1 = REPO / "src/tiktok_music_downloader/thay_logo/tai_nguyen/quy_dao"
NGUON = {  # mục -> npz nguồn (tương đối kho)
    "ho1": "ho1/logo_ho1.npz",
    "icon_A3": "go-xoay/logo_A3.npz",
    "icon_A67": "go-xoay/logo_A67.npz",
    "icon_A67_B3": "test-B/b3b7/logo_B3_v4.npz",
    # icon vuông xanh lá (74/90/91, 07/12): uoc_logo.py trong icon-xanh-la-261207/do (hồi quy J = aC + (1−a)·I theo đường bay mô hình)
    "icon_xanh_la": "icon-xanh-la-261207/do/logo_xl_tat.npz",
    # icon Lynix đỏ (61/100/81, 07/12): lynix-do-261207/do/uoc_logo_lynix.py (CANH=84) theo đường dội tường
    "icon_lynix": "lynix-do-261207/do/logo_lynix.npz",
    # chữ P tím (82/83, 08/12): p-tim-261208/do/uoc_logo_p.py (CANH=96, DY=14) theo bảng đường bay thô bang_p.npy
    "icon_p_tim": "p-tim-261208/do/logo_p_tim.npz",
}
MUC_MANIFEST = LIB_R1 / "muc"


def nguon_tu_manifest() -> dict[str, str]:
    """Mục khai bằng dữ liệu cần bản đồ render (manifest co_render=true) -> npz nguồn (`nguon_render`)."""
    out: dict[str, str] = {}
    for p in sorted(MUC_MANIFEST.glob("*.json"), key=lambda p: (json.loads(p.read_text(encoding="utf-8")).get("thu_tu", 1000), p.stem)):
        d = json.loads(p.read_text(encoding="utf-8"))
        if d.get("co_render"):
            if not d.get("nguon_render"):
                raise SystemExit(f"{p.name}: co_render=true nhưng thiếu nguon_render (npz nguồn tương đối kho)")
            out[d["muc"]] = d["nguon_render"]
    return out

SAO_CHEP = {"LOGO_vuong.png": "logo-moi/LOGO_vuong.png", "k_ho1.json": "ho1/k_ho1.json"}


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kho", default="/Volumes/DevSSD/offload/thay-logo-ref-261130")
    ap.add_argument("--ra", default=str(RA_MAC_DINH))
    kho, ra = Path(ap.parse_args().kho), Path(ap.parse_args().ra)
    ra.mkdir(parents=True, exist_ok=True)
    mf: dict = {"ghi_chu": "dựng bởi scripts/dong_goi_quy_dao_render.py; sha256 = băm tệp; noi_dung_sha = băm a+aC (ổn định dù zip đổi dấu thời gian)", "tep": {}}
    for muc, rel in {**NGUON, **nguon_tu_manifest()}.items():
        src = kho / rel
        z = np.load(src, allow_pickle=False)
        a, aC = np.ascontiguousarray(z["a"], np.float32), np.ascontiguousarray(z["aC"], np.float32)
        if a.ndim != 3 or a.shape != aC.shape or a.shape[2] != 3 or a.shape[0] != a.shape[1]:
            raise SystemExit(f"{src}: khuôn a/aC lạ {a.shape} {aC.shape}")
        r1 = np.load(LIB_R1 / f"logo_{muc}.npz", allow_pickle=False)  # a của R1 = TB 3 kênh a nguồn (đã đo khớp 0.0000)
        if float(np.abs(r1["a"] - a.mean(2)).max()) > 1e-6:
            raise SystemExit(f"{muc}: a nguồn lệch logo_{muc}.npz của R1")
        ten = f"bd_{muc}.npz"
        np.savez_compressed(ra / ten, a=a, aC=aC, muc=np.array(muc), logo=r1["logo"], nguon=np.array(rel), sha=np.array(sha256(src.read_bytes())))
        mf["tep"][ten] = {"nguon": rel, "nguon_sha256": sha256(src.read_bytes()), "noi_dung_sha": sha256(a.tobytes() + aC.tobytes()), "shape": list(a.shape)}
    for ten, rel in SAO_CHEP.items():
        b = (kho / rel).read_bytes()
        (ra / ten).write_bytes(b)
        mf["tep"][ten] = {"nguon": rel, "nguon_sha256": sha256(b)}
    for ten, m in mf["tep"].items():
        m["sha256"] = sha256((ra / ten).read_bytes())
    (ra / "MANIFEST.json").write_text(json.dumps(mf, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for ten, m in sorted(mf["tep"].items()):
        print(f"{ten:22s} {(ra / ten).stat().st_size:8d} B  {m['sha256'][:12]}")


if __name__ == "__main__":
    main()
