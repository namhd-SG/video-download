"""Shared helpers: logger, URL parsing, jittered throttle, UA pool, backoff."""
from __future__ import annotations

import logging
import random
import re
import time
from dataclasses import dataclass

# `re.I`: hosts are case-insensitive per RFC 3986, and `.match()` is not.
# Chromium already lowercases `.href` from the DOM, so this only covers a
# hand-typed or autocapitalised paste like `Https://WWW.TikTok.com/tag/x`.
_VIDEO_RE = re.compile(r"https?://(?:www\.)?tiktok\.com/@[\w.\-]+/video/(\d+)", re.I)
_PHOTO_RE = re.compile(r"https?://(?:www\.)?tiktok\.com/@[\w.\-]+/photo/(\d+)", re.I)
# Slug allows: \w (Unicode word chars — Vietnamese, Russian, etc.),
# hyphen, and `%` for percent-encoded URLs (e.g., Arabic slugs pasted from browser).
_MUSIC_RE = re.compile(r"https?://(?:www\.)?tiktok\.com/music/[\w\-%]+-(\d+)", re.I)
# `/search?q=` (tab "Top") và `/search/video?q=` (tab "Video", link user dán từ
# thanh địa chỉ) cùng là trang kết quả liệt kê được video. Tab khác (user, photo,
# live, ...) KHÔNG nằm trong đây — xem `_SEARCH_TAB_KHAC_RE`.
_SEARCH_RE = re.compile(r"https?://(?:www\.)?tiktok\.com/search(?:/video)?/?\?", re.I)
_SEARCH_VIDEO_TAB_RE = re.compile(r"(https?://(?:www\.)?tiktok\.com/search)/video/?(\?)", re.I)
# Tab search không liệt kê video (người dùng, ảnh, live, âm thanh...) ⇒ báo lỗi rõ, không rơi yt-dlp.
_SEARCH_TAB_KHAC_RE = re.compile(r"https?://(?:www\.)?tiktok\.com/search/(?!video/?\?)[\w\-]+/?\?", re.I)
# Hashtag page: /tag/<slug>. Same slug charset as music (Unicode word chars,
# hyphen, percent-encoding) but with no trailing numeric id to anchor on.
_TAG_RE = re.compile(r"https?://(?:www\.)?tiktok\.com/tag/([\w\-%]+)", re.I)
# Profile page: /@handle with nothing after it. The trailing anchor keeps
# /@handle/video/<id> out — that is one video, not a page to enumerate.
# Ported from the MacBook lineage (macbook-legacy-main, dec9fdc), re-anchored
# to this tree's .match() convention.
_PROFILE_RE = re.compile(r"https?://(?:www\.)?tiktok\.com/@[\w.\-]+/?(?:[?#]|$)", re.I)
_FB_ADS_RE = re.compile(r"https?://(?:www\.)?facebook\.com/ads/library/?\?", re.I)
# Google Drive folder share link. Covers all three URL shapes the share UI
# emits: `/folders/<ID>`, `/drive/folders/<ID>`, and `/drive/u/<N>/folders/<ID>`.
# ID is base64-ish — word chars and dashes.
_GDRIVE_FOLDER_RE = re.compile(
    r"https?://drive\.google\.com/(?:drive/(?:u/\d+/)?)?folders/([\w\-]+)", re.I
)
# FBCDN MP4 URLs embed `xpv_asset_id` inside a base64-encoded `efg=` query
# param. Extracting it lets us name the downloaded file deterministically so
# resume-on-rerun works without re-downloading.
_FB_ASSET_RE = re.compile(r'"xpv_asset_id":(\d+)')

# Pool of recent Chrome desktop UA strings. Rotated per scrape session.
USER_AGENTS = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
)

