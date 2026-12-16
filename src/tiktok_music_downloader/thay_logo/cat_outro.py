"""Cắt outro (thẻ kết app) khỏi đầu ra khi agy báo khung cuối là màn kết (user chốt 01/12: "cắt outro thẻ app").

Trước bản này `tl_video.cat_giay` chỉ có ở schema, không bước nào cắt (nghiệm thu 16/12 job 24–31: 171/216/238/240 còn nguyên outro).

Dò (trên video GỐC, chỉ đoạn đuôi): ký hiệu mỗi khung = ảnh thu nhỏ 36×64; d[i] = lệch trung bình khung i với khung CUỐI.
Outro = đoạn đuôi giống khung cuối ⇒ điểm bắt đầu là chỗ d tụt bậc mạnh nhất (trung vị 0,5 s trước − trung vị 0,5 s sau), trừ
một nửa p90 của d trên cả đoạn sau (đoạn sau phải giống khung cuối suốt, không chỉ đầu đoạn). Rồi bám về đúng khung chuyển cảnh
(lệch liên tiếp lớn nhất ±0,5 s quanh đó): thẻ kết hay mở bằng vài khung đen / logo phóng to, khác khung cuối nhưng đã là outro.
Đo 26 gốc job 24–31: 13 video agy báo màn kết điểm 29,8–75,4; video có cảnh cuối khác (không màn kết) tới 27,5 ⇒ chỉ chạy khi
agy báo màn kết, ngưỡng điểm `DIEM_TOI_THIEU`.
"""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

import cv2
import numpy as np

log = logging.getLogger(__name__)

TEN_CO = "THAY_LOGO_CAT_OUTRO"   # "tat" ⇒ không cắt (mặc định bật)
CUA_GIAY = 12.0                  # chỉ xét 12 s cuối …
CUA_TI_LE = 0.6                  # … và không quá 60% cuối video (outro không chiếm hơn nửa video)
K_GIAY = 0.5                     # nửa cửa sổ so bậc
OUTRO_MIN_GIAY = 1.0
DIEM_TOI_THIEU = 15.0
CO_KY = (36, 64)


def bat() -> bool:
    return os.environ.get(TEN_CO, "bat").strip().lower() != "tat"


def _ky(f: np.ndarray) -> np.ndarray:
    return cv2.resize(f, CO_KY, interpolation=cv2.INTER_AREA).astype(np.float32)


def tim_khung_outro(video: str) -> tuple[int | None, float, float]:
    """(khung bắt đầu outro | None, điểm, fps). None ⇒ không thấy đoạn đuôi đủ dài và đủ khác phần trước."""
    cap = cv2.VideoCapture(video)
    try:
        n, fps = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), cap.get(cv2.CAP_PROP_FPS) or 30.0
        tu = max(int(n * (1 - CUA_TI_LE)), n - int(CUA_GIAY * fps))
        cap.set(cv2.CAP_PROP_POS_FRAMES, tu)
        ky = []
        while True:
            ok, f = cap.read()
            if not ok:
                break
            ky.append(_ky(f))
    finally:
        cap.release()
    k, toi_thieu = max(3, int(K_GIAY * fps)), int(OUTRO_MIN_GIAY * fps)
    if len(ky) < k + toi_thieu + 1:
        return None, 0.0, fps
    s = np.stack(ky)
    d = np.abs(s - s[-1]).mean(axis=(1, 2, 3))
    best_i, best = None, 0.0
    for i in range(k, len(s) - toi_thieu):
        diem = float(np.median(d[i - k:i]) - np.median(d[i:i + k]) - 0.5 * np.percentile(d[i:], 90))
        if diem > best:
            best_i, best = i, diem
    if best_i is None or best < DIEM_TOI_THIEU:
        return None, round(best, 1), fps
    lien = np.abs(np.diff(s, axis=0)).mean(axis=(1, 2, 3))  # lien[j] = lệch khung j → j+1
    a, b = max(0, best_i - k - 1), min(len(lien), best_i + 2)
    cat = a + int(np.argmax(lien[a:b])) + 1
    return tu + cat, round(best, 1), fps


def cat_dau_ra(dau_ra: str, ffmpeg: str, giay_giu: float, luong: int = 2, crf: int = 18) -> None:
    """Giữ `giay_giu` giây đầu của `dau_ra` (mã hoá lại hình để cắt đúng khung; tiếng copy). Ghi file tạm rồi thay ⇒ lỗi giữa
    chừng không làm hỏng đầu ra cũ. ffmpeg lỗi ⇒ RuntimeError."""
    tam = str(Path(dau_ra).with_suffix(".cat.mp4"))
    cmd = [ffmpeg, "-nostdin", "-y", "-loglevel", "error", "-i", dau_ra, "-t", f"{giay_giu:.3f}", "-map", "0:v:0", "-map", "0:a?",
           "-c:v", "libx264", "-crf", str(crf), "-preset", "medium", "-threads", str(luong), "-pix_fmt", "yuv420p",
           "-c:a", "copy", "-movflags", "+faststart", tam]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        Path(tam).unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg cắt outro lỗi: {r.stderr[-500:]}")
    os.replace(tam, dau_ra)


def cat_neu_can(video: str, dau_ra: str | None, ffmpeg: str, man_ket_agy: bool | None, luong: int = 2) -> dict:
    """Cột nhật ký {"cat_giay": giây đã cắt} khi cắt được; {} khi không cần/không thấy/lỗi (đầu ra giữ nguyên, ghi log).
    Không ném lỗi: cắt outro hỏng không được làm hỏng video đã che logo."""
    if not (man_ket_agy and dau_ra and bat() and Path(dau_ra).exists()):
        return {}
    try:
        khung, diem, fps = tim_khung_outro(video)
        if khung is None:
            log.info("thay logo: agy báo màn kết nhưng không dò thấy điểm outro (điểm %.1f) — giữ nguyên %s", diem, dau_ra)
            return {}
        cap = cv2.VideoCapture(video)
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        cat_dau_ra(dau_ra, ffmpeg, (khung - 0.5) / fps, luong)  # giữ đúng khung 0..khung-1 (-t làm tròn lên thêm 1 khung)
        return {"cat_giay": round((n - khung) / fps, 2)}
    except Exception as e:  # noqa: BLE001
        log.warning("thay logo: cắt outro lỗi (%s): %s — giữ đầu ra chưa cắt", type(e).__name__, e)
        return {}
