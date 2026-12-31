# -*- coding: utf-8 -*-
"""Vĩ mô theo chủ đề (thi_truong/vi_mo_kt): kỳ trước / cùng kỳ, lũy kế năm, ghi chú, nhịp kinh tế, lịch, nối CPI – không mạng."""
import numpy as np
import pandas as pd

from thi_truong import vi_mo_kt as KT

SPEC = {x[0]: x for x in KT.CHI_TIEU}


def _thang(vals, tu="2024-01-01"):
    return pd.Series(vals, index=pd.date_range(tu, periods=len(vals), freq="MS"), dtype=float)


def test_so_vn_va_nhan_ky():
    assert KT.so_vn(1234.5, 2) == "1.234,50" and KT.so_vn(None) == "–"
    assert KT.nhan_ky("2026-09-01", "Q") == "Q3/2026" and KT.nhan_ky("2026-10-01", "M") == "T10/2026"
    assert KT.nhan_ky("2026-10-01", "M", luy_ke=True) == "10T/2026" and KT.nhan_ky("2025-12-31", "Y") == "2025"


def test_chi_tieu_thang_ky_truoc_cung_ky_va_tb12():
    s = _thang([4.0 + i * 0.1 for i in range(24)])                # 2024-01 … 2025-12
    r = KT.chi_tieu(SPEC["vn_cpi_loi"], s, "nguồn", "2026-01-10")
    assert r["ky"] == "T12/2025" and r["gt"] == 6.3 and r["kt"] == 0.1 and r["ck"] == 1.2
    assert r["ghi"].startswith("Trên TB 12 tháng") and r["tot"] == -1        # lạm phát lõi tăng là xấu
    assert len(r["sp"]) == 24 and r["cu"] is False and r["kieu"] == "pt"


def test_muc_tieu_gdp_cpi():
    q = pd.Series([8.0, 9.95], index=pd.to_datetime(["2026-06-01", "2026-09-01"]))
    g = KT.chi_tieu(SPEC["vn_gdp"], q, "", "2026-11-26")
    assert g["ghi"] == "Dưới mục tiêu 10%" and g["tot"] == -1 and g["ky"] == "Q3/2026"
    c = KT.chi_tieu(SPEC["vn_cpi"], _thang([4.0, 5.09], "2026-09-01"), "", "2026-11-26")
    assert c["ghi"] == "Vượt mục tiêu 4,5%" and c["tot"] == -1


def test_luy_ke_nam_fdi():
    # cộng dồn từ đầu năm: tháng 1 tụt về đầu kỳ – kỳ trước bỏ, cùng kỳ theo tháng
    s = _thang([2.0 * m for m in range(1, 13)] + [1.5 * m for m in range(1, 11)], "2025-01-01")
    r = KT.chi_tieu(SPEC["vn_fdi"], s, "", "2026-11-26")
    assert r["ky"] == "10T/2026" and r["ck"] == round((15.0 / 20.0 - 1) * 100, 2) and r["ghi"].startswith("T10: 1,50")
    j = KT.chi_tieu(SPEC["vn_fdi"], s.loc[:"2026-01-01"], "", "2026-02-20")
    assert j["kt"] is None and j["ghi"].startswith("T1: 1,50")


def test_can_can_thuong_mai_chuoi_xuat_sieu():
    r = KT.chi_tieu(SPEC["vn_bot"], _thang([-1.0, 0.5, 1.2, 3.0]), "", "2024-05-10")
    assert r["ghi"] == "Xuất siêu · 3 tháng" and r["kieu"] == "d" and r["kt"] == 1.8


