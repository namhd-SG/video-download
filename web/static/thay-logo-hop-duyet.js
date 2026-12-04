// Hộp "Chờ bạn duyệt" (trước/sau, Đạt/Hỏng) + cột phải (máy đang làm / không chắc / không làm được).
(() => {
  "use strict";
  const T = window.TL, { $, el } = T;
  const LOAI_LOI = [["sot_watermark", "Sót watermark"], ["sai_cho", "Đè sai chỗ"], ["che_phu_de", "Che phụ đề"], ["pha_noi_dung", "Phá nội dung"], ["khac", "Khác"]];
  let vi = 0, moHong = false;
  // Khung xem trước (so trước/sau, Đạt/Hỏng lớn, hàng duyệt 1–N) chỉ hiện sau khi người dùng chọn một thẻ; mặc định chỉ có lưới thẻ
  // (mock B: "Chờ bạn duyệt" = lưới thẻ có Đạt / Hỏng…). Phím ← → D H và nút ‹ › chỉ chạy khi khung đang mở, để D không chấm mù video đầu hàng.
  let daMo = false;

  // Chip tên bộ + ảnh bìa nhỏ; ảnh không tải được thì tự gỡ (không để ô vỡ).
  const chipBo = (v) => el("span", "tl-chip-bo", v.ten_bo || `Lượt #${v.job_id}`);
  function anhBia(v, cls, ngay) {
    const img = el("img", cls); img.alt = ""; img.loading = ngay ? "eager" : "lazy"; img.src = v.anh_bia;
    img.addEventListener("error", () => img.remove(), { once: true });
    return img;
  }

  // ---- Cặp ảnh trước/sau: vạch kéo (ảnh SAU hiện từ vạch sang phải), giữ Space xem bản gốc, phím [ ] nhích vạch.
  let pos = 50, giuGoc = false;
  const anhHong = new Set();  // video có ảnh trước/sau không tải được ⇒ rơi về ảnh soi, không vẽ lại ảnh vỡ
  const urlKhung = (v, ten) => `/api/thay-logo/videos/${v.id}/khung/${ten}.jpg`;
  const datVach = (cmp) => cmp.style.setProperty("--pos", (giuGoc ? 100 : pos) + "%");
  function veSoSanh(v) {
    const cmp = el("div", "tl-cmp"); cmp.id = "tl-cmp";
    const t = el("img", "tl-cmp-t"), sau = el("div", "tl-cmp-sau"), s = el("img");
    t.alt = "Trước"; s.alt = "Sau"; sau.append(s);
    for (const i of [t, s]) i.addEventListener("error", () => { if (!anhHong.has(v.id)) { anhHong.add(v.id); veDuyet(); } }, { once: true });
    t.src = urlKhung(v, "truoc"); s.src = urlKhung(v, "sau");
    const vach = el("div", "tl-cmp-vach"), num = el("div", "tl-cmp-num", "⇆"); num.setAttribute("aria-hidden", "true");
    const range = el("input"); range.type = "range"; range.min = "0"; range.max = "100"; range.value = String(pos); range.id = "tl-truot";
    range.setAttribute("aria-label", "Kéo để so trước và sau (phím [ và ])");
    range.addEventListener("input", () => { pos = Number(range.value); datVach(cmp); });
    range.addEventListener("change", () => range.blur());  // thả chuột xong trả phím ← → về việc chuyển video
    cmp.append(t, sau, el("span", "tl-cmp-nhan t", "TRƯỚC"), el("span", "tl-cmp-nhan s", "SAU"), vach, num, range);
    datVach(cmp);
    return cmp;
  }
  // Chỉ có ảnh TRƯỚC (video máy không chắc): một ảnh, không vạch.
  function veTruocDon(v) {
    const img = el("img", "tl-truoc-don"); img.alt = "Khung trước khi thay"; img.src = urlKhung(v, "truoc");
    img.addEventListener("error", () => { if (!anhHong.has(v.id)) { anhHong.add(v.id); veDuyet(); } }, { once: true });
    return img;
  }
  // Phóng to vùng logo: cắt đúng vùng `box_logo` (tỉ lệ 0–1) bằng định vị ảnh trong ô tỉ lệ 2:1, không thêm thư viện.
  function veOZoom(v, ten, nhan, cls) {
    const fig = el("figure"), o = el("div", "tl-zoom-o"), img = el("img"); img.alt = nhan; img.hidden = true;
    img.addEventListener("load", () => {
      const W = img.naturalWidth, H = img.naturalHeight, b = v.box_logo; if (!W || !H) return;
      const rong = Math.min(1, Math.max(b.w * 2.2, 0.18)), cao = Math.min(1, rong * W / H / 2);  // vùng hiển thị (tỉ lệ ảnh), ô 2:1
      const rx = Math.min(1 - rong, Math.max(0, b.x + b.w / 2 - rong / 2)), ry = Math.min(1 - cao, Math.max(0, b.y + b.h / 2 - cao / 2));
      img.style.width = (100 / rong) + "%"; img.style.left = (-rx / rong * 100) + "%"; img.style.top = (-ry / cao * 100) + "%"; img.hidden = false;
    }, { once: true });
    img.addEventListener("error", () => o.classList.add("hong"), { once: true });
    img.src = urlKhung(v, ten); o.append(img);
    const cap = el("figcaption"); cap.append(el("i", cls), nhan); fig.append(o, cap);
    return fig;
  }
  function veZoom(v) {
    const z = el("div", "tl-zoom"); z.append(veOZoom(v, "truoc", "Trước — logo cũ", "dot-t"), veOZoom(v, "sau", "Sau — logo của bạn", "dot-s"));
    const w = el("div", "tl-zoom-hop"); w.append(el("div", "tl-zoom-lbl", "Phóng to vùng logo"), z);
    return w;
  }

  const hangDuyet = () => T.locDuoc().filter((v) => T.nhomCua(v) === "cho_duyet");

  const LOI_GUI = { 403: "Bạn không đánh giá được video này.", 409: "Video này chưa thay xong nên chưa đánh giá được.", 400: "Đánh giá chưa hợp lệ — chọn lý do rồi gửi lại." };
  let dangDanhGia = false;  // đang gửi một đánh giá ⇒ phím D/H lặp và bấm nút lặp KHÔNG được gửi thêm (cùng video bị chấm hai lần)
  async function danhGia(v, body) {
    if (dangDanhGia) return;
    dangDanhGia = true; T.loi("");
    try {
      const r = await T.goi(`/api/thay-logo/videos/${v.id}/danh-gia`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (!r.ok) { T.loi(LOI_GUI[r.status] || "Chưa gửi được đánh giá. Thử lại sau ít phút."); return; }
      // Vá 3 bật ⇒ 200 {hong}: báo video đi đâu (Việc cần bạn / giữ gốc). 204 = cờ tắt, như cũ.
      if (r.status === 200) { const kq = (await r.json()) || {}; if (kq.hong) T.loi(T.chuSauHong(kq.hong)); }
      // Bỏ video khỏi hàng chờ NGAY (không đợi tải lại): `daCham` giữ kết quả để một phản hồi tải đã bay trước lúc chấm không đưa nó về.
      T.daCham.set(v.id, body.ket_qua); v.danh_gia = body.ket_qua;
      const x = T.videos.find((a) => a.id === v.id); if (x) x.danh_gia = body.ket_qua;
      moHong = false; T.veLai();
      window.TL_taiLai();
    } catch (e) {
      if (!e || e.message !== "het_phien") T.loi("Chưa gửi được đánh giá — kiểm tra mạng rồi bấm lại.");  // hết phiên đã có thông báo riêng
    } finally { dangDanhGia = false; }
  }

  // Lưới thẻ lớn (mock B): mỗi video chờ duyệt một thẻ — ảnh, tên, dòng "Lượt · nguồn → nơi nhận", nhãn "Cần soi kỹ", Đạt / Hỏng….
  // Bấm ảnh/tên ⇒ chọn thẻ đó vào khung "Soi kỹ" bên dưới (so trước/sau, phóng to, link, lý do hỏng). "Hỏng…" mở sẵn ô lý do ở khung đó
  // (cần chọn loại lỗi + ghi chú nên không gửi thẳng). Đạt gửi cùng API với nút Đạt ở khung soi.
  const SO_THE_GON = 6;  // lưới gọn hiện 6 thẻ đầu; "Xem thêm" mở hết (thẻ đang chọn nằm ngoài ⇒ mở hết để không giấu nó)
  let hienHetThe = false;
  function veLuoi(ds) {
    const wrap = el("div", "tl-luoi-hop"), luoi = el("div", "tl-luoi"); wrap.append(luoi);
    const gioiHan = hienHetThe || (daMo && vi >= SO_THE_GON) ? ds.length : SO_THE_GON;
    ds.forEach((v, i) => {
      if (i >= gioiHan) return;
      const the = el("article", "tl-the-duyet" + (T.soiKy(v) ? " soi" : "") + (daMo && i === vi ? " chon" : ""));
      const chon = () => { vi = i; moHong = false; daMo = true; veDuyet(); };
      const anh = el("button", "tl-the-anh"); anh.type = "button"; anh.setAttribute("aria-label", `Soi kỹ: ${T.tenVideo(v)}`);
      if (v.anh_bia) anh.append(anhBia(v, "", true))  // thẻ lớn ở giữa trang: tải ngay, không để ô trống chờ cuộn tới;
      anh.addEventListener("click", chon);
      const ten = el("div", "tl-the-ten"); ten.append(el("b", "", T.tenVideo(v)));
      if (T.soiKy(v)) ten.append(el("span", "chip warn", "⚠ Cần soi kỹ"));
      const b = T.bo.find((x) => x.job_id === v.job_id);
      const dong = T.dongLuot ? T.dongLuot(b) : "";
      const nut = el("div", "tl-the-nut");
      const dat = el("button", "btn sm primary tl-the-dat", "Đạt"); dat.type = "button"; dat.disabled = T.tat;
      const hong = el("button", "btn sm danger-line tl-the-hong", "Hỏng…"); hong.type = "button";
      dat.addEventListener("click", () => { if (!T.tat) danhGia(v, { ket_qua: "dat" }); });
      hong.addEventListener("click", () => { vi = i; moHong = true; daMo = true; veDuyet(); const s = $("tl-duyet").querySelector(".tl-ly-do select"); if (s) s.focus(); });
      nut.append(dat, hong);
      the.append(anh, ten, el("span", "tl-the-dong", dong || `Lượt #${v.job_id}`), nut);
      luoi.append(the);
    });
    if (coTheAn(ds)) {
      const m = el("button", "btn ghost tl-luoi-them", hienHetThe ? "Thu gọn ▴" : `Xem thêm ${ds.length - SO_THE_GON} video ▾`); m.type = "button";
      m.setAttribute("aria-expanded", String(hienHetThe));
      m.addEventListener("click", () => { hienHetThe = !hienHetThe; veDuyet(); });
      wrap.append(m);
    }
    return wrap;
  }

  // Nút "Xem thêm"/"Thu gọn": còn thẻ ngoài 6 thẻ đầu và thẻ đang chọn không nằm ngoài đó (nằm ngoài ⇒ lưới đã mở hết).
  function coTheAn(ds) { return ds.length > SO_THE_GON && !(daMo && vi >= SO_THE_GON); }

  function veDuyet() {
    const hop = $("tl-duyet"); hop.replaceChildren();
    const ds = hangDuyet();
    if (vi >= ds.length) vi = Math.max(0, ds.length - 1);
    const head = el("div", "tl-duyet-head"); head.append(el("h2", "", "Chờ bạn duyệt"), el("span", "tl-dem", !ds.length ? "0" : daMo ? `${vi + 1} / ${ds.length}` : `${ds.length} video`));
    head.append(el("span", "grow"));
    const truoc = el("button", "btn tl-nav", "‹"), sau = el("button", "btn tl-nav", "›");
    truoc.type = sau.type = "button"; truoc.setAttribute("aria-label", "Video trước"); sau.setAttribute("aria-label", "Video sau");
    truoc.disabled = sau.disabled = ds.length < 2;
    truoc.addEventListener("click", () => { vi = daMo ? (vi - 1 + ds.length) % ds.length : ds.length - 1; moHong = false; daMo = true; veDuyet(); });
    sau.addEventListener("click", () => { vi = daMo ? (vi + 1) % ds.length : 0; moHong = false; daMo = true; veDuyet(); });
    // Khối duyệt là LƯỚI thẻ (mock không có ‹ ›): ≤ 6 thẻ thì luôn hiện hết (dù 1 hay nhiều hàng, vd 3 thẻ = 2+1 ở 390) ⇒ ẩn ‹ ›.
    // > 6 thẻ ⇒ luôn hiện, kể cả khi lưới đã mở hết vì đang lướt tới thẻ 7+ (không được biến mất giữa lúc lướt).
    truoc.hidden = sau.hidden = ds.length <= SO_THE_GON;
    head.append(truoc, sau); hop.append(head);
    if (!ds.length) { if (!T.dangTaiLoc) daMo = false; hop.append(el("p", "tl-rong", T.dangTaiLoc ? "Đang tải…" : "Không có video nào chờ bạn duyệt.")); return; }
    hop.append(veLuoi(ds));
    if (!daMo) return;  // chưa chọn thẻ nào: dừng ở lưới thẻ
    const v = ds[vi];
    const body = el("div", "tl-duyet-body");
    const trai = el("div", "tl-so-sanh");
    const anhOk = !anhHong.has(v.id), coCap = !!v.co_truoc_sau && anhOk;
    if (coCap) { trai.append(veSoSanh(v), el("p", "tl-goi-y", "Kéo vạch để so · giữ Space xem bản gốc · [ ] nhích vạch")); }
    else if (v.co_truoc && anhOk) { trai.append(veTruocDon(v), el("p", "tl-goi-y", "Khung trước khi thay (chưa có bản đã thay).")); }
    else if (v.co_sheet) { const img = el("img"); img.alt = "Ảnh soi trước / sau"; img.src = `/api/thay-logo/videos/${v.id}/sheet.jpg`; trai.append(img, el("p", "tl-goi-y", "Ảnh soi ghép trước/sau của máy.")); }
    else trai.append(el("div", "tl-o-trong", "Chưa có ảnh soi"));
    const ct = el("div", "tl-chi-tiet");
    const tieu = el("div", "tl-duyet-tieu"), chu = el("div", "tl-duyet-tieu-chu");
    chu.append(chipBo(v), el("h3", "", T.tenVideo(v)));
    if (v.anh_bia) tieu.append(anhBia(v, "tl-bia-nho"));
    const dong = el("button", "btn sm ghost tl-dong-soi", "Đóng ✕"); dong.type = "button"; dong.setAttribute("aria-label", "Đóng phần xem kỹ");
    dong.addEventListener("click", () => { daMo = false; moHong = false; veDuyet(); });
    tieu.append(chu, dong); ct.append(tieu);
    const meta = el("div", "tl-meta");
    if (v.giay_xu_ly != null) meta.append(el("span", "", `máy làm ${T.phut(v.giay_xu_ly)} phút`));
    ct.append(meta);
    if (coCap && v.box_logo) ct.append(veZoom(v));
    if (v.pct_render != null) {
      const pct = Math.max(0, Math.min(100, Math.round(v.pct_render)));
      const bar = el("div", "tl-phu-bar"); const i = el("i"); i.style.width = pct + "%"; bar.append(i);
      const p = el("p", "tl-phu"); const b = el("b", "", T.phanSo(pct));
      p.append("Logo mới có ở ", b, ". Đoạn còn lại giữ hình gốc vì máy không thấy logo cũ ở đó hoặc có phụ đề/chữ chồng lên.");
      ct.append(bar, p);
    }
    if (T.soiKy(v)) { const c = el("div", "tl-canh-bao"); c.append(el("b", "", "⚠ Nên xem kỹ cả video trước khi dùng"), "Gần chỗ logo có chữ hoặc hình lạ, máy có thể đã che nhầm hoặc sót. Bấm “Xem cả video”."); ct.append(c); }
    const cham = el("div", "tl-cham");
    const dat = el("button", "btn tl-dat"); dat.type = "button"; dat.disabled = T.tat; dat.append("✓ Đạt ", el("kbd", "", "D"));
    const hong = el("button", "btn tl-hong-nut"); hong.type = "button"; hong.setAttribute("aria-expanded", String(moHong)); hong.append("✕ Hỏng ", el("kbd", "", "H"));
    cham.append(dat, hong); ct.append(cham);
    const ly = el("div", "tl-ly-do"); ly.hidden = !moHong;
    const sel = el("select"); sel.setAttribute("aria-label", "Hỏng vì");
    for (const [k, t] of LOAI_LOI) { const o = el("option", "", t); o.value = k; sel.append(o); }
    const note = el("input"); note.type = "text"; note.placeholder = "Ghi chú (giây thứ mấy…)"; note.maxLength = 2000;
    const gui = el("button", "btn danger", "Gửi đánh giá hỏng"); gui.type = "button";
    ly.append(sel, note, gui); ct.append(ly);
    dat.addEventListener("click", () => { if (!T.tat) danhGia(v, { ket_qua: "dat" }); });  // tính năng tắt: chuột bị chặn như phím D
    hong.addEventListener("click", () => { moHong = !moHong; hong.setAttribute("aria-expanded", String(moHong)); ly.hidden = !moHong; });
    gui.addEventListener("click", () => danhGia(v, { ket_qua: "hong", loai_loi: sel.value, ghi_chu: note.value }));
    const lk = el("div", "tl-link-phu");
    if (v.drive_file_id_ra) lk.append(T.linkDrive(v.drive_file_id_ra, "▶ Xem cả video đã thay"));
    try { const ng = v.nguon && JSON.parse(v.nguon), g = ng && ng.file_id; if (g && !v.da_don) lk.append(T.linkDrive(g, ng.kieu === "vao_bo" ? "Bản trong bộ" : "Bản gốc")); } catch (_) { /* nguồn không phải JSON: bỏ link gốc */ }
    ct.append(lk);
    body.append(trai, ct); hop.append(body);
    const phim = el("div", "tl-phim"); phim.append(el("span", "lbl", "Hàng duyệt"));
    ds.forEach((_, i) => { const b = el("button", "tl-phim-o", String(i + 1)); b.type = "button"; b.setAttribute("aria-current", String(i === vi)); b.addEventListener("click", () => { vi = i; moHong = false; veDuyet(); }); phim.append(b); });
    const ph = el("span", "tl-phim-keys"); ph.append(el("kbd", "", "←"), el("kbd", "", "→"), " chuyển ", el("kbd", "", "D"), " Đạt ", el("kbd", "", "H"), " Hỏng");
    phim.append(ph); hop.append(phim);
  }

  // "Bỏ qua video này (giữ bản gốc)" / "Hoàn tác": một chạm, không hỏi lại — không đụng file nào, và luôn hoàn tác được.
  // Cập nhật ngay trên trang + nhớ vào `T.daBoQua` để vòng tải đang bay dở (dữ liệu cũ) không kéo thẻ về chỗ cũ.
  const LOI_BO_QUA = { 403: "Bạn không thao tác được video này.", 409: "Video này không còn ở trạng thái máy không chắc — tải lại trang." };
  let dangBoQua = false;
  function nutBoQua(v, hoanTac) {
    const n = el("button", "btn tl-bo-qua", hoanTac ? "Hoàn tác" : "Bỏ qua video này (giữ bản gốc)"); n.type = "button";
    n.disabled = T.tat || dangBoQua;
    n.addEventListener("click", async () => {
      if (dangBoQua) return;
      dangBoQua = true; T.loi("");
      try {
        const r = await T.goi(`/api/thay-logo/videos/${v.id}/bo-qua${hoanTac ? "/hoan-tac" : ""}`, { method: "POST" });
        if (!r.ok) { T.loi(LOI_BO_QUA[r.status] || "Chưa làm được — thử lại sau ít phút."); return; }
        const moi = hoanTac ? null : Date.now() / 1000;
        T.daBoQua.set(v.id, moi); v.bo_qua_luc = moi;
        const x = T.videos.find((a) => a.id === v.id); if (x) x.bo_qua_luc = moi;
        T.veLai(); window.TL_taiLai();
      } catch (e) {
        if (!e || e.message !== "het_phien") T.loi("Chưa làm được — kiểm tra mạng rồi bấm lại.");
      } finally { dangBoQua = false; }
    });
    return n;
  }

  // Nhóm cột phải gập mặc định (chỉ tiêu đề + số); bấm tiêu đề để mở/gập. Trạng thái nhớ theo id để poll vẽ lại không gập lại.
  const moCot = new Map();
  const datMoCot = (k, bat) => {
    moCot.set(k.id, bat);
    const nut = k.querySelector(".tl-khoi-tog"), than = k.querySelector(".tl-khoi-than");
    if (nut) nut.setAttribute("aria-expanded", String(bat));
    if (than) {
      than.hidden = !bat;
      if (bat) for (const i of than.querySelectorAll("img[data-src]")) { i.src = i.dataset.src; i.removeAttribute("data-src"); }  // ảnh chỉ tải khi mở nhóm
    }
    k.classList.toggle("mo", bat);
  };
  T.moNhomCot = (id) => { const k = $(id); if (k) datMoCot(k, true); };  // nút "Xem N video máy không chắc" ở bảng lượt mở nhóm đích
  function khoiPhai(id, tieuDe, giai, nhom, dong, cls) {
    const k = $(id); k.replaceChildren(); k.className = "panel tl-khoi " + (cls || "") + (moCot.get(id) ? " mo" : "");
    const nhoms = Array.isArray(nhom) ? nhom : [nhom];  // khối "Đã chấm" gom ba nhóm (Đạt + Hỏng + Đã bỏ qua)
    const ds = T.locDuoc().filter((v) => nhoms.includes(T.nhomCua(v)));
    const h = el("h2"), tog = el("button", "tl-khoi-tog"); tog.type = "button";
    tog.setAttribute("aria-expanded", String(!!moCot.get(id)));
    tog.append(tieuDe + " ", el("span", "so", String(ds.length)), el("span", "tl-khoi-mui", "▾"));
    tog.addEventListener("click", () => datMoCot(k, !moCot.get(id)));
    h.append(tog); k.append(h);
    const than0 = el("div", "tl-khoi-than"); than0.hidden = !moCot.get(id); k.append(than0);
    than0.append(el("p", "giai", giai));
    if (!ds.length) { than0.append(el("p", "tl-rong", T.dangTaiLoc ? "Đang tải…" : "Không có video nào.")); return; }
    for (const v of ds) {
      const m = el("div", "tl-muc");
      if (v.anh_bia) m.append(anhBia(v, "tl-bia-nho"));
      const than = el("div", "tl-muc-than"); than.append(el("div", "ten", T.tenVideo(v)), chipBo(v), el("div", "tl-tt", dong(v)));
      m.append(than);
      if (nhoms.includes("da_dat") || nhoms.includes("hong")) {
        // Video đã chấm / đã bỏ qua: nhãn kết quả + mở lại được bản đã thay / bản gốc (xong rồi thì không còn ở hộp duyệt).
        const nh = T.nhomCua(v), [cls, chu] = nh === "da_dat" ? ["dat", "✓ Đạt"] : nh === "bo_qua" ? ["giu", "Đã bỏ qua"] : ["hong", "✕ Hỏng"];
        than.insertBefore(el("span", "tl-ket-qua " + cls, chu), than.children[1] || null);
        const lk = el("div", "tl-link-phu");
        if (v.drive_file_id_ra) lk.append(T.linkDrive(v.drive_file_id_ra, "▶ Xem video đã thay"));
        try { const ng = v.nguon && JSON.parse(v.nguon), g = ng && ng.file_id; if (g && !v.da_don) lk.append(T.linkDrive(g, nh === "bo_qua" ? "▶ Xem video gốc" : "Bản gốc")); } catch (_) { /* nguồn không phải JSON: bỏ link gốc */ }
        if (lk.childElementCount) than.append(lk);
        if (nh === "bo_qua") than.append(nutBoQua(v, true));
      }
      if (nhom === "khong_chac") {
        // Lối ra cho ca máy không thay gì: vì sao (lời thường) · xem video gốc · ảnh máy đã nhìn mở lớn được.
        const ly = T.lyDoDeHieu(v.ly_do_may);
        if (ly) than.append(el("p", "tl-ly-do-may", ly));
        if (v.co_truoc && !anhHong.has(v.id)) {  // ảnh trước đơn: thấy ngay máy đã nhìn chỗ nào; bấm ⇒ ảnh lớn ở tab mới
          const a = el("a", "tl-truoc-nho-link"); a.href = urlKhung(v, "truoc"); a.target = "_blank"; a.rel = "noopener";
          a.title = "Xem ảnh lớn";
          const g = el("img", "tl-truoc-nho"); g.alt = "Khung máy đã xem — bấm để xem lớn"; g.loading = "lazy"; g.src = a.href;
          g.addEventListener("error", () => { anhHong.add(v.id); a.remove(); }, { once: true });
          a.append(g); than.append(a);
        }
        const lk = el("div", "tl-link-phu");
        try { const ng = v.nguon && JSON.parse(v.nguon), g = ng && ng.file_id; if (g && !v.da_don) lk.append(T.linkDrive(g, "▶ Xem video gốc")); } catch (_) { /* nguồn không phải JSON: không có link gốc */ }
        if (lk.childElementCount) than.append(lk);
        than.append(nutBoQua(v, false));
      }
      than0.append(m);
    }
    // Nhóm đang gập: không tải ảnh nhỏ (ô ảnh lazy trong vùng ẩn không bao giờ "xong"); gán lại src khi mở.
    if (!moCot.get(id)) for (const i of than0.querySelectorAll("img")) { i.dataset.src = i.getAttribute("src"); i.removeAttribute("src"); }
  }

  T.ve.duyet = () => {
    veDuyet();
    khoiPhai("tl-dang-lam", "Máy đang làm", "Bạn không cần làm gì. Xong sẽ tự sang “Chờ bạn duyệt”.", "dang_xu_ly", (v) =>
      v.trang_thai === "cho_agy" && v.cho_agy_tu ? `Máy đang tìm chỗ logo cũ · đã ${T.phut(Date.now() / 1000 - v.cho_agy_tu)} phút` : v.trang_thai === "dang_chay" ? "Đang thay logo" : "Đang xếp hàng");
    khoiPhai("tl-khong-chac", "Máy không chắc", "Máy không tìm ra logo cũ đủ chắc nên giữ nguyên video.", "khong_chac", (v) =>
      (v.so_box > 0 ? "Máy không chắc vị trí" : "Máy không thấy logo") + " — chưa thay gì, video gốc vẫn dùng được.", "warn");
    khoiPhai("tl-khong-lam", "Không làm được", "Video gốc không bị ảnh hưởng.", "loi", (v) => T.loiText(v.loi_text), "bad");
    khoiPhai("tl-da-cham", "Đã chấm", "Video bạn đã chấm Đạt, Hỏng hoặc bỏ qua — mở lại để xem.", ["da_dat", "hong", "bo_qua"], (v) =>
      T.nhomCua(v) === "da_dat" ? "Bạn đã chấm Đạt." : T.nhomCua(v) === "bo_qua" ? "Đã bỏ qua — giữ nguyên bản gốc, không có file mới."
        : "Bạn đã chấm Hỏng — máy ghi lại để làm tốt hơn.", "da-cham");  // tiêu đề khối đã nói "video gốc không bị ảnh hưởng"
  };

  // Space giữ = xem bản gốc (nhả = trả vạch); [ ] nhích vạch 5%. CHỈ bắt khi phím đang ở HỘP DUYỆT: focus nằm trong #tl-duyet, hoặc không
  // focus ở đâu (body). Lý do chọn focus thay vì vị trí con trỏ: ô tick / Tên bộ / ô chọn ở khối nhập phía trên cũng dùng Space — con
  // trỏ rê qua hộp duyệt không được cướp phím người dùng đang gõ ở chỗ khác. Nút/liên kết giữ Space của riêng chúng.
  // Space khi không focus ở đâu (body) chỉ thuộc hộp duyệt khi hộp ĐANG HIỆN trong khung nhìn: hộp duyệt là khối thường của trang,
  // cuộn khỏi màn hình rồi mà vẫn giữ Space thì người dùng mất cuộn trang bằng Space. `[ ]` không có việc mặc định nên không cần điều kiện này.
  const hopDuyetTrongKhung = () => { const d = $("tl-duyet"); if (!d) return false; const r = d.getBoundingClientRect(); return r.bottom > 0 && r.top < window.innerHeight; };
  const laBody = (t) => t === document.body || t === document.documentElement;
  const trongHopDuyet = (t) => laBody(t) || ($("tl-duyet") && $("tl-duyet").contains(t));
  const dangNhapChu = (t) => /^(TEXTAREA|SELECT|BUTTON|A)$/.test(t.tagName || "") || (t.tagName === "INPUT" && t.type !== "range");
  const capNhatVach = () => { const c = $("tl-cmp"); if (c) { datVach(c); const r = $("tl-truot"); if (r) r.value = String(pos); } };
  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || dangNhapChu(e.target) || !trongHopDuyet(e.target) || !$("tl-cmp")) return;
    if (e.code === "Space") { if (laBody(e.target) && !hopDuyetTrongKhung()) return; e.preventDefault(); if (!giuGoc) { giuGoc = true; capNhatVach(); } }
    else if (e.code === "BracketLeft" || e.code === "BracketRight") { pos = Math.min(100, Math.max(0, pos + (e.code === "BracketRight" ? 5 : -5))); capNhatVach(); }
  });
  document.addEventListener("keyup", (e) => { if (e.code === "Space" && giuGoc) { giuGoc = false; capNhatVach(); } });
  window.addEventListener("blur", () => { if (giuGoc) { giuGoc = false; capNhatVach(); } });  // đổi cửa sổ khi đang giữ Space ⇒ không kẹt ở bản gốc

  document.addEventListener("keydown", (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey || /^(INPUT|TEXTAREA|SELECT)$/.test((e.target.tagName || ""))) return;
    const ds = hangDuyet(); if (!ds.length || !daMo) return;
    if (e.key === "ArrowRight") { vi = (vi + 1) % ds.length; moHong = false; veDuyet(); }
    else if (e.key === "ArrowLeft") { vi = (vi - 1 + ds.length) % ds.length; moHong = false; veDuyet(); }
    else if (e.key.toLowerCase() === "d" && !T.tat) danhGia(ds[vi], { ket_qua: "dat" });
    else if (e.key.toLowerCase() === "h") { moHong = true; veDuyet(); }
  });
})();
