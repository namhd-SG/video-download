"""Xử lý trọn một video: nhật ký đủ trường, ảnh soi + track lưu, `cho_nguoi` không ghi file ra, lỗi được ghi rồi ném lại."""
import pytest

cv2 = pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless (chưa có trong deps chính tới bước tích hợp)")

from thay_logo_tong_hop import tao_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import nhat_ky, xu_ly_video  # noqa: E402
from tiktok_music_downloader.watermark import find_ffmpeg  # noqa: E402

FFMPEG = find_ffmpeg()
pytestmark = pytest.mark.skipif(FFMPEG is None, reason="không tìm thấy ffmpeg")


@pytest.fixture(scope="module")
def clip_file(tmp_path_factory):
    d = tmp_path_factory.mktemp("xl")
    clip = tao_clip(n=40)
    p = d / "goc.mp4"
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(40):
        out.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    out.release()
    return clip, p


def test_render_ghi_file_ra_va_nhat_ky_day_du(clip_file, tmp_path):
    clip, p = clip_file
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / "ra.mp4"), conn, tmp_path / "f",
                           nguon_video="drive:x", ffmpeg=FFMPEG, job_id=3, token_agy=19000, man_ket_agy=False)
    assert kq["trang_thai"] == "render" and kq["dau_ra"] and (tmp_path / "ra.mp4").exists()
    v = dict(conn.execute("SELECT * FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone())
    assert (v["trang_thai"], v["job_id"], v["token_agy"], v["man_ket_agy"], v["kho"], v["so_khung"]) == \
        ("render", 3, 19000, 0, "360x640", 40)
    assert v["giay_xu_ly"] is not None and v["rss_dinh_mb"] > 0 and len(v["sha256_goc"]) == 64
    assert cv2.imread(v["duong_dan_sheet"]) is not None
    assert conn.execute("SELECT count(*) FROM tl_box_moi WHERE video_id=?", (kq["video_log_id"],)).fetchone()[0] == 5
    assert conn.execute("SELECT so_render FROM tl_vet WHERE video_id=?", (kq["video_log_id"],)).fetchone()[0] > 0


def test_cho_nguoi_khong_ghi_file_ra_va_noi_ly_do(clip_file, tmp_path):
    """Chỉ có cụm yếu (box giả 1 box) ⇒ 0 vết render ⇒ `cho_nguoi`, không ghi file ra; cụm yếu nằm ở `tl_vet` là `bo_cum_yeu`, KHÔNG
    vào `vet_bi_bo` (R4a:24) nhưng lý do vẫn nêu nhãn cụm (R5a:16) ⇒ người duyệt biết vì sao."""
    clip, p = clip_file
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(p), [clip.box_gia(5, cum=2)], str(tmp_path / "ra.mp4"), conn, tmp_path / "f",
                           nguon_video="drive:y", ffmpeg=FFMPEG)
    assert (kq["trang_thai"], kq["dau_ra"]) == ("cho_nguoi", None)
    assert "cụm 2" in kq["ly_do"] and kq["vet_bi_bo"] == []
    assert not (tmp_path / "ra.mp4").exists()
    r = conn.execute("SELECT trang_thai, loi_text FROM tl_video WHERE id=?", (kq["video_log_id"],)).fetchone()
    assert r["trang_thai"] == "cho_nguoi" and "cụm 2" in r["loi_text"]  # lý do nằm trong nhật ký cho người duyệt
    assert [x[0] for x in conn.execute("SELECT trang_thai FROM tl_vet WHERE video_id=?", (kq["video_log_id"],))] == ["bo_cum_yeu"]


def _tt_vet(conn, video_id):
    return sorted((x["trang_thai"], x["so_render"]) for x in conn.execute(
        "SELECT trang_thai, so_render FROM tl_vet WHERE video_id=?", (video_id,)))


def test_cum_yeu_bi_bo_qua_cum_that_van_render_va_nhat_ky_giu_cum_yeu(clip_file, tmp_path):
    """Hợp đồng sửa-4-lỗi (R4a:19, thay hợp đồng 03_9 cũ "một cụm bị bỏ ⇒ cả video chờ người"): một cụm thật + một cụm yếu 1 box ⇒ video
    `render` từ cụm thật; cụm yếu không đè (so_render 0) nhưng KHÔNG rơi im lặng: dòng `tl_vet` `bo_cum_yeu` còn trong nhật ký."""
    clip, p = clip_file
    conn = nhat_ky.mo(tmp_path / "log.db")
    boxes = clip.box_moi(khung=(5, 12, 20, 28, 35), cum=1) + [clip.box_gia(8, cum=2)]
    kq = xu_ly_video.xu_ly(str(p), boxes, str(tmp_path / "ra.mp4"), conn, tmp_path / "f", nguon_video="drive:w", ffmpeg=FFMPEG)
    assert kq["trang_thai"] == "render" and kq["dau_ra"] and (tmp_path / "ra.mp4").exists()
    assert kq["vet_bi_bo"] == [] and kq["nhay"][0]["pct_nhay"] <= 2
    tt = _tt_vet(conn, kq["video_log_id"])
    assert ("bo_cum_yeu", 0) in tt and any(t == "render" and n > 0 for t, n in tt)


def test_goi_lai_voi_box_bo_sung_render_mot_luot_voi_hop_mat_na(clip_file, tmp_path):
    """API cho vòng kiểm: lượt 1 chỉ có box giả (cho_nguoi, vết `bo_cum_yeu`); lượt 2 đưa box thật + vet_cu ⇒ vết mới render, vết cũ
    (giả) vẫn được ghi `bo_cum_yeu` vào nhật ký, không rơi mất."""
    from tiktok_music_downloader.thay_logo import duong_ong
    from tiktok_music_downloader.thay_logo.nguon_khung import NguonKhungVideo
    clip, p = clip_file
    luot1 = duong_ong.xu_ly_video(NguonKhungVideo(str(p)), [clip.box_gia(8, cum=2)])
    assert luot1.trang_thai == "cho_nguoi" and [v.trang_thai for v in luot1.vet] == ["bo_cum_yeu"]
    conn = nhat_ky.mo(tmp_path / "log.db")
    kq = xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35), cum=1), str(tmp_path / "ra.mp4"), conn,
                           tmp_path / "f", nguon_video="drive:l2", ffmpeg=FFMPEG, vet_cu=luot1.vet)
    assert kq["trang_thai"] == "render" and (tmp_path / "ra.mp4").exists()
    tt = _tt_vet(conn, kq["video_log_id"])
    assert ("bo_cum_yeu", 0) in tt and any(t == "render" and n > 0 for t, n in tt)


