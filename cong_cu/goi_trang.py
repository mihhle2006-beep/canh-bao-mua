# -*- coding: utf-8 -*-
"""GÓI TRANG Tra cứu mã cho nhẹ (30/12/2026): chạy ở bước "Gói trang" (bang_thi_truong.yml) SAU khi đã ghi mã bản vào index.html.

Mã nguồn vẫn là MỘT file docs/ma/index.html (dễ sửa, test đọc thẳng). Bản đưa lên web tách phần JavaScript (~570 KB) ra trang.js:
  - trang.js?v=<mã bản>: sw.js giữ trong máy, mở lại không phải tải lại; chỉ tải bản mới khi code đổi.
  - trang HTML còn ~1/6: khung trang hiện ngay, phần còn lại tải song song với dữ liệu; kiem_ban_moi() cũng chỉ tải lại phần nhỏ này.
  - đầu mỗi file .js có dấu /*ban:<mã bản>*/ → sw.js chỉ giữ khi đúng dấu (kho CDN trả nhầm bản cũ thì không bị giữ mãi).
Các tệp dữ liệu ít đổi (IT_DOI) được ghi dấu nội dung vào trang (DL_BAN): GitHub Pages đổi ETag của MỌI tệp sau mỗi lượt triển khai (15 phút) dù
nội dung y nguyên → trước đây lần nào mở cũng tải lại danh sách mã ~300 KB; giờ nội dung không đổi thì sw.js dùng bản trong máy.
trang.js không tải được → xoá bản đã giữ, tải lại trang 1 lần; vẫn hỏng → hiện nút tải lại (không để trang trắng).

Cách dùng: python cong_cu/goi_trang.py _site/ma      (không tách được → giữ nguyên trang một file, thoát mã 1)"""
import glob
import hashlib
import json
import os
import re
import sys

MO, DONG, BAN = '\n<script>\n"use strict";\n', "\n</script>\n</body>", re.compile(r'^const BAN = "([0-9a-f]{10})";\n', re.M)
KHOI = '''<script>
const BAN = "%s";
function trang_loi() {                                 // trang.js không về: thử lại 1 lần với bản mới, sau đó báo rõ
  var lan = 0; try { lan = +sessionStorage.getItem("trang_loi") || 0; sessionStorage.setItem("trang_loi", String(lan + 1)); } catch (e) { lan = 1; }
  if (!lan && navigator.onLine) { (window.caches ? caches.delete("tra-cuu-ban") : Promise.resolve()).catch(function () {}).then(function () { location.replace(location.pathname + "?v=" + Date.now() + (/[?&]nhung/.test(location.search) ? "&nhung=1" : "") + location.hash); }); return; }
  var ve = function () { document.getElementById("noi-dung").innerHTML = '<div class="trong">Chưa tải được trang. <button class="nut-tai" onclick="sessionStorage.removeItem(\\'trang_loi\\');location.reload()">Tải lại</button></div>'; };
  document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", ve) : ve();
}
</script>
<script src="trang.js?v=%s" defer fetchpriority="high" onerror="trang_loi()"></script>
'''


def tach(html):
    """index.html (đã ghi mã bản) → (html mới, nội dung trang.js, mã bản). Không đúng dạng → ValueError."""
    m = BAN.findall(html)
    if len(m) != 1 or html.count(MO) != 1 or html.count(DONG) != 1:
        raise ValueError("index.html không đúng dạng để tách")
    ban, i, j = m[0], html.index(MO), html.index(DONG)
    if not i < j:
        raise ValueError("khối <script> chính không nằm cuối trang")
    js = html[i + len("\n<script>\n"):j] + "\n"
    if "</script" in js:
        raise ValueError("còn thẻ </script> trong phần tách")
    js = f"/*ban:{ban}*/\n" + BAN.sub("", js) + 'try { sessionStorage.removeItem("trang_loi"); } catch (e) {}\n'
    khung = html[:i] + "\n" + html[j + len("\n</script>\n"):]
    if khung.count("</title>\n") != 1:
        raise ValueError("không thấy chỗ đặt thẻ trang.js")
    return khung.replace("</title>\n", "</title>\n" + KHOI % (ban, ban), 1), js, ban      # đứng trước khối TẢI SỚM: được tải đầu tiên


IT_DOI = ("ds.json", "ds_cot.json", "quant/ds.json", "cau_truc_bctc.json", "chi_tieu.json", "du_phong.json", "su_kien.json")
TT_GOC = 'TT_TEP = "../thi_truong/du_lieu.json"'
TT_BO = ("quy", "ban_do", "tac_dong", "vni_tuan", "chien_luoc", "nganh", "khoi_ngoai", "tu_doanh", "nhom")      # trang Tra cứu không đọc


