# -*- coding: utf-8 -*-
"""GÓI TRANG (30/12/2026): tách JavaScript ra trang.js lúc triển khai + sw.js giữ theo mã bản + thanh bấm ở đáy trên điện thoại."""
import hashlib
import json
import os
import re
import shutil
import subprocess

import pytest

from cong_cu import goi_trang
from tests.test_trinh_duyet_web import _co_playwright, _site, goi_ban

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = open(os.path.join(GOC, "docs", "ma", "index.html"), encoding="utf-8").read()
BAN = "0123456789"


def test_tach_giu_nguyen_ma_nguon():
    """trang.js = đúng phần <script> chính (bỏ dòng mã bản, đã nằm ở trang HTML); HTML còn nhỏ, mã bản đọc được bằng kiem_ban_moi()."""
    s = HTML.replace("__BAN__", BAN)
    khung, js, ban = goi_trang.tach(s)
    goc = s[s.index('\n<script>\n"use strict";\n') + 10:s.index("\n</script>\n</body>")] + "\n"
    assert ban == BAN and js.startswith(f"/*ban:{BAN}*/\n\"use strict\";\n")
    assert js.split("\n", 1)[1].rsplit("try { sessionStorage", 1)[0] == goc.replace(f'const BAN = "{BAN}";\n', "")
    assert re.findall(r'const BAN = "([0-9a-f]{10})"', khung) == [BAN] and f'const BAN = "{BAN}"' not in js
    assert khung.count(f'<script src="trang.js?v={BAN}" defer') == 1 and khung.index("trang.js") < khung.index("TẢI SỚM")
    assert len(khung.encode()) < 0.25 * len(s.encode()) and khung.rstrip().endswith("</body>\n</html>")


