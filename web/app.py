"""FastAPI front for the TikTok downloader — the thin web layer Tkinter
cannot provide. Bind 127.0.0.1 only: this box only reaches the outside world
through cloudflared, never a raw 0.0.0.0 listener (phase-02 constraint 4).

Run: `uvicorn web.app:app --host 127.0.0.1 --port 7870` from the repo root
(7870 is free — 7860 is Promax, 11434 ollama, 61208 glances, all measured).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, StrictInt
from sse_starlette.sse import EventSourceResponse

from tiktok_music_downloader import downloader, trinh_duyet_patchright
from tiktok_music_downloader.nguon import (
    NEN_TANG_LINK_LE, NGUON, NGUON_YT_DLP_NEN_TANG_KHAC, TEN_HIEN_THI, TIEN_TO_ID_LINK_LE, TRAN_DUNG_LUONG_BYTE,
    TRAN_THOI_LUONG_GIAY, FacebookTrang, LinkLe, YoutubeKenh, chon_nguon, chon_nguon_moi_loai, loai_ho_tro_cua,
    mo_ta_cac_nguon, nen_tang_bat, tach_link)
from tiktok_music_downloader.tai_anh_cau_hinh import (
    LOAI_ANH, LOAI_CA_HAI, LOAI_VIDEO, NEN_TANG_CO_ANH, TIEN_TO_ID_ANH, tai_anh_dang_bat)
from tiktok_music_downloader.utils import che_url, is_search_tab_khong_ho_tro
from tiktok_music_downloader.thay_logo import lam_lai as thay_logo_lam_lai
from web import cat_tutorial_routes
from web import gan_phien_ban_tai_nguyen
from web import giai_captcha
from web import giai_captcha_api
from web import models
from web import models_anh
from web import models_chia
from web import models_cum
from web import models_giai_captcha
from web import models_vao_bo
from web import pacer
from web import profile_theo_job
from web import thay_logo_routes, thay_logo_worker
from web.auth import admin_tu_env, is_admin, require_user
from web.cookies import (cookie_identity, cookie_jar_path, cookies_path_for_user,
                         han_dung_nhat, ly_do_jar_khong_dung_duoc)
from tiktok_music_downloader.utils import STOP_IG_MAT_PHIEN
from tiktok_music_downloader.gdrive_upload import UploadOutcome
from web.lifecycle import (MAX_INDEX_PAGES_PER_COOKIE_PER_DAY,
                           MAX_JOBS_PER_COOKIE_PER_DAY,
                           MAX_VIDEOS_PER_COOKIE_PER_DAY,
                           daily_cap_rejection, jobs_today_for_cookie,
                           pages_today_for_cookie, should_reject_new_job,
                           trash_drive_file, videos_today_for_cookie,
                           thumb_path_for, thumbs_dir_for)
from web.queue import JobWorker, quet_khoi_dong
from web.vao_bo_lap import LapVaoBo

log = logging.getLogger("videodl.web")


_DINH_DANG_LOG = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_DINH_DANG_GIO = "%Y-%m-%d %H:%M:%S"


class CheUrlFormatter(logging.Formatter):
    """Formatter che URL và `/@handle` trên CHUỖI ĐÃ ĐỊNH DẠNG — gồm cả traceback (`exc_text`), nơi thông điệp
    Playwright/yt-dlp mang "Call log … navigating to <url hồ sơ>". Một lưới chung cho mọi dòng đi qua handler,
    kể cả `log.exception` ở bất kỳ đâu; không cắt độ dài (traceback phải còn đủ để chẩn đoán)."""

    def format(self, record: logging.LogRecord) -> str:
        return che_url(super().format(record), toi_da=None)


def _dat_dinh_dang_log() -> None:
    """Dán DẤU THỜI GIAN vào mọi dòng log của tiến trình này.

    Dịch vụ trên mini là `uvicorn` chạy dưới launchd, và cả stdout lẫn stderr
    đổ vào một tệp duy nhất. Định dạng mặc định của uvicorn KHÔNG có thời
    gian, nên tệp đó không định vị được sự kiện theo giờ: cách duy nhất từng
    dùng là đếm dòng tương đối với `Application startup complete` gần nhất.
    Khi đang truy một sự cố, "trước hay sau lần khởi động lúc mấy giờ" là câu
    hỏi đầu tiên, và một tệp log không trả lời được nó thì gần như vô dụng.

    Đặt ở đây chứ không ở `run-service.sh`: tệp đó do `mini-setup.sh` SINH RA
    TRÊN MINI và không nằm trong git, nên sửa nó chỉ ăn khi ai đó chạy lại
    cài đặt. Mô-đun này thì được rsync mỗi chuyến deploy.

    `force=True` là phần quan trọng cho ROOT logger: `basicConfig` KHÔNG làm gì
    khi root đã có handler.

    ⚠ NHƯNG HÀM NÀY MỘT MÌNH KHÔNG ĐỦ, và bản 18/09 đã ship thiếu:
    `uvicorn` dựng cấu hình log của nó **SAU** khi mô-đun này được import, cấp
    cho `uvicorn.access`/`uvicorn.error` **handler riêng** và đặt
    `propagate = False`. Đo 20/09 ngay sau khi deploy: **0 dòng** trong
    `~/Library/Logs/videodl.log` mang dấu thời gian, vì gần như mọi dòng là của
    `uvicorn.access` — nó không bao giờ đi qua root.
    Phần vá thật nằm ở `_dong_dau_thoi_gian_vao_uvicorn()`, gọi trong
    `_lifespan` (chạy SAU cấu hình của uvicorn).
    """
    logging.basicConfig(level=logging.INFO, force=True)
    for handler in logging.getLogger().handlers:
        handler.setFormatter(CheUrlFormatter(_DINH_DANG_LOG, _DINH_DANG_GIO))


def _dong_dau_thoi_gian_vao_uvicorn() -> None:
    """Dán dấu thời gian vào handler của CHÍNH uvicorn.

    Phải chạy SAU khi uvicorn dựng log config, nếu không nó bị ghi đè. Chỗ
    chắc chắn sau là `_lifespan` — lúc đó server đã lên.

    Chỉ đổi FORMATTER của handler đang có, không thay handler: thay handler là
    đổi cả nơi dòng log chảy tới (launchd đang gom stdout+stderr vào một tệp),
    còn đổi formatter chỉ đổi hình dạng dòng.

    `%(levelprefix)s` của uvicorn là formatter riêng của nó (kèm mã màu); thay
    bằng `%(levelname)s` để dòng đọc được trong tệp, nơi mã màu chỉ là rác.
    """
    dinh_dang = CheUrlFormatter(_DINH_DANG_LOG, _DINH_DANG_GIO)
    for ten in ("uvicorn", "uvicorn.access", "uvicorn.error"):
        for handler in logging.getLogger(ten).handlers:
            handler.setFormatter(dinh_dang)


_MAU_TOKEN_QUERY = re.compile(r"(?i)((?:^|[?&])token=)[^&#\s]*")


class CheTokenAccessLog(logging.Filter):
    """Che GIÁ TRỊ `token=` trong đường dẫn của dòng `uvicorn.access` (vd token khung giải
    `/jobs/N/giai/khung?token=…`) — mọi route, để không route nào mang token lọt vào log.

    uvicorn (h11/httptools) gọi `access_logger.info('%s - "%s %s HTTP/%s" %d', client, method,
    path_with_query, http_version, status)` ⇒ `record.args` là tuple 5 phần tử; tuple bất biến nên
    dựng lại cả tuple. Bản ghi khác dạng thì để nguyên."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and isinstance(args[2], str):
            record.args = (args[0], args[1], _MAU_TOKEN_QUERY.sub(r"\1<redacted>", args[2]), args[3], args[4])
        return True


def _che_token_trong_access_log() -> None:
    """Gắn bộ lọc vào LOGGER `uvicorn.access` (không phải handler: đổi handler là đổi nơi dòng chảy tới).
    Chạy trong `_lifespan`, SAU khi uvicorn dựng log config. Gắn đúng một lần."""
    lg = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, CheTokenAccessLog) for f in lg.filters):
        lg.addFilter(CheTokenAccessLog())


_dat_dinh_dang_log()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "jobs.db"
DOWNLOADS_DIR = DATA_DIR / "downloads"
COOKIES_DIR = DATA_DIR / "cookies"
# Chỗ jar Netscape tạm được sinh ra, thay vì thư mục tạm hệ thống: để
# quét dọn được mà không đụng tệp của tiến trình khác dùng cùng tiền tố
# (công cụ dòng lệnh chạy trên cùng máy).
COOKIE_TMP_DIR = DATA_DIR / "tmp"
STATIC_DIR = BASE_DIR / "static"
# Derived the same way `web/lifecycle.py` derives it from the DB path, so the
# writer and the reader can never disagree about where thumbnails live.
THUMBS_DIR = thumbs_dir_for(DB_PATH)

# One page of the library grid. The grid renders every row it is given, so the
# ceiling is the render cost, not the query.
VIDEOS_PAGE_SIZE = 200
MAX_VIDEOS_PAGE_SIZE = 1000

# Matches the CLI's own --max ceiling (cli.py: max=2000) — same core, same cap.
MAX_SO_LUONG = 2000
# Id TikTok đo được là 19 chữ số. Trần này để một id dài bất thường bị chặn ở
# cổng thay vì làm hệ tệp ném ra ngoài.
MAX_VIDEO_ID_LEN = 32
# Id video hợp lệ cho đường dẫn tệp: số trần (TikTok) hoặc `fb-`/`gd-` + ký tự chữ-số/gạch (id file
# Drive tới ~44 ký tự nên trần dài hơn). Vẫn là HÌNH DẠNG chặn traversal: không có `/`, `.`, NUL.
MAX_VIDEO_ID_TIEN_TO_LEN = 64
# Cộng tiền tố id của link lẻ đa nền tảng (`yt-`, `ig-`, …), lấy từ bảng nguồn để không chép hai nơi.
# `anh` = tệp ảnh của bài ảnh (`anh-<nt>-<id bài>-<NN>`): thumb và "Bỏ" nhận id ảnh.
_MAU_VIDEO_ID_TIEN_TO = re.compile(r"(?:fb|gd|anh|" + "|".join(TIEN_TO_ID_LINK_LE) + r")-[A-Za-z0-9_\-]+")
SSE_POLL_SECONDS = 1.0
_END_STATES = ("done", "failed", "interrupted")

# Hai worker, hai hàng đợi (xem `JobWorker`): `worker` = lane TikTok (giữ tên cũ), `worker_khac` =
# mọi nền tảng khác. `_lifespan` dựng lại `worker_khac` từ đường dẫn HIỆN TẠI lúc khởi động: test
# đổi `DB_PATH` rồi chạy lifespan (chỉ stub `worker`) thì luồng lane khác bám DB tạm của test,
# không bám DB thật đã đọc lúc import. Test thay `worker_khac` phải dùng `monkeypatch.setattr`.
def _loai_tru_lane_khac() -> tuple[str, ...]:
    """Nền tảng lane khác phải bỏ qua lúc nhận job: TẮT (bị chặn) ∪ hết trần giờ ∪ hết trần ngày ∪ không bật
    trong cấu hình. Đọc `DB_PATH` LÚC GỌI (không chụp lúc import) để bám DB mà test/lifespan đã đổi."""
    return pacer.nen_tang_loai_tru(DB_PATH)


worker = JobWorker(DB_PATH, DOWNLOADS_DIR, COOKIES_DIR, lane=models.LANE_TIKTOK)
worker_thay_logo = None
worker_khac = JobWorker(DB_PATH, DOWNLOADS_DIR, COOKIES_DIR, lane=models.LANE_KHAC,
                        loai_tru_fn=_loai_tru_lane_khac)

# Đặt biến này (giá trị bất kỳ, không rỗng) thì `_lifespan` KHÔNG khởi bộ kiểm định kỳ
# "đã vào bộ" — đường lùi tính năng mà không cần deploy lại.
ENV_TAT_LAP_VAO_BO = "VIDEODL_TAT_LAP_VAO_BO"


def _make_private_dir(path: Path) -> None:
    """Create `path` readable by this user only, and fix the mode if it is
    already there with looser bits.

    `mkdir(mode=0o700)` alone is not enough for either half: the mode argument
    is masked by umask (022 here → 0755), and it is ignored outright when the
    directory already exists. Measured on the mini 15/09: `web/data/cookies`
    stood at **755** and `jobs.db` at **644** on a box that has a second user
    account — the cookie jar this phase exists to protect was world-readable
    before any cookie had been dropped into it.
    """
    path.mkdir(parents=True, exist_ok=True)
    os.chmod(path, 0o700)


