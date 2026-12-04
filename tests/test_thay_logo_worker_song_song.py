"""Pha nặng chạy song song: số khe (rảnh/bận/cổng chặn), nhặt việc nguyên tử, 1/1 = tuần tự, tắt máy giết MỌI con, trần thời gian riêng từng con.
Tiến trình con GIẢ (script bash) — không cần OpenCV/ffmpeg/Drive."""
import json
import os
import sqlite3
import stat
import threading
import time
from types import SimpleNamespace

import pytest

from tiktok_music_downloader.thay_logo import hang_doi
from web import thay_logo_worker as tw
from web import thay_logo_worker_song_song as ss


@pytest.fixture(autouse=True)
def _sach_env(monkeypatch):
    monkeypatch.delenv(ss.ENV_RANH, raising=False)
    monkeypatch.delenv(ss.ENV_BAN, raising=False)
    monkeypatch.delenv("THAY_LOGO_KHOANH_CHAY_LAI", raising=False)
    for k in ss.ENV_LUONG:
        monkeypatch.delenv(k, raising=False)


# ---------------------------------------------------------------- (a) tính số khe
def test_mac_dinh_la_1_1():
    assert ss.cau_hinh() == (1, 1) and ss.nhieu_khe() is False


@pytest.mark.parametrize("gia_tri,ky_vong", [("4", 4), (" 3 ", 3), ("0", 1), ("-5", 1), ("99", 8), ("8", 8)])
def test_doc_env_kep_1_den_8(monkeypatch, gia_tri, ky_vong):
    monkeypatch.setenv(ss.ENV_RANH, gia_tri)
    assert ss.doc_env(ss.ENV_RANH, 1) == ky_vong


@pytest.mark.parametrize("gia_tri", ["abc", "2.5", "4x"])
def test_doc_env_sai_thi_canh_bao_va_dung_mac_dinh(monkeypatch, caplog, gia_tri):
    monkeypatch.setenv(ss.ENV_BAN, gia_tri)
    with caplog.at_level("WARNING", logger="videodl.thay_logo"):
        assert ss.doc_env(ss.ENV_BAN, 2) == 2
    assert any(ss.ENV_BAN in r.getMessage() for r in caplog.records)


def _gia(tai=False, ram=True):
    return SimpleNamespace(co_job_tai=lambda: tai, ram_du=lambda: ram)


def _may(monkeypatch, free, load1, cpu=10):
    monkeypatch.setattr(ss, "ram_free_pct", lambda: free)
    monkeypatch.setattr(ss.os, "getloadavg", lambda: (load1, 0, 0))
    monkeypatch.setattr(ss.os, "cpu_count", lambda: cpu)


@pytest.fixture
def bon_hai(monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "2")


def test_khe_ranh_la_4(bon_hai, monkeypatch):
    _may(monkeypatch, free=70, load1=1.0)
    assert ss.tinh_so_khe(_gia()) == (4, "ranh")


@pytest.mark.parametrize("free,load1", [(59, 0.1), (70, 5.0), (70, 6.0), (None, 0.1)])
def test_khe_ban_la_2(bon_hai, monkeypatch, free, load1):  # RAM < 60%, hoặc load1 ≥ 0.5 × 10 nhân, hoặc không đo được RAM
    _may(monkeypatch, free=free, load1=load1)
    assert ss.tinh_so_khe(_gia()) == (2, "ban")


def test_khe_ranh_dung_ngay_ngưỡng(bon_hai, monkeypatch):
    _may(monkeypatch, free=60, load1=4.99)
    assert ss.tinh_so_khe(_gia())[0] == 4


def test_cong_chan_thi_0_khe_du_may_ranh(bon_hai, monkeypatch):
    _may(monkeypatch, free=99, load1=0.0)
    assert ss.tinh_so_khe(_gia(tai=True)) == (0, "gate_tai")
    assert ss.tinh_so_khe(_gia(ram=False)) == (0, "gate_ram")


def test_1_1_khong_do_may(monkeypatch):
    monkeypatch.setattr(ss, "may_ranh", lambda: pytest.fail("không được đo máy khi RANH == BAN"))
    assert ss.tinh_so_khe(_gia()) == (1, "co_dinh")


