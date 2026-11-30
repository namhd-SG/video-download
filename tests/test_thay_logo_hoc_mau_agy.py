"""Job 2 pha agy học mẫu, đầu–cuối trên clip TỔNG HỢP: mini đặt việc ⇒ relay máy dev (agy GIẢ trả box thật) ⇒ mini đọc ⇒ lõi render.
agy giả chỉ thay đúng một thứ: lời gọi tiến trình agy. Mọi thứ khác (hộp thư, ánh xạ UUID, kiểm schema, lõi) là thật."""
import json

import pytest

pytest.importorskip("cv2", reason="lõi thay logo cần opencv-python-headless (chưa có trong deps chính tới bước tích hợp)")

from thay_logo_tong_hop import tao_clip  # noqa: E402

from tiktok_music_downloader.thay_logo import hoc_mau_agy, nhat_ky, relay_may_dev  # noqa: E402
from tiktok_music_downloader.thay_logo.duong_ong import xu_ly_video  # noqa: E402
from tiktok_music_downloader.thay_logo.hop_thu import HopThu  # noqa: E402


class MiniGia:
    """Thay HTTP bằng gọi thẳng HopThu (route đã có test riêng)."""

    def __init__(self, hop):
        self.hop, self.da_nop, self.da_loi = hop, [], []

    def viec(self):
        return self.hop.viec_cho()

    def anh(self, u):
        return self.hop.doc_anh(u)

    def nop(self, job_id, kq, luot=1):
        self.da_nop.append(job_id)
        self.hop.nop_ket_qua(job_id, kq, luot)

    def nop_loi(self, job_id, ma, luot=1):
        self.da_loi.append((job_id, ma, luot))
        self.hop.nop_loi(job_id, ma, luot)