def prepare_data_dir(data_dir: Path, downloads_dir: Path, cookies_dir: Path,
                      db_path: Path, cookie_tmp_dir: Path) -> None:
    """Make the whole runtime-data tree private before the worker touches it."""
    _make_private_dir(data_dir)
    _make_private_dir(downloads_dir)
    _make_private_dir(cookies_dir)
    _make_private_dir(thumbs_dir_for(db_path))
    # jobs.db carries every job's URL and the email of whoever created it.
    # sqlite creates it on first connect, so tighten it here rather than at
    # creation; a path that does not exist yet is not worth crashing boot over.
    if db_path.exists():
        os.chmod(db_path, 0o600)
    # BẮT BUỘC truyền, KHÔNG có mặc định. Hàm này XOÁ tệp trong thư mục được
    # đưa vào, nên một mặc định trỏ về thư mục production là cái bẫy: người gọi
    # quên tham số thì quét nhầm prod mà không hề biết. Bản vá đầu của tôi cho
    # nó mặc định `COOKIE_TMP_DIR` và ba test cũ gọi thiếu — `pytest` vẫn xoá
    # jar thật, đúng cái lỗi đang đi sửa. Thiếu tham số bây giờ là TypeError.
    _make_private_dir(cookie_tmp_dir)
    downloader.COOKIE_TMP_DIR = str(cookie_tmp_dir)
    quet_jar_tam(cookie_tmp_dir)


def quet_jar_tam(tmp_dir: Path) -> int:
    """Xoá mọi jar cookie tạm còn sót, trả về số tệp đã xoá.

    Chạy lúc khởi động, TRƯỚC khi worker chạy, nên mọi thứ ở đây đều là rác của
    lượt trước. Cần thiết vì `download_all` chỉ xoá jar trong `finally`, mà
    SIGKILL không chạy `finally` — và launchd `KeepAlive=true` dựng lại ngay
    sau khi bị giết, nên nếu không quét thì mỗi lần bị giết lại để lại một tệp
    chứa cookie dạng văn bản thuần nằm mãi trên đĩa.
    """
    da_xoa = 0
    for f in tmp_dir.glob(f"{downloader.COOKIE_TMP_PREFIX}*"):
        try:
            f.unlink()
            da_xoa += 1
        except OSError:
            log.warning("không xoá được jar tạm còn sót: %s", f.name)
    if da_xoa:
        log.info("đã quét %d jar cookie tạm còn sót từ lượt chạy trước", da_xoa)
    return da_xoa


@asynccontextmanager
async def _lifespan(app: FastAPI):
    # Trước mọi thứ khác: từ đây mọi dòng log phải có giờ, kể cả dòng do chính
    # bước khởi động bên dưới sinh ra.
    _dong_dau_thoi_gian_vao_uvicorn()
    _che_token_trong_access_log()
    prepare_data_dir(DATA_DIR, DOWNLOADS_DIR, COOKIES_DIR, DB_PATH, COOKIE_TMP_DIR)
    # Dựng/di trú lược đồ TRƯỚC mọi thứ đọc nó. `worker.start()` cũng gọi
    # `init_db`, nhưng nó chạy SAU bước mồi admin bên dưới — và một cơ sở dữ
    # liệu có từ trước khi bảng `nguoi_dung` tồn tại sẽ làm bước mồi ném
    # `no such table` rồi giết cả tiến trình lúc khởi động. Đo được khi chạy
    # thật trên máy: "Application startup failed. Exiting."
    # `init_db` là idempotent (`CREATE TABLE IF NOT EXISTS` + ALTER dung thứ),
    # nên gọi hai lần không tốn gì.
    models.init_db(DB_PATH)
    _bao_cau_hinh_trinh_duyet()
    # Mồi admin từ env — CHỈ khi bảng chưa có admin nào (xem docstring của hàm).
    da_moi = models.moi_admin_tu_env(DB_PATH, admin_tu_env())
    if da_moi:
        log.info("mồi %d admin từ cấu hình máy (bảng trước đó chưa có admin nào)", da_moi)
    # Boot sweep ĐÚNG MỘT LẦN, trước khi worker nào start (worker sau mà tự quét sẽ đánh
    # `interrupted` job worker trước vừa nhận).
    quet_khoi_dong(DB_PATH)
    global worker_khac
    worker_khac = JobWorker(DB_PATH, DOWNLOADS_DIR, COOKIES_DIR, lane=models.LANE_KHAC,
                            loai_tru_fn=_loai_tru_lane_khac)
    worker.start()
    worker_khac.start()
    global worker_thay_logo  # TẮT trừ khi THAY_LOGO_BAT=1 + đủ cấu hình (web/thay_logo_worker.py:dung_tu_env)
    worker_thay_logo = thay_logo_worker.dung_tu_env(DATA_DIR, DB_PATH)
    if worker_thay_logo is not None:
        worker_thay_logo.start()
    # Bộ kiểm "đã vào bộ": ẩn video đã được copy vào bộ tự tìm, dọn tệp nguồn sau 7
    # ngày. Tắt nhanh bằng env nếu cần lùi mà không deploy lại.
    lap = None if os.environ.get(ENV_TAT_LAP_VAO_BO) else LapVaoBo(DB_PATH)
    if lap is not None:
        lap.start()
    try:
        yield
    finally:
        if worker_thay_logo is not None:  # dừng ĐẦU TIÊN, có trần thời gian, giết cả nhóm tiến trình con
            worker_thay_logo.stop()
        if lap is not None:
            lap.stop()
        worker_khac.stop()
        worker.stop()


app = FastAPI(title="TikTok Music Downloader", lifespan=_lifespan)

# The page shell and the two files it points at must be re-checked on every
# load. `no-cache` is not "do not store" — it is "revalidate before reuse", so
# the ETag Starlette already sends turns the usual hit into a cheap 304.
#
# Without this, splitting the styles and script out of index.html left a
# regression that only shows on the SECOND change to either file: Cloudflare
# caches .js and .css by default (120-minute edge TTL) when the origin sends
# no Cache-Control, while .html is not cached by default. A fresh index.html
# would then pair with a two-hour-old app.js — and that mismatch is silent,
# since a stale script simply stops finding the ids it expects.
REVALIDATE_PATHS = frozenset({"/", "/index.html", "/app.js", "/app.css",
                              "/settings.html", "/settings.js",
                              # Popup giải captcha nói giao thức với máy chủ (`ky`): bản JS cũ đứng
                              # cạnh máy chủ mới ⇒ mọi lô 400 tới khi tải lại trang. Phải tái kiểm.
                              "/giai-captcha-popup.js",
                              # Danh sách người nhận thiệp 20/10 đặt/sửa ngay trước ngày: bản cache
                              # 2 giờ ở edge sẽ chào nhầm hoặc bỏ sót người. Phải tái kiểm.
                              "/women-day-greeting.js", "/women-day-greetings.js"})
# Mọi .js/.css mà các trang nạp (kể cả các file app-*.js tách từ app.js) cũng phải tái kiểm: tập sinh từ chính các
# thẻ <script>/<link>, cùng nguồn với `?v=`, nên thêm file mới vào HTML là đủ.
REVALIDATE_PATHS = REVALIDATE_PATHS | gan_phien_ban_tai_nguyen.duong_dan_tai_nguyen_cua_cac_trang(STATIC_DIR)


# Nén phản hồi khi trình duyệt xin (`Accept-Encoding: gzip`). `/videos` của một thư viện
# lớn là hàng MB JSON (đo 02/10: 1000 video thật 1,73 MB ⇒ 0,24 MB gzip) đi qua tunnel
# mini ⇒ Cloudflare. Danh sách loại trừ mặc định của Starlette đã có `text/event-stream`
# (SSE `/jobs/{id}/events`) và `image/webp` (thumbnail đã nén sẵn); Starlette cũng bỏ qua
# 206 (Range) và body < `minimum_size`. Về SSE: TẠI SERVER, Starlette flush mỗi chunk
# (`Z_SYNC_FLUSH`) nên sự kiện KHÔNG bị đệm (reviewer đo 02/10); loại trừ là để tầng giữa
# (cloudflared / Cloudflare edge) không có lý do đệm một stream nén — vế tầng giữa CHƯA ĐO.
#
# ⚠ Thêm TRƯỚC `add_revalidate_header` ⇒ GZip nằm TRONG nó. Đặt ngoài thì GZip chỉ thấy
# body dạng stream do `BaseHTTPMiddleware` sinh ra (`more_body=True`) ⇒ bỏ qua
# `minimum_size`, nén cả `/healthz` 56 byte (đo 02/10). `Cache-Control` vẫn do lớp ngoài đặt.
#
# `compresslevel=4` (mặc định Starlette là 9): đo 02/10 trên mini, `/videos` 1000 hàng thật
# 1,73 MB ⇒ mức 9: 244 KB / 20,0 ms · mức 6: +1,1 % / 14,0 ms · mức 4: +8,1 % / 8,7 ms ·
# mức 1: +29,5 % / 5,6 ms. Mini dùng chung với autotest (load có lúc ~20) ⇒ chọn mức nhỏ
# nhất mà kích thước tăng ≤ ~10 %.
#
# `GZipTruMedia` = `GZipMiddleware` + bỏ qua video/ảnh/zip chuyển tiếp từ Cắt tutorial (theo đường, web/cat_tutorial_routes.py).
app.add_middleware(cat_tutorial_routes.GZipTruMedia, minimum_size=1000, compresslevel=4)


@app.middleware("http")
async def add_revalidate_header(request, call_next):
    response = await call_next(request)
    path = request.url.path
    # Mọi file của trang Thay logo (html/js/css, kể cả file đợt sau thêm) phải tái kiểm: JS cũ cache 2 giờ ở edge
    # cạnh HTML mới ⇒ hỏng âm thầm (không tìm thấy id, gửi trùng job).
    if path in REVALIDATE_PATHS or path.startswith("/thay-logo"):
        response.headers["Cache-Control"] = "no-cache"
    elif path.startswith("/cat-tutorial"):
        # Trang khung (cat-tutorial.html/.js/.css) + mọi thứ chuyển tiếp: tái kiểm. `setdefault` để GIỮ `no-store` mà
        # ui_server tự gửi cho JSON trạng thái của từng người (chặt hơn no-cache).
        response.headers.setdefault("Cache-Control", "no-cache")
    return response



class CreateJobRequest(BaseModel):
    """`nguoi_tao` (job creator) is deliberately NOT a client-supplied field:
    it comes from the verified Cloudflare Access JWT (`web/auth.py`), never
    from the body. Accepting this value from the client was an
    unauthenticated path-traversal vector into the cookie jar (see
    `cookies_path_for_user` in web/queue.py)."""

    url: str
    so_luong: int = Field(gt=0, le=MAX_SO_LUONG, description="Số video tối đa muốn tải")
    # Tuỳ chọn: bỏ trống lúc tạo thì hỏi lại lúc chia (màn nháp duyệt kiểu).
    # Không đặt `max_length` ở đây — sai độ dài phải trả 400 kèm câu rõ
    # (`_chuan_hoa_truong_tuy_chon`), không phải 422 của FastAPI.
    usecase: str | None = None
    insight_goc: str | None = None
    # Chế độ tải: video (mặc định ≡ hôm nay, client cũ không gửi) | anh | ca_hai. Giá trị lạ ⇒ 422 của FastAPI.
    # Khác video mà cờ `VIDEODL_TAI_ANH_BAT` tắt ⇒ 400 (xem `create_job`).
    loai_tai: Literal["video", "anh", "ca_hai"] = LOAI_VIDEO


# Ô nhập nhận NHIỀU link video lẻ (mỗi dòng một link, cùng nền tảng). Trần số link một lượt, và trần độ dài cả
# khối để một thân yêu cầu khổng lồ không bị tách dòng/nhận dạng từng link rồi mới bị từ chối.
MAX_LINK_MOT_JOB = 50
# Trần ô số lượng cho job kênh/tab/playlist YouTube (08/10/2026; chưa đo nhu cầu thật). Chạm trần giờ GIỮA job thì job
# DỪNG (không chờ): 30 video ≈ 2 lượt liệt kê + 30 lượt tải ≈ nửa trần IP YouTube 60 lượt/giờ toàn hệ thống
# (`web/pacer.py`), chừa nửa còn lại cho người khác; 50 video ≈ 53 lượt thì chỉ cần ai đó đã dùng ≥ 8 lượt là job hỏng.
MAX_VIDEO_KENH_YOUTUBE = 30
# Trần ô số lượng cho job Facebook page (R-09, Đường A không cookie): khách chỉ thấy ≈16–50 video đầu rồi gặp tường đăng
# nhập, nên xin nhiều hơn là vô nghĩa. 1 lượt mở trang + 20 lượt tải = 21 < trần IP Facebook 30 lượt/giờ (`web/pacer.py`).
MAX_VIDEO_TRANG_FB = 20
MAX_KY_TU_O_LINK = MAX_LINK_MOT_JOB * 2048


