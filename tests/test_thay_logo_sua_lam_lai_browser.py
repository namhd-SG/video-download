"""Màn Sửa — phần "khoanh xong máy làm lại" (thay-logo-sua-lam-lai.js, plan khoanh-chay-lai §2/§3.7) trên trình duyệt THẬT.

Cờ máy chủ được giả ở phía trình duyệt: `/dai` thật đi qua `page.route` rồi THÊM `ca_theo_logo`/`lam_lai` (cờ bật) hoặc để nguyên
(cờ tắt); `POST /lam-lai` cũng giả (route P2 chưa có ở nhánh này). `POST /khoanh` đi máy chủ thật (trường `logo_so` lạ bị bỏ qua).
Video "B-thay-khong-bam" = `cho_nguoi`, 0 vết (60 khung, 64×96)."""
from __future__ import annotations

import json

from test_thay_logo_lo_browser import _ID, may_chu, trinh_duyet  # noqa: F401  (fixture dùng chung)
from test_thay_logo_sua_browser import _cho_khung, _keo, _post_khoanh
from trinh_duyet_khong_mang import dem_mang_ngoai, mo_trang

TEN = "B-thay-khong-bam"


def _mo(br, goc, gia: dict | None, lam_lai_tra=None, khung=2):
    """`gia` = None ⇒ cờ tắt (/dai thật). Dict ⇒ cờ bật: gia["ca_theo_logo"]/gia["lam_lai"] đọc LÚC mỗi lần /dai được gọi
    (test đổi dict giữa chừng = máy chủ vừa ghi ca). `lam_lai_tra` = (status, body) cho POST /lam-lai."""
    ctx = br.new_context(viewport={"width": 1280, "height": 900})
    p = ctx.new_page()
    loi_js: list[str] = []
    yeu_cau: list = []
    p.on("pageerror", lambda e: loi_js.append(str(e)))
    p.on("request", lambda r: yeu_cau.append(r))

    def dai(route):
        r = route.fetch()
        body = r.json()
        if gia is not None:
            body["ca_theo_logo"] = gia["ca_theo_logo"]
            body["lam_lai"] = gia["lam_lai"]
        route.fulfill(response=r, body=json.dumps(body), headers={**r.headers, "content-type": "application/json"})

    p.route(f"**/videos/{_ID[TEN]}/dai", dai)
    if lam_lai_tra is not None:
        st, b = lam_lai_tra
        p.route(f"**/videos/{_ID[TEN]}/lam-lai", lambda route: route.fulfill(status=st, body=json.dumps(b), content_type="application/json"))
    mo_trang(p, f"{goc}/thay-logo-lo.html?lo={_ID['_job']}&sua={_ID[TEN]}&khung={khung}", dem_mang_ngoai(ctx))
    _cho_khung(p)
    return p, loi_js, yeu_cau


def _luu_mot_o(p, o=(10, 10, 20, 20)):
    _keo(p, "sua-lop-trai", list(o))
    p.locator("#sua-luu").click()
    p.wait_for_function("TL_SUA.trangThai().cho.length === 0")


def test_co_tat_man_sua_y_nhu_cu(may_chu, trinh_duyet):  # noqa: F811
    goc, _ = may_chu
    p, loi_js, yeu_cau = _mo(trinh_duyet, goc, None)
    assert p.locator("#sua-lam-lai").count() == 0
    assert "máy chỉ ghi lại" in p.locator(".sua-buoc").inner_text()
    _luu_mot_o(p)
    p.wait_for_function("TL_SUA.trangThai().daLuu.length === 1")
    assert all("logo_so" not in b for b in _post_khoanh(yeu_cau))
    assert not loi_js