@pytest.mark.parametrize("free,load1,chu", [(59, 0.1, "RAM free 59% < 60%"), (None, 0.1, "không đo được RAM"),
                                             (70, 6.0, "load1 6.00 ≥ 5")])
def test_log_khe_ban_noi_ro_vi_sao(bon_hai, monkeypatch, caplog, free, load1, chu):
    """Tụt khe ⇒ log nói RAM hay load (kèm số). ĐỘT BIẾN: bỏ chi tiết khỏi log ⇒ ĐỎ; (số, lý do) trả về KHÔNG đổi."""
    _may(monkeypatch, free=free, load1=load1)
    w = _gia()
    with caplog.at_level("INFO", logger="videodl.thay_logo"):
        so, ly_do = ss.tinh_so_khe(w)
        ss.ghi_log_khe(w, so, ly_do)
    assert (so, ly_do) == (2, "ban")
    assert any(f"(ban: {chu})" in r.getMessage() for r in caplog.records), [r.getMessage() for r in caplog.records]


def test_log_khe_ranh_khong_kem_chi_tiet(bon_hai, monkeypatch, caplog):
    _may(monkeypatch, free=70, load1=1.0)
    w = _gia()
    with caplog.at_level("INFO", logger="videodl.thay_logo"):
        ss.ghi_log_khe(w, *ss.tinh_so_khe(w))
    assert any(r.getMessage().endswith("= 4 (ranh)") for r in caplog.records)


def test_env_con_1_1_ke_thua_nguyen():
    assert ss.env_con() is None  # một con một mình: không ghim, dùng hết nhân như cũ


def test_env_con_nhieu_khe_ghim_2_nhung_ton_trong_env_may_chu(bon_hai, monkeypatch):
    """ĐỘT BIẾN: ghi đè thay setdefault ⇒ OMP=6 của máy chủ bị mất ⇒ ĐỎ; bỏ một biến khỏi ENV_LUONG ⇒ ĐỎ."""
    monkeypatch.setenv("OMP_NUM_THREADS", "6")
    e = ss.env_con()
    assert (e["OMP_NUM_THREADS"], e["OPENBLAS_NUM_THREADS"], e["VECLIB_MAXIMUM_THREADS"]) == ("6", "2", "2")
    assert e["PATH"] == os.environ["PATH"]  # vẫn kế thừa env còn lại


def test_log_khe_chi_khi_doi(caplog):
    w = SimpleNamespace()
    with caplog.at_level("INFO", logger="videodl.thay_logo"):
        for mon in [(2, "ban"), (2, "ban"), (4, "ranh"), (4, "ranh"), (0, "gate_ram")]:
            ss.ghi_log_khe(w, *mon)
    assert len([r for r in caplog.records if "số khe" in r.getMessage()]) == 3


# ---------------------------------------------------------------- dựng worker với con giả
FAKE = """#!/bin/bash
echo "S $$" >> "$FAKE_LOG"
if [ -n "$FAKE_ENV_LOG" ]; then echo "$OMP_NUM_THREADS,$OPENBLAS_NUM_THREADS,$VECLIB_MAXIMUM_THREADS" >> "$FAKE_ENV_LOG"; fi
if [ -n "$FAKE_PID_DIR" ]; then echo $$ > "$FAKE_PID_DIR/$$.pid"; fi
sleep "${FAKE_SLEEP:-0.4}"
echo "E $$" >> "$FAKE_LOG"
echo '{"trang_thai":"cho_nguoi","video_log_id":null}'
"""


def _jobs_db(tmp_path, running=0):
    p = tmp_path / "jobs.db"
    with sqlite3.connect(p) as c:
        c.execute("CREATE TABLE IF NOT EXISTS jobs (id INTEGER PRIMARY KEY, trang_thai TEXT)")
        c.execute("DELETE FROM jobs")
        c.executemany("INSERT INTO jobs (trang_thai) VALUES (?)", [("running",)] * running)
    return p


