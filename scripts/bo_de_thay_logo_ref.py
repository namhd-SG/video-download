"""Chế độ `ref` của bộ đề thay logo: chấm AC1/AC2/AC6 (kế hoạch hướng A) trên bộ video ref có nhãn người.

ref.json (phien_ban 1):
  {"phien_ban": 1, "video": [{
     "id": "v6", "file": "goc/v6.mp4", "ho": "ho1", "tap": "dev"|"test", "da_dat_truoc": false,
     "nguon_nhan": "nhap_claude"|"user_duyet",
     "doan": [{"t0": 1.0, "t1": 4.5, "box": [x, y, w, h]}                      # box đại diện cả đoạn, HOẶC
              {"t0": 1.0, "t1": 4.5, "quy_dao": [{"t": 1.0, "box": [x,y,w,h]}, ...]}]}]}   # box theo thời gian (nội suy tuyến tính)
  t0/t1 giây; box px khung gốc; id duy nhất; doan có thể rỗng (video không logo).

Thư mục kết quả `--ket-qua D` (cùng bố cục lượt chạy của bo-de-mot-video.sh): D/<id>/kq.json, D/<id>/ra.mp4.
Tự Xong ⟺ kq.json có rc 0 và trang_thai ∉ {cho_nguoi, loi}. Thiếu/hỏng ⇒ KHÔNG Xong (ghi vào `thieu`).
Tệp xác nhận AC6 `--xac-nhan f`: {id: {"giây": true|false}} — true = KHUNG CÒN LỘ logo cũ, false = đã phủ hết.
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

TAP = ("dev", "test")
NGUON = ("nhap_claude", "user_duyet")
KHONG_XONG = ("cho_nguoi", "loi")
LE_AC6 = 0.2
CAO_O = 160


class RefLoi(Exception):
    """ref.json / kết quả sai định dạng."""


def _box(b, ctx: str) -> list[float]:
    if not (isinstance(b, list) and len(b) == 4 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in b)):
        raise RefLoi(f"{ctx}: box phải là [x,y,w,h] số")
    if b[2] <= 0 or b[3] <= 0:
        raise RefLoi(f"{ctx}: box w,h phải > 0")
    return [float(x) for x in b]


def doc_ref(p: Path) -> list[dict]:
    """Đọc + validate ref.json ⇒ danh sách video chuẩn hoá. Sai ⇒ RefLoi."""
    try:
        d = json.loads(Path(p).read_text())
    except (OSError, ValueError) as e:
        raise RefLoi(f"{p}: không đọc được ({e})") from e
    if not isinstance(d, dict) or d.get("phien_ban") != 1 or not isinstance(d.get("video"), list) or not d["video"]:
        raise RefLoi("ref.json: cần {phien_ban: 1, video: [..]} không rỗng")
    ids, out = set(), []
    for v in d["video"]:
        i = v.get("id") if isinstance(v, dict) else None
        if not isinstance(i, str) or not i or i in ids:
            raise RefLoi(f"id thiếu/trùng: {i!r}")
        ids.add(i)
        for k in ("file", "ho"):
            if not isinstance(v.get(k), str) or not v[k]:
                raise RefLoi(f"{i}: thiếu {k}")
        if v.get("tap") not in TAP:
            raise RefLoi(f"{i}: tap phải ∈ {TAP}")
        if not isinstance(v.get("da_dat_truoc"), bool):
            raise RefLoi(f"{i}: da_dat_truoc phải bool")
        if v.get("nguon_nhan") not in NGUON:
            raise RefLoi(f"{i}: nguon_nhan phải ∈ {NGUON}")
        doan = []
        for j, o in enumerate(v.get("doan") or []):
            c = f"{i}.doan[{j}]"
            t0, t1 = o.get("t0"), o.get("t1")
            if not all(isinstance(t, (int, float)) and not isinstance(t, bool) for t in (t0, t1)) or t0 < 0 or t1 < t0:
                raise RefLoi(f"{c}: cần 0 ≤ t0 ≤ t1")
            if ("box" in o) == ("quy_dao" in o):
                raise RefLoi(f"{c}: đúng MỘT trong box | quy_dao")
            if "box" in o:
                qd = [(float(t0), _box(o["box"], c))]
            else:
                if not isinstance(o["quy_dao"], list) or not o["quy_dao"]:
                    raise RefLoi(f"{c}: quy_dao rỗng")
                qd = sorted(((float(k["t"]), _box(k.get("box"), c)) for k in o["quy_dao"]), key=lambda x: x[0])
            doan.append({"t0": float(t0), "t1": float(t1), "quy_dao": qd})
        out.append({"id": i, "file": v["file"], "ho": v["ho"], "tap": v["tap"], "da_dat_truoc": v["da_dat_truoc"],
                    "nguon_nhan": v["nguon_nhan"], "doan": doan})
    return out


def box_tai(doan: dict, t: float) -> list[float]:
    """Box của đoạn tại giây t (nội suy tuyến tính giữa các mốc quỹ đạo, ngoài mốc ⇒ giữ box mốc gần nhất)."""
    qd = doan["quy_dao"]
    if t <= qd[0][0]:
        return qd[0][1]
    for (ta, a), (tb, b) in zip(qd, qd[1:]):
        if t <= tb:
            r = (t - ta) / (tb - ta) if tb > ta else 1.0
            return [p + (q - p) * r for p, q in zip(a, b)]
    return qd[-1][1]


def doan_tai(v: dict, t: float) -> dict | None:
    return next((o for o in v["doan"] if o["t0"] <= t <= o["t1"]), None)


def doc_trang_thai(ket_qua: Path, vid: str) -> str:
    """Trạng thái video trong lượt chạy; 'thieu' khi kq.json thiếu/hỏng/rc ≠ 0."""
    try:
        kq = json.loads((ket_qua / vid / "kq.json").read_text())
        if kq.get("rc") == 0 and isinstance(kq.get("kq"), dict) and isinstance(kq["kq"].get("trang_thai"), str):
            return kq["kq"]["trang_thai"]
    except (OSError, ValueError, AttributeError):
        pass
    return "thieu"


def ac1(videos: list[dict], ket_qua: Path) -> dict:
    """% video tự Xong, tách dev/test; Micro = theo video, Macro = trung bình tỉ lệ từng họ."""
    out = {}
    for tap in TAP:
        vs = [v for v in videos if v["tap"] == tap]
        tt = {v["id"]: doc_trang_thai(ket_qua, v["id"]) for v in vs}
        xong = {i for i, s in tt.items() if s != "thieu" and s not in KHONG_XONG}
        ho = {}
        for v in vs:
            ho.setdefault(v["ho"], []).append(v["id"] in xong)
        out[tap] = {"so_video": len(vs), "xong": len(xong), "micro": round(len(xong) / len(vs), 4) if vs else None,
                    "macro": round(sum(sum(x) / len(x) for x in ho.values()) / len(ho), 4) if ho else None,
                    "theo_ho": {h: f"{sum(x)}/{len(x)}" for h, x in sorted(ho.items())},
                    "trang_thai": tt, "thieu": sorted(i for i, s in tt.items() if s == "thieu")}
    return out


def _doc_khung(cap: cv2.VideoCapture, t: float, n: int, fps: float):
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, min(n - 1, round(t * fps))))
    ok, f = cap.read()
    return f if ok else None


def _mo(p: Path):
    cap = cv2.VideoCapture(str(p))
    fps, n = cap.get(cv2.CAP_PROP_FPS), int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not cap.isOpened() or fps <= 0 or n <= 0:
        cap.release()
        return None
    return cap, fps, n


def _o(img, nhan: str):
    """Ô ảnh cao CAO_O px, có nhãn chữ."""
    h, w = img.shape[:2]
    o = cv2.resize(img, (max(1, round(w * CAO_O / h)), CAO_O))
    cv2.putText(o, nhan, (3, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 3)
    cv2.putText(o, nhan, (3, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
    return o


def _luoi(o_list: list, cot: int):
    hang = []
    for k in range(0, len(o_list), cot):
        r = o_list[k:k + cot]
        hang.append(np.hstack(r))
    w = max(h.shape[1] for h in hang)
    return np.vstack([np.pad(h, ((0, 0), (0, w - h.shape[1]), (0, 0))) for h in hang])


def ac2(videos: list[dict], ket_qua: Path, ra: Path) -> dict:
    """1 ảnh/video đã xuất: mỗi đoạn có logo 1 hàng 3 ô (đầu/giữa/cuối). Trả {id: đường dẫn ảnh | None}."""
    (ra / "ac2").mkdir(parents=True, exist_ok=True)
    out = {}
    for v in videos:
        m = _mo(ket_qua / v["id"] / "ra.mp4") if v["doan"] else None
        if m is None:
            out[v["id"]] = None
            continue
        cap, fps, n = m
        hang = []
        for k, o in enumerate(v["doan"]):
            o3 = []
            for ten, t in (("dau", o["t0"]), ("giua", (o["t0"] + o["t1"]) / 2), ("cuoi", o["t1"])):
                f = _doc_khung(cap, t, n, fps)
                o3.append(_o(f if f is not None else np.zeros((CAO_O, CAO_O, 3), np.uint8), f"d{k} {ten} {t:.1f}s"))
            hang.append(np.hstack(o3))
        cap.release()
        w = max(h.shape[1] for h in hang)
        img = np.vstack([np.pad(h, ((0, 0), (0, w - h.shape[1]), (0, 0))) for h in hang])
        p = ra / "ac2" / f"{v['id']}.jpg"
        cv2.imwrite(str(p), img)
        out[v["id"]] = str(p)
    return out


def ac6_quet(videos: list[dict], ket_qua: Path, ra: Path) -> dict:
    """Lưới 1 fps trên video đã xuất: mỗi giây nằm trong đoạn nhãn ⇒ crop box nhãn +20% lề. Ghi ảnh crop + lưới/video.
    Trả {id: {giây(str): {"anh": đường dẫn, "box": [x,y,w,h]}}}."""
    out = {}
    for v in videos:
        if not v["doan"]:
            continue
        m = _mo(ket_qua / v["id"] / "ra.mp4")
        if m is None:
            continue
        cap, fps, n = m
        thu = ra / "ac6" / v["id"]
        thu.mkdir(parents=True, exist_ok=True)
        o_list, kq = [], {}
        for s in range(int((n - 1) / fps) + 1):
            o = doan_tai(v, float(s))
            f = _doc_khung(cap, float(s), n, fps) if o else None
            if f is None:
                continue
            x, y, w, h = box_tai(o, float(s))
            H, W = f.shape[:2]
            x0, y0 = max(0, int(x - w * LE_AC6)), max(0, int(y - h * LE_AC6))
            x1, y1 = min(W, int(x + w * (1 + LE_AC6)) + 1), min(H, int(y + h * (1 + LE_AC6)) + 1)
            if x1 <= x0 or y1 <= y0:
                continue
            crop = f[y0:y1, x0:x1]
            p = thu / f"{s}.png"
            cv2.imwrite(str(p), crop)
            kq[str(s)] = {"anh": str(p), "box": [x, y, w, h]}
            o_list.append(_o(crop, f"{s}s"))
        cap.release()
        if o_list:
            cv2.imwrite(str(thu / "luoi.jpg"), _luoi(o_list, 6))
            out[v["id"]] = kq
    return out


def ac6_phu(videos: list[dict], quet: dict, xac_nhan: dict) -> dict:
    """% khung có logo cũ được phủ, tách dev/test. Chỉ tính khung đã có xác nhận; khung chưa xác nhận ⇒ `chua_xac_nhan`
    (coverage chỉ đáng tin khi = 0). true = còn lộ."""
    out = {}
    for tap in TAP:
        tong = lo = chua = 0
        ds_lo = []
        for v in videos:
            if v["tap"] != tap:
                continue
            xn = xac_nhan.get(v["id"], {})
            for s in quet.get(v["id"], {}):
                if not isinstance(xn.get(s), bool):
                    chua += 1
                    continue
                tong += 1
                if xn[s]:
                    lo += 1
                    ds_lo.append(f"{v['id']}@{s}s")
        out[tap] = {"khung_da_xac_nhan": tong, "khung_con_lo": lo, "chua_xac_nhan": chua,
                    "phu": round((tong - lo) / tong, 4) if tong else None, "ds_lo": ds_lo}
    return out


def chay_ref(ref_json: Path, ket_qua: Path, ra: Path | None, xac_nhan: Path | None) -> dict:
    videos = doc_ref(ref_json)
    bc = {"ac1": ac1(videos, ket_qua)}
    if ra:
        ra.mkdir(parents=True, exist_ok=True)
        bc["ac2_anh"] = ac2(videos, ket_qua, ra)
        quet = ac6_quet(videos, ket_qua, ra)
        bc["ac6_quet"] = quet
        if xac_nhan:
            try:
                xn = json.loads(xac_nhan.read_text())
            except (OSError, ValueError) as e:
                raise RefLoi(f"{xac_nhan}: không đọc được ({e})") from e
            if not isinstance(xn, dict):
                raise RefLoi(f"{xac_nhan}: cần {{video: {{giây: bool}}}}")
            bc["ac6_phu"] = ac6_phu(videos, quet, xn)
    return bc


def bang_ref(bc: dict) -> str:
    d = ["# Bộ ref thay logo"]
    for tap in TAP:
        a = bc["ac1"][tap]
        pc = lambda x: "n/a" if x is None else f"{x:.0%}"
        d.append(f"- AC1 [{tap}]: Xong {a['xong']}/{a['so_video']} · Micro {pc(a['micro'])} · Macro {pc(a['macro'])} · thiếu {a['thieu'] or 0}")
    if "ac2_anh" in bc:
        d.append(f"- AC2: {sum(1 for p in bc['ac2_anh'].values() if p)} dải 3 mốc (ảnh trong <ra>/ac2/)")
    if "ac6_quet" in bc:
        d.append(f"- AC6: {sum(len(k) for k in bc['ac6_quet'].values())} crop chờ xác nhận (<ra>/ac6/<id>/luoi.jpg)")
    for tap, a in bc.get("ac6_phu", {}).items():
        p = "n/a" if a["phu"] is None else f"{a['phu']:.1%}"
        d.append(f"- AC6 [{tap}]: phủ {p} ({a['khung_da_xac_nhan'] - a['khung_con_lo']}/{a['khung_da_xac_nhan']}) · còn lộ {a['khung_con_lo']} "
                 f"{a['ds_lo']} · chưa xác nhận {a['chua_xac_nhan']}")
    return "\n".join(d) + "\n"
