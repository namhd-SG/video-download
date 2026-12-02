"""Kiểm trình duyệt thật (Chromium, chặn mạng ngoài) cho Thay Logo Studio GĐ1 (M01–M09, light + dark).

Đặt biến môi trường `STUDIO_ANH_DIR` để lưu ảnh chụp M01–M09 (light & dark); mặc định bỏ qua chụp."""
from __future__ import annotations

import os, socket, tempfile, threading, time
from pathlib import Path

import pytest
from drive_gia_thay_logo import DriveGiaTL
from trinh_duyet_khong_mang import ARGS_CHAN_MANG, dem_mang_ngoai, mo_trang

from tiktok_music_downloader.thay_logo import hang_doi, nhat_ky
from web import app as app_mod

from studio_seed_thay_logo import _PNG_1PX, NGUOI, VIDEO_THAT, _seed_video, _them_lo  # noqa: E402

# 4 video thư viện thêm (ngoài Clip 1–2 dùng cho bước tạo lô) để lô "Cần bạn" hiện tên thật thay vì "không còn trong thư viện".
TEN_LO_CAN_BAN = ["Clip 3", "Clip 4", "Clip 5", "Clip 6"]
ID_LO_CAN_BAN = [f"DRIVEFILE{i}23456" for i in range(3, 7)]


def _bia() -> bytes:
    """Ảnh bìa: khung thật của STUDIO_VIDEO_THAT (chỉ khi chụp ảnh soát), không thì PNG 1px."""
    if not VIDEO_THAT:
        return _PNG_1PX
    import cv2
    c = cv2.VideoCapture(VIDEO_THAT); c.set(cv2.CAP_PROP_POS_FRAMES, 30); ok, f = c.read(); c.release()
    return cv2.imencode(".png", cv2.resize(f, (180, int(f.shape[0] * 180 / f.shape[1]))))[1].tobytes() if ok else _PNG_1PX


@pytest.fixture
def may_chu():
    import uvicorn
    from tiktok_music_downloader.watermark import find_ffmpeg
    from web import models
    from web.auth import require_user
    if find_ffmpeg() is None:
        pytest.skip("không có ffmpeg")
    tmp = Path(tempfile.mkdtemp(prefix="videodl-studio-"))
    models.init_db(tmp / "jobs.db")
    jt = models.create_job(tmp / "jobs.db", "https://x/a", 6, NGUOI, nen_tang="tiktok")  # thư viện thật của NGUOI (POST /jobs kiểm quyền)
    for i in range(1, 7):
        models.record_video(tmp / "jobs.db", jt, f"v{i}", f"https://x/{i}", title=f"Clip {i}", drive_file_id=f"DRIVEFILE{i}23456")
    conn = nhat_ky.mo(tmp / "thay_logo_log.db")
    hang_doi.khoi_tao(conn); conn.close()
    drive_gia = DriveGiaTL(); drive_gia.them_file("DRIVEFILE123456", "Video mau.mp4")
    cu = {k: getattr(app_mod, k) for k in ("DATA_DIR", "DB_PATH", "COOKIES_DIR", "worker_thay_logo")}
    app_mod.DATA_DIR, app_mod.DB_PATH, app_mod.COOKIES_DIR = tmp, tmp / "jobs.db", tmp / "cookies"
    start, stop = app_mod.worker.start, app_mod.worker.stop
    app_mod.worker.start = app_mod.worker.stop = lambda: None
    app_mod.app.dependency_overrides[require_user] = lambda: NGUOI
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0)); port = so.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app_mod.app, host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True); t.start()
    while not server.started:
        time.sleep(0.05)
    app_mod.worker_thay_logo = object()  # SAU lifespan (lifespan gán lại None): /tinh-nang báo thay_logo_bat=True
    yield f"http://127.0.0.1:{port}", tmp, drive_gia
    server.should_exit = True; t.join(timeout=5)
    app_mod.app.dependency_overrides.pop(require_user, None)
    app_mod.worker.start, app_mod.worker.stop = start, stop
    for k, v in cu.items():
        setattr(app_mod, k, v)


@pytest.fixture
def trinh_duyet():
    pw = pytest.importorskip("playwright.sync_api").sync_playwright().start()
    try:
        br = pw.chromium.launch(args=ARGS_CHAN_MANG)
    except Exception as exc:  # noqa: BLE001
        pw.stop(); pytest.skip(f"không mở được Chromium: {exc}")
    yield br
    br.close(); pw.stop()