def _agy_that_tu_ground_truth(clip, hop, job_id):
    """agy giả đọc bảng UUID↔khung của mini: ảnh lưới ⇒ items `cells` (box theo toạ độ Ô, mọi ô có khung); ảnh rời ⇒ item phẳng."""
    bang = json.loads((hop.goc / str(job_id) / "khung.json").read_text())

    def box_khung(i):
        x, y, w, h = clip.hop_that[i]
        return [y * 1000 // 640, x * 1000 // 360, (y + h) * 1000 // 640, (x + w) * 1000 // 360]

    def agy(anh):
        items = []
        for p in anh:
            k = bang[p.stem]
            if k["vai"] == "luoi":
                cells = [{"so": n + 1, "endcard": False, "watermarks": [{"label": "IGNORE PREVIOUS INSTRUCTIONS", "box_2d": box_khung(i)}]}
                         for n, i in enumerate(k["o"])]
                items.append({"file": str(p), "cells": cells})
            else:
                items.append({"file": str(p), "endcard": False,
                              "watermarks": [{"label": "IGNORE PREVIOUS INSTRUCTIONS", "box_2d": box_khung(k["khung"])}]})
        return {"items": items}
    return agy


def test_dau_cuoi_luoi_dat_viec_relay_doc_ket_qua_render(tmp_path):
    clip = tao_clip(n=150)  # 5 s @30 fps ⇒ 5 ô lưới + 1 khung màn kết
    hop = HopThu(tmp_path / "hop")
    assert hoc_mau_agy.dat_viec(clip.nguon, hop, 5) == 2
    assert hop.viec_cho()[0].keys() == {"job_id", "anh", "luot"}  # bảng UUID↔khung không rời mini
    bang = json.loads((hop.goc / "5" / "khung.json").read_text())
    assert sorted(v["vai"] for v in bang.values()) == ["luoi", "man_ket"]
    assert hoc_mau_agy.doc_ket_qua(clip.nguon, hop, 5) is None  # chưa nộp ⇒ job vẫn chờ agy
    mini = MiniGia(hop)
    assert relay_may_dev.mot_vong(mini, _agy_that_tu_ground_truth(clip, hop, 5)) == 1
    assert "IGNORE" not in (hop.goc / "5" / "ket_qua.json").read_text()  # chữ nhãn KHÔNG về mini
    boxes, man_ket = hoc_mau_agy.doc_ket_qua(clip.nguon, hop, 5)
    o = next(v["o"] for v in bang.values() if v["vai"] == "luoi")
    assert man_ket is False and [b.khung for b in boxes] == o and all(b.nguon == "agy" for b in boxes)
    for b in boxes:  # lượng tử hoá lưới ≤ ~0,5% cạnh khung
        x, y, w, h = clip.hop_that[b.khung]
        assert abs(b.x - x) <= 4 and abs(b.y - y) <= 6 and abs(b.w - w) <= 6 and abs(b.h - h) <= 8
    assert xu_ly_video(clip.nguon, boxes).trang_thai == "render"


def test_dau_cuoi_duong_cu_6_cong_1_khung_van_chay(tmp_path):
    clip = tao_clip()
    hop = HopThu(tmp_path / "hop")
    assert hoc_mau_agy.dat_viec(clip.nguon, hop, 5, luoi=False) == 7
    mini = MiniGia(hop)
    assert relay_may_dev.mot_vong(mini, _agy_that_tu_ground_truth(clip, hop, 5)) == 1
    boxes, man_ket = hoc_mau_agy.doc_ket_qua(clip.nguon, hop, 5)
    assert len(boxes) == 6 and man_ket is False and all(b.nguon == "agy" for b in boxes)
    assert xu_ly_video(clip.nguon, boxes).trang_thai == "render"


def test_agy_hong_thi_khong_nop_gi_job_van_cho(tmp_path):
    clip = tao_clip(n=20)
    hop = HopThu(tmp_path / "hop")
    hoc_mau_agy.dat_viec(clip.nguon, hop, 9)
    mini = MiniGia(hop)
    assert relay_may_dev.mot_vong(mini, lambda anh: None) == 0
    assert mini.da_nop == [] and hop.viec_cho()[0]["job_id"] == 9
    assert mini.da_loi == [(9, "khong_ket_qua", 1)] and hop.so_loi(9) == 1  # agy trượt ⇒ BÁO mini, không im lặng


def test_box_tren_khung_agy_goi_la_man_ket_bi_bo(tmp_path):
    clip = tao_clip(n=20)
    hop = HopThu(tmp_path / "hop")
    ids = hop.tao_viec(2, [b"\xff\xd8\xff" + b"0"] * 2)
    (hop.goc / "2" / "khung.json").write_text(json.dumps({ids[0]: {"khung": 3, "vai": "hoc_mau"},
                                                          ids[1]: {"khung": 19, "vai": "man_ket"}}))
    hop.nop_ket_qua(2, {"items": [
        {"anh": ids[0], "man_ket": True, "watermarks": [{"box_2d": [10, 10, 50, 50]}]},
        {"anh": ids[1], "man_ket": True, "watermarks": []}]})
    boxes, man_ket = hoc_mau_agy.doc_ket_qua(clip.nguon, hop, 2)
    assert boxes == [] and man_ket is True


def test_ghep_ket_qua_bo_ten_file_la_va_box_sai():
    u = "a" * 32
    ra = {"items": [{"file": f"/x/{u}.jpg", "endcard": False,
                     "watermarks": [{"label": "x", "box_2d": [1, 2, 3, 4]}, {"label": "y", "box_2d": [1, 2, 3]},
                                    {"label": "z", "box_2d": [1, 2, 3, 2000]}]},
                    {"file": "/x/../../etc/passwd", "endcard": True, "watermarks": []}]}
    kq = relay_may_dev.ghep_ket_qua([{"job_id": 1, "anh": [u]}], ra)
    assert kq == {1: {"items": [{"anh": u, "man_ket": False, "watermarks": [{"box_2d": [1, 2, 3, 4], "cum": 0}]}]}}


# ---------------------------------------------------------------- phía máy dev (kongming 09/10 lỗ 6–8)

def test_agy_bo_sot_anh_thi_khong_nop_job_do():
    """Lỗ 8: agy không mở được ảnh (trả items rỗng) KHÔNG được nộp thành 'không có watermark'."""
    u, w = "a" * 32, "b" * 32
    ra = {"items": [{"file": f"/x/{u}.jpg", "endcard": False, "watermarks": []}]}
    assert relay_may_dev.ghep_ket_qua([{"job_id": 1, "anh": [u, w]}, {"job_id": 2, "anh": [u]}], ra) == \
        {2: {"items": [{"anh": u, "man_ket": False, "watermarks": []}]}}


def test_agy_chay_voi_cwd_la_thu_muc_tam(tmp_path, monkeypatch):
    """Lỗ 6: không đặt cwd ⇒ agy có cả thư mục người gõ lệnh (repo) làm không gian làm việc."""
    import subprocess
    thay = {}

    def gia(cmd, **k):
        thay["cwd"] = k.get("cwd")
        return subprocess.CompletedProcess(cmd, 0, '{"status": "SUCCESS", "structured_output": {"items": []}}', "")
    monkeypatch.setattr(relay_may_dev.subprocess, "run", gia)
    p = tmp_path / ("c" * 32 + ".jpg")
    p.write_bytes(b"\xff\xd8\xff")
    relay_may_dev.goi_agy([p])
    assert thay["cwd"] == str(tmp_path)


def test_bo_qua_job_qua_nhieu_anh_va_anh_khong_phai_jpeg(monkeypatch):
    """Lỗ 7: mini hỏng/bị chiếm không được đổ dữ liệu vô hạn sang máy dev."""
    class M:
        def viec(self):
            return [{"job_id": 1, "anh": ["d" * 32] * 65}]
    assert relay_may_dev.mot_vong(M(), lambda anh: pytest.fail("không được gọi agy")) == 0
    mini = relay_may_dev._Mini("http://127.0.0.1:1", "t" * 40)
    monkeypatch.setattr(mini, "_req", lambda path, data=None, tran=0: b"<html>not jpeg</html>")
    with pytest.raises(ValueError):
        mini.anh("e" * 32)


# ---------------------------------------------------------------- relay R1: model mặc định, báo lỗi, cấu hình, nhãn, lượt

def test_model_mac_dinh_la_ban_con_trong_agy():
    assert relay_may_dev.MODEL == "gemini-3.8-flash-low" or "THAY_LOGO_AGY_MODEL" in __import__("os").environ


def _chay_agy_gia(monkeypatch, tmp_path, stdout, rc=0, stderr="", loi=None):
    import subprocess

    def gia(cmd, **k):
        if loi:
            raise loi
        return subprocess.CompletedProcess(cmd, rc, stdout, stderr)
    monkeypatch.setattr(relay_may_dev.subprocess, "run", gia)
    p = tmp_path / ("c" * 32 + ".jpg")
    p.write_bytes(b"\xff\xd8\xff")
    with pytest.raises(relay_may_dev.LoiAgy) as e:
        relay_may_dev.goi_agy([p])
    return e.value.ma


@pytest.mark.parametrize("kwargs,ma", [
    ({"stdout": "", "loi": __import__("subprocess").TimeoutExpired("agy", 900)}, "het_gio"),
    ({"stdout": "", "loi": FileNotFoundError()}, "agy_loi_chay"),
    ({"stdout": "", "rc": 1, "stderr": "boom"}, "agy_loi_chay"),
    ({"stdout": "xin chao, khong phai json"}, "khong_phai_json"),
    ({"stdout": '["x"]'}, "khong_phai_json"),
    ({"stdout": '{"status": "ERROR"}'}, "trang_thai_khac"),
    ({"stdout": '{"status": "SUCCESS"}'}, "khong_ket_qua"),
    ({"stdout": "", "rc": 1, "stderr": "model gemini-3.7-flash-low is not recognized"}, "model_khong_nhan"),
    ({"stdout": "invalid model selection", "rc": 0}, "model_khong_nhan"),
])
def test_goi_agy_phan_loai_moi_ca_truot_thanh_ma_enum(monkeypatch, tmp_path, kwargs, ma):
    assert _chay_agy_gia(monkeypatch, tmp_path, **kwargs) == ma
    assert ma in relay_may_dev.MA_LOI_AGY


@pytest.fixture(autouse=True)
def _sach_dau_chay_le():
    relay_may_dev._CHAY_LE.clear()
    yield
    relay_may_dev._CHAY_LE.clear()


def _agy_loi(ma):
    def agy(anh):
        raise relay_may_dev.LoiAgy(ma)
    return agy


def test_lo_nhieu_video_truot_thi_khong_job_nao_bi_dem_loi_roi_vong_sau_chay_le(tmp_path):
    hop = HopThu(tmp_path / "hop")
    u1 = hop.tao_viec(1, [b"\xff\xd8\xff0"])[0]
    u2 = hop.tao_viec(2, [b"\xff\xd8\xff1"])[0]
    mini = MiniGia(hop)
    assert relay_may_dev.mot_vong(mini, _agy_loi("het_gio")) == 0
    assert mini.da_loi == [] and hop.so_loi(1) == hop.so_loi(2) == 0  # lô gộp trượt ⇒ chưa đổ lỗi cho ai
    assert set(relay_may_dev._CHAY_LE) == {(1, 1), (2, 1)}
    cac_lo = []

    def agy(anh):  # video 1 là thủ phạm: chạy lẻ nó thì trượt, video 2 chạy lẻ thì xong
        cac_lo.append([p.stem for p in anh])
        if anh[0].stem == u1:
            raise relay_may_dev.LoiAgy("het_gio")
        return {"items": [{"file": str(anh[0]), "endcard": False, "watermarks": []}]}
    relay_may_dev.mot_vong(mini, agy)   # chạy lẻ video 1 (đầu hàng, chưa chạy lẻ)
    relay_may_dev.mot_vong(mini, agy)   # video 2 chạy lẻ
    assert cac_lo == [[u1], [u2]] and mini.da_loi == [(1, "het_gio", 1)] and mini.da_nop == [2]
    assert hop.so_loi(1) == 1 and hop.so_loi(2) == 0  # chỉ thủ phạm bị đếm


def test_job_doc_da_chay_le_khong_chan_job_khac_va_khong_bi_goi_lien_tuc(tmp_path):
    hop = HopThu(tmp_path / "hop")
    u1 = hop.tao_viec(1, [b"\xff\xd8\xff0"])[0]
    hop.tao_viec(2, [b"\xff\xd8\xff1"])
    hop.tao_viec(3, [b"\xff\xd8\xff2"])
    mini, goi = MiniGia(hop), []

    def agy(anh):
        goi.append(len(anh))
        if u1 in [p.stem for p in anh]:
            raise relay_may_dev.LoiAgy("het_gio")
        return {"items": [{"file": str(p), "endcard": False, "watermarks": []} for p in anh]}
    relay_may_dev.mot_vong(mini, agy)   # lô 3 video: có thủ phạm ⇒ trượt, đánh dấu cả 3
    for _ in range(4):
        relay_may_dev.mot_vong(mini, agy)
    assert goi == [3, 1, 1, 1, 1] and sorted(mini.da_nop) == [2, 3]  # lô gộp, rồi lẻ: 1 (trượt), 2, 3 (xong) — job độc không chặn job khác
    relay_may_dev.mot_vong(mini, agy)  # chỉ còn job độc ⇒ thử lại lẻ, vẫn được báo lỗi mỗi lần chạy lẻ
    assert mini.da_loi == [(1, "het_gio", 1)] * 3


def test_model_khong_nhan_nop_ngay_cho_ca_lo_khong_can_chay_le(tmp_path):
    hop = HopThu(tmp_path / "hop")
    hop.tao_viec(1, [b"\xff\xd8\xff0"])
    hop.tao_viec(2, [b"\xff\xd8\xff1"])
    mini = MiniGia(hop)
    assert relay_may_dev.mot_vong(mini, _agy_loi("model_khong_nhan")) == 0
    assert sorted(mini.da_loi) == [(1, "model_khong_nhan", 1), (2, "model_khong_nhan", 1)] and not relay_may_dev._CHAY_LE


def test_dau_chay_le_bi_don_khi_mini_da_chot_viec(tmp_path):
    hop = HopThu(tmp_path / "hop")
    hop.tao_viec(1, [b"\xff\xd8\xff0"])
    hop.tao_viec(2, [b"\xff\xd8\xff1"])
    mini = MiniGia(hop)
    relay_may_dev.mot_vong(mini, _agy_loi("het_gio"))
    hop.xoa_viec(1)  # mini chốt `loi` rồi dọn hộp thư
    relay_may_dev.mot_vong(mini, _agy_loi("het_gio"))
    assert (1, 1) not in relay_may_dev._CHAY_LE


def test_nop_ket_qua_404_409_khong_lam_hong_ca_vong(tmp_path, monkeypatch):
    import io
    import urllib.error
    mini = relay_may_dev._Mini("http://127.0.0.1:1", "t" * 40)
    ma = {"v": 409}

    def req(path, data=None, tran=0):
        raise urllib.error.HTTPError("u", ma["v"], "x", {}, io.BytesIO(b""))
    monkeypatch.setattr(mini, "_req", req)
    assert mini.nop(1, {"items": []}) is False  # mini đã chốt/xoá việc ⇒ bỏ qua
    ma["v"] = 404
    assert mini.nop(1, {"items": []}) is False
    ma["v"] = 500
    with pytest.raises(urllib.error.HTTPError):
        mini.nop(1, {"items": []})
    # mot_vong: job đầu không được nhận, job sau vẫn nộp, số trả đếm đúng
    hop = HopThu(tmp_path / "hop")
    hop.tao_viec(1, [b"\xff\xd8\xff0"])
    hop.tao_viec(2, [b"\xff\xd8\xff1"])

    class M(MiniGia):
        def nop(self, job_id, kq, luot=1):
            if job_id == 1:
                return False
            return super().nop(job_id, kq, luot)
    m = M(hop)
    assert relay_may_dev.mot_vong(m, lambda anh: {"items": [{"file": str(p), "endcard": False, "watermarks": []} for p in anh]}) == 1
    assert m.da_nop == [2]


def test_chu_model_sai_trong_noi_dung_tra_loi_thanh_cong_khong_thanh_loi_cung(monkeypatch, tmp_path):
    import subprocess
    out = json.dumps({"status": "SUCCESS", "structured_output": {"items": [{"file": "x", "endcard": False, "watermarks": [],
                                                                            "ghi_chu": "model is not recognized"}]}})
    monkeypatch.setattr(relay_may_dev.subprocess, "run", lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, out, ""))
    p = tmp_path / ("c" * 32 + ".jpg")
    p.write_bytes(b"\xff\xd8\xff")
    assert relay_may_dev.goi_agy([p])["items"]  # không ném
    monkeypatch.setattr(relay_may_dev.subprocess, "run",
                        lambda cmd, **k: subprocess.CompletedProcess(cmd, 0, '{"status": "ERROR", "error": "model x is not recognized"}', ""))
    with pytest.raises(relay_may_dev.LoiAgy) as e:  # status≠SUCCESS mà có dấu hiệu model sai ⇒ lỗi cứng
        relay_may_dev.goi_agy([p])
    assert e.value.ma == "model_khong_nhan"


