# -*- coding: utf-8 -*-
"""KIỂM THỬ TRÌNH DUYỆT THẬT (14/11/2026): mở trang Tra cứu mã / Biểu đồ (docs/ma) và Bảng thị trường (trang_bang) trong
Chromium với dữ liệu mẫu (mã giả AAA / BBB – tests/mau_web + giá sinh bằng đúng hàm của workflow), khổ máy tính và điện
thoại → không được có lỗi JavaScript / trang trắng. Test đọc mã nguồn (test_*_web.py) không bắt được lỗi chạy thật.
Cần Node + Playwright (kiem_thu.yml cài; máy không có → bỏ qua)."""
import gzip
import json
import os
import shutil
import subprocess

import numpy as np
import pandas as pd
import pytest

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAU = os.path.join(GOC, "tests", "mau_web")
CHAY = os.path.join(GOC, "tests", "trinh_duyet_web.mjs")


def _co_playwright():
    if not shutil.which("node"):
        return False
    r = subprocess.run(["node", "-e", "require('playwright')"], capture_output=True, cwd=GOC)
    return r.returncode == 0


pytestmark = pytest.mark.skipif(not _co_playwright(), reason="cần Node + Playwright (kiem_thu.yml cài)")


def _gia(ma, gia0, n=320, seed=1):
    """Lịch sử ngày giả (price-history Vietcap) → gia/<MÃ>.json bằng tra_cuu_dn.gon_gia như workflow."""
    from thi_truong.tra_cuu_dn import gon_gia
    rng = np.random.default_rng(seed)
    ngay = pd.bdate_range(end="2026-11-13", periods=n)
    c = gia0 * np.exp(np.cumsum(rng.normal(0.0005, 0.018, n)))
    ds = []
    for d, x in zip(ngay, c):
        o = x * (1 + rng.normal(0, 0.006))
        ds.append({"tradingDate": f"{d:%Y-%m-%d}T00:00:00", "openPrice": o, "highestPrice": max(o, x) * 1.01,
                   "lowestPrice": min(o, x) * 0.99, "closePrice": x, "totalMatchVolume": int(rng.integers(1e5, 3e6)),
                   "totalValue": x * 1e6, "foreignBuyValueTotal": 2e9, "foreignSellValueTotal": 1.5e9,
                   "foreignOwnedPercentage": 0.2})
    return {**gon_gia(ds[::-1]), "cap_nhat": "2026-11-13"}