@pytest.fixture
def san(tmp_path, monkeypatch):
    script = tmp_path / "con-gia.sh"
    script.write_text(FAKE)
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    log_con = tmp_path / "con.log"
    log_con.write_text("")
    monkeypatch.setenv("FAKE_LOG", str(log_con))
    w = tw.ThayLogoWorker(tmp_path / "log.db", _jobs_db(tmp_path), tmp_path / "data", tai_ve=None, tai_len=None, ffmpeg="ffmpeg",
                          python=str(script), nghi_giay=0.05)
    goc = tmp_path / "goc.mp4"
    goc.write_bytes(b"x")
    monkeypatch.setattr(w, "ram_du", lambda: True)
    monkeypatch.setattr(tw, "_cv", lambda: (SimpleNamespace(doc_ket_qua=lambda ts, hop, vid: ([], None)), None))
    monkeypatch.setattr(w.hop, "doc_ket_qua", lambda vid: {})  # agy đã có kết quả
    gio = [1000.0]
    monkeypatch.setattr(ss, "dong_ho", lambda: gio[0])  # giờ TIÊM: khởi động giữa hai con không phụ thuộc đồng hồ thật
    s = SimpleNamespace(w=w, log=log_con, goc=goc, tmp=tmp_path, gio=gio)

    def nhip(n=1, tien=ss.GIAY_KHOI_DONG_GIUA_CON + 1):  # n nhịp mot_luot, mỗi nhịp cách nhau quá thời gian khởi động
        for _ in range(n):
            gio[0] += tien
            w.mot_luot()
    s.nhip = nhip

    def tao(n):
        conn = w._mo()
        try:
            ids = []
            for _ in range(n):
                j = hang_doi.tao_job(conn, "a@x", [{"kieu": "drive", "file_id": "F"}])
                vid = conn.execute("SELECT id FROM tl_job_video WHERE job_id=?", (j,)).fetchone()[0]
                conn.execute("UPDATE tl_job_video SET trang_thai='cho_agy', cho_agy_tu=?, duong_dan_goc=?, thong_so=? WHERE id=?",
                             (time.time(), str(goc), json.dumps({"so_khung": 30, "fps": 30.0}), vid))
                ids.append(vid)
            conn.commit()
            return ids
        finally:
            conn.close()

    def trang_thai(vid):
        conn = w._mo()
        try:
            return conn.execute("SELECT trang_thai, loi_text FROM tl_job_video WHERE id=?", (vid,)).fetchone()
        finally:
            conn.close()

    def vet():  # (đỉnh đồng thời, số con đã khởi, số con đã kết thúc) từ nhật ký con giả
        dong = dinh = bd = kt = 0
        for dong_log in log_con.read_text().splitlines():
            if dong_log.startswith("S"):
                dong, bd = dong + 1, bd + 1
                dinh = max(dinh, dong)
            elif dong_log.startswith("E"):
                dong, kt = dong - 1, kt + 1
        return dinh, bd, kt
    s.tao, s.trang_thai, s.vet = tao, trang_thai, vet
    yield s
    w.stop(timeout=3)


def _cho(dieu_kien, giay=15.0):
    han = time.time() + giay
    while time.time() < han:
        if dieu_kien():
            return True
        time.sleep(0.05)
    return False


# ---------------------------------------------------------------- cổng chặn ⇒ 0 khe, không mở con (mutation: bỏ từng điều kiện cổng ⇒ ĐỎ)
@pytest.fixture
def song_song_4(monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "4")


def test_job_tai_dang_running_thi_0_khe_va_khong_mo_con(san, song_song_4):
    ids = san.tao(3)
    _jobs_db(san.tmp, running=1)
    assert ss.tinh_so_khe(san.w) == (0, "gate_tai")
    assert san.w.mot_luot() == "nhuong_lane_tai"
    assert san.w._pha_nang(san.w._mo()) == "nhuong_lane_tai"  # nhánh kiểm lại ngay trước khi mở con
    time.sleep(0.3)
    assert san.log.read_text() == ""
    assert all(san.trang_thai(v)["trang_thai"] == "cho_agy" for v in ids)