def test_chuoi_ngay_va_cung_ky():
    idx = pd.bdate_range("2024-01-01", "2026-11-25")
    s = pd.Series(np.linspace(24000, 26000, len(idx)), idx)
    r = KT.chi_tieu(SPEC["usdvnd"], s, "", "2026-11-26")
    assert r["ky"] == "25/11/2026" and r["ghi"].startswith("1 năm:") and 50 <= len(r["sp"]) <= 54
    q = s[s.index <= pd.Timestamp("2025-11-25")].iloc[-1]
    assert r["ck"] == round((s.iloc[-1] / q - 1) * 100, 2)


def test_so_cung_ky_theo_ngay():
    s = _thang([100.0 + i for i in range(30)])
    y = KT.so_cung_ky_pt(s)
    assert y.index[0] == pd.Timestamp("2025-01-01") and abs(y.iloc[0] - 12.0) < 1e-9


def test_mo_rong_cpi_noi_thang_moi_khi_kiem_khop():
    th = pd.date_range("2023-01-01", "2026-10-01", freq="MS")
    rng = np.random.default_rng(1)
    mm = pd.Series(rng.normal(0.3, 0.3, len(th)).round(2), th)
    lv = (1 + mm / 100).cumprod()
    yy_day = ((lv / lv.shift(12) - 1) * 100).dropna()
    yy = yy_day.iloc[:-1].round(2)                                 # tháng cuối chưa có (TradingView trễ 1 tháng)
    out, n, lech = KT.mo_rong_cpi(yy, mm)
    assert n == 1 and lech is not None and lech <= 0.1 and abs(out.iloc[-1] - yy_day.iloc[-1]) < 0.05
    sai = yy.copy()
    sai.iloc[-3] += 1.0                                            # nguồn lệch → không nối
    assert KT.mo_rong_cpi(sai, mm)[1] == 0


def test_nhip_muc_theo_huong():
    th = pd.date_range("2019-01-01", "2026-10-01", freq="MS")
    on = pd.Series(5.0 + np.sin(np.arange(len(th))), th)
    tang = on.copy()
    tang.iloc[-1] = 20.0                                           # lạm phát vọt → "xấu hơn nhiều"; SXCN vọt → "tốt hơn nhiều"
    kq = KT.nhip({"vn_cpi": tang, "vn_sxcn": tang})
    d = {x["k"]: x for x in kq["dong"]}
    assert len(kq["thang"]) == 18 and kq["thang"][-1] == "2026-10"
    assert d["vn_cpi"]["o"][-1] == -2 and d["vn_sxcn"]["o"][-1] == 2


def test_lich_cong_bo():
    l = KT.lich("2026-11-26", so=10)
    ten = [(x["ngay"], x["ten"]) for x in l]
    assert ("2026-12-06", "Số liệu T11/2026") in ten and ("2026-12-09", "Fed công bố lãi suất (FOMC)") in ten
    assert ("2027-01-06", "GDP Q4/2026") in ten and l == sorted(l, key=lambda x: x["ngay"])
    assert next(x for x in l if x["ngay"] == "2026-12-06")["thu"] == "CN"


def test_vua_co_so_chi_tinh_ky_moi():
    hang = [{"k": "vn_cpi", "ts": "M", "ky": "T10/2026", "ten": "Lạm phát", "gt": 5.09, "le": 2, "dv": "%"},
            {"k": "vn_sxcn", "ts": "M", "ky": "T10/2026", "ten": "SXCN", "gt": 15.0, "le": 2, "dv": "%"}]
    dem, vua = KT.vua_co_so({}, hang, "2026-11-26")
    assert vua == [] and dem["vn_cpi"]["thay"] == ""              # lần đầu không tính
    cu = {"vn_cpi": {"ky": "T9/2026", "thay": "2026-10-20"}, "vn_sxcn": {"ky": "T10/2026", "thay": "2026-11-06"}}
    dem, vua = KT.vua_co_so(cu, hang, "2026-11-26")
    assert [v["k"] for v in vua] == ["vn_cpi"] and dem["vn_cpi"]["thay"] == "2026-11-26" and vua[0]["gt"] == "5,09%"