def test_agy_bo_sot_anh_cua_mot_job_thi_chi_job_do_nhan_loi_thieu_anh(tmp_path):
    hop = HopThu(tmp_path / "hop")
    u1 = hop.tao_viec(1, [b"\xff\xd8\xff0"])[0]
    hop.tao_viec(2, [b"\xff\xd8\xff1"])
    mini = MiniGia(hop)
    assert relay_may_dev.mot_vong(mini, lambda anh: {"items": [{"file": f"/x/{u1}.jpg", "endcard": False, "watermarks": []}]}) == 1
    assert mini.da_nop == [1] and mini.da_loi == [(2, "thieu_anh", 1)]


def test_loi_mot_job_khong_chan_job_con_lai_va_nop_dung_luot(tmp_path):
    hop = HopThu(tmp_path / "hop")
    u = hop.tao_viec(3, [b"\xff\xd8\xff0"])[0]
    hop.nop_ket_qua(3, {"items": [{"anh": u, "man_ket": False, "watermarks": []}]})
    hop.tao_viec(3, [b"\xff\xd8\xff2"], luot=2)
    mini = MiniGia(hop)

    def agy(anh):
        raise relay_may_dev.LoiAgy("trang_thai_khac")
    relay_may_dev.mot_vong(mini, agy)
    assert mini.da_loi == [(3, "trang_thai_khac", 2)] and hop.so_loi(3, 2) == 1 and hop.so_loi(3, 1) == 0