@pytest.mark.parametrize("hong", [HTML, HTML.replace("__BAN__", BAN).replace('"use strict";\n', "", 1), "<html></html>"], ids=["chua_ghi_ban", "doi_cau_truc", "trang_la"])   # không đặt tên → pytest lấy cả trang làm tên, vượt giới hạn biến môi trường
def test_khong_dung_dang_thi_giu_trang_mot_file(tmp_path, hong):
    """Chưa ghi mã bản / đổi cấu trúc trang → báo lỗi và KHÔNG đụng vào index.html (web vẫn chạy bản một file)."""
    for f in ("bieu_do.js", "doc_bd.js"):
        shutil.copy(os.path.join(GOC, "docs", "ma", f), tmp_path)
    (tmp_path / "index.html").write_text(hong, encoding="utf-8")
    r = subprocess.run(["python3", os.path.join(GOC, "cong_cu", "goi_trang.py"), str(tmp_path)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "::warning::" in r.stdout
    assert (tmp_path / "index.html").read_text(encoding="utf-8") == hong and not (tmp_path / "trang.js").exists()


def test_dau_du_lieu_doi_theo_noi_dung(tmp_path):
    """Dấu ghi vào trang = SHA-1 nội dung (sw.js băm lại để đối chiếu); tệp chưa có thì bỏ qua (trang tự tải kiểu cũ)."""
    for f in ("index.html", "bieu_do.js", "doc_bd.js"):
        shutil.copy(os.path.join(GOC, "docs", "ma", f), tmp_path)
    (tmp_path / "du_lieu").mkdir()
    (tmp_path / "du_lieu" / "ds.json").write_text('{"ds": []}', encoding="utf-8")
    goi_ban(tmp_path)
    h = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert json.loads(re.search(r" DL_BAN = (\{.*?\});", h).group(1)) == {"ds.json": hashlib.sha1(b'{"ds": []}').hexdigest()[:10]}


def test_ds_cot_giu_du_noi_dung(tmp_path):
    """ds_cot.json dựng lại (như ds_tu_cot() trên trang) = đúng ds.json; mã thiếu khoá → null; phần ngoài danh sách giữ nguyên."""
    (tmp_path / "du_lieu").mkdir()
    ds = [{"ma": "AAA", "gia": 150600.0, "pe": 12.5, "co_kh": True}, {"ma": "BBB", "gia": None, "vgm": "A"}]
    (tmp_path / "du_lieu" / "ds.json").write_text(json.dumps({"cap_nhat": "x", "ds": ds}), encoding="utf-8")
    goi_trang.ds_cot(str(tmp_path))
    d = json.loads((tmp_path / "du_lieu" / "ds_cot.json").read_text(encoding="utf-8"))
    c = d.pop("cot")
    assert d == {"cap_nhat": "x"}
    assert [{k: c[k][i] for k in c} for i in range(2)] == [{**dict.fromkeys(["ma", "gia", "pe", "co_kh", "vgm"]), **r} for r in ds]


def test_thi_truong_gon_khong_bo_phan_trang_can(tmp_path):
    """Bản gọn chỉ bỏ phần trang Tra cứu không đọc; chưa có tệp gốc → trang vẫn trỏ tệp gốc."""
    ma = "".join(open(os.path.join(GOC, "docs", "ma", f), encoding="utf-8").read() for f in ("index.html", "bieu_do.js", "doc_bd.js"))
    assert not [k for k in goi_trang.TT_BO if re.search(rf"MKT\??\.{k}\b|\bm\.{k}\b", ma)]
    (tmp_path / "ma" / "du_lieu").mkdir(parents=True)
    assert goi_trang.thi_truong_gon(str(tmp_path / "ma")) is False
    (tmp_path / "thi_truong").mkdir()
    (tmp_path / "thi_truong" / "du_lieu.json").write_text('{"cap_nhat": "x", "loc": {"cot": []}, "quy": {"a": 1}}', encoding="utf-8")
    assert goi_trang.thi_truong_gon(str(tmp_path / "ma")) is True
    assert json.loads((tmp_path / "ma" / "du_lieu" / "thi_truong.json").read_text(encoding="utf-8")) == {"cap_nhat": "x", "loc": {"cot": []}}


def test_workflow_goi_trang_co_duong_lui():
    wf = open(os.path.join(GOC, ".github", "workflows", "bang_thi_truong.yml"), encoding="utf-8").read()
    i, j = wf.index("_site/ma/index.html\n"), wf.index("python cong_cu/goi_trang.py _site/ma || echo")
    assert i < j < wf.index("actions/upload-pages-artifact")                        # ghi mã bản → tách → đăng


def test_chu_khong_nho_hon_12():
    """Chữ trên trang không dưới 12px (trừ chữ nằm trong hình SVG, co giãn theo khung hình)."""
    css = HTML[HTML.index("<style>"):HTML.index("</style>")]
    nho = [x.strip()[:80] for x in css.split("\n") if re.search(r"font-size:(?:[0-9]|1[01])(?:\.\d+)?px", x)
           and not re.match(r"\s*(\.dm-bd|\.dn-than text|\.rrg|\.dm-cg|@media \(max-width:600px\)\{\.dm-cg2)", x)]
    assert not nho, nho


@pytest.mark.skipif(not _co_playwright(), reason="cần Node + Playwright (kiem_thu.yml cài)")
def test_mo_lai_dung_ban_trong_may(tmp_path, monkeypatch):
    """Lần 2 không tải lại trang.js; code đổi → lấy bản mới; CDN trả nhầm bản cũ → không giữ; trang.js mất → tải lại 1 lần rồi báo rõ,
    không trắng trang; mất mạng → vẫn mở được. Điện thoại: thanh đáy, bảng "Thêm", "Xem thêm", không tràn ngang."""
    site = _site(tmp_path, monkeypatch)
    moi = tmp_path / "moi"
    shutil.copytree(os.path.join(GOC, "docs", "ma"), moi, ignore=shutil.ignore_patterns("du_lieu"))
    goi_ban(moi, "abcdef0123")
    r = subprocess.run(["node", os.path.join(GOC, "tests", "goi_trang_web.mjs"), str(site), str(moi)], capture_output=True, text=True, timeout=300, cwd=GOC)
    assert r.returncode == 0, r.stderr[-1500:]
    kq = json.loads(r.stdout.strip().splitlines()[-1])
    print(kq)
    # lần đầu: tải + xin lại cho sw.js giữ (Playwright chặn mạng nên tắt đệm trình duyệt → máy chủ thấy 2 lượt; trên máy thật lượt 2 lấy từ đệm)
    assert kq["lan1"] in (1, 2) and kq["lan2"] == 0, "lần 2 phải dùng trang.js trong máy"
    assert kq["ds2"] == 0, "danh sách mã không đổi nội dung thì không tải lại"
    assert kq["gia"] == [0, 1, "MOI", 1, 0], "giá từng mã: chưa đổi → bản trong máy; tệp dấu mất hoặc nội dung đổi → tải lại đúng một lần"
    assert kq["nhay"][1] < 0.05, f"Bảng thị trường nhảy khối khi số về: {kq['nhay']}"
    assert kq["ds_sai_dau"] is False, "danh sách mã không khớp dấu nội dung thì không được giữ"
    assert kq["ban_moi"] == ["abcdef0123", 1], "code đổi → phải lấy bản mới"
    assert kq["cdn_cu"] >= 1, "bản không đúng dấu thì không được giữ"
    assert kq["mat_mang"], "mất mạng vẫn phải mở được"
    assert kq["hong"]["lan_tai"] == 2 and "Tải lại" in kq["hong"]["chu"]
    assert kq["dt"] == {"them": True, "dong": True, "theo_doi": True, "xem_them": True, "bang": [10, 40, 10, 8, 30, 8], "tran": 0, "sao": True, "may_an": True}