# Hide common headless fingerprints (best-effort, not foolproof).
STEALTH_INIT_JS = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
window.chrome = window.chrome || { runtime: {} };
"""


def setup_logger(verbose: bool = False) -> logging.Logger:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(message)s",
        datefmt="%H:%M:%S",
    )
    return logging.getLogger("ttmd")


@dataclass(frozen=True)
class VideoRef:
    """Stable reference to one TikTok video.

    Everything after `url` is optional catalogue metadata: the hashtag index
    hands it to us for free (its response carries 31 fields; this tool used to
    read two), while the Playwright scrapers and the Facebook Ads path have no
    equivalent and leave it None. Nothing in the download path reads these —
    they exist so the library grid can filter by market and show duration
    without a second round trip, and a source that cannot supply them still
    works exactly as before.
    """

    video_id: str
    url: str
    title: str | None = None
    author: str | None = None
    region: str | None = None
    duration: int | None = None
    play_count: int | None = None
    # The sound this video uses. Kept because "more like this" starts from the
    # sound more often than from the hashtag — a music page is one of the two
    # sources that actually enumerate well here, and TikTok trends cluster by
    # sound. Like the rest, it rides along free in the index response.
    music_id: str | None = None
    # Filled from yt-dlp's `extract_info` after the download, never by an
    # enumerator. `title` from the listing is a snippet cut at ~70 characters;
    # `description` is the full caption. Kept for grouping videos into styles
    # after a download — the only moment it is free, since nothing re-reads it.
    description: str | None = None
    track: str | None = None
    artist: str | None = None
    # Video lấy từ tab `/shorts` của kênh YouTube: mục của tab đó KHÔNG BAO GIỜ mang `duration`, nên trần thời
    # lượng phải kiểm SAU khi tải (xem `web/queue.py::_JobProgress`). Chỉ `nguon.YoutubeKenh` đặt cờ này.
    la_short: bool = False
    # Chế độ tải ẢNH (xem `tai_anh_cau_hinh`). Mặc định = video thường: mọi nguồn/đường cũ không đặt gì ⇒ y hệt trước.
    # `loai`: "video" | "anh" (ref ra khỏi nguồn luôn đã phân loại — không có "chưa rõ").
    # `anh_urls`: MỖI phần tử là tuple URL dự phòng cho MỘT tệp, theo thứ tự tệp trong bài; tải phải thử lần lượt
    # (đã đo: một host `urlList[0]` timeout, `urlList[1]` thành công). Vd `(("u1a", "u1b"), ("u2a",))` = 2 tệp.
    # `anh_kieu`: cùng độ dài `anh_urls`, mỗi phần tử "anh" hoặc "video" (con-video của carousel Instagram).
    # Ref ảnh mang `video_id` = `bai_id` (`anh-<nt>-<id bài>`); `filename` (một ref = `<id>.mp4`) KHÔNG áp cho ảnh.
    loai: str = "video"
    anh_urls: tuple = ()
    anh_kieu: tuple = ()

    @property
    def filename(self) -> str:
        return f"{self.video_id}.mp4"


# Log không được mang URL hay handle của khách (nguồn quét, thông điệp lỗi yt-dlp/Playwright có "Call log").
# URL có scheme (thường hoặc mã hoá `https%3A%2F%2F`) che tới khoảng trắng/ngoặc/dấu phẩy — không ăn `)` `]` `,` theo sau.
# Dạng không scheme chỉ che khi là `www.<host>/<đường dẫn>`: host trần (`host='www.tiktok.com'`) được phép giữ.
# Handle: `@`/`%40` NGAY SAU `/`/`%2F` — bắt buộc có dấu gạch để không che email (`a@x.vn`); `@handle` trần trong Call
# log luôn nằm trong một URL nên đã bị mẫu URL che.
_KY_DUNG = r"[^\s\"'<>(),\[\]]"
_MAU_URL = re.compile(rf"(?i)(?:https?://|https?%3A%2F%2F){_KY_DUNG}+|www\.[^\s\"'<>(),/]+/{_KY_DUNG}*")
_MAU_HANDLE = re.compile(r"(?i)(?:/|%2F)(?:@|%40)[\w.\-]+")
# Google Drive: id thư mục/file là quyền truy cập (ai có link là mở được) nên không được vào log.
# Ba dạng còn lọt qua `_MAU_URL`: đường dẫn trần không scheme (`drive.google.com/drive/folders/<id>`),
# `folders/<id>` đứng một mình trong thông điệp thư viện, và mã `gd-<id>` của chính tool này
# (tên file, `video_id` trong dòng "✓/✗"). Host FBCDN trần (không scheme) mang chữ ký `oh=`/`oe=`
# trong query nên che cả đường dẫn lẫn query.
_MAU_DRIVE = re.compile(
    r"(?i)(?:drive|docs)\.google\.com/[^\s\"'<>(),\[\]]*|folders/[\w\-]+|\bgd-[\w\-]+"
    # `id`/`ID` kèm `:` hoặc `=` rồi một chuỗi dài: gdown báo "… for folder ID: <id> (status code …)" và
    # urllib3/requests báo "… url: /uc?id=<id>&export=download". Tuyến tính (không lồng lượng từ).
    r"|\bid\s*[:=]\s*[\w\-]{20,}")
# Id video của link lẻ đa nền tảng (`yt-`, `ig-`, `fbv-`, `x-`, `pin-`, `dy-`, `bili-`, `snap-` + id nền tảng) là
# dấu vết nội dung khách đã tải nên không vào log, cùng lý do với `gd-`. Cần ≥6 ký tự sau gạch để `yt-dlp:` (tên thư
# viện, vào log DEBUG) không bị che; che dư một chuỗi như `x-forwarded-for` chỉ làm log kém đọc, che thiếu mới là rò.
# `fb-` (Ads Library, số tài sản quảng cáo công khai) và `fbv-` trước giờ không che: `fb-` giữ nguyên; `fbv-` che vì
# là id video người dùng dán link. `fbp-` (id ảnh Facebook page, `anh-fbp-<id>`) che cùng lý do; `anh-ig-<mã>` đã che nhờ
# `ig-`, còn `anh-tt-<id>` GIỮ nguyên như id TikTok (cố ý, xem dưới) nên KHÔNG thêm `anh`/`tt` vào mẫu này.
_MAU_ID_NEN_TANG = re.compile(r"(?i)\b(?:yt|ig|fbv|fbp|x|pin|dy|bili|snap)-([\w\-]{6,})")
# Thông điệp lỗi của yt-dlp mở đầu bằng `[extractor] <id video>:` (id TRẦN, không tiền tố) — vd
# `ERROR: [youtube] dQw4w9WgXcQ: Video unavailable`. Che id, giữ nhãn extractor và lý do.
# TikTok KHÔNG che: id video TikTok trong thông điệp lỗi được GIỮ có chủ đích (để dò đúng video hỏng).
# Trang tab YouTube (`[youtube:tab]`) dùng chính handle kênh làm "id" (`@kenh.rieng: This channel does not have a
# shorts tab`) và gắn đuôi ` page N` cho lỗi trang tiếp (`UC… page 1: HTTP Error 429`) ⇒ nhận cả hai dạng; handle
# LUÔN che.
_MAU_ID_YTDLP = re.compile(r"(?i)(\[(?!tiktok)[\w:\-]+\]\s+)(@[\w.\-]+|[\w\-]{6,64})(?=(?:\s+page\s+\d+)?:)")


def _giong_id_nen_tang(tok: str) -> bool:
    """Chuỗi sau tiền tố có HÌNH id thật (có chữ số, chữ HOA hoặc `_`) chứ không phải một từ thường như
    `dlp-ejs` (trong `yt-dlp-ejs`) hay `forwarded-for` (trong `x-forwarded-for`). Dấu `-` KHÔNG tính: từ ghép
    tiếng Anh có `-`. Id thật không có chữ số/HOA/`_` nào (11 ký tự toàn chữ thường và `-`) là khả năng cực nhỏ."""
    return any(c.isdigit() or c.isupper() or c == "_" for c in tok)


def _giong_id_ytdlp(tok: str) -> bool:
    """Như trên cho id đứng sau `[extractor] `: từ thường tiếng Anh (`Destination`, `Traceback`, `Extracting`)
    chỉ viết hoa chữ đầu nên không tính chữ hoa ĐẦU; `-` được tính (id YouTube có `-` giữa chừng)."""
    return any(c.isdigit() or c.isupper() or c in "_-" for c in tok[1:]) or tok[0].isdigit()
# Neo đầu token (`(?<![\w.\-])`): không có nó, `[\w.\-]*` thử lại từ MỌI vị trí trong một token dài ⇒ O(n²),
# mà formatter chạy trên mọi dòng log.
_MAU_FBCDN = re.compile(r"(?i)(?<![\w.\-])[\w.\-]*fbcdn\.net[^\s\"'<>(),\[\]]*")


def che_url(text: object, toi_da: int | None = 300) -> str:
    """Thông điệp để LOG: URL → `<url>`, `/@handle` → `/@<h>`, cắt `toi_da` ký tự (`None` = không cắt — dùng
    cho formatter, nơi traceback phải còn đủ). Giữ phần chữ còn lại (mã lỗi, lý do): log là nơi duy nhất còn
    thông điệp lỗi tải."""
    s = _MAU_URL.sub("<url>", str(text))
    s = _MAU_DRIVE.sub("<drive>", s)
    s = _MAU_ID_NEN_TANG.sub(lambda m: "<id>" if _giong_id_nen_tang(m.group(1)) else m.group(0), s)
    s = _MAU_ID_YTDLP.sub(lambda m: m.group(1) + (
        "@<h>" if m.group(2).startswith("@") else "<id>" if _giong_id_ytdlp(m.group(2)) else m.group(2)), s)
    s = _MAU_FBCDN.sub("<url>", s)
    s = _MAU_HANDLE.sub("/@<h>", s)
    return s if toi_da is None or len(s) <= toi_da else s[:toi_da] + "…"


def loai_nguon(url: str) -> str:
    """Loại nguồn quét để LOG thay cho chính URL: `video|profile|music|tag|khac`."""
    s = (url or "").lower()
    if _SEARCH_RE.match(s) or _SEARCH_TAB_KHAC_RE.match(s):
        return "khac"   # trang search (kể cả `/search/video/?q=` có `/` thừa): không phải một video lẻ
    if "/video/" in s or "/photo/" in s:
        return "video"
    if "/@" in s:
        return "profile"
    if "/music/" in s:
        return "music"
    if "/tag/" in s:
        return "tag"
    return "khac"


def parse_video_url(url: str) -> VideoRef | None:
    """Extract video_id from a TikTok video URL. Returns None if no match."""
    m = _VIDEO_RE.match(url.strip())
    if not m:
        return None
    return VideoRef(video_id=m.group(1), url=url)


def parse_photo_url(url: str) -> str | None:
    """Id số của bài ảnh TikTok `/@user/photo/<id>`, hoặc None nếu không khớp."""
    m = _PHOTO_RE.match(url.strip())
    return m.group(1) if m else None


def is_music_page(url: str) -> bool:
    """True if url is a TikTok music aggregation page."""
    return bool(_MUSIC_RE.match(url.strip()))


def is_search_page(url: str) -> bool:
    """True if url is a TikTok search results page (`/search?q=...` or `/search/video?q=...`)."""
    return bool(_SEARCH_RE.match(url.strip()))


def is_search_tab_khong_ho_tro(url: str) -> bool:
    """True nếu là tab search TikTok không liệt kê được video (`/search/user?q=`, `/search/photo?q=`, ...)."""
    return bool(_SEARCH_TAB_KHAC_RE.match(url.strip()))


def chuan_hoa_search_url(url: str) -> str:
    """`/search/video?q=` → `/search?q=`; mọi URL khác giữ nguyên.

    Đo 14/12 (máy dev, ẩn danh, cùng scraper): `/search?q=X` ra 40 link, feed
    `search/general/full` về; `/search/video?q=X` ra 0 link và KHÔNG có feed nào về
    ⇒ tab Video không đi đường feed mà scraper hâm/đọc được. Trang `/search` cùng
    từ khoá liệt kê cùng loại thẻ video nên dùng nó thay.
    """
    u = url.strip()
    return _SEARCH_VIDEO_TAB_RE.sub(r"\1\2", u, count=1) if _SEARCH_VIDEO_TAB_RE.match(u) else url


def is_tag_page(url: str) -> bool:
    """True if url is a TikTok hashtag page (`/tag/<slug>`)."""
    return bool(_TAG_RE.match(url.strip()))


def parse_tag_slug(url: str) -> str | None:
    """Extract the hashtag name from a /tag/<slug> URL, or None.

    Reads the slug out of the match group. Splitting on the literal
    "tiktok.com/tag/" looked equivalent but is case-SENSITIVE, while the
    pattern is `re.I` — so a hand-typed "Https://WWW.TikTok.com/tag/x" matched
    the gate and then raised IndexError, which is exactly the paste `re.I` was
    added to accept.
    """
    m = _TAG_RE.match(url.strip())
    return m.group(1) if m else None


def is_profile_page(url: str) -> bool:
    """True if url is a TikTok profile page (`/@handle`, nothing after it)."""
    return bool(_PROFILE_RE.match(url.strip()))


def is_tiktok_collection(url: str) -> bool:
    """Any TikTok URL this tool can enumerate — music, search, tag, profile.

    Music, search and profile pages render the same `a[href*="/video/"]` cards
    in a lazy-loading scroller, so `scrape_music_page` handles them without
    page-type branching. A hashtag does NOT come from the browser at all — see
    `hashtag_enumerator` for why TikTok makes that impossible.
    """
    return (is_music_page(url) or is_search_page(url)
            or is_tag_page(url) or is_profile_page(url))


def is_gdrive_folder(url: str) -> bool:
    """True if url is a public Google Drive folder share link."""
    return bool(_GDRIVE_FOLDER_RE.match(url.strip()))


def is_fb_ads_library(url: str) -> bool:
    """True if url targets Facebook's Ads Library (any filter combination)."""
    return bool(_FB_ADS_RE.match(url.strip()))