def _gia_ram(monkeypatch, free, swap_tong=2048, swap_trong=2000):
    def run(cmd, **kw):
        if cmd[0] == "memory_pressure":
            return SimpleNamespace(stdout=f"System-wide memory free percentage: {free}%\n")
        return SimpleNamespace(stdout=f"vm.swapusage: total = {swap_tong}.00M  used = 1.00M  free = {swap_trong}.00M  (encrypted)")
    monkeypatch.setattr(tw.subprocess, "run", run)


def test_ram_free_duoi_30_thi_0_khe_va_khong_mo_con(san, song_song_4, monkeypatch):
    monkeypatch.setattr(san.w, "ram_du", tw.ram_du)  # cổng RAM THẬT (bỏ patch của fixture)
    ids = san.tao(2)
    _gia_ram(monkeypatch, free=25)
    assert ss.tinh_so_khe(san.w) == (0, "gate_ram")
    assert san.w.mot_luot() == "cho_ram"
    time.sleep(0.3)
    assert san.log.read_text() == ""
    assert all(san.trang_thai(v)["trang_thai"] == "cho_agy" for v in ids)


def test_swap_thieu_va_ram_khong_rong_thi_0_khe(san, song_song_4, monkeypatch):
    monkeypatch.setattr(san.w, "ram_du", tw.ram_du)  # cổng RAM thật
    _gia_ram(monkeypatch, free=40, swap_tong=2048, swap_trong=500)  # free 30–60% mà swap trống < 1 GiB
    assert ss.tinh_so_khe(san.w) == (0, "gate_ram")
    _gia_ram(monkeypatch, free=40, swap_tong=2048, swap_trong=2000)
    assert ss.tinh_so_khe(san.w) == (4, "co_dinh")


