"""Đường ống một video: box mồi → gom vết → mỗi vết: mồi đồng thuận → mẫu → ứng viên + nối vết (xuôi/ngược) → tự học → lấp lỗ + làm
mượt → các cổng nội dung → cổng khớp mồi → bằng chứng → chỉ số nháy.

Quy tắc kết luận video (không im lặng): video chỉ `render` khi MỌI cụm box đều thành vết `render`. Có cụm không thành vết (thiếu bằng
chứng, mẫu hỏng, khớp mồi trượt, mọi khung bị chặn) ⇒ video `cho_nguoi` kèm `ly_do` + danh sách `vet_bi_bo`; worker đẩy người duyệt.
Không render, không gọi agy — box mồi do người gọi đưa vào.

API gọi lại được (vòng kiểm kết quả ở bước sau): `xu_ly_video(nguon, boxes_bo_sung, vet_cu=kq_truoc.vet)` — box bổ sung được gom + xử lý
như mọi box, vết cũ giữ nguyên; `KetQuaVideo.vet` = cũ + mới nên `render.gom_khung_render` ra HỢP mặt nạ cũ và mới.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace

import numpy as np

from . import DE_KHI_BIET as DE_KHI_BIET_GOI
from . import cong
from .ai_vong_hai import gan_moc_ai
from .bam_hai_chieu import bam_lai_doan_mat
from .box_moi import BoxMoi, chon_moi_dong_thuan, gom_vet
from .chu_phu_de import bo_moi_chu, cham_qua_chu, gan_chu, la_logo_qua_chu
from .dinh_vi import dinh_vi, ti_le_phu_de
from .kiem_hinh import CHAN_HINH, kiem_hinh_truoc_dan, san_hinh
from .lam_muot_vet import TOC_DO_NHAY, lap_va_lam_muot
from .lo_trinh import theo_lo_trinh
from .mau import dung_mau_sach, dung_mau_tay, mat_na_va_tuong_phan, tu_hoc_mau
from . import mien_tay as mt
from . import soat_de
from .nguon_khung import NguonKhung
from .nhay import do_nhay
from .qua_chu import lap_qua_chu
from .theo_vet import theo_vet
from . import trung_vet

# Công tắc đè-khi-biết-chỗ: đọc một lần ở gói (thay_logo.DE_KHI_BIET); tests ghim bằng monkeypatch trên module này.
DE_KHI_BIET = DE_KHI_BIET_GOI

SO_VONG_TU_HOC = 1
BUOC_TU_HOC = 4  # lượt tự học mẫu dò mỗi 4 khung (rẻ 4×); lượt cuối dò đủ mọi khung
# User bỏ cổng ≥3 ô + bằng chứng cụm (USER-QUYET:2411/:2421, plan sửa 4 lỗi R4a+R5a KHÉP 10/12): mọi cụm kể cả 1 box tự render; cụm
# 1 box yếu bị rào S1 (`bo_cum_yeu`). `CUM_THU_DE`: cụm agy từ chừng này box mà vết nhảy loạn ⇒ thử đè + soát (cụm nhỏ hơn không soát).
CUM_LON, CUM_THU_DE = 1, 3
NEO_KHUNG = 3  # dò quanh box mồi của logo có thể trôi: ±3 khung
TI_LE_NHAY_LOAN = 0.05  # quá 5% cặp khung dò liền nhau là bước NHẢY (> TOC_DO_NHAY px/khung) ⇒ vết nhảy loạn giữa các chỗ giống nhau, không phải một watermark
# Rào S1 cụm 1 box (không miễn tay): vết phải ĐỨNG YÊN (`vet_dung_yen`) và điểm dò trung vị của chính vết ≥ T_DET, không thì
# `bo_cum_yeu` — bỏ im (không đè, không chặn video). Logo thật bị bỏ ở đây tính SÓT ở bảng đo, soát sót là tầng B6/B7.
# Quét 85 ca 10/12 (0,6/0,7/0,8): mọi mức bỏ 100% rác 1-box đã biết trong phạm vi (c58/c64 ngoài phạm vi lọt ở mọi mức) và giữ
# c109 v0; 0,6 = mức nhỏ nhất, giữ thêm icon thật n53 v0 (p50 0,63).
T_DET = 0.6
BO_CUM_YEU, BO_TRUNG_VET = "bo_cum_yeu", "bo_trung_vet"
TRANG_THAI_BO_QUA = (BO_CUM_YEU, BO_TRUNG_VET)


@dataclass
class KetQuaVet:
    trang_thai: str  # "render" | "cho_nguoi" | "loi_mau" | "bo_cum_yeu" | "bo_trung_vet" (bỏ im: không đè, không chặn video)
    box_cum: int
    ncc_moi: float = 0.0
    track: list[dict] = field(default_factory=list)
    khung_render: list[dict] = field(default_factory=list)
    khop: dict = field(default_factory=dict)
    tu_hoc_bi_tu_choi: int = 0  # số vòng tự học mà mẫu mới lệch mẫu cũ ⇒ giữ mẫu cũ (cờ cho người duyệt)
    tuong_phan_mau: float = 0.0
    dem_chan: dict = field(default_factory=dict)
    net_la_pho_bien: bool = False  # nội dung lạ trong box ở phần lớn video ⇒ cổng nét lạ mù ⇒ cờ cho member soi kỹ
    ly_do: str = ""  # vì sao KHÔNG render (rỗng khi render)
    nhay: dict = field(default_factory=dict)  # xem nhay.do_nhay
    doan: list = field(default_factory=list)  # [(đầu, cuối)] khoảng sống
    khung_chan: list[dict] = field(default_factory=list)  # khung còn watermark nhưng bị cổng chặn
    nhan: str = ""
    thong_tin: dict = field(default_factory=dict)  # ngưỡng tương đối + số khung mỗi lượt, cho nhật ký tune

    @property
    def pct_chac(self) -> float:
        return round(100 * len(self.khung_render) / max(1, len(self.track)), 1)


@dataclass
class KetQuaVideo:
    vet: list[KetQuaVet]
    so_box: int
    so_cum: int

    @property
    def vet_bi_bo(self) -> list[dict]:
        """Vết CHẶN video (`cho_nguoi`/`loi_mau`). Vết bỏ im (`bo_cum_yeu`/`bo_trung_vet`) nằm ở `vet_bo_qua`, không ở đây."""
        return [_tom_tat(v) for v in self.vet if v.trang_thai != "render" and v.trang_thai not in TRANG_THAI_BO_QUA]

    @property
    def vet_bo_qua(self) -> list[dict]:
        """Vết máy bỏ im (cụm 1 box yếu, vết trùng vết ưu tiên cao) — chỉ để đọc nhật ký."""
        return [_tom_tat(v) for v in self.vet if v.trang_thai in TRANG_THAI_BO_QUA]

    @property
    def trang_thai(self) -> str:
        """`render` ⟺ có ≥1 vết render VÀ mọi vết còn lại đều bỏ im. Còn một vết chặn ⇒ chờ người (không để sót im lặng)."""
        ok = any(v.trang_thai == "render" for v in self.vet) and not self.vet_bi_bo
        return "render" if ok else "cho_nguoi"

    @property
    def ly_do(self) -> str:
        if self.trang_thai == "render":
            return ""
        if not self.vet:
            return "không có box mồi nào dùng được"
        bo = self.vet_bi_bo
        if not bo:  # 0 vết render, toàn vết bỏ im
            return f"0/{len(self.vet)} vết đủ điều kiện render (cụm yếu/trùng): " + _noi_ly_do(self.vet_bo_qua)
        return f"{len(bo)}/{len(self.vet)} watermark không tự thay được: " + _noi_ly_do(bo)


def _tom_tat(v: KetQuaVet) -> dict:
    return {"box_cum": v.box_cum, "nhan": v.nhan, "trang_thai": v.trang_thai, "ly_do": v.ly_do}


def _noi_ly_do(ds: list[dict]) -> str:
    return "; ".join(f"[{b['nhan'] or 'không số cụm'}, {b['box_cum']} box] {b['ly_do']}" for b in ds)[:900]


def _bo_vet(v: KetQuaVet, trang_thai: str, ly_do: str) -> KetQuaVet:
    """Bỏ im một vết: không đè (`khung_render=[]`) và không đưa khung nào vào `che` của render (`khung_chan=[]`)."""
    v.trang_thai, v.khung_render, v.khung_chan, v.ly_do = trang_thai, [], [], ly_do
    return v


def _ten_cum(cum: list[BoxMoi]) -> str:
    """Tên hiển thị trong lý do/nhật ký: số cụm agy (nếu có), không thì rỗng."""
    c = next((b.cum for b in cum if b.cum is not None), None)
    return "" if c is None else f"cụm {c}"


def _ap_cong_khung(nguon: NguonKhung, track: list[dict], mau: np.ndarray, bo_phu_de: bool = False, mien_tay: bool = False) -> bool:
    """Mọi cổng theo khung + theo video trên khung được che của `track` (sửa tại chỗ). Một lượt đọc tuần tự: phụ đề + tương phản từng
    khung, đo vành ngang + nét lạ (ghi vào khung để tune offline), rồi áp ngưỡng theo video. Trả True nếu nét lạ phổ biến (cờ)."""
    san = san_hinh(track)
    mau_u8 = np.clip(mau, 0, 255).astype(np.uint8)
    by = {e["frame"]: e for e in track if e.get("state") in cong.DA_CHAC}
    vanh: dict[int, float] = {}
    net: dict[int, float] = {}
    if by:
        cuoi = max(by)
        for i, g in enumerate(nguon.doc_tuan_tu()):
            e = by.get(i)
            if e is not None:
                if e.get("ai"):
                    e["plate_pad"] = cong.PAD_CHAT  # khung AI được đè chữ/vật: tấm nền ép sát logo cũ
                if not mien_tay and not bo_phu_de and gan_chu(g, e) and _logo_de_chu(g, e, mau_u8, san):
                    e["de_chu"], e["plate_pad"] = True, cong.PAD_CHAT  # user cho đè chữ: bỏ cổng phụ đề + vành, nét lạ không tính chữ
                if e["state"] in cong.DA_CHAC:  # chỉ ĐO (nhật ký tune + gỡ chặn theo hình); cổng nội dung đã bỏ (USER-QUYET:2420)
                    vanh[i] = e["vanh"] = round(cong.ti_le_vanh(g, e), 4)
                if e["state"] in cong.DA_CHAC or e["state"] == cong.CHAN_TUONG_PHAN:  # khung bị tương phản chặn cũng cần đo để xét gỡ
                    net[i] = e["net_la"] = round(cong.ti_le_net_la(g, e, mau, bool(e.get("de_chu"))), 4)
            if i >= cuoi:
                break
    pho_bien = False  # cổng nét lạ đã bỏ ⇒ không còn cờ "mù"
    if not mien_tay:  # miễn tay: không gỡ chặn — khung bị cổng chặn là chặn (plan khoanh-chay-lai §3.2-4)
        cong.go_chan_theo_hinh(track, net, san)
    return pho_bien


def _logo_de_chu(g: np.ndarray, e: dict, mau_u8: np.ndarray, san: float | None) -> bool:
    """Khung gần chữ phụ đề là LOGO THẬT đè chữ (được dán đè, user chốt 15/10) ⟺ đã có bằng chứng bám hai chiều (`quy_dao`) HOẶC điểm sau
    xoá chữ qua sàn hình của vết VÀ không tụt so với trước xoá (chữ phụ đề giống logo thì tụt — xem chu_phu_de)."""
    if e.get("quy_dao"):
        return True
    if san is None:
        return False
    t, x = cham_qua_chu(g, mau_u8, e)
    e["diem_xoa_chu"] = round(x, 3)
    return x >= san and la_logo_qua_chu(t, x)


def _kep_vao_khung(che: dict[int, dict], rong: int, cao: int) -> dict[int, dict]:
    """Ô làm mượt có thể tràn khỏi khung hình (logo trôi ra mép): cắt vào khung; phần còn trong khung < 4 px ⇒ bỏ khung đó."""
    out = {}
    for t, e in che.items():
        x0, y0, x1, y1 = max(0, e["x"]), max(0, e["y"]), min(rong, e["x"] + e["w"]), min(cao, e["y"] + e["h"])
        if x1 - x0 >= 4 and y1 - y0 >= 4:
            e.update(x=x0, y=y0, w=x1 - x0, h=y1 - y0)
            out[t] = e
    return out


def _track_day_du(n: int, che: dict[int, dict], uv) -> list[dict]:
    """Mỗi khung một entry: khung trong khoảng sống lấy entry của vết; khung ngoài là `hidden` (kèm điểm ứng viên tốt nhất để tune)."""
    out = []
    for i in range(n):
        e = che.get(i)
        if e is None:
            e = {"frame": i, "state": "hidden"}
        e["diem_tot"] = round(float(uv[i][0][0][2]), 3) if uv[i][0] else -1.0
        e["loc_pd"] = uv[i][1]
        out.append(e)
    return out


def _neo(cum: list[BoxMoi]) -> list[tuple[int, int, int, int, int, int]]:
    """Vị trí dò cục bộ quanh box mồi. Box có box khác (cách ≥ 10 khung) CHỒNG vị trí ⇒ watermark đứng yên ⇒ dò suốt video; không thì
    logo có thể đã trôi đi ⇒ chỉ dò ±NEO_KHUNG khung quanh khung của box (dò tĩnh cả video sẽ bắt rác tại chỗ cũ khi logo đã đi)."""
    out = []
    for b in cum:
        tinh = any(abs(o.khung - b.khung) >= 10 and _iou_box(b, o) >= 0.5 for o in cum)
        out.append((b.x, b.y, b.w, b.h, 0 if tinh else b.khung - NEO_KHUNG, 10 ** 9 if tinh else b.khung + NEO_KHUNG))
    return out


def _iou_box(a: BoxMoi, b: BoxMoi) -> float:
    iw, ih = min(a.x + a.w, b.x + b.w) - max(a.x, b.x), min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    return 0.0 if iw <= 0 or ih <= 0 else iw * ih / (a.w * a.h + b.w * b.h - iw * ih)


LY_DO_KHONG_DO_DUOC = "không dò được khung nào giống mẫu"


def _bang_chung(det: dict[int, dict]) -> str:
    """Rỗng nếu vết có khung dò được và không nhảy loạn, không thì lý do. Cổng số khung ngoài mồi + tách nền đã bỏ (USER-QUYET:2421):
    sàn còn lại là `det` không rỗng. Nhảy loạn là lý do MỀM — người gọi (`xu_ly_vet`) chia nhánh theo cỡ cụm."""
    if not det:
        return LY_DO_KHONG_DO_DUOC
    ds = sorted(det)
    nhay = sum(1 for a, b in zip(ds, ds[1:]) if np.hypot(det[b]["x"] - det[a]["x"], det[b]["y"] - det[a]["y"]) > TOC_DO_NHAY * (b - a))
    if nhay / len(ds) > TI_LE_NHAY_LOAN:
        return f"{LY_DO_NHAY_LOAN} ({nhay} bước nhảy xa trong {len(ds)} khung dò được) giữa các chỗ giống mẫu: không phải một watermark"
    return ""


LY_DO_NHAY_LOAN = "vết nhảy loạn"


def xu_ly_vet(nguon: NguonKhung, cum: list[BoxMoi], neo_ai: list[BoxMoi] = (), moi_box: list[BoxMoi] | None = None,
              mien_tay: bool = False, thu_de: bool = False, cl_goc: list[BoxMoi] | None = None) -> KetQuaVet:
    """`mien_tay=True` (chỉ pha làm-lại, cụm toàn box khoanh tay): mẫu `dung_mau_tay` (không trung bình 2 crop), cổng phụ đề luôn
    bật (bỏ `mau_giong_phu_de`), không bám lại `bam_lai_doan_mat`, không đường gỡ chặn nào, bằng chứng tính trên khung `detected`
    SAU mọi cổng, và vết phải phủ MỌI chỗ khoanh (`mien_tay.vet_phu_moi_box`, trên hộp khoanh GỐC `cl_goc` khi cụm đã co hộp).
    Xem plan khoanh-chay-lai §3.2.

    Nhảy loạn (không miễn tay, R5a): cụm ≥ CUM_THU_DE box ⇒ thử đè — đi hết các cổng rồi `soat_de` soát → đè lại ≤ 2 lượt, trượt ⇒
    `cho_nguoi` + gợi ý học logo; cụm 2 box ⇒ đi tiếp đường thường; cụm 1 box ⇒ `bo_cum_yeu` ngay (không soát). Miễn tay nhảy loạn ⇒
    thử đè. `thu_de=True` ép soát (cụm miễn tay khớp chéo yếu sau co hộp).

    Cổng nội dung (phụ đề, tương phản, vành, nét lạ, bỏ mồi chữ, lọc ứng viên phụ đề) đã BỎ — USER-QUYET:2420 "dán lên người hoặc phụ
    đề không quan trọng, logo thì chắc chắn phải đè". Cỡ ô KHOÁ theo vết (trung vị w,h, giữ tâm từng khung)."""
    nhan = _ten_cum(cum)
    moi, ncc = chon_moi_dong_thuan(nguon, cum)
    mau = dung_mau_tay(nguon, cum) if mien_tay else dung_mau_sach(nguon, moi, cum)
    if mau is None:
        return KetQuaVet("loi_mau", len(cum), ncc, ly_do="không dựng được mẫu từ box mồi (box ngoài khung hình / khung không đọc được)",
                         nhan=nhan)
    neo = _neo(cum)
    khung_moi = {b.khung for b in cum}
    tu_choi = 0
    bo_pd = True  # cổng/lọc phụ đề đã bỏ (USER-QUYET:2420)
    for _ in range(SO_VONG_TU_HOC):
        uv = dinh_vi(nguon, mau, neo, BUOC_TU_HOC, not bo_pd)
        det, _ = theo_vet([u for u, _ in uv], mau.shape[::-1], {f // BUOC_TU_HOC for f in khung_moi})
        if det:  # học từ nửa khung dò CHẮC hơn (điểm ≥ trung vị) kẻo ứng viên lẻ làm mẫu trôi sang nội dung
            med = float(np.median([e["score"] for e in det.values()]))
            mau, nhan_ok = tu_hoc_mau(nguon, [dict(e, frame=t * BUOC_TU_HOC) for t, e in det.items() if e["score"] >= med], mau)
            tu_choi += 0 if nhan_ok else 1
    uv = dinh_vi(nguon, mau, neo, 1, not bo_pd,
                 [(b.x, b.y, b.w, b.h, b.khung - NEO_KHUNG, b.khung + NEO_KHUNG) for b in neo_ai])
    n = len(uv)
    hop_moi: dict[int, list[tuple]] = {}
    for b in cum:
        hop_moi.setdefault(b.khung, []).append((b.x, b.y, b.w, b.h))
    det, tt = theo_vet([u for u, _ in uv], mau.shape[::-1], khung_moi, hop_moi)  # chỉ lần cuối có cổng danh tính
    if not mien_tay:  # cắt sớm: bằng chứng chỉ chấm trên `det` ⇒ rớt thì bỏ 4 lượt đọc video sau (ap_moi_cong…), cùng quyết định
        ly_do_som = _bang_chung(det)
        if ly_do_som.startswith(LY_DO_NHAY_LOAN) and len(cum) >= CUM_THU_DE:
            ly_do_som, thu_de = "", True
        elif ly_do_som.startswith(LY_DO_NHAY_LOAN) and len(cum) == 2:  # không chặn cứng, không ép soát (R5a)
            ly_do_som = ""
        if ly_do_som:
            v = _vet_cat_som(nguon, det, uv, mau, cum, round(ncc, 3), tu_choi, nhan, dict(tt, cat_som=True), ly_do_som)
            return _bo_vet(v, BO_CUM_YEU, ly_do_som) if len(cum) == 1 else v
    det_sach, moi_chu = (det, 0) if bo_pd else bo_moi_chu(nguon, det, mau)  # vết khoá nhầm chữ phụ đề ⇒ thành lỗ
    ai = {}
    if neo_ai:  # lộ trình chỉ chạy ở lượt có AI: không mốc AI thì mồi đứng yên dày đặc (test_2 k371–k403) chiếm đa số cửa sổ khớp
        det_sach, ai = gan_moc_ai(nguon, det_sach, uv, mau, neo_ai)
        det_sach, ai["lo_trinh"] = theo_lo_trinh(nguon, det_sach, mau, list(neo_ai), len(uv))
    det_bam, bam = (det_sach, {}) if mien_tay else bam_lai_doan_mat(nguon, det_sach, mau)  # `det` gốc giữ cho _bang_chung: khung bám lại không làm vết "có thật" hơn
    bam["moi_chu"] = moi_chu
    che, doan = lap_va_lam_muot(det_bam, n)
    che = _kep_vao_khung(_khoa_co(che), nguon.rong, nguon.cao)
    track = _track_day_du(n, che, uv)
    hinh = kiem_hinh_truoc_dan(nguon, track, mau)
    kq = ap_moi_cong(nguon, track, mau, cum, moi_box, mien_tay)
    kq.ncc_moi, kq.tu_hoc_bi_tu_choi, kq.nhan, kq.doan, kq.thong_tin = round(ncc, 3), tu_choi, nhan, doan, dict(tt, kiem_hinh=hinh, bam_hai_chieu=bam, ai_vong_hai=ai)
    ly_do = ""  # nhánh không mien_tay đã chấm `_bang_chung(det)` và cắt sớm ngay sau theo_vet
    if mien_tay:  # bằng chứng trên khung bộ dò bắt thật VÀ còn sống sau kiem_hinh + 4 cổng nội dung (không tính khung bị chặn/lấp)
        det_sau = {e["frame"]: e for e in track if e.get("state") == "detected" and not e.get("quy_dao") and e.get("score") is not None}
        ly_do = _bang_chung(det_sau)
        if ly_do.startswith(LY_DO_NHAY_LOAN):
            ly_do, thu_de = "", True
    if thu_de and not ly_do:
        ly_do = _thu_de(nguon, kq, track, mau, cum, tt["nen95"], mien_tay)
    if mien_tay and not ly_do and kq.trang_thai == "render" and not mt.vet_phu_moi_box(track, cl_goc or cum):
        ly_do = mt.LY_DO_KHONG_PHU
    if ly_do:
        kq.trang_thai, kq.khung_render, kq.ly_do = "cho_nguoi", [], ly_do
    kq.nhay = do_nhay(doan, {e["frame"] for e in kq.khung_render})
    return kq


def _khoa_co(che: dict[int, dict]) -> dict[int, dict]:
    """B4: mọi khung của vết cùng một cỡ ô (trung vị w,h), giữ tâm từng khung — logo mới không phập phồng theo ô dò."""
    if che:
        w = int(round(float(np.median([e["w"] for e in che.values()]))))
        h = int(round(float(np.median([e["h"] for e in che.values()]))))
        for e in che.values():
            cx, cy = e["x"] + e["w"] / 2, e["y"] + e["h"] / 2
            e["x"], e["y"], e["w"], e["h"] = int(round(cx - w / 2)), int(round(cy - h / 2)), w, h
    return che


def _thu_de(nguon: NguonKhung, kq: KetQuaVet, track: list[dict], mau: np.ndarray, cum: list[BoxMoi], nen95: float,
            mien_tay: bool) -> str:
    """Soát → đè lại trên `track`, rồi tính lại khung render/chặn + cổng khớp (sửa `kq`). Trả lý do trượt (rỗng nếu đạt)."""
    tt_soat = soat_de.soat_va_de_lai(nguon, track, mau, nen95)
    kq.khop = cong.cong_khop(track, cum)
    if DE_KHI_BIET and not mien_tay and kq.khop["qua_cong"]:  # ô vừa dời bị cổng nội dung chặn ⇒ cùng luật đè-khi-biết như ô cũ
        tt_soat["de_khi_biet"] = cong.de_khi_biet_cho(track)  # (chỉ GỠ chặn, không chặn lại ⇒ không vướng R2b B3)
        cong.chuan_pad_vet(track)
    kq.khung_render = cong.khung_duoc_render(track, kq.khop["qua_cong"])
    kq.khung_chan = cong.khung_con_watermark_khong_thay(track)
    ly_do = soat_de.ket_luan(tt_soat, kq.khung_render, kq.khop["qua_cong"], getattr(nguon, "fps", None) or 30.0)
    kq.thong_tin["soat"] = tt_soat
    kq.trang_thai, kq.ly_do = ("cho_nguoi", ly_do) if ly_do else ("render", "")
    return ly_do


def _vet_cat_som(nguon: NguonKhung, det: dict[int, dict], uv, mau: np.ndarray, cum: list[BoxMoi], ncc: float, tu_choi: int,
                 nhan: str, thong_tin: dict, ly_do: str) -> KetQuaVet:
    """Vết rớt bằng chứng ngay sau `theo_vet`: dựng track tối thiểu THUẦN RAM (0 lượt đọc video) — giữ quỹ đạo thô, `so_khung`, điểm
    khớp, khung lọc phụ đề cho nhật ký/track.json.gz; `khop={}` ⇒ tl_vet.khop NULL phân biệt với vết đã qua cổng. Vết `cho_nguoi`
    ⇒ cả video `cho_nguoi`, web khoanh/soi không đọc track của nó (agy R1b 05/12)."""
    che, doan = lap_va_lam_muot(det, len(uv))
    track = _track_day_du(len(uv), _kep_vao_khung(che, nguon.rong, nguon.cao), uv)
    _, tcon = mat_na_va_tuong_phan(mau)
    return KetQuaVet("cho_nguoi", len(cum), ncc, track=track, tu_hoc_bi_tu_choi=tu_choi, tuong_phan_mau=round(tcon, 1),
                     ly_do=ly_do, nhay=do_nhay(doan, set()), doan=doan, nhan=nhan, thong_tin=thong_tin)


def mau_giong_phu_de(mau: np.ndarray) -> bool:
    """Mẫu watermark chính nó đã là chữ trắng viền đen: bộ lọc/cổng phụ đề không phân định được ⇒ phải tắt, kẻo giết cả vết."""
    m = np.clip(mau, 0, 255).astype(np.uint8)
    return ti_le_phu_de(m, 0, 0, m.shape[1], m.shape[0], 0) > cong.PHU_DE_TI_LE


def ap_moi_cong(nguon: NguonKhung, track: list[dict], mau: np.ndarray, cum: list[BoxMoi], moi_box: list[BoxMoi] | None = None,
                mien_tay: bool = False) -> KetQuaVet:
    """Mọi cổng trên track cuối của một vết, theo đúng thứ tự; trả kết quả vết (sửa `track` tại chỗ). `mien_tay=True`: cổng phụ đề
    luôn bật, tắt `lap_qua_chu`, `go_chan_le`, `de_khi_biet_cho` (cùng `go_chan_theo_hinh`, `_logo_de_chu` trong `_ap_cong_khung`)."""
    _, tcon = mat_na_va_tuong_phan(mau)
    net_pho_bien = _ap_cong_khung(nguon, track, mau, True, mien_tay)
    qua_chu = 0 if mien_tay else lap_qua_chu(nguon, track, cum, moi_box)
    if not mien_tay:
        cong.go_chan_le(track)
    de_khi_biet_bat = DE_KHI_BIET and not mien_tay
    if not de_khi_biet_bat:
        cong.chuan_pad_vet(track)
    khop = cong.cong_khop(track, cum)
    de_khi_biet = 0
    if de_khi_biet_bat:
        if khop["qua_cong"]:  # sau cổng khớp: không đổi vết nào được render, chỉ thêm khung được đè trong vết đã render
            de_khi_biet = cong.de_khi_biet_cho(track)
        cong.chuan_pad_vet(track)  # pad cố định theo vết tính cả khung vừa đè lại (cong_khop không đọc/ghi plate_pad)
    render = cong.khung_duoc_render(track, khop["qua_cong"])
    dem = {s: sum(1 for e in track if e.get("state") == s)
           for s in (cong.CHAN_PHU_DE, cong.CHAN_TUONG_PHAN, cong.CHAN_VANH, cong.CHAN_NET, CHAN_HINH)}
    dem["go_chan_le"] = sum(1 for e in track if "chan_cu" in e and not e.get("go_hinh") and not e.get("qua_chu")
                            and not e.get("de_khi_biet"))
    dem["go_theo_hinh"] = sum(1 for e in track if e.get("go_hinh"))
    dem["de_chu"] = sum(1 for e in track if e.get("de_chu") and e.get("state") in cong.DA_CHAC and not e.get("qua_chu"))
    dem["qua_chu"] = qua_chu
    dem["de_khi_biet"] = de_khi_biet
    ly_do = ""
    if not render:
        ly_do = ("vết không khớp box mồi (mẫu có thể học nhầm nội dung)" if not khop["qua_cong"]
                 else "mọi khung đều bị cổng nội dung chặn (phụ đề/nét lạ chồng lên watermark)")
    return KetQuaVet("render" if render else "cho_nguoi", len(cum), track=track, khung_render=render, khop=khop,
                     tuong_phan_mau=round(tcon, 1), dem_chan=dem, net_la_pho_bien=net_pho_bien, ly_do=ly_do,
                     khung_chan=cong.khung_con_watermark_khong_thay(track))


def _box_duoc_phu(v: KetQuaVet, b: BoxMoi) -> bool:
    """Vết có ô trùng box mồi (tâm lệch ≤ 0,5 cạnh dài box) ở khung box ±1? Tính cả khung bị cổng nội dung chặn: watermark vẫn ĐÃ được
    nhận ra ở đó (chỉ không thay vì phụ đề đè lên) — không phải box mồi sai."""
    by = {e["frame"]: e for e in v.track if "x" in e}
    return any(f in by and abs(by[f]["x"] + by[f]["w"] / 2 - (b.x + b.w / 2)) <= 0.5 * max(b.w, b.h)
               and abs(by[f]["y"] + by[f]["h"] / 2 - (b.y + b.h / 2)) <= 0.5 * max(b.w, b.h) for f in (b.khung - 1, b.khung, b.khung + 1))


def _vet_da_giai_thich(vet: list[KetQuaVet], cum: list[BoxMoi]) -> KetQuaVet | None:
    """Vết đã render mà phủ ĐỦ mọi box của cụm ⇒ cụm chỉ là bản nhắc lại cùng một watermark (agy gán số cụm/cỡ khác nhau ở các
    khung khác nhau): không dò lại, không đếm là vết riêng."""
    for v in vet:
        if v.trang_thai == "render" and v.track and all(_box_duoc_phu(v, b) for b in cum):
            return v
    return None


# User chốt 08/12 ("che gì cũng được, quan trọng là che được"; job 21 v159 chữ "app:Rythmix" đứng yên ở đáy, agy chỉ khoanh 1 khung ⇒
# bị bỏ): hạt giống 1–2 box vẫn TỰ render khi vết ĐỨNG YÊN và sống dài — dạng watermark chữ/icon tĩnh. Rủi ro gốc của luật hạt giống
# nhỏ (v24 L2 chân người, v05 L2 phụ đề) là vết BÁM THEO nội dung di chuyển ⇒ vết di chuyển vẫn `cho_nguoi`.
# v159: vết Rythmix sống 121/831 khung (4 s đầu), lệch p95 0 px ⇒ ngưỡng theo SỐ KHUNG tuyệt đối, không theo tỉ lệ video.
DUNG_YEN_PX, DUNG_YEN_KHUNG_MIN = 2.0, 60


def vet_dung_yen(v: KetQuaVet) -> bool:
    """Tâm các khung render lệch trung vị ≤ DUNG_YEN_PX (p95) và có ≥ DUNG_YEN_KHUNG_MIN khung render có toạ độ."""
    k = [e for e in v.khung_render if "x" in e]
    if len(k) < DUNG_YEN_KHUNG_MIN:
        return False
    tam = np.array([(e["x"] + e["w"] / 2, e["y"] + e["h"] / 2) for e in k], dtype=float)
    lech = np.hypot(*(tam - np.median(tam, axis=0)).T)
    return float(np.percentile(lech, 95)) <= DUNG_YEN_PX


LY_DO_CUM_YEU = "cụm 1 box: vết không đứng yên / điểm dò thấp / không khớp box mồi — máy bỏ qua, không đè"


def p50_det(v: KetQuaVet) -> float:
    """Điểm dò trung vị trên các khung `detected` CỦA CHÍNH VẾT (không phải cả video); 0 khi không có."""
    d = [e["score"] for e in v.track if e.get("state") == "detected" and e.get("score") is not None]
    return float(np.median(d)) if d else 0.0


def _ra_cum_yeu(v: KetQuaVet) -> bool:
    """Rào S1+S2 cho vết từ cụm 1 box (không miễn tay): render mà (không đứng yên HOẶC p50_det < T_DET), hoặc trượt cổng khớp box mồi."""
    if v.trang_thai == "render":
        return not vet_dung_yen(v) or p50_det(v) < T_DET
    return v.trang_thai == "cho_nguoi" and bool(v.khop) and not v.khop.get("qua_cong")


def _xu_ly_cac_cum(nguon: NguonKhung, cum: list[list[BoxMoi]], vet: list[KetQuaVet],
                   neo_ai: list[BoxMoi] = (), moi_box: list[BoxMoi] | None = None, mien_tay: bool = False) -> list[BoxMoi]:
    """Xử lý từng cụm, thêm vào `vet`. Trả các box của cụm render mà vết KHÔNG phủ (số cụm agy gán nhầm, hoặc box giả lẫn vào).

    Mọi cụm (kể cả 1 box, kể cả vòng hai) tự render (USER-QUYET:2411/:2421 bỏ cổng ≥3 ô). Cụm 1 box qua rào S1 (`_ra_cum_yeu`):
    trượt ⇒ `bo_cum_yeu` (bỏ im, không chặn video). Cụm ≥2 box trượt ⇒ vẫn `cho_nguoi`."""
    chua: list[BoxMoi] = []
    for cl in cum:
        if mien_tay:  # MỌI cụm chịu luật chặt, bất kể len(cl); không gộp theo vết khác (mỗi logo_so độc lập)
            vet.append(_xu_ly_cum_mien_tay(nguon, cl, moi_box))
            continue
        trung = _vet_da_giai_thich(vet, cl)
        if trung is not None:
            trung.box_cum += len(cl)
            trung.thong_tin["cum_gop"] = trung.thong_tin.get("cum_gop", 0) + 1
            continue
        so_cum = {b.cum for b in cl}
        ai = [b for b in neo_ai if b.cum in so_cum]
        v = xu_ly_vet(nguon, cl, ai, moi_box) if ai else xu_ly_vet(nguon, cl, moi_box=moi_box)
        if len(cl) == 1 and v.trang_thai not in TRANG_THAI_BO_QUA and _ra_cum_yeu(v):
            _bo_vet(v, BO_CUM_YEU, LY_DO_CUM_YEU)
        vet.append(v)
        if v.trang_thai == "render":
            chua += [b for b in cl if not _box_duoc_phu(v, b)]
    return chua


LY_DO_TRUNG_VET = "vết đè chồng vết ưu tiên cao hơn (cùng logo) — máy bỏ qua, không đè lần hai"


def xu_ly_trung_vet(vet: list[KetQuaVet]) -> None:
    """S3 (xem `trung_vet`): ưu tiên = nhiều box cụm hơn, rồi `p50_det` cao hơn."""
    trung_vet.xu_ly_trung_vet(vet, lambda v: (v.box_cum, p50_det(v)), lambda v: _bo_vet(v, BO_TRUNG_VET, LY_DO_TRUNG_VET))


def _xu_ly_cum_mien_tay(nguon: NguonKhung, cl: list[BoxMoi], moi_box: list[BoxMoi] | None) -> KetQuaVet:
    """Một cụm ở pha làm-lại: không đủ ≥2 khung tay cách ≥1 s, hoặc chỗ khoanh không khớp chéo nhau ⇒ `cho_nguoi` ngay (không dò)."""
    nhan = _ten_cum(cl)
    if not mt.la_cum_mien_tay(cl, getattr(nguon, "fps", None)):
        return KetQuaVet("cho_nguoi", len(cl), nhan=nhan, ly_do=mt.LY_DO_THIEU_KHUNG)
    qua, diem = mt.khop_cheo_bo_mot(nguon, cl)
    dung, thu_de, tt = cl, False, {"khop_cheo": diem}
    if not qua:  # hộp tay lỏng (logo nhỏ trong hộp to) ⇒ co về ô chung rồi khớp chéo lại (plan luon-de R2a C2 + R3a B1)
        co = mt.co_hop(nguon, cl)
        qua_co, diem_co = mt.khop_cheo_bo_mot(nguon, co) if co else (False, [])
        tt.update(co_hop=[[b.x, b.y, b.w, b.h] for b in co] if co else None, khop_cheo_co=diem_co)
        if not diem_co or (not qua_co and min(diem_co) < mt.RAO_THU_DE):
            return KetQuaVet("cho_nguoi", len(cl), nhan=nhan, ly_do=mt.LY_DO_KHONG_KHOP_CHEO, thong_tin=tt)
        dung, thu_de = co, not qua_co
    v = xu_ly_vet(nguon, dung, moi_box=moi_box, mien_tay=True, thu_de=thu_de, cl_goc=cl)
    v.thong_tin.update(tt)
    return v


def xu_ly_video(nguon: NguonKhung, boxes: list[BoxMoi], vet_cu: list[KetQuaVet] | None = None,
                neo_ai: list[BoxMoi] = (), mien_tay: bool = False) -> KetQuaVideo:
    """Mỗi cụm box (số cụm agy + hình + vị trí) là một watermark riêng, kể cả cụm 1–2 box (hạt giống). `vet_cu` = vết của lượt trước khi
    gọi lại với box bổ sung (xem docstring module). Cụm không thành vết KHÔNG biến mất: nằm trong `vet` với trạng thái ≠ render.

    Vòng hai: box thuộc cụm đã thành vết nhưng vết không phủ (số cụm agy nhập nhầm hai watermark, hoặc box giả) KHÔNG được lặng lẽ
    rơi mất — gom lại BỎ số cụm (chỉ hình + vị trí) và xử lý như cụm mới (tự render, cụm 1 box qua rào S1).

    Cuối cùng `xu_ly_trung_vet` (S3) gỡ vết/khung đè chồng lên vết ưu tiên cao hơn.

    `mien_tay=True`: CHỈ pha làm-lại sau khi người khoanh (box toàn `tay`, `cum` = số logo người chọn) — xem `_xu_ly_cum_mien_tay`.
    Lõi không đọc env; mặc định False ⇒ hành vi y như trước."""
    cum = gom_vet(boxes, nguon)
    vet = list(vet_cu or [])
    box_cu = sum(v.box_cum for v in vet)
    chua = _xu_ly_cac_cum(nguon, cum, vet, neo_ai=neo_ai, moi_box=boxes, mien_tay=mien_tay)  # neo_ai: box AI vòng hai — CHỈ làm mốc dò cục bộ, không vào mẫu/khớp mồi
    if chua:
        _xu_ly_cac_cum(nguon, gom_vet([replace(b, cum=None) for b in chua], nguon), vet, moi_box=boxes)
    xu_ly_trung_vet(vet)
    return KetQuaVideo(vet, len(boxes) + box_cu, len(cum) + len(vet_cu or []))