_TEN_LOAI_TAI = {LOAI_VIDEO: "Video", LOAI_ANH: "Ảnh", LOAI_CA_HAI: "Cả hai"}


def _cau_khong_ho_tro_loai(nguon, link: str, loai: str) -> str:
    """Câu 400 khi nguồn NHẬN link nhưng không hỗ trợ loại tải đã chọn — nói rõ nguồn nào, còn chọn được gì."""
    con_lai = sorted(loai_ho_tro_cua(nguon, link), key=list(_TEN_LOAI_TAI).index)
    if isinstance(nguon, FacebookTrang) and loai == LOAI_CA_HAI:
        return "Facebook page: chọn Video hoặc Ảnh (một lượt chỉ lấy một tab)"
    return (f"{nguon.mo_ta_url} không hỗ trợ tải {_TEN_LOAI_TAI[loai]} cho link này"
            f" (chỉ chọn được: {', '.join(_TEN_LOAI_TAI[x] for x in con_lai) or 'không có'})")


def _nguon_cho_link(link: str, loai: str):
    """`chon_nguon(link, loai)`; khi xin ảnh/cả hai mà nguồn nhận link nhưng không hỗ trợ loại ⇒ 400 nói rõ lý do
    (chế độ video giữ nguyên: link không nguồn nào nhận ⇒ None, câu 400 chung ở `create_job`)."""
    nguon = chon_nguon(link, loai)
    if nguon is None and loai != LOAI_VIDEO:
        co_nhan = chon_nguon_moi_loai(link)
        if co_nhan is not None:
            raise HTTPException(status_code=400, detail=_cau_khong_ho_tro_loai(co_nhan, link, loai))
    return nguon


def _chon_nguon_cho_o_nhap(links: list[str], loai: str = LOAI_VIDEO):
    """`(nguồn, nền tảng)` cho nội dung ô nhập, hoặc ném `HTTPException(400)` cho lỗi nhiều link.

    Một link: đúng như trước (nguồn nhận hoặc None). Nhiều link: TẤT CẢ phải là link video lẻ (`LinkLe`) CÙNG
    một nền tảng — trang TikTok music/tag/profile, Ads Library, thư mục Drive vẫn MỘT URL mỗi lượt. Link lẻ
    mà nền tảng chưa bật ⇒ 400 nói rõ (nền tảng nằm trong bảng nhưng cấu hình chưa bật); kênh/playlist YouTube
    (`YoutubeKenh`) chịu cùng cổng đó.

    `loai` (video | anh | ca_hai) đi vào MỌI link: nguồn không hỗ trợ loại ⇒ 400 (`_nguon_cho_link`)."""
    if not links:
        return None, None
    nguon = _nguon_cho_link(links[0], loai)
    if len(links) > 1:
        for i, link in enumerate(links, start=1):
            n = _nguon_cho_link(link, loai)
            if not isinstance(n, LinkLe):
                raise HTTPException(
                    status_code=400,
                    detail=f"nhiều link chỉ nhận link video lẻ; link thứ {i} không phải "
                           f"({n.mo_ta_url if n is not None else 'không nhận ra'})")
        nen_tang = {nguon.nen_tang(link) for link in links}
        if len(nen_tang) > 1:
            raise HTTPException(
                status_code=400,
                detail=f"mọi link trong một lượt phải cùng một nền tảng (đang có: {', '.join(sorted(nen_tang))})")
    if nguon is None:
        return None, None
    nen_tang_job = nguon.nen_tang(links[0])
    if isinstance(nguon, NGUON_YT_DLP_NEN_TANG_KHAC) and nen_tang_job not in nen_tang_bat():
        raise HTTPException(
            status_code=400,
            detail=f"nền tảng {nen_tang_job} chưa bật (đang bật: {', '.join(sorted(nen_tang_bat())) or 'không có'})")
    return nguon, nen_tang_job


def _chuan_hoa_truong_tuy_chon(gia_tri: str | None, toi_da: int, ten_truong: str) -> str | None:
    """Chuẩn hoá một trường tuỳ chọn kiểu chữ trong `CreateJobRequest`.

    `None` hoặc chuỗi chỉ toàn khoảng trắng ⇒ coi như KHÔNG điền, trả `None`
    — đây là điều giữ hành vi của client cũ (không gửi trường) nguyên vẹn.
    Có nội dung mà vượt trần ⇒ `ValueError` để route đổi thành 400 (cùng kiểu
    lỗi `models_cum.kiem_nhan` dùng ở `/cum`)."""
    if gia_tri is None:
        return None
    chuan = models_cum.chuan_hoa_chu(gia_tri)
    if not chuan:
        return None
    if len(chuan) > toi_da:
        raise ValueError(f"{ten_truong} không được quá {toi_da} ký tự")
    return chuan


def _la_admin(email: str) -> bool:
    """Một cửa duy nhất hỏi "người này có phải admin không", và nó LUÔN mang
    `DB_PATH` theo. Gọi thẳng `is_admin(email)` ở đâu đó sẽ lặng lẽ rơi về env
    — tức bỏ qua mọi thay đổi quản trị làm trên giao diện."""
    return is_admin(email, DB_PATH)


def require_admin(nguoi_tao: str = Depends(require_user)) -> str:
    """Dependency cho các route quản trị. 403, không phải ẩn nút.

    Kiểm ở SERVER mỗi lượt gọi. Giấu nút trên giao diện không phải phân quyền —
    người thường vẫn gọi thẳng API được.
    """
    if not _la_admin(nguoi_tao):
        raise HTTPException(status_code=403, detail="cần quyền quản trị")
    return nguoi_tao


@app.get("/healthz", response_model=None)
def healthz() -> dict | JSONResponse:
    """The one unauthenticated route. `launchctl`/KeepAlive and the local
    probe in the handover checklist reach it over loopback with no Access
    JWT, and it discloses nothing but liveness — the worker part is a CODE
    only (no error text, no paths): "ok" · "chet" (thread gone) · "loi_lap"
    (current loop failing, or a job stuck unmarked) · "cho_dia" (waiting: disk below the
    new-job threshold). HTTP stays 200 for worker states: the web side is up either way, and
    deploy scripts gate on the status code.

    NGOẠI LỆ duy nhất — lỗi CẤU HÌNH trình duyệt: `VIDEODL_PATCHRIGHT` bật mà thiếu gói patchright
    (job TikTok lặng lẽ lùi về chromium-headless-shell) hoặc thiếu Chrome thật (launch vỡ) ⇒ HTTP 503,
    `status="loi_cau_hinh"`, `trinh_duyet=<mã>`. Cổng `healthz==200` của deploy (sau bước cài phụ thuộc #111)
    nhờ đó DỪNG thay vì báo xong. Cờ tắt hoặc đủ gói ⇒ phản hồi y hệt trước (không thêm khoá)."""
    ma_tiktok = _ma_worker(worker.trang_thai())
    ra = {"status": "ok", "worker": ma_tiktok,
          "lanes": {"tiktok": ma_tiktok, "khac": _ma_worker(worker_khac.trang_thai())}}
    ma_td = trinh_duyet_patchright.kiem_cau_hinh()
    if ma_td in trinh_duyet_patchright.MA_LOI:
        return JSONResponse(status_code=503, content={**ra, "status": "loi_cau_hinh", "trinh_duyet": ma_td})
    return ra


def _bao_cau_hinh_trinh_duyet() -> str:
    """Log lúc khởi động: cờ bật mà thiếu gói/Chrome ⇒ ERROR (một lần, dễ grep); đủ ⇒ INFO; tắt ⇒ im.
    Không chặn khởi động: web và lane khác vẫn phục vụ; /healthz báo 503 cho deploy và người vận hành."""
    ma = trinh_duyet_patchright.kiem_cau_hinh()
    if ma in trinh_duyet_patchright.MA_LOI:
        log.error("[trinh-duyet] %s bật nhưng %s — job TikTok sẽ %s; /healthz trả 503",
                  trinh_duyet_patchright.ENV_PATCHRIGHT, ma,
                  "lùi về Playwright (headless-shell)" if ma == trinh_duyet_patchright.MA_THIEU_GOI
                  else "vỡ lúc mở Chrome")
    elif ma == trinh_duyet_patchright.MA_OK:
        log.info("[trinh-duyet] cau-hinh=ok (patchright + Chrome thật)")
    return ma


def _ma_worker(tt: dict) -> str:
    """Mã healthz của MỘT lane — mỗi lane tự phán, không gộp: một lane chết không được bị lane
    còn lại che đi (và ngược lại)."""
    return ("chet" if not tt["song"] else "loi_lap" if tt["loi_lien_tiep"] > 0 or tt.get("job_ket")
            else "cho_dia" if tt["cho_dia"] else "ok")


@app.get("/admin/worker")
def admin_worker(nguoi_tao: str = Depends(require_admin)) -> dict:
    """Chi tiết trạng thái worker cho badge quản trị (loại lỗi, số lần lặp, lý do chờ đĩa).
    Các trường phẳng là của lane TikTok (badge hiện có đọc chúng); `lanes` có đủ từng lane."""
    tiktok = worker.trang_thai()
    return {**tiktok, "lanes": {"tiktok": tiktok, "khac": worker_khac.trang_thai()},
            # Nền tảng link lẻ đang bị TẮT sau tín hiệu chặn: `{nen_tang: {luc, ly_do}}`, rỗng = không nền tảng nào.
            "nen_tang_tat": pacer.nen_tang_dang_tat(DB_PATH)}


@app.post("/admin/nen-tang/{nen_tang}/bat")
def admin_bat_nen_tang(nen_tang: str, nguoi_tao: str = Depends(require_admin)) -> dict:
    """Bật lại một nền tảng đã bị tắt sau tín hiệu chặn. Không có tự bật theo giờ: người vận hành xem tình hình
    (IP còn bị gắn cờ không?) rồi mới bật. Chỉ nền tảng có bộ điều tốc (link lẻ) — tên khác ⇒ 404."""
    if nen_tang not in pacer.TRAN:
        raise HTTPException(status_code=404, detail="nền tảng không có bộ điều tốc")
    da_tat = pacer.bat_lai(DB_PATH, nen_tang)
    log.warning("admin bật lại nền tảng %s (trước đó %s)", nen_tang, "đang tắt" if da_tat else "không tắt")
    return {"nen_tang": nen_tang, "da_bat_lai": da_tat}


# Cột nội bộ của hàng job: không phải dữ liệu cho người dùng nên không ra API/SSE.
# `ua_job` là UA ghim cho scraper (profile persist) — lộ ra chỉ thêm một khoá `null`
# vào mọi phản hồi và khoá giao diện vào thứ có thể đổi. Bỏ ở tầng trả về, KHÔNG xoá
# cột DB (worker vẫn đọc nó qua `models.chon_ua_job`).
#
# `vao_trang_thai_luc` / `so_lan_giai_ngay`: mốc và bộ đếm của luồng giải captcha — chỉ để máy chủ
# đếm 5 phút / 24 giờ / trần "Tôi giải ngay"; giao diện cần "còn mấy lần" thì dùng `giai_con_luot`.
_COT_JOB_NOI_BO = ("ua_job", "vao_trang_thai_luc", "so_lan_giai_ngay")


def _job_ra_api(job: dict) -> dict:
    """Bản sao của hàng job không còn các cột nội bộ (`_COT_JOB_NOI_BO`). Job đang ở bước người
    giải captcha mang thêm `giai_con_luot` (số lần "Tôi giải ngay" còn lại) — không bao giờ có ở
    job thường, nên cờ TẮT ⇒ phản hồi y hệt trước."""
    ra = {k: v for k, v in job.items() if k not in _COT_JOB_NOI_BO}
    if job.get("trang_thai") in giai_captcha.TRANG_THAI_GIAI:
        ra["giai_con_luot"] = models_giai_captcha.giai_con_luot(job)
    return ra