def test_dung_kt_day_du():
    th = pd.date_range("2019-01-01", "2026-10-01", freq="MS")
    ch = {"vn_cpi": pd.Series(4.0 + 0.01 * np.arange(len(th)), th),
          "vn_bot": pd.Series(np.r_[np.full(len(th) - 1, 1e9), 7.31e9], th),
          "vn_fdi": pd.Series([d.month * 2.4e9 for d in th], th),
          "vn_gdp": pd.Series([6.0, 9.95], index=pd.to_datetime(["2025-09-01", "2026-09-01"])),
          "us_gdp": pd.Series([2.0, 2.1], index=pd.to_datetime(["2026-06-01", "2026-09-01"]))}
    kt, ls, dem = KT.dung_kt(ch, {"vn_cpi": "nguồn CPI"}, pd.Timestamp("2026-11-26"), {})
    h = {r["k"]: r for r in kt["ct"]}
    assert h["vn_bot"]["gt"] == 7.31 and h["vn_bot"]["dv"] == "tỷ USD"       # chia đơn vị
    assert kt["tq"][:2] == ["vn_gdp", "vn_cpi"] and {c["k"] for c in kt["chu_de"]} >= {"tq", "gia", "the_gioi", "hh"}
    chu = "".join(t for t, _ in kt["diem_nhan"])
    assert "Lạm phát 4,93%" in chu and "Xuất siêu 7,31 tỷ USD" in chu and "kỷ lục (số liệu từ 2019)" in chu and "GDP Q3/2026" in chu
    ch["vn_bot"].iloc[10] = 9e9                                      # có tháng lớn hơn trước đó → "lớn nhất từ T…"
    chu = "".join(t for t, _ in KT.dung_kt(ch, {}, pd.Timestamp("2026-11-26"), {})[0]["diem_nhan"])
    assert "lớn nhất từ T11/2019" in chu
    assert any(m["tieu"] == "Giá cả" for m in kt["ban_tin"]["muc"]) and set(ls) == set(h)
    assert all(ls[k][i][0] < ls[k][i + 1][0] for k in ls for i in range(len(ls[k]) - 1))


def test_hut_ky_lien_truoc_khong_so_ky_truoc():
    s = pd.Series([10.0, 12.0, 15.0], index=pd.to_datetime(["2026-07-01", "2026-08-01", "2026-10-01"]))   # hụt T9
    r = KT.chi_tieu(SPEC["vn_nsnn"], s, "", "2026-11-26")
    assert r["ky"] == "T10/2026" and r["kt"] is None
    r = KT.chi_tieu(SPEC["vn_nsnn"], s.iloc[:2], "", "2026-09-20")
    assert r["kt"] == round((12 / 10 - 1) * 100, 2)


def test_cung_ky_chinh_thuc_thay_so_tu_tinh():
    th = pd.date_range("2025-01-01", "2026-10-01", freq="MS")
    xk = pd.Series(40e9, th)
    xk.iloc[-1] = 64.67e9
    kt, _, _ = KT.dung_kt({"vn_xk": xk}, {}, pd.Timestamp("2026-11-26"), {},
                          {"vn_xk": pd.Series([51.4], index=pd.to_datetime(["2026-10-01"]))})
    r = kt["ct"][0]
    assert r["ck"] == 51.4 and r["ck_chinh"] is True                 # số Cục Thống kê công bố, không phải 61,7 tự tính
    kt, _, _ = KT.dung_kt({"vn_xk": xk}, {}, pd.Timestamp("2026-11-26"), {},
                          {"vn_xk": pd.Series([20.0], index=pd.to_datetime(["2026-09-01"]))})
    assert kt["ct"][0]["ck"] == round((64.67 / 40 - 1) * 100, 2)     # không đúng tháng → giữ số tự tính