def _du_lieu_bang(tmp_path, monkeypatch):
    """du_lieu.json của Bảng thị trường dựng bằng dung.chup trên nguồn giả (như test_thi_truong)."""
    from thi_truong import dung, nguon, tinh
    from tests.test_thi_truong import MAU_VIC, _nen_phut
    n1 = _nen_phut(["2026-11-11", "2026-11-12", "2026-11-13"], [12e6, 15e6, 14e6])
    cb = {"tao_luc": "2026-11-12 19:07", "nganh": {"VIC": "Bất động sản", "AAA": "Ngân hàng"}, "ten": {"VIC": "VinGroup"},
          "vu": ["VIC", "AAA"], "td": {"VIC": ["2026-11-12", 1.6]},
          "ls": {"VIC": {"day_du": {"ngay": "2026-11-12", "c": [230000.0] * 60, "cao250": 260000.0, "thap250": 150000.0,
                                    "kl20": 1.5e6, "gt20": 350.0, "nn": [-0.1, -0.5, 0.2]}, "bo_cuoi": None}},
          "nn_san": [("2026-11-12", -65.5), ("2026-11-11", -502.2)], "td_san": [("2026-11-12", 286.8)],
          "ho_so": tinh.ho_so_thanh_khoan(n1, truoc_ngay="2026-11-13"), "vni_ngay": [["2026-11-12", 1733.02]],
          "nhom": {"VN30": ["VIC"], "HNX30": []}}
    aaa = {"listingInfo": {"symbol": "AAA", "refPrice": 10000, "ceiling": 10700, "floor": 9300, "board": "HNX",
                           "type": "STOCK", "listedShare": 1e8},
           "matchPrice": {"matchPrice": 9900, "accumulatedValue": 5000, "accumulatedVolume": 5e5}}
    monkeypatch.setattr(nguon, "nen", lambda ma, khung="ONE_MINUTE", so_nen=400, timeout=30: n1)
    monkeypatch.setattr(nguon, "chi_so", lambda ds=nguon.CHI_SO: [
        {"symbol": "VNINDEX", "price": 1740.36, "refPrice": 1733.02, "change": 7.34, "changePercent": 0.42,
         "totalValue": 9915511.4, "totalStockIncrease": 147, "totalStockDecline": 161, "totalStockNoChange": 54},
        {"symbol": "VN30", "price": 1866.08, "refPrice": 1862.07, "change": 4.01, "changePercent": 0.22,
         "totalValue": 4776040.1}])
    monkeypatch.setattr(nguon, "tat_ca_ma", lambda: [{"symbol": "VIC", "board": "HSX", "type": "STOCK"},
                                                     {"symbol": "AAA", "board": "HNX", "type": "STOCK"}])
    monkeypatch.setattr(nguon, "bang_gia", lambda ds, lo=400: [x for x in (MAU_VIC, aaa) if x["listingInfo"]["symbol"] in ds])
    monkeypatch.setattr(nguon, "tac_dong", lambda *a: {"topUp": [{"symbol": "VIC", "impact": 5.77}], "topDown": []})
    monkeypatch.setattr(nguon, "buoc_gia", lambda ma: [{"accumulatedBuyVolume": 3, "accumulatedSellVolume": 1}])
    cl = tmp_path / "chien_luoc.json"
    cl.write_text(json.dumps({"ds_mua": {"hieu_luc": "2026-11-14", "ma": [
        {"ma": "AAA", "nhom": "MUA_MOI", "tu": 9.8, "den": 10.3, "cl": 9.38, "mt1": 10.62, "mt3": 11.85, "ly_do": "MACD"}]}}),
        encoding="utf-8")
    monkeypatch.setattr(dung, "FILE_CHIEN_LUOC", str(cl))
    monkeypatch.delenv("MA_GIU_FILE", raising=False)
    ra = tmp_path / "du_lieu.json"
    dung.chup(cb, str(ra), luc=pd.Timestamp("2026-11-13 16:00"), in_tien_do=lambda *a: None)
    return ra


# ba bảng của mẫu mà trang dùng (Bộ phận → Mảng, So sánh ngành → So ngành, Định giá → Soi giá): đủ dòng để cả 5 nút cùng hiện
MAU_SHEET_QUANT = [
    {"t": "Bộ phận", "r": [
        [3, "", None, "Mảng", "2024", "2025", "9T 2026", "Cùng kỳ"], [2, "", None, "A. DOANH THU THEO MẢNG"],
        [0, "n1-", None, "   Thép", 100, 120, 90, .1], [0, "n1-", None, "   Nông nghiệp", 10, 12, 9, -.1], [1, "n1-", None, "Cộng các mảng", 110, 132, 99],
        [2, "", None, "C. LỢI NHUẬN SAU THUẾ THEO MẢNG"], [0, "n1-", None, "   Thép", 9, 12, 8], [0, "n1-", None, "   Nông nghiệp", 1, -2, 1]]},
    {"t": "So sánh ngành", "r": [
        [2, "", "C. VỊ TRÍ TRONG NGÀNH"], [3, "", None, "Mã", "Vốn hóa (tỷ đồng)", "P/E (lần)", "P/B (lần)", "ROE"],
        [1, ["", "", "n0-", "x2", "x2", "p1-"], None, "AAA", 900, 5.5, 1.1, .19], [1, ["", "", "n0-", "x2", "x2", "p1-"], None, "Trung vị ngành", 700, 6.5, .9, .1],
        [1, "p0", None, "Tốt hơn bao nhiêu phần ngành", None, .66, .27, .9], [1, "p0", None, "Điểm RẺ", .58],
        [0, ["", "", "n0-", "x2", "x2", "p1-"], None, "BBB", 700, 6.5, .9, .1], [0, ["", "", "n0-", "x2", "", "p1-"], None, "CCC", 300, 7.5, None, -.02]]},
    {"t": "Định giá", "r": [
        [2, "", "A. CHI PHÍ VỐN"], [0, "n2-", None, "Beta", .89], [1, "p1", None, "Chi phí vốn chủ sở hữu (Ke)", .122],
        [2, "", "E. THỊ GIÁ ĐANG ĐÒI HỎI ĐIỀU GÌ"], [0, "x2", None, "P/E hiện tại", 7.18], [0, "p1-", None, "Tăng trưởng thị giá đang ngầm đòi", .12],
        [2, "", "F. TỔNG HỢP"]]}]