@app.post("/jobs")
def create_job(payload: CreateJobRequest,
               nguoi_tao: str = Depends(require_user)) -> dict:
    # Gate CHẠY TRƯỚC validate URL: `should_reject_new_job` là cổng chặn job
    # mới khi Drive đang backpressure hoặc đĩa sắp đầy — phải chặn trước khi
    # tốn bất cứ việc gì khác cho job này.
    rejection = should_reject_new_job(downloads_dir=DOWNLOADS_DIR)
    if rejection is not None:
        raise HTTPException(status_code=503, detail=rejection)
    # Trần ngày theo cookie. Cũng chạy TRƯỚC khi ghi hàng job, cùng lý do như
    # gate trên: một lượt bị chặn không được để lại hàng 'pending' ma.
    links = tach_link(payload.url)
    if len(payload.url) > MAX_KY_TU_O_LINK or len(links) > MAX_LINK_MOT_JOB:
        raise HTTPException(status_code=400, detail=f"tối đa {MAX_LINK_MOT_JOB} link mỗi lượt")
    # Cổng cờ tải ảnh: tắt thì job ảnh KHÔNG được tạo (không để lại hàng pending ma, không chạy như video).
    if payload.loai_tai != LOAI_VIDEO and not tai_anh_dang_bat():
        raise HTTPException(status_code=400, detail="tính năng tải ảnh đang tắt; chọn chế độ Video")
    nguon, nen_tang = _chon_nguon_cho_o_nhap(links, payload.loai_tai)
    # Nền tảng đang TẮT sau tín hiệu chặn: từ chối ngay (job nhận vào chỉ nằm im, không ai giải thích). Chạm trần
    # giờ/ngày thì VẪN nhận — trần tự mở, job chờ trong hàng.
    if nen_tang in pacer.TRAN and nen_tang in pacer.nen_tang_dang_tat(DB_PATH):
        raise HTTPException(
            status_code=503,
            detail=f"{TEN_HIEN_THI.get(nen_tang, nen_tang)} tạm tắt do bị chặn, admin bật lại")
    so_luong = payload.so_luong
    if isinstance(nguon, LinkLe):
        # Link lẻ: số video = số link dán vào; ô "số lượng" không có nghĩa ở đây.
        so_luong = len(links)
    elif isinstance(nguon, YoutubeKenh) and so_luong > MAX_VIDEO_KENH_YOUTUBE:
        # Liệt kê kênh tốn 1 lượt / 20 mục, tải tốn 1 lượt / video, trên trần IP YouTube CẢ HỆ THỐNG 60 lượt/giờ:
        # N lớn ăn hết trần của mọi người (N ≳ 1180 thì riêng liệt kê đã chạm trần ⇒ 0 video).
        raise HTTPException(
            status_code=400,
            detail=(f"kênh/playlist YouTube tối đa {MAX_VIDEO_KENH_YOUTUBE} video mỗi lượt (giới hạn chung cả "
                    f"công ty ≈30 video YouTube/giờ); hãy giảm ô số lượng"))
    elif isinstance(nguon, FacebookTrang) and so_luong > MAX_VIDEO_TRANG_FB:
        raise HTTPException(
            status_code=400,
            detail=(f"Facebook page tối đa {MAX_VIDEO_TRANG_FB} video mỗi lượt (không cookie, khách chỉ thấy khoảng "
                    f"16–50 video đầu); hãy giảm ô số lượng"))
    # Trần ngày theo cookie là trần của tài khoản TikTok: chỉ áp cho job TikTok (và URL không nguồn nào
    # nhận, vẫn đi cổng này trước khi 400 như cũ). Job nền tảng khác có trần IP riêng ở `web/pacer.py`.
    if nguon is None or nen_tang == models.NEN_TANG_MAC_DINH:
        over_cap = daily_cap_rejection(db_path=DB_PATH, cookies_dir=COOKIES_DIR,
                                       nguoi_tao=nguoi_tao, so_luong=so_luong)
        if over_cap is not None:
            raise HTTPException(status_code=429, detail=over_cap)
    if nguon is None:
        if is_search_tab_khong_ho_tro(payload.url):
            raise HTTPException(
                status_code=400,
                detail=("tab tìm kiếm TikTok này (người dùng/ảnh/live...) không liệt kê video để tải hàng loạt; "
                        "hãy mở tab Video hoặc Top của kết quả tìm kiếm rồi dán lại link"))
        raise HTTPException(
            status_code=400,
            detail=f"url không được nhận. Link hỗ trợ: {mo_ta_cac_nguon()}",
        )
    # Cùng luật chuẩn hoá/độ dài `models_cum` dùng cho `/cum`. `insight_goc`
    # không có trần riêng trong `models_cum` — trần duy nhất áp lên nó là
    # `INSIGHT_CON_TOI_DA` trên CHUỖI GHÉP "insight gốc + kiểu"
    # (`ten_insight_con`), và vì kiểu chưa tồn tại lúc tạo job, dùng nguyên
    # trần đó cho một mình `insight_goc` là biên RỘNG HƠN cái sẽ áp lúc chia —
    # không phát minh số mới, và không chặn nhầm cái sẽ được `kiem_nhan` chấp
    # nhận sau này.
    try:
        usecase = _chuan_hoa_truong_tuy_chon(payload.usecase, models_cum.USECASE_TOI_DA, "usecase")
        insight_goc = _chuan_hoa_truong_tuy_chon(
            payload.insight_goc, models_cum.INSIGHT_CON_TOI_DA, "insight gốc")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # Nhiều link lưu nguyên khối, mỗi dòng một link (không thêm cột/bảng): `jobs.url` vẫn là MỘT chuỗi.
    job_id = models.create_job(DB_PATH, "\n".join(links), so_luong, nguoi_tao,
                               usecase=usecase, insight_goc=insight_goc, nen_tang=nen_tang,
                               loai_tai=payload.loai_tai)
    job = models.get_job(DB_PATH, job_id)
    assert job is not None  # vừa tạo xong, không thể vắng
    return _job_ra_api(job)


@app.get("/jobs")
def list_jobs(nguoi_tao: str = Depends(require_user)) -> list[dict]:
    """Chỉ lượt của chính mình; admin thấy hết.

    User chốt 16/09 khi chuẩn bị mở cho cả team. Hàng job mang URL người khác
    tìm gì, email của họ, và `ly_do_dung` — trong đó có mã trạng thái cookie
    cá nhân (hết hạn / chưa đăng nhập). Lọc ở ĐÂY chứ không ở giao diện: ẩn
    trên màn hình mà API vẫn trả thì chưa sửa gì cả.
    """
    jobs = [_job_ra_api(j) for j in
            models.list_jobs(DB_PATH, None if _la_admin(nguoi_tao) else nguoi_tao)]
    # `vi_tri` chỉ có nghĩa với job đang chờ, nên chỉ job đang chờ mang nó.
    # Gắn ở đây thay vì để giao diện tự đếm: trang chỉ thấy job CỦA MÌNH,
    # nên nếu nó tự đếm thì nó đếm thiếu đúng phần hàng đợi của người khác —
    # ra một con số nhỏ hơn sự thật và không ai phát hiện.
    vi_tri = models.vi_tri_hang_doi(DB_PATH, [j["id"] for j in jobs])
    for j in jobs:
        if j["id"] in vi_tri:
            j["vi_tri"] = vi_tri[j["id"]]
    return jobs


# Jar thật trên mini đo 10 196 B. Trần rộng gấp ~25 lần là đủ cho mọi bản
# xuất Cookie-Editor mà vẫn chặn được việc ai đó đẩy một tệp lớn qua đường này.
MAX_COOKIE_BODY = 256 * 1024

# Trần CỨNG cho trần: giao diện quản trị không được thành cửa tắt lưới. Ai cần
# vượt số này thì phải đụng vào code, tức phải có người soát — đó là điểm.
# Neo vào mặc định đang chạy (20 lượt / 1000 video), gấp 5 lần.
MAX_TRAN_LUOT = 100
MAX_TRAN_VIDEO = 5000


class CookieBody(BaseModel):
    json_cookie: str = Field(alias="json", max_length=MAX_COOKIE_BODY,
                             description="Chuỗi JSON xuất từ Cookie-Editor")


def _trang_thai_cookie(nguoi_tao: str, nen_tang: str = "tiktok") -> dict:
    """What this person's jar looks like, said in codes and timestamps only.

    Not one byte of the jar leaves through here. `ly_do_jar_khong_dung_duoc`
    returns a code from a closed set; the rest is an expiry, an mtime, and
    `van_tay` — 8 hex characters of a SHA-256 over the file. A digest is not
    a byte of the file and cannot be run backwards into one, but it is worth
    naming precisely, because the guarantee this docstring makes is
    structural and a reader has to be able to check it: no branch here can
    return file contents.

    `van_tay` exists so replacing a cookie is VERIFIABLE. The TikTok account
    name is not in the jar (`cookies.py::COOKIE_DANG_NHAP` — sessionid and
    friends, no username), so the page cannot say which account this is
    without asking TikTok, which the user declined on 21/09. What it can do
    is let them tell one jar from another: paste a new cookie, watch these 8
    characters change, and know the replacement landed.
    """
    duong_dan = cookies_path_for_user(COOKIES_DIR, nguoi_tao, nen_tang)
    if duong_dan is None:
        return {"co_jar": False, "trang_thai": None,
                "het_han": None, "cap_nhat_luc": None, "van_tay": None}
    ma = ly_do_jar_khong_dung_duoc(duong_dan, nen_tang=nen_tang)
    mtime = Path(duong_dan).stat().st_mtime
    ra = {
        "co_jar": True,
        "trang_thai": ma or "dung_duoc",
        "het_han": han_dung_nhat(duong_dan, nen_tang),
        "cap_nhat_luc": datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat(),
        "van_tay": _van_tay_jar(duong_dan),
    }
    if nen_tang == "instagram" and ma is None and _ig_gan_nhat_mat_phien(nguoi_tao, mtime):
        # Thẻ ĐỎ: jar còn hạn nhưng job IG gần nhất đã dừng vì mất phiên / bị IG chặn SAU lần dán gần nhất.
        ra["trang_thai"] = STOP_IG_MAT_PHIEN
    return ra


def _ig_gan_nhat_mat_phien(nguoi_tao: str, mtime_jar: float) -> bool:
    """Job IG gần nhất của người này dừng `ig_mat_phien` và được tạo SAU lần dán jar gần nhất (dán lại jar ⇒ hết đỏ)."""
    job = models.job_gan_nhat_cua_nguoi(DB_PATH, nguoi_tao, "instagram")
    if job is None or job["ly_do_dung"] != STOP_IG_MAT_PHIEN:
        return False
    try:
        return datetime.fromisoformat(job["tao_luc"]).timestamp() > mtime_jar
    except ValueError:
        return False


def _van_tay_jar(duong_dan: str) -> str | None:
    """8 ký tự hex của SHA-256 trên nội dung jar. `None` nếu không đọc được.

    Đọc trượt trả `None` chứ không ném: trang Cài đặt phải hiện được trạng
    thái của một jar hỏng — đó đúng là lúc người dùng cần nhìn nó nhất.
    """
    try:
        return hashlib.sha256(Path(duong_dan).read_bytes()).hexdigest()[:8]
    except OSError:
        return None


@app.get("/me")
def me(nguoi_tao: str = Depends(require_user)) -> dict:
    """Who the browser is, as the server sees it.

    The page has no other way to know: identity arrives in a header that
    Cloudflare Access sets and JavaScript cannot read.
    """
    # Ghi nhận ở ĐÂY vì `/me` là lời gọi đầu tiên của cả hai trang. Không ghi
    # thì bảng người dùng chỉ có người đã TẠO JOB, và trang Quản trị sẽ không
    # thấy người mới vào — đúng lúc admin cần thấy họ để đặt trần.
    try:
        models.ghi_nhan_nguoi_dung(DB_PATH, nguoi_tao)
    except Exception as exc:  # noqa: BLE001 — sổ danh bạ hỏng không được chặn đăng nhập
        log.warning("không ghi được người dùng %s (%s)", nguoi_tao, type(exc).__name__)
    return {"email": nguoi_tao, "la_admin": _la_admin(nguoi_tao)}