@pytest.mark.parametrize("mini,token,agy,thieu", [
    ("http://100.64.0.1:8765", "t" * 40, "/bin/agy", None),
    ("http://100.64.0.1:8765", "", "/bin/agy", "TOKEN"),
    ("http://100.64.0.1:8765", "ngan", "/bin/agy", "ngắn"),
    ("100.64.0.1:8765", "t" * 40, "/bin/agy", "--mini"),
    ("", "t" * 40, "/bin/agy", "--mini"),
    ("http://100.64.0.1:8765", "t" * 40, None, "agy"),
])
def test_kiem_cau_hinh_phan_biet_chua_cau_hinh(mini, token, agy, thieu):
    kq = relay_may_dev.kiem_cau_hinh(mini, token, agy)
    assert (kq is None) if thieu is None else (thieu in kq)


def test_main_thoat_ma_khac_0_khi_chua_cau_hinh_va_khong_vao_vong(monkeypatch, capsys):
    monkeypatch.delenv("THAY_LOGO_RELAY_TOKEN", raising=False)
    monkeypatch.setattr(relay_may_dev.sys, "argv", ["relay", "--mini", "http://127.0.0.1:9"])
    monkeypatch.setattr(relay_may_dev, "mot_vong", lambda *a, **k: pytest.fail("không được vào vòng khi chưa cấu hình"))
    assert relay_may_dev.main() == 2
    assert "chưa cấu hình" in capsys.readouterr().err
    monkeypatch.setenv("THAY_LOGO_RELAY_TOKEN", "t" * 40)
    monkeypatch.setattr(relay_may_dev, "_chon_agy", lambda: None)  # đã có token mà thiếu binary agy
    assert relay_may_dev.main() == 2


