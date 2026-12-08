"""Nhánh `THAY_LOGO_CHU=bat`: dò vết → lấp khung trống → khoá cỡ → ước k → render. MỘT hàm `chay_video`, mọi lỗi để nhánh gọi bắt (rơi v2).

Luồng (mô hình Learna DÙNG CHUNG, C=230 cố định, không học riêng từng video; không cổng ROI-2/lô mù — quyết định 08/12):
 1. vet_viterbi.dinh_vi      Viterbi thưa (bước 3 khung) + nội suy ⇒ vt (N,4)=[cx,cy,s,cờ]
 2. lap_bam → lap_moc_giua → loại cờ 2 sai tỉ lệ → lien_mach (cờ 4/5/6 + cộng dồn vận tốc) ⇒ không còn cờ 3
 3. khoa_co                  mỗi đoạn liền 1 cỡ (hết thu phóng)
 4. uoc_k + render_chu       k từng khung, gỡ + chắn mép + đè logo mới
Rơi v2 khi: lỗi bất kỳ, quá ngân sách, không có khung gỡ, logo mới còn bật/tắt."""
from __future__ import annotations

import numpy as np

from .cong_chu import CHI_DE_TOI_DA, do_cong, ly_do_roi_v2, loai_co_ngoai_ti_le
from .doc_khung import DocKhung
from .khoa_co import doi_co_trong_doan, khoa_co
from .lap_bam import lap_bam
from .lien_mach import lien_mach
from .mo_hinh import C_GO, MauChu, nap
from .moc_giua_doan import lap_moc_giua
from .ngan_sach import DongHo
from .render_chu import render_chu
from .uoc_k import uoc_k_ca_video
from .vet_viterbi import dinh_vi


class KhongChe(Exception):
    """Dò xong nhưng không đủ điều kiện giao bản che (lý do trong `args[0]`) ⇒ rơi v2."""


def chay_video(video: str, dau_ra: str, ffmpeg: str, dong_ho: DongHo, luong: int = 2, nguon_render: str | None = None) -> dict:
    """Ghi `dau_ra` (đã che chữ). Trả {giay, cong, khoa_co, k_p5_50_95, so_khung, khung_go, khung_chi_de, khung_giu, khung_chu}.
    Ném KhongChe | QuaNganSach | ValueError | IOError | RuntimeError (xoá `dau_ra` dở).
    `nguon_render`: video để gỡ+đè lên (mặc định = `video`); truyền đầu ra v2/quỹ đạo đã có ⇒ giữ phần logo khác đã che (dò/ước k vẫn trên gốc)."""
    vt = dinh_vi(video, dong_ho)
    dong_ho.ghi("dinh_vi")
    if not (np.round(vt[:, 3]) < 3).any():
        raise KhongChe("khong_co_khung_go")
    mau = MauChu(nap("do"))
    khung = DocKhung(video, C_GO, 8.0)
    try:
        vt = lap_bam(vt, khung, mau, dong_ho)
        if (np.round(vt[:, 3]) >= 3).any():
            vt = lap_moc_giua(vt, khung, mau, dong_ho)
        vt, n_loai = loai_co_ngoai_ti_le(vt)
        vt = lien_mach(vt, khung, mau, dong_ho)
    finally:
        khung.dong()
    dong_ho.ghi("lap")
    co_truoc = doi_co_trong_doan(vt)
    vt, kc = khoa_co(vt, video, mau, C_GO, dong_ho=dong_ho)
    dong_ho.ghi("khoa_co")
    cong = do_cong(vt)
    cong.update(doi_co_truoc_khoa=co_truoc, loai_co_ti_le=n_loai, chi_de_vuot=cong["chi_de_ty_le"] > CHI_DE_TOI_DA)
    ly = ly_do_roi_v2(cong)
    if ly:
        raise KhongChe(ly)
    ch = nap("go")
    KK, kq = uoc_k_ca_video(video, vt, ch, dong_ho)
    dong_ho.ghi("uoc_k")
    r = render_chu(nguon_render or video, dau_ra, ffmpeg, vt, KK, ch, dong_ho, luong)
    dong_ho.ghi("render")
    return dict(giay=dict(dong_ho.moc), cong=cong, khoa_co=kc, k_p5_50_95=kq, **r)