def parse_fb_video_url(url: str) -> "VideoRef | None":
    """Extract a stable id from a FBCDN MP4 URL.

    The `efg=` query param holds base64-encoded JSON that contains the
    `xpv_asset_id`. We base64-decode and regex it out. Falls back to a hash of
    the URL's path if decoding fails — file naming stays deterministic either
    way, so resume / dedup still work.
    """
    import base64
    import hashlib
    import urllib.parse

    try:
        qs = urllib.parse.urlparse(url).query
        params = urllib.parse.parse_qs(qs)
        efg = params.get("efg", [""])[0]
        if efg:
            # FB uses standard base64 (with '%3D' = '=' padding) in URL form.
            efg_pad = efg + "=" * (-len(efg) % 4)
            decoded = base64.b64decode(efg_pad).decode("utf-8", "replace")
            m = _FB_ASSET_RE.search(decoded)
            if m:
                return VideoRef(video_id=f"fb-{m.group(1)}", url=url)
    except Exception:  # noqa: BLE001 — fall back rather than refuse to download
        pass
    # Fallback: short hash of the URL path (auth params stripped).
    path = urllib.parse.urlparse(url).path
    digest = hashlib.sha1(path.encode()).hexdigest()[:12]
    return VideoRef(video_id=f"fb-{digest}", url=url)