def test_co_bat_gan_so_logo_hoi_khung_2_va_logo_khac(may_chu, trinh_duyet):  # noqa: F811
    goc, _ = may_chu
    gia = {"ca_theo_logo": {}, "lam_lai": None}
    p, loi_js, yeu_cau = _mo(trinh_duyet, goc, gia)
    assert p.locator("#sua-logo-dang").inner_text() == "Đang khoanh: Logo 1"
    assert "2 khung cách nhau ≥1 giây" in p.locator(".sua-buoc").inner_text()
    assert p.locator("#sua-lam-lai-nut").is_disabled()  # chưa khoanh logo nào
    assert p.locator("#sua-lam-lai-ly-do").inner_text() == "Chưa khoanh logo nào."
    assert p.locator("#sua-logo-ds li").all_inner_texts() == ["Logo 1: chưa khoanh khung nào"]

    gia["ca_theo_logo"] = {"0": {"so_ca": 1, "du_2_khung": False}}  # máy chủ ghi ca thứ nhất
    _luu_mot_o(p)
    p.wait_for_function("document.querySelector('#sua-logo-ds li').textContent === 'Logo 1: thêm 1 khung cách ≥1 giây'")
    assert p.locator("#sua-logo-ds li").count() == 1
    assert p.locator("#sua-lam-lai-nut").is_disabled()
    assert p.locator("#sua-lam-lai-ly-do").inner_text() == "Mỗi logo cần 2 khung cách ≥1 giây."
    assert _post_khoanh(yeu_cau)[-1]["logo_so"] == 0

    p.locator("#sua-logo-khac").click()
    assert p.locator("#sua-logo-dang").inner_text() == "Đang khoanh: Logo 2"
    assert p.locator("#sua-logo-ds li").all_inner_texts() == ["Logo 1: thêm 1 khung cách ≥1 giây", "Logo 2: chưa khoanh khung nào"]
    gia["ca_theo_logo"] = {"0": {"so_ca": 2, "du_2_khung": True}, "1": {"so_ca": 1, "du_2_khung": False}}
    p.evaluate("window.scrollTo(0, 0)")  # bấm nút "Logo khác" (thấp) đã cuộn trang ⇒ kéo ngoài khung nhìn sẽ trượt
    _luu_mot_o(p, (30, 40, 20, 20))
    p.wait_for_function("document.querySelector('#sua-logo-ds li').textContent === 'Logo 1: đủ 2 khung'")
    assert _post_khoanh(yeu_cau)[-1]["logo_so"] == 1
    assert p.locator("#sua-logo-ds li").all_inner_texts() == ["Logo 1: đủ 2 khung", "Logo 2: thêm 1 khung cách ≥1 giây"]
    assert p.locator("#sua-lam-lai-nut").is_disabled()  # còn logo 2 thiếu khung ⇒ chưa cho làm lại
    assert not loi_js


def test_logo_khac_rong_khoa_nut_va_bam_khong_gui(may_chu, trinh_duyet):  # noqa: F811
    """ĐP-1f 02/12: bấm "Logo khác" khi logo mới chưa có khung ⇒ danh sách có dòng logo rỗng, nút Làm lại disabled THẬT + dòng lý do,
    bấm ép (force) cũng không gửi POST /lam-lai."""
    goc, _ = may_chu
    gia = {"ca_theo_logo": {"0": {"so_ca": 2, "du_2_khung": True}}, "lam_lai": None}
    p, loi_js, yeu_cau = _mo(trinh_duyet, goc, gia, lam_lai_tra=(202, {"lam_lai": {"trang_thai": "cho", "ly_do": None}}))
    nut = p.locator("#sua-lam-lai-nut")
    assert nut.is_enabled() and p.locator("#sua-lam-lai-ly-do").inner_text() == ""
    p.locator("#sua-logo-khac").click()
    assert p.locator("#sua-logo-dang").inner_text() == "Đang khoanh: Logo 2"
    assert p.locator("#sua-logo-ds li").all_inner_texts() == ["Logo 1: đủ 2 khung", "Logo 2: chưa khoanh khung nào"]
    assert nut.get_attribute("disabled") is not None
    assert p.locator("#sua-lam-lai-ly-do").inner_text() == "Mỗi logo cần 2 khung cách ≥1 giây."
    nut.click(force=True)
    p.evaluate("document.getElementById('sua-lam-lai-nut').click()")
    # Chặn kép: kể cả khi ai đó gỡ disabled (DOM sửa tay), hàm gửi vẫn tự kiểm đủ khung và không gửi.
    p.evaluate("(() => { const b = document.getElementById('sua-lam-lai-nut'); b.disabled = false; b.click(); })()")
    p.wait_for_timeout(300)
    assert not [r for r in yeu_cau if r.method == "POST" and r.url.endswith("/lam-lai")]
    assert p.locator("#sua-lam-lai-trang").inner_text() == ""
    assert not loi_js


def test_bo_logo_rong_chi_o_giao_dien(may_chu, trinh_duyet):  # noqa: F811
    """ĐP-1f 02/12: "Bỏ logo này" chỉ hiện khi logo đang chọn có 0 khung; bấm ⇒ về logo cũ, nút Làm lại mở lại, không gọi API.
    Logo đã có khung ⇒ nút ẩn."""
    goc, _ = may_chu
    gia = {"ca_theo_logo": {"0": {"so_ca": 2, "du_2_khung": True}}, "lam_lai": None}
    p, loi_js, yeu_cau = _mo(trinh_duyet, goc, gia)
    bo = p.locator("#sua-logo-bo")
    assert bo.is_hidden()  # Logo 1 đã có khung ⇒ không bỏ ở màn này
    p.locator("#sua-logo-khac").click()
    assert bo.is_visible() and bo.inner_text() == "Bỏ logo này"
    assert p.locator("#sua-lam-lai-nut").is_disabled()
    so_req = len(yeu_cau)
    bo.click()
    assert p.locator("#sua-logo-dang").inner_text() == "Đang khoanh: Logo 1"
    assert p.locator("#sua-logo-ds li").all_inner_texts() == ["Logo 1: đủ 2 khung"]
    assert bo.is_hidden() and p.locator("#sua-lam-lai-nut").is_enabled()
    p.wait_for_timeout(200)
    assert not [r for r in yeu_cau[so_req:] if r.method != "GET"]  # chỉ xoá ở giao diện
    assert not loi_js


