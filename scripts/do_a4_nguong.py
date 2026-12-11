"""DEV-ONLY: in số đo kiem_truoc A4 trên các video (A4 thật ⇒ phải đủ 3 vùng; video không phải A4 ⇒ da_thay phải rỗng) — đặt ngưỡng `a4/kiem.py`.

Dùng: python scripts/do_a4_nguong.py [--nhan] V1.mp4 V2.mp4 ...  (--nhan: chạy bộ nhận lấy `best` thật; mặc định dùng best A4 pha 0)
"""
from __future__ import annotations

import argparse
import json
import time

from tiktok_music_downloader.thay_logo import quy_dao
from tiktok_music_downloader.thay_logo.quy_dao.a4.kiem import kiem_truoc

BEST_GIA = {"logo": "icon_A4", "muc": "icon_A4", "quy_dao": "elip_a4", "bien_the": "elip_a4", "quay": "0", "pha": 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nhan", action="store_true")
    ap.add_argument("videos", nargs="+")
    a = ap.parse_args()
    for v in a.videos:
        best = BEST_GIA
        if a.nhan:
            t = time.time()
            cot = quy_dao.danh_gia_bong(v)
            best = json.loads(cot.get("qd_ket_qua") or "null") or BEST_GIA
            print(v, "nhận", cot.get("qd_trang_thai"), cot.get("qd_z"), best, f"{time.time() - t:.0f}s")
        t = time.time()
        kt = kiem_truoc(v, best)
        print(json.dumps({"video": v, "giay": round(time.time() - t, 1), "da_thay": kt["da_thay"], "ly_do": kt["ly_do"], "so": kt["so"],
                          "chu": {k: kt["chu"][k] for k in ("P", "pha", "ti_le", "ti_le_khac", "n_tot")}, "n_ro": len(kt["chu"]["khung_ro"]),
                          "man_ket_tu": kt["man_ket_tu"], "so_khung": kt["so_khung"]},
                         ensure_ascii=False))


if __name__ == "__main__":
    main()
