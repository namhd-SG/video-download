"""Hàng đợi job thay logo — bảng RIÊNG trong `thay_logo_log.db` (ĐP-1508: không đụng `jobs.db` của 2 lane tải).

Mỗi video một dòng `tl_job_video`, máy trạng thái:
  cho → (tải nguồn + đặt việc agy) → cho_agy → (agy nộp) → dang_chay → xong | cho_nguoi | loi
Boot: `dang_chay` ⇒ về `cho_agy` (+1 lần thử; hết lượt ⇒ `loi`) — tiến trình con chết theo tiến trình chủ, việc dở làm lại từ đầu.
"""
from __future__ import annotations

import json
import sqlite3
import time

SO_LAN_THU_TOI_DA = 3
TRANG_THAI = frozenset({'cho', 'cho_agy', 'dang_chay', 'xong', 'cho_nguoi', 'loi'})

SCHEMA = """
CREATE TABLE IF NOT EXISTS tl_job (
  id INTEGER PRIMARY KEY, nguoi_tao TEXT NOT NULL, tao_luc REAL NOT NULL, ghi_chu TEXT, ten_bo TEXT, thu_muc_ra_id TEXT);
CREATE TABLE IF NOT EXISTS tl_job_video (
  id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES tl_job(id), nguon TEXT NOT NULL,
  trang_thai TEXT NOT NULL DEFAULT 'cho'
    CHECK (trang_thai IN ('cho', 'cho_agy', 'dang_chay', 'xong', 'cho_nguoi', 'loi')),
  so_lan_thu INTEGER NOT NULL DEFAULT 0, cho_agy_tu REAL, cap_nhat_luc REAL NOT NULL, video_log_id INTEGER,
  duong_dan_goc TEXT, thong_so TEXT, drive_file_id_ra TEXT, loi_text TEXT);
CREATE INDEX IF NOT EXISTS ix_tl_job_video_tt ON tl_job_video(trang_thai, id);
CREATE INDEX IF NOT EXISTS ix_tl_job_nguoi_tao ON tl_job(nguoi_tao);
"""


# Cột thêm SAU khi bảng đã có trên máy chạy thật: `CREATE TABLE IF NOT EXISTS` không thêm cột vào bảng cũ ⇒ ALTER có kiểm.
_COT_THEM_SAU = (("ten_bo", "TEXT"), ("thu_muc_ra_id", "TEXT"), ("dich_khac", "TEXT"))
# Người bấm "Bỏ qua video này (giữ bản gốc)" cho ca máy không chắc: `trang_thai` GIỮ `cho_nguoi` (sự thật của máy), hai cột này là
# lớp quyết định của người — như `tl_danh_gia` là lớp người trên `xong`. Không dựng lại bảng (CHECK của trang_thai giữ nguyên).
# `lam_lai_*`: lượt "máy làm lại với chỗ đã khoanh" (plan khoanh-chay-lai §3.3) — chỉ đọc khi cờ `THAY_LOGO_KHOANH_CHAY_LAI` bật.
_COT_THEM_SAU_VIDEO = (("bo_qua_luc", "REAL"), ("bo_qua_boi", "TEXT"),
                       ("lam_lai_luc", "REAL"), ("lam_lai_dang_luc", "REAL"), ("lam_lai_xong_luc", "REAL"), ("lam_lai_ly_do", "TEXT"),
                       ("lam_lai_so_lan_thu", "INTEGER NOT NULL DEFAULT 0"),
                       # vá 3 Hỏng ⇒ làm lại (hong_lam_lai.py): số lần Hỏng, trạng thái hoàn tác bản lỗi trong bộ, nhánh, lý do
                       ("hong_lan", "INTEGER NOT NULL DEFAULT 0"), ("hong_hoan_tac", "TEXT"), ("hong_nhanh", "TEXT"), ("hong_ly_do", "TEXT"))
DICH_KHAC = ("drive", "tao_bo")  # nơi nhận của lượt KHÔNG phải "Đã vào bộ": thư mục Drive máy cấp | tạo bộ tự tìm (1 cú bấm hand-off)


def khoi_tao(conn) -> None:
    conn.executescript(SCHEMA)
    for bang, cac_cot in (("tl_job", _COT_THEM_SAU), ("tl_job_video", _COT_THEM_SAU_VIDEO)):
        co = {r[1] for r in conn.execute(f"PRAGMA table_info({bang})")}
        for cot, kieu in cac_cot:
            if cot not in co:
                try:
                    conn.execute(f"ALTER TABLE {bang} ADD COLUMN {cot} {kieu}")
                except sqlite3.OperationalError as e:  # tiến trình khác (web/worker) vừa thêm giữa lúc kiểm và ALTER
                    if "duplicate column" not in str(e).lower():
                        raise
    conn.commit()


def ten_bo_hien_thi(job_id: int, ten_bo: str | None) -> str:
    """Job cũ (trước khi có tên bộ) không có tên ⇒ `Lượt #<id>`."""
    return ten_bo if ten_bo else f"Lượt #{job_id}"


def tao_job(conn, nguoi_tao: str, nguon: list[dict], ghi_chu: str = "", ten_bo: str | None = None,
            dich_khac: str | None = None, commit: bool = True) -> int:
    """`nguon`: mỗi phần tử một video, vd {"kieu": "drive", "file_id": "..."} — lưu nguyên dạng JSON.
    `commit=False`: người gọi tạo NHIỀU lượt trong cùng một giao dịch (giỏ trộn tách hai lượt) rồi tự commit một lần."""
    if not nguon:
        raise ValueError("job cần ít nhất 1 video")
    if dich_khac is not None and dich_khac not in DICH_KHAC:
        raise ValueError(f"dich_khac phải thuộc {DICH_KHAC}")
    now = time.time()
    cur = conn.execute("INSERT INTO tl_job (nguoi_tao, tao_luc, ghi_chu, ten_bo, dich_khac) VALUES (?,?,?,?,?)",
                       (nguoi_tao, now, ghi_chu[:500], ten_bo, dich_khac))
    conn.executemany("INSERT INTO tl_job_video (job_id, nguon, cap_nhat_luc) VALUES (?,?,?)",
                     [(cur.lastrowid, json.dumps(n, sort_keys=True), now) for n in nguon])
    if commit:
        conn.commit()
    return cur.lastrowid


