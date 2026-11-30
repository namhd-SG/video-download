"""Worker pha 2 gom họ (plan 261130 §P1): chờ đủ kết quả agy cả lượt rồi bơm box họ; quá trần chờ thì chạy với phần đã có; video lẻ như cũ.
Không chạy tiến trình con thật: `_chay_con` bị thay bằng bản ghi lại box mỗi video nhận."""
import time

import pytest

pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

from tiktok_music_downloader.thay_logo import hang_doi, hoc_mau_agy  # noqa: E402
from tiktok_music_downloader.thay_logo.box_moi import BoxMoi  # noqa: E402
from web import thay_logo_worker as tw  # noqa: E402

FPS, W, H, N = 30.0, 1000, 1000, 360
A, B = (100, 100, 100, 100), (600, 200, 100, 100)
# lịch chung của họ; mỗi video chỉ thấy vài hit (v1 thấy đoạn A 2 hit + B; v2 thấy A 1 hit + B ⇒ đoạn A họ = 3 hit / 2 video)
HIT = {
    "v1": [(2.0, A), (2.4, A), (6.0, B)],
    "v2": [(2.2, A), (6.4, B)],
    "le": [(2.0, B), (6.0, A)],  # lịch khác hẳn, cùng thời lượng/fps ⇒ không vào họ
}


class _KetQua:
    """Giả hộp thư: video có trong `co` ⇒ đã có kết quả agy."""
    def __init__(self):
        self.co = set()

    def doc_ket_qua(self, vid, luot=1):
        return {"items": []} if vid in self.co else None


@pytest.fixture
def w(tmp_path, monkeypatch):
    wk = tw.ThayLogoWorker(tmp_path / "log.db", tmp_path / "jobs.db", tmp_path / "data", tai_ve=lambda n, d: None,
                           tai_len=lambda p, j: "x", ffmpeg="ffmpeg", nghi_giay=0.01)
    wk.hop = _KetQua()
    wk.da_chay = {}  # id dòng -> box nhận được
    monkeypatch.setattr(wk, "_chay_con", lambda conn, r, ts, boxes, mk: (wk.da_chay.update({r["id"]: boxes}),
                                                                         hang_doi.dat(conn, r["id"], "xong")))
    goc = tmp_path / "goc.mp4"
    goc.write_bytes(b"x")
    wk.goc = goc
    wk.ten = {}  # id dòng -> tên video trong HIT

    def doc(ts, hop, vid):
        return [BoxMoi(round(t * FPS), *b) for t, b in HIT[wk.ten[vid]]], None
    monkeypatch.setattr(hoc_mau_agy, "doc_ket_qua", doc)
    return wk


def _tao_luot(w, ten_video, tuoi_giay=0.0, trang_thai="cho_agy"):
    """Một lượt (job_id) gồm các video; mỗi video ở `cho_agy` (đã gửi cách đây tuoi_giay) hoặc `cho`."""
    conn = w._mo()
    try:
        j = hang_doi.tao_job(conn, "a@x", [{"kieu": "drive", "file_id": n} for n in ten_video])
        ids = [r[0] for r in conn.execute("SELECT id FROM tl_job_video WHERE job_id=? ORDER BY id", (j,))]
        for i, n in zip(ids, ten_video):
            w.ten[i] = n
            hang_doi.dat(conn, i, trang_thai, duong_dan_goc=str(w.goc), thong_so='{"fps": 30.0, "so_khung": 360, "rong": 1000, "cao": 1000, "n": 4}',
                         **({"cho_agy_tu": time.time() - tuoi_giay} if trang_thai == "cho_agy" else {}))
        return ids
    finally:
        conn.close()


def _chay(w):
    conn = w._mo()
    try:
        return w._pha_2(conn)
    finally:
        conn.close()


def _them_o_cho_a(boxes):
    return sorted(b.khung for b in boxes if (b.x, b.y) == A[:2])