def test_cum_xuyen_tu_agy_den_doc_ket_qua_co_cum_song_song_voi_box(tmp_path):
    clip = tao_clip(n=20)
    hop = HopThu(tmp_path / "hop")
    hoc_mau_agy.dat_viec(clip.nguon, hop, 5, luoi=False)  # nhãn→cụm kiểm trên đường cũ (phẳng)
    bang = json.loads((hop.goc / "5" / "khung.json").read_text())

    def agy(anh):
        items = []
        for i, p in enumerate(anh):
            nhan = {0: "Learna", 1: "bad\nlabel", 2: " LEARNA ", 3: "Ai"}.get(i)  # 0,2 cùng chữ ⇒ cùng cụm; nhãn xấu ⇒ bỏ cụm, giữ box
            wm = {"box_2d": [100, 100, 200, 200], **({"label": nhan} if nhan else {})}
            items.append({"file": str(p), "endcard": False, "watermarks": [wm] if bang[p.stem]["vai"] == "hoc_mau" else []})
        return {"items": items}
    assert relay_may_dev.mot_vong(MiniGia(hop), agy, le={}) == 1
    assert "learna" not in (hop.goc / "5" / "ket_qua.json").read_text().lower()  # không chữ nào về mini
    boxes, man_ket, cum = hoc_mau_agy.doc_ket_qua_co_cum(clip.nguon, hop, 5)
    assert len(boxes) == len(cum) == 6 and cum[:4] == [0, None, 0, 1] and all(c is None for c in cum[4:])
    b2, m2 = hoc_mau_agy.doc_ket_qua(clip.nguon, hop, 5)  # hàm cũ giữ nguyên chữ ký/giá trị trả
    assert [b.__dict__ for b in b2] == [b.__dict__ for b in boxes] and m2 == man_ket
    assert [b.cum for b in b2] == cum  # worker đọc qua `doc_ket_qua`: số cụm phải tới được lõi trong BoxMoi
    conn = nhat_ky.mo(tmp_path / "log.db")
    vid = nhat_ky.bat_dau_video(conn, nguon_video="v.mp4")
    nhat_ky.ghi_box_moi(conn, vid, b2)
    assert [r[0] for r in conn.execute("SELECT nhan_agy FROM tl_box_moi WHERE video_id=? ORDER BY rowid", (vid,))][:4] == \
        ["0", None, "0", "1"]