def bo_qua(conn, vid: int, email: str, luc: float | None = None) -> None:
    """Đánh dấu ca máy không chắc là "bỏ qua, giữ bản gốc". KHÔNG qua `dat()`: không đụng `cap_nhat_luc` (mốc tự trả về bộ đọc nó —
    tu_ap_vao_bo `_SQL_UNG_VIEN`), không đổi `trang_thai`. COALESCE ⇒ bấm lần hai / hai request song song giữ người + giờ ĐẦU."""
    conn.execute("UPDATE tl_job_video SET bo_qua_luc = COALESCE(bo_qua_luc, ?), bo_qua_boi = COALESCE(bo_qua_boi, ?) "
                 "WHERE id = ? AND trang_thai = 'cho_nguoi'", (time.time() if luc is None else luc, email, vid))
    conn.commit()


def hoan_tac_bo_qua(conn, vid: int) -> None:
    """Lối lùi cho bấm nhầm: ca trở lại "Máy không chắc". Cũng không đụng `cap_nhat_luc`."""
    conn.execute("UPDATE tl_job_video SET bo_qua_luc = NULL, bo_qua_boi = NULL WHERE id = ? AND trang_thai = 'cho_nguoi'", (vid,))
    conn.commit()


def dat(conn, vid: int, trang_thai: str, **truong) -> None:
    cot = {"trang_thai": trang_thai, "cap_nhat_luc": time.time(), **truong}
    conn.execute(f"UPDATE tl_job_video SET {','.join(f'{k}=?' for k in cot)} WHERE id=?", [*cot.values(), vid])
    conn.commit()


def lay_mot(conn, trang_thai: str):
    return conn.execute("SELECT * FROM tl_job_video WHERE trang_thai=? ORDER BY id LIMIT 1", (trang_thai,)).fetchone()


def danh_sach(conn, trang_thai: str) -> list:
    return conn.execute("SELECT * FROM tl_job_video WHERE trang_thai=? ORDER BY id", (trang_thai,)).fetchall()


def quet_khoi_dong(conn) -> dict:
    """Gọi MỘT lần lúc boot, trước khi worker nhặt việc."""
    lam_lai = het_luot = 0
    for r in danh_sach(conn, "dang_chay"):
        if r["so_lan_thu"] + 1 >= SO_LAN_THU_TOI_DA:
            dat(conn, r["id"], "loi", so_lan_thu=r["so_lan_thu"] + 1, loi_text="dừng giữa chừng quá số lần thử (khởi động lại)")
            het_luot += 1
        else:
            dat(conn, r["id"], "cho_agy", so_lan_thu=r["so_lan_thu"] + 1)
            lam_lai += 1
    return {"lam_lai": lam_lai, "het_luot": het_luot}


def quet_khoi_dong_lam_lai(conn) -> dict:
    """Boot (CHỈ khi cờ khoanh-chạy-lại bật): lượt làm lại đang dở (`lam_lai_dang_luc` có, chưa xong) ⇒ +1 `lam_lai_so_lan_thu`; chạm
    SO_LAN_THU_TOI_DA ⇒ kết thúc trượt `qua_so_lan_thu`, còn lại về chờ. Không đụng `so_lan_thu`/`trang_thai`/`cap_nhat_luc` của pha 1/2."""
    now, cho_lai, het_luot = time.time(), 0, 0
    for r in conn.execute("SELECT id, lam_lai_so_lan_thu FROM tl_job_video WHERE lam_lai_dang_luc IS NOT NULL "
                          "AND lam_lai_xong_luc IS NULL").fetchall():
        n = r["lam_lai_so_lan_thu"] + 1
        if n >= SO_LAN_THU_TOI_DA:
            conn.execute("UPDATE tl_job_video SET lam_lai_so_lan_thu=?, lam_lai_dang_luc=NULL, lam_lai_xong_luc=?, "
                         "lam_lai_ly_do='qua_so_lan_thu' WHERE id=?", (n, now, r["id"]))
            het_luot += 1
        else:
            conn.execute("UPDATE tl_job_video SET lam_lai_so_lan_thu=?, lam_lai_dang_luc=NULL WHERE id=?", (n, r["id"]))
            cho_lai += 1
    conn.commit()
    return {"cho_lai": cho_lai, "het_luot": het_luot}


def tuoi_cho_agy_cu_nhat(conn, bay_gio: float | None = None) -> float | None:
    r = conn.execute("SELECT min(cho_agy_tu) FROM tl_job_video WHERE trang_thai='cho_agy'").fetchone()[0]
    return None if r is None else round((bay_gio or time.time()) - r, 1)


def dem_dang_cho_cua(conn, nguoi_tao: str) -> int:
    """Số video chưa xong (`cho`/`cho_agy`/`dang_chay`) của một người — trần lượt chờ mỗi người."""
    return conn.execute("SELECT count(*) FROM tl_job_video v JOIN tl_job j ON j.id = v.job_id "
                        "WHERE j.nguoi_tao = ? AND v.trang_thai IN ('cho', 'cho_agy', 'dang_chay')", (nguoi_tao,)).fetchone()[0]
