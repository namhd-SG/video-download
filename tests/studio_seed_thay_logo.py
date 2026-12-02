"""Dữ liệu giả cho test trình duyệt Thay Logo Studio: lô + video theo trạng thái (gốc/ra/track/vết/box) trên DB nhật ký thật."""
from __future__ import annotations

import gzip, json, os, time
from pathlib import Path

from tiktok_music_downloader.thay_logo import hang_doi, khoanh, nhat_ky

NGUOI = "studio@dev.local"
SO_KHUNG, FPS, KHO = 60, 30.0, (64, 96)
_PNG_1PX = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                         "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
BOX = {"x": 20, "y": 60, "w": 30, "h": 10}


# STUDIO_VIDEO_THAT=<mp4>: chỉ khi CHỤP ẢNH soát giao diện — gốc/ra lấy SO_KHUNG khung đầu của video thật (thu về rộng 360)
# để ảnh bìa/khung màn Sửa là hình thật thay vì khung xám. Mặc định (test thường) giữ video xám 64×96, nhanh và tất định.
VIDEO_THAT = os.environ.get("STUDIO_VIDEO_THAT")


def kho_video() -> tuple[int, int]:
    if not VIDEO_THAT:
        return KHO
    import cv2
    c = cv2.VideoCapture(VIDEO_THAT); w, h = c.get(3), c.get(4); c.release()
    return 360, int(round(h * 360 / w / 2)) * 2


def box_mau() -> dict:
    """Box logo giả theo khổ video đang dùng (video thật: góc trên trái ~ chỗ logo app hay nằm)."""
    w, h = kho_video()
    return BOX if not VIDEO_THAT else {"x": w // 18, "y": h // 30, "w": w // 4, "h": h // 18}


def _tao_video(p: Path, sang=20):
    import cv2, numpy as np
    p.parent.mkdir(parents=True, exist_ok=True)
    kho = kho_video()
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), FPS, kho)
    c = cv2.VideoCapture(VIDEO_THAT) if VIDEO_THAT else None
    if c is not None:
        c.set(cv2.CAP_PROP_POS_FRAMES, sang * 3)  # mỗi video seed lấy một đoạn khác nhau của video thật
    for i in range(SO_KHUNG):
        ok, f = c.read() if c is not None else (False, None)
        out.write(cv2.resize(f, kho) if ok else np.full((kho[1], kho[0], 3), (sang + i * 3) % 255, np.uint8))
    out.release()
    if c is not None:
        c.release()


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
    bx, kho = box_mau(), kho_video()
    with gzip.open(tp, "wt") as f:
        json.dump([[{"frame": k, "state": s, **bx} for k, s, _ in e] for _, e in vets], f)
    conn.execute("UPDATE tl_video SET kho=?, fps=?, so_khung=?, duong_dan_track=?, loi_text=? WHERE id=?",
                 (f"{kho[0]}x{kho[1]}", FPS, SO_KHUNG, str(tp), ly_do or None, log_id))
    for k, (ttv, _) in enumerate(vets):
        conn.execute("INSERT INTO tl_vet (video_id, vet, trang_thai, pct_render) VALUES (?, ?, ?, 80)", (log_id, k, ttv))
    for b in range(so_box):
        conn.execute("INSERT INTO tl_box_moi (video_id, khung, x, y, w, h, nguon) VALUES (?,?,?,?,?,?,'agy')",
                     (log_id, b * 10, bx["x"], bx["y"], bx["w"], bx["h"]))
    conn.commit()
    _tao_video(khoanh.duong_video(data, log_id, "goc"), sang=vid * 10)
    if tt == "xong":
        _tao_video(khoanh.duong_video(data, log_id, "ra"), sang=vid * 10 + 15)
    hang_doi.dat(conn, vid, tt, video_log_id=log_id)
    if can_soi:
        conn.execute("UPDATE tl_vet SET net_la_pho_bien=1 WHERE video_id=?", (log_id,))  # can_soi_ky = max(net_la_pho_bien) (routes:234)
        conn.commit()


def _them_lo(data: Path, ten_bo: str, specs: list[dict], *, thu_muc_ra="DRIVEFOLDER01", file_ids: list[str] | None = None):
    """file_ids: drive_file_id có trong thư viện (jobs.db) ⇒ thẻ video hiện tên thật; mặc định id ngoài thư viện."""
    conn = nhat_ky.mo(data / "thay_logo_log.db")
    hang_doi.khoi_tao(conn)
    ids = file_ids or [f"FID{i:02d}" + "a" * 12 for i in range(len(specs))]
    jid = hang_doi.tao_job(conn, NGUOI, [{"kieu": "drive", "file_id": f} for f in ids], ten_bo=ten_bo)
    if thu_muc_ra:
        conn.execute("UPDATE tl_job SET thu_muc_ra_id=? WHERE id=?", (thu_muc_ra, jid))
    vids = [r[0] for r in conn.execute("SELECT id FROM tl_job_video WHERE job_id=? ORDER BY id", (jid,))]
    for vid, sp in zip(vids, specs):
        _seed_video(conn, data, vid, **sp)
    conn.close()
    return jid, vids