def random_user_agent(rng: random.Random | None = None) -> str:
    return (rng or random).choice(USER_AGENTS)


class JitterThrottle:
    """Enforce a random delay in [base*0.75, base*2.0] between calls — hoặc trong `khoang=(thấp, cao)` giây
    khi được truyền (nền tảng link lẻ: khoảng cố định 10–20 s, không suy từ `base`)."""

    def __init__(self, base_seconds: float, rng: random.Random | None = None,
                 khoang: tuple[float, float] | None = None):
        self.base = max(0.0, base_seconds)
        self.rng = rng or random.Random()
        self.khoang = khoang
        self._last = 0.0

    def _next_interval(self) -> float:
        if self.khoang is not None:
            return self.rng.uniform(*self.khoang)
        if self.base <= 0:
            return 0.0
        return self.rng.uniform(self.base * 0.75, self.base * 2.0)

    def wait(self) -> None:
        interval = self._next_interval()
        if interval == 0.0:
            return
        elapsed = time.monotonic() - self._last
        remain = interval - elapsed
        if remain > 0:
            time.sleep(remain)
        self._last = time.monotonic()


def adaptive_backoff(failure_streak: int, max_seconds: float = 300.0) -> float:
    """Return cool-down seconds given consecutive-failure count (1-indexed)."""
    if failure_streak <= 0:
        return 0.0
    seconds = min(30.0 * (2 ** (failure_streak - 1)), max_seconds)
    return seconds