@app.get("/tinh-nang")
def tinh_nang(nguoi_tao: str = Depends(require_user)) -> dict:
    """Tool đang làm được gì, đọc thẳng từ code và cấu hình đang chạy — cho trang Hướng dẫn.

    Trang Hướng dẫn KHÔNG chép số: mọi trần và mọi nền tảng ở đây là hằng thật (hoặc cờ
    `VIDEODL_NEN_TANG_BAT` đang áp), nên đổi trần hay bật nền tảng thì trang đổi theo, không
    ai phải nhớ sửa chữ. Chỉ trả hằng và cờ: không đường dẫn, không email, không gì của cookie.
    """
    tn = {
        "nguon": [{"ten": n.ten, "mo_ta": n.mo_ta_url} for n in NGUON],
        "nen_tang_link_le": sorted(NEN_TANG_LINK_LE),
        "nen_tang_bat": sorted(nen_tang_bat()),
        # Đang TẮT sau tín hiệu chặn (`create_job` trả 503). Chỉ TÊN: cột `ly_do` có thể mang chữ lỗi của nền tảng.
        "nen_tang_tam_tat": sorted(pacer.nen_tang_dang_tat(DB_PATH)),
        "ten_hien_thi": TEN_HIEN_THI,
        "thay_logo_bat": worker_thay_logo is not None,
        # Tab "Cắt tutorial" (env `CAT_TUTORIAL_BAT=1`): link nav + trang cat-tutorial.html đọc cờ này để hiện/ẩn.
        "cat_tutorial_bat": cat_tutorial_routes.dang_bat(),
        "tran": {
            "thay_logo_video_mot_luot": thay_logo_routes.TRAN_VIDEO_MOT_JOB,
            "so_luong_mot_luot": MAX_SO_LUONG,
            "link_mot_luot": MAX_LINK_MOT_JOB,
            "video_kenh_youtube": MAX_VIDEO_KENH_YOUTUBE,
            "video_trang_facebook": MAX_VIDEO_TRANG_FB,
            "thoi_luong_video_giay": TRAN_THOI_LUONG_GIAY,
            "dung_luong_video_mb": TRAN_DUNG_LUONG_BYTE // (1024 * 1024),
            "tiktok_moi_ngay": {
                "luot": MAX_JOBS_PER_COOKIE_PER_DAY,
                "video": MAX_VIDEOS_PER_COOKIE_PER_DAY,
                "trang_index": MAX_INDEX_PAGES_PER_COOKIE_PER_DAY,
            },
            # Bộ điều tốc IP chung cả hệ thống (`web/pacer.py::TRAN`), theo từng nền tảng.
            "ip_moi_nen_tang": {nt: {"gio": g, "ngay": n} for nt, (g, n) in pacer.TRAN.items()},
        },
    }
    if tai_anh_dang_bat():
        # Tải ảnh: chỉ có khoá khi cờ `VIDEODL_TAI_ANH_BAT` BẬT (cờ tắt ⇒ phản hồi đúng như trước khi có tính năng).
        # `nen_tang_anh` = nền tảng có ảnh ∩ `VIDEODL_NEN_TANG_BAT`. Chỉ bool và tên nền tảng.
        tn["tai_anh_bat"] = True
        tn["nen_tang_anh"] = sorted(NEN_TANG_CO_ANH & nen_tang_bat())
    if thay_logo_lam_lai.khoanh_chay_lai_bat():
        # Thay logo "khoanh xong máy làm lại" (cờ `THAY_LOGO_KHOANH_CHAY_LAI=bat`): cờ tắt ⇒ không có khoá (tập khoá cũ).
        tn["khoanh_chay_lai"] = True
    return tn


@app.get("/me/cookie")
def get_my_cookie(nguoi_tao: str = Depends(require_user)) -> dict:
    return _trang_thai_cookie(nguoi_tao)


@app.get("/me/quota")
def my_quota(nguoi_tao: str = Depends(require_user)) -> dict:
    """Hôm nay tôi đã dùng bao nhiêu, trên trần bao nhiêu.

    Đọc lại ĐÚNG ba bộ đếm mà `daily_cap_rejection` dùng để từ chối, không
    dựng công thức riêng: một trang hạn mức tính theo cách khác với cổng chặn
    sẽ nói "còn 5 lượt" đúng lúc cổng trả 429, và người dùng không có cách nào
    biết bên nào đúng.

    `theo` = "cookie": trần tính theo TÀI KHOẢN TIKTOK, không theo người. Ai
    chưa dán cookie thì dùng chung một túi với mọi người chưa dán — nói ra ở
    đây vì nhìn con số mà không biết điều đó sẽ tưởng mình bị trừ oan.
    """
    return {
        "theo": "cookie",
        "an_danh": cookies_path_for_user(COOKIES_DIR, nguoi_tao) is None,
        "luot_tai": {
            "da_dung": jobs_today_for_cookie(DB_PATH, COOKIES_DIR, nguoi_tao),
            "tran": MAX_JOBS_PER_COOKIE_PER_DAY,
        },
        "video": {
            "da_dung": videos_today_for_cookie(DB_PATH, COOKIES_DIR, nguoi_tao),
            "tran": MAX_VIDEOS_PER_COOKIE_PER_DAY,
        },
        "trang_index": {
            "da_dung": pages_today_for_cookie(DB_PATH, COOKIES_DIR, nguoi_tao),
            "tran": MAX_INDEX_PAGES_PER_COOKIE_PER_DAY,
        },
    }


@app.put("/me/cookie")
def put_my_cookie(body: CookieBody,
                  nguoi_tao: str = Depends(require_user)) -> dict:
    """Accept a jar only after proving it works, then swap it in atomically.

    Order matters and is the point of this function. The jar is written to a
    temp file first and checked there; a jar that fails the check never
    reaches the place jobs read from, so a bad paste cannot replace a working
    cookie with a broken one. The swap is `os.replace`, which is atomic, so a
    job resolving its jar at that instant sees the old file or the new one
    and never a half-written one.

    The temp file is named with `downloader.COOKIE_TMP_PREFIX` on purpose:
    `quet_jar_tam` sweeps that prefix at startup, so a crash between write and
    replace cannot leave readable cookies lying on a shared machine.

    Safe to use while your own job runs: `download_all` resolves the path and
    converts to a temp Netscape jar when it starts, so it is not reading this
    file mid-flight.
    """
    _nhan_jar(body, nguoi_tao, "tiktok")
    log.info("me/cookie: đã nhận jar mới")
    return _trang_thai_cookie(nguoi_tao)


def _nhan_jar(body: "CookieBody", nguoi_tao: str, nen_tang: str) -> None:
    """Kiểm jar ở tệp tạm rồi `os.replace` vào đúng jar CỦA NỀN TẢNG NÀY (xem `put_my_cookie`). Jar nền tảng khác
    của cùng người không bao giờ bị đọc hay ghi ở đây (TikTok giữ nguyên từng byte khi nạp/xoá cookie IG)."""
    cookies_dir = COOKIES_DIR
    _make_private_dir(cookies_dir)
    dich = cookie_jar_path(cookies_dir, nguoi_tao, nen_tang)
    tmp_dir = Path(downloader.COOKIE_TMP_DIR)
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tam = tmp_dir / f"{downloader.COOKIE_TMP_PREFIX}me-{dich.stem}.json"

    # 0600 from the first byte, not chmod-after-write: between the two there
    # is a window where another account on this shared machine could read it.
    fd = os.open(tam, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(body.json_cookie)
        ma = ly_do_jar_khong_dung_duoc(str(tam), nen_tang=nen_tang)
        if ma is not None:
            # Chỉ MÃ ra ngoài. `detail` đi thẳng vào JSON trả về và vào log,
            # nên bất cứ thứ gì lấy từ nội dung tệp đặt vào đây là rò.
            log.info("me/cookie: từ chối, mã=%s", ma)
            raise HTTPException(status_code=400, detail=ma)
        os.replace(tam, dich)
    finally:
        # Trượt ở đâu cũng không để lại cookie đọc được trên đĩa. `os.replace`
        # thành công thì `tam` đã biến mất, nên `missing_ok`.
        tam.unlink(missing_ok=True)


@app.get("/me/cookie/instagram")
def get_my_cookie_instagram(nguoi_tao: str = Depends(require_user)) -> dict:
    return _trang_thai_cookie(nguoi_tao, "instagram")


@app.put("/me/cookie/instagram")
def put_my_cookie_instagram(body: CookieBody, nguoi_tao: str = Depends(require_user)) -> dict:
    """Nạp jar Instagram (tài khoản PHỤ) theo đúng khuôn `PUT /me/cookie`: kiểm ở tệp tạm, không có cookie
    instagram.com ⇒ 400 và jar IG cũ giữ nguyên. Chỉ ghi `<sha256>.instagram.json`; jar TikTok không bị đụng."""
    _nhan_jar(body, nguoi_tao, "instagram")
    log.info("me/cookie/instagram: đã nhận jar mới")
    return _trang_thai_cookie(nguoi_tao, "instagram")


@app.delete("/me/cookie/instagram", status_code=204, response_model=None)
def delete_my_cookie_instagram(nguoi_tao: str = Depends(require_user)) -> None:
    cookie_jar_path(COOKIES_DIR, nguoi_tao, "instagram").unlink(missing_ok=True)


@app.delete("/me/cookie", status_code=204, response_model=None)
def delete_my_cookie(nguoi_tao: str = Depends(require_user)) -> None:
    cookie_jar_path(COOKIES_DIR, nguoi_tao).unlink(missing_ok=True)


class CapNhatNguoiDung(BaseModel):
    la_admin: bool | None = None
    tran_luot: int | None = Field(default=None, ge=1, le=MAX_TRAN_LUOT)
    tran_video: int | None = Field(default=None, ge=1, le=MAX_TRAN_VIDEO)


@app.get("/admin/nguoi-dung")
def admin_liet_ke(nguoi_tao: str = Depends(require_admin)) -> dict:
    """Bảng người dùng cho trang Quản trị, kèm số đã dùng hôm nay.

    Đọc số đã dùng qua CHÍNH ba bộ đếm mà cổng chặn dùng, không dựng công thức
    riêng — một bảng quản trị nói khác cổng chặn là một bảng nói dối.
    """
    ds = models.danh_sach_nguoi_dung(DB_PATH)
    for u in ds:
        # ⚠ Hai con số này đếm theo COOKIE, không theo người — đó là thứ cổng
        # chặn thật sự đếm. Ai chưa dán cookie thì dùng CHUNG một túi với mọi
        # người chưa dán, nên con số của họ là số của cả túi. Trả kèm cờ
        # `dung_chung` để giao diện nói ra; hiện một số dùng chung trong một
        # hàng mang tên một người là nói dối bằng số.
        u["da_dung_luot"] = jobs_today_for_cookie(DB_PATH, COOKIES_DIR, u["email"])
        u["da_dung_video"] = videos_today_for_cookie(DB_PATH, COOKIES_DIR, u["email"])
        u["co_cookie"] = cookies_path_for_user(COOKIES_DIR, u["email"]) is not None
        u["dung_chung"] = not u["co_cookie"]
        # Khoá mà ba bộ đếm thật sự dùng. Trả ra để giao diện gom được các hàng
        # chia CÙNG một túi — và để không ai đọc con số đó thành "của riêng
        # người này" nữa.
        u["khoa_dem"] = cookie_identity(COOKIES_DIR, u["email"])
    return {
        "nguoi_dung": ds,
        "tran_mac_dinh": {
            "luot": MAX_JOBS_PER_COOKIE_PER_DAY,
            "video": MAX_VIDEOS_PER_COOKIE_PER_DAY,
        },
    }


@app.get("/admin/don-vao-bo-loi")
def admin_don_vao_bo_loi(nguoi_tao: str = Depends(require_admin)) -> dict:
    """Các hàng dọn ngày 7 ĐANG LỖI (trash trượt, đo trượt, hoặc nguồn đã chết mà không
    còn bản sao). Chỉ quản trị: chứa id video và id tệp Drive của cả team."""
    hang = models_vao_bo.hang_don_loi(DB_PATH)
    # Ứng viên đo lỗi LIÊN TIẾP (tập R): chỉ ĐẾM, không có ngưỡng báo động nào.
    tap_r = models_vao_bo.doc_tap_thu_lai_an_toan(DB_PATH)
    return {"so_hang": len(hang), "hang": hang,
            "do_loi_lap": {"so_id": len(tap_r), "lau_nhat_lan": max(tap_r.values(), default=0)}}


@app.put("/admin/nguoi-dung/{email}")
def admin_cap_nhat(email: str, body: CapNhatNguoiDung,
                   nguoi_tao: str = Depends(require_admin)) -> dict:
    """Đổi quyền admin và/hoặc trần riêng của một người.

    **Không cho bỏ quyền admin CUỐI CÙNG.** Bỏ hết thì không còn ai vào được
    trang này để phong lại, và đường duy nhất còn lại là gõ shell trên máy
    thật rồi khởi động lại dịch vụ. Một giao diện cho phép tự khoá mình ra
    ngoài là một cái bẫy, không phải một tuỳ chọn.
    """
    e = email.strip().lower()
    hang = next((u for u in models.danh_sach_nguoi_dung(DB_PATH) if u["email"] == e), None)
    if hang is None:
        raise HTTPException(status_code=404, detail="chưa thấy người này đăng nhập bao giờ")

    if body.la_admin is not None:
        # Trạng thái lấy từ HÀNG VỪA ĐỌC, không hỏi `_la_admin` lần nữa: hàm đó
        # trả `False` khi cơ sở dữ liệu lỗi thoáng qua, và một `False` ở đây sẽ
        # làm điều kiện canh bị bỏ qua hoàn toàn — khoá fail-OPEN.
        dang_la_admin = bool(hang["la_admin"])
        if dang_la_admin != body.la_admin:
            # `dat_quyen_admin` tự phán "còn admin khác không" TRONG chính câu
            # UPDATE, nên không còn khe giữa đếm và ghi cho hai lượt song song.
            if not models.dat_quyen_admin(DB_PATH, e, body.la_admin, nguoi_tao):
                raise HTTPException(
                    status_code=409,
                    detail="đây là quản trị viên cuối cùng — phong cho người khác "
                           "trước khi bỏ quyền của người này")

    da_gui = body.model_fields_set & {"tran_luot", "tran_video"}
    if da_gui:
        models.dat_tran_nguoi_dung(
            DB_PATH, e, **{k: getattr(body, k) for k in da_gui})

    return {"email": e, "la_admin": _la_admin(e)}


def _kiem_tham_so_trang(limit: int, offset: int, vao_bo: int | None) -> bool | None:
    """Kiểm `limit`/`offset`/`vao_bo` của `GET /videos` và `GET /anh` (CÙNG luật, cùng câu 400); trả `vao_bo` đã
    đổi thành phía lọc (`None` = cả hai)."""
    if limit < 1 or limit > MAX_VIDEOS_PAGE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"limit phải trong khoảng 1..{MAX_VIDEOS_PAGE_SIZE}")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset không được âm")
    # Chip "Đã vào bộ" lọc Ở SERVER: `vao_bo=0` chỉ video chưa vào bộ (lưới mặc
    # định), `=1` chỉ video đã vào bộ, không truyền ⇒ cả hai (JS cũ còn cache).
    # Lọc ở client thì video ẩn vẫn chiếm suất `LIBRARY_MAX` của lưới mặc định.
    if vao_bo not in (None, 0, 1):
        raise HTTPException(status_code=400, detail="vao_bo phải là 0 hoặc 1")
    return None if vao_bo is None else bool(vao_bo)


