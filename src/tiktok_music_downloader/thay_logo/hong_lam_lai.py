"""Vá chỗ hở số 3 (plan 261204-1800): member chấm HỎNG ⇒ hoàn tác RIÊNG video đó trong bộ (nếu đã áp) ⇒ theo loại lỗi về Chờ người
(khoanh chỗ còn lộ ⇒ `/lam-lai` sẵn có) hoặc giữ bản gốc; Hỏng lần thứ TRAN_HONG ⇒ giữ bản gốc.

Thứ tự mốc (ĐK-1 ĐP-58): hoàn tác Drive chậm/có thể trượt ⇒ video GIỮ `xong` + `hong_hoan_tac='cho'` tới khi `chot_sau_chay` thấy hàng
`tl_ap_bo` tới `da_hoan_tac`; CHỈ lúc đó mới đặt `cho_nguoi`. Trượt ⇒ `hong_hoan_tac='truot'` (nhìn thấy được, bấm Tiếp tục/Hoàn tác chạy lại).
`hong_hoan_tac` ∈ khong_can (chưa áp ⇒ không cần) | cho | xong | truot. Bản lỗi còn trong bộ (cho/truot) ⇒ tự áp + áp tay bỏ qua video.
Đếm Hỏng một nguồn (ĐK-2): `hong_lan` tăng CÙNG giao dịch với dòng `tl_danh_gia` (cột `job_video_id`) ⇒ luôn bằng số dòng hong của video.
Cờ `THAY_LOGO_HONG_LAM_LAI` (bat|tat, đọc lúc gọi): tắt ⇒ route chấm y như cũ (chỉ ghi `tl_danh_gia`).
"""
from __future__ import annotations

import logging
import os
import time

from . import ap_vao_bo

log = logging.getLogger(__name__)

TEN_CO = "THAY_LOGO_HONG_LAM_LAI"
TRAN_HONG = 3
# loại lỗi ⇒ nhánh. Vùng cấm đè (sai_cho, che_phu_de) cần lõi render (Phase 3, PR riêng) ⇒ tạm giữ gốc.
NHANH_THEO_LOAI = {"sot_watermark": "khoanh_lo", "khac": "khoanh_lo", "sai_cho": "giu_goc", "che_phu_de": "giu_goc",
                   "pha_noi_dung": "giu_goc"}
BAN_LOI_CON_TRONG_BO = ("cho", "truot")


class LoiHong(Exception):
    def __init__(self, ma: int, thong_diep: str):
        super().__init__(thong_diep)
        self.ma = ma


def dang_bat() -> bool:
    v = os.environ.get(TEN_CO, "tat").strip().lower()
    if v not in ("tat", "bat"):
        if v:
            log.warning("%s=%r không hỗ trợ (chỉ tat|bat) ⇒ coi như tat", TEN_CO, v)
        return False
    return v == "bat"


def _hang_ap(conn, job_video_id: int):
    """Hàng `tl_ap_bo` của video (ban_copy_id duy nhất theo bộ ⇒ ≤1 hàng/video)."""
    return conn.execute("SELECT * FROM tl_ap_bo WHERE job_video_id=? ORDER BY id DESC LIMIT 1", (job_video_id,)).fetchone()


def _ve_nhanh(conn, job_video_id: int, nhanh: str, ly_do: str) -> None:
    """Đặt trạng thái cuối sau khi bản lỗi đã RỜI bộ (hoặc chưa từng vào): khoanh_lo ⇒ cho_nguoi; giu_goc ⇒ cho_nguoi + bỏ qua (giữ gốc)."""
    bo_qua = time.time() if nhanh == "giu_goc" else None
    conn.execute("UPDATE tl_job_video SET trang_thai='cho_nguoi', cap_nhat_luc=?, hong_nhanh=?, hong_ly_do=?, bo_qua_luc=?, "
                 "bo_qua_boi=CASE WHEN ? IS NULL THEN bo_qua_boi ELSE 'hong' END WHERE id=? AND trang_thai='xong'",
                 (time.time(), nhanh, ly_do, bo_qua, bo_qua, job_video_id))