def _mo(br, goc, query=""):
    ctx = br.new_context(viewport={"width": 1366, "height": 900})
    p = ctx.new_page()
    loi = []
    p.on("pageerror", lambda e: loi.append(f"pageerror: {e}"))
    # Font Google bị chặn mạng ngoài trong test (ARGS_CHAN_MANG) ⇒ ERR_NAME_NOT_RESOLVED không phải lỗi trang.
    p.on("console", lambda m: loi.append(f"console: {m.text}")
         if m.type == "error" and "Failed to load resource" not in m.text else None)
    # Lỗi tải tài nguyên ghi kèm URL (console chỉ nói "404" không rõ file nào); bỏ host ngoài bị chặn (font).
    p.on("response", lambda r: loi.append(f"http {r.status}: {r.url}") if r.status >= 400 and "127.0.0.1" in r.url else None)
    bia = _bia()
    p.route("**/thumbs/*", lambda r: r.fulfill(status=200, content_type="image/png", body=bia))  # bìa video thư viện giả
    p.route("**/api/thay-logo/logo.png", lambda r: r.fulfill(status=200, content_type="image/png", body=_PNG_1PX))
    p.route("**/api/thay-logo/tai-len/bat", lambda r: r.fulfill(status=200, json={"bat": True}))
    p.route("**/api/thay-logo/tai-len/cua-toi", lambda r: r.fulfill(status=200, json={"phien": []}))
    mo_trang(p, f"{goc}/thay-logo.html{query}", dem_mang_ngoai(ctx))
    p.wait_for_function("window.TL_STUDIO && TL_STUDIO.S.taiXongDau")
    return p, loi


def _chup(p, ma: str):
    d = os.environ.get("STUDIO_ANH_DIR")
    if not d:
        return
    Path(d).mkdir(parents=True, exist_ok=True)
    for theme in ("light", "dark"):
        p.evaluate(f"document.documentElement.setAttribute('data-theme', '{theme}')")
        p.wait_for_timeout(120)
        p.screenshot(path=str(Path(d) / f"{ma}-{theme}.png"), full_page=True)
    p.evaluate("document.documentElement.setAttribute('data-theme', 'light')")