def _quant(ra):
    """Mục Quant: file nén gzip + từ điển chữ như danh-muc ptcp/quant_web.py xuất (mã AAA; BBB chưa có bản quant)."""
    ra.mkdir()
    ky = ["2021A", "2022A", "2023A", "2024A", "2025A", "LTM 9T2026", "2026F", "2027F", "2028F", "2029F", "2030F"]
    tt = {"gt": 22957.1, "thap": 16469, "cao": 26150.7, "gia": 17800, "kl": "RẺ", "tin": "Vừa: đọc từng cách", "loi": ["CĐKT: cân đối"], "ky": ky,
          "so": [["Doanh thu thuần", "n1-", [100.5 + i for i in range(11)]], ["LNST công ty mẹ", "n1-", [10, -5, None, *range(12, 20)]],
                 ["Biên lợi nhuận gộp", "p1-", [.1] * 11], ["ROE", "p1-", [.12, -.05, None, *[.15] * 8]], ["Altman Z''", "", ["An toàn"] * 11]],
          "nhanh": [["Giá trị so với giá", .2897, "p1+", "ghi chú"], ["Kết luận", "RẺ", "n2", None]],
          "cach": [["Chiết khấu dòng tiền", 21000, 25000, 30000, 0], ["P/B", 16000, 19000, 21000, .5], ["P/E", None, 24000, None, .5], ["RNAV", None, None, None, 0]],
          "hoi": [["Lãi có thành tiền không?", "Có <b>.", "Vì sao."]], "dau": [["Lãi không thành tiền", 0, None], ["Beneish M vượt ngưỡng", 1, "Hỏi gì?"]],
          "kb": [["Năm định giá", "", ["2027F"] * 3], ["P/E mục tiêu (lần)", "x2", [5.01, 10.02, 11.29]]]}
    sh = [{"t": "KQKD", "w": [9, 60, 12, 12, 80], "r": [[4, "", "~0"], 0, [3, "", "Mã", "Chỉ tiêu", "2025A", "2026F", "Ghi chú"], [2, "", "A. DOANH THU"],
                                                       [0, ["", "", "n1-", "p1-"], "01", "~1", 100.5, .25, "~2"], [1, "i0", None, "Năm", 2025]]}]
    sh += MAU_SHEET_QUANT
    d = {"ma": "AAA", "ten": "A", "loai": "dn", "ngay": "2026-11-13", "ngay_gia": "2026-11-12", "tu": "tu_dn_0.json", "tt": tt, "sh": sh}
    (ra / "AAA.json.gz").write_bytes(gzip.compress(json.dumps(d, ensure_ascii=False).encode()))
    (ra / "tu_dn_0.json").write_text(json.dumps(["KẾT QUẢ KINH DOANH", "Doanh thu thuần", "Công thức: 01 − 02"], ensure_ascii=False), encoding="utf-8")
    (ra / "ds.json").write_text(json.dumps({"ngay": "2026-11-13", "ngay_gia": "2026-11-12", "ma": {"AAA": ["dn", 17800, 22957, 16469, 26151, "RẺ", 12, 13]}}), encoding="utf-8")


def goi_ban(thu_muc, ban="0123456789"):
    """Như bước "Gói trang": ghi mã bản vào index.html rồi tách JavaScript (cong_cu/goi_trang.py)."""
    from cong_cu import goi_trang
    p = thu_muc / "index.html"
    p.write_text(p.read_text(encoding="utf-8").replace("__BAN__", ban), encoding="utf-8")
    return goi_trang.goi(str(thu_muc))