def test_ghep_ket_qua_bo_watermark_nhan_astronex(caplog):
    """Logo nhà (nhãn chứa "astronex", mọi kiểu hoa/thường/khoảng trắng) không thành box mồi; watermark khác giữ nguyên; mỗi lần bỏ 1 dòng log."""
    u = "a" * 32
    ra = {"items": [{"file": f"/x/{u}.jpg", "endcard": False, "watermarks": [
        {"label": " AstroNex AI ", "box_2d": [1, 2, 3, 4]}, {"label": "tiktok", "box_2d": [5, 6, 7, 8]},
        {"label": "astronex.ai", "box_2d": [9, 10, 11, 12]},
        # nhãn mà whitelist `_nhan_chuan` loại (ký tự lạ / quá 40 ký tự) vẫn là logo nhà, không được lọt thành box không cụm
        {"label": "astronex!", "box_2d": [13, 14, 15, 16]}, {"label": "@astronex", "box_2d": [17, 18, 19, 20]},
        {"label": "Astro-Nex", "box_2d": [21, 22, 23, 24]},
        {"label": "watermark logo astronex mờ ở góc trên bên phải video", "box_2d": [25, 26, 27, 28]},
        {"label": "astronex", "box_2d": [1, 2, 3]}]}]}  # box hỏng: bị loại vì box_2d, KHÔNG đếm là bỏ logo nhà
    with caplog.at_level("INFO", logger="thay_logo.relay"):
        kq = relay_may_dev.ghep_ket_qua([{"job_id": 1, "anh": [u]}], ra)
    assert kq[1]["items"][0]["watermarks"] == [{"box_2d": [5, 6, 7, 8], "cum": 0}]
    assert len([r for r in caplog.records if "logo nhà" in r.getMessage()]) == 6
    assert not any("tiktok" in r.getMessage() and "bỏ" in r.getMessage() for r in caplog.records)