@app.get("/videos")
def list_videos(limit: int = VIDEOS_PAGE_SIZE, offset: int = 0, vao_bo: int | None = None,
                nguoi_tao: str = Depends(require_user)) -> dict:
    """The library grid's rows — only what this person downloaded.

    User's call 17/09, replacing the shared catalogue of 15/09: "whoever
    presses download owns it", and a member's grid should not be crowded with
    other people's work. The warehouse itself is still ONE shared Drive and
    the duplicate skip is still global, so nothing is downloaded twice; what
    changed is who the grid is addressed to.

    Filtered here rather than in the grid: hiding rows on screen while the
    API still hands them over is not filtering. `nguon` carries the words
    somebody typed into search, so it is filtered too.

    Chỉ trả hàng VIDEO (`models.list_videos` mặc định `loai="video"`); bài ảnh ở `GET /anh`.
    """
    phia = _kiem_tham_so_trang(limit, offset, vao_bo)
    chi_cua = None if _la_admin(nguoi_tao) else nguoi_tao
    videos = models.list_videos(DB_PATH, chi_cua, limit=limit, offset=offset, vao_bo=phia)
    # Một truy vấn `sources_for_videos` cho CẢ TRANG, không phải một truy vấn
    # mỗi video: bộ lọc "Nguồn" của UI cần biết mọi hashtag/music/profile mà
    # mỗi video từng xuất hiện, và trang có tới `limit` video thì N+1 ở đây
    # là N+1 thật, không phải lý thuyết.
    sources = models.sources_for_videos(DB_PATH, [v["video_id"] for v in videos],
                                        chi_cua)
    # Cụm theo NGƯỜI GỌI, kể cả admin: admin thấy cả kho video nhưng cụm là
    # bàn làm việc riêng, nên `cum_id` luôn là cụm của chính người đang xem.
    cums = models_cum.cum_cho_videos(DB_PATH, [v["video_id"] for v in videos],
                                     nguoi_tao)
    # Video đã vào bộ tự tìm (đang ẩn 7 ngày): `{an_luc, se_don_luc, ma_bo}`. Có
    # trong trang khi phía được hỏi gồm chúng; `count_videos` lọc cùng phía, nên
    # `tong` khớp số hàng mọi trang.
    da_vao_bo = models_vao_bo.vao_bo_cho_videos(DB_PATH, [v["video_id"] for v in videos])
    for video in videos:
        video["nguon"] = sources.get(video["video_id"], [])
        video["cum_id"] = cums.get(video["video_id"])
        video["vao_bo"] = da_vao_bo.get(video["video_id"])
    return {
        "tong": models.count_videos(DB_PATH, chi_cua, vao_bo=phia),
        # Số trên chip "Đã vào bộ (N)" — lưới mặc định không còn chứa video ẩn
        # để trang tự đếm.
        "tong_vao_bo": models.count_videos(DB_PATH, chi_cua, vao_bo=True),
        "videos": videos,
        # Video của cụm mình đã được dọn khỏi Drive: không hiện ở đâu, nhưng
        # vẫn giữ chỗ trong lô — trang cắt lô trên cùng tập với server
        # (`models_chia._video_trong_lo`) nên phải biết chúng.
        "da_don_trong_cum": models_cum.video_da_don_trong_cum(DB_PATH, nguoi_tao, chi_cua),
    }


@app.get("/anh")
def list_anh(limit: int = VIDEOS_PAGE_SIZE, offset: int = 0, vao_bo: int | None = None,
             nguoi_tao: str = Depends(require_user)) -> dict:
    """Thư viện ẢNH, GOM THEO BÀI: cùng tham số lọc/phân trang/quyền như `GET /videos` (chỉ ảnh của chính mình;
    admin thấy hết; `vao_bo` lọc ở mức TỆP rồi mới gom — `models_anh`). Mỗi bài trả `bai_id`, `thumb_id`, `file_ids`,
    `so_anh`, `nguon` và `files`: mỗi tệp cùng hình một video của `/videos` (`nguon`, `cum_id` luôn None vì ảnh không
    vào cụm, `vao_bo`) để client dùng lại bộ lọc/ban giao Creative Desk. `limit`/`offset` đếm BÀI, không đếm tệp."""
    phia = _kiem_tham_so_trang(limit, offset, vao_bo)
    chi_cua = None if _la_admin(nguoi_tao) else nguoi_tao
    bai = models_anh.list_bai_anh(DB_PATH, chi_cua, limit=limit, offset=offset, vao_bo=phia)
    # Lượt thấy của cả bài ghi dưới `bai_id` (không phải từng tệp); một truy vấn cho cả trang.
    nguon = models.sources_for_videos(DB_PATH, [b["bai_id"] for b in bai], chi_cua)
    id_tep = [f["video_id"] for b in bai for f in b["files"]]
    da_vao_bo = models_vao_bo.vao_bo_cho_videos(DB_PATH, id_tep)
    for b in bai:
        b["nguon"] = nguon.get(b["bai_id"], [])
        for f in b["files"]:
            f["nguon"] = b["nguon"]
            f["cum_id"] = None
            f["vao_bo"] = da_vao_bo.get(f["video_id"])
    return {
        "tong": models_anh.count_bai_anh(DB_PATH, chi_cua, vao_bo=phia),
        "tong_vao_bo": models_anh.count_bai_anh(DB_PATH, chi_cua, vao_bo=True),
        "bai": bai,
    }


# Một lượt bỏ tối đa 50 video. Trần tồn tại vì mỗi id là một lượt gọi Drive
# đồng bộ: 500 id trong một request là một phút treo và một cửa sổ dài để chết
# giữa chừng, đúng lúc dữ liệu đang ở trạng thái nửa vời.
MAX_VIDEO_LOAI = 50


class LoaiVideoRequest(BaseModel):
    video_ids: list[str] = Field(min_length=1, max_length=MAX_VIDEO_LOAI)


@app.post("/videos/loai")
def loai_video(body: LoaiVideoRequest,
               nguoi_tao: str = Depends(require_user)) -> dict:
    """Bỏ video khỏi thư viện CỦA NGƯỜI BẤM, và đưa tệp vào Thùng rác Drive.

    Loại là việc riêng (user chốt 17/09): người khác quét trúng cùng video vẫn
    tải lại được, vì `known_video_ids` cố ý không xét cột loại. Thứ biến mất là
    hàng trong thư viện của người bấm, không phải chỗ đứng của video trong kho.

    Trả về ba con số thay vì một chữ "xong": bỏ được bao nhiêu, bao nhiêu id
    không phải của mình, bao nhiêu id trash trượt. Gộp ba thứ đó thành một
    trạng thái là cách một lỗi Drive đi qua mà không ai thấy.
    """
    chi_cua = None if _la_admin(nguoi_tao) else nguoi_tao
    cua_toi = models.video_de_loai(DB_PATH, body.video_ids, chi_cua)
    da_loai, drive_truot = [], []

    for hang in cua_toi:
        file_id = hang.get("drive_file_id")
        if file_id:
            ket_qua = trash_drive_file(file_id)
            if not ket_qua.ok and ket_qua.outcome is not UploadOutcome.NOT_CONFIGURED:
                # Trash trượt ⇒ KHÔNG ghi mốc. Video ở lại thư viện, người dùng
                # thấy nó còn đó và bấm lại được — thà ồn còn hơn mất lặng lẽ.
                drive_truot.append(hang["video_id"])
                continue
        # Không có `drive_file_id` (video tiền-chỉ-mục) thì không có gì để bỏ
        # vào thùng rác; vẫn ghi mốc, vì thư viện là thứ người dùng muốn dọn.
        models.danh_dau_da_loai(DB_PATH, hang["video_id"], nguoi_tao)
        da_loai.append(hang["video_id"])

    return {
        "da_loai": da_loai,
        "khong_phai_cua_ban": sorted(set(body.video_ids) - {h["video_id"] for h in cua_toi}),
        "drive_truot": drive_truot,
    }


# ---------------------------------------------------------------------------
# Cụm của tôi. Mọi route: `Depends(require_user)`, và quyền sở hữu lọc TRONG
# SQL (`web/models_cum.py`). Cụm của người khác trả 404, cùng câu chữ với cụm
# không tồn tại — id cụm là số tăng dần, 403 sẽ cho ai đếm lên biết id nào có.
# ---------------------------------------------------------------------------

# Một lượt gán tối đa bằng một trang thư viện lớn nhất: "chọn cả trang → Đưa
# vào cụm" phải đi được một phát.
MAX_VIDEO_CUM = MAX_VIDEOS_PAGE_SIZE


class TaoCumRequest(BaseModel):
    usecase: str = Field(min_length=1, max_length=models_cum.USECASE_TOI_DA * 2)
    insight_goc: str = Field(min_length=1, max_length=models_cum.INSIGHT_CON_TOI_DA * 2)
    kieu: str = Field(min_length=1, max_length=models_cum.INSIGHT_CON_TOI_DA * 2)


class DoiKieuRequest(BaseModel):
    kieu: str = Field(min_length=1, max_length=models_cum.INSIGHT_CON_TOI_DA * 2)


class GanVideoCumRequest(BaseModel):
    video_ids: list[str] = Field(min_length=1, max_length=MAX_VIDEO_CUM)
    bo: bool = False


class DaMoLoRequest(BaseModel):
    """Body của `POST .../da-mo` — tuỳ chọn (client cũ không gửi kèm vẫn phải
    chạy được). Hai số lấy từ CÙNG một response payload: `so_item` =
    `items.length`, `so_video` = số video của lô lúc dựng payload. StrictInt:
    `true`/`"2"`/`3.0` không được lọt thành số."""
    so_item: StrictInt | None = Field(default=None, ge=0)
    so_video: StrictInt | None = Field(default=None, ge=0)


