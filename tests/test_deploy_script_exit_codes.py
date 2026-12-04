"""Mã thoát của `deploy/deploy-to-mini.sh` — đo bằng CHẠY script, không grep chữ.

Bản trước canh bằng grep `exit 1` trong nguồn. Reviewer 23/09 chỉ ra grep đó mù
với lối thoát NGẦM: dưới `set -euo pipefail`, một `$(ssh …)` chết thoát bằng mã
của chính nó (255, hoặc 1 — trùng "sai máy") trước khi tới dòng `exit` nào.

Mỗi ca: clone repo sạch (không LFS), chép script ĐANG SỬA vào, commit, gắn một
ref origin cho commit đó (để qua cổng "đã đẩy"), rồi chạy với `ssh` giả trên PATH.
Không ca nào tới được rsync/kickstart — ssh giả không bao giờ chạm máy thật.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = ("deploy/deploy-to-mini.sh", "deploy/verify-synced-files.sh",
           "deploy/prune-git-deleted-files.sh", "deploy/may-dich.sh",
           "deploy/install-deps-when-pyproject-changed.sh")

# ssh giả: đối số cuối là lệnh xa. `KICH_BAN` chọn cách nó hỏng.
SSH_GIA = r'''#!/usr/bin/env bash
cmd="${@: -1}"
[ -n "${SSH_LOG:-}" ] && printf '%s\n' "$*" >> "$SSH_LOG"
case "$KICH_BAN" in
  chet) echo "ssh: connect to host x port 22: Operation timed out" >&2; exit 255 ;;
esac
da_kickstart() { [ -n "${SSH_LOG:-}" ] && grep -q "launchctl kickstart" "$SSH_LOG"; }
case "$cmd" in
  hostname) echo "Mac-mini-cua-N.local" ;;
  *"launchctl kickstart"*) exit 0 ;;
  *"launchctl list"*)
    case "$KICH_BAN" in
      launchctl_chet) exit 255 ;;
      thieu_label_minh) printf 'PID\tStatus\tLabel\n1\t0\tcom.astronex.promax\n' ;;
      label_doi) printf 'PID\tStatus\tLabel\n1\t0\tcom.astronex.videodl\n'
                 if da_kickstart; then printf '2\t0\tcom.astronex.la\n'; fi ;;
      *) printf 'PID\tStatus\tLabel\n1\t0\tcom.astronex.videodl\n' ;;
    esac ;;
  # `that`: sqlite3 / grep cờ chạy THẬT trên jobs.db + env giả trong MOC_HOME — đo chính câu SELECT, không tự khai.
  *sqlite3*|*VIDEODL_PROFILE_CAPTCHA*)
    if [ "$KICH_BAN" = that ]; then HOME="$MOC_HOME" bash -c "$cmd"; exit $?; fi
    case "$KICH_BAN" in
      tl_hong) case "$cmd" in *thay_logo_log*) echo "Error: no such table: tl_job_video" >&2; exit 1 ;; *) echo 0 ;; esac ;;
      sqlite_loi) echo "Error: unable to open database file" >&2; exit 1 ;;
      ssh_chet_o_2b) exit 255 ;;
      ban) echo 2 ;;
      *) echo 0 ;;
    esac ;;
  # Mốc `.deployed-sha`: chạy THẬT trong một home giả riêng từng test (MOC_HOME),
  # để ghi-rồi-đọc-lại là phép đo thật chứ không phải ssh giả tự khai.
  *deployed-sha*)
    [ "$KICH_BAN" = moc_ghi_hong ] && case "$cmd" in *".tmp"*) exit 1 ;; esac
    [ "$KICH_BAN" = moc_la ] && case "$cmd" in *"then cat"*) echo 1111111111111111111111111111111111111111; exit 0 ;; esac
    h="${MOC_HOME:-$HOME}"; mkdir -p "$h/Projects/video-download"; HOME="$h" bash -c "$cmd" ;;
  *"pip install"*) [ "$KICH_BAN" = pip_loi ] && { echo "ERROR: No matching distribution" >&2; exit 1; }; exit 0 ;;
  *"/healthz"*) echo "${HEALTHZ_GIA:-200}" ;;
  *"curl -s -D -"*) [ "$KICH_BAN" = cc_chet ] && exit 255; echo "cache-control: no-cache" ;;
  *lsof*) [ "$KICH_BAN" = cc_chet ] && exit 255; echo 1 ;;
  *"| shasum"*)
    # sha của tệp tĩnh "đang phục vụ" = sha của chính tệp trong bản clone (cwd).
    f="$(printf '%s' "$cmd" | sed -E 's|.*127\.0\.0\.1:[0-9]+/([^ ]+) .*|\1|')"
    if [ "$KICH_BAN" = static_lech ]; then echo 0000000000; else shasum -a 256 "web/static/$f" | cut -d' ' -f1; fi ;;
  # Nội dung "đang phục vụ" (script tải về tệp rồi tự băm). Trang HTML: máy chủ thật gắn `?v=<10 hex>`
  # vào css/js nội bộ (web/gan_phien_ban_tai_nguyen.py) — giả lập đúng điều đó; `trang_khong_v` = tiến trình
  # CŨ còn phục vụ HTML thô.
  *"curl -s --max-time 10 http://127.0.0.1:"*)
    f="$(printf '%s' "$cmd" | sed -E 's|.*127\.0\.0\.1:[0-9]+/([^ ]+).*|\1|')"
    # static_lech: trang VẪN có ?v (qua cổng ?v) nhưng nội dung khác ⇒ phải rơi đúng nhánh so byte "LỆCH".
    [ "$KICH_BAN" = static_lech ] && { echo '<script src="la.js?v=0123456789"></script>'; exit 0; }
    case "$f" in
      *.html) if [ "$KICH_BAN" = trang_khong_v ]; then cat "web/static/$f"
              else sed -E 's/((href|src)="[^":?#]+\.(css|js))"/\1?v=0123456789"/g' "web/static/$f"; fi ;;
      *) cat "web/static/$f" ;;
    esac ;;
  *) exit 0 ;;
esac
'''


@pytest.fixture(scope="module")
def clone(tmp_path_factory):
    if shutil.which("git") is None:
        pytest.skip("cần git")
    goc = tmp_path_factory.mktemp("deploy-clone")
    ban = goc / "repo"
    env = {**os.environ, "GIT_LFS_SKIP_SMUDGE": "1"}
    subprocess.run(["git", "clone", "-q", "--no-local", str(REPO), str(ban)],
                   check=True, env=env, capture_output=True)
    for s in SCRIPTS:
        shutil.copy(REPO / s, ban / s)
    g = lambda *a: subprocess.run(["git", "-C", str(ban), *a], check=True,  # noqa: E731
                                   capture_output=True, text=True, env=env)
    g("add", *SCRIPTS)  # tệp lib MỚI chưa tracked — `commit -a` không nhặt nó
    g("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-am", "script đang sửa",
      "--allow-empty")
    g("update-ref", "refs/remotes/origin/kiem-thu", "HEAD")
    assert g("status", "--porcelain").stdout == "", "clone phải sạch"
    bin_ = goc / "bin"
    bin_.mkdir()
    (bin_ / "ssh").write_text(SSH_GIA, encoding="utf-8")
    (bin_ / "ssh").chmod(0o755)
    # rsync giả: thử khô thì im lặng thành công; chạy thật thì trượt (mã 23, như
    # rsync thật khi truyền dở). Không có nó thì rsync THẬT đi qua ssh giả và
    # trượt cả ở thử khô ⇒ ca "lành" không assert được rc.
    # RSYNC_GIA=thanh_cong ⇒ chạy thật cũng thành công (gửi 0 tệp) để đi tới bước 4-5.
    (bin_ / "rsync").write_text(
        '#!/usr/bin/env bash\n'
        'for a in "$@"; do [ "$a" = --dry-run ] && exit 0; done\n'
        '[ "${RSYNC_GIA:-}" = thanh_cong ] && exit 0\n'
        'echo "rsync: connection unexpectedly closed" >&2; exit 23\n', encoding="utf-8")
    (bin_ / "rsync").chmod(0o755)
    # `sleep` giả: vòng healthz 10 × 2 giây không làm test chậm 24 giây.
    (bin_ / "sleep").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    (bin_ / "sleep").chmod(0o755)
    return ban, bin_


def _chay(clone, kich_ban: str, *args: str, ssh_log: Path | None = None,
          **env_them: str) -> subprocess.CompletedProcess:
    ban, bin_ = clone
    # `VIDEODL_MINI_HOST` là hàng rào THỨ HAI, ngoài ssh/rsync giả trên PATH: nếu
    # một ngày PATH bị đổi và lệnh thật lọt qua, nó trỏ tới một tên miền không
    # bao giờ phân giải được (`.invalid`, RFC 2606) chứ không phải mini.
    env = {"PATH": f"{bin_}:/usr/bin:/bin", "HOME": str(ban.parent), "KICH_BAN": kich_ban,
           "TMPDIR": str(ban.parent), "VIDEODL_MINI_HOST": "kiem-thu.invalid"}
    if ssh_log is not None:
        env["SSH_LOG"] = str(ssh_log)
    env.update(env_them)
    return subprocess.run(["/bin/bash", "deploy/deploy-to-mini.sh", *args], cwd=ban, env=env,
                          capture_output=True, text=True, timeout=60)


def test_ssh_chet_o_buoc_0_la_do_hong_khong_phai_sai_may(clone):
    r = _chay(clone, "chet")
    assert r.returncode == 5, (r.returncode, r.stderr)
    assert "PHÉP ĐO HỎNG" in r.stderr


def test_sqlite_truot_o_2b_la_do_hong_khong_phai_sai_may(clone):
    """Ca hay gặp nhất: DB chưa có / không mở được. Bản trước ra mã 1 = "sai máy"."""
    r = _chay(clone, "sqlite_loi")
    assert r.returncode == 5, (r.returncode, r.stderr)
    assert "không đọc được số job" in r.stderr


def test_ssh_chet_o_2b_la_do_hong(clone):
    r = _chay(clone, "ssh_chet_o_2b")
    assert r.returncode == 5, (r.returncode, r.stderr)


def test_co_job_dang_chay_la_3(clone):
    r = _chay(clone, "ban")
    assert r.returncode == 3, (r.returncode, r.stderr)
    assert "2 job đang chạy" in r.stderr


def _home_that(tmp_path, trang_thai: list[str], co: str | None) -> Path:
    """Home giả có jobs.db THẬT (mỗi hàng một trạng thái) và ~/.config/videodl/env (dòng cờ `co`, hoặc không có)."""
    import sqlite3
    h = tmp_path / "home"
    db = h / "Projects/video-download/web/data/jobs.db"
    db.parent.mkdir(parents=True)
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, trang_thai TEXT)")
        c.executemany("INSERT INTO jobs (trang_thai) VALUES (?)", [(t,) for t in trang_thai])
    env = h / ".config/videodl/env"
    env.parent.mkdir(parents=True)
    env.write_text("GDRIVE_SERVICE_ACCOUNT_FILE=/x\n" + (f"VIDEODL_PROFILE_CAPTCHA={co}\n" if co else ""), encoding="utf-8")
    return h


_KET_THUC = ["done", "failed", "interrupted", "cancelled"]


def _tl_db(h: Path, hang: list[tuple[str, float | None, float | None]]) -> None:
    """thay_logo_log.db THẬT cạnh jobs.db: mỗi hàng (trang_thai, lam_lai_dang_luc, lam_lai_xong_luc)."""
    import sqlite3
    with sqlite3.connect(h / "Projects/video-download/web/data/thay_logo_log.db") as c:
        c.execute("CREATE TABLE tl_job_video (id INTEGER PRIMARY KEY, trang_thai TEXT, lam_lai_dang_luc REAL, lam_lai_xong_luc REAL)")
        c.executemany("INSERT INTO tl_job_video (trang_thai, lam_lai_dang_luc, lam_lai_xong_luc) VALUES (?,?,?)", hang)


_TL_YEN = [("cho", None, None), ("cho_agy", None, None), ("xong", None, None), ("loi", None, None),
           ("cho_nguoi", None, None), ("cho_nguoi", 1.0, 2.0)]  # lượt làm lại ĐÃ xong


@pytest.mark.skipif(shutil.which("sqlite3") is None, reason="cần sqlite3 CLI")
@pytest.mark.parametrize("dang", [("dang_chay", None, None), ("cho_nguoi", 1.0, None)], ids=["pha_nang", "lam_lai_do"])
def test_cong_chan_thay_logo_dang_xu_ly(clone, tmp_path, dang):
    """Câu SELECT THẬT trên tl_job_video: con pha nặng đang chạy, hoặc lượt làm lại đang dở ⇒ mã 3, trước khi đụng máy đích.
    ĐỘT BIẾN: bỏ cổng ⇒ mã 0 ⇒ ĐỎ; bỏ vế `lam_lai_dang_luc` ⇒ ca lam_lai_do ĐỎ."""
    h = _home_that(tmp_path, _KET_THUC, None)
    _tl_db(h, _TL_YEN + [dang])
    r = _chay(clone, "that", MOC_HOME=str(h))
    assert r.returncode == 3, (r.returncode, r.stdout, r.stderr)
    assert "1 video thay logo đang xử lý" in r.stderr


@pytest.mark.skipif(shutil.which("sqlite3") is None, reason="cần sqlite3 CLI")
def test_cong_thay_logo_khong_chan_video_khong_co_con_chay(clone, tmp_path):
    """cho/cho_agy/cho_nguoi/xong/loi + lượt làm lại đã xong ⇒ không chặn. ĐỘT BIẾN: chặn mọi trạng thái chưa xong ⇒ ĐỎ."""
    h = _home_that(tmp_path, _KET_THUC, None)
    _tl_db(h, _TL_YEN)
    r = _chay(clone, "that", MOC_HOME=str(h))
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    assert "video thay logo đang xử lý: 0" in r.stdout


@pytest.mark.skipif(shutil.which("sqlite3") is None, reason="cần sqlite3 CLI")
def test_cong_thay_logo_chua_co_db_la_0(clone, tmp_path):
    r = _chay(clone, "that", MOC_HOME=str(_home_that(tmp_path, _KET_THUC, None)))
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    assert "video thay logo đang xử lý: 0" in r.stdout


def test_cong_thay_logo_truy_van_truot_la_do_hong(clone):
    """sqlite trượt trên thay_logo_log.db ⇒ mã 5 (phép đo hỏng), KHÔNG phải 3, và không đi tiếp. ĐỘT BIẾN: bỏ `|| tl_dang=""` ⇒
    `set -e` thoát mã 1 (trùng 'sai máy') ⇒ ĐỎ."""
    r = _chay(clone, "tl_hong")
    assert r.returncode == 5, (r.returncode, r.stdout, r.stderr)
    assert "thay logo" in r.stderr and "PHÉP ĐO HỎNG" in r.stderr


@pytest.mark.skipif(shutil.which("sqlite3") is None, reason="cần sqlite3 CLI")
@pytest.mark.parametrize("dang", ["pending", "running", "cho_giai", "dang_mo", "dang_giai", "trang_thai_moi_la"])
def test_cong_chan_job_dang_chay_va_trang_thai_la(clone, tmp_path, dang):
    """Câu SELECT THẬT: job đang chạy/đang giải (và trạng thái chưa ai xét) ⇒ chặn, mã 3. ĐỘT BIẾN: viết dạng liệt kê
    (IN …) thay cho loại trừ ⇒ trạng thái lạ lọt ⇒ ĐỎ."""
    r = _chay(clone, "that", MOC_HOME=str(_home_that(tmp_path, _KET_THUC + [dang], "1")))
    assert r.returncode == 3, (r.returncode, r.stdout, r.stderr)
    assert "1 job đang chạy" in r.stderr


@pytest.mark.skipif(shutil.which("sqlite3") is None, reason="cần sqlite3 CLI")
def test_cong_khong_chan_can_xac_minh_khi_co_bat(clone, tmp_path):
    """Job "Cần xác minh" + `cancelled` không chặn deploy khi cờ BẬT (chúng giữ nguyên qua khởi động lại). ĐỘT BIẾN: bỏ
    `cho_xac_minh` khỏi danh sách loại trừ ⇒ mã 3 ⇒ ĐỎ."""
    r = _chay(clone, "that", MOC_HOME=str(_home_that(tmp_path, _KET_THUC + ["cho_xac_minh"] * 2, "1")))
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    assert "job đang chạy/chờ: 0" in r.stdout and "job Cần xác minh: 2" in r.stdout
    assert "2 job Cần xác minh giữ nguyên" in r.stdout


@pytest.mark.skipif(shutil.which("sqlite3") is None, reason="cần sqlite3 CLI")
@pytest.mark.parametrize("co", [None, "0"])
def test_cong_chan_can_xac_minh_khi_co_tat(clone, tmp_path, co):
    """Có job "Cần xác minh" mà cờ trên máy đích TẮT (thiếu dòng, hoặc =0) ⇒ chặn mã 8: khởi động lại sẽ biến chúng thành
    `interrupted`. ĐỘT BIẾN: bỏ kiểm cờ ⇒ mã 0 ⇒ ĐỎ."""
    r = _chay(clone, "that", MOC_HOME=str(_home_that(tmp_path, ["done", "cho_xac_minh"], co)))
    assert r.returncode == 8, (r.returncode, r.stdout, r.stderr)
    assert "interrupted" in r.stderr


@pytest.mark.skipif(shutil.which("sqlite3") is None, reason="cần sqlite3 CLI")
def test_cong_khong_job_can_xac_minh_thi_khong_hoi_co(clone, tmp_path):
    """Không có job "Cần xác minh" ⇒ không đọc cờ (cờ TẮT vẫn deploy được như trước)."""
    log = tmp_path / "ssh.log"
    r = _chay(clone, "that", ssh_log=log, MOC_HOME=str(_home_that(tmp_path, _KET_THUC, None)))
    assert r.returncode == 0, (r.returncode, r.stdout, r.stderr)
    assert "VIDEODL_PROFILE_CAPTCHA" not in log.read_text()


def test_thu_kho_lanh_di_toi_2b_va_rc_0(clone):
    """Control: ssh giả lành ⇒ đi hết cổng tới 2b rồi thử khô (rsync giả lập: ssh
    giả trả 0 cho mọi lệnh khác, nên rsync --dry-run sang nó không chạm gì thật)."""
    r = _chay(clone, "lanh")
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "job đang chạy/chờ: 0" in r.stdout, (r.stdout, r.stderr)
    assert "THỬ KHÔ" in r.stdout


def test_rsync_truot_giua_chung_giu_log_va_in_duong_lui(clone, tmp_path):
    """`--yes`, mọi cổng lành, rsync trượt (ssh giả không nói giao thức rsync).
    Bản trước: `set -e` thoát bằng mã rsync, trap XOÁ log itemize, không in cách lui.
    An toàn: mọi ssh — kể cả vận chuyển của rsync — đi vào ssh giả; test khẳng định
    kickstart không bao giờ được gọi."""
    log = tmp_path / "ssh.log"
    r = _chay(clone, "lanh", "--yes", ssh_log=log)
    assert r.returncode == 4, (r.returncode, r.stderr)
    assert "rsync trượt (rc=23)" in r.stderr and "rollback-on-mini.sh" in r.stderr
    duong = next(d.split(": ", 1)[1] for d in r.stderr.splitlines() if "Tệp đã gửi:" in d)
    assert Path(duong.strip()).exists(), "log itemize phải còn để biết tệp nào đã lên"
    assert "kickstart" not in log.read_text(encoding="utf-8"), "không được tới bước 4"
    Path(duong.strip()).unlink()


def test_ssh_chet_o_buoc_label_la_do_hong(clone):
    """Bản trước: `ten_label … || true` ⇒ ssh chết ra danh sách rỗng, trước = sau =
    rỗng ⇒ cổng label in "không đổi". Giờ không đọc được là mã 5."""
    r = _chay(clone, "launchctl_chet")
    assert r.returncode == 5, (r.returncode, r.stderr)
    assert "không đọc được launchctl" in r.stderr


def test_danh_sach_label_khong_co_chinh_minh_la_do_hong(clone):
    """Control của phép đo: danh sách thật phải thấy `com.astronex.videodl`."""
    r = _chay(clone, "thieu_label_minh")
    assert r.returncode == 5, (r.returncode, r.stderr)
    assert "không có com.astronex.videodl" in r.stderr



# ---- Bước 4-5: đi QUA kickstart. Trước đây không test nào tới đây: bỏ cổng
# healthz đi thì bộ test vẫn xanh (reviewer 23/09, lần soát 2).

def _yes(clone, tmp_path, kich_ban="lanh", **env):
    log = tmp_path / "ssh.log"
    env.setdefault("MOC_HOME", str(tmp_path / "home-mini"))
    r = _chay(clone, kich_ban, "--yes", ssh_log=log, RSYNC_GIA="thanh_cong", **env)
    return r, log.read_text(encoding="utf-8")


def test_di_het_buoc_5_lanh_la_xong(clone, tmp_path):
    """Control cho các ca dưới: mọi thứ lành ⇒ rc 0, có kickstart, in XONG."""
    r, log = _yes(clone, tmp_path)
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "launchctl kickstart" in log and "== XONG" in r.stdout


def test_healthz_khong_len_la_4_va_in_duong_lui(clone, tmp_path):
    r, log = _yes(clone, tmp_path, HEALTHZ_GIA="000")
    assert r.returncode == 4, (r.returncode, r.stderr)
    assert "healthz không lên" in r.stderr and "rollback-on-mini.sh" in r.stderr
    assert "launchctl kickstart" in log, "ca này phải đi qua kickstart mới có nghĩa"


def test_tep_tinh_phuc_vu_lech_la_4(clone, tmp_path):
    r, _ = _yes(clone, tmp_path, "static_lech")
    assert r.returncode == 4, (r.returncode, r.stderr)
    assert "LỆCH" in r.stderr


def test_trang_phuc_vu_khong_co_v_la_4(clone, tmp_path):
    """Trang thô (không ?v) = tiến trình CŨ còn phục vụ. So byte sau khi bỏ ?v thì trang thô KHỚP tệp dev ⇒ không có
    vế này là cổng xanh giả đúng ca cần bắt. ĐỘT BIẾN: bỏ `grep -Eq '\\?v=…'` ⇒ ĐỎ."""
    r, _ = _yes(clone, tmp_path, "trang_khong_v")
    assert r.returncode == 4, (r.returncode, r.stderr)
    assert "KHÔNG có ?v=" in r.stderr and "rollback-on-mini.sh" in r.stderr


def test_trang_co_v_bo_v_roi_so_thi_khop(clone, tmp_path):
    """Ca thật 09/10 19:54: máy chủ viết lại ?v theo thiết kế ⇒ cổng so byte thô đỏ (rc 4) và không ghi mốc.
    ĐỘT BIẾN: so byte thô (bỏ `sed` gỡ ?v) ⇒ ĐỎ. Đo cả thay-logo.html — trang member dùng."""
    r, _ = _yes(clone, tmp_path)
    assert r.returncode == 0, (r.returncode, r.stderr)
    for f in ("index.html", "thay-logo.html", "app.js", "app.css"):
        assert f"   {f}: khớp" in r.stdout, f


def test_label_doi_sau_deploy_la_4(clone, tmp_path):
    r, _ = _yes(clone, tmp_path, "label_doi")
    assert r.returncode == 4, (r.returncode, r.stderr)
    assert "label astronex ĐỔI" in r.stderr


def test_doc_cache_control_truot_khong_thoat_im_lang(clone, tmp_path):
    """Bản trước: `cc=$(ssh …)` chết ⇒ `set -e` thoát 255 ngay sau kickstart,
    không in gì. Hai dòng đó là thông tin: đo hỏng thì nói ra rồi đi tiếp."""
    r, _ = _yes(clone, tmp_path, "cc_chet")
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "cache-control: không đọc được" in r.stderr
    assert "bind 127.0.0.1: không đọc được" in r.stderr


# ---- Bước 3b + mốc `.deployed-sha` (gỡ tệp đã xoá khỏi git).

def test_lan_dau_chua_co_moc_van_xong_va_ghi_moc_dung_head(clone, tmp_path):
    """Mini chưa từng có mốc ⇒ 3b nói CHƯA PHÂN ĐỊNH (không gỡ gì, không chặn),
    và cuối chuyến mốc = HEAD — đọc lại từ đĩa, không tin lời script."""
    r, _ = _yes(clone, tmp_path)
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "CHƯA CÓ mốc .deployed-sha" in r.stderr
    head = subprocess.run(["git", "-C", str(clone[0]), "rev-parse", "HEAD"],
                          capture_output=True, text=True, check=True).stdout.strip()
    moc = tmp_path / "home-mini" / "Projects/video-download/.deployed-sha"
    assert moc.read_text(encoding="utf-8").strip() == head


def test_moc_la_khong_co_trong_repo_thi_dung_truoc_kickstart(clone, tmp_path):
    """Mốc trỏ commit máy dev không có ⇒ không tính được tệp xoá ⇒ DỪNG, mã 5,
    và KHÔNG kickstart (tiến trình cũ vẫn phục vụ)."""
    r, log = _yes(clone, tmp_path, "moc_la")
    assert r.returncode == 5, (r.returncode, r.stderr)
    assert "không có trong repo máy dev" in r.stderr
    assert "launchctl kickstart" not in log


def test_ghi_moc_truot_la_6_khong_phai_xong(clone, tmp_path):
    r, log = _yes(clone, tmp_path, "moc_ghi_hong")
    assert r.returncode == 6, (r.returncode, r.stderr)
    assert "KHÔNG ghi/đọc lại được .deployed-sha" in r.stderr
    assert "== XONG" not in r.stdout
    assert "launchctl kickstart" in log, "mốc chỉ ghi SAU nghiệm thu"


def test_moc_ghi_sau_moi_cong_nghiem_thu(clone, tmp_path):
    """healthz trượt ⇒ không được có mốc: mốc khẳng định "mini chạy HEAD"."""
    r, _ = _yes(clone, tmp_path, HEALTHZ_GIA="000")
    assert r.returncode == 4
    assert not (tmp_path / "home-mini" / "Projects/video-download/.deployed-sha").exists()


# ---- Bước 3c: cài phụ thuộc khi pyproject.toml đổi (deploy b2984a7 18/11: venv prod thiếu patchright).

def _dat_moc(tmp_path, clone, rev: str) -> str:
    """Ghi sẵn mốc `.deployed-sha` = `rev` (giải trong bản clone) vào home giả của mini."""
    sha = subprocess.run(["git", "-C", str(clone[0]), "rev-parse", rev],
                         capture_output=True, text=True, check=True).stdout.strip()
    d = tmp_path / "home-mini" / "Projects/video-download"
    d.mkdir(parents=True, exist_ok=True)
    (d / ".deployed-sha").write_text(sha + "\n", encoding="utf-8")
    return sha


def _vi_tri(log: str, chuoi: str) -> int:
    i = log.find(chuoi)
    assert i >= 0, f"không thấy {chuoi!r} trong log ssh"
    return i


def test_pyproject_doi_tu_moc_thi_cai_truoc_kickstart(clone, tmp_path):
    """Mốc = cha của commit thêm patchright vào pyproject ⇒ pyproject ĐỔI ⇒ pip install chạy, TRƯỚC kickstart.
    ĐỘT BIẾN: bỏ lời gọi bước 3c ⇒ ĐỎ."""
    goc = subprocess.run(["git", "-C", str(clone[0]), "log", "--format=%H", "-S", '"patchright', "--",
                          "pyproject.toml"], capture_output=True, text=True, check=True).stdout.split()[-1]
    _dat_moc(tmp_path, clone, goc + "^")
    r, log = _yes(clone, tmp_path)
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "pyproject.toml ĐỔI" in r.stdout
    assert _vi_tri(log, "pip install -q -e '.[web,thay-logo]'") < _vi_tri(log, "launchctl kickstart")


def test_pyproject_khong_doi_thi_khong_cai(clone, tmp_path):
    """Mốc = commit cha của HEAD bản clone (cùng pyproject) ⇒ KHÔNG gọi pip.
    ĐỘT BIẾN: luôn cài bất kể diff ⇒ ĐỎ."""
    _dat_moc(tmp_path, clone, "HEAD^")
    r, log = _yes(clone, tmp_path)
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "pyproject.toml không đổi" in r.stdout
    assert "pip install" not in log


def test_chua_co_moc_thi_cai(clone, tmp_path):
    """Không có mốc ⇒ CHƯA PHÂN ĐỊNH ⇒ cài (không kết luận 'không đổi')."""
    r, log = _yes(clone, tmp_path)
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert _vi_tri(log, "pip install") < _vi_tri(log, "launchctl kickstart")


def test_cai_truot_la_9_khong_kickstart_va_in_duong_lui(clone, tmp_path):
    """pip trượt ⇒ DỪNG mã 9 trước kickstart (tiến trình cũ vẫn phục vụ), không ghi mốc.
    ĐỘT BIẾN: bỏ qua mã trả của ssh pip ⇒ ĐỎ."""
    r, log = _yes(clone, tmp_path, "pip_loi")
    assert r.returncode == 9, (r.returncode, r.stderr)
    assert "cài phụ thuộc trên mini trượt" in r.stderr and "rollback-on-mini.sh" in r.stderr
    assert "launchctl kickstart" not in log
    assert not (tmp_path / "home-mini" / "Projects/video-download/.deployed-sha").exists()


def test_thu_kho_chi_in_lenh_cai_khong_chay(clone, tmp_path):
    log = tmp_path / "ssh.log"
    r = _chay(clone, "lanh", ssh_log=log, MOC_HOME=str(tmp_path / "home-mini"))
    assert r.returncode == 0, (r.returncode, r.stderr)
    assert "(thử khô) lần thật sẽ chạy" in r.stdout
    assert "pip install" not in log.read_text(encoding="utf-8")
