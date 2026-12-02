"""Màn Sửa nối máy chủ THẬT với cờ `THAY_LOGO_KHOANH_CHAY_LAI=bat` (plan khoanh-chay-lai §2/§3.3/§3.7, đề P2): khoanh 2 khung của
cùng logo qua `POST /khoanh` thật ⇒ `GET /dai` thật trả `du_2_khung` ⇒ bấm "Làm lại với chỗ đã khoanh" ⇒ `POST /lam-lai` thật 202.
Không giả route nào (khác `test_thay_logo_sua_lam_lai_browser.py`). Video "B-thay-khong-bam" = `cho_nguoi`, 60 khung @30 fps, 64×96."""
from __future__ import annotations

from test_thay_logo_lo_browser import _ID, may_chu, trinh_duyet  # noqa: F401  (fixture dùng chung)
from test_thay_logo_sua_browser import _cho_khung, _keo
from trinh_duyet_khong_mang import dem_mang_ngoai, mo_trang

from tiktok_music_downloader.thay_logo import lam_lai, nhat_ky
from web import app as app_mod

TEN = "B-thay-khong-bam"


class _Worker:  # worker bật, cổng cấu hình qua (route /lam-lai chỉ cần biết tính năng đang nhận việc)
    ly_do_khong_nhan = None


def _mo(br, goc, khung):
    ctx = br.new_context(viewport={"width": 1280, "height": 900})
    p = ctx.new_page()
    loi_js: list[str] = []
    p.on("pageerror", lambda e: loi_js.append(str(e)))
    mo_trang(p, f"{goc}/thay-logo-lo.html?lo={_ID['_job']}&sua={_ID[TEN]}&khung={khung}", dem_mang_ngoai(ctx))
    _cho_khung(p)
    return p, loi_js


def _luu(p, o):
    _keo(p, "sua-lop-trai", list(o))
    p.locator("#sua-luu").click()
    p.wait_for_function("TL_SUA.trangThai().cho.length === 0")


def test_khoanh_hai_khung_may_chu_that_roi_lam_lai_202(may_chu, trinh_duyet, monkeypatch):  # noqa: F811
    goc, tmp = may_chu
    monkeypatch.setenv(lam_lai.TEN_CO, "bat")
    monkeypatch.setattr(app_mod, "worker_thay_logo", _Worker())
    vid = _ID[TEN]

    p, loi_js = _mo(trinh_duyet, goc, 2)
    assert p.locator("#sua-logo-dang").inner_text() == "Đang khoanh: Logo 1"
    assert p.locator("#sua-lam-lai-nut").is_disabled()
    _luu(p, (10, 10, 20, 20))
    p.wait_for_function("document.querySelector('#sua-logo-ds li').textContent === 'Logo 1: thêm 1 khung cách ≥1 giây'")
    assert p.locator("#sua-lam-lai-nut").is_disabled()

    p2, loi_js2 = _mo(trinh_duyet, goc, 40)  # khung thứ 2 cách 38 khung (>1 s @30 fps)
    _luu(p2, (12, 12, 20, 20))
    p2.wait_for_function("document.querySelector('#sua-logo-ds li').textContent === 'Logo 1: đủ 2 khung'")
    dai = p2.evaluate(f"fetch('/api/thay-logo/videos/{vid}/dai').then(r => r.json())")
    assert dai["ca_theo_logo"] == {"0": {"so_ca": 2, "du_2_khung": True}} and dai["lam_lai"] is None
    nut = p2.locator("#sua-lam-lai-nut")
    assert nut.is_enabled()
    with p2.expect_response(lambda r: r.url.endswith(f"/videos/{vid}/lam-lai") and r.request.method == "POST") as tra:
        nut.click()
    assert tra.value.status == 202 and tra.value.json() == {"lam_lai": {"trang_thai": "cho", "ly_do": None}}
    p2.wait_for_function("document.getElementById('sua-lam-lai-trang').textContent === 'Đã ghi, chờ máy làm lại'")
    assert nut.is_disabled() and p2.locator("#sua-logo-khac").is_disabled()

    conn = nhat_ky.mo(tmp / "thay_logo_log.db")
    try:
        r = conn.execute("SELECT lam_lai_luc, lam_lai_xong_luc FROM tl_job_video WHERE id=?", (vid,)).fetchone()
        ca = conn.execute("SELECT khung, logo_so, mau_loi FROM tl_ca_khoanh WHERE job_video_id=? ORDER BY id", (vid,)).fetchall()
    finally:
        conn.close()
    assert r[0] is not None and r[1] is None
    assert [tuple(c) for c in ca] == [(2, 0, "may_khong_thay"), (40, 0, "may_khong_thay")]
    assert p2.evaluate(f"fetch('/api/thay-logo/videos/{vid}/dai').then(r => r.json()).then(d => d.lam_lai.trang_thai)") == "cho"
    assert not loi_js and not loi_js2