def test_mo_lai_tiep_logo_con_thieu_khung(may_chu, trinh_duyet):  # noqa: F811
    goc, _ = may_chu
    gia = {"ca_theo_logo": {"0": {"so_ca": 2, "du_2_khung": True}, "1": {"so_ca": 1, "du_2_khung": False}}, "lam_lai": None}
    p, loi_js, _ = _mo(trinh_duyet, goc, gia)
    assert p.locator("#sua-logo-dang").inner_text() == "Đang khoanh: Logo 2"
    assert not loi_js


def test_du_khung_bam_lam_lai_roi_khoa_luu(may_chu, trinh_duyet):  # noqa: F811
    goc, _ = may_chu
    gia = {"ca_theo_logo": {"0": {"so_ca": 2, "du_2_khung": True}}, "lam_lai": None}
    p, loi_js, yeu_cau = _mo(trinh_duyet, goc, gia, lam_lai_tra=(202, {"lam_lai": {"trang_thai": "cho", "ly_do": None}}))
    nut = p.locator("#sua-lam-lai-nut")
    assert nut.is_enabled()
    _keo(p, "sua-lop-trai", [5, 5, 10, 10])  # còn ô chưa lưu ⇒ khoá nút làm lại
    assert nut.is_disabled()
    p.keyboard.press("Escape")
    assert nut.is_enabled()
    nut.click()
    p.wait_for_function("document.getElementById('sua-lam-lai-trang').textContent === 'Đã ghi, chờ máy làm lại'")
    assert [r for r in yeu_cau if r.method == "POST" and r.url.endswith("/lam-lai")]
    assert nut.is_disabled() and p.locator("#sua-logo-khac").is_disabled()
    p.evaluate("window.scrollTo(0, 0)")  # bấm nút Làm lại (thấp) đã cuộn trang ⇒ kéo ở toạ độ ngoài khung nhìn sẽ trượt
    _keo(p, "sua-lop-trai", [5, 5, 10, 10])  # máy đang giữ lượt ⇒ máy chủ từ chối ca mới ⇒ nút Lưu khoá
    assert p.evaluate("TL_SUA.trangThai().cho.length") == 1  # ô đã vẽ thật — khoá do lượt làm lại, không do thiếu ô
    assert p.locator("#sua-luu").is_disabled()
    assert not loi_js


def test_lam_lai_409_hien_loi_may_chu(may_chu, trinh_duyet):  # noqa: F811
    goc, _ = may_chu
    gia = {"ca_theo_logo": {"0": {"so_ca": 2, "du_2_khung": True}}, "lam_lai": None}
    p, loi_js, _ = _mo(trinh_duyet, goc, gia, lam_lai_tra=(409, {"detail": "logo 1: khoanh thêm 1 khung khác"}))
    p.locator("#sua-lam-lai-nut").click()
    p.wait_for_function("document.getElementById('sua-lam-lai-trang').textContent === 'logo 1: khoanh thêm 1 khung khác'")
    assert p.locator("#sua-lam-lai-nut").is_enabled()  # 409 không khoá: người khoanh thêm rồi bấm lại
    assert not loi_js


def test_dang_lam_lai_khi_mo_man(may_chu, trinh_duyet):  # noqa: F811
    goc, _ = may_chu
    gia = {"ca_theo_logo": {"0": {"so_ca": 2, "du_2_khung": True}}, "lam_lai": {"trang_thai": "dang", "ly_do": None}}
    p, loi_js, _ = _mo(trinh_duyet, goc, gia)
    assert p.locator("#sua-lam-lai-trang").inner_text() == "Máy đang làm lại"
    assert p.locator("#sua-lam-lai-nut").is_disabled()
    assert not loi_js


def test_nhac_studio_theo_luot_lam_lai(may_chu, trinh_duyet):  # noqa: F811
    goc, _ = may_chu
    p, loi_js, _ = _mo(trinh_duyet, goc, None)
    kq = p.evaluate("""[
        TL_LAM_LAI.nhacStudio({id: 1}, 3),
        TL_LAM_LAI.nhacStudio({id: 1, lam_lai: null}, 0),
        TL_LAM_LAI.nhacStudio({id: 1, lam_lai: null}, 2),
        TL_LAM_LAI.nhacStudio({id: 1, lam_lai: {trang_thai: 'truot'}}, 2),
        TL_LAM_LAI.nhacStudio({id: 1, lam_lai: {trang_thai: 'dang'}}, 0),
    ]""")
    assert kq == [None, None, "Đã khoanh · mở Khoanh để làm lại", "Chưa làm được · logo mờ hoặc khoanh lệch", "Máy đang làm lại"]
    for chu in kq[2:]:
        assert len(chu.replace("·", " ").replace(",", " ").split()) <= 8  # nhãn ≤8 từ
    assert not loi_js