def test_loi_duoc_ghi_vao_nhat_ky_roi_nem_lai(clip_file, tmp_path, monkeypatch):
    clip, p = clip_file
    conn = nhat_ky.mo(tmp_path / "log.db")

    def hong(*a, **k):
        raise RuntimeError("ffmpeg rc=1: disk full")
    monkeypatch.setattr(xu_ly_video.render, "render_video", hong)
    with pytest.raises(RuntimeError):
        xu_ly_video.xu_ly(str(p), clip.box_moi(khung=(5, 12, 20, 28, 35)), str(tmp_path / "ra.mp4"), conn, tmp_path / "f",
                          nguon_video="drive:z", ffmpeg=FFMPEG)
    r = conn.execute("SELECT trang_thai, loi_text FROM tl_video").fetchone()
    assert r["trang_thai"] == "loi" and "disk full" in r["loi_text"]


def test_anh_soi_chi_lay_khung_bi_chan_tu_vet_khop_moi(clip_file, tmp_path):
    """Vết trượt khớp mồi sinh toàn khung `hidden_*` rác ⇒ không đưa vào ảnh soi; vết khớp mồi thì có."""
    from tiktok_music_downloader.thay_logo.duong_ong import KetQuaVet, KetQuaVideo
    clip, p = clip_file
    track = [{"frame": i, "state": "hidden_net", "x": 60 + i, "y": 420, "w": 50, "h": 20} for i in range(10)]
    vet = lambda qua: KetQuaVet("cho_nguoi", 3, track=track, khop={"qua_cong": qua})  # noqa: E731
    out = tmp_path / "soi.jpg"
    assert xu_ly_video.tao_anh_soi(str(p), None, KetQuaVideo([vet(False)], 3, 1), out) is None and not out.exists()
    assert xu_ly_video.tao_anh_soi(str(p), None, KetQuaVideo([vet(True)], 3, 1), out) == str(out) and out.exists()
