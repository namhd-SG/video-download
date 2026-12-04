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
HAN_TERM_GIAY = 5  # như stop() cũ: TERM, chờ 5 s (hạn CHUNG cho mọi con), KILL, chờ 5 s
GIAY_KHOI_DONG_GIUA_CON = 30  # nhiều khe: con kế tiếp chỉ mở sau ≥ ngần này giây kể từ con trước (cho RAM/load kịp phản ánh)
HE_SO_TRAN_NHIEU_CON = 2  # nhiều con chạy cùng lúc tranh CPU ⇒ trần thời gian mỗi con nới gấp đôi
# Nhiều khe: mỗi con mặc định chỉ dùng ngần này luồng BLAS/OpenMP — không ghim thì mỗi con bung theo số nhân, 4 con tranh nhau đẩy
# load1 vượt ngưỡng ⇒ cổng rảnh/bận tụt 4 → 2 khe (đo prod 04/12: giờ 12h ở `ban` phần lớn thời gian). Env máy chủ đặt sẵn thì giữ nguyên.
ENV_LUONG = ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS")
LUONG_MOI_CON = "2"


def dong_ho() -> float:
    """Đồng hồ đơn điệu — tách hàm để test tiêm giờ."""
    return time.monotonic()


def he_so_tran(cons: "QuanLyCon") -> int:
    """Gọi SAU khi đã đăng ký con của mình: còn con khác đang chạy (tổng > 1) và ở chế độ nhiều khe ⇒ nới trần. 1/1 ⇒ luôn 1."""
    return HE_SO_TRAN_NHIEU_CON if nhieu_khe() and len(cons.dang_chay()) > 1 else 1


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


def ly_do_ban() -> str | None:
    """None = máy rảnh; còn lại = VÌ SAO bận (RAM hay load, kèm số) — để log khe nói được nguyên nhân tụt khe."""
    free = ram_free_pct()
    if free is None:
        return "không đo được RAM"
    if free < RANH_RAM_FREE_PCT:
        return f"RAM free {free}% < {RANH_RAM_FREE_PCT}%"
    try:
        load1 = os.getloadavg()[0]
    except OSError:
        return "không đo được load"
    tran = RANH_LOAD_THEO_NHAN * (os.cpu_count() or 1)
    if load1 >= tran:
        return f"load1 {load1:.2f} ≥ {tran:g}"
    return None


def may_ranh() -> bool:
    return ly_do_ban() is None


def env_con() -> dict[str, str] | None:
    """Env cho tiến trình con pha nặng. 1/1 ⇒ None (kế thừa nguyên, con một mình dùng hết nhân như cũ). Nhiều khe ⇒ ghim
    `ENV_LUONG` = `LUONG_MOI_CON` cho biến nào env máy chủ CHƯA đặt (đặt rồi thì tôn trọng giá trị đó)."""
    if not nhieu_khe():
        return None
    e = dict(os.environ)
    for k in ENV_LUONG:
        e.setdefault(k, LUONG_MOI_CON)
    return e


def tinh_so_khe(w) -> tuple[int, str]:
    """(số khe, lý do): `gate_tai` | `gate_ram` (0 khe) · `co_dinh` (RANH==BAN, khỏi đo) · `ranh` · `ban`. Gọi TRƯỚC mỗi con."""
    if w.co_job_tai():
        return 0, "gate_tai"
    if not w.ram_du():
        return 0, "gate_ram"
    ranh, ban = cau_hinh()
    if ranh == ban:
        return ranh, "co_dinh"
    w._ly_do_ban = ly = ly_do_ban()  # giữ chi tiết cho ghi_log_khe; (số, lý do) trả về không đổi
    return (ranh, "ranh") if ly is None else (ban, "ban")


def ghi_log_khe(w, so: int, ly_do: str) -> None:
    """Log CHỈ khi (số khe, lý do) đổi so với lần trước — không log mỗi nhịp."""
    mon = (so, ly_do)
    if getattr(w, "_khe_cuoi", None) != mon:
        chi_tiet = getattr(w, "_ly_do_ban", None) if ly_do == "ban" else None
        log.info("thay logo: số khe pha nặng = %d (%s)", so, f"{ly_do}: {chi_tiet}" if chi_tiet else ly_do)
        w._khe_cuoi = mon


