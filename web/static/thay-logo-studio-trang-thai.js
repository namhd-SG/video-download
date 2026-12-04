// Trạng thái chung Studio (1 object S), poll 5s (dừng khi ẩn), bảng nhãn & lời nhắc duy nhất (≤8 từ).
(() => {
  "use strict";
  const T = window.TL, { $ } = T;
  const POLL_MS = 5000, MAY_XEM_CHAM_GIAY = 600, THEME_KEY = "videodl-theme";
  const LOI_TAI = "Chưa tải được danh sách — máy sẽ tự thử lại.";

  // Mọi nhãn hiển thị (≤8 từ, không dùng từ kỹ thuật).
  const NHAN = {
    dang_do: "Đang dò", cho_duyet: "Chờ duyệt", can_ban: "Cần bạn", giu_goc: "Giữ bản gốc",
    loi: "Không làm được", dat: "Đạt", hong: "Hỏng", cham: "Máy xem chậm",
  };
  const NHAC = {
    chua_chac: "Chưa chắc chỗ logo", khong_thay: "Không thấy logo",
    loi: "Không làm được · giữ bản gốc", cham: "Máy xem chậm",
    da_khoanh: "Đã ghi khoanh · chưa tự sửa lại",  // khoanh hiện CHỈ ghi ca (POST /khoanh), chưa có máy chạy lại (plan khoanh-chay-lai) — không hứa
  };
  const NGUON_TEN = { drive: "Thư viện", may: "Tải từ máy", link: "Link Drive", vao_bo: "Bộ tự tìm", nhieu: "Nhiều nguồn" };

  // State duy nhất ở trình duyệt — không localStorage (trừ theme).
  const S = { bo: [], jobId: null, videos: [], buocTay: null, dangTao: false, dangSua: false, taiXongDau: false };
  const ve = {};

  // Theme sáng/tối: thay nút để tránh gắn trùng listener khi nạp thay-logo-lo.js.
  const apTheme = (t) => (t === "light" || t === "dark")
    ? document.documentElement.setAttribute("data-theme", t) : document.documentElement.removeAttribute("data-theme");
  try { apTheme(localStorage.getItem(THEME_KEY)); } catch (_) { /* bỏ qua */ }
  const nutThemeCu = $("theme-toggle");
  if (nutThemeCu) {
    const nutMoi = nutThemeCu.cloneNode(true);
    nutThemeCu.replaceWith(nutMoi);
    nutMoi.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
      const next = cur === "dark" ? "light" : "dark";
      try { localStorage.setItem(THEME_KEY, next); } catch (_) { /* bỏ qua */ }
      apTheme(next);
    });
  }

  const laCham = (v) => v.trang_thai === "dang_chay" && Number(v.cap_nhat_luc) > 0 && (Date.now() / 1000 - Number(v.cap_nhat_luc) > MAY_XEM_CHAM_GIAY);
  const loCham = (ds) => (ds || []).some(laCham);

  function nhanVideo(v) {
    if (v.trang_thai === "xong") return v.danh_gia === "dat" ? [NHAN.dat, "done"] : v.danh_gia === "hong" ? [NHAN.hong, "stop"] : [NHAN.cho_duyet, "warn"];
    if (v.trang_thai === "cho_nguoi") return v.bo_qua_luc ? [NHAN.giu_goc, "mut"] : [NHAN.can_ban, "warn"];
    if (v.trang_thai === "loi") return [NHAN.loi, "stop"];
    return laCham(v) ? [NHAN.cham, "warn"] : [NHAN.dang_do, "run"];
  }
  function nhacVideo(v) {
    if (v.trang_thai === "cho_nguoi" && v.hong_lan > 0) return T.nhanHong(v) + (v.bo_qua_luc ? "" : " · khoanh chỗ còn lộ");  // vá 3: về đây vì member chấm Hỏng
    if (v.trang_thai === "cho_nguoi") return v.so_box > 0 ? NHAC.chua_chac : NHAC.khong_thay;
    if (v.trang_thai === "loi") return NHAC.loi;
    return laCham(v) ? NHAC.cham : "";
  }
  function nhanBo(b) {
    const boQua = b.bo_qua || 0, lam = b.xong + b.cho_nguoi + boQua + b.loi, dang = Math.max(0, b.tong - lam);
    if (dang > 0) return [`${NHAN.dang_do} ${lam}/${b.tong}`, "run"];
    if (b.cho_nguoi > 0) return [`${NHAN.can_ban} · ${b.cho_nguoi} video`, "warn"];
    if (b.cho_duyet > 0) return [`${NHAN.cho_duyet} · ${b.cho_duyet} video`, "warn"];
    if (b.xong === 0 && b.loi > 0) return [NHAN.loi, "stop"];
    if (b.xong === 0 && boQua > 0) return [NHAN.giu_goc, "mut"];
    return b.dat > 0 ? ["Đã lưu Drive", "done"] : ["Đã xong", "done"];
  }

  const boDangMo = () => S.bo.find((b) => b.job_id === S.jobId) || null;
  function buocMacDinh(b) {
    if (!b) return 1;
    if (Math.max(0, b.tong - b.xong - b.cho_nguoi - (b.bo_qua || 0) - b.loi) > 0) return 2;
    return b.cho_nguoi > 0 ? 3 : 4;
  }
  const buocHienTai = () => S.buocTay || buocMacDinh(boDangMo());

  function dongBoUrl(jobId) {
    const u = new URL(location.href);
    if (jobId) u.searchParams.set("luot", String(jobId)); else u.searchParams.delete("luot");
    u.searchParams.delete("sua"); u.searchParams.delete("khung");
    history.replaceState(null, "", u);
  }

  function veTrangThaiMay() {
    const pill = $("st-may-pill"), chu = $("st-may-chu"), cham = $("st-cham"), coCham = loCham(S.videos);
    const dangChay = S.bo.some((b) => (b.tong - b.xong - b.cho_nguoi - (b.bo_qua || 0) - b.loi) > 0);
    pill.classList.toggle("cham", coCham);
    chu.textContent = coCham ? NHAN.cham : dangChay ? "Máy đang chạy" : "Máy rảnh";
    cham.textContent = coCham ? `${NHAN.cham} · đang xử lý lâu hơn bình thường` : "";
    cham.hidden = !coCham;
  }

  function veTatCa() {
    const b = boDangMo(), hienB1 = !S.dangSua && (S.dangTao || !b), hienLo = !S.dangSua && !hienB1, buoc = buocHienTai();
    $("st-b1").hidden = !hienB1; $("st-lo-vung").hidden = !hienLo; $("lo-sua").hidden = !S.dangSua;
    $("st-xem-b1").hidden = !(hienLo && buoc === 1); $("st-b2").hidden = !(hienLo && buoc === 2);
    $("st-b3").hidden = !(hienLo && buoc === 3); $("st-b4").hidden = !(hienLo && buoc === 4);
    veTrangThaiMay();
    for (const f of Object.values(ve)) f();
  }

  // Poll 5s: chỉ lấy /bo + /videos của đúng lô đang mở; dừng khi tab ẩn.
  let dangTai = false, choTaiLai = false, timPoll = null;
  async function taiVideosLo(jobId) {
    let ds = [], truoc = null;
    for (let i = 0; i < 10; i++) {
      const q = new URLSearchParams({ job_id: String(jobId) });
      if (truoc) q.set("truoc_id", String(truoc));
      const r = await T.goi("/api/thay-logo/videos?" + q);
      if (!r.ok) return null;
      const d = await r.json();
      ds = ds.concat(d.videos || []); truoc = d.truoc_tiep;
      if (!d.con_nua) break;
    }
    for (const v of ds) {
      if (!v.danh_gia && T.daCham.has(v.id)) v.danh_gia = T.daCham.get(v.id);
      if (T.daBoQua.has(v.id)) v.bo_qua_luc = T.daBoQua.get(v.id);
    }
    return ds;
  }

  async function taiLai() {
    if (S.dangSua) return;
    if (dangTai) { choTaiLai = true; return; }
    dangTai = true;
    try {
      const rBo = await T.goi("/api/thay-logo/bo");
      if (!rBo.ok) { T.loiTai(LOI_TAI); return; }
      const bo = (await rBo.json()).bo || [];
      S.bo = bo; T.bo = bo;
      if (!bo.length) { S.jobId = null; S.videos = []; T.videos = []; S.dangTao = true; }
      else {
        if (!S.jobId || !bo.some((b) => b.job_id === S.jobId)) { S.jobId = bo[0].job_id; S.buocTay = null; }
        if (!S.dangTao) {
          const vd = await taiVideosLo(S.jobId);
          if (vd) { S.videos = vd; T.videos = vd; } else T.loiTai(LOI_TAI);
        }
      }
      S.taiXongDau = true; T.loiTai(""); veTatCa();
    } catch (e) {
      if (e && e.message === "het_phien") { dungPoll(); return; }
      T.loiTai(LOI_TAI);
    } finally { dangTai = false; if (choTaiLai) { choTaiLai = false; taiLai(); } }
  }

  const batPoll = () => { if (!timPoll && !document.hidden) timPoll = setInterval(taiLai, POLL_MS); };
  const dungPoll = () => { if (timPoll) { clearInterval(timPoll); timPoll = null; } };
  document.addEventListener("visibilitychange", () => { if (document.hidden) dungPoll(); else { taiLai(); batPoll(); } });

  function baoLoiLo(chu) { const e = $("lo-loi"); e.textContent = chu || ""; e.hidden = !chu; }
  function chonBo(jobId, buoc) {
    S.dangSua = false; S.dangTao = false; S.jobId = jobId; S.buocTay = buoc || null; S.videos = []; T.videos = [];
    baoLoiLo(""); dongBoUrl(jobId); veTatCa(); taiLai();
  }
  const chonBuoc = (n) => { S.buocTay = n; veTatCa(); };
  const moTaoMoi = () => { S.dangSua = false; S.dangTao = true; baoLoiLo(""); veTatCa(); };
  const dongTaoMoi = () => { if (!S.bo.length) return; S.dangTao = false; veTatCa(); taiLai(); };

  async function moSua(v) {
    baoLoiLo("");
    if (!window.TL_SUA || !window.TL_LO) { baoLoiLo("Chưa tải xong màn khoanh."); return; }
    try {
      const dai = await window.TL_LO.json(window.TL_LO.api(v.id, "dai"));
      dongBoUrl(S.jobId); S.dangSua = true; dungPoll(); veTatCa();
      await window.TL_SUA.mo(v, dai, S.jobId);
    } catch (e) {
      if (!e || e.message !== "het_phien") baoLoiLo("Chưa mở được khung khoanh cho video này.");
    }
  }

  async function kiemBat() {
    try {
      const r = await T.goi("/tinh-nang");
      if (r.ok && !(await r.json()).thay_logo_bat) { T.tat = true; $("tat").hidden = false; veTatCa(); }
    } catch (_) { /* bỏ qua */ }
  }

  window.TL_taiLai = taiLai;
  window.TL_STUDIO = {
    S, NHAN, NHAC, MAY_XEM_CHAM_GIAY, NGUON_TEN, laCham, loCham, nhanVideo, nhacVideo, nhanBo,
    buocHienTai, boDangMo, ve, veTatCa, taiLai, chonBo, chonBuoc, moTaoMoi, dongTaoMoi, moSua, baoLoiLo,
  };
  queueMicrotask(() => {
    const q = new URLSearchParams(location.search).get("luot");
    if (q && /^[1-9]\d{0,9}$/.test(q)) { S.jobId = Number(q); S.dangTao = false; }
    kiemBat(); taiLai(); batPoll();
  });
})();
