"""KHO LOGO DẠNG DỮ LIỆU: mỗi mục quỹ đạo đo bằng tool (bảng ĐO THÔ {T, diem, nb}) khai báo bằng 1 manifest JSON, KHÔNG sửa code.

Thêm mục mới = chép vào `tai_nguyen/quy_dao/`:
  muc/<muc>.json          manifest (định dạng dưới)
  <muc>_pose.json         bảng tư thế (tên do manifest `pose` chỉ)
  logo_<muc>.npz          thư viện logo (L0, L1, a, logo) — nhận
  render/bd_<muc>.npz     bản đồ a/aC — CHỈ mục `co_render` (mục phủ kín không cần)
Module này chỉ đọc + kiểm; thu_vien/__init__/quyet_dinh/go_va_de/kiem_noi_dung lấy dữ liệu từ đây nên mục tự xuất hiện ở mọi chỗ từng liệt kê tay.
Manifest sai (thiếu trường, trường lạ, tệp không tồn tại, kiểu sai) ⇒ `LoiKhoLogo` (ValueError) NGAY lúc nạp.

Manifest (khoá bắt buộc: muc, pose, fps_goc, cau_hinh):
  muc            tên mục = tên tệp (không đuôi); không trùng mục khai bằng code
  ghi_chu        (tuỳ chọn) lý do/nguồn đo, cho người đọc (JSON không có comment)
  thu_tu         (tuỳ chọn, số nguyên, mặc định 1000) thứ tự trong danh sách quỹ đạo; bằng nhau xếp theo tên
  pose           tên tệp bảng tư thế trong tai_nguyen/quy_dao
  fps_goc        fps video đã đo bảng
  duoi_khong_ro  (mặc định true) khung ngoài miền đo = KHÔNG BIẾT đường bay ⇒ từ chối (thu_vien.BANG_DUOI_KHONG_RO)
  duoi_ket_giay  (mặc định 0) giây màn kết không logo ở cuối video (thu_vien.DUOI_KET_GIAY)
  bat_cho_phep   (mặc định true) cho phép bật render quỹ đạo (quyet_dinh.BAT_CHO_PHEP)
  chan_luon      (mặc định true) cổng nội dung không đạt ⇒ chặn luôn (quy_dao.MUC_CHAN_LUON)
  co_render      (mặc định false) có render/bd_<muc>.npz (go_va_de.nap.MUC_RENDER)
  nguon_render   (tuỳ chọn) npz nguồn tương đối kho ngoài repo, cho scripts/dong_goi_quy_dao_render.py dựng bd_<muc>.npz
  cau_hinh       đúng như một mục của quy_dao.CAU_HINH: loai(mo|kin), canh_moi, duc, goc_bu, sm, cho_phep_bat, can_du_logo, can (object|null);
                 tuỳ chọn phu_kin, k_dau ({"khung": hệ số}), k_dau_fps, ncc_thong_cao, ncc_q
  kiem_noi_dung  (tuỳ chọn) ngưỡng riêng cổng nội dung: k_hat_min, k_hat_max, k_kenh_min[3], k_kenh_max[3], rho_du_max, ti_cr_y_min
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

THU_MUC = Path(__file__).resolve().parent.parent / "tai_nguyen" / "quy_dao"
THU_MUC_MANIFEST = THU_MUC / "muc"
THU_MUC_RENDER = THU_MUC / "render"

_KHOA_BAT_BUOC = ("muc", "pose", "fps_goc", "cau_hinh")
_KHOA_TUY_CHON = ("ghi_chu", "thu_tu", "duoi_khong_ro", "duoi_ket_giay", "bat_cho_phep", "chan_luon", "co_render", "nguon_render", "kiem_noi_dung")
_CH_BAT_BUOC = ("loai", "canh_moi", "duc", "goc_bu", "sm", "cho_phep_bat", "can_du_logo", "can")
_CH_TUY_CHON = ("phu_kin", "k_dau", "k_dau_fps", "ncc_thong_cao", "ncc_q")
_KN_BA = ("k_kenh_min", "k_kenh_max")
_KN_SO = ("k_hat_min", "k_hat_max", "rho_du_max", "ti_cr_y_min")
_CAN_BAT_BUOC = ("mat_na", "R", "canh_mep", "dg", "diem_min", "dich_max")


class LoiKhoLogo(ValueError):
    """Manifest kho logo sai (thiếu/dư trường, sai kiểu, tệp đi kèm không tồn tại)."""


@dataclass(frozen=True)
class MucDuLieu:
    ten: str
    thu_tu: int
    pose: str
    fps_goc: float
    duoi_khong_ro: bool
    duoi_ket_giay: float
    bat_cho_phep: bool
    chan_luon: bool
    co_render: bool
    nguon_render: str | None
    cau_hinh: dict
    kiem_noi_dung: dict = field(default_factory=dict)


def _so(v, ten: str, nguon: str, *, duong: bool = False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or (duong and v <= 0):
        raise LoiKhoLogo(f"{nguon}: {ten}={v!r} phải là số hữu hạn{' > 0' if duong else ''}")
    return float(v)


def _bool(v, ten: str, nguon: str) -> bool:
    if not isinstance(v, bool):
        raise LoiKhoLogo(f"{nguon}: {ten}={v!r} phải là true/false")
    return v


def _kiem_khoa(d, bat_buoc, tuy_chon, nguon: str, ten_nhom: str) -> None:
    if not isinstance(d, dict):
        raise LoiKhoLogo(f"{nguon}: {ten_nhom} phải là object")
    thieu = [k for k in bat_buoc if k not in d]
    if thieu:
        raise LoiKhoLogo(f"{nguon}: {ten_nhom} thiếu trường {thieu}")
    la = sorted(set(d) - set(bat_buoc) - set(tuy_chon))
    if la:
        raise LoiKhoLogo(f"{nguon}: {ten_nhom} có trường lạ {la} (gõ sai?)")


def _cau_hinh(ch: dict, nguon: str) -> dict:
    _kiem_khoa(ch, _CH_BAT_BUOC, _CH_TUY_CHON, nguon, "cau_hinh")
    if ch["loai"] not in ("mo", "kin"):
        raise LoiKhoLogo(f"{nguon}: cau_hinh.loai={ch['loai']!r} phải là 'mo' hoặc 'kin'")
    out = dict(ch)
    for k in ("canh_moi", "duc", "goc_bu", "sm"):
        out[k] = _so(ch[k], f"cau_hinh.{k}", nguon, duong=k == "canh_moi")
    # canh_moi nguyên khi là số nguyên (CAU_HINH gốc dùng int) — float 128.0 == 128 nên so sánh vẫn bằng, nhưng giữ int cho an toàn kiểu
    out["canh_moi"] = int(out["canh_moi"]) if float(out["canh_moi"]).is_integer() else out["canh_moi"]
    out["cho_phep_bat"] = _bool(ch["cho_phep_bat"], "cau_hinh.cho_phep_bat", nguon)
    cdl = ch["can_du_logo"]
    if not isinstance(cdl, list) or not cdl or not all(isinstance(x, str) for x in cdl):
        raise LoiKhoLogo(f"{nguon}: cau_hinh.can_du_logo phải là danh sách tên logo không rỗng")
    out["can_du_logo"] = tuple(cdl)
    can = ch["can"]
    if can is not None:
        _kiem_khoa(can, _CAN_BAT_BUOC, (), nguon, "cau_hinh.can")
        if can["mat_na"] not in ("vuong", "loi"):
            raise LoiKhoLogo(f"{nguon}: cau_hinh.can.mat_na={can['mat_na']!r} phải là 'vuong' hoặc 'loi'")
    if ch["loai"] == "kin" and not ch.get("phu_kin"):
        raise LoiKhoLogo(f"{nguon}: loai='kin' phải có phu_kin=true")
    if "phu_kin" in ch:
        out["phu_kin"] = _bool(ch["phu_kin"], "cau_hinh.phu_kin", nguon)
    if "ncc_thong_cao" in ch:
        out["ncc_thong_cao"] = _bool(ch["ncc_thong_cao"], "cau_hinh.ncc_thong_cao", nguon)
    if "k_dau" in ch:
        kd = ch["k_dau"]
        if not isinstance(kd, dict) or not kd or "k_dau_fps" not in ch:
            raise LoiKhoLogo(f"{nguon}: cau_hinh.k_dau phải là object {{khung: hệ số}} không rỗng và đi kèm k_dau_fps")
        try:
            out["k_dau"] = {int(k): _so(v, f"k_dau[{k}]", nguon) for k, v in kd.items()}
        except ValueError as e:
            if isinstance(e, LoiKhoLogo):
                raise
            raise LoiKhoLogo(f"{nguon}: cau_hinh.k_dau khoá phải là số khung nguyên ({e})") from e
        out["k_dau_fps"] = _so(ch["k_dau_fps"], "cau_hinh.k_dau_fps", nguon, duong=True)
    return out


def _kiem_noi_dung(kn, nguon: str) -> dict:
    _kiem_khoa(kn, (), _KN_SO + _KN_BA, nguon, "kiem_noi_dung")
    out: dict = {}
    for k in _KN_SO:
        if k in kn:
            out[k] = _so(kn[k], f"kiem_noi_dung.{k}", nguon)
    for k in _KN_BA:
        if k in kn:
            v = kn[k]
            if not isinstance(v, list) or len(v) != 3:
                raise LoiKhoLogo(f"{nguon}: kiem_noi_dung.{k} phải là 3 số (Y, Cr, Cb)")
            out[k] = tuple(_so(x, f"kiem_noi_dung.{k}", nguon) for x in v)
    return out


def doc_manifest(duong: Path, thu_muc_tai_nguyen: Path = THU_MUC) -> MucDuLieu:
    """Đọc + kiểm 1 manifest và các tệp đi kèm (pose, logo_<muc>.npz, render/bd_<muc>.npz nếu co_render)."""
    nguon = f"manifest {duong.name}"
    try:
        d = json.loads(duong.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LoiKhoLogo(f"{nguon}: không đọc được JSON ({type(e).__name__}: {e})") from e
    _kiem_khoa(d, _KHOA_BAT_BUOC, _KHOA_TUY_CHON, nguon, "manifest")
    ten = d["muc"]
    if not isinstance(ten, str) or ten != duong.stem:
        raise LoiKhoLogo(f"{nguon}: muc={ten!r} phải đúng tên tệp {duong.stem!r}")
    pose = d["pose"]
    if not isinstance(pose, str) or "/" in pose or "\\" in pose or not (thu_muc_tai_nguyen / pose).is_file():
        raise LoiKhoLogo(f"{nguon}: tệp pose {pose!r} không tồn tại trong {thu_muc_tai_nguyen}")
    if not (thu_muc_tai_nguyen / f"logo_{ten}.npz").is_file():
        raise LoiKhoLogo(f"{nguon}: thiếu logo_{ten}.npz trong {thu_muc_tai_nguyen}")
    co_render = _bool(d.get("co_render", False), "co_render", nguon)
    if co_render and not (thu_muc_tai_nguyen / "render" / f"bd_{ten}.npz").is_file():
        raise LoiKhoLogo(f"{nguon}: co_render=true nhưng thiếu render/bd_{ten}.npz")
    thu_tu = d.get("thu_tu", 1000)
    if isinstance(thu_tu, bool) or not isinstance(thu_tu, int):
        raise LoiKhoLogo(f"{nguon}: thu_tu={thu_tu!r} phải là số nguyên")
    nr = d.get("nguon_render")
    if nr is not None and not isinstance(nr, str):
        raise LoiKhoLogo(f"{nguon}: nguon_render phải là chuỗi")
    return MucDuLieu(
        ten=ten, thu_tu=thu_tu, pose=pose, fps_goc=_so(d["fps_goc"], "fps_goc", nguon, duong=True),
        duoi_khong_ro=_bool(d.get("duoi_khong_ro", True), "duoi_khong_ro", nguon),
        duoi_ket_giay=_so(d.get("duoi_ket_giay", 0), "duoi_ket_giay", nguon),
        bat_cho_phep=_bool(d.get("bat_cho_phep", True), "bat_cho_phep", nguon),
        chan_luon=_bool(d.get("chan_luon", True), "chan_luon", nguon),
        co_render=co_render, nguon_render=nr, cau_hinh=_cau_hinh(d["cau_hinh"], nguon),
        kiem_noi_dung=_kiem_noi_dung(d.get("kiem_noi_dung", {}), nguon))


def doc_kho(thu_muc_tai_nguyen: Path = THU_MUC, cam: frozenset[str] = frozenset()) -> tuple[MucDuLieu, ...]:
    """Nạp mọi `muc/*.json`, xếp theo (thu_tu, tên). `cam` = tên mục đã khai bằng code (trùng ⇒ lỗi). Thư mục `muc` không có ⇒ kho rỗng."""
    tm = thu_muc_tai_nguyen / "muc"
    if not tm.is_dir():
        return ()
    ds = [doc_manifest(p, thu_muc_tai_nguyen) for p in sorted(tm.glob("*.json"))]
    for m in ds:
        if m.ten in cam:
            raise LoiKhoLogo(f"manifest {m.ten}.json: mục {m.ten!r} đã khai bằng code (trùng)")
    return tuple(sorted(ds, key=lambda m: (m.thu_tu, m.ten)))


# Mục đã khai bằng code trong thu_vien/__init__ (không được trùng manifest).
MUC_KHAI_BANG_CODE = frozenset({"ho1", "icon_A3", "icon_A67", "icon_A67_B3", "icon_A4", "icon_xanh_la", "icon_lynix", "icon_p_tim", "ho2", "cam_A1"})


@lru_cache(maxsize=1)
def kho() -> tuple[MucDuLieu, ...]:
    """Kho mặc định (tài nguyên đi kèm package), nạp 1 lần."""
    return doc_kho(THU_MUC, MUC_KHAI_BANG_CODE)
