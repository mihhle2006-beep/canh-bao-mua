// MẤT MẠNG (Tra cứu mã / Biểu đồ): lấy mạng trước, lưu bản vừa tải; mất mạng → trả bản đã lưu (trang + dữ liệu đã xem).
// 29/12/2026: máy chủ trả lỗi (404 / 5xx – trang đang triển khai, GitHub Pages trục trặc) mà tệp DỮ LIỆU đã xem trước đó → cũng trả bản đã lưu.
// 30/12/2026 MỞ NHANH: mã trang có mã bản (trang.js?v=…, bieu_do.js?…&b=…) → đã có trong máy thì dùng luôn, không tải lại; dữ liệu ít đổi
//   (danh sách mã… – ?h=dấu nội dung) cũng vậy; phông + thư viện
//   (/lib/) → dùng bản trong máy, đồng thời tải ngầm bản mới cho lần sau. Trang HTML + dữ liệu vẫn lấy mạng trước như cũ.
// Khoá = đường dẫn không kèm tham số (?t= chống đệm 5 phút, ?v= / ?ban= bản trang) → mỗi file chỉ giữ 1 bản mới nhất.
// shortcut: không giới hạn dung lượng – mỗi mã đã xem giữ 1 bản (~vài trăm KB); cần thì xoá khi quá ~300 file.
const KHO = "tra-cuu-v1", KHO_BAN = "tra-cuu-ban";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", e => e.waitUntil(self.clients.claim()));
async function dung_dau(b, ban, la_js) {                  // file mã: dấu /*ban:…*/ ở đầu; dữ liệu (?h=): băm SHA-1 nội dung nhận được
  if (la_js) return new TextDecoder().decode(b.slice(0, 40)).startsWith("/*ban:" + ban + "*/");
  return [...new Uint8Array(await crypto.subtle.digest("SHA-1", b))].map(x => x.toString(16).padStart(2, "0")).join("").startsWith(ban);
}
async function theo_ban(r, khoa, ban, la_js) {           // file có dấu bản: đúng bản trong máy → trả luôn
  const kho = await caches.open(KHO_BAN), dung = khoa + "?ban=" + ban, co = await kho.match(dung);
  if (co) return co;
  let res = null;
  try { res = await fetch(r); } catch (e) {}
  if (res && res.ok) {
    const c = res.clone();
    c.arrayBuffer().then(async b => {                    // chỉ giữ khi file đúng dấu bản (CDN trả nhầm bản cũ → không giữ)
      if (!await dung_dau(b, ban, la_js)) return;
      for (const k of await kho.keys()) if (k.url.startsWith(khoa + "?")) await kho.delete(k);
      await kho.put(dung, new Response(b, {headers: {"content-type": la_js ? "text/javascript; charset=utf-8" : "application/json"}}));
    }).catch(() => {});
    return res;
  }
  const cu = (await kho.keys()).find(k => k.url.startsWith(khoa + "?"));             // mất mạng / máy chủ lỗi: bản gần nhất còn hơn trang trắng
  return (cu && await kho.match(cu)) || await caches.match(khoa) || res || Response.error();
}
self.addEventListener("fetch", e => {
  const r = e.request, u = new URL(r.url);
  if (r.method !== "GET" || u.origin !== self.location.origin) return;
  const khoa = u.origin + u.pathname, la_js = /\.js$/.test(u.pathname), ban = (la_js ? u.searchParams.get("b") || u.searchParams.get("v") : u.searchParams.get("h")) || "";
  if (/^[0-9a-f]{10}$/.test(ban)) return e.respondWith(theo_ban(r, khoa, ban, la_js));
  const du_lieu = /\/(du_lieu|vi_mo)\//.test(u.pathname);
  const mang = () => fetch(r).then(res => {
    if (!res.ok && du_lieu) return caches.match(khoa).then(c => c || res);
    if (res.ok && res.type === "basic") { const c = res.clone(); caches.open(KHO).then(k => k.put(khoa, c)).catch(() => {}); }
    return res;
  }).catch(() => caches.match(khoa).then(c => c || Response.error()));
  if (/\/lib\//.test(u.pathname)) return e.respondWith(caches.match(khoa).then(c => { const m = mang(); if (c) { e.waitUntil(m.catch(() => {})); return c; } return m; }));
  e.respondWith(mang());
});