def dau_du_lieu(thu_muc):
    """{tệp: 10 ký tự đầu SHA-1 của nội dung} – sw.js băm lại đúng nội dung nhận được rồi mới giữ."""
    ra = {}
    for ten in IT_DOI:
        p = os.path.join(thu_muc, "du_lieu", ten)
        if os.path.exists(p):
            with open(p, "rb") as f:
                ra[ten] = hashlib.sha1(f.read()).hexdigest()[:10]
    return ra


def ds_cot(thu_muc):
    """ds.json {…, "ds": [{khoá: giá trị}]} → ds_cot.json {…, "cot": {khoá: [giá trị]}}: cùng nội dung, nén còn ~60%. Không có mã nào → không ghi."""
    p = os.path.join(thu_muc, "du_lieu", "ds.json")
    if not os.path.exists(p):
        return
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    ds = d.pop("ds", None)
    if not ds:
        return
    gon = lambda v: int(v) if isinstance(v, float) and v.is_integer() else v      # noqa: E731 – 150600.0 → 150600
    d["cot"] = {k: [gon(r.get(k)) for r in ds] for k in dict.fromkeys(k for r in ds for k in r)}
    with open(os.path.join(thu_muc, "du_lieu", "ds_cot.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))


def thi_truong_gon(thu_muc):
    """../thi_truong/du_lieu.json → du_lieu/thi_truong.json bỏ các phần chỉ Bảng thị trường dùng: mỗi lần mở trang nhẹ đi ~1/3. Chưa có tệp → bỏ qua."""
    p = os.path.join(thu_muc, "..", "thi_truong", "du_lieu.json")
    if not os.path.exists(p):
        return False
    with open(p, encoding="utf-8") as f:
        d = json.load(f)
    with open(os.path.join(thu_muc, "du_lieu", "thi_truong.json"), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in d.items() if k not in TT_BO}, f, ensure_ascii=False, separators=(",", ":"))
    return True


def bam_ma(thu_muc):
    """du_lieu/<loại>/<MÃ>.json → du_lieu/bam/<MÃ>.json {loại: 10 ký tự đầu SHA-1}: sw.js dùng bản trong máy khi nội dung chưa đổi."""
    goc, bam = os.path.join(thu_muc, "du_lieu"), {}
    for p in glob.glob(os.path.join(goc, "*", "*.json")):
        loai, ma = os.path.basename(os.path.dirname(p)), os.path.basename(p)[:-5]
        if loai != "bam" and re.fullmatch("[A-Z0-9]{3}", ma):
            with open(p, "rb") as f:
                bam.setdefault(ma, {})[loai] = hashlib.sha1(f.read()).hexdigest()[:10]
    os.makedirs(os.path.join(goc, "bam"), exist_ok=True)
    for ma, d in bam.items():
        with open(os.path.join(goc, "bam", ma + ".json"), "w", encoding="utf-8") as f:
            json.dump(d, f, separators=(",", ":"))


def goi(thu_muc):
    p = os.path.join(thu_muc, "index.html")
    with open(p, encoding="utf-8") as f:
        khung, js, ban = tach(f.read())
    if khung.count(" DL_BAN = {};") != 1:
        raise ValueError("không thấy chỗ ghi dấu dữ liệu")
    if khung.count(TT_GOC) != 1:
        raise ValueError("không thấy chỗ ghi tệp giá thị trường")
    ds_cot(thu_muc)
    bam_ma(thu_muc)
    khung = khung.replace(" DL_BAN = {};", f" DL_BAN = {json.dumps(dau_du_lieu(thu_muc))};")
    if thi_truong_gon(thu_muc):
        khung = khung.replace(TT_GOC, 'TT_TEP = "du_lieu/thi_truong.json"')
    for ten in ("bieu_do.js", "doc_bd.js"):
        q = os.path.join(thu_muc, ten)
        with open(q, encoding="utf-8") as f:
            nd = f.read()
        if not nd.startswith("/*ban:"):
            with open(q, "w", encoding="utf-8") as f:
                f.write(f"/*ban:{ban}*/\n" + nd)
    with open(os.path.join(thu_muc, "trang.js"), "w", encoding="utf-8") as f:
        f.write(js)
    with open(p, "w", encoding="utf-8") as f:                # ghi trang SAU cùng: có trang.js rồi mới trỏ tới
        f.write(khung)
    return len(khung.encode()), len(js.encode()), ban


if __name__ == "__main__":
    try:
        a, b, ban = goi(sys.argv[1])
    except (OSError, ValueError, IndexError) as e:
        print(f"::warning::Không tách được trang ({e}) – đưa lên bản một file như cũ")
        sys.exit(1)
    print(f"Đã tách trang bản {ban}: HTML {a // 1024} KB + trang.js {b // 1024} KB")
