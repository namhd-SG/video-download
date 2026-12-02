// B1: Tạo bộ mới — tái dùng 3 tab cũ qua window.TL_TAB_NGUON, logo read-only, chỗ lưu, POST /api/thay-logo/jobs.
(() => {
  "use strict";
  const T = window.TL, ST = window.TL_STUDIO, { $, el } = T;
  const TABS = [["bo", "Bộ tự tìm"], ["thu-vien", "Thư viện của bạn"], ["may", "Tải từ máy"], ["link", "Dán link Drive"]];
  const chon = T.nhapChon;
  let tab = "bo", thuVien = null, tim = "", dichKhac = "tao_bo", tenSua = false, dangGui = false;

  const modCua = (k) => (window.TL_TAB_NGUON || []).find((m) => m && m.id === k);
  const demMod = (k) => { const m = modCua(k); return m && typeof m.dem === "function" ? m.dem() : 0; };
  const demTV = () => (thuVien ? thuVien.filter((x) => chon.has(x.drive_file_id)).length : 0);
  function nhomGio() {
    const bo = demMod("bo"), may = demMod("may"), tv = demTV();
    return { bo, may, tv, link: Math.max(0, chon.size - bo - may - tv) };
  }

  function tenMacDinh() {
    const hn = new Date(), z = (n) => String(n).padStart(2, "0");
    const cung = (g) => { const d = new Date(g * 1000); return d.getFullYear() === hn.getFullYear() && d.getMonth() === hn.getMonth() && d.getDate() === hn.getDate(); };
    const n = (ST.S.bo || []).filter((b) => cung(b.tao_luc)).length + 1;
    return `${z(hn.getDate())}/${z(hn.getMonth() + 1)}-${n}`;
  }

  function datTab(k) {
    tab = k;
    $("tl-vung").scrollTop = 0;
    veTabs(); veVung();
  }

  function veTabs() {
    const hop = $("tl-tabs"); hop.replaceChildren();
    const g = nhomGio();
    for (const [k, ten] of TABS) {
      const b = el("button", "tl-tab"); b.type = "button"; b.setAttribute("role", "tab");
      b.dataset.tab = k; b.setAttribute("aria-selected", String(k === tab));
      b.append(ten);
      const n = k === "thu-vien" ? g.tv : k === "link" ? g.link : k === "bo" ? g.bo : g.may;
      if (n) b.append(" ", el("span", "tl-cnt", String(n)));
      b.addEventListener("click", () => datTab(k));
      hop.append(b);
    }
  }

  function veVung() {
    const m = tab === "thu-vien" ? null : modCua(tab);
    $("tl-tab-giai").textContent = tab === "thu-vien" ? "Video đã tải qua Video Desk (đã lên Drive)." : (m && m.giai) || "";
    $("tl-tim-hop").hidden = tab !== "thu-vien";
    for (const [k] of TABS) $("tl-tab-" + k).hidden = k !== tab;
    if (tab !== "thu-vien") {
      const hop = $("tl-tab-" + tab); hop.replaceChildren();
      if (m && typeof m.ve === "function") m.ve(hop, T); else hop.append(T.sapCo());
      return;
    }
    const v = $("tl-tab-thu-vien"); v.replaceChildren();
    if (thuVien === null) { v.append(el("p", "muted", "Đang tải thư viện…")); return; }
    const ds = thuVien.filter((x) => !tim || String(x.title || x.video_id || x.drive_file_id).toLowerCase().includes(tim));
    if (!ds.length) { v.append(el("p", "muted", thuVien.length ? "Không có video khớp." : "Thư viện chưa có video nào.")); return; }
    const luoi = el("div", "tl-luoi");
    for (const x of ds) {
      const the = el("label", "tl-the-v" + (chon.has(x.drive_file_id) ? " on" : ""));
      const cb = el("input"); cb.type = "checkbox"; cb.value = x.drive_file_id; cb.checked = chon.has(x.drive_file_id); cb.disabled = T.tat;
      cb.addEventListener("change", () => {
        cb.checked ? chon.add(x.drive_file_id) : chon.delete(x.drive_file_id);
        the.classList.toggle("on", cb.checked); capNhatChan();
      });
      const bia = el("span", "tl-bia", "▶");
      if (x.video_id) {
        const img = el("img"); img.alt = ""; img.src = `/thumbs/${encodeURIComponent(x.video_id)}`;
        img.addEventListener("load", () => bia.replaceChildren(img), { once: true });
      }
      the.append(cb, bia, el("span", "tl-ten-v", x.title || x.video_id || "Video"));
      luoi.append(the);
    }
    v.append(luoi);
  }

  function veDich(g) {
    const hop = $("st-dich"); hop.replaceChildren();
    const khac = g.tv + g.may + g.link;
    if (g.bo) hop.append(el("div", "muted", `↩ ${g.bo} video từ bộ tự tìm sẽ trả về bộ gốc sau khi bạn bấm Đạt.`));
    if (khac || !g.bo) {
      const hang = el("div", "st-dich-lua");
      for (const [gt, ten] of [["tao_bo", "Tạo bộ tự tìm mới"], ["drive", "Thư mục Drive riêng"]]) {
        const lb = el("label", "st-dich-o" + (dichKhac === gt ? " on" : ""));
        const r = el("input"); r.type = "radio"; r.name = "st-dich"; r.value = gt; r.checked = dichKhac === gt; r.disabled = T.tat;
        r.addEventListener("change", () => { dichKhac = gt; capNhatChan(); });
        lb.append(r, el("span", "", ten)); hang.append(lb);
      }
      hop.append(hang);
    }
  }

  function veGioTom(g) {
    const hop = $("st-gio-tom"); hop.replaceChildren();
    if (!chon.size) { hop.hidden = true; return; }
    hop.hidden = false;
    const phan = [g.bo && `Bộ tự tìm: ${g.bo}`, g.tv && `Thư viện: ${g.tv}`, g.may && `Từ máy: ${g.may}`, g.link && `Link Drive: ${g.link}`].filter(Boolean);
    hop.append(el("strong", "", `Đã chọn ${chon.size} video`), el("span", "muted", phan.join(" · ")));
    const boHet = el("button", "btn sm ghost", "Bỏ chọn hết"); boHet.type = "button";
    boHet.addEventListener("click", () => { chon.clear(); veVung(); capNhatChan(); });
    hop.append(boHet);
  }

  function capNhatChan() {
    const n = chon.size, o = $("tl-ten-bo"), g = nhomGio();
    if (!tenSua) o.value = tenMacDinh();
    $("st-b1-h").textContent = ST.S.bo.length ? "Thay logo bộ mới" : "Thay logo cho bộ video đầu tiên";
    $("st-huy-tao").hidden = !ST.S.bo.length;
    veGioTom(g); veDich(g);
    $("tl-dem").textContent = n ? `Đã chọn ${n} video` : "Chưa chọn video nào";
    $("tl-tao").textContent = dangGui ? "Đang tạo…" : "Bắt đầu thay logo";
    $("tl-tao").disabled = T.tat || dangGui || n === 0;
    veTabs();
  }

  // Câu lỗi ngắn gọn khi POST /api/thay-logo/jobs bị từ chối.
  function cauLoi(status, detail, coVaoBo) {
    if (status === 409) return typeof detail === "string" && detail && detail.length <= 120 ? detail : "Tính năng đang tắt hoặc video đã nằm trong lô khác.";
    if (status === 403) return "Không có quyền dùng video này — kiểm lại link.";
    if (status === 400 && coVaoBo) return "Video trong bộ đã đổi — tải lại danh sách.";
    if (status === 400) return "Tên bộ cần 1–80 ký tự và video hợp lệ.";
    if (status === 422) return "Dữ liệu không hợp lệ hoặc vượt giới hạn.";
    if (status === 429) return "Bạn đang có quá nhiều video chờ.";
    if (status === 503) return "Chưa nối được Drive — thử lại sau ít phút.";
    return "Chưa tạo được bộ này — thử lại sau.";
  }

  async function tao(ev) {
    ev.preventDefault(); T.loi("");
    if (dangGui) return;
    if (!chon.size) { T.loi("Chưa chọn video nào."); return; }
    const ten = $("tl-ten-bo").value.trim();
    if (!ten || ten.length > 80) { T.loi("Tên bộ cần 1–80 ký tự."); return; }
    dangGui = true; capNhatChan();
    try {
      const g = nhomGio();
      const than = { drive_file_ids: [...chon], ten_bo: ten };
      if (g.tv + g.may + g.link) than.dich_khac = dichKhac === "drive" ? "drive" : "tao_bo";
      try { for (const hook of window.TL_THAN_POST || []) hook(than, T); }
      catch (_) { T.loi("Lỗi dữ liệu trang — tải lại rồi thử lại."); return; }
      const r = await T.goi("/api/thay-logo/jobs", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(than) });
      if (!r.ok) {
        let detail = null; try { detail = (await r.json()).detail; } catch (_) { /* bỏ qua */ }
        const coVaoBo = !!(than.vao_bo && than.vao_bo.length);
        T.loi(cauLoi(r.status, detail, coVaoBo));
        document.dispatchEvent(new CustomEvent("tl-tao-luot-loi", { detail: { status: r.status, coVaoBo } }));
        return;
      }
      let jid = null;
      try { const j = await r.json(); jid = j.job_id || (j.jobs && j.jobs[0] && j.jobs[0].job_id) || j.id || null; } catch (_) { /* bỏ qua */ }
      chon.clear(); tenSua = false; veVung();
      ST.S.dangTao = false;
      if (jid) ST.S.jobId = Number(jid);
      ST.S.buocTay = null;
      await ST.taiLai();
    } catch (e) {
      if (!e || e.message !== "het_phien") T.loi("Chưa gửi được — kiểm tra mạng rồi thử lại.");
    } finally { dangGui = false; capNhatChan(); }
  }

  async function taiThuVien() {
    try {
      const r = await T.goi("/videos?limit=100");
      thuVien = r.ok ? ((await r.json()).videos || []).filter((x) => x.drive_file_id) : [];
    } catch (_) { thuVien = []; }
    if (tab === "thu-vien") veVung();
    capNhatChan();
  }

  $("tl-ten-bo").addEventListener("input", () => { tenSua = true; });
  $("tl-tim").addEventListener("input", (e) => { tim = e.target.value.trim().toLowerCase(); veVung(); });
  $("st-huy-tao").addEventListener("click", () => ST.dongTaoMoi());
  $("st-form-b1").addEventListener("submit", tao);
  T.capNhatChan = capNhatChan;

  let dangMoB1 = false, tatTruoc = false;
  ST.ve.buocChon = () => {
    const mo = !$("st-b1").hidden;
    capNhatChan();
    if (mo && (!dangMoB1 || tatTruoc !== T.tat)) veVung();
    dangMoB1 = mo; tatTruoc = T.tat;
  };
  veTabs(); veVung(); capNhatChan(); taiThuVien();
})();
