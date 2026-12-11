"""Hằng số nhánh A4 (khổ chuẩn 720×1280). Số đo: plans/reports/do-261209-1132-a4-ba-vung-m1.md + scripts/dung_a4_tai_nguyen.py (09/12)."""
from __future__ import annotations

CAC_VUNG = ("icon_bay", "icon_goc", "nhan_day", "chu_bay")
LOGO, BIEN_THE = "icon_A4", "elip_a4"
FPS, LECH_FPS = 30.0, 1.0          # bảng pha chữ học ở 30 fps; |fps−30| > 1 ⇒ cho_nguoi

# vùng tĩnh ĐỤC cũ (x, y, w, h) — 4 video lệch ≤1 px; ô mẫu = hộp nới DEM
HOP_GOC, HOP_DAY, DEM = (597, 16, 97, 98), (32, 1148, 373, 89), 6
DICH_MAX = 3                         # tìm dịch ±3 px khi đo vùng tĩnh (video lệch khuôn ≤1 px)
# logo mới (USER chốt D1=A 09/12): góc = LOGO_vuong ĐỤC, cạnh canh_phu(98) = 129, tâm vùng đục = tâm hộp cũ; băng = a4_bang_moi.png tại hộp−7
CANH_GOC, TAM_GOC = 129, (HOP_GOC[0] + HOP_GOC[2] / 2, HOP_GOC[1] + HOP_GOC[3] / 2)
O_BANG = (HOP_DAY[0] - 7, HOP_DAY[1] - 7)    # = scripts/dung_a4_tai_nguyen.NOI_BANG_MOI
NOI_BANG = 3                         # icon bay nằm DƯỚI băng: gỡ chừa hộp băng nới 3 px, không căn tư thế khi tâm icon trong hộp đó

# icon bay: logo cũ 62×62 (a>0,02 trên npz 88) ⇒ logo mới canh_phu(62) = 84, mờ 0,3 (USER-CHỐT mọi logo), không xoay
CANH_BAY, DUC_BAY = 84, 0.3
CAN_BAY = dict(R=8, canh_mep=80, diem_min=0.45, dich_max=10.0)   # như _CAN_ICON của mục khác, dg = 0 (A4 không xoay)

# chữ bay "AI LANGUAGE LEARNING & TUTOR": chỉ GỠ (USER chốt D2=A 09/12); 2 chu kỳ đã đo, pha dò trên toàn chu kỳ
CHU_KY_CHU = (288, 360)
BUOC_DO = 3                          # kiem_truoc/kiem_sau đo chữ + icon mỗi 3 khung; vùng tĩnh mỗi 10 khung (+ mọi khung đo trong 1 s đầu/cuối)
BUOC_TINH = 10
R_CHU = 3                            # căn tâm chữ ±3 px quanh bảng pha khi render
MAN_KET_SANG = 20.0                  # màn kết = đoạn ĐUÔI liên tục có p85 độ sáng (ngoài 2 hộp tĩnh) < 20
MAN_KET_MIN_GIAY = 1.0
