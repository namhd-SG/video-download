"""Worker pha 2b — máy làm lại video `cho_nguoi` với CHỈ chỗ người đã khoanh (plan 261202-1120 §3.5–§3.6, ĐK-1/ĐK-5).

Gọi từ `ThayLogoWorker.mot_luot` CHỈ khi cờ bật và pha 2 rảnh. Nhặt 1 dòng → chụp `ca_ids` → chạy `chay_mot_video --mien-tay`
(CHỈ box tay, `cum=logo_so`) → kiểm phủ bằng `mien_tay.phu_vung_khoanh` → thành công: tải lên → `cap_nhat_video` → link gốc + dời bản ra
(lỗi đĩa chỉ log) → 1 giao dịch `BEGIN IMMEDIATE` (`xong` + `video_log_id` mới + ca `da_sua`); trượt: giữ `cho_nguoi` + `video_log_id` cũ.
Gốc cũ chỉ đọc; scratch `lam-lai-<id>/` dọn ở mọi nhánh.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

from tiktok_music_downloader.thay_logo import hang_doi, khoanh, lam_lai, nhat_ky
from web import thay_logo_worker as tw

log = logging.getLogger("videodl.thay_logo")
TIEN_TO_SCRATCH = "lam-lai-"
CUA_SO_KHUNG = 3  # kiểm phủ kết quả: mỗi ca phải có khung đè (detected/filled) trong khung ±3 (§3.6)
_SQL_NHAT = ("SELECT * FROM tl_job_video WHERE trang_thai='cho_nguoi' AND bo_qua_luc IS NULL AND lam_lai_luc IS NOT NULL "
             "AND lam_lai_xong_luc IS NULL AND lam_lai_dang_luc IS NULL ORDER BY lam_lai_luc, id LIMIT 1")


class _Truot(Exception):
    def __init__(self, ly_do: str):
        super().__init__(ly_do)
        self.ly_do = ly_do


def khoi_dong(w, conn) -> None:
    """`worker.start()`: log cờ; cờ bật ⇒ quét lượt làm lại dở + xoá mọi scratch `lam-lai-*`."""
    bat = lam_lai.khoanh_chay_lai_bat()
    log.info("thay logo: khoanh xong máy làm lại = %s (%s=%r)", "BẬT" if bat else "TẮT", lam_lai.TEN_CO, os.environ.get(lam_lai.TEN_CO))
    if not bat:
        return
    log.info("thay logo: quét khởi động làm lại %s", hang_doi.quet_khoi_dong_lam_lai(conn))
    for d in (w.data / "thay_logo_scratch").glob(TIEN_TO_SCRATCH + "*"):
        shutil.rmtree(d, ignore_errors=True)


def _truot(conn, vid: int, ly_do: str) -> None:
    """Kết thúc trượt: CHỈ ba trường `lam_lai_*` (không đụng `trang_thai`, `video_log_id`, `cap_nhat_luc`, ca)."""
    conn.execute("UPDATE tl_job_video SET lam_lai_xong_luc=?, lam_lai_dang_luc=NULL, lam_lai_ly_do=? WHERE id=?", (time.time(), ly_do, vid))
    conn.commit()


def pha_2b(w, conn) -> str:
    r = conn.execute(_SQL_NHAT).fetchone()
    if r is None:
        return "ranh"
    nhan = conn.execute("UPDATE tl_job_video SET lam_lai_dang_luc=? WHERE id=? AND lam_lai_dang_luc IS NULL AND lam_lai_xong_luc IS NULL",
                        (time.time(), r["id"])).rowcount
    conn.commit()
    if nhan != 1:
        return "ranh"
    ca = lam_lai.doc_ca(conn, r["video_log_id"])  # CHỤP lúc nhặt: ca thêm sau không bị đánh da_sua oan
    w.chay_khe(f"lam-lai-{r['id']}", lambda c: _lam_mot(w, c, r, ca), conn,
                hoan=lambda c, v=r["id"]: tw.song_song.hoan_nhan_lam_lai(c, v))  # 1/1: tại chỗ; nhiều khe: thread riêng + kết nối riêng
    return "da_lam_lai"


def _lam_mot(w, conn, r, ca) -> None:
    scratch = w.data / "thay_logo_scratch" / f"{TIEN_TO_SCRATCH}{r['id']}"
    try:
        _chay(w, conn, r, ca, scratch)
    except _Truot as e:
        log.info("thay logo: làm lại video %s trượt (%s)", r["id"], e.ly_do)
        if conn.in_transaction:
            conn.rollback()
        _truot(conn, r["id"], e.ly_do)
    except Exception:  # một video hỏng không được giết worker; lượt kết thúc trượt, ca giữ `cho`
        log.exception("thay logo: làm lại video %s lỗi", r["id"])
        if conn.in_transaction:
            conn.rollback()
        _truot(conn, r["id"], "loi_may")
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def _goc(w, r, vid_cu, scratch: Path) -> Path:
    """Gốc CHỈ ĐỌC: bản giữ của kết quả cũ nếu còn; không thì tải lại vào scratch riêng (không `lay_lai_goc`: hàm đó DỜI file)."""
    p = khoanh.duong_video(w.data, vid_cu, "goc") if vid_cu else None
    if p is not None and p.is_file():
        return p
    try:
        nguon = json.loads(r["nguon"])
    except (ValueError, TypeError):
        raise _Truot("mat_goc") from None
    if not isinstance(nguon, dict) or nguon.get("da_don"):
        raise _Truot("mat_goc")
    scratch.mkdir(parents=True, exist_ok=True)
    try:
        goc = Path(w.tai_ve(nguon, scratch))
        if nguon.get("kieu") == "vao_bo":
            tw.kiem_md5_nguon_vao_bo(nguon, goc)
    except Exception as e:  # NguonVaoBoDaDoi, Drive 404, mạng… ⇒ không có gốc để làm lại
        log.warning("thay logo: làm lại video %s — không lấy được gốc (%s): %s", r["id"], type(e).__name__, e)
        raise _Truot("mat_goc") from None
    return goc


def _giay(r, t) -> float:
    try:
        ts = json.loads(r["thong_so"] or "null")
        dur = ts["so_khung"] / (ts.get("fps") or 30.0)
    except (ValueError, TypeError, KeyError, ZeroDivisionError):
        dur = None
    return (dur if dur and dur > 0 else None) or (t["giay_video"] if t and t["giay_video"] else None) or 60.0


def _chay(w, conn, r, ca, scratch: Path) -> None:
    vid_cu = r["video_log_id"]
    if not ca:
        raise _Truot("khong_co_ca")
    t = conn.execute("SELECT giay_video, man_ket_agy FROM tl_video WHERE id=?", (vid_cu,)).fetchone()
    goc = _goc(w, r, vid_cu, scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    # CHỈ box tay (không nạp box agy của kết quả cũ); `cum` = số logo ⇒ lõi gom theo logo người chọn.
    (scratch / "boxes.json").write_text(json.dumps([{"khung": c["khung"], "x": c["x"], "y": c["y"], "w": c["w"], "h": c["h"],
                                                     "nguon": "tay", "cum": c["logo_so"]} for c in ca]))
    ra = scratch / f"thay-logo-{r['id']}.mp4"  # tên này lên Drive (như pha 2)
    man_ket = t["man_ket_agy"] if t else None
    cmd = ["nice", "-n", str(tw.NICE), w.python, "-m", "tiktok_music_downloader.thay_logo.chay_mot_video", "--video", str(goc),
           "--boxes", str(scratch / "boxes.json"), "--out", str(ra), "--db", str(w.log_db), "--files", str(w.data / "thay_logo"),
           "--nguon-video", r["nguon"], "--ffmpeg", w.ffmpeg, "--job-id", str(r["job_id"]), "--mien-tay"]
    cmd += [] if man_ket is None else ["--man-ket", "1" if man_ket else "0"]
    tran = max(tw.TRAN_GIAY_MIN, tw.HE_SO_TRAN_GIAY * _giay(r, t))
    con = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
                           env=tw.song_song.env_con())
    w.cons.dang_ky(con)
    tran *= tw.song_song.he_so_tran(w.cons)  # nhiều con tranh CPU ⇒ trần gấp đôi (chỉ chế độ nhiều khe)
    try:
        out, err = con.communicate(timeout=tran)  # trần riêng từng con
    except subprocess.TimeoutExpired:
        tw._gui_nhom(con, signal.SIGKILL)
        con.communicate()
        raise _Truot("qua_lau") from None
    finally:
        w.cons.huy(con)
    if w._dung.is_set():  # tắt máy chủ giữa chừng ⇒ để nguyên `lam_lai_dang_luc`, boot lần sau đếm lần thử và làm lại
        return
    try:
        kq = json.loads((out or "").strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        log.warning("thay logo: làm lại video %s — tiến trình con không trả kết quả: %s", r["id"], (err or "")[-2000:])
        raise _Truot("loi_xu_ly") from None
    if kq.get("trang_thai") != "render" or not kq.get("dau_ra"):
        raise _Truot("may_chua_lam_duoc" if kq.get("trang_thai") == "cho_nguoi" else "loi_xu_ly")
    _nhan_ket_qua(w, conn, r, ca, goc, kq)


def _con_cho_nguoi(conn, vid: int) -> bool:
    r = conn.execute("SELECT trang_thai, bo_qua_luc FROM tl_job_video WHERE id=?", (vid,)).fetchone()
    return r is not None and r["trang_thai"] == "cho_nguoi" and r["bo_qua_luc"] is None


def phu_moi_ca(conn, vid_moi: int, ca) -> bool:
    """MỖI ca có ≥1 khung trong khung±3 mà vết `render` mới đè (`khoanh.DA`) với hộp qua `phu_vung_khoanh` (§3.6)."""
    from tiktok_music_downloader.thay_logo.box_moi import BoxMoi  # nạp muộn: OpenCV
    from tiktok_music_downloader.thay_logo.mien_tay import phu_vung_khoanh

    t = conn.execute("SELECT duong_dan_track FROM tl_video WHERE id=?", (vid_moi,)).fetchone()
    try:
        with gzip.open(t["duong_dan_track"], "rt", encoding="utf-8") as f:
            track = json.load(f)
    except (TypeError, OSError, ValueError):
        return False
    render = [track[k] for k, tt in conn.execute("SELECT vet, trang_thai FROM tl_vet WHERE video_id=?", (vid_moi,))
              if tt == "render" and 0 <= k < len(track)]
    return all(any(e.get("state") in khoanh.DA and abs(e.get("frame", -10**9) - c["khung"]) <= CUA_SO_KHUNG
                   and None not in (e.get("x"), e.get("y"), e.get("w"), e.get("h"))
                   and phu_vung_khoanh(e, BoxMoi(c["khung"], c["x"], c["y"], c["w"], c["h"], "tay", c["logo_so"]))
                   for vet in render for e in vet) for c in ca)


def _giu_file(w, vid_moi: int, goc: Path, ra: Path) -> bool:
    """Gốc LINK (khác ổ ⇒ chép) — bản cũ không bao giờ dời; bản ra dời. Lỗi đĩa ⇒ log + False, KHÔNG ném (ĐK-5)."""
    d = w.data / khoanh.THU_MUC_VIDEO / str(vid_moi)
    try:
        d.mkdir(parents=True, exist_ok=True)
        dich = d / "goc.mp4"
        dich.unlink(missing_ok=True)
        try:
            os.link(goc, dich)
        except OSError:  # khác ổ (EXDEV) / ổ không cho hard link
            shutil.copy2(goc, dich)
        os.replace(ra, d / "ra.mp4")
        return True
    except OSError as e:
        log.warning("thay logo: làm lại — không giữ được video %s để sửa (%s): %s", vid_moi, type(e).__name__, e)
        return False


def _nhan_ket_qua(w, conn, r, ca, goc: Path, kq: dict) -> None:
    vid_moi = kq["video_log_id"]
    if not _con_cho_nguoi(conn, r["id"]):  # kiểm sơ bộ TRƯỚC tải lên: khỏi tải rác
        raise _Truot("doi_trang_thai")
    if not phu_moi_ca(conn, vid_moi, ca):
        raise _Truot("bi_chan_tai_khung_khoanh")
    try:
        file_id = w.tai_len(Path(kq["dau_ra"]), r["job_id"])
    except Exception as e:
        log.warning("thay logo: làm lại — tải lên Drive video %s lỗi (%s): %s", r["id"], type(e).__name__, e)
        raise _Truot("loi_tai_len") from None
    nhat_ky.cap_nhat_video(conn, vid_moi, drive_file_id_ra=file_id)
    giu = _giu_file(w, vid_moi, goc, Path(kq["dau_ra"]))
    now = time.time()
    conn.execute("BEGIN IMMEDIATE")
    doi = conn.execute("UPDATE tl_job_video SET trang_thai='xong', cap_nhat_luc=?, video_log_id=?, drive_file_id_ra=?, lam_lai_xong_luc=?, "
                       "lam_lai_dang_luc=NULL, lam_lai_ly_do=NULL WHERE id=? AND trang_thai='cho_nguoi' AND bo_qua_luc IS NULL",
                       (now, vid_moi, file_id, now, r["id"])).rowcount
    if doi != 1:  # đổi trạng thái giữa chừng ⇒ bỏ kết quả (ĐK-5: chỉ ghi ba trường làm lại)
        conn.rollback()
        raise _Truot("doi_trang_thai")
    conn.execute(f"UPDATE tl_ca_khoanh SET trang_thai='da_sua' WHERE id IN ({','.join('?' * len(ca))})", [c["id"] for c in ca])
    conn.commit()
    if giu:
        w._dung_soi(conn, vid_moi, "xong")
