"""Họ logo: gộp video cùng template edit, gộp hit agy cả họ thành quỹ đạo thời gian (plan 261130 §P1, §R2b-3).

Logo của một họ bán trong suốt, xoay, hiện từng đoạn và nhảy chỗ, nhưng CÁC VIDEO CÙNG HỌ DÙNG CHUNG LỊCH TRÌNH. agy chỉ bắt vài hit
mỗi video ⇒ gộp hit cả họ theo THỜI GIAN (giây, không theo chỉ số khung vì fps có thể khác). Thuần lõi: không I/O, không gọi agy.
Box trong quỹ đạo ở toạ độ CHUẨN HOÁ 0–1 (độc lập độ phân giải); `DoanHo.box_px` đổi về pixel cho từng video.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Sequence

from .box_moi import BoxMoi
from .ho_logo_bien import (NGUONG_CO_MAT_BIEN, co_mat_bien, bien_co_mat, dung_mau_bien)  # noqa: F401  (xuất lại API present theo biên)

# Gom họ (§R2b-3). Thời lượng/fps CHỈ là điều kiện cần; bằng chứng gộp = khớp hit độc lập.
DUNG_SAI_THOI_LUONG_S = 0.3   # |Δ thời lượng| tối đa giữa hai video cùng họ
DUNG_SAI_FPS = 0.5
LECH_T_TOI_DA_S = 0.5         # hai hit "cùng lúc" khi |Δt| ≤ giá trị này
IOU_TOI_THIEU = 0.5           # ... và IoU box ≥ giá trị này
SO_DOAN_KHOP_TOI_THIEU = 2    # số đoạn hit ĐỘC LẬP khớp để gộp (không móc biên)
# Quỹ đạo
KHOANG_DOAN_S = 1.0           # hai hit liền kề cách > giá trị này ⇒ sang đoạn mới
IOU_NHAY_CHO = 0.1            # hai hit liền kề IoU < giá trị này ⇒ logo nhảy chỗ ⇒ sang đoạn mới (không nội suy xuyên nhảy)
NGOAI_SUY_TOI_DA_S = 1.5      # box chỉ được giữ/nội suy trong ±giá trị này quanh hit; xa hơn ⇒ None
# Cổng an toàn họ (thay CUM_LON từng video của duong_ong.py)
HIT_TOI_THIEU_DOAN_HO = 3
VIDEO_TOI_THIEU_DOAN_HO = 2
# Box bơm chỉ được nhận khi NỐI vào cụm sẵn có của video: IoU ≥ ngưỡng này với một box sẵn có/đã nhận (= IOU_CUNG_CHO của gom_vet,
# nên `gom_vet` chắc chắn gộp vào cùng cụm, không đẻ vết 1 box mới). Box không khớp ⇒ bỏ.
IOU_NOI_VET = 0.30

BoxChuan = tuple[float, float, float, float]  # x0, y0, x1, y1 trong 0–1


@dataclass(frozen=True)
class VideoHo:
    id: str
    fps: float
    so_khung: int
    boxes: tuple[BoxMoi, ...] = ()
    rong: int = 1   # pixel; mặc định 1 ⇒ box coi như đã chuẩn hoá nếu người gọi đưa số 0–1 (test); thực tế truyền cỡ khung
    cao: int = 1

    @property
    def thoi_luong(self) -> float:
        return self.so_khung / self.fps if self.fps > 0 else 0.0


@dataclass(frozen=True)
class Hit:
    t: float
    video: str
    box: BoxChuan


@dataclass(frozen=True)
class DoanHo:
    """Một đoạn logo hiện liên tục ở (gần) một chỗ. t0/t1 = thời điểm hit đầu/cuối; box ngoài [t0,t1] chỉ giữ trong ±NGOAI_SUY_TOI_DA_S."""
    t0: float
    t1: float
    hits: tuple[Hit, ...] = field(default=())

    def box_tai(self, t: float) -> BoxChuan | None:
        """Box chuẩn hoá tại giây t: nội suy tuyến tính giữa hai hit kề; ngoài đầu/cuối giữ box hit gần nhất nếu ≤ NGOAI_SUY_TOI_DA_S."""
        if t < self.t0 - NGOAI_SUY_TOI_DA_S or t > self.t1 + NGOAI_SUY_TOI_DA_S or not self.hits:
            return None
        if t <= self.hits[0].t:
            return self.hits[0].box
        if t >= self.hits[-1].t:
            return self.hits[-1].box
        for a, b in zip(self.hits, self.hits[1:]):
            if a.t <= t <= b.t:
                k = 0.0 if b.t == a.t else (t - a.t) / (b.t - a.t)
                return tuple(p + k * (q - p) for p, q in zip(a.box, b.box))  # type: ignore[return-value]
        return None

    def box_px(self, t: float, rong: int, cao: int) -> tuple[int, int, int, int] | None:
        """Như box_tai nhưng ra (x, y, w, h) pixel cho video cỡ rong×cao."""
        b = self.box_tai(t)
        if b is None:
            return None
        return round(b[0] * rong), round(b[1] * cao), max(1, round((b[2] - b[0]) * rong)), max(1, round((b[3] - b[1]) * cao))


def _chuan(b: BoxMoi, v: VideoHo) -> BoxChuan:
    r, c = max(1, v.rong), max(1, v.cao)
    return b.x / r, b.y / c, (b.x + b.w) / r, (b.y + b.h) / c


def _iou(a: BoxChuan, b: BoxChuan) -> float:
    iw, ih = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    gd = iw * ih
    h = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - gd
    return gd / h if h > 0 else 0.0


def _hit_video(v: VideoHo) -> list[Hit]:
    return sorted((Hit(b.khung / v.fps, v.id, _chuan(b, v)) for b in v.boxes), key=lambda h: h.t) if v.fps > 0 else []


def _chia_doan(hits: list[Hit]) -> list[list[Hit]]:
    """Chia hit đã sắp theo t thành đoạn: cách > KHOANG_DOAN_S hoặc nhảy chỗ (IoU < IOU_NHAY_CHO) ⇒ đoạn mới."""
    out: list[list[Hit]] = []
    for h in hits:
        if out and h.t - out[-1][-1].t <= KHOANG_DOAN_S and _iou(out[-1][-1].box, h.box) >= IOU_NHAY_CHO:
            out[-1].append(h)
        else:
            out.append([h])
    return out


def _so_doan_khop(a: VideoHo, b: VideoHo) -> int:
    """Số đoạn hit ĐỘC LẬP khớp giữa hai video: cặp đoạn (sa, sb) khớp nếu có hit |Δt| ≤ LECH_T_TOI_DA_S và IoU ≥ IOU_TOI_THIEU.
    Độc lập = đếm đoạn riêng biệt ở CẢ hai phía (min số đoạn a khác nhau, số đoạn b khác nhau) ⇒ nhiều hit cùng một đoạn chỉ tính 1."""
    da, db = _chia_doan(_hit_video(a)), _chia_doan(_hit_video(b))
    khop = {(i, j) for i, sa in enumerate(da) for j, sb in enumerate(db)
            if any(abs(x.t - y.t) <= LECH_T_TOI_DA_S and _iou(x.box, y.box) >= IOU_TOI_THIEU for x in sa for y in sb)}
    return min(len({i for i, _ in khop}), len({j for _, j in khop}))


def _dieu_kien_can(a: VideoHo, b: VideoHo) -> bool:
    return abs(a.thoi_luong - b.thoi_luong) <= DUNG_SAI_THOI_LUONG_S and abs(a.fps - b.fps) <= DUNG_SAI_FPS


def gom_ho(videos: Sequence[VideoHo],
           khop_bien: Callable[[VideoHo, VideoHo], bool] | None = None) -> list[list[VideoHo]]:
    """Gom video thành họ (union-find). Gộp a~b khi thoả điều kiện cần (thời lượng ±0,3 s, fps) VÀ khớp ≥ SO_DOAN_KHOP_TOI_THIEU
    đoạn hit độc lập. Móc tuỳ chọn `khop_bien(a, b)` (khớp biên đa khung): khi khớp đúng 1 đoạn agy mà móc trả True cũng gộp.
    Mặc định None = không dùng. Không bao giờ gộp chỉ vì cùng thời lượng/fps. Video không khớp ai ⇒ họ 1 phần tử.
    Họ giữ thứ tự đầu vào (họ theo video đầu tiên, video trong họ theo thứ tự đầu vào)."""
    cha = list(range(len(videos)))

    def goc(i: int) -> int:
        while cha[i] != i:
            cha[i] = cha[cha[i]]
            i = cha[i]
        return i

    for i in range(len(videos)):
        for j in range(i + 1, len(videos)):
            a, b = videos[i], videos[j]
            if goc(i) == goc(j) or not _dieu_kien_can(a, b):
                continue
            n = _so_doan_khop(a, b)
            if n >= SO_DOAN_KHOP_TOI_THIEU or (n == 1 and khop_bien is not None and khop_bien(a, b)):
                cha[goc(i)] = goc(j)
    ho: dict[int, list[VideoHo]] = {}
    for i, v in enumerate(videos):
        ho.setdefault(goc(i), []).append(v)
    return sorted(ho.values(), key=lambda h: videos.index(h[0]))


def quy_dao_ho(ho: Sequence[VideoHo]) -> list[DoanHo]:
    """Gộp hit cả họ theo thời gian (giây) thành danh sách đoạn {t0, t1, hits}; box theo thời gian qua `DoanHo.box_tai`."""
    hits = sorted((h for v in ho for h in _hit_video(v)), key=lambda h: h.t)
    return [DoanHo(d[0].t, d[-1].t, tuple(d)) for d in _chia_doan(hits)]


def cong_cum_ho(doan: DoanHo) -> bool:
    """Cổng an toàn họ: đoạn đủ tin khi ≥ HIT_TOI_THIEU_DOAN_HO hit từ ≥ VIDEO_TOI_THIEU_DOAN_HO video khác nhau."""
    return len(doan.hits) >= HIT_TOI_THIEU_DOAN_HO and len({h.video for h in doan.hits}) >= VIDEO_TOI_THIEU_DOAN_HO


def bo_sung_box_ho(videos: Sequence[VideoHo],
                   khop_bien: Callable[[VideoHo, VideoHo], bool] | None = None) -> dict[str, list[BoxMoi]]:
    """Cổng CUM_LON theo HỌ (§P1): với mỗi đoạn quỹ đạo họ qua `cong_cum_ho` (≥3 hit từ ≥2 video), bơm vào MỖI video của họ box mồi
    tại thời điểm các hit của video ANH EM (box quỹ đạo đổi về pixel video này). Cụm của video đó vì thế đủ ≥ CUM_LON box ⇒ lõi dò +
    kiểm từng khung như mọi cụm (box bơm chỉ là mồi, không phải kết luận). Chỉ bơm box NỐI được vào cụm sẵn có của video (IoU ≥ IOU_NOI_VET với box sẵn có/đã nhận), box lạc chỗ bị bỏ. Đoạn không qua cổng / video lẻ họ ⇒ không bơm gì ⇒ cụm
    1–2 box vẫn `cho_nguoi` như cũ. Box bơm `nguon="agy"` (là hit agy thật của video cùng họ; cột nhật ký chỉ nhận agy|tay)."""
    out: dict[str, list[BoxMoi]] = {v.id: [] for v in videos}
    for ho in gom_ho(videos, khop_bien):
        if len(ho) < 2:
            continue
        for d in quy_dao_ho(ho):
            if not cong_cum_ho(d):
                continue
            for v in ho:
                if v.fps <= 0 or v.so_khung <= 0:
                    continue
                da_co = {b.khung for b in v.boxes} | {b.khung for b in out[v.id]}
                goc = [_chuan(b, v) for b in v.boxes]  # box sẵn có + box đã nhận: mốc để nối
                for h in d.hits:
                    k = min(v.so_khung - 1, max(0, round(h.t * v.fps)))
                    if h.video == v.id or k in da_co:
                        continue
                    x0, y0, x1, y1 = h.box
                    moi = BoxMoi(k, round(x0 * v.rong), round(y0 * v.cao),
                                 max(1, round((x1 - x0) * v.rong)), max(1, round((y1 - y0) * v.cao)))
                    ch = _chuan(moi, v)
                    if not any(_iou(ch, g) >= IOU_NOI_VET for g in goc):
                        continue  # không nối được vào cụm nào ⇒ bơm sẽ chỉ đẻ vết 1 box mới bị chặn
                    da_co.add(k)
                    goc.append(ch)
                    out[v.id].append(moi)
    return out