def _pham_vi(nguoi_tao: str) -> str | None:
    """Phạm vi thư viện để đếm/gán video: None = admin (cả kho)."""
    return None if _la_admin(nguoi_tao) else nguoi_tao


def _cum_hoac_404(cum_id: int, nguoi_tao: str) -> dict:
    cum = models_cum.lay_cum(DB_PATH, cum_id, nguoi_tao, _pham_vi(nguoi_tao))
    if cum is None:
        raise HTTPException(status_code=404, detail="cụm không tồn tại")
    return cum


@app.get("/cum")
def liet_ke_cum(nguoi_tao: str = Depends(require_user)) -> dict:
    """Cụm của người gọi + số video "chưa vào cụm" cho thanh bên."""
    chi_cua = _pham_vi(nguoi_tao)
    return {
        "cum": models_cum.liet_ke_cum(DB_PATH, nguoi_tao, chi_cua),
        # Tập cắt lô của mọi cụm — trang cắt lô từ đây, không từ `/videos`
        # (bị trần `LIBRARY_MAX`). Xem `models_cum.khung_cum`.
        "khung_cum": models_cum.khung_cum(DB_PATH, nguoi_tao, chi_cua),
        "chua_vao_cum": (models.count_videos(DB_PATH, chi_cua)
                         - models_cum.dem_da_vao_cum(DB_PATH, nguoi_tao, chi_cua)),
    }


@app.post("/cum")
def tao_cum(body: TaoCumRequest, nguoi_tao: str = Depends(require_user)) -> dict:
    try:
        cum_id, da_co = models_cum.tao_cum(DB_PATH, nguoi_tao, body.usecase,
                                           body.insight_goc, body.kieu)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    # Trùng (usecase, insight con) với cụm có sẵn ⇒ TRẢ LẠI cụm đó (200,
    # `da_co: true`), không tạo cụm thứ hai: bấm đôi hay gõ lại cùng tên đều
    # rơi về đúng một cụm, và người gọi vẫn nhận được id để gán video tiếp.
    return {**_cum_hoac_404(cum_id, nguoi_tao), "da_co": da_co}


@app.patch("/cum/{cum_id}")
def doi_kieu_cum(cum_id: int, body: DoiKieuRequest,
                 nguoi_tao: str = Depends(require_user)) -> dict:
    try:
        da_doi = models_cum.doi_kieu(DB_PATH, cum_id, nguoi_tao, body.kieu)
    except models_cum.CumTrung as exc:
        # Đổi kiểu thì KHÔNG gộp ngầm hai cụm — video của cả hai đang ở đâu là
        # quyết định của người dùng. 409 kèm id cụm đang giữ tên đó.
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not da_doi:
        raise HTTPException(status_code=404, detail="cụm không tồn tại")
    return _cum_hoac_404(cum_id, nguoi_tao)


@app.delete("/cum/{cum_id}")
def xoa_cum(cum_id: int, nguoi_tao: str = Depends(require_user)) -> dict:
    """Xoá cụm; video trong nó về "chưa vào cụm", không video nào bị loại."""
    if not models_cum.xoa_cum(DB_PATH, cum_id, nguoi_tao):
        raise HTTPException(status_code=404, detail="cụm không tồn tại")
    return {"da_xoa": cum_id}


@app.post("/cum/{cum_id}/video")
def gan_video_cum(cum_id: int, body: GanVideoCumRequest,
                  nguoi_tao: str = Depends(require_user)) -> dict:
    """Gán (`bo=false`) hoặc gỡ (`bo=true`) nhiều video.

    Trả số đã đổi và danh sách id bị bỏ qua — gán: id không thuộc thư viện của
    bạn/đã loại; gỡ: id không nằm trong cụm này. Gộp hai con số thành một chữ
    "xong" là cách một lượt gán hụt nửa đi qua mà không ai thấy.

    Id ảnh (`anh-…`) ⇒ 422: cụm là tính năng CHỈ-VIDEO. Kiểm theo HÌNH id (không chạm DB nên không lộ id nào có thật).
    """
    if any(v.startswith(TIEN_TO_ID_ANH) for v in body.video_ids):
        raise HTTPException(status_code=422, detail="ảnh không vào được cụm (cụm chỉ dành cho video)")
    if body.bo:
        doi = models_cum.go_video(DB_PATH, cum_id, nguoi_tao, body.video_ids)
    else:
        doi = models_cum.gan_video(DB_PATH, cum_id, nguoi_tao, _pham_vi(nguoi_tao),
                                   body.video_ids)
    if doi is None:
        raise HTTPException(status_code=404, detail="cụm không tồn tại")
    return {
        "so_video": len(doi),
        "bo_qua": sorted(set(body.video_ids) - set(doi)),
        "cum": _cum_hoac_404(cum_id, nguoi_tao),
    }


@app.post("/cum/{cum_id}/lo/{thu}/da-mo")
def ghi_lo_da_mo(cum_id: int, thu: int, body: DaMoLoRequest | None = None,
                 nguoi_tao: str = Depends(require_user)) -> dict:
    """Ghi mốc "đã mở Creative Desk" cho lô `thu`. Trang chỉ gọi SAU khi
    `window.open` trả một tab thật; mốc không bao giờ nghĩa là "đã tạo bộ".

    `body.so_item`/`body.so_video` (tuỳ chọn) là số item THẬT đã gửi kèm và
    số video của lô, cả hai lấy từ CÙNG response payload nên cùng một thời
    điểm. Server KHÔNG đếm lại lô ở đây: lô có thể đã đổi từ lúc dựng payload,
    và đếm lại sẽ ghép tử số của lúc đó với mẫu số của lúc này. Thiếu một
    trong hai, hoặc `so_item > so_video` ⇒ vẫn GHI MỐC (tab đã mở thật) nhưng
    lưu cả hai NULL — "chưa biết", không bịa, không bao giờ 400 vì hai số lệch
    (400 ở đây từng làm mất mốc và giục người dùng mở tab Creative Desk thứ hai)."""
    cum = _cum_hoac_404(cum_id, nguoi_tao)
    if not (1 <= thu <= cum["so_lo"]):
        raise HTTPException(status_code=400,
                            detail=f"lô phải trong khoảng 1..{cum['so_lo']}")
    so_item = body.so_item if body is not None else None
    so_video = body.so_video if body is not None else None
    if so_item is None or so_video is None or so_item > so_video:
        so_item = so_video = None
    mo_luc = models_cum.ghi_lo_da_mo(DB_PATH, cum_id, nguoi_tao, thu, so_item, so_video)
    if mo_luc is None:
        raise HTTPException(status_code=404, detail="cụm không tồn tại")
    return {"cum_id": cum_id, "thu": thu, "mo_luc": mo_luc,
            "so_item": so_item, "so_video": so_video}


@app.get("/cum/{cum_id}/lo/{thu}/payload")
def payload_lo_cum(cum_id: int, thu: int,
                   nguoi_tao: str = Depends(require_user)) -> dict:
    """`{v, items, nhan}` dựng Ở SERVER cho một lô của cụm THẬT — `nhan`
    (thứ mang tên kiểu sang taxonomy Creative Desk) không còn do CLIENT ghép.
    `app.js` chỉ mã hoá base64 kết quả này rồi `window.open`, không tự tính gì.
    """
    cum = _cum_hoac_404(cum_id, nguoi_tao)
    if not (1 <= thu <= cum["so_lo"]):
        raise HTTPException(status_code=400,
                            detail=f"lô phải trong khoảng 1..{cum['so_lo']}")
    return models_chia.xay_payload_lo(DB_PATH, cum, nguoi_tao, _pham_vi(nguoi_tao), thu)


# ---------------------------------------------------------------------------
# Tự chia cụm theo lượt (nháp) — mọi route: `Depends(require_user)`, quyền sở
# hữu lọc TRONG SQL (`web/models_chia.py`). Lượt của người khác trả 404, cùng
# câu chữ với lượt không tồn tại (như cụm ở trên).
# ---------------------------------------------------------------------------

# Id của một hàng SQLite: INTEGER 64-bit có dấu, rowid luôn ≥1. Không chặn ở
# đây thì một số lớn hơn (JSON cho phép) tới tận câu SQL và `sqlite3` ném
# `OverflowError` ⇒ 500; chặn ở tầng request ⇒ 422 như mọi lỗi hình dạng khác.
IdSqlite = Annotated[int, Field(ge=1, le=2 ** 63 - 1)]

# Trần AN TOÀN cho `video_ids` của một thao tác sửa nháp (`tach`/`chuyen`/
# `ngoai_chu_de`/`tra_ve`) — KHÔNG phải ngưỡng nghiệp vụ. Lượt tải THẬT lớn
# nhất đo được trên máy mini (job 16) có 175 video (job 10/15/17 chỉ
# 60/20/20); 500 ≈ 2,9× mức lớn nhất đã thấy, đủ dư để không chặn ca thật
# nào, chỉ chặn payload cố tình phình to.
MAX_VIDEO_IDS_THAO_TAC = 500


class ThaoTacChiaRequest(BaseModel):
    loai: str
    cum_nhap_id: IdSqlite | None = None
    tu_cum_nhap_id: IdSqlite | None = None
    den_cum_nhap_id: IdSqlite | None = None
    # Nhiều nguồn cho `gop_nhom` (gộp NHIỀU kiểu vào MỘT cú bấm) — khác
    # `tu_cum_nhap_id` của `gop` (chỉ MỘT nguồn).
    cum_nhap_ids: list[IdSqlite] | None = None
    video_ids: list[str] | None = Field(default=None, max_length=MAX_VIDEO_IDS_THAO_TAC)
    nhom: str | None = Field(default=None, max_length=models_cum.INSIGHT_CON_TOI_DA * 2)
    kieu: str | None = Field(default=None, max_length=models_cum.INSIGHT_CON_TOI_DA * 2)
    # `doi_ten_nhom` — đổi tên MỘT nhóm (mọi kiểu của nó) trong MỘT cú bấm,
    # khác `nhom`/`kieu` ở trên (đích của `doi_ten`/`tach`, MỘT hàng).
    nhom_cu: str | None = Field(default=None, max_length=models_cum.INSIGHT_CON_TOI_DA * 2)
    nhom_moi: str | None = Field(default=None, max_length=models_cum.INSIGHT_CON_TOI_DA * 2)
    usecase: str | None = Field(default=None, max_length=models_cum.USECASE_TOI_DA * 2)
    insight_goc: str | None = Field(default=None, max_length=models_cum.INSIGHT_CON_TOI_DA * 2)


class DuyetChiaRequest(BaseModel):
    # `None` ⇒ duyệt HẾT phần còn lại của lượt; số ⇒ duyệt đúng MỘT kiểu.
    cum_nhap_id: IdSqlite | None = None
    # Tuỳ chọn — usecase/insight gửi kèm lúc duyệt: có ⇒ ghi như một
    # `doi_insight` TRONG CÙNG transaction duyệt rồi dùng; không có ⇒ đọc từ
    # `chia_lan`.
    usecase: str | None = None
    insight_goc: str | None = None
    # Id các cụm có sẵn người dùng đã XÁC NHẬN muốn gộp vào.
    xac_nhan_gop: list[IdSqlite] = []
    # User tự CHỌN TAY một cụm có sẵn để gộp kiểu này vào — CHỈ hợp lệ kèm
    # `cum_nhap_id` (một kiểu); khác `xac_nhan_gop` (chỉ dùng khi TÊN trùng,
    # D13) — đường này dùng khi tên KHÔNG trùng nhưng user vẫn muốn gộp.
    gop_vao_cum_id: IdSqlite | None = None


@app.get("/chia/{job_id}")
def lay_chia_cua_job(job_id: int, nguoi_tao: str = Depends(require_user)) -> dict:
    """Nháp mới nhất của lượt tải `job_id`. Admin XEM được nháp của người
    khác — sửa/duyệt vẫn khoá theo chủ thật ở `/thao-tac` và `/duyet`."""
    chia = models_chia.lay_chia_theo_job(DB_PATH, job_id, nguoi_tao, _la_admin(nguoi_tao))
    if chia is None:
        raise HTTPException(status_code=404, detail="chưa có lượt chia cho job này")
    return chia