def _site(tmp_path, monkeypatch):
    site = tmp_path / "site"
    shutil.copytree(os.path.join(GOC, "docs", "ma"), site / "ma", ignore=shutil.ignore_patterns("du_lieu"))
    dl = site / "ma" / "du_lieu"
    shutil.copytree(MAU, dl)
    (dl / "gia").mkdir()
    for ma, g0, s in (("AAA", 25000.0, 1), ("BBB", 60000.0, 2)):
        (dl / "gia" / f"{ma}.json").write_text(json.dumps(_gia(ma, g0, seed=s)), encoding="utf-8")
    _quant(dl / "quant")
    bang = _du_lieu_bang(tmp_path, monkeypatch)
    (site / "thi_truong").mkdir()
    shutil.copy(bang, site / "thi_truong" / "du_lieu.json")
    goi_ban(site / "ma")                                         # chạy đúng bản đưa lên web: ghi mã bản + tách trang.js + dấu dữ liệu ít đổi + giá thị trường bản gọn
    (site / "bang").mkdir()
    shutil.copy(os.path.join(GOC, "trang_bang", "index.html"), site / "bang" / "index.html")
    shutil.copy(bang, site / "bang" / "du_lieu.json")
    from datetime import datetime
    from tests.test_vi_mo_web import _mau
    from thi_truong import vi_mo_web
    (site / "vi_mo").mkdir()                                    # tab Vĩ mô đọc <GOC>vi_mo/du_lieu.json (GOC = "../" khi chạy cục bộ)
    vm = vi_mo_web.dung(*_mau(), bay_gio=datetime(2026, 11, 25, 22, 0, tzinfo=vi_mo_web.VN))
    (site / "vi_mo" / "hang_hoa.json").write_text(json.dumps(vm.pop("hh_chuoi")), encoding="utf-8")   # như main(): tách file
    (site / "vi_mo" / "chi_tieu.json").write_text(json.dumps(vm.pop("kt_ls")), encoding="utf-8")
    vm.pop("kt_dem")
    (site / "vi_mo" / "du_lieu.json").write_text(json.dumps(vm, ensure_ascii=False), encoding="utf-8")
    return site


TRANG = [
    "ma/index.html||cho:500",                                   # trang đầu Tra cứu mã
    "ma/index.html#AAA|#noi-dung|sk;skmo",                      # tổng quan mã: rê / chạm bong bóng → hộp; bấm CT → bảng Cổ tức
    "ma/index.html#AAA/co-tuc|.ct-luoi",                        # trang Cổ tức (thẻ tóm tắt, theo năm, điểm nhấn, lịch sử)
    "ma/index.html#AAA/co-dong|#noi-dung",
    "ma/index.html#AAA/tai-chinh|#noi-dung",
    "ma/index.html#AAA/dinh-gia|#dp-ctck",                     # tab Định giá: khối dự phóng CTCK · hệ thống · kết hợp
    "ma/index.html#AAA/dinh-gia|#dg-chung|click:.tab2 a[href$='/quant'];click:[data-qs='du-phong'];click:.ma-dau .tab a[href$='/ho-so'];click:.tab2 a[href$='/he-thong'];co:#noi-dung details summary .t",   # định giá chung → mục con → đổi nhóm
    "ma/index.html#AAA/quant|[data-qs='du-phong']|click:[data-qs='du-phong'];click:[data-qs='mang'];click:[data-qs='nganh'];click:[data-qs='soi-gia'];cho:200",   # Quant: đủ 5 mục
    "ma/index.html#AAA/quant|[data-qs='nganh']|click:[data-qs='nganh'];click:.ma-dau .tab a[href$='/ho-so'];cho:300;phim:Control+z;la:#AAA/quant;co:[data-qs='nganh'][aria-pressed='true'];"
    "phim:Control+z;co:[data-qs=''][aria-pressed='true'];phim:Control+z;la:#AAA/quant",   # Ctrl+Z: về tab trước, rồi mục con trước; hết thì đứng yên
    "bang/index.html||click:[data-tab='loc'];phim:Control+z;co:[data-tab='tq'][aria-selected='true']",
    "ma/index.html#AAA|#noi-dung|click:.ma-dau .tab a[href$='/tai-chinh'];co:.ma-dau[data-tab='tai-chinh'];click:.ma-dau .tab a[href$='/ho-so'];cho:900;co:.ma-dau[data-tab='ho-so']",   # đổi tab liên tiếp: lượt cũ không đè
    "ma/index.html#AAA|#noi-dung|phim:End;co:.ma-dinh.hien;click:.ma-dinh .tab a[href$='/ho-so'];co:.ma-dau[data-tab='ho-so'];cho:600;phim:Home;cho:300;co:.ma-dinh:not(.hien)",   # cuộn xuống: khối mã thu thành 1 hàng, bấm mục trên hàng đó được; lên đầu trang: ẩn
    "ma/index.html#AAA/tai-chinh|#noi-dung|click:#o-tim;go:cong ty mau b;phim:Enter;cho:600;la:#BBB/tai-chinh",   # tìm theo tên không dấu; mã mới giữ tab đang xem
    "ma/index.html#loc|#bang-loc|click:#bang-loc a[href='#AAA'];cho:600;co:.duyet;phim:ArrowRight;cho:500;la:#BBB/tong-quan;phim:ArrowLeft;cho:500;la:#AAA/tong-quan",   # duyệt lần lượt danh sách vừa lọc
    "ma/index.html#AAA|#noi-dung|click:.nut-ng;go:99,5;phim:Enter;co:.ng-ds [data-ng-xoa^='AAA'];phim:Escape;co:.nut-ng[aria-pressed='true']",   # nhắc giá: đặt được, chuông sáng
    "ma/index.html#BBB/quant|#noi-dung .trong",                 # mã chưa có bản quant
    "ma/index.html#AAA/lich-su|#noi-dung",
    "ma/index.html#AAA/ky-thuat|[data-ktc='xu']|click:[data-ktc='xu'];click:#kt-p-xu [data-pp]",   # Sáu trụ cột: bấm thẻ → mở đúng ngăn chi tiết, nút Phương pháp bấm được
    "ma/index.html#bieu-do/AAA||cho:800",                       # biểu đồ toàn màn hình
    "ma/index.html#loc||cho:500",
    "ma/index.html#danh-muc|#dm-mau|click:#dm-mau;cho:1500",     # Danh mục của tôi: danh mục mẫu → bảng, rủi ro, tỷ trọng gợi ý
    "bang/index.html||cho:800",                                 # Bảng thị trường
    "bang/index.html||vm",                                      # Bảng thị trường – tab Vĩ mô (chủ đề, thẻ, nhịp, bảng, biểu đồ)
]


