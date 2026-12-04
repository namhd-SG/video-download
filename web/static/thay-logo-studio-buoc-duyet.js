// B4: Duyệt kết quả — xem trước/sau, Đạt/Hỏng, Duyệt tất cả (lặp client, báo x/N + thử lại), màn Đã lưu Drive (M06 / M08).
(() => {
  "use strict";
  const T = window.TL, ST = window.TL_STUDIO, { $, el } = T;
  const LOAI_LOI = [["sot_watermark", "Còn sót logo cũ"], ["sai_cho", "Đè sai chỗ"], ["che_phu_de", "Che phụ đề"], ["pha_noi_dung", "Phá nội dung"], ["khac", "Khác"]];
  const LOI_DG = { 403: "Bạn không đánh giá được video này.", 409: "Video chưa thay xong nên chưa đánh giá được.", 400: "Chọn lý do hỏng rồi gửi lại." };
  let xemSau = true, moHongId = null, dangGui = false, batch = null, thongBaoPhu = "", baoHong = null;
  // Báo sau "Gửi Hỏng" khi máy chủ bật vá 3 (200 {hong}): {vid, chu, khoanh} — khoanh=true ⇒ kèm nút mở màn khoanh của video đó.

  async function guiDanhGia(v, body) {
    const r = await T.goi(`/api/thay-logo/videos/${v.id}/danh-gia`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    if (!r.ok) return { ok: false, status: r.status };
    T.daCham.set(v.id, body.ket_qua); v.danh_gia = body.ket_qua;
    const hong = r.status === 200 ? ((await r.json()) || {}).hong : null;  // 204 = cờ vá 3 tắt, như cũ
    return { ok: true, hong };
  }

  async function chamMot(v, body) {
    if (dangGui) return;
    dangGui = true; ST.baoLoiLo("");
    try {
      const kq = await guiDanhGia(v, body);
      if (!kq.ok) { ST.baoLoiLo(LOI_DG[kq.status] || "Chưa gửi được đánh giá — thử lại sau."); return; }
      moHongId = null;
      if (kq.hong && kq.hong.trang_thai) v.trang_thai = kq.hong.trang_thai;  // máy chủ đã đổi (cho_nguoi) ⇒ nút "Khoanh ngay" hiện ngay, không chờ tải lại
      baoHong = kq.hong ? { vid: v.id, chu: T.chuSauHong(kq.hong), khoanh: kq.hong.nhanh === "khoanh_lo" && kq.hong.hong_hoan_tac === "khong_can" } : null;
      ST.veTatCa(); await ST.taiLai();
    } catch (e) {
      if (!e || e.message !== "het_phien") ST.baoLoiLo("Chưa gửi được — kiểm tra mạng rồi thử lại.");
    } finally { dangGui = false; }
  }

  async function duyetTatCa(ds) {
    if (dangGui || !ds.length) return;
    const jobId = ST.S.jobId;
    const canGui = batch && batch.jobId === jobId && batch.loiIds.size ? ds.filter((v) => batch.loiIds.has(v.id)) : ds;
    if (!canGui.length) return;
    dangGui = true; ST.baoLoiLo("");
    const tiep = batch && batch.jobId === jobId;  // thử lại phần lỗi của cùng bộ ⇒ giữ tổng/đếm xong cũ
    batch = { jobId, tong: tiep ? batch.tong : ds.length, xong: tiep ? batch.xong : 0, loiIds: new Set(), dangChay: true };
    veDuyet();
    try {
      for (const v of canGui) {
        try {
          const kq = await guiDanhGia(v, { ket_qua: "dat" });
          if (kq.ok) batch.xong += 1; else batch.loiIds.add(v.id);
        } catch (e) {
          if (e && e.message === "het_phien") throw e;
          batch.loiIds.add(v.id);
        }
        veDuyet();
      }
      batch.dangChay = false;
      if (!batch.loiIds.size) batch = null;
      await ST.taiLai();
    } catch (_) { if (batch) batch.dangChay = false; }
    finally { dangGui = false; veDuyet(); }
  }

  function khungAnh(v) {
    const o = el("div", "st-duyet-khung");
    let src = "", nhan = "";
    if (v.co_truoc_sau) { src = `/api/thay-logo/videos/${v.id}/khung/${xemSau ? "sau" : "truoc"}.jpg`; nhan = xemSau ? "Sau" : "Trước"; }
    else if (v.co_sheet) { src = `/api/thay-logo/videos/${v.id}/sheet.jpg`; nhan = "Trước / Sau"; }
    else if (v.anh_bia) src = v.anh_bia;
    if (src) {
      const img = el("img"); img.alt = nhan || T.tenVideo(v); img.loading = "lazy"; img.src = src;
      img.addEventListener("error", () => { img.remove(); o.textContent = "Chưa có ảnh xem trước"; }, { once: true });
      o.append(img);
    } else o.textContent = "Chưa có ảnh xem trước";
    if (nhan) o.append(el("span", "st-duyet-che-do", nhan));
    return o;
  }

  function theDuyet(v) {
    const the = el("article", "st-duyet-the" + (v.can_soi_ky ? " soi" : ""));
    the.dataset.vid = String(v.id);
    const [nhan, tone] = ST.nhanVideo(v), dau = el("div", "st-the-dau");
    dau.append(el("strong", "st-the-ten", T.tenVideo(v)), el("span", `st-badge ${tone}`, nhan));
    the.append(dau, khungAnh(v));
    if (v.can_soi_ky && !v.danh_gia) the.append(el("span", "st-badge warn", "Cần xem kỹ"));

    if (!v.danh_gia) {
      const hang = el("div", "st-duyet-nut");
      const dat = el("button", "btn st-dat-btn", "Đạt"); dat.type = "button"; dat.disabled = T.tat || dangGui;
      dat.addEventListener("click", () => chamMot(v, { ket_qua: "dat" }));
      const hong = el("button", "btn st-hong-btn", "Hỏng"); hong.type = "button"; hong.disabled = dangGui;
      hong.addEventListener("click", () => { moHongId = moHongId === v.id ? null : v.id; veDuyet(); });
      const khoanh = el("button", "btn", "Khoanh"); khoanh.type = "button"; khoanh.disabled = T.tat || dangGui;
      khoanh.addEventListener("click", () => ST.moSua(v));
      hang.append(dat, hong, khoanh);
      the.append(hang);
      if (moHongId === v.id) {
        const f = el("div", "st-hong-form"), sel = el("select"), ghi = el("input"), gui = el("button", "btn danger", "Gửi Hỏng");
        sel.setAttribute("aria-label", "Lý do hỏng");
        for (const [k, ten] of LOAI_LOI) { const o = el("option", "", ten); o.value = k; sel.append(o); }
        ghi.type = "text"; ghi.placeholder = "Ghi chú ngắn (tuỳ chọn)"; ghi.maxLength = 500;
        gui.type = "button"; gui.disabled = dangGui;
        gui.addEventListener("click", () => chamMot(v, { ket_qua: "hong", loai_loi: sel.value, ghi_chu: ghi.value }));
        f.append(sel, ghi, gui);
        the.append(f);
      }
    }
    if (v.drive_file_id_ra) {
      const lk = el("div", "st-duyet-link"); lk.append(T.linkDrive(v.drive_file_id_ra, "Xem video đã thay")); the.append(lk);
    }
    return the;
  }

  async function traBoGoc(b, nut) {
    nut.disabled = true; thongBaoPhu = ""; ST.baoLoiLo("");
    try {
      const r = await T.goi(`/api/thay-logo/bo/${b.job_id}/ap`, { method: "POST" });
      if (!r.ok) ST.baoLoiLo("Chưa trả được vào bộ gốc — thử lại sau.");
      else { thongBaoPhu = "Đang trả video Đạt vào bộ gốc."; await ST.taiLai(); }
    } catch (e) { if (!e || e.message !== "het_phien") ST.baoLoiLo("Lỗi mạng — thử lại sau."); }
    veDuyet();
  }

  function veBannerLuu(b, daDat) {
    const hop = el("div", "st-luu-banner"), chu = el("div", "grow");
    hop.setAttribute("role", "status");
    chu.append(el("strong", "", `Đã lưu ${daDat.length} video vào Drive`));
    if (thongBaoPhu) chu.append(el("div", "", thongBaoPhu));
    hop.append(chu);
    if (b.thu_muc_ra_id && T.IDRE.test(b.thu_muc_ra_id)) {
      const a = el("a", "btn st-nut-xanh", "Mở thư mục Drive");
      a.href = `https://drive.google.com/drive/folders/${encodeURIComponent(b.thu_muc_ra_id)}`; a.target = "_blank"; a.rel = "noopener";
      hop.append(a);
    }
    if (b.nguon_kieu === "vao_bo" && !(b.da_tra_bo > 0) && b.tu_ap_luc) {
      const nut = el("button", "btn", "Trả vào bộ gốc"); nut.type = "button";
      nut.addEventListener("click", () => traBoGoc(b, nut)); hop.append(nut);
    } else if (b.dich_khac === "tao_bo" && b.nguon_kieu !== "vao_bo" && typeof T.taoBoTuTim === "function") {
      const nut = el("button", "btn", "Tạo bộ tự tìm"); nut.type = "button";
      nut.addEventListener("click", async () => { nut.disabled = true; thongBaoPhu = await T.taoBoTuTim(b.job_id); veDuyet(); });
      hop.append(nut);
    }
    return hop;
  }

  // Dải báo sau Hỏng: câu theo nhánh máy chủ chọn + (nhánh khoanh chỗ lộ, bản lỗi không nằm trong bộ) nút "Khoanh ngay".
  function veBaoHong() {
    const hop = el("div", "st-hong-bao"); hop.setAttribute("role", "status");
    hop.append(el("span", "grow", baoHong.chu));
    const v = ST.S.videos.find((x) => x.id === baoHong.vid);
    if (baoHong.khoanh && v && v.trang_thai === "cho_nguoi") {
      const nut = el("button", "btn st-nut-khoanh", "Khoanh ngay"); nut.type = "button"; nut.disabled = T.tat;
      nut.addEventListener("click", () => { baoHong = null; ST.moSua(v); });
      hop.append(nut);
    }
    const dong = el("button", "btn", "Đóng"); dong.type = "button";
    dong.addEventListener("click", () => { baoHong = null; veDuyet(); });
    hop.append(dong);
    return hop;
  }

  function veDuyet() {
    const hop = $("st-b4"), b = ST.boDangMo();
    hop.replaceChildren();
    if (!b || hop.hidden) return;
    if (batch && batch.jobId !== b.job_id) batch = null;
    if (baoHong) hop.append(veBaoHong());
    const xong = ST.S.videos.filter((v) => v.trang_thai === "xong");
    const choDuyet = xong.filter((v) => !v.danh_gia), daDat = xong.filter((v) => v.danh_gia === "dat");
    if (daDat.length > 0 && choDuyet.length === 0) hop.append(veBannerLuu(b, daDat));

    const thanh = el("div", "st-duyet-thanh");
    thanh.append(el("span", "muted", `${xong.length} video đã thay · ${choDuyet.length} chờ duyệt · ${daDat.length} đạt`));
    const nhom = el("span", "st-pill-nhom");  // giữ "Trước" và "Sau" cùng dòng khi thanh xuống dòng (khổ hẹp)
    for (const [sau, ten] of [[false, "Trước"], [true, "Sau"]]) {
      const p = el("button", "st-pill" + (xemSau === sau ? " on" : ""), ten); p.type = "button";
      p.setAttribute("aria-pressed", String(xemSau === sau));
      p.addEventListener("click", () => { xemSau = sau; veDuyet(); });
      nhom.append(p);
    }
    thanh.append(nhom);
    hop.append(thanh);
    if (!xong.length) { hop.append(el("p", "muted", "Chưa có video nào thay xong để duyệt.")); return; }
    const luoi = el("div", "st-duyet-luoi");
    for (const v of xong) luoi.append(theDuyet(v));
    hop.append(luoi);
    if (choDuyet.length > 0) {
      const chan = el("div", "st-sticky"), loiN = batch ? batch.loiIds.size : 0;
      const chu = batch ? `${batch.xong}/${batch.tong} xong` + (loiN ? ` · còn ${loiN} lỗi` : "") : `${choDuyet.length} video chờ duyệt`;
      chan.append(el("span", "st-sticky-chu", chu));
      const nut = el("button", "btn st-nut-xanh", batch && batch.dangChay ? "Đang duyệt…" : loiN ? "Thử lại phần còn" : "Duyệt tất cả");
      nut.type = "button"; nut.disabled = T.tat || dangGui;
      nut.addEventListener("click", () => duyetTatCa(choDuyet));
      chan.append(nut); hop.append(chan);
    }
  }
  ST.ve.duyet = veDuyet;
})();
