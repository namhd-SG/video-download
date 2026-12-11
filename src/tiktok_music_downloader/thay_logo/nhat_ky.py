"""Nhật ký quyết định từng video + đánh giá của member — dữ liệu để tune các vòng sau (USER 08/10 23:50, ĐP-1493/1494).

SQLite RIÊNG (không chung `jobs.db` ⇒ không đụng migration của Video Desk), mặc định `web/data/thay_logo_log.db` trên mini
(`deploy-to-mini.sh` loại `web/data` khỏi rsync ⇒ bền qua deploy). File nặng (track từng khung, ảnh soi) nằm cạnh DB, có trần
dung lượng; HÀNG DB không bao giờ xoá (nhỏ, là chuỗi thời gian để so phiên bản thuật toán).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import sqlite3
import time
from pathlib import Path

TRAN_FILE_BYTE = 1_000_000_000
NGAY_GIU_FILE, NGAY_GIU_FILE_HONG = 60, 180
LOAI_LOI = ("sot_watermark", "sai_cho", "che_phu_de", "pha_noi_dung", "khac")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tl_video (
  id INTEGER PRIMARY KEY, job_id INTEGER, nguon_video TEXT NOT NULL, sha256_goc TEXT, kho TEXT, fps REAL, so_khung INTEGER,
  giay_video REAL, phien_ban TEXT NOT NULL, bat_dau REAL NOT NULL, ket_thuc REAL, giay_xu_ly REAL, rss_dinh_mb REAL,
  token_agy INTEGER, man_ket_agy INTEGER, cat_giay REAL NOT NULL DEFAULT 0, trang_thai TEXT, loi_text TEXT,
  duong_dan_track TEXT, duong_dan_sheet TEXT, drive_file_id_ra TEXT,
  duong_dan_truoc TEXT, duong_dan_sau TEXT, box_logo TEXT);
CREATE TABLE IF NOT EXISTS tl_box_moi (
  video_id INTEGER NOT NULL REFERENCES tl_video(id), khung INTEGER, x INTEGER, y INTEGER, w INTEGER, h INTEGER,
  nguon TEXT NOT NULL CHECK (nguon IN ('agy', 'tay')), nhan_agy TEXT, cum INTEGER);
CREATE TABLE IF NOT EXISTS tl_vet (
  video_id INTEGER NOT NULL REFERENCES tl_video(id), vet INTEGER, trang_thai TEXT, box_cum INTEGER, ncc_moi REAL,
  tuong_phan_mau REAL, tu_hoc_tu_choi INTEGER, khop INTEGER, lech INTEGER, track_vang INTEGER, so_khung INTEGER,
  so_chac INTEGER, so_render INTEGER, so_predicted INTEGER, so_hidden INTEGER, chan_phu_de INTEGER, chan_tuong_phan INTEGER,
  chan_vanh INTEGER, chan_net_la INTEGER, net_la_pho_bien INTEGER, pct_render REAL, diem_c_p50 REAL, diem_c_p90 REAL, khung_loc_phu_de INTEGER);
CREATE TABLE IF NOT EXISTS tl_danh_gia (
  video_id INTEGER NOT NULL REFERENCES tl_video(id), member TEXT NOT NULL, ket_qua TEXT NOT NULL CHECK (ket_qua IN ('dat', 'hong')),
  loai_loi TEXT, ghi_chu TEXT, luc REAL NOT NULL);
-- Ca khoanh chỗ lộ (khoanh.py): mỗi lần người khoanh = một ca kiểm tra cho vòng tự học. video_log_id = tl_video.id;
-- job_video_id = tl_job_video.id (khoá route dùng). x,y,w,h px khung gốc; box_may JSON box máy đang đè ở khung đó.
CREATE TABLE IF NOT EXISTS tl_ca_khoanh (
  id INTEGER PRIMARY KEY, video_log_id INTEGER NOT NULL REFERENCES tl_video(id), job_video_id INTEGER NOT NULL,
  member TEXT NOT NULL, khung INTEGER NOT NULL, x INTEGER, y INTEGER, w INTEGER, h INTEGER,
  mau_loi TEXT NOT NULL CHECK (mau_loi IN ('may_khong_thay', 'che_nham', 'lo_mep', 'de_lech_cho', 'lo_do_cong_chan', 'lo_mat_dau')),
  chan_cu TEXT, box_may TEXT, phien_ban TEXT NOT NULL, luc REAL NOT NULL,
  trang_thai TEXT NOT NULL DEFAULT 'cho' CHECK (trang_thai IN ('cho', 'da_sua', 'huy')));
CREATE INDEX IF NOT EXISTS ix_tl_ca_khoanh_video ON tl_ca_khoanh(video_log_id);
CREATE INDEX IF NOT EXISTS ix_tl_video_bat_dau ON tl_video(bat_dau);
CREATE INDEX IF NOT EXISTS ix_tl_danh_gia_video ON tl_danh_gia(video_id);
CREATE INDEX IF NOT EXISTS ix_tl_vet_video ON tl_vet(video_id);
CREATE INDEX IF NOT EXISTS ix_tl_box_moi_video ON tl_box_moi(video_id);
"""


