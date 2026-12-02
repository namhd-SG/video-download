"""Kiểm tĩnh cho Thay Logo Studio GĐ1: đủ file, <200 dòng/file, nhãn ≤8 từ không từ cấm, hợp đồng HTML."""
from __future__ import annotations

import re
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
STATIC = GOC / "web" / "static"

FILE_STUDIO = [
    "thay-logo.html",
    "thay-logo-studio-khung.css",
    "thay-logo-studio-the-video.css",
    "thay-logo-studio-trang-thai.js",
    "thay-logo-studio-cot-bo.js",
    "thay-logo-studio-buoc-chon.js",
    "thay-logo-studio-buoc-theo-doi.js",
    "thay-logo-studio-viec-can-ban.js",
    "thay-logo-studio-buoc-duyet.js",
]
TU_CAM = ("watermark", "cụm", "box")


def test_file_studio_ton_tai_va_duoi_200_dong():
    for ten in FILE_STUDIO:
        p = STATIC / ten
        assert p.is_file(), f"Thiếu file {p}"
        so_dong = len(p.read_text(encoding="utf-8").splitlines())
        assert so_dong < 200, f"{ten} có {so_dong} dòng (>= 200)"
    for ten in ("test_thay_logo_studio_tinh.py", "test_thay_logo_studio_browser.py"):
        p = GOC / "tests" / ten
        assert p.is_file(), f"Thiếu file {p}"
        so_dong = len(p.read_text(encoding="utf-8").splitlines())
        assert so_dong < 200, f"{ten} có {so_dong} dòng (>= 200)"


def test_html_du_hop_dong_va_khong_co_id_lo_chon_lo():
    html = (STATIC / "thay-logo.html").read_text(encoding="utf-8")
    assert "thay-logo-link.js" in html
    assert "/thay-logo-cu.html" in html
    assert 'id="lo-chon-lo"' not in html
    for id_bat_buoc in (
        "theme-toggle", "topbar-email", "session-expired",
        "tl-tab-bo", "tl-tab-thu-vien", "tl-tab-may", "tl-tab-link",
        "tl-ten-bo", "tl-loi", "tl-loi-tai",
        "lo-sua", "lo-loi", "lo-danh-sach",
    ):
        assert f'id="{id_bat_buoc}"' in html, f"Thiếu id={id_bat_buoc}"
    for js_cu in ("thay-logo-khoi-nhap.js", "thay-logo.js", "thay-logo-the-bo.js", "thay-logo-hop-duyet.js"):
        assert f'src="{js_cu}"' not in html, f"Không được nạp {js_cu}"


def test_nhan_va_loi_nhac_ngan_va_khong_tu_cam():
    js = (STATIC / "thay-logo-studio-trang-thai.js").read_text(encoding="utf-8")
    khoi = re.findall(r"const\s+(?:NHAN|NHAC)\s*=\s*\{([^}]+)\}", js)
    assert len(khoi) == 2, "Phải có đủ bảng NHAN và NHAC trong trang-thai.js"
    nhan_ds = [m.group(1) for k in khoi for m in re.finditer(r':\s*"([^"]+)"', k)]
    assert len(nhan_ds) >= 11
    for chu in nhan_ds:
        assert len(chu.split()) <= 8, f"Nhãn quá 8 từ: {chu!r}"
        thap = chu.lower()
        for tu in TU_CAM:
            assert tu not in thap, f"Nhãn {chu!r} chứa từ cấm {tu!r}"
    for can_co in ("Đang dò", "Chờ duyệt", "Cần bạn", "Giữ bản gốc", "Không làm được", "Đạt", "Hỏng", "Máy xem chậm",
                   "Chưa chắc chỗ logo", "Không thấy logo", "Không làm được · giữ bản gốc"):
        assert can_co in nhan_ds, f"Thiếu nhãn chuẩn: {can_co!r}"


def test_js_studio_khong_innerhtml_va_khong_localstorage_la():
    for ten in FILE_STUDIO:
        if not ten.endswith(".js"):
            continue
        txt = (STATIC / ten).read_text(encoding="utf-8")
        assert "innerHTML" not in txt, f"{ten} không được dùng innerHTML"
        for m in re.finditer(r"localStorage\.(?:getItem|setItem)\(([^)]+)\)", txt):
            assert "THEME_KEY" in m.group(1) or "videodl-theme" in m.group(1), f"{ten} dùng localStorage lạ: {m.group(0)}"