def test_luong_studio_m01_den_m09(may_chu, trinh_duyet):
    goc, tmp, _ = may_chu
    # M01 rỗng + tạo lô -> M03 -> poll đổi đếm
    p, loi = _mo(trinh_duyet, goc)
    assert "Chưa có bộ nào" in p.locator("#st-cot-bo").inner_text() and not p.locator("#st-b1").is_hidden()
    _chup(p, "M01")
    # Tạo lô qua POST /api/thay-logo/jobs THẬT (thư viện thật trong jobs.db) — không giả lập route.
    p.get_by_role("tab", name="Thư viện của bạn").click()
    for cb in p.locator('#tl-tab-thu-vien input[type="checkbox"]').all()[:2]:  # Clip 1–2; Clip 3–6 dành cho lô "Cần bạn"
        cb.check()
    p.locator("#tl-tao").click(); p.wait_for_function("TL_STUDIO.S.jobId && TL_STUDIO.S.videos.length === 2")
    jid_moi = p.evaluate("TL_STUDIO.S.jobId")
    conn = nhat_ky.mo(tmp / "thay_logo_log.db")
    v1, v2 = [r[0] for r in conn.execute("SELECT id FROM tl_job_video WHERE job_id=? ORDER BY id", (jid_moi,))]
    _seed_video(conn, tmp, v1, "dang_chay"); _seed_video(conn, tmp, v2, "xong")
    p.evaluate("TL_STUDIO.taiLai()"); p.wait_for_selector("#st-b2 >> text=1 / 2"); _chup(p, "M03")
    _seed_video(conn, tmp, v1, "xong")
    conn.execute("UPDATE tl_job SET thu_muc_ra_id='DRIVEFOLDER01' WHERE id=?", (jid_moi,)); conn.commit(); conn.close()  # như worker tải lên
    p.evaluate("TL_STUDIO.taiLai()"); p.wait_for_selector("#st-b4 >> text=2 chờ duyệt")
    p.locator("#st-nut-moi").click(); p.wait_for_function("!document.getElementById('st-b1').hidden"); _chup(p, "M02"); p.locator("#st-huy-tao").click()
    # M04 + M05: cho_nguoi, Bỏ qua + Hoàn tác, Khoanh mở màn Sửa
    j4, vids4 = _them_lo(tmp, "Lô cần bạn", [
        {"tt": "cho_nguoi", "so_box": 2, "ly_do": "1/2 watermark: [cụm 1] nhảy loạn"},
        {"tt": "cho_nguoi", "so_box": 0, "ly_do": "không có box mồi nào dùng được"},
        {"tt": "loi"}, {"tt": "xong", "can_soi": True},
    ], file_ids=ID_LO_CAN_BAN)
    p.evaluate(f"TL_STUDIO.chonBo({j4})"); p.wait_for_selector("#st-b3 >> text=Còn 2 việc cần bạn")
    b3 = p.locator("#st-b3").inner_text()
    assert all(s in b3 for s in ("Chưa chắc chỗ logo", "Không thấy logo", "Không làm được · giữ bản gốc"))
    assert "watermark" not in b3.lower() and "cụm" not in b3.lower()
    assert all(t in b3 for t in TEN_LO_CAN_BAN[:3]) and "không còn trong thư viện" not in b3  # tên thật từ thư viện
    _chup(p, "M04")
    p.locator(f'#st-b3 [data-vid="{vids4[1]}"] >> text=Bỏ qua').click(); p.wait_for_selector("#st-b3 >> text=Còn 1 việc cần bạn")
    p.locator(f'#st-b3 [data-vid="{vids4[1]}"] >> text=Hoàn tác').click(); p.wait_for_selector("#st-b3 >> text=Còn 2 việc cần bạn")
    p.locator(f'#st-b3 [data-vid="{vids4[0]}"] >> text=Khoanh').click()
    p.wait_for_function("!document.getElementById('lo-sua').hidden && window.TL_SUA && TL_SUA.trangThai()")
    p.wait_for_function("(a => a && a.complete && a.naturalWidth > 0)(document.getElementById('sua-anh'))")  # khung /khung-tai tải xong
    _chup(p, "M05"); assert loi == []
    # M06 + M07 + M08 (Đạt cả lô -> Drive) + M09 (Máy xem chậm)
    p2, loi2 = _mo(trinh_duyet, goc, f"?luot={j4}")
    p2.locator('#st-buoc-nav [data-buoc="4"]').click(); p2.wait_for_selector("#st-b4 >> text=Duyệt tất cả"); _chup(p2, "M07")
    p2.evaluate(f"TL_STUDIO.chonBo({jid_moi}, 4)"); p2.wait_for_selector("#st-b4 >> text=2 chờ duyệt"); _chup(p2, "M06")
    p2.get_by_role("button", name="Duyệt tất cả").click()
    p2.wait_for_selector("#st-b4 >> text=Đã lưu 2 video vào Drive")
    assert p2.locator('#st-b4 a:has-text("Mở thư mục Drive")').count() == 1; _chup(p2, "M08")
    j9, _ = _them_lo(tmp, "Lô chậm", [{"tt": "dang_chay", "cham": True}])
    p2.evaluate(f"TL_STUDIO.chonBo({j9})"); p2.wait_for_selector("#st-cham >> text=Máy xem chậm"); _chup(p2, "M09")
    assert loi2 == []


def test_loi_409_va_403_hien_cau_ngan(may_chu, trinh_duyet):
    goc, _, _ = may_chu
    p, _ = _mo(trinh_duyet, goc)
    p.route("**/videos?limit=100", lambda r: r.fulfill(status=200, json={"videos": [{"video_id": "v1", "title": "Clip 1", "drive_file_id": "DRIVEFILE123456"}]}))
    ma = [409, 403]
    p.route("**/api/thay-logo/jobs", lambda r: r.fulfill(status=ma.pop(0), json={"detail": ""}))
    p.reload(); p.wait_for_function("window.TL_STUDIO && TL_STUDIO.S.taiXongDau")
    p.get_by_role("tab", name="Thư viện của bạn").click()
    p.locator('#tl-tab-thu-vien input[type="checkbox"]').first.check()
    for _ in range(2):
        p.locator("#tl-tao").click()
        p.wait_for_function("document.getElementById('tl-loi').textContent.length > 0")
        assert 5 <= len(p.locator("#tl-loi").inner_text()) <= 100
