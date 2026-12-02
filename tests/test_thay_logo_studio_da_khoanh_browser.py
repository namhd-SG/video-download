"""Studio: video "Cần bạn" đã có chỗ khoanh còn chờ (tl_ca_khoanh 'cho') ⇒ nhắc "Đã ghi khoanh · chưa tự sửa lại", không hứa máy sẽ làm lại.

Nền (ĐP-91 02/12): POST /khoanh hiện chỉ ghi ca, chưa có máy chạy lại (plan 261202-1120-khoanh-chay-lai) ⇒ nhãn phải nói thật.
ĐỘT BIẾN: bỏ nhánh `caCho` trong thay-logo-studio-viec-can-ban.js ⇒ ĐỎ."""
from __future__ import annotations

from studio_seed_thay_logo import NGUOI, _them_lo
from test_thay_logo_studio_browser import _mo, may_chu, trinh_duyet  # noqa: F401 (fixture)

from tiktok_music_downloader.thay_logo import khoanh, nhat_ky


def test_video_da_khoanh_nhac_cho_may_lam_lai(may_chu, trinh_duyet):  # noqa: F811
    goc, tmp, _ = may_chu
    jid, vids = _them_lo(tmp, "Lô đã khoanh", [{"tt": "cho_nguoi", "so_box": 1}, {"tt": "cho_nguoi", "so_box": 1}])
    conn = nhat_ky.mo(tmp / "thay_logo_log.db")
    log_id = conn.execute("SELECT video_log_id FROM tl_job_video WHERE id=?", (vids[0],)).fetchone()[0]
    khoanh.ghi_ca(conn, video_log_id=log_id, job_video_id=vids[0], member=NGUOI, khung=5, vung=(10, 50, 30, 12),
                  mau_loi="may_khong_thay", chan_cu=None, box_may=None)
    conn.close()
    p, loi = _mo(trinh_duyet, goc, f"?luot={jid}")
    p.wait_for_selector(f'#st-b3 [data-vid="{vids[0]}"] >> text=Đã ghi khoanh · chưa tự sửa lại')
    assert "Đã ghi" not in p.locator(f'#st-b3 [data-vid="{vids[1]}"]').inner_text()  # video chưa khoanh giữ lời nhắc cũ
    assert loi == []