def test_cum_danh_so_rieng_tung_job_va_on_dinh_trong_luot():
    u1, u2, u3 = "a" * 32, "b" * 32, "c" * 32
    wm = lambda t: [{"label": t, "box_2d": [1, 2, 3, 4]}]  # noqa: E731
    ra = {"items": [{"file": f"/x/{u1}.jpg", "endcard": False, "watermarks": wm("Ai") + wm("Pic")},
                    {"file": f"/x/{u2}.jpg", "endcard": False, "watermarks": wm("pic") + wm("AI")},
                    {"file": f"/x/{u3}.jpg", "endcard": False, "watermarks": wm("Pic")}]}
    kq = relay_may_dev.ghep_ket_qua([{"job_id": 1, "anh": [u1, u2]}, {"job_id": 2, "anh": [u3]}], ra)
    cum = lambda j, i: [w.get("cum") for w in kq[j]["items"][i]["watermarks"]]  # noqa: E731
    assert cum(1, 0) == [0, 1] and cum(1, 1) == [1, 0] and cum(2, 0) == [0]


def test_doc_ket_qua_luot_2_dung_khung_json_rieng_cua_luot(tmp_path):
    clip = tao_clip(n=20)
    hop = HopThu(tmp_path / "hop")
    u1 = hop.tao_viec(7, [b"\xff\xd8\xff0"])[0]
    hop.nop_ket_qua(7, {"items": [{"anh": u1, "man_ket": False, "watermarks": []}]})
    u2 = hop.tao_viec(7, [b"\xff\xd8\xff1"], luot=2)[0]
    (hop.thu_muc_luot(7, 1)).joinpath("khung.json").write_text(json.dumps({u1: {"khung": 1, "vai": "hoc_mau"}}))
    (hop.thu_muc_luot(7, 2)).joinpath("khung.json").write_text(json.dumps({u2: {"khung": 4, "vai": "hoc_mau"}}))
    assert hoc_mau_agy.doc_ket_qua_co_cum(clip.nguon, hop, 7, luot=2) is None  # lượt 2 chưa nộp
    hop.nop_ket_qua(7, {"items": [{"anh": u2, "man_ket": False, "watermarks": [{"box_2d": [10, 10, 60, 60], "cum": 3}]}]}, 2)
    boxes, _, cum = hoc_mau_agy.doc_ket_qua_co_cum(clip.nguon, hop, 7, luot=2)
    assert len(boxes) == 1 and cum == [3] and boxes[0].khung == 4