# Cột thêm SAU khi bảng đã có trên máy chạy thật: `CREATE TABLE IF NOT EXISTS` không thêm cột vào bảng cũ ⇒ ALTER có kiểm.
# `box_logo`: JSON {"x","y","w","h"} theo tỉ lệ 0–1 của khung ảnh `truoc.jpg`/`sau.jpg`.
# `qd_*`: nhánh quỹ đạo v7 ở chế độ `bong` (chỉ ghi nhận, không đổi đầu ra). `qd_trang_thai` ∈ quy_dao.TRANG_THAI.
# `ch_*`: nhánh chữ mờ bay (`bong` chỉ ghi nhận; `bat` thêm cột quyết định/giây/số đo). `ch_trang_thai` ∈ chu_mo.TRANG_THAI; `ch_diem` = S2 (p90 biên khung).
_COT_VIDEO_THEM_SAU = (("duong_dan_truoc", "TEXT"), ("duong_dan_sau", "TEXT"), ("box_logo", "TEXT"),
                       ("qd_trang_thai", "TEXT"), ("qd_ket_qua", "TEXT"), ("qd_z", "REAL"), ("qd_max", "REAL"),
                       ("qd_z_thu2", "REAL"), ("qd_box_ngoai_qd", "REAL"), ("qd_giay", "REAL"), ("qd_n_mau", "INTEGER"),
                       ("qd_seed", "INTEGER"),
                       # `bat` (R2): chế độ cờ, quyết định render_qd|v2|cho_nguoi + lý do, A sau gỡ, giây render, JSON vùng logo đã thay
                       ("qd_che_do", "TEXT"), ("qd_quyet_dinh", "TEXT"), ("qd_ly_do", "TEXT"), ("qd_a_sau_go", "REAL"),
                       ("qd_giay_render", "REAL"), ("qd_logo_da_thay", "TEXT"),
                       # R3 (P3) ảnh thử ở `bong`: JSON [[truoc, sau], …], ms/khung thay_khung, ƯỚC giây render (chưa gồm mã hoá), lý do
                       ("qd_anh_thu_duong_dan", "TEXT"), ("qd_anh_thu_ms_khung", "REAL"), ("qd_anh_thu_uoc_giay_render", "REAL"),
                       ("qd_anh_thu_ly_do", "TEXT"),
                       # cổng kiểm nội dung sau `khop`: JSON số đo {r_loi, r_mau, k_hat, rho_du, n_khung, dat, …} (quy_dao.kiem_noi_dung)
                       ("qd_noi_dung", "TEXT"),
                       ("ch_trang_thai", "TEXT"), ("ch_muc", "TEXT"), ("ch_diem", "REAL"), ("ch_diem_p75", "REAL"),
                       ("ch_ty_le_bien", "REAL"), ("ch_box_ngoai", "REAL"), ("ch_n_mau", "INTEGER"), ("ch_seed", "INTEGER"),
                       ("ch_giay", "REAL"),
                       # `bat` (PR-2): render_chu|v2 + lý do rơi, giây dò vết (dò+lấp+khoá cỡ) / render (ước k+render), số đoạn khoá cỡ, JSON số đo
                       ("ch_quyet_dinh", "TEXT"), ("ch_ly_do", "TEXT"), ("ch_giay_dinh_vi", "REAL"), ("ch_giay_render", "REAL"),
                       ("ch_so_khoang", "INTEGER"), ("ch_logo_da_thay", "TEXT"))
