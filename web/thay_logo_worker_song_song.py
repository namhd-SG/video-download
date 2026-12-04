"""Chạy SONG SONG pha nặng (pha 2 `chay_mot_video` + pha 2b làm lại) của worker thay logo.

Số khe (slot) tiến trình con được tính LẠI trước MỖI lần định mở một con (không bao giờ giết con đang chạy khi máy bận — chỉ không mở thêm):
  · cổng chặn (job tải đang `running` / RAM-swap thiếu) ⇒ 0 khe;
  · cổng qua + máy RẢNH (RAM free ≥ 60% VÀ load1 < 0.5 × số nhân CPU) ⇒ `THAY_LOGO_SONG_SONG_RANH` khe;
  · cổng qua nhưng máy BẬN ⇒ `THAY_LOGO_SONG_SONG_BAN` khe.
Mặc định 1/1 = đúng hành vi cũ (mỗi lượt một video, chạy NGAY trong thread worker, không sinh thread phụ) — bật song song bằng env, lui bằng env
(không cần deploy code). Từ 2 trở lên: mỗi con chạy trong thread riêng (kết nối SQLite riêng, KHÔNG giữ giao dịch dài trong lúc con chạy).
Nhặt việc phải NGUYÊN TỬ: `nhan_viec` là một câu UPDATE có điều kiện trạng thái cũ + kiểm rowcount.
"""
from __future__ import annotations

import logging
import os
import re
import signal
import subprocess
import threading
import time
from typing import Callable

log = logging.getLogger("videodl.thay_logo")

ENV_RANH, ENV_BAN = "THAY_LOGO_SONG_SONG_RANH", "THAY_LOGO_SONG_SONG_BAN"
MAC_DINH_RANH, MAC_DINH_BAN = 1, 1  # deploy không đổi gì; bật song song qua env
KHE_MIN, KHE_MAX = 1, 8
RANH_RAM_FREE_PCT = 60  # máy rảnh: RAM free ≥ ngưỡng này
RANH_LOAD_THEO_NHAN = 0.5  # … VÀ load1 < hệ số × số nhân CPU
HAN_TERM_GIAY = 5  # như stop() cũ: TERM, chờ 5 s, KILL, chờ 5 s


# ---------------------------------------------------------------- cấu hình
def doc_env(ten: str, mac_dinh: int) -> int:
    """Đọc env MỖI LẦN gọi (đổi env + restart là đủ). Không hợp lệ (không phải số nguyên) ⇒ cảnh báo + mặc định; kẹp về 1..8."""
    tho = os.environ.get(ten)
    if tho is None or tho.strip() == "":
        return mac_dinh
    try:
        v = int(tho.strip())
    except ValueError:
        log.warning("thay logo: %s=%r không hợp lệ — dùng mặc định %d", ten, tho, mac_dinh)
        return mac_dinh
    return max(KHE_MIN, min(KHE_MAX, v))


def cau_hinh() -> tuple[int, int]:
    return doc_env(ENV_RANH, MAC_DINH_RANH), doc_env(ENV_BAN, MAC_DINH_BAN)


def nhieu_khe() -> bool:
    """Có thể chạy > 1 con ⇒ dùng thread riêng cho mỗi con. Cả hai = 1 ⇒ chạy tại chỗ như cũ."""
    return max(cau_hinh()) > 1


# ---------------------------------------------------------------- đo máy rảnh
def ram_free_pct() -> int | None:
    """`memory_pressure` free percentage; không đo được ⇒ None (coi như không rảnh)."""
    try:
        mp = subprocess.run(["memory_pressure"], capture_output=True, text=True, timeout=10).stdout
        return int(re.search(r"free percentage:\s*(\d+)", mp).group(1))
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        return None


def may_ranh() -> bool:
    free = ram_free_pct()
    if free is None or free < RANH_RAM_FREE_PCT:
        return False
    try:
        load1 = os.getloadavg()[0]
    except OSError:
        return False
    return load1 < RANH_LOAD_THEO_NHAN * (os.cpu_count() or 1)


