// B3: Việc cần bạn — danh sách video cho_nguoi ([Khoanh]→TL_SUA.mo, [Bỏ qua], [Hoàn tác], "còn N") và video lỗi.
(() => {
  "use strict";
  const T = window.TL, ST = window.TL_STUDIO, { $, el } = T;
  const LOI_BO_QUA = {
    403: "Bạn không thao tác được video này.",
    409: "Trạng thái video đã đổi — đang tải lại.",
  };
  let dangGui = false;
  // Số chỗ đã khoanh còn chờ (GET /dai so_ca_cho) theo video — chỉ hỏi video "Cần bạn". Rời màn Sửa = tải lại trang ⇒ Map mới.
  const caCho = new Map();
  async function hoiCaCho(v) {
    if (caCho.has(v.id)) return;
    caCho.set(v.id, 0);
    try {
      const r = await T.goi(`/api/thay-logo/videos/${v.id}/dai`);
      if (!r.ok) return;
      const n = (await r.json()).so_ca_cho || 0;
      if (n > 0) { caCho.set(v.id, n); veViecCanBan(); }
    } catch (_) { /* phụ: không có thì giữ lời nhắc cũ */ }
  }

  function biaNho(v) {
    const o = el("div", "st-viec-bia");
    const src = v.anh_bia || (v.co_truoc ? `/api/thay-logo/videos/${v.id}/khung/truoc.jpg` : "");
    if (src) {
      const img = el("img"); img.alt = ""; img.loading = "lazy"; img.src = src;
      img.addEventListener("error", () => img.remove(), { once: true });
      o.append(img);
    }
    return o;
  }

  async function guiBoQua(v, hoanTac, nut) {
    if (dangGui) return;
    dangGui = true; nut.disabled = true; ST.baoLoiLo("");
    try {
      const duoi = hoanTac ? "bo-qua/hoan-tac" : "bo-qua";
      const r = await T.goi(`/api/thay-logo/videos/${v.id}/${duoi}`, { method: "POST" });
      if (!r.ok) {
        ST.baoLoiLo(LOI_BO_QUA[r.status] || "Chưa lưu được — thử lại sau.");
        if (r.status === 409) ST.taiLai();
        return;
      }
      const luc = hoanTac ? null : Date.now() / 1000;
      T.daBoQua.set(v.id, luc); v.bo_qua_luc = luc;
      ST.veTatCa();
      await ST.taiLai();
    } catch (e) {
      if (!e || e.message !== "het_phien") ST.baoLoiLo("Chưa lưu được — kiểm tra mạng rồi thử lại.");
    } finally { dangGui = false; }
  }

  function chiTietLyDo(v) {
    const chu = T.lyDoDeHieu(v.ly_do_may);
    if (!chu) return null;
    const d = el("details", "st-chi-tiet");
    d.append(el("summary", "", "Chi tiết"), el("p", "", chu));
    return d;
  }

  // Cờ máy chủ "khoanh xong máy làm lại" bật ⇒ /videos có khoá `lam_lai` ⇒ lời theo lượt làm lại (thay-logo-sua-lam-lai.js).
  const nhacLamLai = (v) => (window.TL_LAM_LAI ? window.TL_LAM_LAI.nhacStudio(v, caCho.get(v.id) || 0) : null);

  function theCanBan(v) {
    const the = el("article", "st-viec-the");
    the.dataset.vid = String(v.id);
    const than = el("div", "st-viec-than");
    const [nhan, tone] = ST.nhanVideo(v);
    than.append(
      el("strong", "st-viec-ten", T.tenVideo(v)),
      el("span", `st-badge ${tone}`, nhan),
      el("p", "st-viec-nhac", nhacLamLai(v) || (caCho.get(v.id) > 0 ? ST.NHAC.da_khoanh : ST.nhacVideo(v))),
    );
    hoiCaCho(v);
    const ct = chiTietLyDo(v);
    if (ct) than.append(ct);

    const nutHop = el("div", "st-viec-nut");
    const khoanh = el("button", "btn st-nut-khoanh", "Khoanh"); khoanh.type = "button"; khoanh.disabled = T.tat;
    khoanh.addEventListener("click", () => ST.moSua(v));
    const boQua = el("button", "btn", "Bỏ qua"); boQua.type = "button"; boQua.disabled = T.tat || dangGui;
    boQua.addEventListener("click", () => guiBoQua(v, false, boQua));
    nutHop.append(khoanh, boQua);
    the.append(biaNho(v), than, nutHop);
    return the;
  }

  function theBoQua(v) {
    const the = el("article", "st-viec-the bo-qua");
    the.dataset.vid = String(v.id);
    const than = el("div", "st-viec-than");
    const [nhan, tone] = ST.nhanVideo(v);
    than.append(el("strong", "st-viec-ten", T.tenVideo(v)), el("span", `st-badge ${tone}`, nhan));
    if (v.hong_lan > 0) than.append(el("p", "st-viec-nhac", ST.nhacVideo(v)));  // giữ gốc vì Hỏng: nói rõ lần + loại lỗi
    const nut = el("button", "btn", "Hoàn tác"); nut.type = "button"; nut.disabled = T.tat || dangGui;
    nut.addEventListener("click", () => guiBoQua(v, true, nut));
    the.append(biaNho(v), than, nut);
    return the;
  }

  function theLoi(v) {
    const the = el("article", "st-viec-the loi");
    the.dataset.vid = String(v.id);
    const than = el("div", "st-viec-than");
    const [nhan, tone] = ST.nhanVideo(v);
    than.append(
      el("strong", "st-viec-ten", T.tenVideo(v)),
      el("span", `st-badge ${tone}`, nhan),
      el("p", "st-viec-nhac", ST.nhacVideo(v)),
    );
    the.append(biaNho(v), than);
    return the;
  }

  function veViecCanBan() {
    const hop = $("st-b3"), b = ST.boDangMo();
    hop.replaceChildren();
    if (!b || hop.hidden) return;

    const ds = ST.S.videos;
    const canBan = ds.filter((v) => v.trang_thai === "cho_nguoi" && !v.bo_qua_luc);
    const daBoQua = ds.filter((v) => v.trang_thai === "cho_nguoi" && !!v.bo_qua_luc);
    const biLoi = ds.filter((v) => v.trang_thai === "loi");
    const tuQua = ds.filter((v) => v.trang_thai === "xong").length;

    const banner = el("div", "st-b3-banner" + (canBan.length ? " con" : ""));
    const chu = canBan.length
      ? `Còn ${canBan.length} việc cần bạn` + (tuQua ? ` · ${tuQua} video tự qua` : "")
      : `Đã xong việc cần bạn` + (tuQua ? ` · ${tuQua} video sẵn sàng duyệt` : "");
    banner.append(el("strong", "", chu));
    hop.append(banner);

    for (const v of canBan) hop.append(theCanBan(v));
    if (daBoQua.length) {
      hop.append(el("h3", "st-muc-nho-h", `Giữ bản gốc (${daBoQua.length})`));
      for (const v of daBoQua) hop.append(theBoQua(v));
    }
    if (biLoi.length) {
      hop.append(el("h3", "st-muc-nho-h", `Không làm được (${biLoi.length})`));
      for (const v of biLoi) hop.append(theLoi(v));
    }
    if (!canBan.length && !daBoQua.length && !biLoi.length) {
      hop.append(el("p", "muted", "Không có video nào cần bạn xử lý ở lô này."));
    }

    if (tuQua > 0) {
      const chan = el("div", "st-sticky");
      chan.append(el("span", "st-sticky-chu", `${tuQua} video đã thay xong`));
      const nut = el("button", "btn", "Xem kết quả duyệt →"); nut.type = "button";
      nut.addEventListener("click", () => ST.chonBuoc(4));
      chan.append(nut);
      hop.append(chan);
    }
  }

  ST.ve.viecCanBan = veViecCanBan;
})();