# `logo_so`: số logo người chọn khi khoanh (nút "Logo khác" ⇒ +1) — pha làm lại gom box theo số này (plan khoanh-chay-lai §2).
_COT_CA_THEM_SAU = (("logo_so", "INTEGER NOT NULL DEFAULT 0"),)
# `job_video_id` của lượt chấm (vá 3): đếm Hỏng theo VIDEO của lượt, không theo kết quả máy (video_log_id đổi sau mỗi lần làm lại).
_COT_DANH_GIA_THEM_SAU = (("job_video_id", "INTEGER"),)


def _them_cot_con_thieu(conn) -> None:
    for bang, cac_cot in (("tl_video", _COT_VIDEO_THEM_SAU), ("tl_ca_khoanh", _COT_CA_THEM_SAU), ("tl_danh_gia", _COT_DANH_GIA_THEM_SAU)):
        co = {r[1] for r in conn.execute(f"PRAGMA table_info({bang})")}
        for cot, kieu in cac_cot:
            if cot not in co:
                try:
                    conn.execute(f"ALTER TABLE {bang} ADD COLUMN {cot} {kieu}")
                except sqlite3.OperationalError as e:  # tiến trình khác (web/worker/tiến trình con) vừa thêm giữa lúc kiểm và ALTER
                    if "duplicate column" not in str(e).lower():
                        raise
    conn.commit()