def tinh_so_khe(w) -> tuple[int, str]:
    """(số khe, lý do): `gate_tai` | `gate_ram` (0 khe) · `co_dinh` (RANH==BAN, khỏi đo) · `ranh` · `ban`. Gọi TRƯỚC mỗi con."""
    if w.co_job_tai():
        return 0, "gate_tai"
    if not w.ram_du():
        return 0, "gate_ram"
    ranh, ban = cau_hinh()
    if ranh == ban:
        return ranh, "co_dinh"
    return (ranh, "ranh") if may_ranh() else (ban, "ban")


def ghi_log_khe(w, so: int, ly_do: str) -> None:
    """Log CHỈ khi (số khe, lý do) đổi so với lần trước — không log mỗi nhịp."""
    mon = (so, ly_do)
    if getattr(w, "_khe_cuoi", None) != mon:
        log.info("thay logo: số khe pha nặng = %d (%s)", so, ly_do)
        w._khe_cuoi = mon


# ---------------------------------------------------------------- nhặt việc nguyên tử
def nhan_viec(conn, vid: int, tu: str, sang: str) -> bool:
    """Một UPDATE duy nhất có điều kiện trạng thái cũ: hai khe tranh cùng dòng thì đúng một bên thấy rowcount=1."""
    n = conn.execute("UPDATE tl_job_video SET trang_thai=?, cap_nhat_luc=? WHERE id=? AND trang_thai=?",
                     (sang, time.time(), vid, tu)).rowcount
    conn.commit()
    return n == 1


# ---------------------------------------------------------------- quản lý tiến trình con + thread
def gui_nhom(con: subprocess.Popen, sig) -> None:
    """Cả NHÓM tiến trình (con + ffmpeg cháu): giết riêng con thì ffmpeg thành mồ côi."""
    try:
        os.killpg(con.pid, sig)
    except ProcessLookupError:
        pass


class QuanLyCon:
    """Sổ các tiến trình con đang chạy + thread giữ chúng. `dung`: cờ tắt của worker."""

    def __init__(self, dung: threading.Event):
        self._dung = dung
        self._khoa = threading.Lock()
        self._cons: set[subprocess.Popen] = set()
        self._luong: list[threading.Thread] = []

    def dang_ky(self, con: subprocess.Popen) -> None:
        with self._khoa:
            self._cons.add(con)
        if self._dung.is_set():  # stop() đã quét xong trước khi con này sinh ra ⇒ tự TERM, khỏi mồ côi
            gui_nhom(con, signal.SIGTERM)

    def huy(self, con: subprocess.Popen) -> None:
        with self._khoa:
            self._cons.discard(con)

    def dang_chay(self) -> list[subprocess.Popen]:
        with self._khoa:
            return [c for c in self._cons if c.poll() is None]

    def so_luong(self) -> int:
        """Số thread con còn sống (dọn thread đã xong)."""
        with self._khoa:
            self._luong = [t for t in self._luong if t.is_alive()]
            return len(self._luong)

    def giao(self, ten: str, ham: Callable[[], None]) -> None:
        """Chạy `ham` ở thread riêng (daemon). `ham` tự mở/đóng kết nối SQLite; ném gì cũng chỉ log, không giết ai."""
        def chay():
            try:
                ham()
            except Exception:  # noqa: BLE001 — một video hỏng không được giết worker
                log.exception("thay logo: khe %s lỗi", ten)
        t = threading.Thread(target=chay, name=f"tl-khe-{ten}", daemon=True)
        with self._khoa:
            self._luong.append(t)
        t.start()

    def dung_tat_ca(self, timeout: float) -> None:
        """TERM MỌI nhóm con, KILL con nào quá `HAN_TERM_GIAY`, rồi join thread có trần. Không chờ vô hạn."""
        cons = self.dang_chay()
        for c in cons:
            gui_nhom(c, signal.SIGTERM)
        for c in cons:
            try:
                c.wait(timeout=HAN_TERM_GIAY)
            except subprocess.TimeoutExpired:
                gui_nhom(c, signal.SIGKILL)
                try:
                    c.wait(timeout=HAN_TERM_GIAY)
                except subprocess.TimeoutExpired:
                    log.error("thay logo: tiến trình con %s không chết sau KILL", c.pid)
        han = time.monotonic() + timeout
        with self._khoa:
            luong = list(self._luong)
        for t in luong:
            t.join(timeout=max(0.1, han - time.monotonic()))
