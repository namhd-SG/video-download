// Cột trái danh sách bộ video (trạng thái rỗng M01), nút "+ Thay logo bộ mới", đầu lô và thanh 4 bước.
(() => {
  "use strict";
  const T = window.TL, ST = window.TL_STUDIO, { $, el } = T;
  const BUOC = [
    [1, "Chọn video"],
    [2, "Máy dò"],
    [3, "Cần bạn"],
    [4, "Duyệt kết quả"],
  ];

  function veCotBo() {
    const hop = $("st-cot-bo");
    hop.replaceChildren(el("div", "st-cot-tieu", "Bộ video của bạn"));
    if (!ST.S.bo.length) {
      hop.append(el("div", "st-bo-rong-o", "Chưa có bộ nào"));
      return;
    }
    for (const b of ST.S.bo) {
      const chon = !ST.S.dangTao && b.job_id === ST.S.jobId;
      const nut = el("button", "st-bo-item" + (chon ? " on" : ""));
      nut.type = "button";
      nut.dataset.job = String(b.job_id);
      nut.setAttribute("aria-pressed", String(chon));
      const dem = el("div", "st-bo-dem-o", `${b.tong} video`);
      const than = el("div", "st-bo-than");
      const nguon = ST.NGUON_TEN[b.nguon_kieu] || "Nguồn khác";
      const [chu, tone] = ST.nhanBo(b);
      than.append(
        el("strong", "st-bo-ten", b.ten_bo || `Bộ #${b.job_id}`),
        el("span", "st-bo-meta", `${b.tong} video · ${nguon} · ${T.ngayGio(b.tao_luc)}`),
        el("span", `st-badge ${tone}`, chu),
      );
      nut.append(dem, than);
      nut.addEventListener("click", () => ST.chonBo(b.job_id));
      hop.append(nut);
    }
  }

  function veDauLo() {
    const b = ST.boDangMo();
    const dau = $("st-lo-dau"), nav = $("st-buoc-nav"), xemB1 = $("st-xem-b1");
    dau.replaceChildren(); nav.replaceChildren(); xemB1.replaceChildren();
    if (!b) return;

    const trai = el("div", "st-lo-dau-trai");
    const nguon = ST.NGUON_TEN[b.nguon_kieu] || "Nguồn khác";
    trai.append(
      el("h1", "st-h1", b.ten_bo || `Bộ #${b.job_id}`),
      el("div", "st-lo-dau-meta", `${b.tong} video · ${nguon} · ${T.ngayGio(b.tao_luc)}`),
    );
    const pill = el("div", "st-lo-logo-pill");
    const img = el("img"); img.src = "/api/thay-logo/logo.png"; img.alt = "Logo mới";
    img.addEventListener("error", () => img.remove(), { once: true });
    pill.append(img, el("span", "", "Đè chỗ logo cũ"));
    dau.append(trai, pill);

    const hien = ST.buocHienTai();
    const dang = Math.max(0, b.tong - b.xong - b.cho_nguoi - (b.bo_qua || 0) - b.loi);
    const xongDen = dang > 0 ? 1 : (b.cho_nguoi > 0 ? 2 : (b.cho_duyet > 0 ? 3 : 4));

    for (const [so, ten] of BUOC) {
      const daXong = so <= xongDen && so < hien;
      const nut = el("button", "st-buoc-nut" + (so === hien ? " on" : "") + (daXong ? " xong" : ""));
      nut.type = "button";
      nut.dataset.buoc = String(so);
      nut.setAttribute("aria-current", so === hien ? "step" : "false");
      const nhan = so === 3 && b.cho_nguoi > 0 ? `${ten} (${b.cho_nguoi})` : ten;
      nut.append(el("span", "st-buoc-so", daXong ? "✓" : String(so)), el("span", "st-buoc-ten", nhan));
      nut.addEventListener("click", () => ST.chonBuoc(so));
      nav.append(nut);
    }

    // Xem lại tóm tắt bước 1 khi người bấm vào bước 1 của lô đã tạo.
    const card = el("section", "st-card"), luoi = el("div", "st-tom-3");
    const o = (k, v) => { const d = el("div", "st-tom-o"); d.append(el("span", "", k), el("strong", "", v)); return d; };
    luoi.append(o("Video", `${b.tong} video · ${nguon}`), o("Logo mới", "Logo công ty đang dùng"), o("Cách đặt", "Đè chỗ logo cũ"));
    card.append(luoi);
    xemB1.append(card);
  }

  $("st-nut-moi").addEventListener("click", () => ST.moTaoMoi());
  ST.ve.cotBo = veCotBo;
  ST.ve.dauLo = veDauLo;
})();