# ---------------------------------------------------------------- nhặt việc nguyên tử
def nhan_viec(conn, vid: int, tu: str, sang: str) -> bool:
    """Một UPDATE duy nhất có điều kiện trạng thái cũ: hai khe tranh cùng dòng thì đúng một bên thấy rowcount=1."""
    n = conn.execute("UPDATE tl_job_video SET trang_thai=?, cap_nhat_luc=? WHERE id=? AND trang_thai=?",
                     (sang, time.time(), vid, tu)).rowcount
    conn.commit()
    return n == 1


def hoan_nhan_pha_2(conn, vid: int) -> None:
    """Trả dòng pha 2 đã nhặt về hàng chờ agy. Có điều kiện: dòng đã sang trạng thái cuối thì KHÔNG đụng."""
    conn.execute("UPDATE tl_job_video SET trang_thai='cho_agy', cap_nhat_luc=? WHERE id=? AND trang_thai='dang_chay'", (time.time(), vid))
    conn.commit()


def hoan_nhan_lam_lai(conn, vid: int) -> None:
    """Bỏ dấu đã nhặt của pha 2b (chưa xong ⇒ lượt sau nhặt lại)."""
    conn.execute("UPDATE tl_job_video SET lam_lai_dang_luc=NULL WHERE id=? AND lam_lai_dang_luc IS NOT NULL AND lam_lai_xong_luc IS NULL",
                 (vid,))
    conn.commit()


def hoan_co_thu_lai(mo: Callable, hoan: Callable, ten: str, dung: threading.Event, lan: int = 3, cach_giay: float = 0.5) -> bool:
    """Chạy `hoan(conn)` với kết nối MỚI, thử lại `lan` lần. Hết lần vẫn trượt ⇒ log error (quét khởi động lần sau sẽ cứu)."""
    for i in range(lan):
        conn = None
        try:
            conn = mo()
            hoan(conn)
            log.warning("thay logo: khe %s — đã trả việc về hàng chờ", ten)
            return True
        except Exception as e:  # noqa: BLE001
            log.warning("thay logo: khe %s — trả việc lần %d/%d trượt (%s: %s)", ten, i + 1, lan, type(e).__name__, e)
        finally:
            if conn is not None:
                conn.close()
        if i + 1 < lan:
            dung.wait(cach_giay)
    log.error("thay logo: khe %s — KHÔNG trả được việc về hàng chờ (kẹt tới lần khởi động sau)", ten)
    return False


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
        if self._dung.is_set():  # stop() đã quét xong trước khi con này sinh ra ⇒ TERM, rồi KILL sau hạn (cùng cách leo thang)
            gui_nhom(con, signal.SIGTERM)
            def kill_neu_con():
                if con.poll() is None:
                    gui_nhom(con, signal.SIGKILL)
            tm = threading.Timer(HAN_TERM_GIAY, kill_neu_con)
            tm.daemon = True
            tm.start()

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

    @staticmethod
    def _cho_chet(cons: list, han_giay: float) -> list:
        """Chờ tới HẠN CHUNG; trả các con còn sống."""
        han = time.monotonic() + han_giay
        con_lai = [c for c in cons if c.poll() is None]
        while con_lai and time.monotonic() < han:
            time.sleep(0.05)
            con_lai = [c for c in con_lai if c.poll() is None]
        return con_lai

    def dung_tat_ca(self, timeout: float) -> None:
        """TERM MỌI nhóm con; chung MỘT hạn `HAN_TERM_GIAY`; KILL mọi con sót trong một lượt; chờ thêm một hạn; rồi join thread có trần.
        Tổng thời gian ~ hạn, không nhân với số con."""
        cons = self.dang_chay()
        for c in cons:
            gui_nhom(c, signal.SIGTERM)
        sot = self._cho_chet(cons, HAN_TERM_GIAY)
        for c in sot:
            gui_nhom(c, signal.SIGKILL)
        for c in self._cho_chet(sot, HAN_TERM_GIAY):
            log.error("thay logo: tiến trình con %s không chết sau KILL", c.pid)
        han = time.monotonic() + timeout
        with self._khoa:
            luong = list(self._luong)
        for t in luong:
            t.join(timeout=max(0.1, han - time.monotonic()))
