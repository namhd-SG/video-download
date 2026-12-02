// B2: Máy dò — tiến độ n/N, lưới ô màu, thẻ từng video và cảnh báo "Máy xem chậm" (M03 / M09).
(() => {
  "use strict";
  const T = window.TL, ST = window.TL_STUDIO, { $, el } = T;

  function lopO(v) {
    if (v.trang_thai === "xong") return "xong";
    if (v.trang_thai === "cho_nguoi") return v.bo_qua_luc ? "xong" : "can";
    if (v.trang_thai === "loi") return "loi";
    return v.trang_thai === "dang_chay" || v.trang_thai === "cho_agy" ? "dang" : "";
  }

  function anhThe(v) {
    const o = el("div", "st-the-bia");
    const src = v.anh_bia || (v.co_truoc ? `/api/thay-logo/videos/${v.id}/khung/truoc.jpg` : "");
    if (src) {
      const img = el("img"); img.alt = ""; img.loading = "lazy"; img.src = src;
      img.addEventListener("error", () => { img.remove(); o.textContent = "Đang xử lý"; }, { once: true });
      o.append(img);
    } else {
      o.textContent = ST.nhanVideo(v)[0];
    }
    return o;
  }

  function veTheoDoi() {
    const hop = $("st-b2"), b = ST.boDangMo();
    hop.replaceChildren();
    if (!b || hop.hidden) return;

    const ds = ST.S.videos;
    const tong = b.tong || ds.length;
    const lam = Math.min(tong, (b.xong || 0) + (b.cho_nguoi || 0) + (b.bo_qua || 0) + (b.loi || 0));
    const dang = Math.max(0, tong - lam);
    const pct = tong ? Math.round((100 * lam) / tong) : 0;
    const coCham = ST.loCham(ds);

    // Khối tiến độ đầu (M03 / M09)
    const card = el("section", "st-card");
    const dau = el("div", "st-do-hop");

    const luoiO = el("div", "st-do-o-luoi");
    luoiO.setAttribute("aria-hidden", "true");
    const soO = Math.min(20, Math.max(tong, ds.length));
    for (let i = 0; i < soO; i++) {
      const v = ds[i];
      luoiO.append(el("div", "st-do-o " + (v ? lopO(v) : i < lam ? "xong" : "")));
    }

    const than = el("div", "st-do-than");
    const tieu = dang > 0 ? `${ST.NHAN.dang_do} · ${lam} / ${tong} video` : `Đã dò xong · ${lam} / ${tong} video`;
    than.append(el("h2", "", tieu));
    const track = el("div", "st-bar-track");
    const fill = el("i"); fill.style.width = pct + "%"; track.append(fill);
    than.append(track);

    const hanhDong = el("div", "st-do-hanh-dong");
    if (coCham) hanhDong.append(el("span", "st-badge warn", ST.NHAN.cham));
    if (dang === 0) {
      const coViec = (b.cho_nguoi || 0) > 0;
      const nut = el("button", "btn primary", coViec ? `Xem ${b.cho_nguoi} việc cần bạn →` : "Sang duyệt kết quả →");
      nut.type = "button";
      nut.addEventListener("click", () => ST.chonBuoc(coViec ? 3 : 4));
      hanhDong.append(nut);
    } else {
      hanhDong.append(el("span", "muted", "Tự cập nhật mỗi 5 giây — bạn không cần tải lại trang."));
    }
    than.append(hanhDong);
    dau.append(luoiO, than);
    card.append(dau);
    hop.append(card);

    // Lưới thẻ từng video trong lô
    if (!ds.length) {
      hop.append(el("p", "muted", "Đang tải danh sách video…"));
      return;
    }
    const luoi = el("div", "st-the-luoi");
    for (const v of ds) {
      const the = el("article", "st-the");
      the.dataset.vid = String(v.id);
      const [nhan, tone] = ST.nhanVideo(v);
      const head = el("div", "st-the-dau");
      head.append(el("strong", "st-the-ten", T.tenVideo(v)), el("span", `st-badge ${tone}`, nhan));
      the.append(anhThe(v), head);
      const nhac = ST.nhacVideo(v);
      if (nhac) the.append(el("p", "st-the-nhac", nhac));
      luoi.append(the);
    }
    hop.append(luoi);
  }

  ST.ve.theoDoi = veTheoDoi;
})();