def test_lien_ket_nguon_goc():
    assert KT.lien_ket("TradingView ECONOMICS:VNGDPYY") == "https://www.tradingview.com/symbols/ECONOMICS-VNGDPYY/"
    assert KT.lien_ket("TradingView ECONOMICS:VNEXP + 2 tháng mới: Cục Thống kê (sơ bộ)").endswith("ECONOMICS-VNEXP/")
    assert KT.lien_ket("TradingView TVC:VIX") == "https://www.tradingview.com/symbols/TVC-VIX/"
    assert KT.lien_ket("World Bank NY.GDP.MKTP.CD") == "https://data.worldbank.org/indicator/NY.GDP.MKTP.CD?locations=VN"
    assert KT.lien_ket("Cục Thống kê – báo cáo tình hình kinh tế – xã hội").startswith("https://www.nso.gov.vn/")
    assert KT.lien_ket("Yahoo VND=X") == "https://finance.yahoo.com/quote/VND=X"
    assert KT.lien_ket("chính thức") == "" and KT.lien_ket("") == ""


def test_muc_tieu_theo_nam_so_lieu_va_lich_fed_nam_sau():
    """01/01/2027: mục tiêu GDP / CPI và lịch Fed ghi cứng 2026 → sang năm mới mất mốc Fed, so nhầm mục tiêu năm cũ."""
    assert set(KT.MUC_TIEU[2026]) == set(KT.MUC_TIEU[2027]) == {"vn_gdp", "vn_cpi"}
    assert KT.FOMC == sorted(KT.FOMC) and sum(f.startswith("2027") for f in KT.FOMC) == 7
    assert all(pd.Timestamp(f).weekday() == 2 for f in KT.FOMC)                      # Fed công bố thứ Tư
    ten = [(x["ngay"], x["ten"]) for x in KT.lich("2027-01-20")]
    assert ("2027-01-27", "Fed công bố lãi suất (FOMC)") in ten


def test_bo_tai_chinh_my_dau_nam_chua_co_file(monkeypatch):
    """Đầu tháng 1 trang CSV năm mới trả 404 (HTML) → bỏ qua năm đó, giữ các năm trước (trước: mất cả chuỗi)."""
    import requests
    from thi_truong import lai_suat, vi_mo_web
    nay = pd.Timestamp.today().year

    class R:
        def __init__(self, y, c):
            self.text = "<html>404</html>" if y == nay else f'Date,"3 Mo","2 Yr","10 Yr","10 YR"\n12/30/{y},4.1,3.9,4.2,1.9\n'

    def lay(u, *a, **k):
        return R(int(u.split("daily-treasury-rates.csv/")[1][:4]), u)
    monkeypatch.setattr(requests, "get", lay)
    d = lai_suat.tai_bo_tai_chinh_my(nay - 2)
    assert list(d["US_10Y"].index.year) == [nay - 2, nay - 1]

    def lay2(u, *a, **k):
        r = lay(u)
        if r.text.startswith("<"):
            raise ValueError("HTTP 404")
        return r
    monkeypatch.setattr(vi_mo_web, "_get", lay2)
    assert list(vi_mo_web.thuc_my_10n(nay - 1).index.year) == [nay - 1]


def _hop(thang, ngay, sau=""):
    return (f'<div class="row fomc-meeting" "><div class="fomc-meeting__month col-xs-5"><strong>{thang}</strong></div>'
            f'<div class="fomc-meeting__date col-xs-4">{ngay}</div><div class="col-xs-12">{sau}</div></div>')


def _trang_fed(nam, hop, ghi=""):
    return (f'<div class="panel panel-default"><div class="panel-heading"><h4><a id="1">{nam} FOMC Meetings</a></h4></div>'
            + "".join(_hop(*h) for h in hop) + f'<div class="panel-footer">* Projections. {ghi}</div></div>')


