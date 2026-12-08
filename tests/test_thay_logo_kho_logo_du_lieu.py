"""Kho logo dạng dữ liệu (quy_dao/kho_muc.py): mục đo bằng tool khai báo bằng manifest `tai_nguyen/quy_dao/muc/<mục>.json`.
1) trước–sau: mọi danh sách/thuộc tính từng khai tay (golden chụp từ code TRƯỚC khi chuyển) bằng đúng hiện tại;
2) manifest sai ⇒ LoiKhoLogo rõ ràng lúc nạp; 3) thả 3 tệp (+ manifest) vào thư mục ⇒ mục tự có mặt."""
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless")

from tiktok_music_downloader.thay_logo import quy_dao  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import kho_muc as KM  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import kiem_noi_dung as K  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import nhan as NH  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import quyet_dinh as Q  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao import thu_vien as TV  # noqa: E402
from tiktok_music_downloader.thay_logo.quy_dao.go_va_de import nap  # noqa: E402

GOLDEN = Path(__file__).parent / "fixtures" / "kho_logo_truoc_khi_chuyen_du_lieu.json"
MUC_DATA = ("icon_mat_54", "icon_khien_107", "icon_75", "icon_mat_76")


def _j(o):
    if isinstance(o, dict):
        return {str(k): _j(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_j(v) for v in o]
    if isinstance(o, (set, frozenset)):
        return sorted(_j(v) for v in o)
    return o


def _sha(b) -> str:
    return hashlib.sha256(np.nan_to_num(np.asarray(b, float), nan=-9.0).tobytes()).hexdigest()


def _chup() -> dict:
    return _j(dict(
        ALLOWLIST=quy_dao.ALLOWLIST, CAU_HINH=quy_dao.CAU_HINH, MUC_CHAN_LUON=quy_dao.MUC_CHAN_LUON, BAT_CHO_PHEP=Q.BAT_CHO_PHEP,
        MUC_RENDER=list(nap.MUC_RENDER), BANG_THO=TV.BANG_THO, BANG_DUOI_KHONG_RO=TV.BANG_DUOI_KHONG_RO, DUOI_KET_GIAY=TV.DUOI_KET_GIAY,
        MUC_DO_TOOL=TV.MUC_DO_TOOL, K_HAT_MIN=K.K_HAT_MIN, K_KENH_MIN=K.K_KENH_MIN, K_HAT_MAX=K.K_HAT_MAX, K_KENH_MAX=K.K_KENH_MAX,
        RHO_DU_MAX=K.RHO_DU_MAX, TI_CR_Y_MIN=K.TI_CR_Y_MIN, CAN_RANH_KET=K.CAN_RANH_KET, SO_KHUNG_MUC=K.SO_KHUNG_MUC, NGOAI_SUY=sorted(TV.NGOAI_SUY),
        DANH_SACH=[[q.ten, list(q.cac_muc), q.fps_goc, [n for n, _ in q.nhip_them]] for q in TV.DANH_SACH],
        BANG_SHA={q.ten: (None if hasattr(q.ham(), "nb") else _sha(q.ham())) for q in TV.DANH_SACH},
        BIEN_THE=[[x[0], x[1], x[2], x[3], _sha([x[4][i] for i in range(len(x[4]))]), x[5], list(x[6]), x[7]] for x in NH.bien_the()],
    ))


GOLD = json.loads(GOLDEN.read_text(encoding="utf-8"))
SAU = _chup()


@pytest.mark.parametrize("khoa", sorted(GOLD))
def test_truoc_sau_bang_nhau(khoa):
    """Danh sách mục/biến thể (cùng thứ tự), thuộc tính, ngưỡng, băm bảng tư thế: y hệt trước khi chuyển sang dữ liệu."""
    assert SAU[khoa] == GOLD[khoa]


def test_kho_mac_dinh_dung_4_muc_theo_thu_tu():
    assert [m.ten for m in KM.kho()] == list(MUC_DATA)
    assert not (KM.MUC_KHAI_BANG_CODE & {m.ten for m in KM.kho()})


# ---- manifest sai ⇒ lỗi rõ ràng lúc nạp ----

def _kho_tam(tmp_path: Path, muc="icon_mat_54") -> Path:
    """Bản sao 1 mục (3 tệp + manifest [+ bd]) trong thư mục tài nguyên tạm."""
    (tmp_path / "muc").mkdir()
    (tmp_path / "render").mkdir()
    for ten in (f"{muc}_pose.json", f"logo_{muc}.npz"):
        shutil.copy(KM.THU_MUC / ten, tmp_path / ten)
    shutil.copy(KM.THU_MUC / "muc" / f"{muc}.json", tmp_path / "muc" / f"{muc}.json")
    if (KM.THU_MUC / "render" / f"bd_{muc}.npz").exists():
        shutil.copy(KM.THU_MUC / "render" / f"bd_{muc}.npz", tmp_path / "render" / f"bd_{muc}.npz")
    return tmp_path


def _sua(tmp: Path, muc: str, f):
    p = tmp / "muc" / f"{muc}.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    f(d)
    p.write_text(json.dumps(d), encoding="utf-8")


def test_kho_tam_hop_le_nap_duoc(tmp_path):
    (m,) = KM.doc_kho(_kho_tam(tmp_path))
    assert m == KM.kho()[0]  # bản sao nạp ra đúng mục gốc


@pytest.mark.parametrize("khoa", ["muc", "pose", "fps_goc", "cau_hinh"])
def test_thieu_truong_bat_buoc(tmp_path, khoa):
    t = _kho_tam(tmp_path)
    _sua(t, "icon_mat_54", lambda d: d.pop(khoa))
    with pytest.raises(KM.LoiKhoLogo, match=f"thiếu trường.*{khoa}"):
        KM.doc_kho(t)


@pytest.mark.parametrize("khoa", ["loai", "canh_moi", "duc", "goc_bu", "sm", "cho_phep_bat", "can_du_logo", "can"])
def test_thieu_truong_cau_hinh(tmp_path, khoa):
    t = _kho_tam(tmp_path)
    _sua(t, "icon_mat_54", lambda d: d["cau_hinh"].pop(khoa))
    with pytest.raises(KM.LoiKhoLogo, match=f"cau_hinh thiếu trường.*{khoa}"):
        KM.doc_kho(t)


def test_truong_la(tmp_path):
    t = _kho_tam(tmp_path)
    _sua(t, "icon_mat_54", lambda d: d.update(fpsgoc=30))
    with pytest.raises(KM.LoiKhoLogo, match="trường lạ.*fpsgoc"):
        KM.doc_kho(t)


def test_pose_khong_ton_tai(tmp_path):
    t = _kho_tam(tmp_path)
    (t / "icon_mat_54_pose.json").unlink()
    with pytest.raises(KM.LoiKhoLogo, match="pose.*không tồn tại"):
        KM.doc_kho(t)


def test_thieu_logo_npz(tmp_path):
    t = _kho_tam(tmp_path)
    (t / "logo_icon_mat_54.npz").unlink()
    with pytest.raises(KM.LoiKhoLogo, match="thiếu logo_icon_mat_54.npz"):
        KM.doc_kho(t)


def test_co_render_thieu_ban_do(tmp_path):
    t = _kho_tam(tmp_path)
    (t / "render" / "bd_icon_mat_54.npz").unlink()
    with pytest.raises(KM.LoiKhoLogo, match="thiếu render/bd_icon_mat_54.npz"):
        KM.doc_kho(t)


def test_ten_muc_khac_ten_tep(tmp_path):
    t = _kho_tam(tmp_path)
    _sua(t, "icon_mat_54", lambda d: d.update(muc="icon_khac"))
    with pytest.raises(KM.LoiKhoLogo, match="đúng tên tệp"):
        KM.doc_kho(t)


def test_trung_muc_khai_bang_code(tmp_path):
    t = _kho_tam(tmp_path)
    with pytest.raises(KM.LoiKhoLogo, match="trùng"):
        KM.doc_kho(t, frozenset({"icon_mat_54"}))


def test_json_hong(tmp_path):
    t = _kho_tam(tmp_path)
    (t / "muc" / "icon_mat_54.json").write_text("{khong phai json", encoding="utf-8")
    with pytest.raises(KM.LoiKhoLogo, match="không đọc được JSON"):
        KM.doc_kho(t)


@pytest.mark.parametrize("sua, mong", [
    (lambda d: d.update(fps_goc="30"), "fps_goc"),
    (lambda d: d.update(fps_goc=0), "fps_goc"),
    (lambda d: d.update(chan_luon="true"), "chan_luon"),
    (lambda d: d.update(thu_tu=1.5), "thu_tu"),
    (lambda d: d["cau_hinh"].update(loai="xyz"), "loai"),
    (lambda d: d["cau_hinh"].update(canh_moi=-1), "canh_moi"),
    (lambda d: d["cau_hinh"].update(can_du_logo=[]), "can_du_logo"),
    (lambda d: d["cau_hinh"].pop("k_dau_fps"), "k_dau"),
    (lambda d: d["cau_hinh"].update(k_dau={"x": 1.0}), "k_dau"),
    (lambda d: d["cau_hinh"]["can"].update(mat_na="tron"), "mat_na"),
    (lambda d: d["cau_hinh"]["can"].pop("R"), "thiếu trường.*R"),
    (lambda d: d["kiem_noi_dung"].update(k_kenh_min=[1, 2]), "k_kenh_min"),
    (lambda d: d["kiem_noi_dung"].update(k_hat_min=float("nan")), "k_hat_min"),
])
def test_gia_tri_sai(tmp_path, sua, mong):
    t = _kho_tam(tmp_path)
    _sua(t, "icon_mat_54", sua)
    with pytest.raises(KM.LoiKhoLogo, match=mong):
        KM.doc_kho(t)


def test_loai_kin_phai_phu_kin(tmp_path):
    t = _kho_tam(tmp_path, "icon_75")
    _sua(t, "icon_75", lambda d: d["cau_hinh"].pop("phu_kin"))
    with pytest.raises(KM.LoiKhoLogo, match="phu_kin"):
        KM.doc_kho(t)


def test_thu_muc_muc_khong_co_la_kho_rong(tmp_path):
    assert KM.doc_kho(tmp_path) == ()


def test_thu_tu_va_muc_moi_tu_xuat_hien(tmp_path):
    """Thả mục mới (đổi tên bản sao) vào thư mục ⇒ nạp ra, xếp sau mục có thu_tu nhỏ hơn, mang đủ thuộc tính."""
    t = _kho_tam(tmp_path, "icon_khien_107")
    for hau in ("_pose.json",):
        shutil.copy(t / f"icon_khien_107{hau}", t / f"icon_moi{hau}")
    shutil.copy(t / "logo_icon_khien_107.npz", t / "logo_icon_moi.npz")
    shutil.copy(t / "render" / "bd_icon_khien_107.npz", t / "render" / "bd_icon_moi.npz")

    def moi(d):
        d.update(muc="icon_moi", pose="icon_moi_pose.json", thu_tu=0, chan_luon=False, duoi_ket_giay=2.0)
        d["kiem_noi_dung"] = {"k_hat_min": 0.5}
    shutil.copy(t / "muc" / "icon_khien_107.json", t / "muc" / "icon_moi.json")
    _sua(t, "icon_moi", moi)
    kq = KM.doc_kho(t)
    assert [m.ten for m in kq] == ["icon_moi", "icon_khien_107"]
    assert (kq[0].chan_luon, kq[0].duoi_ket_giay, kq[0].kiem_noi_dung) == (False, 2.0, {"k_hat_min": 0.5})


def test_dong_goi_render_tu_nhan_muc_manifest():
    """scripts/dong_goi_quy_dao_render.py lấy nguồn render của mục manifest co_render (54, 107; 75/76 phủ kín không có) — không cần sửa script."""
    import importlib.util
    sp = importlib.util.spec_from_file_location("dong_goi_qd", Path(__file__).parent.parent / "scripts" / "dong_goi_quy_dao_render.py")
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    ng = mod.nguon_tu_manifest()
    assert list(ng) == [m.ten for m in KM.kho() if m.co_render] == ["icon_mat_54", "icon_khien_107"]
    assert all(m.nguon_render == ng[m.ten] for m in KM.kho() if m.co_render)
    assert not set(ng) & set(mod.NGUON)
