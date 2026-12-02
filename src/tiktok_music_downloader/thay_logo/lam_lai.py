"""Khoanh ⇒ máy chạy lại (plan 261202-1120-khoanh-chay-lai §3.1, §3.3, §3.7): cờ, nhóm ca theo số logo, ánh xạ trạng thái lượt làm lại.

Cờ `THAY_LOGO_KHOANH_CHAY_LAI` đọc LÚC GỌI (mẫu `quy_dao.che_do`): chỉ `bat` là bật; trống/`tat` ⇒ tắt; giá trị lạ ⇒ cảnh báo + tắt.
Cờ tắt ⇒ không chỗ nào đọc cột `lam_lai_*` (hành vi y như trước khi có tính năng, kể cả khi DB còn dòng treo).

`nhom_theo_logo` là MỘT hàm cho cả cổng 409 của `POST /lam-lai` lẫn `ca_theo_logo` của `GET /dai` (ĐK-3 "khớp hệt"); luật đủ khung
dùng đúng `mien_tay.khung_toi_thieu` của lõi (≥2 ca, khung xa nhất − gần nhất ≥ 1 s).
"""
from __future__ import annotations

import logging
import os

log = logging.getLogger(__name__)

TEN_CO = "THAY_LOGO_KHOANH_CHAY_LAI"
MAU_LOI_LAM_LAI = frozenset({"may_khong_thay"})
# Cột của lượt làm lại trên `tl_job_video` (hang_doi._COT_THEM_SAU_VIDEO). Không bao giờ ra JSON thô (§3.7).
COT = ("lam_lai_luc", "lam_lai_dang_luc", "lam_lai_xong_luc", "lam_lai_ly_do", "lam_lai_so_lan_thu")
# Lượt đang giữ video (chờ hoặc đang làm) — điều kiện chặn `/bo-qua`, `/khoanh`, tự áp, áp tay.
SQL_DANG_GIU = "lam_lai_luc IS NOT NULL AND lam_lai_xong_luc IS NULL"


def khoanh_chay_lai_bat() -> bool:
    v = os.environ.get(TEN_CO, "tat").strip().lower()
    if v not in ("tat", "bat"):
        if v:
            log.warning("%s=%r không hỗ trợ (chỉ tat|bat) ⇒ coi như tat", TEN_CO, v)
        return False
    return v == "bat"


def doc_ca(conn, video_log_id: int | None) -> list:
    """Ca chờ mà máy làm lại được của một kết quả máy: `trang_thai='cho'`, mã lỗi trong MAU_LOI_LAM_LAI. Thứ tự theo id."""
    if video_log_id is None:
        return []
    dk = ",".join("?" * len(MAU_LOI_LAM_LAI))
    return conn.execute(f"SELECT id, logo_so, khung, x, y, w, h FROM tl_ca_khoanh WHERE video_log_id=? AND trang_thai='cho' "
                        f"AND mau_loi IN ({dk}) ORDER BY id", (video_log_id, *sorted(MAU_LOI_LAM_LAI))).fetchall()


def nhom_theo_logo(cac_ca, fps: float | None) -> dict[int, dict]:
    """{logo_so: {"so_ca", "du_2_khung"}} — đủ ⟺ ≥2 ca và khung xa nhất − gần nhất ≥ `mien_tay.khung_toi_thieu(fps)`."""
    from .mien_tay import khung_toi_thieu  # nạp muộn: mien_tay kéo OpenCV; chỉ gọi khi cờ bật

    can = khung_toi_thieu(fps)
    khung: dict[int, list[int]] = {}
    for c in cac_ca:
        khung.setdefault(int(c["logo_so"]), []).append(int(c["khung"]))
    return {so: {"so_ca": len(ks), "du_2_khung": len(ks) >= 2 and max(ks) - min(ks) >= can} for so, ks in sorted(khung.items())}


def ca_theo_logo_json(nhom: dict[int, dict]) -> dict[str, dict]:
    """Khoá chuỗi số (JSON object) cho `GET /dai` — hợp đồng màn Sửa (P4)."""
    return {str(so): dict(v) for so, v in nhom.items()}


def ly_do_chua_du(nhom: dict[int, dict]) -> str | None:
    """Câu 409 người đọc (đếm logo từ 1) hoặc None khi mọi logo đủ khung."""
    if not nhom:
        return "Chưa có chỗ khoanh nào máy không thấy để làm lại."
    thieu = [so for so, v in nhom.items() if not v["du_2_khung"]]
    return "; ".join(f"logo {so + 1}: khoanh thêm 1 khung khác" for so in thieu) or None


def dang_giu(r) -> bool:
    """Lượt làm lại đang chờ hoặc đang làm (hàng `tl_job_video` có cột `lam_lai_*`)."""
    return r["lam_lai_luc"] is not None and r["lam_lai_xong_luc"] is None


def trang_thai(r) -> dict | None:
    """Ánh xạ §3.7 từ hàng có `trang_thai` + cột `lam_lai_*`: None (chưa từng bấm) | {trang_thai: cho|dang|xong|truot, ly_do}."""
    if r["lam_lai_luc"] is None:
        return None
    if r["lam_lai_xong_luc"] is not None:
        return {"trang_thai": "xong" if r["trang_thai"] == "xong" else "truot", "ly_do": r["lam_lai_ly_do"]}
    return {"trang_thai": "dang" if r["lam_lai_dang_luc"] is not None else "cho", "ly_do": None}