# ---------------------------------------------------------------- (b) không nhặt trùng
def test_nhan_viec_nguyen_tu_hai_khe_tranh_nhau(san):
    ids = san.tao(40)
    thang, khoa = [], threading.Lock()
    bat_dau = threading.Barrier(4)

    def khe():
        conn = san.w._mo()
        bat_dau.wait()
        for v in ids:
            if ss.nhan_viec(conn, v, "cho_agy", "dang_chay"):
                with khoa:
                    thang.append(v)
        conn.close()
    ts = [threading.Thread(target=khe) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(thang) == sorted(ids)  # mỗi dòng đúng MỘT bên thắng


def test_pha_2_bo_dong_da_bi_khe_khac_lay(san, monkeypatch):
    (vid,) = san.tao(1)
    that = ss.nhan_viec
    monkeypatch.setattr(ss, "nhan_viec", lambda conn, v, tu, sang: (that(conn, v, tu, sang), False)[1])  # ai đó lấy mất trước ta
    assert san.w._pha_2(san.w._mo()) == "ranh"
    time.sleep(0.2)
    assert san.log.read_text() == ""


def test_lam_lai_nhan_viec_nguyen_tu(san):
    from web import thay_logo_lam_lai_worker as lw
    (vid,) = san.tao(1)
    conn = san.w._mo()
    conn.execute("UPDATE tl_job_video SET trang_thai='cho_nguoi', lam_lai_luc=1 WHERE id=?", (vid,))
    conn.commit()
    c2 = san.w._mo()
    r = conn.execute(lw._SQL_NHAT).fetchone()
    assert r is not None
    # hai khe cùng đọc dòng, khe thứ nhất nhận ⇒ khe thứ hai nhận trượt
    sql = "UPDATE tl_job_video SET lam_lai_dang_luc=? WHERE id=? AND lam_lai_dang_luc IS NULL AND lam_lai_xong_luc IS NULL"
    assert conn.execute(sql, (1.0, vid)).rowcount == 1
    conn.commit()
    assert c2.execute(sql, (2.0, vid)).rowcount == 0
    assert c2.execute(lw._SQL_NHAT).fetchone() is None


def test_nhieu_khe_moi_video_chay_dung_mot_lan_va_toi_da_4(san, monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "4")
    monkeypatch.setenv("FAKE_SLEEP", "0.8")
    ids = san.tao(8)
    san.nhip()
    han = time.time() + 20
    while time.time() < han and not all(san.trang_thai(v)["trang_thai"] == "cho_nguoi" for v in ids):
        san.nhip()  # mỗi nhịp mở tối đa một con
        time.sleep(0.05)
    assert _cho(lambda: san.w.cons.so_luong() == 0)
    dinh, bd, kt = san.vet()
    assert bd == kt == 8  # mỗi video đúng một con
    assert 2 <= dinh <= 4


# ---------------------------------------------------------------- (c) 1/1 = tuần tự như cũ
def test_1_1_chay_tai_cho_mot_video_moi_luot(san):
    ids = san.tao(3)
    assert san.w.mot_luot() == "da_xu_ly"
    dinh, bd, kt = san.vet()
    assert (bd, kt) == (1, 1)  # con đã chạy XONG ngay trong lượt (tại chỗ, không thread phụ)
    assert san.w.cons.so_luong() == 0
    assert [san.trang_thai(v)["trang_thai"] for v in ids] == ["cho_nguoi", "cho_agy", "cho_agy"]
    for _ in range(2):
        san.w.mot_luot()
    assert san.vet()[0] == 1 and san.vet()[1:] == (3, 3)


def test_ban_1_ranh_4_nhung_khi_ban_khong_mo_them(san, monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "1")
    monkeypatch.setattr(ss, "may_ranh", lambda: False)  # máy bận ⇒ 1 khe
    monkeypatch.setenv("FAKE_SLEEP", "1.0")
    ids = san.tao(3)
    san.w.mot_luot()
    assert _cho(lambda: san.vet()[1] >= 1)
    san.w.mot_luot()  # con đầu còn chạy, khe = 1 ⇒ không mở thêm (và không giết con đang chạy)
    assert san.vet()[1] == 1
    assert _cho(lambda: san.vet()[2] == 1)


# ---------------------------------------------------------------- (d) tắt máy giết MỌI con
def test_stop_giet_moi_con_va_de_nguyen_dang_chay(san, monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "4")
    monkeypatch.setenv("FAKE_SLEEP", "60")
    pid_dir = san.tmp / "pid"
    pid_dir.mkdir()
    monkeypatch.setenv("FAKE_PID_DIR", str(pid_dir))
    ids = san.tao(3)
    san.nhip(3)
    assert _cho(lambda: len(list(pid_dir.glob("*.pid"))) == 3)
    pids = [int(p.stem) for p in pid_dir.glob("*.pid")]
    t = time.time()
    san.w.stop(timeout=5)
    assert time.time() - t < 12
    for pid in pids:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
    assert san.w.cons.so_luong() == 0
    assert all(san.trang_thai(v)["trang_thai"] == "dang_chay" for v in ids)  # boot sau quét lại, KHÔNG đánh loi


def test_quet_khoi_dong_nhieu_con_dang_chay(san):
    ids = san.tao(3)
    conn = san.w._mo()
    for v in ids:
        hang_doi.dat(conn, v, "dang_chay")
    assert hang_doi.quet_khoi_dong(conn) == {"lam_lai": 3, "het_luot": 0}
    conn.close()
    assert all(san.trang_thai(v)["trang_thai"] == "cho_agy" for v in ids)


def test_tran_thoi_gian_ap_rieng_tung_con(san, monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "3")
    monkeypatch.setenv(ss.ENV_BAN, "3")
    monkeypatch.setenv("FAKE_SLEEP", "30")
    monkeypatch.setattr(tw, "TRAN_GIAY_MIN", 1.0)
    monkeypatch.setattr(tw, "HE_SO_TRAN_GIAY", 0)
    ids = san.tao(3)
    t = time.time()
    san.nhip(3)
    assert _cho(lambda: all(san.trang_thai(v)["trang_thai"] == "loi" for v in ids), 20)
    assert time.time() - t < 15
    assert all("quá lâu" in san.trang_thai(v)["loi_text"] for v in ids)


# ---------------------------------------------------------------- sửa 1: mỗi nhịp tối đa MỘT con + khởi động giữa hai con
def test_moi_nhip_toi_da_mot_con_va_cho_khoi_dong(san, monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "4")
    monkeypatch.setenv("FAKE_SLEEP", "60")
    _may(monkeypatch, free=90, load1=0.1)
    san.tao(6)
    san.w.mot_luot()
    assert _cho(lambda: san.vet()[1] == 1)
    time.sleep(0.3)
    assert san.vet()[1] == 1  # một nhịp ⇒ đúng 1 con dù còn 3 khe trống
    san.gio[0] += ss.GIAY_KHOI_DONG_GIUA_CON - 1
    assert san.w.mot_luot() == "cho_khoi_dong"
    time.sleep(0.3)
    assert san.vet()[1] == 1  # chưa đủ 30 s
    san.gio[0] += 2
    san.w.mot_luot()
    assert _cho(lambda: san.vet()[1] == 2)
    time.sleep(0.3)
    assert san.vet()[1] == 2  # sau khởi động: mở đúng thêm 1


# ---------------------------------------------------------------- sửa 2: dòng đã nhặt không bị kẹt khi thread khe hỏng
def _mo_hong_mot_lan_o_thread_khe(w, monkeypatch):
    that, dem = w._mo, []

    def mo():
        if threading.current_thread().name.startswith("tl-khe-") and not dem:
            dem.append(1)
            raise sqlite3.OperationalError("database is locked")
        return that()
    monkeypatch.setattr(w, "_mo", mo)
    return dem


def test_thread_khe_khong_mo_duoc_ket_noi_thi_tra_dong_ve_cho_agy(san, monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "4")
    (vid,) = san.tao(1)
    dem = _mo_hong_mot_lan_o_thread_khe(san.w, monkeypatch)
    monkeypatch.setattr(ss.threading.Event, "wait", lambda self, t=None: False)  # khỏi chờ giữa các lần thử
    san.w.mot_luot()
    assert _cho(lambda: dem and san.w.cons.so_luong() == 0)
    assert san.trang_thai(vid)["trang_thai"] == "cho_agy"
    assert san.log.read_text() == ""  # con chưa hề chạy


def test_nhanh_loi_cua_khe_cung_ném_thi_van_tra_dong(san, monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "4")
    (vid,) = san.tao(1)

    def hong(*a, **k):
        raise RuntimeError("nổ")
    monkeypatch.setattr(san.w, "_chay_con", hong)
    monkeypatch.setattr(san.w, "_ket_thuc", hong)  # cả nhánh xử lý lỗi cũng nổ
    san.w.mot_luot()
    assert _cho(lambda: san.w.cons.so_luong() == 0 and san.trang_thai(vid)["trang_thai"] == "cho_agy")


def test_lam_lai_thread_khe_hong_thi_bo_dau_da_nhat(san, monkeypatch):
    from web import thay_logo_lam_lai_worker as lw
    monkeypatch.setenv(ss.ENV_RANH, "4")
    monkeypatch.setenv(ss.ENV_BAN, "4")
    (vid,) = san.tao(1)
    conn = san.w._mo()
    conn.execute("UPDATE tl_job_video SET trang_thai='cho_nguoi', lam_lai_luc=1 WHERE id=?", (vid,))
    conn.commit()
    dem = _mo_hong_mot_lan_o_thread_khe(san.w, monkeypatch)
    monkeypatch.setattr(ss.threading.Event, "wait", lambda self, t=None: False)
    assert lw.pha_2b(san.w, conn) == "da_lam_lai"
    assert _cho(lambda: dem and san.w.cons.so_luong() == 0)
    assert conn.execute("SELECT lam_lai_dang_luc, lam_lai_xong_luc FROM tl_job_video WHERE id=?", (vid,)).fetchone()[:] == (None, None)
    conn.close()


def test_hoan_co_thu_lai_het_lan_van_khong_ném(caplog):
    def mo():
        raise sqlite3.OperationalError("khoá")
    assert ss.hoan_co_thu_lai(mo, lambda c: None, "x", threading.Event(), lan=2, cach_giay=0.0) is False


# ---------------------------------------------------------------- sửa 3: trần thời gian nới gấp đôi khi có con khác
class _ConGia:
    def poll(self):
        return None


def test_he_so_tran_theo_so_con_va_che_do(monkeypatch):
    ql = ss.QuanLyCon(threading.Event())
    ql.dang_ky(_ConGia())
    monkeypatch.setenv(ss.ENV_RANH, "4")
    assert ss.he_so_tran(ql) == 1  # chỉ con của mình
    ql.dang_ky(_ConGia())
    assert ss.he_so_tran(ql) == ss.HE_SO_TRAN_NHIEU_CON == 2
    monkeypatch.delenv(ss.ENV_RANH)
    assert ss.he_so_tran(ql) == 1  # 1/1 ⇒ không đổi


def test_tran_cua_con_duoc_nhan_doi_khi_co_con_khac(san, monkeypatch):
    monkeypatch.setenv(ss.ENV_RANH, "4")
    (vid,) = san.tao(1)
    conn = san.w._mo()
    r = conn.execute("SELECT * FROM tl_job_video WHERE id=?", (vid,)).fetchone()
    thay = []
    monkeypatch.setattr(san.w, "_ket_thuc_con", lambda c, r, d, ra, tran, con: (thay.append(tran), con.communicate()))
    ts = SimpleNamespace(so_khung=30, fps=30.0)
    san.w.cons.dang_ky(_ConGia())  # một con khác đang chạy
    san.w._chay_con(conn, r, ts, [], None)
    san.w.cons._cons.clear()
    san.w._chay_con(conn, r, ts, [], None)
    monkeypatch.delenv(ss.ENV_RANH)
    san.w._chay_con(conn, r, ts, [], None)
    conn.close()
    assert thay == [2 * tw.TRAN_GIAY_MIN, tw.TRAN_GIAY_MIN, tw.TRAN_GIAY_MIN]


# ---------------------------------------------------------------- sửa 5: tắt máy dùng MỘT hạn chung
KHONG_CHET = ("import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)")


def _con_lo_term():
    import subprocess
    import sys
    return subprocess.Popen([sys.executable, "-c", KHONG_CHET], start_new_session=True)


def test_dung_tat_ca_ba_con_lo_term_mat_xap_xi_mot_han(monkeypatch):
    monkeypatch.setattr(ss, "HAN_TERM_GIAY", 1.5)
    ql = ss.QuanLyCon(threading.Event())
    cons = [_con_lo_term() for _ in range(3)]
    time.sleep(0.5)  # để con kịp cài SIG_IGN
    for c in cons:
        ql.dang_ky(c)
    t = time.time()
    ql.dung_tat_ca(timeout=2)
    mat = time.time() - t
    assert all(c.poll() is not None for c in cons)
    assert 1.4 <= mat < 3.3, mat  # nối tiếp sẽ ≥ 3 × 1.5 = 4.5 s


def test_con_dang_ky_sau_stop_van_bi_kill(monkeypatch):
    monkeypatch.setattr(ss, "HAN_TERM_GIAY", 1.0)
    dung = threading.Event()
    ql = ss.QuanLyCon(dung)
    c = _con_lo_term()
    time.sleep(0.5)
    dung.set()
    ql.dang_ky(c)  # sinh ra SAU khi stop đã quét
    assert _cho(lambda: c.poll() is not None, 5)


# ---------------------------------------------------------------- con pha nặng THẬT nhận env ghim luồng (qua Popen của worker)
def test_con_pha_nang_nhan_luong_ghim_khi_nhieu_khe(san, song_song_4, monkeypatch):
    """Đo ở tiến trình con giả: nhiều khe ⇒ con thấy 2,2,2. ĐỘT BIẾN: bỏ `env=song_song.env_con()` ở Popen ⇒ con thấy rỗng ⇒ ĐỎ."""
    env_log = san.tmp / "env.log"
    monkeypatch.setenv("FAKE_ENV_LOG", str(env_log))
    (vid,) = san.tao(1)
    san.nhip()
    assert _cho(lambda: san.vet()[2] == 1)
    assert env_log.read_text().splitlines() == ["2,2,2"]


def test_con_pha_nang_1_1_khong_ghim(san, monkeypatch):
    env_log = san.tmp / "env.log"
    monkeypatch.setenv("FAKE_ENV_LOG", str(env_log))
    san.tao(1)
    san.nhip()
    assert _cho(lambda: san.vet()[2] == 1)
    assert env_log.read_text().splitlines() == [",,"]
