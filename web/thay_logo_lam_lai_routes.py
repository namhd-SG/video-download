"""Route `POST /api/thay-logo/videos/{vid}/lam-lai` — "Làm lại với chỗ đã khoanh" (plan 261202-1120-khoanh-chay-lai §3.3, ĐK-2/ĐK-3).

Route CHỈ ghi lượt (cột `lam_lai_*` của `tl_job_video`); worker pha 2b (`web/thay_logo_lam_lai_worker.py`) mới chạy máy.
Thứ tự (ĐK-3): cờ tắt ⇒ 404 → quyền `video_cua` (404/403) → worker (409) → `ap_vao_bo.khoi_tao` khi cờ áp bật (executescript tự commit
⇒ chạy TRƯỚC `BEGIN IMMEDIATE`, sau cổng quyền) → `BEGIN IMMEDIATE`, đọc lại hàng video, mọi cổng 409, ghi. `finally` rollback nếu
còn giao dịch (ĐK-2).
"""
from __future__ import annotations

import json
import time
from typing import Callable

from fastapi import Depends, FastAPI, HTTPException
from fastapi import Path as PathParam

from tiktok_music_downloader.thay_logo import ap_vao_bo, lam_lai


def _khoa_ap_bo(conn, r) -> bool:
    """Bộ của lượt đang có khoá áp/hoàn tác (kể cả khoá quét khởi động `KHOA_QUET=0`, chỉ mang folder). Gọi CHỈ khi cờ áp bật."""
    try:
        ng = json.loads(r["nguon"])
    except (ValueError, TypeError):
        ng = None
    if isinstance(ng, dict) and ng.get("kieu") == "vao_bo" and ng.get("folder_id"):
        sql, tham = "SELECT 1 FROM tl_ap_bo_khoa WHERE job_id=? OR folder_id=? LIMIT 1", (r["job_id"], ng["folder_id"])
    else:
        sql, tham = "SELECT 1 FROM tl_ap_bo_khoa WHERE job_id=? LIMIT 1", (r["job_id"],)
    return conn.execute(sql, tham).fetchone() is not None


def dang_ky(app: FastAPI, *, mo: Callable, video_cua: Callable, require_user, lay_worker: Callable[[], object | None]) -> None:
    """`mo()` mở nhật ký + hàng đợi; `video_cua(conn, vid, email)` trả hàng video hoặc ném 404/403."""

    @app.post("/api/thay-logo/videos/{vid}/lam-lai", status_code=202)
    def lam_lai_post(vid: int = PathParam(ge=1, le=2**63 - 1), email: str = Depends(require_user)) -> dict:
        if not lam_lai.khoanh_chay_lai_bat():
            raise HTTPException(404, "Not Found")
        conn = mo()
        try:
            video_cua(conn, vid, email)
            w = lay_worker()
            if w is None:
                raise HTTPException(409, "Tính năng thay logo đang tắt trên máy chủ.")
            if getattr(w, "ly_do_khong_nhan", None):
                raise HTTPException(409, "Tính năng thay logo tạm tắt do cấu hình máy chủ — báo quản trị.")
            ap_bat = ap_vao_bo.dang_bat()
            if ap_bat:
                ap_vao_bo.khoi_tao(conn)
            conn.execute("BEGIN IMMEDIATE")
            r = conn.execute("SELECT * FROM tl_job_video WHERE id=?", (vid,)).fetchone()
            if r is None:
                raise HTTPException(404, "không có video này")
            if r["trang_thai"] != "cho_nguoi":
                raise HTTPException(409, "Chỉ làm lại được video máy không chắc.")
            if r["bo_qua_luc"] is not None:
                raise HTTPException(409, "Video đã bỏ qua — hoàn tác bỏ qua trước.")
            if lam_lai.dang_giu(r):  # đang chờ / đang làm ⇒ trả trạng thái, không ghi (bấm lại không tạo lượt mới)
                return {"lam_lai": lam_lai.trang_thai(r)}
            t = conn.execute("SELECT fps FROM tl_video WHERE id=?", (r["video_log_id"],)).fetchone() if r["video_log_id"] else None
            loi = lam_lai.ly_do_chua_du(lam_lai.nhom_theo_logo(lam_lai.doc_ca(conn, r["video_log_id"]), t["fps"] if t else None))
            if loi:
                raise HTTPException(409, loi)
            if ap_bat and _khoa_ap_bo(conn, r):
                raise HTTPException(409, "Bộ của video đang được áp/hoàn tác — đợi xong rồi thử lại.")
            conn.execute("UPDATE tl_job_video SET lam_lai_luc=?, lam_lai_dang_luc=NULL, lam_lai_xong_luc=NULL, lam_lai_ly_do=NULL, "
                         "lam_lai_so_lan_thu=0 WHERE id=?", (time.time(), vid))
            conn.commit()
        finally:
            if conn.in_transaction:
                conn.rollback()
            conn.close()
        return {"lam_lai": {"trang_thai": "cho", "ly_do": None}}