HOP_2027 = [("January", "26-27"), ("March", "16-17*"), ("April", "27-28"), ("June", "8-9*"), ("July", "27-28"), ("September", "14-15*"),
            ("October", "26-27", "Monetary Policy <em>Strategy Meeting</em>"), ("November", "16-17*")]
NOTE = "<p>Note: A two-day meeting is scheduled for January 25-26, 2028.</p>"


def test_doc_lich_fed_dung_trang_that():
    """Cấu trúc trang Fed ngày 01/01/2027. Họp chiến lược 10/2027 không quyết lãi suất → bỏ; họp 01/2028 nằm ở dòng ghi chú."""
    ds = KT.doc_lich_fed(_trang_fed(2027, HOP_2027, NOTE))
    assert ds == [f for f in KT.FOMC if f >= "2027"]                                # khớp bản nhập tay từ thông cáo Fed
    # họp tháng 1 đăng kèm văn bản "…Monetary Policy Strategy" vẫn là họp lãi suất; vắt qua 2 tháng → ngày cuối; bỏ phiếu văn bản → bỏ
    cu = KT.doc_lich_fed(_trang_fed(2024, [("January", "30-31", "Statement on Longer-Run Goals and Monetary Policy Strategy"),
                                           ("March", "19-20*"), ("Apr/May", "30-1"), ("June", "11-12*"), ("July", "30-31"),
                                           ("August", "22 (notation vote)"), ("November", "6-7"), ("December", "17-18*")]))
    assert cu == ["2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31", "2024-11-07", "2024-12-18"]


def test_doc_lich_fed_trang_hong_thi_khong_nhan():
    assert KT.doc_lich_fed("<html>maintenance</html>") == []
    assert KT.doc_lich_fed(_trang_fed(2028, HOP_2027[:3])) == []                    # mới có 3 cuộc họp → chưa tin
    assert KT.doc_lich_fed(_trang_fed(2028, [("Tháng một", "1-2")] * 8)) == []


def test_lich_fed_tu_cap_nhat_thang_ban_nhap_tay():
    """Fed dời họp / ra lịch năm mới → lịch trang thắng; trang lỗi → bản nhập tay; ngày lẻ ở ghi chú không xoá bản nhập tay năm đó."""
    moi = KT.doc_lich_fed(_trang_fed(2028, [("January", "25-26"), ("March", "21-22*"), ("May", "2-3"), ("June", "13-14*"),
                                            ("July", "25-26"), ("September", "19-20*"), ("November", "7-8"), ("December", "12-13*")]))
    g = KT.gop_lich_fed(moi)
    assert len([d for d in g if d.startswith("2028")]) == 8 and "2027-11-17" in g
    doi = [d if d != "2027-06-09" else "2027-06-16" for d in KT.FOMC if d.startswith("2027")]
    assert "2027-06-16" in KT.gop_lich_fed(doi) and "2027-06-09" not in KT.gop_lich_fed(doi)
    assert KT.gop_lich_fed([]) == KT.gop_lich_fed(None) == KT.FOMC
    ten = [x["ngay"] for x in KT.lich("2028-02-01", so=30, fomc=moi) if "Fed" in x["ten"]]
    assert ten[0] == "2028-03-22" and len(ten) == 7


def test_lich_fed_loi_mang_dung_dem(monkeypatch, tmp_path):
    from thi_truong import vi_mo_web as V
    monkeypatch.setattr(V, "DEM", str(tmp_path))
    hong = lambda: (_ for _ in ()).throw(OSError("mạng"))                           # noqa: E731
    monkeypatch.setattr(V, "tai_lich_fed", hong)
    assert V.lich_fed() == []                                                       # chưa có đệm → vi_mo_kt dùng bản nhập tay
    monkeypatch.setattr(V, "tai_lich_fed", lambda: ["2028-03-22"])
    assert V.lich_fed() == ["2028-03-22"]
    monkeypatch.setattr(V, "tai_lich_fed", hong)
    assert V.lich_fed() == ["2028-03-22"]
