"""Xử lý TRỌN một video cho worker: lõi → render (nếu có vết qua cổng) → nhật ký + track + ảnh soi trước/sau.

Video gốc không bị đụng; file ra là file mới. Mọi lỗi được ghi vào nhật ký với trạng thái `loi` rồi ném lại cho worker.
Số luồng OpenCV ghim 2 (mini chạy chung lane tải; bench P0b cũng ghim 2).
"""
from __future__ import annotations

import json
import logging
import random
import resource
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from . import cat_outro, chu_mo, nhat_ky, quy_dao, render
from .chu_mo.bat import chay_bat as chu_bat
from .quy_dao import a4
from .quy_dao.anh_thu import anh_thu
from .quy_dao.quyet_dinh import quyet_dinh_bat
from .box_moi import BoxMoi
from .duong_ong import KetQuaVideo, xu_ly_video as chay_loi
from .nguon_khung import NguonKhungVideo

log = logging.getLogger(__name__)
LUONG_OPENCV = 2
CANH_NGAN_TOI_DA = 720  # cạnh ngắn tối đa của ảnh trước/sau (px)
O_SOI = (200, 120)  # cỡ một ô ảnh soi


def _rss_dinh_mb() -> float:
    r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return round(r / (1 << 20) if sys.platform == "darwin" else r / 1024, 1)


