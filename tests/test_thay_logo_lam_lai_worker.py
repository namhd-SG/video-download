"""Khoanh ⇒ máy chạy lại — worker pha 2b (plan 261202-1120-khoanh-chay-lai §3.5–§3.6, ĐK-1/ĐK-5; AC-3 phần P2).

Phần lớn test thay TIẾN TRÌNH CON bằng bản giả cùng giao kèo `chay_mot_video` (ghi `tl_video` + track + `tl_vet`, in một dòng JSON) để
cô lập logic worker: chỉ box tay + `cum` = số logo (vi, v-b), chụp ca (xii), gốc chỉ đọc (xv, xvi), giữ `ra.mp4` (xvii), trượt giữ
`video_log_id` (xviii), kiểm phủ trên output giả (xix), một giao dịch (xxii), `rowcount==0` chỉ ghi ba trường (ĐK-5), lỗi đĩa không mất
`xong` (ĐK-5b), boot (viii, xiii, xxiii). Một test đi TRỌN với tiến trình con thật trên clip tổng hợp.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

cv2 = pytest.importorskip("cv2")
import numpy as np  # noqa: E402

from tiktok_music_downloader.thay_logo import hang_doi, khoanh, lam_lai, nhat_ky  # noqa: E402
from tiktok_music_downloader.watermark import find_ffmpeg  # noqa: E402
from web import thay_logo_lam_lai_worker as lw  # noqa: E402
from web import thay_logo_worker as tw  # noqa: E402

FFMPEG = find_ffmpeg()
CO = lam_lai.TEN_CO
KHO = (64, 96)
CA = [(5, 0, (10, 20, 30, 12)), (45, 0, (12, 22, 30, 12))]  # (khung, logo_so, (x, y, w, h)) — logo 0 ở 2 khung cách 40 > 30 (1 s)


def _mp4(p: Path, n=60, sang=40):
    p.parent.mkdir(parents=True, exist_ok=True)
    out = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, KHO)
    for i in range(n):
        out.write(np.full((KHO[1], KHO[0], 3), (sang + i) % 255, np.uint8))
    out.release()


class San:
    """Worker thật (không Drive) + một lượt `cho_nguoi` đã bấm Làm lại, kết quả cũ `vid_cu` có gốc giữ ở `thay_logo_video/`."""

    def __init__(self, tmp_path, monkeypatch, ca=CA, nguon=None):
        jobs = tmp_path / "jobs.db"
        with sqlite3.connect(jobs) as c:
            c.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, trang_thai TEXT)")
        self.da_len: list = []
        self.tai_len_hook = None
        self.tai_ve_goi: list = []
        self.w = tw.ThayLogoWorker(tmp_path / "log.db", jobs, tmp_path / "data", tai_ve=self._tai_ve, tai_len=self._tai_len,
                                   ffmpeg=FFMPEG or "ffmpeg", nghi_giay=0.05)
        monkeypatch.setattr(self.w, "ram_du", lambda: True)
        monkeypatch.setattr(self.w, "dia_trong_gb", lambda: 999.0)
        monkeypatch.setenv(CO, "bat")
        conn = self.w._mo()
        self.nguon = nguon or {"kieu": "drive", "file_id": "F" * 20}
        self.job = hang_doi.tao_job(conn, "a@x", [self.nguon])
        r = conn.execute("SELECT id, nguon FROM tl_job_video WHERE job_id=?", (self.job,)).fetchone()
        self.vid, self.nguon_json = r["id"], r["nguon"]
        self.vid_cu = nhat_ky.bat_dau_video(conn, nguon_video=self.nguon_json, job_id=self.job)
        conn.execute("UPDATE tl_video SET kho=?, fps=30, so_khung=60, giay_video=2, trang_thai='cho_nguoi' WHERE id=?",
                     (f"{KHO[0]}x{KHO[1]}", self.vid_cu))
        conn.execute("INSERT INTO tl_box_moi (video_id, khung, x, y, w, h, nguon, nhan_agy) VALUES (?, 7, 40, 70, 20, 20, 'agy', 3)",
                     (self.vid_cu,))  # box agy (rác) của kết quả cũ: pha 2b KHÔNG được nạp
        conn.commit()
        self.ca = [khoanh.ghi_ca(conn, video_log_id=self.vid_cu, job_video_id=self.vid, member="a@x", khung=k, vung=b,
                                 mau_loi="may_khong_thay", chan_cu=None, box_may=None, logo_so=lg) for k, lg, b in ca]
        hang_doi.dat(conn, self.vid, "cho_nguoi", video_log_id=self.vid_cu)
        conn.execute("UPDATE tl_job_video SET lam_lai_luc=?, cap_nhat_luc=cap_nhat_luc-100 WHERE id=?", (time.time(), self.vid))
        conn.commit()
        conn.close()
        self.goc_cu = khoanh.duong_video(self.w.data, self.vid_cu, "goc")
        _mp4(self.goc_cu)
        self.lan_chay: list[dict] = []
        self.gia = {"trang_thai": "render", "track": None, "hook": None, "in": None}
        monkeypatch.setattr(lw, "subprocess", SimpleNamespace(Popen=lambda cmd, **k: _GiaCon(self, cmd), PIPE=subprocess.PIPE,
                                                              TimeoutExpired=subprocess.TimeoutExpired))

    def _tai_ve(self, nguon, d):
        self.tai_ve_goi.append(nguon)
        p = d / "goc.mp4"
        _mp4(p, sang=90)
        return p

    def _tai_len(self, p, job_id):
        self.da_len.append(Path(p).read_bytes()[:4])
        if self.tai_len_hook:
            self.tai_len_hook()
        return "drive-ra-lam-lai"

    def mo(self):
        return self.w._mo()

    def jv(self):
        conn = self.mo()
        try:
            return dict(conn.execute("SELECT * FROM tl_job_video WHERE id=?", (self.vid,)).fetchone())
        finally:
            conn.close()

    def ca_tt(self):
        conn = self.mo()
        try:
            return {r[0]: r[1] for r in conn.execute("SELECT id, trang_thai FROM tl_ca_khoanh ORDER BY id")}
        finally:
            conn.close()

    def sql(self, s, *t):
        conn = self.mo()
        try:
            conn.execute(s, t)
            conn.commit()
        finally:
            conn.close()

    def scratch(self):
        return self.w.data / "thay_logo_scratch" / f"lam-lai-{self.vid}"


class _GiaCon:
    """Giả `chay_mot_video` trong tiến trình: CÙNG giao kèo dòng lệnh + đầu ra (ghi nhật ký như `xu_ly_video.xu_ly`)."""

    def __init__(self, san: San, cmd):
        i = cmd.index("-m")
        assert cmd[i + 1] == "tiktok_music_downloader.thay_logo.chay_mot_video"
        ap = argparse.ArgumentParser()
        for a in ("--video", "--boxes", "--out", "--db", "--files", "--nguon-video", "--ffmpeg"):
            ap.add_argument(a, required=True)
        ap.add_argument("--job-id", type=int)
        ap.add_argument("--man-ket")
        ap.add_argument("--mien-tay", action="store_true")
        self.a, self.san, self.pid = ap.parse_args(cmd[i + 2:]), san, 0
        san.lan_chay.append({"cmd": cmd, "mien_tay": self.a.mien_tay, "video": self.a.video,
                             "boxes": json.loads(Path(self.a.boxes).read_text())})

    def poll(self):
        return 0

    def communicate(self, timeout=None):
        g, a = self.san.gia, self.a
        if g["hook"]:
            g["hook"]()
        if g["in"] is not None:
            return g["in"], "loi gia"
        conn = nhat_ky.mo(a.db)
        try:
            vid = nhat_ky.bat_dau_video(conn, nguon_video=a.nguon_video, job_id=a.job_id)
            boxes = json.loads(Path(a.boxes).read_text())
            track, tt = g["track"](boxes) if g["track"] else ([[{"frame": b["khung"], "state": "detected", "x": b["x"], "y": b["y"],
                                                                  "w": b["w"], "h": b["h"]} for b in boxes]], ["render"])
            for k, t in enumerate(tt):
                conn.execute("INSERT INTO tl_vet (video_id, vet, trang_thai) VALUES (?,?,?)", (vid, k, t))
            nhat_ky.cap_nhat_video(conn, vid, trang_thai=g["trang_thai"], duong_dan_track=nhat_ky.luu_track(Path(a.files), vid, track))
        finally:
            conn.close()
        ra = None
        if g["trang_thai"] == "render":
            shutil.copy(a.video, a.out)
            ra = a.out
        return json.dumps({"video_log_id": vid, "trang_thai": g["trang_thai"], "dau_ra": ra, "ly_do": "", "vet_bi_bo": [], "nhay": []}), ""


@pytest.fixture
def san(tmp_path, monkeypatch):
    return San(tmp_path, monkeypatch)


@pytest.mark.parametrize("ranh,mong", [("1", None), ("4", "2")])
def test_con_lam_lai_nhan_env_ghim_luong(san, monkeypatch, ranh, mong):
    """Con pha 2b mở với `env=song_song.env_con()`: nhiều khe ⇒ ghim 2 luồng; 1/1 ⇒ kế thừa nguyên (env=None).
    ĐỘT BIẾN: bỏ `env=` ở Popen làm lại ⇒ ca "4" ĐỎ."""
    from web import thay_logo_worker_song_song as ss
    monkeypatch.setenv(ss.ENV_RANH, ranh)
    monkeypatch.setenv(ss.ENV_BAN, ranh)
    for k in ss.ENV_LUONG:
        monkeypatch.delenv(k, raising=False)
    env_thay: list = []

    def popen(cmd, **k):
        env_thay.append(k.get("env"))
        return _GiaCon(san, cmd)
    monkeypatch.setattr(lw, "subprocess", SimpleNamespace(Popen=popen, PIPE=subprocess.PIPE, TimeoutExpired=subprocess.TimeoutExpired))
    assert san.w.mot_luot() == "da_lam_lai"
    han = time.time() + 10  # nhiều khe: lượt làm lại chạy ở thread khe ⇒ chờ con được mở
    while not env_thay and time.time() < han:
        time.sleep(0.02)
    san.w.stop(timeout=3)
    assert len(env_thay) == 1
    e = env_thay[0]
    assert (e if e is None else e["OMP_NUM_THREADS"]) == mong


# ---------------------------------------------------------------- thành công (ĐK-1, xvi, xvii)
def test_thanh_cong_xong_mot_giao_dich_giu_goc_cu_va_ra(san):
    truoc = san.jv()
    assert san.w.mot_luot() == "da_lam_lai"
    j = san.jv()
    vid_moi = j["video_log_id"]
    assert vid_moi not in (None, san.vid_cu)
    assert (j["trang_thai"], j["drive_file_id_ra"], j["lam_lai_dang_luc"], j["lam_lai_ly_do"]) == ("xong", "drive-ra-lam-lai", None, None)
    assert j["lam_lai_xong_luc"] and j["cap_nhat_luc"] > truoc["cap_nhat_luc"]
    assert lam_lai.trang_thai(j) == {"trang_thai": "xong", "ly_do": None}
    assert set(san.ca_tt().values()) == {"da_sua"}
    assert san.goc_cu.is_file()  # (xvi) gốc của kết quả cũ không bao giờ dời
    giu = san.w.data / khoanh.THU_MUC_VIDEO / str(vid_moi)
    assert (giu / "goc.mp4").read_bytes() == san.goc_cu.read_bytes()
    assert (giu / "ra.mp4").is_file()  # (xvii) bản ra cho `/khung-tai?ban=ra`
    conn = san.mo()
    assert conn.execute("SELECT drive_file_id_ra FROM tl_video WHERE id=?", (vid_moi,)).fetchone()[0] == "drive-ra-lam-lai"
    conn.close()
    assert not san.scratch().exists() and san.da_len
    lan = san.lan_chay[0]
    assert lan["mien_tay"] and lan["video"] == str(san.goc_cu)  # đọc thẳng gốc giữ, không chép/dời
    assert san.w.mot_luot() == "ranh"  # lượt đã xong ⇒ không nhặt lại


def test_chi_box_tay_cum_theo_so_logo(tmp_path, monkeypatch):
    """(vi) không nạp box agy của kết quả cũ; (v-b) `cum` = `logo_so` (không None) ⇒ lõi gom theo logo người chọn."""
    ca = CA + [(10, 1, (40, 60, 16, 16)), (50, 1, (41, 61, 16, 16))]
    s = San(tmp_path, monkeypatch, ca=ca)
    s.w.mot_luot()
    boxes = s.lan_chay[0]["boxes"]
    assert sorted((b["khung"], b["cum"], (b["x"], b["y"], b["w"], b["h"])) for b in boxes) == sorted(ca)
    assert {b["nguon"] for b in boxes} == {"tay"}
    assert s.jv()["trang_thai"] == "xong"


def test_chup_ca_luc_nhat_ca_them_giua_luot_giu_cho(san):
    """(xii) chỉ các ca chụp lúc nhặt được đánh `da_sua`; ca chen vào giữa lượt vẫn `cho` (lượt sau)."""
    def chen():
        conn = san.mo()
        try:
            khoanh.ghi_ca(conn, video_log_id=san.vid_cu, job_video_id=san.vid, member="a@x", khung=20, vung=(1, 1, 9, 9),
                          mau_loi="may_khong_thay", chan_cu=None, box_may=None, logo_so=0)
        finally:
            conn.close()
    san.gia["hook"] = chen
    san.w.mot_luot()
    tt = san.ca_tt()
    assert san.jv()["trang_thai"] == "xong" and [tt[c] for c in san.ca] == ["da_sua", "da_sua"]
    assert [v for k, v in tt.items() if k not in san.ca] == ["cho"]


# ---------------------------------------------------------------- trượt (xv, xviii)
@pytest.mark.parametrize("gia, ly_do", [({"trang_thai": "cho_nguoi"}, "may_chua_lam_duoc"), ({"trang_thai": "loi"}, "loi_xu_ly"),
                                        ({"in": "khong phai json"}, "loi_xu_ly")])
def test_truot_giu_cho_nguoi_video_log_id_cu_va_goc(san, gia, ly_do):
    san.gia.update(gia)
    truoc = san.jv()
    assert san.w.mot_luot() == "da_lam_lai"
    j = san.jv()
    assert (j["trang_thai"], j["video_log_id"], j["cap_nhat_luc"], j["drive_file_id_ra"]) == \
        ("cho_nguoi", san.vid_cu, truoc["cap_nhat_luc"], None)  # (xviii)
    assert (j["lam_lai_ly_do"], j["lam_lai_dang_luc"]) == (ly_do, None) and j["lam_lai_xong_luc"]
    assert lam_lai.trang_thai(j)["trang_thai"] == "truot"
    assert set(san.ca_tt().values()) == {"cho"} and not san.da_len
    assert san.goc_cu.is_file() and not san.scratch().exists()  # (xv) gốc cũ còn nguyên sau lượt lỗi


def test_kiem_phu_tren_output_khong_trung_cho_khoanh_thi_truot(san):
    """(xix) lõi (giả) báo render nhưng vết không phủ chỗ khoanh ⇒ trượt, không tải lên, không `xong`."""
    san.gia["track"] = lambda boxes: ([[{"frame": b["khung"], "state": "detected", "x": b["x"] + 30, "y": b["y"] + 40, "w": b["w"],
                                         "h": b["h"]} for b in boxes]], ["render"])
    san.w.mot_luot()
    j = san.jv()
    assert (j["trang_thai"], j["lam_lai_ly_do"], j["video_log_id"]) == ("cho_nguoi", "bi_chan_tai_khung_khoanh", san.vid_cu)
    assert not san.da_len and set(san.ca_tt().values()) == {"cho"}


def _e(b, df=0, state="detected", **k):
    return {"frame": b["khung"] + df, "state": state, "x": b["x"], "y": b["y"], "w": b["w"], "h": b["h"], **k}


@pytest.mark.parametrize("dung_track, mong", [
    (lambda bs: ([[_e(b, 3) for b in bs]], ["render"]), True),                       # trong khung ±3
    (lambda bs: ([[_e(b, -3, "filled") for b in bs]], ["render"]), True),            # filled cũng là khung đè (§3.6 khoanh.DA)
    (lambda bs: ([[_e(b, 4) for b in bs]], ["render"]), False),                      # ngoài cửa sổ
    (lambda bs: ([[_e(b, 0, "hidden_sub") for b in bs]], ["render"]), False),        # bị cổng chặn ⇒ không đè
    (lambda bs: ([[_e(b) for b in bs]], ["cho_nguoi"]), False),                       # vết không render
    (lambda bs: ([[_e(bs[0])]], ["render"]), False),                                  # chỉ phủ 1/2 ca
])
def test_phu_moi_ca_cua_so_trang_thai_va_vet(san, dung_track, mong):
    san.gia["track"] = dung_track
    san.w.mot_luot()
    assert (san.jv()["trang_thai"] == "xong") is mong


# ---------------------------------------------------------------- giao dịch + đổi trạng thái giữa chừng (ĐK-1, ĐK-5, xxii)
def test_crash_giua_xong_va_da_sua_khong_de_xong_ma_ca_cho(san):
    """(xxii) ghi `da_sua` hỏng giữa giao dịch ⇒ KHÔNG được còn trạng thái `xong` + ca `cho` (một giao dịch ⇒ cả hai lùi)."""
    san.sql("CREATE TRIGGER gia_crash BEFORE UPDATE ON tl_ca_khoanh BEGIN SELECT RAISE(ABORT, 'crash gia'); END")
    san.w.mot_luot()
    j, tt = san.jv(), san.ca_tt()
    assert not (j["trang_thai"] == "xong" and "cho" in tt.values())
    assert (j["trang_thai"], j["video_log_id"], j["lam_lai_ly_do"]) == ("cho_nguoi", san.vid_cu, "loi_may")


def test_doi_trang_thai_sau_tai_len_chi_ghi_ba_truong(san):
    """(ĐK-5) bị bỏ qua giữa lúc tải lên và commit ⇒ `rowcount==0` ⇒ CHỈ `lam_lai_xong_luc/dang_luc/ly_do` đổi."""
    san.tai_len_hook = lambda: san.sql("UPDATE tl_job_video SET bo_qua_luc=123, bo_qua_boi='b' WHERE id=?", san.vid)
    truoc = san.jv()
    san.w.mot_luot()
    sau = san.jv()
    doi = {k for k in sau if sau[k] != truoc[k]}
    assert doi == {"bo_qua_luc", "bo_qua_boi", "lam_lai_xong_luc", "lam_lai_ly_do"}  # dang_luc: NULL trước và sau
    assert sau["lam_lai_ly_do"] == "doi_trang_thai" and set(san.ca_tt().values()) == {"cho"}


def test_doi_trang_thai_trong_luc_chay_khong_tai_len(san):
    """Kiểm sơ bộ TRƯỚC tải lên: đã bị bỏ qua giữa lúc máy chạy ⇒ trượt, không tải rác lên Drive."""
    san.gia["hook"] = lambda: san.sql("UPDATE tl_job_video SET bo_qua_luc=1 WHERE id=?", san.vid)
    san.w.mot_luot()
    assert san.jv()["lam_lai_ly_do"] == "doi_trang_thai" and not san.da_len


def test_loi_dia_khi_giu_file_khong_mat_xong(san, monkeypatch):
    """(ĐK-5b) link VÀ chép đều lỗi đĩa ⇒ chỉ log; lượt vẫn `xong` + ca `da_sua`."""
    def hong(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(lw.os, "link", hong)
    monkeypatch.setattr(lw.shutil, "copy2", hong)
    san.w.mot_luot()
    j = san.jv()
    assert j["trang_thai"] == "xong" and set(san.ca_tt().values()) == {"da_sua"} and san.goc_cu.is_file()


def test_khac_o_thi_chep_goc(san, monkeypatch):
    def khac_o(*a, **k):
        raise OSError(18, "Cross-device link")
    monkeypatch.setattr(lw.os, "link", khac_o)
    san.w.mot_luot()
    j = san.jv()
    giu = san.w.data / khoanh.THU_MUC_VIDEO / str(j["video_log_id"])
    assert j["trang_thai"] == "xong" and (giu / "goc.mp4").read_bytes() == san.goc_cu.read_bytes() and san.goc_cu.is_file()


def test_tat_may_giua_chung_de_nguyen_dang_luc(san):
    san.gia["hook"] = san.w._dung.set
    san.w.mot_luot()
    j = san.jv()
    assert j["lam_lai_dang_luc"] is not None and j["lam_lai_xong_luc"] is None and j["trang_thai"] == "cho_nguoi"
    assert not san.scratch().exists()


# ---------------------------------------------------------------- gốc (§3.5)
def test_khong_con_goc_giu_thi_tai_lai_vao_scratch_rieng(san):
    san.goc_cu.unlink()
    san.w.mot_luot()
    j = san.jv()
    assert san.tai_ve_goi and j["trang_thai"] == "xong"
    assert san.lan_chay[0]["video"].startswith(str(san.scratch()))
    assert (san.w.data / khoanh.THU_MUC_VIDEO / str(j["video_log_id"]) / "goc.mp4").is_file() and not san.scratch().exists()


@pytest.mark.parametrize("nguon", [{"kieu": "may", "file_id": "M" * 20, "da_don": True},
                                   {"kieu": "vao_bo", "file_id": "B" * 20, "md5": "khac", "folder_id": "F" * 20}])
def test_mat_goc_thi_truot(tmp_path, monkeypatch, nguon):
    s = San(tmp_path, monkeypatch, nguon=nguon)
    s.goc_cu.unlink()
    s.w.mot_luot()
    assert s.jv()["lam_lai_ly_do"] == "mat_goc" and not s.lan_chay


# ---------------------------------------------------------------- cờ + boot (viii, xiii, xxiii)
def test_co_tat_khong_chay_pha_2b(san, monkeypatch):
    monkeypatch.setenv(CO, "tat")
    truoc = san.jv()
    assert san.w.mot_luot() == "ranh" and san.jv() == truoc and not san.lan_chay


def test_pha_2_ban_thi_khong_chay_pha_2b(san, monkeypatch):
    """§3.5: pha 2b CHỈ chạy khi `_pha_2(conn) == 'ranh'`."""
    monkeypatch.setattr(san.w, "_pha_2", lambda conn: "da_xu_ly")
    assert san.w.mot_luot() == "da_xu_ly" and not san.lan_chay and san.jv()["lam_lai_dang_luc"] is None


def test_giay_fallback_man_ket_va_qua_lau(san, monkeypatch):
    """§3.5: `dur` fallback `thong_so` → `giay_video` → 60; truyền `--man-ket` từ `tl_video`; quá trần ⇒ SIGKILL + trượt `qua_lau`."""
    assert lw._giay({"thong_so": json.dumps({"so_khung": 3000, "fps": 30})}, {"giay_video": 90}) == 100.0
    assert lw._giay({"thong_so": None}, {"giay_video": 90.0}) == 90.0
    assert lw._giay({"thong_so": "loi"}, {"giay_video": None}) == 60.0
    san.sql("UPDATE tl_video SET man_ket_agy=1, giay_video=90 WHERE id=?", san.vid_cu)
    thoi_han: list = []
    giet: list = []

    class _Lau:
        pid = 99999

        def __init__(self, cmd, **k):
            san.lan_chay.append({"cmd": cmd})

        def communicate(self, timeout=None):
            if timeout is not None:
                thoi_han.append(timeout)
                raise subprocess.TimeoutExpired("cmd", timeout)
            return "", ""

    monkeypatch.setattr(lw, "subprocess", SimpleNamespace(Popen=_Lau, PIPE=subprocess.PIPE, TimeoutExpired=subprocess.TimeoutExpired))
    monkeypatch.setattr(tw, "_gui_nhom", lambda con, sig: giet.append(sig))
    assert san.w.mot_luot() == "da_lam_lai"
    assert thoi_han == [900.0] and giet == [lw.signal.SIGKILL]
    assert "--man-ket" in san.lan_chay[0]["cmd"] and san.lan_chay[0]["cmd"][san.lan_chay[0]["cmd"].index("--man-ket") + 1] == "1"
    j = san.jv()
    assert (j["trang_thai"], j["lam_lai_ly_do"], j["lam_lai_dang_luc"]) == ("cho_nguoi", "qua_lau", None)
    assert san.goc_cu.is_file() and not san.scratch().exists()


def _boot(san):
    (san.w.data / "thay_logo_scratch" / "lam-lai-9").mkdir(parents=True)
    (san.w.data / "thay_logo_scratch" / "12").mkdir(parents=True)
    san.sql("UPDATE tl_job_video SET lam_lai_dang_luc=? WHERE id=?", time.time(), san.vid)
    san.w._dung.set()  # thread worker thoát ngay: test chỉ xét phần boot
    san.w.start()
    san.w.stop()


def test_boot_co_bat_quet_lam_lai_va_don_scratch(san):
    """(xiii) lượt dở được đếm lần thử + trả về chờ; (xxiii) scratch `lam-lai-*` bị xoá, scratch khác giữ."""
    _boot(san)
    j = san.jv()
    assert (j["lam_lai_dang_luc"], j["lam_lai_so_lan_thu"], j["so_lan_thu"]) == (None, 1, 0)
    assert not (san.w.data / "thay_logo_scratch" / "lam-lai-9").exists()
    assert (san.w.data / "thay_logo_scratch" / "12").exists()


def test_boot_co_tat_khong_ghi_lam_lai(san, monkeypatch):
    """(viii) cờ tắt + dòng treo ⇒ boot không đụng `lam_lai_*` và không dọn scratch."""
    monkeypatch.setenv(CO, "tat")
    _boot(san)
    j = san.jv()
    assert j["lam_lai_dang_luc"] is not None and j["lam_lai_so_lan_thu"] == 0
    assert (san.w.data / "thay_logo_scratch" / "lam-lai-9").exists()


# ---------------------------------------------------------------- đi trọn với tiến trình con THẬT
@pytest.mark.skipif(FFMPEG is None, reason="không tìm thấy ffmpeg")
def test_di_tron_tien_trinh_con_that_logo_that_hai_khung(tmp_path, monkeypatch):
    """Clip tổng hợp có watermark thật; người khoanh 2 khung (5, 45) cùng logo 0; kết quả cũ có box agy RÁC (vi) ⇒ `xong`."""
    from thay_logo_tong_hop import tao_clip
    clip = tao_clip(n=60)
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(sys.path))
    ca = [(k, 0, clip.hop_that[k]) for k in (5, 45)]
    s = San(tmp_path, monkeypatch, ca=ca)
    monkeypatch.setattr(lw, "subprocess", subprocess)  # tiến trình con thật
    out = cv2.VideoWriter(str(s.goc_cu), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(60):
        out.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    out.release()
    s.sql("UPDATE tl_video SET kho='360x640' WHERE id=?", s.vid_cu)
    assert s.w.mot_luot() == "da_lam_lai"
    j = s.jv()
    assert (j["trang_thai"], j["lam_lai_ly_do"]) == ("xong", None), j
    conn = s.mo()
    try:
        assert conn.execute("SELECT count(*) FROM tl_box_moi WHERE video_id=? AND nguon='agy'", (j["video_log_id"],)).fetchone()[0] == 0
        assert conn.execute("SELECT trang_thai FROM tl_video WHERE id=?", (j["video_log_id"],)).fetchone()[0] == "render"
    finally:
        conn.close()
    assert s.goc_cu.is_file() and (s.w.data / khoanh.THU_MUC_VIDEO / str(j["video_log_id"]) / "ra.mp4").is_file()


@pytest.mark.skipif(FFMPEG is None, reason="không tìm thấy ffmpeg")
def test_di_tron_logo_troi_mo_lech_le_tay_6px_nho_logo_so(tmp_path, monkeypatch):
    """(v-b) N2: logo trôi xa (IoU=0 giữa khung 5 và 45), mờ, người khoanh lệch lề tay ±6px (NCC hai crop < 0,5) ⇒ chỉ nhờ
    `cum=logo_so` mới gom thành 1 cụm 2 box và `render` (`xong`); bỏ `logo_so` ⇒ `cum=None` tách 2 cụm 1 box ⇒ `cho_nguoi`."""
    from thay_logo_tong_hop import tao_clip
    clip = tao_clip(n=60, duong_di=lambda i: (30 + 3 * i, 440 - 2 * i))
    monkeypatch.setenv("PYTHONPATH", os.pathsep.join(sys.path))
    x0, y0, w0, h0 = clip.hop_that[5]
    x1, y1, w1, h1 = clip.hop_that[45]
    ca = [(5, 0, (x0 - 6, y0, w0, h0)), (45, 0, (x1 + 6, y1, w1, h1))]  # lệch lề tay ±6px so với vị trí thật
    s = San(tmp_path, monkeypatch, ca=ca)
    monkeypatch.setattr(lw, "subprocess", subprocess)  # tiến trình con thật
    out = cv2.VideoWriter(str(s.goc_cu), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (360, 640))
    for i in range(60):
        out.write(cv2.cvtColor(clip.nguon.doc(i), cv2.COLOR_GRAY2BGR))
    out.release()
    s.sql("UPDATE tl_video SET kho='360x640' WHERE id=?", s.vid_cu)
    assert s.w.mot_luot() == "da_lam_lai"
    j = s.jv()
    assert (j["trang_thai"], j["lam_lai_ly_do"]) == ("xong", None), j
    conn = s.mo()
    try:
        vet = conn.execute("SELECT trang_thai, box_cum FROM tl_vet WHERE video_id=?", (j["video_log_id"],)).fetchall()
        assert [(r["trang_thai"], r["box_cum"]) for r in vet] == [("render", 2)]
    finally:
        conn.close()
