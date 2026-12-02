// Màn Sửa — phần "khoanh xong thì máy làm lại" (plan 261202-1120-khoanh-chay-lai §2, §3.3, §3.7).
// CHỈ bật khi `/dai` có `ca_theo_logo` (máy chủ bật cờ THAY_LOGO_KHOANH_CHAY_LAI) VÀ video đang `cho_nguoi`; ngược lại mọi hàm
// ở đây im lặng ⇒ màn Sửa y như cũ. Luật đủ khung (≥2 khung cách ≥1 s cho MỖI logo) do máy chủ tính (`du_2_khung`, cùng hàm
// với cổng 409 của POST /lam-lai) — trang KHÔNG tự tính lại, chỉ hiện. Chữ dữ liệu vào bằng textContent. Nhãn ≤8 từ.
(() => {
  "use strict";
  const T = window.TL, { $, el } = T;
  const L = () => window.TL_LO;

  // Trạng thái lượt làm lại (`lam_lai.trang_thai` của /videos và /dai) ⇒ lời hiện. Dùng chung với Studio.
  const NHAN = {
    cho: "Đã ghi, chờ máy làm lại", dang: "Máy đang làm lại",
    xong: "Máy đã làm lại xong", truot: "Chưa làm được · logo mờ hoặc khoanh lệch",
  };
  const DA_KHOANH = "Đã khoanh · mở Khoanh để làm lại";  // có ca chờ nhưng chưa bấm Làm lại

  const bat = (S) => !!(S && S.dai && S.dai.ca_theo_logo != null && S.v.trang_thai === "cho_nguoi");
  const trangThai = (S) => (S.dai.lam_lai && S.dai.lam_lai.trang_thai) || null;
  // Máy đang giữ lượt làm lại ⇒ máy chủ từ chối thêm ca (POST /khoanh 409) ⇒ khoá nút Lưu.
  const khoa = (S) => bat(S) && ["cho", "dang"].includes(trangThai(S));

  function cacLogo(S) {  // [{so, soCa, du}] theo số logo tăng dần
    return Object.entries(S.dai.ca_theo_logo || {})
      .map(([k, x]) => ({ so: Number(k), soCa: Number(x.so_ca) || 0, du: !!x.du_2_khung }))
      .filter((l) => Number.isInteger(l.so) && l.so >= 0).sort((a, b) => a.so - b.so);
  }
  // Mở màn: tiếp tục logo còn thiếu khung 2 (nếu có), không thì logo 0.
  function khoiTao(S) {
    if (!bat(S)) return;
    const thieu = cacLogo(S).find((l) => !l.du);
    S.logoSo = thieu ? thieu.so : 0;
  }

  function khu() {
    const hop = el("div", "sua-lam-lai"); hop.id = "sua-lam-lai";
    const dang = el("p", "sua-logo-dang"); dang.id = "sua-logo-dang";
    const ds = el("ul", "sua-logo-ds"); ds.id = "sua-logo-ds";
    const hang = el("div", "sua-nut");
    const khac = el("button", "lo-nut", "Logo khác"); khac.type = "button"; khac.id = "sua-logo-khac";
    const bo = el("button", "lo-nut", "Bỏ logo này"); bo.type = "button"; bo.id = "sua-logo-bo";
    const lam = el("button", "lo-nut lo-nut-chinh", "Làm lại với chỗ đã khoanh"); lam.type = "button"; lam.id = "sua-lam-lai-nut";
    for (const b of [khac, bo, lam]) b.addEventListener("click", (e) => { if (e.detail > 0) b.blur(); });
    hang.append(khac, bo, lam);
    const lyDo = el("p", "lo-phu sua-lam-lai-ly-do"); lyDo.id = "sua-lam-lai-ly-do";
    const trang = el("p", "lo-phu"); trang.id = "sua-lam-lai-trang";
    hop.append(dang, ds, hang, lyDo, trang);
    khac.addEventListener("click", logoKhac);
    bo.addEventListener("click", boLogoRong);
    lam.addEventListener("click", lamLai);
    return hop;
  }

  // Danh sách hiện = logo đã có ca + logo đang khoanh (vừa bấm "Logo khác", chưa có ca) — logo rỗng cũng tính là CHƯA đủ.
  function cacLogoHien(S) {
    const ds = cacLogo(S);
    if (!ds.some((l) => l.so === S.logoSo)) ds.push({ so: S.logoSo, soCa: 0, du: false });
    return ds.sort((a, b) => a.so - b.so);
  }
  // Lý do chưa cho bấm "Làm lại" (chuỗi rỗng = được bấm). Dùng cho cả thuộc tính disabled lẫn dòng lý do hiện ra.
  function lyDoChuaLamLai(S) {
    if (!cacLogo(S).length) return "Chưa khoanh logo nào.";
    if (!cacLogoHien(S).every((l) => l.du)) return "Mỗi logo cần 2 khung cách ≥1 giây.";
    if (S.cho.length) return "Còn ô chưa lưu.";
    return "";
  }

  // Logo đang chọn chưa có ca nào trên máy chủ (vừa bấm "Logo khác") VÀ còn logo khác để quay về ⇒ được bỏ (chỉ ở giao diện).
  // Logo đã có khung thì KHÔNG bỏ ở màn này (ĐP-1f 02/12).
  const boDuoc = (S) => !cacLogo(S).some((l) => l.so === S.logoSo) && (S.logoSo > 0 || cacLogo(S).length > 0);

  function ve(S) {
    if (!bat(S) || !$("sua-lam-lai")) return;
    const tt = trangThai(S);
    $("sua-logo-dang").textContent = `Đang khoanh: Logo ${S.logoSo + 1}`;
    const ul = $("sua-logo-ds"); ul.replaceChildren();
    for (const l of cacLogoHien(S)) ul.append(el("li", l.du ? "sua-logo-du" : "sua-logo-thieu",
      l.du ? `Logo ${l.so + 1}: đủ 2 khung` : l.soCa ? `Logo ${l.so + 1}: thêm 1 khung cách ≥1 giây`
        : `Logo ${l.so + 1}: chưa khoanh khung nào`));
    const lam = $("sua-lam-lai-nut"), lyDo = lyDoChuaLamLai(S);
    lam.disabled = T.tat || S.dangGuiLamLai || !!lyDo || khoa(S);
    lam.title = lyDo;
    // Dòng lý do chỉ hiện khi nút khoá VÌ thiếu khung/ô chưa lưu (lượt đang chạy đã có dòng trạng thái riêng).
    $("sua-lam-lai-ly-do").textContent = lyDo && !khoa(S) ? lyDo : "";
    $("sua-logo-khac").disabled = khoa(S);
    const bo = $("sua-logo-bo");
    bo.hidden = !boDuoc(S);
    bo.disabled = khoa(S) || S.cho.length > 0;  // còn ô chưa lưu ⇒ không bỏ (ô sẽ lạc sang logo khác)
    $("sua-lam-lai-trang").textContent = tt ? NHAN[tt] || "" : "";
  }

  // Sau khi lưu ca: đọc lại /dai (nguồn duy nhất của `du_2_khung`) rồi vẽ lại.
  async function sauKhiLuu(S) {
    if (!bat(S)) return;
    try {
      const moi = await L().json(L().api(S.v.id, "dai"));
      Object.assign(S.dai, { ca_theo_logo: moi.ca_theo_logo || {}, lam_lai: moi.lam_lai || null, so_ca_cho: moi.so_ca_cho });
    } catch (e) { /* giữ số cũ; lần lưu sau đọc lại */ }
    ve(S);
  }

  function logoKhac() {
    const S = window.TL_SUA.trangThai();
    if (!bat(S)) return;
    const lon = Math.max(S.logoSo, ...cacLogo(S).map((l) => l.so));
    S.logoSo = lon + 1;
    ve(S);
  }

  // Bỏ logo rỗng: không gọi API (máy chủ chưa có gì); quay về logo còn thiếu khung, không thì logo lớn nhất đã có, không thì Logo 1.
  function boLogoRong() {
    const S = window.TL_SUA.trangThai();
    if (!bat(S) || !boDuoc(S) || khoa(S) || S.cho.length) return;
    const ds = cacLogo(S), thieu = ds.find((l) => !l.du);
    S.logoSo = thieu ? thieu.so : ds.length ? ds[ds.length - 1].so : 0;
    ve(S);
  }

  async function lamLai() {
    const S = window.TL_SUA.trangThai();
    if (!bat(S) || lyDoChuaLamLai(S) || khoa(S)) return;  // chặn kép: nút đã disabled, không gửi khi chưa đủ khung
    S.dangGuiLamLai = true; ve(S); L().baoLoi("");
    let loi = null;  // lời 409/404 của máy chủ — hiện SAU ve() để không bị xoá
    try {
      const r = await T.goi(L().api(S.v.id, "lam-lai"), { method: "POST" });
      let j = null; try { j = await r.json(); } catch (_) { j = null; }
      if (r.ok) S.dai.lam_lai = (j && j.lam_lai) || { trang_thai: "cho" };  // 202: lượt mới hoặc lượt đang chờ (idempotent)
      else if (r.status === 409) loi = (j && typeof j.detail === "string" && j.detail) || "Chưa làm lại được — kiểm lại chỗ khoanh.";
      else if (r.status === 404) loi = "Máy chưa bật làm lại.";
      else L().baoLoi("Không gửi được, thử lại.");
    } catch (e) { if (e.message !== "het_phien") L().baoLoi("Không gửi được, thử lại."); }
    S.dangGuiLamLai = false;
    window.TL_SUA.capNhat();  // khoá/mở nút Lưu theo trạng thái làm lại mới (gọi lại ve)
    if (loi) $("sua-lam-lai-trang").textContent = loi;
  }

  // Studio: lời nhắc của thẻ video "Cần bạn". Trả null khi cờ tắt (khoá `lam_lai` không có trong /videos) ⇒ Studio giữ lời cũ.
  function nhacStudio(v, soCaCho) {
    if (!v || !("lam_lai" in v)) return null;
    if (v.lam_lai && NHAN[v.lam_lai.trang_thai]) return NHAN[v.lam_lai.trang_thai];
    return soCaCho > 0 ? DA_KHOANH : null;
  }

  window.TL_LAM_LAI = { bat, khoa, khoiTao, khu, ve, sauKhiLuu, nhacStudio, NHAN };
})();
