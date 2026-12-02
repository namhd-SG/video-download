"""Dữ liệu giả cho test trình duyệt Thay Logo Studio: lô + video theo trạng thái (gốc/ra/track/vết/box) trên DB nhật ký thật."""
from __future__ import annotations

import gzip, json, time
from pathlib import Path

from tiktok_music_downloader.thay_logo import hang_doi, khoanh, nhat_ky

NGUOI = "studio@dev.local"
SO_KHUNG, FPS, KHO = 60, 30.0, (64, 96)
_PNG_1PX = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                         "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
BOX = {"x": 20, "y": 60, "w": 30, "h": 10}


def _tao_video(p: Path, sang=20):
    import cv2, numpy as np
    p.parent.mkdir(parents=True, exist_ok=True)
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), FPS, KHO)
    for i in range(SO_KHUNG):
        out.write(np.full((KHO[1], KHO[0], 3), (sang + i * 3) % 255, np.uint8))
    out.release()


def _seed_video(conn, data: Path, vid: int, tt: str, *, so_box=0, ly_do="", can_soi=False, cham=False):
    if tt in ("dang_chay", "loi"):
        hang_doi.dat(conn, vid, tt, loi_text="Lỗi kỹ thuật box watermark" if tt == "loi" else None)
        if cham:
            conn.execute("UPDATE tl_job_video SET cap_nhat_luc=? WHERE id=?", (time.time() - 900, vid))
            conn.commit()
        return
    log_id = nhat_ky.bat_dau_video(conn, nguon_video=f"v{vid}")
    tp = data / f"track-{log_id}.json.gz"
    vets = [("render", [(0, "detected", False), (30, "filled", False), (59, "detected", False)])] if tt == "xong" else []
    with gzip.open(tp, "wt") as f:
        json.dump([[{"frame": k, "state": s, **BOX} for k, s, _ in e] for _, e in vets], f)
    conn.execute("UPDATE tl_video SET kho=?, fps=?, so_khung=?, duong_dan_track=?, loi_text=? WHERE id=?",
                 (f"{KHO[0]}x{KHO[1]}", FPS, SO_KHUNG, str(tp), ly_do or None, log_id))
    for k, (ttv, _) in enumerate(vets):
        conn.execute("INSERT INTO tl_vet (video_id, vet, trang_thai, pct_render) VALUES (?, ?, ?, 80)", (log_id, k, ttv))
    for b in range(so_box):
        conn.execute("INSERT INTO tl_box_moi (video_id, khung, x, y, w, h, nguon) VALUES (?,?,?,?,?,?,'agy')",
                     (log_id, b * 10, BOX["x"], BOX["y"], BOX["w"], BOX["h"]))
    conn.commit()
    _tao_video(khoanh.duong_video(data, log_id, "goc"), sang=vid * 10)
    if tt == "xong":
        _tao_video(khoanh.duong_video(data, log_id, "ra"), sang=vid * 10 + 15)
    hang_doi.dat(conn, vid, tt, video_log_id=log_id)
    if can_soi:
        conn.execute("UPDATE tl_vet SET net_la_pho_bien=1 WHERE video_id=?", (log_id,))  # can_soi_ky = max(net_la_pho_bien) (routes:234)
        conn.commit()


def _them_lo(data: Path, ten_bo: str, specs: list[dict], *, thu_muc_ra="DRIVEFOLDER01"):
    conn = nhat_ky.mo(data / "thay_logo_log.db")
    hang_doi.khoi_tao(conn)
    jid = hang_doi.tao_job(conn, NGUOI, [{"kieu": "drive", "file_id": f"FID{i:02d}" + "a" * 12} for i in range(len(specs))], ten_bo=ten_bo)
    if thu_muc_ra:
        conn.execute("UPDATE tl_job SET thu_muc_ra_id=? WHERE id=?", (thu_muc_ra, jid))
    vids = [r[0] for r in conn.execute("SELECT id FROM tl_job_video WHERE job_id=? ORDER BY id", (jid,))]
    for vid, sp in zip(vids, specs):
        _seed_video(conn, data, vid, **sp)
    conn.close()
    return jid, vids
