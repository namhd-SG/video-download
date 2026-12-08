"""THƯ VIỆN logo cũ + QUỸ ĐẠO bay đã gặp (port từ thay-logo-ref-261130/loi/{thu_vien_logo,thu_vien_quy_dao}.py, v7 01/12).

Tài nguyên trong `tai_nguyen/quy_dao/` (đi kèm package, không đường dẫn cứng):
  logo_<mục>.npz : L0, L1 = độ sáng logo trên nền ĐEN / TRẮNG (logo bán trong suốt đổi dấu theo nền), a = alpha, logo = mã danh tính.
                   PR-1 chỉ cần L0/L1/a (nhận); kênh màu aC để render là việc PR-2.
  <quỹ đạo>.json : bảng tư thế (cx, cy, góc độ) theo PHA, toạ độ khung gốc 720×1280 dọc, góc theo chiều cv2.getRotationMatrix2D.
Mỗi quỹ đạo có `fps_goc` = fps của video đã học bảng (đo 02/12 trên 44 cặp có nhãn: ho1 25; elip_5s/elip_a4/lissajous_a1 30).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache, partial
from pathlib import Path
from typing import Callable

import numpy as np

THU_MUC = Path(__file__).resolve().parent.parent / "tai_nguyen" / "quy_dao"
KHUNG_GOC = (720, 1280)  # (rộng, cao) hệ toạ độ mọi bảng quỹ đạo

# Quỹ đạo là bảng ĐO THÔ theo số khung (không tuần hoàn): không co giãn, không nhịp đều theo cung.
# Mục 1 video / 1 mẫu quảng cáo đo bằng scripts/them_muc_quy_dao.py: bảng đo thô {T, diem, nb} riêng mục, cùng tên quỹ đạo = tên mục.
# mục -> (tệp tư thế, fps gốc). Thêm mục mới: thêm 1 dòng ở đây + MUC_DO_TOOL trong quy_dao/__init__.py.
MUC_DO_TOOL: dict[str, tuple[str, float]] = {
    "icon_mat_54": ("icon_mat_54_pose.json", 30.0),        # icon mặt người tròn ~96 px (video 54, 08/12)
    "icon_khien_107": ("icon_khien_107_pose.json", 30.0),  # ô vuông mờ + khiên xanh ~44 px (video 107, 08/12)
    "icon_75": ("icon_75_pose.json", 30.0),                # ảnh vuông KÍN ~57 px vừa xoay (−2,4°/khung) vừa bay, chu kỳ 150 khung (video 75, 08/12); PHỦ KÍN
    "icon_mat_76": ("icon_mat_76_pose.json", 30.0),        # ô mặt người bo góc ~73 px, bay nhanh dọc mép, không xoay (video 76, 08/12); PHỦ KÍN
}
BANG_THO = frozenset({"ho1", "icon_xanh_la", "icon_lynix", "icon_p_tim", *MUC_DO_TOOL})
# Bảng thô mà NGOÀI miền đo (NaN đuôi / quá T[-1]) = KHÔNG BIẾT đường bay (khác ho1: NaN = logo tắt thật).
# Video có khung rơi ngoài miền ⇒ `tu_the_khung` ném ValueError ⇒ cổng nội dung không đạt + render rơi v2 (agy R1b 07/12 Q1).
BANG_DUOI_KHONG_RO = frozenset({"icon_xanh_la", "icon_lynix", "icon_p_tim", *MUC_DO_TOOL})
# Màn kết KHÔNG logo ở cuối mọi video của quỹ đạo (giây): các khung đó KHÔNG gỡ (gỡ trên nền sạch = để lại vết) ⇒ tư thế NaN,
# và không tính vào miền đo khi kiểm BANG_DUOI_KHONG_RO. Lynix: 150 khung cuối (5 s, 30 fps) ở cả 61/100/81 (đo 07/12).
DUOI_KET_GIAY: dict[str, float] = {"icon_lynix": 5.0}

# CO GIÃN đường bay quanh tâm quỹ đạo (ca B3 = elip_5s ×1,15); bảng đo thô (ho1) không co giãn.
CO_GIAN = (0.87, 1.0, 1.15)


def _fourier(c, n, P):
    """c = [c0, s1, c1, (s2, c2…)] ⇒ c0 + Σ s_k sin(2πkn/P) + c_k cos(2πkn/P) (SIN TRƯỚC COS — đúng cột lstsq khi học)."""
    w = 2 * np.pi * np.asarray(n, float) / P
    out = np.full(np.shape(w), c[0], float)
    for k in range(1, (len(c) - 1) // 2 + 1):
        out += c[2 * k - 1] * np.sin(k * w) + c[2 * k] * np.cos(k * w)
    return out


def _doc_json(ten: str) -> dict:
    return json.loads((THU_MUC / ten).read_text(encoding="utf-8"))


def ho1() -> np.ndarray:
    """ho1: lịch tư thế CHUNG theo số khung (bảng đo thô, không tuần hoàn; khung không đo = NaN)."""
    P = {int(k): v for k, v in _doc_json("ho1_pose.json").items()}
    t = np.full((max(P) + 1, 3), np.nan)
    for k, v in P.items():
        t[k] = v[:3]
    return t


def _gap_khuc(ten: str) -> np.ndarray:
    """Bảng thô (nb, 3) từ json {T, diem, nb}: nội suy tuyến tính theo SỐ KHUNG giữa các mốc; khung > T[-1] không biết = NaN; góc 0."""
    d = _doc_json(ten)
    t, p = np.array(d["T"], float), np.array(d["diem"], float)
    k = np.arange(int(d["nb"]), dtype=float)
    # logo xoay (icon_75): json có "goc_do" (góc logo cũ từng mốc T, độ, chiều cv2) ⇒ nhận dùng xoay mẫu; không có ⇒ góc 0 như cũ
    g = np.interp(k, t, d["goc_do"]) if "goc_do" in d else np.zeros(len(k))
    out = np.c_[np.interp(k, t, p[:, 0]), np.interp(k, t, p[:, 1]), g]
    out[k > t[-1]] = np.nan
    return out


def icon_xanh_la() -> np.ndarray:
    """icon vuông xanh lá mờ (74/90/91): đường gấp khúc qua góc hộp tâm theo SỐ KHUNG từ 0 (bảng thô như ho1: không tuần hoàn);
    khung > T[-1] không biết = NaN. Độ dài bảng `nb` = số pha dò. Không xoay (góc 0)."""
    return _gap_khuc("icon_xanh_la_pose.json")


def icon_p_tim() -> np.ndarray:
    """chữ P tím (82/83): dội tường kiểu DVD nhảy BẬC không đều ⇒ lưu ĐO THÔ từng khung 0..293 (mốc = mọi khung), cùng pha ở 82/83.
    Khung > 293 không biết = NaN (video dài hơn ⇒ BANG_DUOI_KHONG_RO từ chối). Không xoay."""
    return _gap_khuc("icon_p_tim_pose.json")


def _tam_giac(p0: float, v: float, lo: float, hi: float, t: np.ndarray) -> np.ndarray:
    """Toạ độ dội tường: đi từ p0 chiều ÂM trước với tốc độ v, phản xạ giữa lo và hi (sóng tam giác chu kỳ 2(hi−lo)/v)."""
    L = hi - lo
    u = np.mod((p0 - lo) - v * t, 2 * L)
    return lo + np.where(u <= L, u, 2 * L - u)


def icon_lynix_tai(t) -> np.ndarray:
    """Tư thế (len(t), 3) của icon Lynix tại chỉ số bảng t (lẻ được) theo công thức dội tường, KHÔNG cắt k_max: chỉ dùng để đo
    ranh màn kết (đoạn sau ranh logo đã tắt, cần biết "nếu còn thì ở đâu"), không dùng để gỡ."""
    d = _doc_json("icon_lynix_pose.json")
    k = np.asarray(t, dtype=float)
    return np.c_[_tam_giac(d["x0"], d["vx"], d["x_min"], d["x_max"], k), _tam_giac(d["y0"], d["vy"], d["y_min"], d["y_max"], k), np.zeros(len(k))]


def icon_lynix() -> np.ndarray:
    """icon Lynix đỏ (61/100/81): bay dội tường kiểu DVD theo SỐ KHUNG từ 0 (bảng thô: không tuần hoàn, không co giãn).
    Chỉ tin tới khung `k_max` đã đo; sau đó NaN (không ngoại suy). Không xoay (góc 0)."""
    d = _doc_json("icon_lynix_pose.json")
    k = np.arange(int(d["nb"]), dtype=float)
    out = icon_lynix_tai(k)
    out[k > d["k_max"]] = np.nan
    return out


# Quỹ đạo có màn kết: hàm tư thế ngoại suy (chỉ số bảng ⇒ (n,3)) để kiểm ranh màn kết THẬT trên video (agy R1b Q1).
NGOAI_SUY: dict[str, Callable] = {"icon_lynix": icon_lynix_tai}


def elip_5s() -> np.ndarray:
    """A3/A6/A7/B3 + ho2: elip chu kỳ 150 khung; U = góc tham số, G = góc xoay logo theo pha."""
    d = _doc_json("elip_5s.json")
    ex, ey, ea, eb = d["elip"]
    U, G = np.array(d["U"]), np.array(d["G"])
    return np.c_[ex + ea * np.cos(U), ey + eb * np.sin(U), G]


def elip_5s_deu_tham_so() -> np.ndarray:
    """Nhịp ĐỀU THEO THAM SỐ elip (ca B3): u tuyến tính theo khung — khác đều theo cung (bay_deu), lệch tới ~45 px."""
    d = _doc_json("elip_5s.json")
    ex, ey, ea, eb = d["elip"]
    U, G = np.unwrap(np.array(d["U"])), np.array(d["G"])
    nb = len(U)
    Ul = U[0] + np.sign(U[-1] - U[0]) * 2 * np.pi * np.arange(nb) / nb
    return np.c_[ex + ea * np.cos(Ul), ey + eb * np.sin(Ul), G]


def elip_a4() -> np.ndarray:
    """A4 icon bay: Fourier bậc 1, chu kỳ 240 khung, không xoay."""
    d = _doc_json("elip_a4.json")
    n = np.arange(int(d["P"]))
    return np.c_[_fourier(d["cx"], n, d["P"]), _fourier(d["cy"], n, d["P"]), np.zeros(len(n))]


class HamTuThe:
    """Quỹ đạo không tuần hoàn theo một chu kỳ nguyên (Lissajous Px ≠ Py): tư thế tính trực tiếp tại khung t (không modulo).
    len() = số pha dò; t[i] trả (cx, cy, góc)."""

    def __init__(self, f: Callable, nb: int, tam: tuple[float, float]):
        self.f, self.nb, self.tam = f, nb, tam

    def __len__(self) -> int:
        return self.nb

    def __getitem__(self, t):
        return self.f(t)


def lissajous_a1() -> HamTuThe:
    """A1/A2 icon camera: x chu kỳ Px, y chu kỳ Py khác nhau ⇒ hàm trực tiếp; dò pha trên 4·Px khung, không xoay."""
    d = _doc_json("lissajous_a1.json")
    return HamTuThe(lambda t: (float(_fourier(d["cx"], t, d["Px"])), float(_fourier(d["cy"], t, d["Py"])), 0.0),
                    int(round(4 * d["Px"])), (d["cx"][0], d["cy"][0]))


def co_gian(bang: np.ndarray, s: float) -> np.ndarray:
    """Phóng bảng tư thế quanh TÂM HÌNH HỌC (giữa khung bao) hệ số s; góc giữ nguyên."""
    b = np.array(bang, float)
    c = (np.nanmin(b[:, :2], axis=0) + np.nanmax(b[:, :2], axis=0)) / 2
    b[:, :2] = c + s * (b[:, :2] - c)
    return b


def bay_deu(bang: np.ndarray) -> np.ndarray:
    """Cùng HÌNH đường bay nhưng nhịp ĐỀU theo độ dài cung (vòng kín); góc nội suy theo cùng tham số."""
    b = np.array(bang, float)
    xy = np.vstack([b[:, :2], b[:1, :2]])
    L = np.r_[0, np.cumsum(np.hypot(*np.diff(xy, axis=0).T))]
    t = np.linspace(0, L[-1], len(b), endpoint=False)
    g = np.unwrap(np.radians(np.r_[b[:, 2], b[0, 2]]))
    return np.c_[np.interp(t, L, xy[:, 0]), np.interp(t, L, xy[:, 1]), np.degrees(np.interp(t, L, g))]


@dataclass(frozen=True)
class QuyDao:
    ten: str
    ham: Callable
    cac_muc: tuple[str, ...]   # mục logo thử với quỹ đạo này
    fps_goc: float             # fps của video đã học bảng ⇒ quy đổi chỉ số khung khi video khác fps
    nhip_them: tuple = ()      # (tên nhịp, hàm bảng) bổ sung cạnh '' (gốc) và 'deu' (đều theo cung)


# Một quỹ đạo mang NHIỀU logo (cùng app dựng video): ho2 (nút play) bay đúng elip_5s.
DANH_SACH: tuple[QuyDao, ...] = (
    QuyDao("ho1", ho1, ("ho1",), 25.0),
    QuyDao("icon_xanh_la", icon_xanh_la, ("icon_xanh_la",), 30.0),
    QuyDao("icon_lynix", icon_lynix, ("icon_lynix",), 30.0),
    QuyDao("icon_p_tim", icon_p_tim, ("icon_p_tim",), 30.0),
    *(QuyDao(m, partial(_gap_khuc, tep), (m,), fps) for m, (tep, fps) in MUC_DO_TOOL.items()),
    QuyDao("elip_5s", elip_5s, ("icon_A3", "icon_A67", "icon_A67_B3", "ho2"), 30.0, (("deuu", elip_5s_deu_tham_so),)),
    QuyDao("elip_a4", elip_a4, ("icon_A4",), 30.0),
    QuyDao("lissajous_a1", lissajous_a1, ("cam_A1",), 30.0),
)


@lru_cache(maxsize=1)
def doc_logo() -> dict[str, dict]:
    """{mục: {L0, L1, a, logo}} cho mọi mục quỹ đạo dùng."""
    out = {}
    for m in sorted({m for q in DANH_SACH for m in q.cac_muc}):
        with np.load(THU_MUC / f"logo_{m}.npz") as z:
            out[m] = {"L0": z["L0"], "L1": z["L1"], "a": z["a"], "logo": str(z["logo"])}
    return out