def test_du_ket_qua_ca_luot_thi_bom_box_ho(w):
    v1, v2 = _tao_luot(w, ["v1", "v2"])
    w.hop.co |= {v1, v2}
    assert _chay(w) == "da_xu_ly" and _chay(w) == "da_xu_ly"
    # v2 chỉ thấy A@2.2 ⇒ nhận thêm A@2.0 và A@2.4 từ v1; v1 nhận A@2.2 từ v2 — video chạy sau vẫn nhận dù v1 đã xong (cache theo lượt)
    assert _them_o_cho_a(w.da_chay[v2]) == [round(2.0 * FPS), round(2.2 * FPS), round(2.4 * FPS)]
    assert _them_o_cho_a(w.da_chay[v1]) == [round(2.0 * FPS), round(2.2 * FPS), round(2.4 * FPS)]
    assert all(b.nguon == "agy" for b in w.da_chay[v2])
    assert w._bom_ho == {}  # cache dọn khi dòng cuối rời cho_agy


def test_thieu_ket_qua_chua_qua_tran_thi_cho(w):
    v1, v2 = _tao_luot(w, ["v1", "v2"], tuoi_giay=60)
    w.hop.co.add(v1)  # v2 chưa về
    assert _chay(w) == "ranh" and w.da_chay == {}
    w.hop.co.add(v2)  # v2 về ⇒ chạy
    assert _chay(w) == "da_xu_ly"


def test_anh_em_chua_gui_cho_thi_cung_cho(w):
    v1, = _tao_luot(w, ["v1"])
    conn = w._mo()
    conn.execute("INSERT INTO tl_job_video (job_id, nguon, cap_nhat_luc) SELECT job_id, nguon, cap_nhat_luc FROM tl_job_video WHERE id=?", (v1,))
    conn.commit()
    conn.close()
    w.hop.co.add(v1)
    assert _chay(w) == "ranh"  # anh em còn `cho` và pha 1 còn gửi được ⇒ chờ


def test_anh_em_cho_nhung_hang_agy_day_thi_khong_chet_cho(w, monkeypatch):
    v1, = _tao_luot(w, ["v1"])
    conn = w._mo()
    conn.execute("INSERT INTO tl_job_video (job_id, nguon, cap_nhat_luc) SELECT job_id, nguon, cap_nhat_luc FROM tl_job_video WHERE id=?", (v1,))
    conn.commit()
    conn.close()
    monkeypatch.setattr(tw, "TRAN_CHO_AGY", 1)  # hàng cho_agy đã đầy ⇒ pha 1 không gửi thêm được ⇒ không chờ video `cho`
    w.hop.co.add(v1)
    assert _chay(w) == "da_xu_ly"


def test_qua_tran_cho_thi_chay_voi_cai_da_co(w):
    v1, v2 = _tao_luot(w, ["v1", "v2"], tuoi_giay=tw.TRAN_CHO_HO_GIAY + 5)
    w.hop.co.add(v1)  # v2 vẫn chưa về sau trần
    assert _chay(w) == "da_xu_ly"
    assert list(w.da_chay) == [v1]
    assert _them_o_cho_a(w.da_chay[v1]) == [round(2.0 * FPS), round(2.4 * FPS)]  # chỉ box của chính nó (họ chỉ có 1 video có kết quả)


def test_video_le_trong_luot_khong_vao_ho_nhu_cu(w):
    v1, v2, le = _tao_luot(w, ["v1", "v2", "le"])
    w.hop.co |= {v1, v2, le}
    for _ in range(3):
        assert _chay(w) == "da_xu_ly"
    assert w.da_chay[le] == [BoxMoi(round(t * FPS), *b) for t, b in HIT["le"]]  # y nguyên, không bơm gì
    assert len(w.da_chay[v2]) > len(HIT["v2"])


def test_luot_mot_video_chay_ngay_nhu_cu(w):
    v1, = _tao_luot(w, ["v1"])
    w.hop.co.add(v1)
    assert _chay(w) == "da_xu_ly"
    assert w.da_chay[v1] == [BoxMoi(round(t * FPS), *b) for t, b in HIT["v1"]]