def _o(g_bgr, e, nhan: str, mau_khung) -> np.ndarray:
    H, W = g_bgr.shape[:2]
    x0, y0 = max(0, e["x"] - e["w"] // 2), max(0, e["y"] - 2 * e["h"])
    cr = g_bgr[y0:min(H, e["y"] + 3 * e["h"]), x0:min(W, e["x"] + e["w"] + e["w"] // 2)].copy()
    cv2.rectangle(cr, (e["x"] - x0, e["y"] - y0), (e["x"] - x0 + e["w"], e["y"] - y0 + e["h"]), mau_khung, 1)
    cr = cv2.resize(cr, O_SOI)
    cv2.putText(cr, nhan, (3, 13), 0, 0.4, (0, 255, 255), 1)
    return cr


def tao_anh_soi(video_goc: str, video_ra: str | None, kq: KetQuaVideo, duong_dan: Path, hat: int = 0) -> str | None:
    """Mỗi hàng 2 ô (trước | sau). Tối đa 2 khung đã thay + 2 khung bị chặn (ghi tên cổng) + 2 khung chắc ngẫu nhiên khác."""
    rnd = random.Random(hat)
    chon: list[tuple[dict, str]] = []
    for v in kq.vet:
        da_thay = v.khung_render
        # chỉ vết khớp mồi mới có khung "bị chặn" đáng xem; vết trượt khớp mồi sinh toàn khung rác
        chan = [e for e in v.track if str(e.get("state", "")).startswith("hidden_")] if v.khop.get("qua_cong") else []
        chon += [(e, "thay") for e in rnd.sample(da_thay, min(2, len(da_thay)))]
        chon += [(e, e["state"].removeprefix("hidden_")) for e in rnd.sample(chan, min(2, len(chan)))]
    if not chon:
        return None
    chon = sorted(chon[:6], key=lambda t: t[0]["frame"])
    goc, ra = cv2.VideoCapture(video_goc), cv2.VideoCapture(video_ra) if video_ra else None
    hang = []
    for e, nhan in chon:
        goc.set(cv2.CAP_PROP_POS_FRAMES, e["frame"])
        ok, f = goc.read()
        if not ok:
            continue
        sau = f
        if ra is not None:
            ra.set(cv2.CAP_PROP_POS_FRAMES, e["frame"])
            ok2, f2 = ra.read()
            sau = f2 if ok2 else f
        mau = (0, 200, 0) if nhan == "thay" else (0, 0, 255)
        hang.append(np.hstack([_o(f, e, f"#{e['frame']} {nhan}", mau), _o(sau, e, "sau", mau)]))
    goc.release()
    if ra is not None:
        ra.release()
    if not hang:
        return None
    duong_dan.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(duong_dan), np.vstack(hang), [cv2.IMWRITE_JPEG_QUALITY, 80])
    return str(duong_dan)


def _doc_mot_khung(duong_dan: str, chi_so: int):
    cap = cv2.VideoCapture(duong_dan)
    try:
        cap.set(cv2.CAP_PROP_POS_FRAMES, chi_so)
        ok, f = cap.read()
    finally:
        cap.release()
    return f if ok else None


def _thu_nho(f: np.ndarray) -> np.ndarray:
    ngan = min(f.shape[:2])
    if ngan <= CANH_NGAN_TOI_DA:
        return f
    t = CANH_NGAN_TOI_DA / ngan
    return cv2.resize(f, (round(f.shape[1] * t), round(f.shape[0] * t)), interpolation=cv2.INTER_AREA)


def _ti_le(x: int, y: int, w: int, h: int, rong: int, cao: int) -> dict:
    """Box điểm ảnh ⇒ tỉ lệ 0–1 của khung ảnh, kẹp để x+w ≤ 1 và y+h ≤ 1."""
    x0, y0 = min(1.0, max(0.0, x / rong)), min(1.0, max(0.0, y / cao))
    return {"x": round(x0, 4), "y": round(y0, 4), "w": round(min(1.0 - x0, max(0.0, w / rong)), 4),
            "h": round(min(1.0 - y0, max(0.0, h / cao)), 4)}


def tao_cap_truoc_sau(video_goc: str, video_ra: str | None, khung_render: dict[int, list[dict]], boxes: list[BoxMoi],
                      so_khung: int, thu_muc: Path) -> dict | None:
    """Một cặp ảnh cùng thời điểm: `truoc.jpg` (gốc) + `sau.jpg` (đã thay) ở khung GIỮA đoạn có logo được thay, và box vùng logo
    (tỉ lệ 0–1). Không có khung thay (`cho_nguoi`): chỉ `truoc.jpg` ở khung của box máy thấy (không có box ⇒ khung giữa video, không box).
    Trả {duong_dan_truoc, duong_dan_sau | None, box_logo (JSON) | None}; không đọc được khung ⇒ None."""
    if khung_render and video_ra:
        ds = sorted(khung_render)
        chi_so = ds[len(ds) // 2]
        e = khung_render[chi_so][0]
        hop = (e["x"], e["y"], e["w"], e["h"])
    elif boxes:
        b = sorted(boxes, key=lambda b: b.khung)[len(boxes) // 2]
        chi_so, hop, video_ra = b.khung, (b.x, b.y, b.w, b.h), None
    else:
        chi_so, hop, video_ra = so_khung // 2, None, None
    truoc = _doc_mot_khung(video_goc, chi_so)
    if truoc is None:
        return None
    sau = _doc_mot_khung(video_ra, chi_so) if video_ra else None
    if video_ra and sau is None:
        return None  # có bản đã thay mà không đọc được đúng khung đó ⇒ không ghi nửa cặp
    thu_muc.mkdir(parents=True, exist_ok=True)
    kq = {"duong_dan_truoc": str(thu_muc / "truoc.jpg"), "duong_dan_sau": None,
          "box_logo": json.dumps(_ti_le(*hop, truoc.shape[1], truoc.shape[0])) if hop else None}
    # `cv2.imwrite` trả False (đĩa đầy, đường dẫn hỏng) chứ không ném lỗi ⇒ phải kiểm, nếu không DB ghi đường dẫn tới file không có.
    ghi = [(kq["duong_dan_truoc"], truoc)]
    if sau is not None:
        kq["duong_dan_sau"] = str(thu_muc / "sau.jpg")
        ghi.append((kq["duong_dan_sau"], sau))
    for duong, anh in ghi:
        if not cv2.imwrite(duong, _thu_nho(anh), [cv2.IMWRITE_JPEG_QUALITY, 85]):
            for d, _ in ghi:
                Path(d).unlink(missing_ok=True)  # không để lại nửa cặp
            return None
    return kq


def _con_lai_qd(giay_video: float, da_qua: float) -> float:
    """Ngân sách nhánh qd = min(0,6·trần còn, 360 s) trừ giây đã dùng."""
    return min(0.6 * max(600.0, 10.0 * giay_video), 360.0) - da_qua


BIEN_TRAN_JOB_GIAY = 90.0  # chừa cho khởi động tiến trình con + ảnh trước/sau + ảnh soi + ghi nhật ký trước khi worker giết


def _con_lai_chu(giay_video: float, da_qua: float, da_qua_job: float = 0.0) -> float:
    """Ngân sách nhánh chữ `bat` = min(0,8·trần job, 600 s) trừ giây ĐÃ DÙNG TỪ LÚC VÀO NHÁNH CHỮ (gồm bộ nhận, KHÔNG gồm v2). Đo B4 (84 s,
    M-mini dev): dò vết ~85 s + lấp/cộng dồn ~110–240 s + khoá cỡ 20 s + render 30 s ⇒ ~300–420 s sau nhận: trần 360 s của `_con_lai_qd` làm B4
    rơi v2 gần như chắc. Không trừ giây v2 (08/12, job 21 v154): từ PR #158 hạt giống 1–2 box dò cả video ⇒ v2 ~340 s ăn hết ngân sách chữ dù
    chữ chỉ cần ~290 s. Đổi lại 1 video tối đa ~v2 + 600 s (user chốt "che được là chính").
    NHƯNG không vượt trần tiến trình con của worker (`web/thay_logo_worker.py` TRAN_GIAY_MIN/HE_SO_TRAN_GIAY = max(600, 10 × giây video),
    trừ `da_qua_job` = giây từ đầu `xu_ly` và BIEN_TRAN_JOB_GIAY): video 50 s trần 600 s, v2 ~340 s + chữ 600 s ⇒ worker SIGKILL, mất cả
    bản v2 (review 08/12 #6). Hết ⇒ chữ ném QuaNganSach ⇒ rơi v2 êm."""
    tran_job = max(600.0, 10.0 * giay_video)
    return min(min(0.8 * tran_job, 600.0) - da_qua, tran_job - BIEN_TRAN_JOB_GIAY - da_qua_job)


def _qd_bong(video: str, boxes: list[BoxMoi], vet_cu, mien_tay: bool, thu_muc: Path) -> dict:
    """Nhánh quỹ đạo v7 ở chế độ `bong`: chỉ GHI NHẬT KÝ, đầu ra vẫn là v2. `khop` + lượt đầu ⇒ ảnh thử (R3), KHÔNG đổi dau_ra/qd_trang_thai."""
    cot_qd = quy_dao.danh_gia_bong(video, boxes)
    if cot_qd.get("qd_trang_thai") == "khop" and not vet_cu and not mien_tay:  # anh_thu tự mkdir(parents) khi ghi (review #5: ổn)
        cot_qd.update(_anh_thu_bong(video, cot_qd, thu_muc))
    return cot_qd


def _quyet_dinh_bat(cot_qd: dict, boxes: list[BoxMoi], *, giay_video: float, da_qua: float, vet_cu, mien_tay: bool):
    """Chế độ `bat`: kết quả NHẬN (`cot_qd` từ `danh_gia_bong`) ⇒ (QuyetDinh, best). `co_render_qd` = mục của best có cấu hình render (P2)."""
    try:
        best = json.loads(cot_qd["qd_ket_qua"]) if cot_qd.get("qd_ket_qua") else None
    except (TypeError, ValueError):
        best = None
    co_render = bool(best) and quy_dao.CAU_HINH.get(best.get("muc"), {}).get("cho_phep_bat", False)
    return quyet_dinh_bat(cot_qd.get("qd_trang_thai"), best, con_lai_giay=_con_lai_qd(giay_video, da_qua), giay_video=giay_video,
                          vet_cu=bool(vet_cu), box_tay=any(getattr(b, "nguon", "agy") == "tay" for b in boxes), mien_tay=mien_tay,
                          co_render_qd=co_render), best


def _thu_render_qd(video: str, dau_ra: str, ffmpeg: str, best: dict, cot_qd: dict, *, ngan_sach: float) -> str | None:
    """Render quỹ đạo; thành công ⇒ dau_ra + ghi `qd_giay_render`/`qd_logo_da_thay`. Lỗi/quá ngân sách ⇒ None (v2 làm tiếp) + `qd_quyet_dinh='v2'`."""
    from .quy_dao.render_quy_dao import QuaNganSach, render_quy_dao
    try:
        kq = render_quy_dao(video, dau_ra, ffmpeg, best, ngan_sach_giay=ngan_sach, luong=LUONG_OPENCV)
    except QuaNganSach as e:
        log.warning("thay logo qd: %s ⇒ v2", e)
        cot_qd.update(qd_quyet_dinh="v2", qd_ly_do="qua_ngan_sach")
        return None
    except Exception as e:  # noqa: BLE001 — render qd hỏng không được làm hỏng job: rơi v2
        # giữ `qd_trang_thai` = kết quả NHẬN (khop): R6 đếm khop từ cột này, lỗi render chỉ ghi ở `qd_ly_do`
        log.warning("thay logo qd: render lỗi %s: %s ⇒ v2", type(e).__name__, e)
        cot_qd.update(qd_quyet_dinh="v2", qd_ly_do=f"loi_render: {type(e).__name__}: {e}"[:300])
        return None
    cot_qd.update(qd_giay_render=kq["giay_render"], qd_logo_da_thay=json.dumps(
        {k: kq[k] for k in ("logo", "muc", "khung_thay", "so_khung", "giay_can_tu_the", "can_quy_dao", "kiem_sau") if k in kq}, ensure_ascii=False))
    return dau_ra


def _de_them_vet_v2(ra: str, khung: dict, ffmpeg: str, kq: KetQuaVideo | None) -> None:
    """Quỹ đạo đã tự vẽ (`ra`) nhưng lõi v2 còn vết lẻ ĐÃ render (vd job 21 v159: chữ "app:Rythmix" đứng yên, vết dừng-yên tự thay)
    mà video không `render` trọn ⇒ trước đây vết đó bị bỏ, chữ còn trong đầu ra. Đè thêm các vết v2 lên chính đầu ra quỹ đạo (mã
    hoá thêm 1 lượt crf 18). Lỗi ⇒ giữ nguyên đầu ra quỹ đạo, ghi log (không hỏng job)."""
    tam = str(Path(ra).with_suffix(".qd.mp4"))
    Path(ra).replace(tam)
    try:
        render.render_video(tam, khung, ra, ffmpeg, luong=LUONG_OPENCV,
                            khung_chan=render.gom_khung_render([v.khung_chan for v in kq.vet]) if kq else None)
    except Exception as e:  # noqa: BLE001
        log.warning("thay logo qd: đè thêm vết v2 lỗi %s: %s ⇒ giữ đầu ra quỹ đạo", type(e).__name__, e)
        Path(tam).replace(ra)
        return
    Path(tam).unlink(missing_ok=True)


def _hop_khung(*cac: dict) -> dict:
    """Hợp các mặt nạ {khung: [box]}."""
    out: dict = {}
    for k in cac:
        for i, es in (k or {}).items():
            out.setdefault(i, []).extend(es)
    return out


def _moi_box_duoc_che(boxes: list[BoxMoi], *cac_khung: dict, lan: int = 3, ty_le: float = 0.5) -> bool:
    """Mọi box agy/tay có ≥ `ty_le` diện tích nằm trong một vùng đã che ở khung của nó (±`lan` khung). Không có box ⇒ True."""
    hop = _hop_khung(*cac_khung)
    for b in boxes:
        dt = max(1, b.w * b.h)
        if not any(max(0, min(b.x + b.w, e["x"] + e["w"]) - max(b.x, e["x"])) * max(0, min(b.y + b.h, e["y"] + e["h"]) - max(b.y, e["y"]))
                   >= ty_le * dt for i in range(b.khung - lan, b.khung + lan + 1) for e in hop.get(i, ())):
            return False
    return True


def _anh_thu_bong(video: str, cot_qd: dict, thu_muc: Path) -> dict:
    """Cột `qd_anh_thu_*` cho `bong`+`khop`. Lỗi bất ngờ (kể cả JSON `qd_ket_qua` hỏng) ⇒ ghi lý do, job vẫn xong như v2."""
    try:
        return anh_thu(video, json.loads(cot_qd.get("qd_ket_qua") or "null"), thu_muc)
    except Exception as e:  # noqa: BLE001
        log.warning("thay logo: ảnh thử lỗi %s: %s", type(e).__name__, e)
        return {"qd_anh_thu_ly_do": f"loi: {type(e).__name__}: {e}"[:300]}


def _ket_a4(conn, vid: int, video: str, dau_ra: str, ffmpeg: str, cot_qd: dict, boxes: list[BoxMoi], nguon, thu_muc_file: Path,
            t0: float, *, vet_cu, mien_tay: bool, man_ket_agy: bool | None = None) -> dict:
    """Nhánh A4 CÁCH LY (plan 261209 L1): không lõi v2 / render v2 / đè vết v2 / nhánh chữ. `a4.xu_ly_a4` không ném; đủ 4 vùng ⇒ `render`,
    còn lại ⇒ `cho_nguoi` không file ra. Không có vết v2 ⇒ không track/ảnh soi; ảnh trước/sau lấy khung có icon bay."""
    giay_video = nguon.so_khung() / (nguon.fps or 30.0)
    k = a4.xu_ly_a4(video, dau_ra, ffmpeg, cot_qd, giay_video=giay_video, ngan_sach=_con_lai_qd(giay_video, time.time() - t0),
                    vet_cu=bool(vet_cu), box_tay=any(getattr(b, "nguon", "agy") == "tay" for b in boxes), mien_tay=mien_tay, luong=LUONG_OPENCV)
    cot_qd.update(qd_che_do="bat", **k.cot)
    trang_thai, ly_do = ("render", "") if k.ra else ("cho_nguoi", f"quỹ đạo (bat) giao người: {k.ly_do}")
    cap_anh: dict = {}
    try:
        cap_anh = tao_cap_truoc_sau(video, k.ra, k.khung, boxes, nguon.so_khung(), Path(thu_muc_file) / str(vid)) or {}
    except Exception as e:  # noqa: BLE001
        log.warning("thay logo A4: không tạo được ảnh trước/sau video %s (%s): %s", vid, type(e).__name__, e)
    ket = time.time()
    cot_cat = cat_outro.cat_neu_can(video, k.ra, ffmpeg, man_ket_agy, LUONG_OPENCV) if k.ra else {}
    nhat_ky.cap_nhat_video(conn, vid, trang_thai=trang_thai, ket_thuc=ket, giay_xu_ly=round(ket - t0, 1), rss_dinh_mb=_rss_dinh_mb(),
                           loi_text=ly_do[:2000] or None, **cap_anh, **cot_qd, **cot_cat)
    return {"video_log_id": vid, "trang_thai": trang_thai, "dau_ra": k.ra, "ly_do": ly_do, "vet_bi_bo": [], "nhay": []}


def xu_ly(video: str, boxes: list[BoxMoi], dau_ra: str, conn, thu_muc_file: Path, *, nguon_video: str,
          ffmpeg: str, job_id: int | None = None, token_agy: int | None = None, man_ket_agy: bool | None = None,
          vet_cu: list | None = None, mien_tay: bool = False) -> dict:
    """Trả {"video_log_id", "trang_thai", "dau_ra" | None, "ly_do", "vet_bi_bo", "nhay"}. `cho_nguoi` ⇒ KHÔNG ghi file ra (giữ nguyên
    gốc) và `ly_do` (cũng ghi vào `tl_video.loi_text`) nói vì sao: cụm nào không thành vết. `render` ⟺ MỌI cụm box thành vết.

    Gọi lại được với box bổ sung (vòng kiểm kết quả): đưa `boxes` = box mới và `vet_cu` = `KetQuaVideo.vet` của lượt trước; lõi giữ
    vết cũ, thêm vết mới, và render MỘT lượt từ video gốc với HỢP mặt nạ cũ + mới.

    `mien_tay=True`: chỉ pha làm-lại sau khi người khoanh (box toàn `tay`) — xem `duong_ong.xu_ly_video`."""
    cv2.setNumThreads(LUONG_OPENCV)
    nguon = NguonKhungVideo(video)
    vid = nhat_ky.bat_dau_video(conn, nguon_video=nguon_video, job_id=job_id, sha256_goc=nhat_ky.sha256_file(video),
                                kho=f"{nguon.rong}x{nguon.cao}", fps=nguon.fps, so_khung=nguon.so_khung(),
                                giay_video=round(nguon.so_khung() / (nguon.fps or 30.0), 2), token_agy=token_agy,
                                man_ket_agy=None if man_ket_agy is None else int(man_ket_agy))
    t0 = time.time()
    try:
        nhat_ky.ghi_box_moi(conn, vid, boxes)
        che = quy_dao.che_do()
        cot_qd: dict = {}
        qd = None
        if che == "bat":  # nhận TRƯỚC (đọc video gốc, không đụng đầu ra) rồi quyết định
            cot_qd = quy_dao.danh_gia_bong(video, boxes)
            if a4.bat_a4() and a4.la_nhanh_a4(cot_qd):  # cờ THAY_LOGO_A4 mặc định TẮT
                return _ket_a4(conn, vid, video, dau_ra, ffmpeg, cot_qd, boxes, nguon, thu_muc_file, t0, vet_cu=vet_cu, mien_tay=mien_tay, man_ket_agy=man_ket_agy)
            qd, best = _quyet_dinh_bat(cot_qd, boxes, giay_video=nguon.so_khung() / (nguon.fps or 30.0), da_qua=time.time() - t0,
                                 vet_cu=vet_cu, mien_tay=mien_tay)
            cot_qd.update(qd_che_do=che, qd_quyet_dinh=qd.quyet_dinh, qd_ly_do=qd.ly_do)
        cho_nguoi_bat = qd is not None and qd.quyet_dinh == "cho_nguoi"
        kq = None if cho_nguoi_bat else chay_loi(nguon, boxes, vet_cu, mien_tay=mien_tay)
        vets = kq.vet if kq else []
        for k, v in enumerate(vets):
            nhat_ky.ghi_vet(conn, vid, k, v)
        khung = render.gom_khung_render([v.khung_render for v in vets])
        ra = None
        qd_rieng = False  # quỹ đạo tự vẽ khi lõi v2 không ra `render`
        if qd is not None and qd.quyet_dinh == "render_qd" and not (kq and kq.trang_thai == "render" and khung):
            # User chốt 08/12 ("che được là chính"; job 21 v156 icon_A67_B3 z 48, v159 icon_lynix z 35 bị bỏ chỉ vì lõi v2 trượt):
            # render_quy_dao chỉ cần video + kết quả nhận ⇒ vẽ luôn. Không có vết v2 ⇒ không có track/ảnh trước-sau v2 (chỉ nhật ký).
            # Render lỗi/quá ngân sách ⇒ _thu_render_qd đã ghi qd_quyet_dinh='v2' + lý do; video về cho_nguoi như cũ.
            ra = _thu_render_qd(video, dau_ra, ffmpeg, best, cot_qd, ngan_sach=_con_lai_qd(nguon.so_khung() / (nguon.fps or 30.0), time.time() - t0))
            if ra is None and cot_qd.get("qd_quyet_dinh") == "render_qd":
                cot_qd.update(qd_quyet_dinh="v2", qd_ly_do="tracker_khong_render")
            qd_rieng = ra is not None
            if qd_rieng:
                cot_qd.update(qd_ly_do="khong_can_v2")
                if khung:
                    _de_them_vet_v2(ra, khung, ffmpeg, kq)
        if kq and kq.trang_thai == "render" and khung:
            if qd is not None and qd.quyet_dinh == "render_qd":  # lỗi/quá ngân sách ⇒ rơi v2 (file dở đã xoá), ghi lý do
                ra = _thu_render_qd(video, dau_ra, ffmpeg, best, cot_qd, ngan_sach=_con_lai_qd(nguon.so_khung() / (nguon.fps or 30.0), time.time() - t0))
            if ra is None:
                render.render_video(video, khung, dau_ra, ffmpeg, luong=LUONG_OPENCV,
                                    khung_chan=render.gom_khung_render([v.khung_chan for v in kq.vet]))
                ra = dau_ra
        d = Path(thu_muc_file) / str(vid)
        giay_video = nguon.so_khung() / (nguon.fps or 30.0)
        # nhánh chữ mờ bay ở chế độ `bat` (độc lập cờ quỹ đạo): nhận khop ⇒ dò vết + gỡ/đè chữ LÊN đầu ra v2/quỹ đạo đã có (nếu có) ⇒ không
        # mất logo khác đã che (review 08/12 #1). Chạy CẢ lượt làm lại (vet_cu / box tay): v2 lượt đó render lại từ gốc ⇒ bỏ chữ là Learna
        # lộ lại (review #3). Lỗi/không đủ điều kiện ⇒ giữ v2. Không ném lỗi. Giây nhánh chữ (và nhận quỹ đạo `bong` chạy trước nó) KHÔNG tính
        # vào giay_xu_ly ⇒ giay_xu_ly giữ nghĩa v2 + ảnh trước/sau như 9cbd00e (review #4); giây chữ nằm ở ch_giay*.
        chu_bat_bat = chu_mo.che_do() == "bat"
        giay_ngoai_v2 = 0.0
        if che == "bong" and chu_bat_bat:  # chữ cần qd_trang_thai (quỹ đạo khop ⇒ chữ bỏ qua) ⇒ nhận quỹ đạo trước chữ
            t_qd = time.time()
            cot_qd = _qd_bong(video, boxes, vet_cu, mien_tay, d / "anh_thu")
            giay_ngoai_v2 += time.time() - t_qd
        cot_ch: dict = {}
        if chu_bat_bat:
            t_chu = time.time()
            cot_ch, khung_chu = chu_bat(video, dau_ra, ffmpeg, cot_qd.get("qd_trang_thai"),
                                        lambda: _con_lai_chu(giay_video, time.time() - t_chu, time.time() - t0), LUONG_OPENCV,
                                        nguon_render=ra)
            if khung_chu is not None:
                if ra is not None or _moi_box_duoc_che(boxes, khung, khung_chu):
                    # ảnh trước/sau lấy HỢP vùng logo v2 + vùng chữ
                    ra, khung, qd_rieng = dau_ra, _hop_khung(khung, khung_chu), True
                else:  # v2 chờ người và còn box ngoài vùng chữ (logo khác) ⇒ không giao `render`; chờ người = không file (#2)
                    Path(dau_ra).unlink(missing_ok=True)
                    cot_ch.update(ch_quyet_dinh="v2", ch_ly_do="con_box_ngoai_vung_chu")
            giay_ngoai_v2 += time.time() - t_chu
        cap_anh: dict = {}
        try:  # ảnh trước/sau chỉ để người duyệt xem: hỏng thì ghi log, video vẫn xong (hộp duyệt rơi về ảnh soi)
            cap_anh = tao_cap_truoc_sau(video, ra, khung, boxes, nguon.so_khung(), d) or {}
            if not cap_anh:
                log.warning("thay logo: video %s không có ảnh trước/sau (không đọc/ghi được khung)", vid)
        except Exception as e:  # noqa: BLE001
            log.warning("thay logo: không tạo được ảnh trước/sau video %s (%s): %s", vid, type(e).__name__, e)
        # chốt giờ v2 TRƯỚC nhánh bong ⇒ giay_xu_ly/ket_thuc giữ nguyên nghĩa v2 (giây bong nằm riêng ở qd_giay/ch_giay)
        ket_thuc_v2 = time.time()
        if che == "bong" and not chu_bat_bat:
            cot_qd = _qd_bong(video, boxes, vet_cu, mien_tay, d / "anh_thu")
        trang_thai, ly_do = (kq.trang_thai, kq.ly_do) if kq else ("cho_nguoi", f"quỹ đạo (bat) giao người: {qd.ly_do}")
        if qd_rieng:
            trang_thai, ly_do = "render", ""
        # nhánh chữ mờ bay ở chế độ `bong` (độc lập cờ quỹ đạo): chỉ GHI NHẬT KÝ `ch_*`; bỏ qua lượt có vết cũ / box tay (plan §2)
        if chu_mo.che_do() == "bong" and not vet_cu and not mien_tay:
            cot_ch = chu_mo.danh_gia_bong(video, cot_qd.get("qd_trang_thai"))
        # outro thẻ app: cắt SAU mốc giờ v2 (giây cắt không vào giay_xu_ly) và sau ảnh trước/sau (khung chọn có thể nằm trong outro)
        cot_cat = cat_outro.cat_neu_can(video, ra, ffmpeg, man_ket_agy, LUONG_OPENCV) if trang_thai == "render" else {}
        nhat_ky.cap_nhat_video(
            conn, vid, trang_thai=trang_thai, ket_thuc=ket_thuc_v2, giay_xu_ly=round(ket_thuc_v2 - t0 - giay_ngoai_v2, 1),
            rss_dinh_mb=_rss_dinh_mb(), loi_text=ly_do[:2000] or None,
            duong_dan_track=nhat_ky.luu_track(thu_muc_file, vid, [v.track for v in vets]) if kq else None,
            duong_dan_sheet=tao_anh_soi(video, ra, kq, d / "sheet.jpg", hat=vid) if kq else None, **cap_anh, **cot_qd, **cot_ch, **cot_cat)
        return {"video_log_id": vid, "trang_thai": trang_thai, "dau_ra": ra, "ly_do": ly_do,
                "vet_bi_bo": kq.vet_bi_bo if kq else [], "nhay": [v.nhay for v in vets]}
    except Exception as e:
        nhat_ky.cap_nhat_video(conn, vid, trang_thai="loi", loi_text=f"{type(e).__name__}: {e}"[:2000],
                               ket_thuc=time.time(), giay_xu_ly=round(time.time() - t0, 1))
        raise