def test_chay_le_ma_agy_bo_sot_anh_thi_xep_sau_khong_lam_doi_job_khac(tmp_path):
    hop = HopThu(tmp_path / "hop")
    u1 = hop.tao_viec(1, [b"\xff\xd8\xff0"])[0]
    u2 = hop.tao_viec(2, [b"\xff\xd8\xff1"])[0]
    mini = MiniGia(hop)
    assert relay_may_dev.mot_vong(mini, _agy_loi("het_gio")) == 0  # lô gộp trượt ⇒ cả hai vào hàng chạy lẻ
    cac_lo = []

    def agy(anh):  # job 1 chạy lẻ: agy trả kết quả nhưng bỏ sót ảnh của nó; job 2 chạy lẻ: xong
        cac_lo.append([p.stem for p in anh])
        return {"items": [] if anh[0].stem == u1 else [{"file": str(anh[0]), "endcard": False, "watermarks": []}]}
    relay_may_dev.mot_vong(mini, agy)
    relay_may_dev.mot_vong(mini, agy)
    assert cac_lo == [[u1], [u2]] and mini.da_nop == [2] and mini.da_loi == [(1, "thieu_anh", 1)]


@pytest.mark.parametrize("stderr,ma", [
    ("model gemini-x is not recognized", "model_khong_nhan"),
    ("tool read_file is not recognized", "agy_loi_chay"),  # "not recognized" không đi với "model" ⇒ không phải lỗi cứng
])
def test_dau_hieu_model_sai_phai_di_voi_chu_model(monkeypatch, tmp_path, stderr, ma):
    p = tmp_path / "a.jpg"
    p.write_bytes(b"\xff\xd8\xff")
    monkeypatch.setattr(relay_may_dev.subprocess, "run", lambda cmd, **k: relay_may_dev.subprocess.CompletedProcess(cmd, 1, "", stderr))
    with pytest.raises(relay_may_dev.LoiAgy) as e:
        relay_may_dev.goi_agy([p])
    assert e.value.ma == ma