def nhan_hong(conn, job_video_id: int, video_log_id: int, member: str, loai_loi: str, ghi_chu: str = "") -> dict:
    """Một `BEGIN IMMEDIATE`: ghi `tl_danh_gia` hong + `hong_lan += 1`, quyết nhánh, đặt lịch hoàn tác nếu đã áp.
    Trả {hong_lan, nhanh, hong_hoan_tac, trang_thai, can_chay_ap: job_id|None}. Ném LoiHong (409 video không còn `xong` / đang hoàn tác)
    hoặc ap_vao_bo.LoiAp (bộ đang khoá ⇒ 409 tạm). Lỗi ⇒ rollback toàn bộ (không ghi đánh giá nửa vời)."""
    if loai_loi not in NHANH_THEO_LOAI:
        raise LoiHong(400, f"loại lỗi phải thuộc {tuple(NHANH_THEO_LOAI)}")
    ap_vao_bo.khoi_tao(conn)
    conn.execute("BEGIN IMMEDIATE")
    try:
        r = conn.execute("SELECT * FROM tl_job_video WHERE id=?", (job_video_id,)).fetchone()
        if r is None or r["trang_thai"] != "xong" or r["hong_hoan_tac"] in BAN_LOI_CON_TRONG_BO:
            raise LoiHong(409, "Video đã được ghi Hỏng và đang xử lý — không ghi thêm.")
        now = time.time()
        conn.execute("INSERT INTO tl_danh_gia (video_id, member, ket_qua, loai_loi, ghi_chu, luc, job_video_id) VALUES (?,?,?,?,?,?,?)",
                     (video_log_id, member, "hong", loai_loi, ghi_chu[:2000], now, job_video_id))
        lan = (r["hong_lan"] or 0) + 1
        nhanh = "giu_goc" if lan >= TRAN_HONG else NHANH_THEO_LOAI[loai_loi]
        ly_do = f"Hỏng lần {lan}/{TRAN_HONG}: {loai_loi}" + (" — giữ bản gốc" if nhanh == "giu_goc" else "")
        h = _hang_ap(conn, job_video_id)
        can_hoan_tac = h is not None and not (h["chieu"] == "hoan_tac" and h["buoc"] == "da_hoan_tac") \
            and not (h["chieu"] == "lui" and h["buoc"] == "loi") and not (h["chieu"] == "ap" and h["buoc"] == "bo_qua")
        chay = None
        if can_hoan_tac:
            if not ap_vao_bo.dang_bat():  # đã áp mà máy tắt tính năng áp ⇒ không hoàn tác được: ghi rõ, KHÔNG đổi trạng thái
                ht = "truot"
                ly_do += " — chưa hoàn tác được (tính năng áp vào bộ đang tắt)"
            else:
                ap_vao_bo._lay_khoa(conn, {h["folder_id"]}, h["job_id"])  # bộ đang khoá ⇒ LoiAp 409 tạm ⇒ rollback cả đánh giá
                conn.execute("UPDATE tl_ap_bo SET chieu='hoan_tac', loi=NULL, luc=? WHERE id=?", (now, h["id"]))
                ht, chay = "cho", h["job_id"]
            conn.execute("UPDATE tl_job_video SET hong_lan=?, hong_hoan_tac=?, hong_nhanh=?, hong_ly_do=? WHERE id=?",
                         (lan, ht, nhanh, ly_do, job_video_id))
        else:
            conn.execute("UPDATE tl_job_video SET hong_lan=?, hong_hoan_tac='khong_can' WHERE id=?", (lan, job_video_id))
            _ve_nhanh(conn, job_video_id, nhanh, ly_do)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    r = conn.execute("SELECT trang_thai, hong_hoan_tac FROM tl_job_video WHERE id=?", (job_video_id,)).fetchone()
    return {"hong_lan": lan, "nhanh": nhanh, "hong_hoan_tac": r["hong_hoan_tac"], "trang_thai": r["trang_thai"], "can_chay_ap": chay}


def chot_sau_chay(conn, rids) -> None:
    """Sau mỗi lượt chạy hàng `tl_ap_bo` (`ap_vao_bo._chay_cac_hang`): video `hong_hoan_tac` cho|truot có hàng trong `rids` ⇒
    da_hoan_tac ⇒ về nhánh (`xong`); chưa tới ⇒ `truot` (giữ `xong`, bản lỗi vẫn bị chặn áp). Không ném (log)."""
    rids = list(rids)
    if not rids:
        return
    try:
        q = ",".join("?" * len(rids))
        for v in conn.execute(f"SELECT v.id, v.hong_nhanh, v.hong_ly_do, a.chieu, a.buoc FROM tl_job_video v JOIN tl_ap_bo a "
                              f"ON a.job_video_id = v.id WHERE a.id IN ({q}) AND v.hong_hoan_tac IN ('cho','truot')", rids).fetchall():
            conn.execute("BEGIN IMMEDIATE")
            if v["chieu"] == "hoan_tac" and v["buoc"] == "da_hoan_tac":
                conn.execute("UPDATE tl_job_video SET hong_hoan_tac='xong' WHERE id=?", (v["id"],))
                _ve_nhanh(conn, v["id"], v["hong_nhanh"], v["hong_ly_do"])
            else:
                conn.execute("UPDATE tl_job_video SET hong_hoan_tac='truot' WHERE id=?", (v["id"],))
            conn.commit()
    except Exception:  # noqa: BLE001 — lỗi ở đây không được làm hỏng thread áp; trạng thái cũ (cho/truot) vẫn chặn áp
        if conn.in_transaction:
            conn.rollback()
        log.exception("thay logo hỏng: chốt sau hoàn tác lỗi")


def ti_le_sai(conn, tu: float, den: float) -> dict:
    """Đích ≤1%: video (job_video) có ≥1 lần Hỏng / video đã từng Xong, theo lúc cập nhật trong [tu, den)."""
    tong = conn.execute("SELECT count(*) FROM tl_job_video WHERE cap_nhat_luc >= ? AND cap_nhat_luc < ? "
                        "AND (trang_thai='xong' OR hong_lan > 0)", (tu, den)).fetchone()[0]
    sai = conn.execute("SELECT count(*) FROM tl_job_video WHERE cap_nhat_luc >= ? AND cap_nhat_luc < ? AND hong_lan > 0",
                       (tu, den)).fetchone()[0]
    return {"tong": tong, "sai": sai, "ti_le": round(sai / tong, 4) if tong else None}
