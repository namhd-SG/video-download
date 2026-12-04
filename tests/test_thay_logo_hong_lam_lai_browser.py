"""Vá 3 (Hỏng ⇒ Chờ người) — màn hình, máy chủ THẬT (route /danh-gia + hong_lam_lai.nhan_hong, không giả route):
- cờ `THAY_LOGO_HONG_LAM_LAI=bat`: "Gửi Hỏng" loại "Còn sót logo cũ" ⇒ dải báo "về Việc cần bạn" + nút "Khoanh ngay" mở màn Sửa;
  loại "Đè sai chỗ" ⇒ dải báo "giữ bản gốc", không có nút khoanh; bước 3 hiện nhãn "Hỏng lần 1/3: <loại lỗi>"; /videos trả cột hong_*.
- cờ tắt ⇒ 204 như cũ, không có dải báo, video không về Việc cần bạn."""
from __future__ import annotations

from studio_seed_thay_logo import _them_lo
from test_thay_logo_studio_browser import _mo, may_chu, trinh_duyet  # noqa: F401  (fixture dùng chung)

from tiktok_music_downloader.thay_logo import hong_lam_lai


def _gui_hong(p, vid: int, loai: str):
    the = p.locator(f'#st-b4 .st-duyet-the[data-vid="{vid}"]')
    the.locator("button.st-hong-btn").click()
    the.locator(".st-hong-form select").select_option(loai)
    with p.expect_response(lambda r: r.url.endswith(f"/videos/{vid}/danh-gia") and r.request.method == "POST") as tra:
        the.get_by_role("button", name="Gửi Hỏng").click()
    return tra.value


def test_hong_bat_co_bao_va_khoanh_ngay(may_chu, trinh_duyet, monkeypatch):  # noqa: F811
    goc, tmp, _ = may_chu
    monkeypatch.setenv(hong_lam_lai.TEN_CO, "bat")
    jid, (v1, v2) = _them_lo(tmp, "Lô hỏng", [{"tt": "xong"}, {"tt": "xong"}])
    p, loi = _mo(trinh_duyet, goc)
    p.evaluate(f"TL_STUDIO.chonBo({jid}, 4)"); p.wait_for_selector("#st-b4 >> text=2 chờ duyệt")

    # Còn sót logo ⇒ nhánh khoanh chỗ lộ (bản lỗi chưa vào bộ ⇒ khong_can) ⇒ câu + nút "Khoanh ngay"
    r = _gui_hong(p, v1, "sot_watermark")
    assert r.status == 200 and r.json()["hong"]["nhanh"] == "khoanh_lo"
    bao = p.locator("#st-b4 .st-hong-bao")
    bao.wait_for()
    assert "Đã đưa về Việc cần bạn" in bao.inner_text() and "(lần 1/3)" in bao.inner_text()
    assert bao.get_by_role("button", name="Khoanh ngay").count() == 1

    # Đè sai chỗ ⇒ giữ bản gốc, không nút khoanh
    r = _gui_hong(p, v2, "sai_cho")
    assert r.status == 200 and r.json()["hong"]["nhanh"] == "giu_goc"
    p.wait_for_selector("#st-b4 .st-hong-bao >> text=Đã giữ bản gốc cho video này (lần 1/3).")
    assert p.locator("#st-b4 .st-hong-bao button", has_text="Khoanh ngay").count() == 0

    # /videos có cột hong_* (loại lỗi lần Hỏng gần nhất)
    ds = {v["id"]: v for v in p.evaluate(f"fetch('/api/thay-logo/videos?job_id={jid}').then(r => r.json()).then(d => d.videos)")}
    assert (ds[v1]["hong_lan"], ds[v1]["hong_nhanh"], ds[v1]["hong_loai"]) == (1, "khoanh_lo", "sot_watermark")
    assert (ds[v2]["hong_lan"], ds[v2]["hong_loai"]) == (1, "sai_cho") and ds[v2]["bo_qua_luc"] is not None

    # Bước 3: nhãn Hỏng lần n/3 cho cả video cần khoanh và video giữ gốc
    p.locator('#st-buoc-nav [data-buoc="3"]').click(); p.wait_for_selector("#st-b3 >> text=Còn 1 việc cần bạn")
    b3 = p.locator("#st-b3").inner_text()
    assert "Hỏng lần 1/3: Còn sót logo cũ · khoanh chỗ còn lộ" in b3
    assert "Hỏng lần 1/3: Đè sai chỗ" in b3
    assert loi == []


def test_hong_khoanh_ngay_mo_man_sua(may_chu, trinh_duyet, monkeypatch):  # noqa: F811
    goc, tmp, _ = may_chu
    monkeypatch.setenv(hong_lam_lai.TEN_CO, "bat")
    jid, (v1,) = _them_lo(tmp, "Lô một", [{"tt": "xong"}])
    p, loi = _mo(trinh_duyet, goc)
    p.evaluate(f"TL_STUDIO.chonBo({jid}, 4)"); p.wait_for_selector(f'#st-b4 .st-duyet-the[data-vid="{v1}"]')
    assert _gui_hong(p, v1, "khac").status == 200
    p.locator("#st-b4 .st-hong-bao").get_by_role("button", name="Khoanh ngay").click()
    p.wait_for_function("!document.getElementById('lo-sua').hidden && window.TL_SUA && TL_SUA.trangThai()")
    assert p.locator("#st-b4 .st-hong-bao").count() == 0 and loi == []


def test_hong_co_tat_nhu_cu(may_chu, trinh_duyet, monkeypatch):  # noqa: F811
    goc, tmp, _ = may_chu
    monkeypatch.delenv(hong_lam_lai.TEN_CO, raising=False)
    jid, (v1,) = _them_lo(tmp, "Lô cờ tắt", [{"tt": "xong"}])
    p, loi = _mo(trinh_duyet, goc)
    p.evaluate(f"TL_STUDIO.chonBo({jid}, 4)"); p.wait_for_selector(f'#st-b4 .st-duyet-the[data-vid="{v1}"]')
    assert _gui_hong(p, v1, "sot_watermark").status == 204
    p.wait_for_function(f"!document.querySelector('#st-b4 .st-duyet-the[data-vid=\"{v1}\"] .st-hong-btn')")
    assert p.locator("#st-b4 .st-hong-bao").count() == 0
    v = p.evaluate(f"fetch('/api/thay-logo/videos?job_id={jid}').then(r => r.json()).then(d => d.videos[0])")
    assert v["trang_thai"] == "xong" and not v["hong_lan"] and loi == []