def test_trang_web_chay_khong_loi_js(tmp_path, monkeypatch):
    site = _site(tmp_path, monkeypatch)
    r = subprocess.run(["node", CHAY, str(site), *TRANG], capture_output=True, text=True, timeout=600, cwd=GOC)
    try:
        kq = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        pytest.fail(f"không chạy được trình duyệt: {r.stderr[-1500:]}")
    lai = [x for x in r.stderr.splitlines() if x.startswith("THỬ LẠI")]
    if lai:
        import warnings
        warnings.warn(f"{len(lai)} trang quá giờ lần đầu, mở lại thì được: {lai}", stacklevel=1)
    assert len(lai) <= 3, f"quá nhiều trang phải mở lại: {lai}"           # khựng lẻ tẻ thì bỏ qua, chậm hàng loạt là trang có vấn đề
    loi = {f"{x['trang']} [{x['kho']}]": x["loi"] for x in kq if x["loi"]}
    assert not loi, "lỗi khi mở trang trong trình duyệt:\n" + json.dumps(loi, ensure_ascii=False, indent=1)
    assert len(kq) == 2 * len(TRANG)


def test_may_chu_mat_du_lieu_trang_van_hien_ban_da_xem(tmp_path, monkeypatch):
    """29/12/2026 (chủ quỹ: "để ko bị mất"): đã xem 1 lần rồi máy chủ trả 404 / 503 cho mọi tệp dữ liệu → mở lại vẫn hiện đủ như cũ; mạng chập
    chờn 1 nhịp → tự thử lại. Đối chứng: trình duyệt chưa từng xem thì không có gì để hiện (chứng tỏ máy chủ mất dữ liệu thật)."""
    site = _site(tmp_path, monkeypatch)
    r = subprocess.run(["node", os.path.join(GOC, "tests", "du_phong_web.mjs"), str(site)], capture_output=True, text=True, timeout=300, cwd=GOC)
    assert r.returncode == 0, r.stderr[-1500:]
    kq = json.loads(r.stdout.strip().splitlines()[-1])
    assert set(kq) == {"quant", "dinh_gia", "bang"}
    for ten, x in kq.items():
        assert x.get("chap", 1), f"{ten}: mạng chập chờn 1 nhịp là hỏng {x}"
        print(ten, x)
        assert x["tot"] and x["mat"] and x["mat"] > 0.95 * x["tot"], f"{ten}: máy chủ mất dữ liệu → trang trống {x}"
        assert not x["moi_tinh"], f"{ten}: đối chứng sai {x}"