# ===========================================================================
# MÃ LÝ DO DỪNG — một bộ duy nhất cho MỌI nhánh quét
# ===========================================================================
# Cố ý là hằng ngắn chứ không phải câu văn: caller phải SO SÁNH được, và chuỗi
# tiếng Anh dài sẽ bị ai đó sửa cho "dễ đọc" rồi làm hỏng so sánh. Câu chữ cho
# người dùng nằm ở `web/static/stop-reason-text.js::STOP_REASON_TEXT`.
#
# Bộ này nằm ở `utils` vì từ 21/09 có HAI nơi sinh ra nó: `hashtag_enumerator`
# (nhánh hashtag) và `scraper` (music/search/profile, khi biết đào sâu). Hai
# bản sao của cùng một bộ mã là hai bản sẽ lệch, và lệch ở đây nghĩa là giao
# diện hiện một câu cho một lý do nó không hiểu.
STOP_COMPLETE = ""            # lấy đủ số đã xin
STOP_INDEX_FAILED = "index_failed"
STOP_STALLED = "stalled"
STOP_PAGE_CAP = "page_cap"
# Nguồn còn trả dữ liệu tốt, nhưng MỌI thứ nó đưa ra thư viện đã có.
STOP_ALREADY_OWNED = "already_owned"
# Nguồn không đưa ra video nào ngay từ lượt ĐẦU — link sai, hết hạn, hoặc
# loại trang này không trả item cho phiên hiện tại.
STOP_SOURCE_EMPTY = "source_empty"
# Chạm trần thời gian của một lượt tải (user chốt 10 phút, 21/09). Chạy lại
# CÓ THỂ ra thêm — khác hẳn `already_owned`, nơi chạy lại chắc chắn vô ích.
STOP_HET_THOI_GIAN = "het_thoi_gian"
# Đã dùng hết số vòng quét lại cho phép (user chốt 5, 21/09).
STOP_HET_VONG = "het_vong"
# Một lượt giữa chừng trả về 0 video sau khi lượt trước đã ra video. Dấu hiệu
# bị chặn mềm, nên lời khuyên là NGHỈ rồi hãy chạy lại — chạy lại ngay chỉ làm
# đậm thêm dấu vết. Phân biệt với `source_empty`: ở đó nguồn chưa bao giờ trả
# gì, ở đây nó đang trả rồi ngừng.
STOP_NGHI_BI_CHAN = "nghi_bi_chan"
# Feed của TikTok (search/music/trang cá nhân) trả HTTP 200 thân 0 BYTE ở MỌI
# phản hồi đo được trong lượt tải, và không gom được video mới nào. Khác
# `already_owned` (nguồn còn đưa, mình có hết) và `source_empty` (không gom được
# gì): ở đây có thể gom được một video lẻ không đến từ feed. Đo 01–02/10: trang
# hiện captcha với trình duyệt tự động, và không cookie / cookie khác rỗng y hệt
# ⇒ KHÔNG phải do cookie; câu chữ ở `stop-reason-text.js::STOP_REASON_TEXT.feed_rong`.
STOP_FEED_RONG = "feed_rong"
# Không tra được mã (challenge id) của hashtag nên chưa đọc được trang nào:
# trang hashtag không tải được (mạng, TikTok chặn/giới hạn tần suất), hashtag
# sai/không tồn tại, hoặc trang trả nhiều mã khác nhau
# (`hashtag_enumerator.resolve_challenge_id`). Trước đây ca này trả rỗng mà
# không báo lý do ⇒ lượt tải hiện "Xong"/"Thiếu" không một chữ giải thích.
STOP_HASHTAG_KHONG_TRA_DUOC = "hashtag_khong_tra_duoc"
# Đĩa dưới ngưỡng an toàn GIỮA job nền tảng khác: dừng trước khi tải file kế, không tải tiếp
# cho tới khi đầy. Các file đã lên Drive vẫn tính; chạy lại sẽ bỏ qua chúng (lọc trùng).
STOP_HET_DIA = "het_dia"
# Pacer trần IP toàn hệ thống (lane nền tảng khác, `web/pacer.py`): job dừng KHÔNG ngủ để lane không bị chặn.
# `tran_gio` chạm trần theo giờ — chạy lại được khi cửa sổ trống; `tran_ngay` hết trần ngày (giờ VN).
STOP_TRAN_GIO = "tran_gio"
STOP_TRAN_NGAY = "tran_ngay"
# Nền tảng trả tín hiệu CHẶN (bot-check / captcha / bị giới hạn tần suất / HTTP 429): nền tảng bị tắt tới khi admin bật lại.
STOP_BI_CHAN = "bi_chan"
# Job YouTube mà máy không có Deno: dừng trước khi gọi yt-dlp lần nào (cấu hình máy hỏng, không phải lỗi video).
STOP_THIEU_DENO = "thieu_deno"
# Job Instagram hàng loạt (R-08): không có cookie IG dùng được (chưa dán / hỏng) ⇒ dừng TRƯỚC khi mở trang, không chạy
# ẩn danh. `ig_mat_phien`: phiên IG mất giữa chừng hoặc cookie hết hạn / bị IG chặn (đăng nhập lại, challenge, 429,
# XHR báo lỗi…) ⇒ job `failed` nhãn "Cookie IG hết hạn / bị IG chặn", KHÔNG BAO GIỜ "xong" rỗng.
STOP_IG_CHUA_CO_COOKIE = "ig_chua_co_cookie"
STOP_IG_MAT_PHIEN = "ig_mat_phien"
# Facebook page hàng loạt (R-09, Đường A không cookie): hộp thoại đăng nhập KHÔNG đóng được (không có nút Close) mà chưa
# đủ số xin ⇒ dừng nhãn riêng. Phát cả khi 0 video mới mà thư viện đã có vài mã (không bao giờ `already_owned`): tường mới
# là lý do chưa đủ, không phải "đã có hết". Job `failed` khi rỗng; chạy lại vô ích (cần cookie tài khoản phụ — Đường B).
STOP_FB_CHAN_DANG_NHAP = "fb_chan_dang_nhap"
# Chế độ tải ảnh (`VIDEODL_TAI_ANH_BAT`) đang TẮT mà job ảnh vẫn tới được `process_job` (tạo lúc cờ bật, cờ tắt sau đó):
# job `failed` ngay ở đầu hàm, trước mọi lời gọi nguồn — không chạy như job video.
STOP_TAI_ANH_TAT = "tai_anh_tat"