@app.post("/chia/{chia_lan_id}/thao-tac")
def thao_tac_chia(chia_lan_id: int, body: ThaoTacChiaRequest,
                  nguoi_tao: str = Depends(require_user)) -> dict:
    """Một thao tác sửa nháp, ghi nhật ký CÙNG transaction."""
    tham_so = {k: v for k, v in body.model_dump(exclude={"loai"}).items() if v is not None}
    try:
        ket = models_chia.ap_thao_tac(DB_PATH, chia_lan_id, nguoi_tao, body.loai, **tham_so)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if ket is None:
        raise HTTPException(status_code=404, detail="lượt chia không tồn tại")
    if ket.get("tu_choi"):
        # `hoan_tac` "không còn gì để lùi" là một trạng thái BÌNH THƯỜNG người
        # dùng có thể chạm tới bằng cách bấm hoài (400: yêu cầu này không hợp
        # lệ ở TRẠNG THÁI hiện tại, không phải xung đột với ai khác). Mọi
        # `tu_choi` khác ("đích không tồn tại/không thuộc lượt") giữ 409 —
        # hành vi đã pin bằng test trước đó, không đổi ở đây.
        #
        # Lý do RIÊNG (vd `"video_da_o_cum_that"`, xem
        # `models_chia._kiem_video_ids_thao_tac`) mang thêm `video_ids` — cả
        # dict được chuyển NGUYÊN VẸN vào `detail` để UI đọc được cả lý do
        # lẫn danh sách; lý do chung `"khong_hop_le"` (không có trường nào
        # khác) vẫn giữ `detail` là CHUỖI TRẦN, đúng hợp đồng cũ mọi bản gọi
        # trước đây đã pin.
        detail = ket if len(ket) > 1 else ket["tu_choi"]
        raise HTTPException(status_code=400 if body.loai == "hoan_tac" else 409,
                            detail=detail)
    return ket


@app.post("/chia/{chia_lan_id}/duyet")
def duyet_chia(chia_lan_id: int, body: DuyetChiaRequest,
              nguoi_tao: str = Depends(require_user)) -> dict:
    """Duyệt một kiểu (`cum_nhap_id` có giá trị) hoặc tất cả còn lại
    (`cum_nhap_id` bỏ trống) — lối DUY NHẤT từ nháp sang cụm THẬT."""
    if body.gop_vao_cum_id is not None and body.cum_nhap_id is None:
        raise HTTPException(
            status_code=400,
            detail="gop_vao_cum_id chỉ dùng được kèm cum_nhap_id (duyệt đúng một kiểu)")
    chi_cua = _pham_vi(nguoi_tao)
    try:
        if body.cum_nhap_id is None:
            ket = models_chia.duyet_het(DB_PATH, chia_lan_id, nguoi_tao, chi_cua,
                                        body.usecase, body.insight_goc, body.xac_nhan_gop)
        else:
            ket = models_chia.duyet_kieu(DB_PATH, chia_lan_id, body.cum_nhap_id, nguoi_tao,
                                         chi_cua, body.usecase, body.insight_goc,
                                         body.xac_nhan_gop, body.gop_vao_cum_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if ket is None:
        raise HTTPException(status_code=404, detail="lượt chia không tồn tại")
    return ket


@app.get("/thumbs/{video_id}")
def get_thumb(video_id: str, nguoi_tao: str = Depends(require_user)) -> FileResponse:
    """One grid thumbnail, from your own library only.

    `video_id` reaches the filesystem, so it is checked by SHAPE before it is
    used: TikTok ids are digits, and a digits-only string cannot contain "/",
    ".." or a NUL. That is a structural guarantee rather than a blocklist —
    the same reasoning as the sha256 filename in `cookies_path_for_user`.
    """
    # Hình dạng chặn traversal; ĐỘ DÀI chặn hệ tệp. `.isdigit()` cho một id
    # 300 chữ số đi qua, rồi `is_file()` ném OSError "File name too long" —
    # lỗi KHÔNG CÓ BIÊN trên một endpoint đã qua xác thực, client nhận 500.
    # Id TikTok là 19 chữ số; 32 đã rất rộng.
    la_id_so = video_id.isdigit() and len(video_id) <= MAX_VIDEO_ID_LEN
    la_id_tien_to = (len(video_id) <= MAX_VIDEO_ID_TIEN_TO_LEN
                     and _MAU_VIDEO_ID_TIEN_TO.fullmatch(video_id) is not None)
    if not (la_id_so or la_id_tien_to):
        raise HTTPException(status_code=404, detail="video_id không hợp lệ")
    path = thumb_path_for(DB_PATH, video_id)
    if not path.is_file():
        # Absent is ordinary, not broken: ffmpeg may have failed on this one,
        # or the video predates thumbnail capture. The grid shows its own
        # placeholder rather than a broken image.
        #
        # Checked BEFORE the ownership query on purpose: no picture means 404
        # for everybody, so there is nothing to hide yet, and this way a
        # missing database still answers 404 instead of raising.
        raise HTTPException(status_code=404, detail="chưa có ảnh cho video này")
    # Cùng câu hỏi `/videos` trả lời, hỏi lại ở đây — cùng câu chữ 404, nên
    # "của người khác" và "không có" không phân biệt được từ ngoài. Bỏ bước
    # này thì cặp 200/404 thành máy trả lời "team đã tải video này chưa" cho
    # bất kỳ ai đăng nhập, và id thật thì CHÍNH tool này phát ra hàng loạt
    # (`hashtag_enumerator.py:165`) — "id khó đoán" không phải lớp bảo vệ.
    if not models.video_nay_cua_toi(DB_PATH, video_id,
                                    None if _la_admin(nguoi_tao) else nguoi_tao):
        raise HTTPException(status_code=404, detail="chưa có ảnh cho video này")
    return FileResponse(path, media_type="image/webp")


def _job_cua_toi_hoac_404(job_id: int, nguoi_tao: str) -> dict:
    """The job, if this caller is allowed to see it. Otherwise 404.

    404 and not 403, deliberately: job ids are sequential, so a 403 would
    answer "this id exists and belongs to someone else" for anyone willing
    to count upwards. Both answers must be indistinguishable from outside.

    This mirrors the filter on the list route: a queue that hides other
    people's rows but serves them one id at a time has not hidden anything.
    """
    job = models.get_job(DB_PATH, job_id)
    if job is None or (job["nguoi_tao"] != nguoi_tao and not _la_admin(nguoi_tao)):
        raise HTTPException(status_code=404, detail="job không tồn tại")
    return job


@app.get("/jobs/{job_id}")
def get_job(job_id: int, nguoi_tao: str = Depends(require_user)) -> dict:
    return _job_ra_api(_job_cua_toi_hoac_404(job_id, nguoi_tao))


@app.delete("/jobs/{job_id}")
def huy_job(job_id: int, nguoi_tao: str = Depends(require_user)) -> dict:
    """Rút một lượt CHƯA CHẠY của chính mình khỏi hàng đợi.

    Chỉ CHỦ job huỷ được — admin xem được job người khác (`_job_cua_toi_
    hoac_404`) nhưng không rút hộ. Xem là đọc, rút là ghi vào việc đang chờ
    của người khác; mở cửa đó thì phải có màn hình cho nó, và chưa ai đặt.

    Ba câu trả lời cho ba sự việc khác nhau:
      · 200 — đã rút.
      · 409 — job đã rời `pending` (worker vừa nhặt). Không phải lỗi của
        người bấm, và câu chữ phải nói thế: họ bấm hợp lệ, chỉ chậm mất
        một nhịp.
      · 404 — không phải job của mình, HOẶC không tồn tại. Gộp hai ca này
        là CỐ Ý, cùng lý do đã ghi ở `_job_cua_toi_hoac_404`: id job chạy
        tuần tự, nên một câu 403 sẽ xác nhận "id này có thật, của người
        khác" cho bất cứ ai chịu khó đếm lên.
    """
    ket_qua = models.huy_job_dang_cho(DB_PATH, job_id, nguoi_tao)
    if ket_qua == "dang_chay":
        # Câu riêng cho "đang giải xác minh" — chỉ tồn tại khi bật cờ; cờ TẮT thì không thêm SELECT nào.
        job = models.get_job(DB_PATH, job_id) if profile_theo_job.profile_captcha_dang_bat() else None
        if job is not None and job["trang_thai"] in ("dang_mo", "dang_giai"):
            raise HTTPException(
                status_code=409,
                detail="Lượt này đang giải xác minh nên chưa rút được — bấm \"Dừng job\" "
                       "trong cửa sổ giải, hoặc chờ hết thời gian giải.",
            )
        raise HTTPException(
            status_code=409,
            detail="Lượt này đã bắt đầu tải nên không rút được nữa.",
        )
    if ket_qua == "khong_phai_cua_toi":
        raise HTTPException(status_code=404, detail="job không tồn tại")
    # Job `cho_xac_minh`/`cho_giai` giữ một thư mục profile (cookie phiên): rút xong là xoá ngay,
    # không chờ bộ quét. Không có Chromium nào đang mở trên nó ở các trạng thái này. Chỉ khi cờ
    # BẬT — cờ TẮT thì không đụng `profiles/` (không stat, không xoá).
    if profile_theo_job.profile_captcha_dang_bat():
        profile_theo_job.xoa_profile_job(DB_PATH, job_id)
    return {"trang_thai": "cancelled"}


@app.get("/jobs/{job_id}/events")
async def job_events(job_id: int,
                     nguoi_tao: str = Depends(require_user)) -> EventSourceResponse:
    """SSE progress stream. The UI must ALSO poll GET /jobs/{id} as a
    fallback (phase-02 risk note): a tunnel drop can kill this stream while
    the job keeps running server-side, and polling is the way back.

    Ownership is checked at the gate AND on every tick. The gate alone would
    lean on a guarantee that lives in another file — ids are not reused only
    because `models.py` declares the column AUTOINCREMENT — and nothing here
    would notice if that changed. The loop already re-reads the row for
    progress, so for the stream's own owner the extra check costs one string
    comparison and no query.

    The order of that comparison matters and is not cosmetic: `is_admin` now
    reads the users table, so testing it first would put a `connect` + `SELECT`
    on every tick of every stream — about 0.35 ms measured, once a second per
    viewer, inside an `async` generator. Owner-first keeps the common path at
    zero queries; only a stream opened on somebody else's job pays for the
    admin lookup, and that one is about to end anyway.
    Measured failure it closes: restore `jobs.db` from a backup while a stream
    is open and the same id can belong to someone else, at which point their
    URL, email and cookie status flow down a stream opened by another person.
    """
    _job_cua_toi_hoac_404(job_id, nguoi_tao)

    async def _generator():
        last_payload: str | None = None
        while True:
            job = models.get_job(DB_PATH, job_id)
            if job is None:
                break
            if job["nguoi_tao"] != nguoi_tao and not _la_admin(nguoi_tao):
                break
            payload = json.dumps(_job_ra_api(job))
            if payload != last_payload:
                yield {"event": "progress", "data": payload}
                last_payload = payload
            if job["trang_thai"] in _END_STATES:
                break
            await asyncio.sleep(SSE_POLL_SECONDS)

    return EventSourceResponse(_generator())


# Giải captcha ngay trong popup (4 route, sau cờ `VIDEODL_PROFILE_CAPTCHA`; cờ TẮT ⇒ 409).
giai_captcha_api.dang_ky_route(app, lay_db=lambda: DB_PATH, la_admin=_la_admin,
                               require_user=require_user)
# Thay logo: route member (người tạo / admin). Route relay agy KHÔNG nằm ở app này — chúng chạy trên listener riêng chỉ bind IP
# Tailscale (web/thay_logo_worker.py), để không route nào ở đây thoát lưới `require_user`.
thay_logo_routes.dang_ky_route_member(app, lambda: DATA_DIR / "thay_logo_log.db", require_user, _la_admin,
                                      lambda: worker_thay_logo,
                                      lambda email, ids: thay_logo_routes.drive_ids_cua(DB_PATH, email, ids),
                                      lay_jobs_db=lambda: DB_PATH)
# Cắt tutorial: chuyển tiếp `/cat-tutorial/*` (sau `require_user`) tới tool chị Linh ở 127.0.0.1 — web/cat_tutorial_routes.py.
cat_tutorial_routes.dang_ky(app, require_user=require_user)


# Mounted last so it only catches paths none of the routes above matched —
# the single index.html plus its own assets, no build step. Deliberately not
# behind `require_user`: it is a static shell holding no job data, and every
# call it makes back into /jobs* is authenticated on its own. Access still
# gates it for anyone arriving through the tunnel.
app.mount("/", gan_phien_ban_tai_nguyen.StaticCoPhienBan(directory=STATIC_DIR, html=True), name="static")