def sql_ca_qua_luot(conn, cot_video: str) -> str:
    """Vế `OR` giữ file (plan khoanh-chay-lai §3.6): kết quả `cot_video` là bản máy làm lại của một lượt có ca khoanh — ca nằm ở kết quả
    CŨ (`video_log_id` cũ) nhưng cùng `job_video_id`. Rỗng khi DB chưa có bảng hàng đợi `tl_job_video` (nhật ký dùng riêng)."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tl_job_video'").fetchone() is None:
        return ""
    return (f" OR EXISTS (SELECT 1 FROM tl_job_video j JOIN tl_ca_khoanh c2 ON c2.job_video_id = j.id "
            f"WHERE j.video_log_id = {cot_video})")


def mo(duong_dan: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(duong_dan), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(_SCHEMA)
    _them_cot_con_thieu(conn)
    return conn


def phien_ban_thuat_toan() -> str:
    """Băm nội dung mọi file .py của lõi (kể cả gói con, vd `quy_dao/`, `chu_mo/`) + tài nguyên quỹ đạo + bản đồ render (`render/`, gồm logo mới .png) + chữ mờ ⇒ đổi một hằng số hay một byte
    bảng/mẫu logo là đổi phiên bản, không cần git trên máy chạy."""
    h = hashlib.sha256()
    goc = Path(__file__).resolve().parent
    tep = sorted(goc.rglob("*.py")) + sorted(p for thu in ("quy_dao", "quy_dao/render", "quy_dao/a4", "chu") for p in (goc / "tai_nguyen" / thu).glob("*")
                                             if p.suffix in (".json", ".npz", ".png"))  # bỏ .DS_Store…; render/ = bd_*.npz, LOGO_vuong.png, k_ho1.json, MANIFEST
    for p in tep:
        h.update(p.relative_to(goc).as_posix().encode() + b"\0" + p.read_bytes())
    return h.hexdigest()[:12]


def sha256_file(duong_dan: str | Path) -> str:
    h = hashlib.sha256()
    with open(duong_dan, "rb") as f:
        for khoi in iter(lambda: f.read(1 << 20), b""):
            h.update(khoi)
    return h.hexdigest()


def bat_dau_video(conn, *, nguon_video: str, job_id: int | None = None, **truong) -> int:
    cot = {"nguon_video": nguon_video, "job_id": job_id, "phien_ban": phien_ban_thuat_toan(), "bat_dau": time.time(), **truong}
    cur = conn.execute(f"INSERT INTO tl_video ({','.join(cot)}) VALUES ({','.join('?' * len(cot))})", list(cot.values()))
    conn.commit()
    return cur.lastrowid


def cap_nhat_video(conn, video_id: int, **truong) -> None:
    if truong:
        conn.execute(f"UPDATE tl_video SET {','.join(f'{k}=?' for k in truong)} WHERE id=?", [*truong.values(), video_id])
        conn.commit()


def ghi_box_moi(conn, video_id: int, boxes, cum_cua: dict | None = None) -> None:
    # `nhan_agy` giữ SỐ cụm agy gán (`BoxMoi.cum`): chữ nhãn không rời máy dev (§3e). `cum` là cụm do lõi gom (`cum_cua`).
    conn.executemany("INSERT INTO tl_box_moi (video_id, khung, x, y, w, h, nguon, nhan_agy, cum) VALUES (?,?,?,?,?,?,?,?,?)",
                     [(video_id, b.khung, b.x, b.y, b.w, b.h, b.nguon, b.cum, (cum_cua or {}).get(b))
                      for b in boxes])
    conn.commit()


def _phan_vi(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 3)


def ghi_vet(conn, video_id: int, vet_so: int, v) -> None:
    """`v` là `duong_ong.KetQuaVet`. Mọi số đếm tính lại từ track để nhật ký không phụ thuộc trường tóm tắt."""
    tr = v.track
    dem = lambda s: sum(1 for e in tr if e.get("state") == s)  # noqa: E731
    diem = [e["diem_tot"] for e in tr if "diem_tot" in e and e["diem_tot"] > -1]
    hang = {
        "video_id": video_id, "vet": vet_so, "trang_thai": v.trang_thai, "box_cum": v.box_cum, "ncc_moi": v.ncc_moi,
        "tuong_phan_mau": v.tuong_phan_mau, "tu_hoc_tu_choi": v.tu_hoc_bi_tu_choi, "khop": v.khop.get("khop"),
        "lech": v.khop.get("lech"), "track_vang": v.khop.get("track_vang"), "so_khung": len(tr),
        "so_chac": dem("detected"), "so_render": len(v.khung_render), "so_predicted": dem("predicted"),
        "so_hidden": dem("hidden"), "chan_phu_de": dem("hidden_sub"), "chan_tuong_phan": dem("hidden_contrast"),
        "chan_vanh": dem("hidden_ring"), "chan_net_la": dem("hidden_net"),
        "net_la_pho_bien": int(getattr(v, "net_la_pho_bien", False)), "pct_render": v.pct_chac,
        "diem_c_p50": _phan_vi(diem, 0.5), "diem_c_p90": _phan_vi(diem, 0.9),
        "khung_loc_phu_de": sum(1 for e in tr if e.get("loc_pd")),
    }
    conn.execute(f"INSERT INTO tl_vet ({','.join(hang)}) VALUES ({','.join('?' * len(hang))})", list(hang.values()))
    conn.commit()


def ghi_danh_gia(conn, video_id: int, member: str, ket_qua: str, loai_loi: str | None = None, ghi_chu: str = "",
                 job_video_id: int | None = None) -> None:
    """Nhiều lượt đánh giá/video được phép (giữ lịch sử). `hong` bắt buộc có loại lỗi — không có thì không tune được.
    `job_video_id` (route, chỉ khi cờ vá 3 bật): gắn dòng với video của lượt. KHÔNG đụng `hong_lan` — đếm Hỏng chỉ ở hong_lam_lai.nhan_hong."""
    if ket_qua not in ("dat", "hong"):
        raise ValueError("ket_qua phải là 'dat' hoặc 'hong'")
    if ket_qua == "hong" and loai_loi not in LOAI_LOI:
        raise ValueError(f"đánh giá 'hong' cần loai_loi trong {LOAI_LOI}")
    conn.execute("INSERT INTO tl_danh_gia (video_id, member, ket_qua, loai_loi, ghi_chu, luc, job_video_id) VALUES (?,?,?,?,?,?,?)",
                 (video_id, member, ket_qua, loai_loi if ket_qua == "hong" else None, ghi_chu[:2000], time.time(), job_video_id))
    conn.commit()


def luu_track(thu_muc_goc: Path, video_id: int, cac_track: list[list[dict]]) -> str:
    d = Path(thu_muc_goc) / str(video_id)
    d.mkdir(parents=True, exist_ok=True)
    p = d / "track.json.gz"
    with gzip.open(p, "wt", encoding="utf-8") as f:
        json.dump(cac_track, f, separators=(",", ":"))
    return str(p)


def don_dep(conn, thu_muc_goc: Path, bay_gio: float | None = None, tran_byte: int = TRAN_FILE_BYTE) -> dict:
    """Xoá THƯ MỤC FILE theo tuổi rồi theo trần (cũ nhất trước); hàng DB giữ, chỉ xoá đường dẫn.
    Video có đánh giá MỚI NHẤT là `hong` HOẶC có ca khoanh (`tl_ca_khoanh`) giữ tới NGAY_GIU_FILE_HONG ngày — dữ liệu tune quý nhất — và chỉ bị xoá vì trần
    khi đã hết mọi video khác để xoá."""
    bay_gio = bay_gio or time.time()
    hang = conn.execute(f"""
        SELECT v.id, v.bat_dau,
               CASE WHEN EXISTS (SELECT 1 FROM tl_ca_khoanh c WHERE c.video_log_id = v.id){sql_ca_qua_luot(conn, 'v.id')} THEN 'hong'
                    ELSE (SELECT ket_qua FROM tl_danh_gia d WHERE d.video_id = v.id ORDER BY luc DESC LIMIT 1) END AS danh_gia_cuoi
        FROM tl_video v WHERE v.duong_dan_track IS NOT NULL OR v.duong_dan_sheet IS NOT NULL
           OR v.duong_dan_truoc IS NOT NULL OR v.duong_dan_sau IS NOT NULL OR v.qd_anh_thu_duong_dan IS NOT NULL ORDER BY v.bat_dau""").fetchall()

    def co(vid):
        d = Path(thu_muc_goc) / str(vid)
        return sum(p.stat().st_size for p in d.rglob("*") if p.is_file()) if d.exists() else 0

    xoa, tong = [], {r["id"]: co(r["id"]) for r in hang}
    for r in hang:
        ngay = NGAY_GIU_FILE_HONG if r["danh_gia_cuoi"] == "hong" else NGAY_GIU_FILE
        if bay_gio - r["bat_dau"] > ngay * 86400:
            xoa.append(r["id"])
    con_lai = sum(b for k, b in tong.items() if k not in xoa)
    for uu_tien_hong in (False, True):
        for r in hang:
            if con_lai <= tran_byte:
                break
            if r["id"] in xoa or (r["danh_gia_cuoi"] == "hong") != uu_tien_hong:
                continue
            xoa.append(r["id"])
            con_lai -= tong[r["id"]]
    for vid in xoa:
        shutil.rmtree(Path(thu_muc_goc) / str(vid), ignore_errors=True)
        conn.execute("UPDATE tl_video SET duong_dan_track=NULL, duong_dan_sheet=NULL, duong_dan_truoc=NULL, duong_dan_sau=NULL, qd_anh_thu_duong_dan=NULL, qd_anh_thu_ms_khung=NULL, qd_anh_thu_uoc_giay_render=NULL, qd_anh_thu_ly_do=NULL WHERE id=?", (vid,))
    conn.commit()
    return {"xoa": len(xoa), "byte_con_lai": con_lai}
