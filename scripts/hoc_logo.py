"""B1 — tự học MỘT logo bay từ 1+ video cùng mẫu quảng cáo, KHÔNG cần người khoanh hộp.

  python scripts/hoc_logo.py <muc> <thu_muc_ra> <video> [<video> ...] [--top 5] [--chon <số>]

Ra thêm <thu_muc_ra>/ung_vien.jpg (mỗi ứng viên đã thử 1 hàng, 4 ô dọc vết). Kết quả can_duyet/can_dev ⇒ người nhìn ảnh,
chạy lại với --chon <số hàng đúng logo> (không cần khoanh hộp).

1. Dò ứng viên hộp logo trên video đầu (scripts/hoc_logo_do_hop.py: chuyển động khác nền ≥3/4 phía + giữ hình qua đoạn xa).
2. Lần lượt từng ứng viên (tối đa --top; bỏ ứng viên nằm trên vết đã thử): mẫu = khung tham chiếu, hộp = ô ứng viên ⇒ dò vết cả
   video bằng do_duong (scripts/them_muc_quy_dao.py) ⇒ CỔNG KIỂM VẾT (kiem_vet).
   KHÔNG dùng "% chắc" làm cổng: mẫu lượt 2 dựng từ chính vết ⇒ vết sai (quần người đi 75, nhãn chữ 61) vẫn 98–100% chắc (đo 08/12).
   Cổng = vết BAY (bộ dò chỉ tìm vật bay ⇒ vết đứng là bám nhầm vật tĩnh, 76) VÀ tỉ lệ khung nghi_ngo ∪ nhay_lon ≤ NGHI_TOI_DA
   (vết bám nhầm nhảy giữa các đỉnh: 0,3–1,0; logo thật 0–0,18 trên 8 video đã làm tay).
   Ứng viên đầu tiên qua cổng với % chắc ≥ GOI_Y_DAT ⇒ dừng.
3. Ứng viên tốt nhất (qua cổng trước, rồi % chắc) ⇒ dung_va_ghi (dời tâm, ước logo, ghi pose json + npz như them_muc_quy_dao).
4. bao_cao.json → "hoc_logo": loai bay/dung, ty_nghi, qua_cong, goi_y dat / can_duyet / can_dev, các ứng viên đã thử.
5. <ra>/goi/ (scripts/hoc_logo_goi.py): pose + thư viện nhận + manifest + bản đồ render, bố cục tai_nguyen/quy_dao ⇒ chép là có mục mới
   (kho logo dạng dữ liệu, không sửa code); manifest kiểm bằng kho_muc.doc_manifest ngay khi ghi.
   Không qua cổng ⇒ can_dev (logo xoay/biến dạng như 75: mẫu cố định không bám được — chưa tự học).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hoc_logo_anh_chon as AC  # noqa: E402
import hoc_logo_do_hop as DH  # noqa: E402
import hoc_logo_goi as GOI  # noqa: E402
import them_muc_quy_dao as TM  # noqa: E402

KHO = (720, 1280)
GOI_Y_DAT, GOI_Y_DUYET = 0.9, 0.6   # qua cổng + % chắc ≥ 0,9 ⇒ dat; qua cổng + ≥ 0,6 ⇒ can_duyet; còn lại can_dev
NGHI_TOI_DA = 0.2                   # tỉ lệ khung nghi_ngo ∪ nhay_lon tối đa của vết qua cổng
DUNG_BUOC = 1.0                     # trung vị độ dời mỗi khung ≤ 1 px ⇒ vết đứng (76: bám góc hộp phụ đề 0,1 px/khung, nhảy giữa vài chỗ tĩnh;
                                    # logo thật 107/54/83: 10–21 px/khung). Luật "95%/70% khung gần trung vị" cũ trượt vì các cú nhảy đó


def doc_chuan(video):
    """Khung BGR đưa về khổ chuẩn 720×1280 (pose json và hộp đều ở khổ này)."""
    kh, fps = TM.doc_khung(video)
    if kh and (kh[0].shape[1], kh[0].shape[0]) != KHO:
        kh = [cv2.resize(f, KHO, interpolation=cv2.INTER_AREA) for f in kh]
    return kh, fps


def ung_vien_rieng(R, top):
    """Bỏ ứng viên trùng (cùng khung, tâm cách < NỬA cỡ hộp) ⇒ tối đa 3·top ứng viên đưa vào thử.
    Nửa, không phải cả cỡ: logo 76 sát mép cách ứng viên phụ đề 64 px (< 96) cùng khung ⇒ từng bị bỏ oan."""
    out = []
    for d in R:
        if all(not (d["khung"] == o["khung"] and np.hypot(d["cx"] - o["cx"], d["cy"] - o["cy"]) < d["s"] / 2) for o in out):
            out.append(d)
        if len(out) >= 3 * top:
            break
    return out


def kiem_vet(bang, nguon, nghi, nhay):
    """(loai, ty_nghi, qua_cong): cổng chống bám nhầm — xem docstring đầu file."""
    buoc = np.hypot(*np.diff(bang, axis=0).T)
    loai = "dung" if len(buoc) == 0 or np.median(buoc) <= DUNG_BUOC else "bay"
    ty_nghi = len(set(nghi) | set(nhay)) / max(len(bang), 1)
    return loai, ty_nghi, bool(loai == "bay" and ty_nghi <= NGHI_TOI_DA)


def goi_y(qua_cong, ty_chac):
    if qua_cong and ty_chac >= GOI_Y_DAT:
        return "dat"
    if qua_cong and ty_chac >= GOI_Y_DUYET:
        return "can_duyet"
    return "can_dev"


def thu(vk, d):
    """Dò vết với mẫu = ô ứng viên d ở khung tham chiếu. Trả dict kết quả hoặc None nếu mẫu không bắt được."""
    f = vk[0][d["khung"]]
    h = int(d["s"]) // 2
    x0, y0 = max(0, int(d["cx"]) - h), max(0, int(d["cy"]) - h)
    x1, y1 = min(KHO[0], int(d["cx"]) + h), min(KHO[1], int(d["cy"]) + h)
    T = [k[y0:y1, x0:x1] for k in TM.kenh(f)]
    try:
        km, bang, nguon = TM.do_duong(vk, T)
    except ValueError:
        return None
    ty = float((nguon == 2).mean())
    loai, ty_nghi, qua = kiem_vet(bang, nguon, TM.do_duong.nghi_ngo, TM.do_duong.nhay_lon)
    return dict(ty_chac=ty, bang=bang, nguon=nguon, hop=(x0, y0, x1, y1), loai=loai, ty_nghi=ty_nghi, qua_cong=qua)


def _hang(r):
    return (r["qua_cong"], r["ty_chac"], -r["ty_nghi"])


def hoc(muc, ra, videos, top=5, chon=None):
    """chon = số hàng trong ung_vien.jpg / bao_cao.json lượt trước (người duyệt chọn) ⇒ chỉ thử ứng viên đó;
    người đã xác nhận đúng logo ⇒ trượt cổng vẫn ra can_duyet (chất lượng vết cần soi render), không can_dev."""
    vk, fps = zip(*(doc_chuan(v) for v in videos))
    if chon is not None:
        goc = json.load(open(Path(ra) / "bao_cao.json"))["hoc_logo"]["ung_vien"]   # giữ danh sách gốc ⇒ --chon lần sau vẫn đúng số hàng
        R = [dict(goc[chon], diem=goc[chon].get("diem_do", 0.0))]
    else:
        G = [cv2.cvtColor(cv2.resize(f, (360, 640), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY) for f in vk[0]]
        R = ung_vien_rieng(DH.do_hop(G), top)
    if not R:
        raise ValueError("không có ứng viên hộp logo bay (không gì chuyển động khác nền)")
    da_thu, vets, vet_hang, tot = [], [], [], None
    for d in R:
        if len(da_thu) >= top:
            break
        # ứng viên nằm trên một vết đã QUA CỔNG ⇒ cùng logo, bỏ. Vết trượt không được bỏ hộ: vết bám nhầm phụ đề (76) nhảy qua
        # nhiều chỗ và từng nuốt mất ứng viên đúng logo (thứ 5, lệch 4 px)
        if any(np.hypot(d["cx"] - b[d["khung"], 0], d["cy"] - b[d["khung"], 1]) < d["s"] for b in vets):
            continue
        r = thu(vk, d)
        ghi = {"cx": d["cx"], "cy": d["cy"], "s": d["s"], "khung": d["khung"], "diem_do": round(d["diem"], 3)}
        if r is None:
            da_thu.append({**ghi, "ty_chac": None}); vet_hang.append(None); continue
        vet_hang.append(r["bang"])
        if r["qua_cong"]:
            vets.append(r["bang"])
        da_thu.append({**ghi, "ty_chac": round(r["ty_chac"], 3), "loai": r["loai"], "ty_nghi": round(r["ty_nghi"], 3), "qua_cong": r["qua_cong"]})
        if tot is None or _hang(r) > _hang(tot):
            tot = r
        if r["qua_cong"] and r["ty_chac"] >= GOI_Y_DAT:
            break
    Path(ra).mkdir(parents=True, exist_ok=True)
    if chon is None:
        AC.ghi_anh_chon(Path(ra) / "ung_vien.jpg", vk[0], da_thu, vet_hang)
    if tot is None:
        raise ValueError("không ứng viên nào bắt được vết logo")
    bc = TM.dung_va_ghi(muc, ra, vk, fps, tot["bang"], tot["nguon"], canh_uoc(tot["hop"]), [Path(v).name for v in videos])
    bc["hoc_logo"] = {"hop": list(tot["hop"]), "ty_chac": round(tot["ty_chac"], 3), "loai": tot["loai"], "ty_nghi": round(tot["ty_nghi"], 3),
                      "qua_cong": tot["qua_cong"], "goi_y": goi_y(tot["qua_cong"], tot["ty_chac"]), "ung_vien": da_thu}
    if chon is not None:
        bc["hoc_logo"].update(nguoi_chon=chon, ung_vien=goc, goi_y="dat" if bc["hoc_logo"]["goi_y"] == "dat" else "can_duyet")
    goi = GOI.ghi_goi(muc, ra, bc)
    from tiktok_music_downloader.thay_logo.quy_dao.kho_muc import doc_manifest   # kiểm gói bằng ĐÚNG bộ đọc prod: sai ⇒ lỗi ngay ở máy dev
    doc_manifest(goi / "muc" / f"{muc}.json", goi)
    bc["hoc_logo"]["goi"] = str(goi)
    json.dump(bc, open(Path(ra) / "bao_cao.json", "w"), ensure_ascii=False, indent=1)
    return bc


def canh_uoc(hop):
    """Cạnh vùng ước logo: 1,4 × cạnh hộp, kẹp 64..100 (cắt S=128 cần chỗ cho vòng nền 13 px)."""
    c = max(hop[2] - hop[0], hop[3] - hop[1]) * 1.4
    return int(min(100, max(64, c)) // 2 * 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("muc"); ap.add_argument("ra"); ap.add_argument("videos", nargs="+")
    ap.add_argument("--top", type=int, default=5)
    ap.add_argument("--chon", type=int, help="số hàng ứng viên trong <ra>/ung_vien.jpg của lượt trước (người duyệt chọn)")
    ar = ap.parse_args()
    bc = hoc(ar.muc, ar.ra, ar.videos, ar.top, ar.chon)
    print(json.dumps({k: bc[k] for k in ("muc", "so_khung", "chac", "dich_tam", "logo_rong_cao", "hoc_logo")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
