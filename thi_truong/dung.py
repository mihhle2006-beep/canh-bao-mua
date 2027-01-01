# -*- coding: utf-8 -*-
"""
DỰNG DỮ LIỆU bảng thị trường.
  chuan_bi(): chạy SAU PHIÊN (≈ 19h, khi nguồn đã có số cuối ngày) – danh sách mã & ngành, lịch sử ngày 260 phiên (lọc kỹ
    thuật, khối ngoại 5 / 20 phiên, KL TB20), tự doanh từng mã HOSE, khối ngoại / tự doanh cả sàn, hồ sơ thanh khoản 1'
    20 phiên, VN-Index ngày ~1,4 năm, giá dài 360 phiên mã 3 chiến lược tab Lọc mã (tỷ trọng – cach_cam)
    → cache_thi_truong/chuan_bi.json (giữ qua actions/cache).
  chup(): mỗi 5' trong phiên – chỉ số, nến 1', bảng giá mọi mã, tác động, mua / bán chủ động top GTGD → du_lieu.json
    cho trang bảng (trang_bang/index.html → repo riêng bang-thi-truong).
"""
import json
import os

import numpy as np
import pandas as pd

from . import nguon
from . import tinh

THU_MUC_CACHE = "cache_thi_truong"
FILE_CB = os.path.join(THU_MUC_CACHE, "chuan_bi.json")
FILE_RA = os.path.join("docs", "thi_truong", "du_lieu.json")
TEN_CHI_SO = {"VNINDEX": "VN-Index", "VN30": "VN30", "HNXUpcomIndex": "UPCoM-Index", "VN30F1M": "VN30F1M"}
SAN = ("HSX", "HNX", "UPCOM")
GT_UPCOM_TOI_THIEU = 0.3          # tỷ – mã UPCoM đưa vào lọc nếu GTGD phiên chuẩn bị ≥ mức này (còn lại quá kém thanh khoản)
VH_UPCOM_TOI_THIEU = 1000.0      # tỷ – mã UPCoM lớn luôn có mặt dù khớp ít (cùng mốc với Quant web). 01/01/2027: MVN vốn hoá 55.000 tỷ
                                 # khớp 0,05–0,24 tỷ / phiên nên cứ vắng; 89 mã lớn bị sót, danh sách đổi theo từng phiên
GT_DU_THANH_KHOAN = 2.0           # tỷ / phiên TB 20 phiên → "đủ thanh khoản"
SO_MA_CHU_DONG = 150              # số mã GTGD lớn nhất được tính mua / bán chủ động mỗi lần chụp
RUT_GON_NGANH = {"Hàng & Dịch vụ Công nghiệp": "Hàng & DV công nghiệp", "Dịch vụ tài chính": "DV tài chính",
                 "Điện, nước & xăng dầu khí đốt": "Điện, nước & khí đốt", "Thực phẩm và đồ uống": "Thực phẩm & đồ uống",
                 "Xây dựng và Vật liệu": "Xây dựng & VLXD", "Hàng cá nhân & Gia dụng": "Hàng cá nhân & gia dụng",
                 "Ô tô và phụ tùng": "Ô tô & phụ tùng", "Du lịch và Giải trí": "Du lịch & giải trí",
                 "Công nghệ Thông tin": "Công nghệ", "Tài nguyên Cơ bản": "Tài nguyên cơ bản"}
BIT = {"vuot_dinh52": 1, "thung_day52": 2, "len20": 4, "len50": 8, "xuong20": 16, "xuong50": 32}


def _ghi(obj, duong):
    os.makedirs(os.path.dirname(duong) or ".", exist_ok=True)
    tam = duong + ".tam"
    with open(tam, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False, default=_mac_dinh)
    os.replace(tam, duong)


def _mac_dinh(x):
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating,)):
        return float(x) if np.isfinite(x) else None
    if isinstance(x, np.bool_):
        return bool(x)
    raise TypeError(type(x))


def _r(x, n=2):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return round(v, n) if np.isfinite(v) else None


def _hoac_cu(ten, ham, cu, in_tien_do=print):
    """Phần PHỤ của dữ liệu chuẩn bị (hồ sơ thanh khoản, VN-Index ngày, khối ngoại / tự doanh cả sàn, nhóm VN30): nguồn lỗi
    (14/11/2026: nến 1' VN-Index 6.000 cây quá hạn 3 lần lúc 02:30 → cả lượt chuẩn bị hỏng, trang không triển khai) → giữ
    số lần chuẩn bị trước + cảnh báo (vàng trên Actions) thay vì làm hỏng cả lượt. Phần chính (mã, bảng giá, lịch sử) lỗi
    vẫn dừng như cũ."""
    try:
        return ham()
    except ValueError as e:
        in_tien_do(f"::warning::chuẩn bị – {ten}: {str(e)[:120]} → "
                   + ("giữ số lần chuẩn bị trước" if cu else "bỏ trống"))
        return cu


def ma_upcom(bang, vu_cu=()):
    """Mã UPCoM lên bảng: GTGD phiên ≥ GT_UPCOM_TOI_THIEU hoặc vốn hoá ≥ VH_UPCOM_TOI_THIEU. Nguồn đã xoá số phiên trước mà phiên mới
    chưa khớp (trước 9:00) → thêm lại mã UPCoM của lần chuẩn bị trước."""
    if not len(bang):
        return []
    u = bang[bang["san"] == "UPCOM"]
    co = (u["gt"] >= GT_UPCOM_TOI_THIEU) | (u["gia"] * u["cp"] / 1e9 >= VH_UPCOM_TOI_THIEU)
    if not (bang["gt"] > 0).any():
        co |= u.index.isin(list(vu_cu or ()))
    return list(u.index[co])


def chuan_bi(ra=FILE_CB, luong=8, in_tien_do=print):
    """Dữ liệu ít đổi trong ngày (gọi sau phiên / khi cache thiếu)."""
    from . import quy_web
    cu = doc_chuan_bi(ra) or {}
    quy = quy_web.lay(cu.get("quy") or quy_web.tu_trang_trien_khai(), in_tien_do)
    tat = nguon.tat_ca_ma()
    cp = [d for d in tat if d.get("type") == "STOCK" and d.get("board") in SAN]
    ten_icb = nguon.ten_nganh()
    nganh = {}
    for d in cp:
        ten = ten_icb.get(str(d.get("icbCode2") or ""), "")
        nganh[d["symbol"]] = RUT_GON_NGANH.get(ten, ten) or "Khác"
    bang = tinh.chuan_bang(nguon.bang_gia([d["symbol"] for d in cp]))
    vu = [d["symbol"] for d in cp if d["board"] in ("HSX", "HNX")]
    vu += ma_upcom(bang, cu.get("vu"))
    in_tien_do(f"chuẩn bị: {len(cp)} cổ phiếu, lọc {len(vu)} mã; tải lịch sử ngày…")
    tho = nguon.song_song(lambda m: nguon.lich_su_ngay(m, 260), vu, luong)
    ls = {}
    for m, ds in tho.items():
        a = tinh.tom_lich_su(ds)
        if a:
            ls[m] = {"day_du": a, "bo_cuoi": tinh.tom_lich_su(ds, truoc_ngay=a["ngay"])}
    ma_cl = sorted({m for c in ((chien_luoc() or {}).get("chien_luoc") or []) if c["ten"] in CACH_CHIA for m in c["ma"]})
    dai = {m: tinh.ngay_dai(ds) for m, ds in nguon.song_song(lambda m: nguon.lich_su_ngay(m, SO_PHIEN_DAI), ma_cl,
                                                            luong).items()}
    in_tien_do(f"  giá dài {len(dai)}/{len(ma_cl)} mã chiến lược lọc mã (tỷ trọng)")
    hsx = [d["symbol"] for d in cp if d["board"] == "HSX"]
    in_tien_do(f"  lịch sử {len(ls)}/{len(vu)} mã; tự doanh {len(hsx)} mã HOSE…")
    td = {}
    for m, ds in nguon.song_song(lambda m: nguon.tu_doanh_ma(m, 3), hsx, luong).items():
        x = sorted(((str(r.get("tradingDate"))[:10], (r.get("totalTradeNetValue") or 0) / 1e9) for r in ds or []),
                   reverse=True)
        if x:
            td[m] = [x[0][0], round(x[0][1], 3)]
    def vni_ngay():
        ngay = nguon.nen("VNINDEX", "ONE_DAY", SO_PHIEN_DAI)        # 52 tuần trước phiên đầu tháng (tỷ trọng Lọc mã)
        if not ngay or not ngay.get("t"):
            return []
        t = pd.to_datetime([int(float(x)) for x in ngay["t"]], unit="s") + tinh.LECH_GIO
        return [[f"{a:%Y-%m-%d}", _r(c)] for a, c in zip(t, ngay["c"])]
    cb = {"tao_luc": f"{tinh.gio_vn():%Y-%m-%d %H:%M}", "nganh": nganh,
          "ten": {d["symbol"]: d.get("organShortName") or "" for d in cp}, "vu": vu, "ls": ls, "dai": dai, "td": td,
          "nn_san": _hoac_cu("khối ngoại cả sàn", lambda: tinh.theo_ngay_cafef(
              nguon.cafef("GDKhoiNgoai", "VNINDEX", 30), "GtMua", "GtBan", "Ngay"), cu.get("nn_san"), in_tien_do),
          "td_san": _hoac_cu("tự doanh cả sàn", lambda: tinh.theo_ngay_cafef(
              nguon.cafef("GDTuDoanh", "VNINDEX", 30), "GtMua", "GtBan", "Date"), cu.get("td_san"), in_tien_do),
          "ho_so": _hoac_cu("hồ sơ thanh khoản (nến 1' VN-Index)", lambda: tinh.ho_so_thanh_khoan(
              nguon.nen("VNINDEX", "ONE_MINUTE", 6000, timeout=90), so_phien=30), cu.get("ho_so"), in_tien_do),
          "vni_ngay": _hoac_cu("VN-Index ngày", vni_ngay, cu.get("vni_ngay") or [], in_tien_do),
          "nhom": _hoac_cu("nhóm VN30", lambda: {g: nguon.nhom(g) for g in ("VN30",)},   # HNX30 ngừng 28/12/2026
                           cu.get("nhom") or {}, in_tien_do), "quy": quy}
    _ghi(cb, ra)
    in_tien_do(f"  xong: {ra} ({os.path.getsize(ra) / 1e6:.1f} MB)")
    return cb


def chua_mo_cua(out):
    """Bản chụp lúc nguồn đã xoá số phiên trước mà phiên mới chưa khớp lệnh nào (30/12/2026 07:31: cả bảng 0,00 % · 0 tỷ)."""
    v = next((x for x in (out or {}).get("chi_so") or [] if isinstance(x, dict) and x.get("ma") == "VNINDEX"), None)
    return v is not None and not v.get("gt") and not (out.get("thanh_khoan") or {}).get("khop")


def tai_trang(goc):
    """du_lieu.json ĐANG CHẠY trên trang (goc = địa chỉ thư mục thi_truong/ trên Pages). Lỗi tải / sai dạng → OSError / ValueError."""
    import urllib.request
    with urllib.request.urlopen(goc.rstrip("/") + "/du_lieu.json", timeout=60) as r:
        out = json.load(r)
    if not isinstance(out, dict) or not out.get("phien"):
        raise ValueError("du_lieu.json trên trang không hợp lệ")
    return out


def dung_lai_trang(goc, ra=FILE_RA, in_tien_do=print):
    """Lượt ĐỔI CODE ngoài giờ giao dịch (14/11/2026): thị trường đã đóng – không gọi nguồn (Vietcap gap-chart hay quá hạn
    lúc đêm, mỗi lượt chờ vài phút rồi hỏng); lấy du_lieu.json (+ quy_ls.json) ĐANG CHẠY trên trang (goc = địa chỉ thư
    mục thi_truong/ trên Pages), chỉ làm mới phần cục bộ: tín hiệu bot, mã đang giữ. Lỗi tải → OSError / ValueError."""
    import urllib.request
    goc = goc.rstrip("/") + "/"
    out = tai_trang(goc)
    if chua_mo_cua(out):
        raise ValueError("bản trên trang chụp trước giờ mở cửa (chưa có giao dịch)")
    cu = {c.get("ten"): c.get("cam") for c in ((out.get("chien_luoc") or {}).get("chien_luoc") or []) if c.get("cam")}
    out["tin_hieu"], out["danh_muc"], out["chien_luoc"] = tin_hieu_bot(), ma_dang_giu(), chien_luoc()
    for c in (out["chien_luoc"] or {}).get("chien_luoc") or []:         # cách cầm tính lúc trong phiên (cần lịch sử tuần)
        if cu.get(c["ten"]) and set(cu[c["ten"]].get("ma") or {}) == set(c["ma"]):
            c["cam"] = cu[c["ten"]]
    _ghi(out, ra)
    try:
        with urllib.request.urlopen(goc + "quy_ls.json", timeout=60) as r:
            _ghi(json.load(r), os.path.join(os.path.dirname(ra), "quy_ls.json"))
    except (OSError, ValueError):
        pass
    in_tien_do(f"Ngoài giờ giao dịch – dữ liệu thị trường phiên {out['phien']} lấy từ trang (không gọi nguồn), làm mới "
               "tín hiệu bot + mã đang giữ + chiến lược lọc mã")
    return out


def doc_chuan_bi(duong=FILE_CB):
    try:
        with open(duong, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _the_chi_so(ci, nen1, phien):
    """Thẻ chỉ số + đường trong phiên (phút từ 9:00, giá đóng cửa 1')."""
    the = []
    for x in ci:
        ma = x.get("symbol")
        df = tinh.nen_phien(nen1.get(ma), phien)
        co = bool(x.get("price"))                                    # trước giờ mở cửa nguồn trả giá 0 → lấy tham chiếu, đứng giá
        the.append({"ma": ma, "ten": TEN_CHI_SO.get(ma, ma), "gia": _r(x.get("price") or x.get("refPrice")), "tc": _r(x.get("refPrice")),
                    "td": _r(x.get("change")) if co else 0.0, "pt": _r(x.get("changePercent")) if co else 0.0,
                    "gt": _r((x.get("totalValue") or 0) / 1000, 0),
                    "tang": x.get("totalStockIncrease"), "giam": x.get("totalStockDecline"),
                    "dung": x.get("totalStockNoChange"), "tran": x.get("totalStockCeiling"),
                    "san": x.get("totalStockFloor"), **_duong(df)})
    return the


def _duong(df):
    if not len(df):
        return {"t": [], "c": []}
    phut = ((df.index - df.index.normalize()).total_seconds() / 60 - 9 * 60).astype(int)
    return {"t": phut.tolist(), "c": [_r(v) for v in df["c"]]}


def _phai_sinh(nen_f, nen_f_ngay, vn30, phien):
    """VN30F1M: giá cuối, tham chiếu = đóng cửa phiên trước (nến ngày), basis so với VN30."""
    df = tinh.nen_phien(nen_f, phien)
    cu = not len(df)
    if cu:
        df = tinh.nen_phien(nen_f)
    if not len(df):
        return None
    if cu and df.index[-1].normalize() < phien:                       # phiên mới chưa có nến → đứng ở giá đóng cửa phiên trước
        gia = float(df["c"].iloc[-1])
        return {"ma": "VN30F1M", "ten": "VN30F1M", "gia": _r(gia, 1), "tc": _r(gia, 1), "td": 0.0, "pt": 0.0,
                "basis": _r(gia - vn30, 1) if vn30 else None, "t": [], "c": []}
    tc = None
    if nen_f_ngay and nen_f_ngay.get("t"):
        t = pd.to_datetime([int(float(x)) for x in nen_f_ngay["t"]], unit="s") + tinh.LECH_GIO
        truoc = [c for a, c in zip(t, nen_f_ngay["c"]) if a.normalize() < df.index[-1].normalize()]
        tc = float(truoc[-1]) if truoc else None
    gia = float(df["c"].iloc[-1])
    return {"ma": "VN30F1M", "ten": "VN30F1M", "gia": _r(gia, 1), "tc": _r(tc, 1),
            "td": _r(gia - tc, 1) if tc else None, "pt": _r((gia / tc - 1) * 100) if tc else None,
            "basis": _r(gia - vn30, 1) if vn30 else None, **_duong(df)}


FILE_CHIEN_LUOC = "trang_thai_chien_luoc.json"


def ma_dang_giu(duong=None):
    """Mã đang giữ (CHỈ mã – không số lượng / giá vốn) cho mục 💼 của trang: workflow đọc cột "ma" danh_muc.csv (repo
    danh-muc) ra file tạm ngoài repo, đường dẫn ở biến MA_GIU_FILE (chủ quỹ 05/11/2026 chọn hiện công khai). Không có → []."""
    import re
    duong = duong or os.environ.get("MA_GIU_FILE")
    if not duong:
        return []
    try:
        with open(duong, encoding="utf-8") as f:
            ma = re.split(r"[^A-Za-z0-9]+", f.read())
    except OSError:
        return []
    return sorted({m.upper() for m in ma if re.fullmatch(r"[A-Za-z0-9]{3,8}", m or "")})
TEN_NHOM_BOT = {"MUA_MOI": "Mua mới", "VAO_NHU_MOI": "Vào như lệnh mới", "VAO_NUA": "Vào ½"}


def tin_hieu_bot(duong=None):
    """Danh sách mua CÔNG KHAI của bot (canh-bao-mua lưu sau tổng kết 15:20) → [[mã, nhóm, từ, đến, cắt lỗ, mục tiêu 1R,
    3R, lý do]] + ngày hiệu lực. Không có file → None."""
    try:
        with open(duong or FILE_CHIEN_LUOC, encoding="utf-8") as f:
            ds = (json.load(f).get("ds_mua") or {})
    except (OSError, ValueError):
        return None
    ma = [[x.get("ma"), TEN_NHOM_BOT.get(x.get("nhom"), x.get("nhom") or ""), _r(x.get("tu")), _r(x.get("den")),
           _r(x.get("cl")), _r(x.get("mt1")), _r(x.get("mt3")), x.get("ly_do") or ""] for x in ds.get("ma") or [] if x.get("ma")]
    hl = ds.get("hieu_luc")
    if hl:                                              # ghi trúng ngày nghỉ lễ → phiên mở cửa lại
        from cong_cu import ngay_nghi
        d = pd.Timestamp(hl)
        while ngay_nghi.nghi(d.to_pydatetime()):
            d += pd.Timedelta(days=1)
        hl = f"{d:%Y-%m-%d}"
    return {"hieu_luc": hl, "ma": ma} if ma else None


FILE_CL = os.path.join("thi_truong", "chien_luoc.json")   # chiến lược lọc mã kỳ gần nhất – workflow Sieu co phieu ghi mỗi quý


def chien_luoc(duong=None):
    """Chiến lược lọc mã (danh-muc bt_loc_ma, top 15, cân lại 15/2 · 5 · 8 · 11) kỳ gần nhất → {"ngay_can", "ky_sau",
    "chien_luoc": [{ten, dat, de_xuat, cagr, sut, ma: […]}…], "canslim": [{ma, diem, C, A, N, S, L}…]} cho tab Lọc mã
    (tiêu chí CANSLIM từng mã của chiến lược CANSLIM; file cũ ghi khoá "ft_canslim"; trường bảng Đánh giá cũ bị bỏ)
    (nhóm CHIẾN LƯỢC). Không có / hỏng file / không chiến lược nào có mã → None."""
    try:
        with open(duong or FILE_CL, encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not d.get("ngay_can"):
        return None
    so = lambda v: v if isinstance(v, (int, float)) and v == v else None            # noqa: E731
    cl = [{"ten": str(c["ten"]), "dat": bool(c.get("dat")), "de_xuat": bool(c.get("de_xuat")), "cagr": so(c.get("cagr")),
           "sut": so(c.get("sut")), "ma": [str(m).upper() for m in (c.get("ma") or []) if m]}
          for c in (d.get("chien_luoc") or []) if isinstance(c, dict) and c.get("ten")]
    ft = [{"ma": str(x["ma"]).upper(), "diem": int(x.get("diem") or 0), **{k: int(bool(x.get(k))) for k in "CANSL"}}
          for x in (d.get("canslim") or d.get("ft_canslim") or []) if isinstance(x, dict) and x.get("ma")]
    if not any(c["ma"] for c in cl) and not ft:
        return None
    return {"ngay_can": d["ngay_can"], "ky_sau": d.get("ky_sau"), "chien_luoc": cl, "canslim": ft}


# CÁCH CẦM tab Lọc mã (chủ quỹ duyệt 23/11/2026 – danh-muc bt_phan_bo vòng 3, run 45164965559): Bluechip / Ít đầu cơ xét lại
# PHIÊN ĐẦU MỖI THÁNG – mã có đóng cửa tuần cuối (trước phiên đầu tháng) dưới trung bình 40 tuần → phần đó để tiền mặt; VN-Index
# (phiên trước) dưới MA200 → mọi mã chỉ cầm ½.
# CÁCH CHIA (chủ quỹ duyệt 30/11/2026: "Ừ đổi cách chia đi" – danh-muc bt_cach_cam vòng 9 + 10, giữ vững ngoài mẫu 2010–12 ở
# bt_chon_ma_v13 H1b, run 46320103480). Công thức như bt_cach_cam.ty_trong: dữ liệu tới phiên TRƯỚC ngày xét; trần mỗi mã 2 × 1/N
# (≤ 2 mã không trần, phần vượt chia lại):
#   CANSLIM "Lãi ÷ rủi ro" (lai_rr) – w ∝ max(μ, 0) ÷ ATR%² (μ = TB lãi tháng của 1 · 3 · 6 · 12 tháng đã khép; ATR% = TB biên độ
#     thật 20 phiên ÷ giá; mọi μ ≤ 0 → w ∝ 1 ÷ ATR%), đặt ở phiên đầu sau ngày chọn rổ, giữ tới kỳ chọn lại (không cầm theo tháng).
#   Bluechip / Ít đầu cơ "Treynor–Black 52 tuần" (tb) – mã + phần cổ phiếu theo cách cầm trên, phần cổ phiếu chia giữa mã đang
#     cầm: w ∝ max(α, 0) ÷ σ²(e) (hồi quy lợi suất tuần vượt r_f theo VN-Index, 52 tuần đã khép trước phiên đầu tháng; < 26 tuần
#     → α 0, σ²(e) trung vị rổ; mọi α ≤ 0 → w ∝ 1 ÷ σ²(e)).
# bt = backtest 2013 → 11/2026 lịch chính sau phí (bt_cach_cam run 46167131967): cách đang dùng · chia đều cầm quý (CANSLIM:
# cùng bộ máy bt_cach_cam; Bluechip / Ít đầu cơ: bt_phan_bo vòng 3).
CACH_CHIA = {"CANSLIM": "lai_rr", "Bluechip": "tb", "Ít đầu cơ": "tb"}
CACH_CAM_CL = {"CANSLIM": {"cagr": 0.199, "sut": -0.380, "cagr_goc": 0.154, "sut_goc": -0.391},
               "Bluechip": {"cagr": 0.125, "sut": -0.142, "cagr_goc": 0.111, "sut_goc": -0.328},
               "Ít đầu cơ": {"cagr": 0.169, "sut": -0.192, "cagr_goc": 0.172, "sut_goc": -0.391}}
CACH_CAM_CU = {"Bluechip": {"cagr": 0.101, "sut": -0.122, "cagr_goc": 0.111, "sut_goc": -0.328},     # chia đều giữa mã đang
               "Ít đầu cơ": {"cagr": 0.132, "sut": -0.216, "cagr_goc": 0.172, "sut_goc": -0.391}}   # cầm (trước 30/11) – khi
TUAN_XU_HUONG, PHIEN_MA200 = 40, 200                                                              # thiếu giá dài
SO_PHIEN_DAI = 360                            # phiên giá dài mã chiến lược + VN-Index (≥ 12 tháng trước ngày chọn rổ của quý)
RF_NAM, N_ATR, THANG_DL, TUAN_TB, TUAN_TOI_THIEU_TB = 0.04, 20, (1, 3, 6, 12), 52, 26


def _tren_xu_huong(tuan, truoc=None):
    """Đóng cửa tuần cuối (nhãn thứ Sáu < truoc; None = mọi tuần) > TB TUAN_XU_HUONG tuần? Thiếu dữ liệu → None."""
    c = [v for d, v in tuan or [] if v and (truoc is None or d < truoc)][-TUAN_XU_HUONG:]
    return None if len(c) < TUAN_XU_HUONG else bool(c[-1] > sum(c) / len(c))


def _vni_tren_ma200(vni_ngay, truoc=None):
    c = [v for d, v in vni_ngay or [] if v and (truoc is None or d < truoc)][-PHIEN_MA200:]
    return None if len(c) < PHIEN_MA200 else bool(c[-1] > sum(c) / len(c))


def _tran(r, tran):
    """Tỷ trọng ∝ r (≥ 0, tổng 1), mỗi mã ≤ tran – phần vượt trần chia lại theo r (như danh-muc bt_cach_cam._tran)."""
    r = np.clip(np.nan_to_num(np.asarray(r, float), nan=0.0), 0, None)
    if r.sum() <= 0:
        return np.full(len(r), 1 / len(r))
    w, khoa = r / r.sum(), np.zeros(len(r), bool)
    if tran is None or tran * len(r) < 1 - 1e-12:
        return w
    for _ in range(len(r)):
        vuot = (w > tran + 1e-12) & ~khoa
        if not vuot.any():
            break
        khoa |= vuot
        con = 1 - tran * khoa.sum()
        tu = r * ~khoa
        w = np.where(khoa, tran, con * tu / tu.sum() if tu.sum() > 0 else con / max((~khoa).sum(), 1))
    return w


def _dien(v):
    """Thiếu / không hữu hạn / ≤ 0 → trung vị các mã có (không mã nào → 1)."""
    v = np.asarray(v, float)
    ok = np.isfinite(v) & (v > 0)
    return np.where(ok, v, np.median(v[ok]) if ok.any() else 1.0)


def _atr_pct(dong, truoc):
    """ATR% = TB true range N_ATR phiên (≥ ¾ phiên có giao dịch) ÷ đóng cửa – phiên < truoc. Thiếu → nan."""
    x = [r for r in dong or [] if r[0] < truoc]
    tr = [np.nan if i == 0 or not (r[4] or 0) > 0 else max(r[2] - r[3], abs(r[2] - x[i - 1][1]), abs(r[3] - x[i - 1][1]))
          for i, r in enumerate(x)][-N_ATR:]
    ok = [v for v in tr if np.isfinite(v)]
    return float(np.mean(ok)) / x[-1][1] if len(ok) >= max(N_ATR * 3 // 4, 2) else np.nan


def _mu(dong, truoc):
    """μ = TB lãi tháng của 1 · 3 · 6 · 12 tháng đã khép trước tháng của truoc (đóng cửa cuối tháng). Thiếu → nan."""
    cuoi = {}
    for r in dong or []:
        if r[0][:7] < truoc[:7]:
            cuoi[r[0][:7]] = r[1]
    c = [cuoi[k] for k in sorted(cuoi)]
    lai = [c[i] / c[i - 1] - 1 for i in range(1, len(c))]
    ks = [k for k in THANG_DL if k <= len(lai)]
    return float(np.mean([np.mean(lai[-k:]) for k in ks])) if ks else np.nan


def _dong_tuan(dong, truoc):
    """{thứ Sáu: đóng cửa cuối tuần} các tuần nhãn < truoc (tuần đã khép trước ngày xét)."""
    t = {}
    for r in dong or []:
        d = pd.Timestamp(r[0])
        f = f"{d + pd.Timedelta(days=(4 - d.weekday()) % 7):%Y-%m-%d}"
        if f < truoc and r[1]:
            t[f] = r[1]                                               # cũ → mới: giữ phiên mới nhất của tuần
    return t


def ty_trong_lai_rr(ds, dai, truoc):
    """CANSLIM "Lãi ÷ rủi ro" → {mã: w}; mã không có giá dài (≥ N_ATR phiên trước truoc) → None, chia giữa mã còn lại."""
    co = [m for m in ds if len([r for r in (dai.get(m) or []) if r[0] < truoc]) >= N_ATR]
    w = {m: None for m in ds}
    if not co:
        return w
    n = len(co)
    tran = 2 / n if n > 2 else None
    atr = _dien([_atr_pct(dai[m], truoc) for m in co])
    mu = np.array([_mu(dai[m], truoc) for m in co], float)
    r = np.clip(np.nan_to_num(mu, nan=0.0), 0, None) / atr ** 2
    x = _tran(r, tran) if r.sum() > 0 else _tran(1 / atr, tran)
    w.update({m: float(v) for m, v in zip(co, x)})
    return w


def ty_trong_tb(ds, dai, vni_ngay, truoc):
    """Treynor–Black 52 tuần (mô hình chỉ số đơn, như danh-muc bt_cach_cam.chi_so_don) → mảng tỷ trọng (tổng 1) theo ds."""
    n = len(ds)
    if not n:
        return np.zeros(0)
    tran = 2 / n if n > 2 else None
    rf_w = (1 + RF_NAM) ** (1 / 52) - 1
    vw = _dong_tuan(vni_ngay, truoc)
    nhan = sorted(vw)
    nhan_r = nhan[1:][-TUAN_TB:]
    x_all = np.array([vw[nhan[nhan.index(t) - 1]] for t in nhan_r], float)
    m = np.array([vw[t] for t in nhan_r], float) / x_all - 1 - rf_w if nhan_r else np.zeros(0)
    a_, e_ = np.zeros(n), np.full(n, np.nan)
    for j, ma in enumerate(ds):
        tw = _dong_tuan(dai.get(ma), truoc)
        if not tw or not len(m):
            continue
        dd = sorted(tw)
        c, i, cu = {}, 0, np.nan                                      # đóng cửa theo lịch tuần VN-Index (điền tiếp)
        for t in nhan:
            while i < len(dd) and dd[i] <= t:
                cu, i = tw[dd[i]], i + 1
            c[t] = cu
        y = np.array([c[t] / c[nhan[nhan.index(t) - 1]] - 1 - rf_w for t in nhan_r], float)
        ok = np.isfinite(y) & np.isfinite(m)
        if ok.sum() < TUAN_TOI_THIEU_TB:
            continue
        xx, yy = m[ok], y[ok]
        vx = xx.var()
        if vx <= 0:
            continue
        b = ((xx - xx.mean()) * (yy - yy.mean())).mean() / vx
        a_[j] = yy.mean() - b * xx.mean()
        e_[j] = max((yy - a_[j] - b * xx).var(), 1e-12)
    s2m = float(np.var(m, ddof=1)) if len(m) > 2 else 1e-4
    e_ = np.where(np.isfinite(e_), e_, np.nanmedian(e_) if np.isfinite(e_).any() else s2m)
    r = np.clip(a_, 0, None) / e_
    return _tran(r if r.sum() > 0 else 1 / e_, tran)


def cach_cam(cl, cb, ps):
    """Thêm "cam" cho chiến lược trong CACH_CHIA:
      tb (Bluechip / Ít đầu cơ): {"kieu" ("tb"; cb chưa có giá dài → "deu" = chia đều như trước 30/11, số backtest cũ),
        "tu": phiên đầu tháng đang cầm, "vni": VN-Index trên MA200 khi xét, "ma": {mã: tỷ
        trọng (0 = để tiền mặt; None = thiếu dữ liệu)}, "tien": tỷ lệ tiền mặt, "sau": {mã: trên xu hướng nếu xét bây giờ},
        "vni_sau": như "vni" nếu xét bây giờ, "bt"}.
      lai_rr (CANSLIM): {"kieu", "tu": phiên đầu sau ngày chọn rổ (ngày đặt tỷ trọng), "ma": {mã: tỷ trọng | None}, "tien": 0,
        "bt"} – cb chưa có giá dài ("dai") → không thêm (trang hiện như cũ).
    Không có chiến lược / dữ liệu → giữ nguyên."""
    if not cl or not cb:
        return cl
    ls, vn, dai = cb.get("ls") or {}, cb.get("vni_ngay") or [], cb.get("dai") or {}
    phien = sorted({d for d, _ in vn} | {ps})
    tu = min(d for d in phien if d[:7] == ps[:7])                     # phiên đầu tháng hiện tại
    vni, vni_sau = _vni_tren_ma200(vn, tu), _vni_tren_ma200(vn)
    for c in cl.get("chien_luoc") or []:
        kieu, bt = CACH_CHIA.get(c.get("ten")), CACH_CAM_CL.get(c.get("ten"))
        if not kieu or not c.get("ma"):
            continue
        if kieu == "lai_rr":
            if not any(dai.get(m) for m in c["ma"]):
                continue
            dat = min([d for d in phien if d > (cl.get("ngay_can") or "")] or [ps])
            w = ty_trong_lai_rr(c["ma"], dai, dat)
            c["cam"] = {"kieu": kieu, "tu": dat, "ma": {m: (None if v is None else round(v, 4)) for m, v in w.items()},
                        "tien": 0.0, "bt": bt}
            continue
        k = 1.0 if vni in (True, None) else 0.5
        xh = {m: _tren_xu_huong(((ls.get(m) or {}).get("day_du") or {}).get("tuan"), tu) for m in c["ma"]}
        n = sum(v is not None for v in xh.values()) or 1
        giu = [m for m, v in xh.items() if v]
        if not any(dai.get(m) for m in c["ma"]):                     # thiếu giá dài → cách cũ (chia đều), ghi đúng cách cũ
            kieu, bt = "deu", CACH_CAM_CU.get(c["ten"], bt)
        tt = dict(zip(giu, ty_trong_tb(giu, dai, vn, tu) if kieu == "tb" else [1 / len(giu)] * len(giu))) if giu else {}
        tong = k * len(giu) / n
        w = {m: (None if v is None else round(tong * float(tt[m]), 4) if v else 0.0) for m, v in xh.items()}
        c["cam"] = {"kieu": kieu, "tu": tu, "vni": vni, "ma": w, "tien": round(1 - sum(v or 0 for v in w.values()), 4),
                    "sau": {m: _tren_xu_huong(((ls.get(m) or {}).get("day_du") or {}).get("tuan")) for m in c["ma"]},
                    "vni_sau": vni_sau, "bt": bt}
    return cl


SO_PHIEN_DT = (5, 10, 20)                     # dòng tiền / tác động nhiều phiên (kiểu FiinTrade 1 · 5 · 10 · 20 ngày)


def _ls_truoc(cb, m, ps):
    """Lịch sử gọn của mã chỉ gồm phiên TRƯỚC phiên ps."""
    ls = (cb.get("ls") or {}).get(m) or {}
    return ls.get("bo_cuoi") if (ls.get("day_du") or {}).get("ngay", "") >= ps else ls.get("day_du")


def doi_n_phien(c, gia, n):
    """% đổi giá hiện tại so đóng cửa n phiên trước (c: đóng cửa các phiên TRƯỚC hôm nay, cũ → mới; c[-1] = phiên trước)."""
    if not c or len(c) < n or not c[-n] or not gia:
        return None
    return (gia / c[-n] - 1) * 100


def lai_nam(ls, gia, ps):
    """[% lãi từ đầu năm (so phiên cuối năm trước), % lãi 1 năm (250 phiên)] của giá hiện tại (đồng); thiếu mốc → None."""
    ls = ls or {}
    return [_r((gia / m - 1) * 100) if m and gia else None
            for m in ((ls.get("cn") or {}).get(str(int(ps[:4]) - 1)), ls.get("c250"))]


def tac_dong_n(H, cb, ps, vni_gia, vni_ngay, so=SO_PHIEN_DT, top=10):
    """Tác động lên VN-Index n phiên – mã HOSE (cổ phiếu): Δgiá (so đóng cửa n phiên trước) × CP niêm yết ÷ hệ số chia
    (tổng vốn hoá hiện tại ÷ VN-Index hiện tại). Giá lịch sử đã điều chỉnh → xấp xỉ (lệch nhỏ ở mã có GDKHQ trong kỳ).
    → {"5": {"len": [[mã, điểm, %]…], "xuong": […], "rong": VN-Index đổi thật (điểm)}, …}."""
    st = H[H["loai"] == "STOCK"]
    von = float((st["gia"] * st["cp"]).sum()) if len(st) else 0.0
    if not vni_gia or von <= 0:
        return {}
    chia = von / float(vni_gia)
    truoc = [v for d, v in vni_ngay if d < ps and v]
    out = {}
    for n in so:
        ds = []
        for m, r in st.iterrows():
            c = (_ls_truoc(cb, m, ps) or {}).get("c") or []
            if len(c) >= n and c[-n] and r["gia"] > 0 and r["cp"] > 0:
                ds.append([m, _r((r["gia"] - c[-n]) * r["cp"] / chia), _r((r["gia"] / c[-n] - 1) * 100)])
        if not ds:
            continue
        ds.sort(key=lambda x: x[1])
        out[str(n)] = {"len": [x for x in ds[::-1][:top] if x[1] > 0], "xuong": [x for x in ds[:top] if x[1] < 0],
                       "rong": _r(float(vni_gia) - truoc[-n]) if len(truoc) >= n else None}
    return out


PHUT_MO, PHUT_HET_ATO = 9 * 60, 9 * 60 + 20


def phien_moi(luc, cuoi, nen_f=None, ci=None):
    """Đã sang phiên của ngày luc trong khi VN-Index vẫn chỉ có nến tới phiên cuoi? Chỉ số có nến đầu từ 09:15 (sau khớp lệnh
    mở cửa) → 30/12/2026 09:00–09:15 bảng ghi "phiên hôm trước · đã đóng cửa", phái sinh đứng ở số hôm trước. Nhận ra qua:
    phái sinh có nến hôm nay (khớp từ 09:00), hoặc GTGD VN-Index đã về 0 (tới 09:20, ngày không có trong lịch nghỉ)."""
    ngay, phut = luc.normalize(), luc.hour * 60 + luc.minute
    if not cuoi < ngay or luc.weekday() >= 5 or not PHUT_MO <= phut < 15 * 60 + 5:
        return False
    df = tinh.nen_phien(nen_f)
    if len(df) and df.index[-1].normalize() == ngay:
        return True
    v = next((x for x in ci or [] if x.get("symbol") == "VNINDEX"), None)
    if phut >= PHUT_HET_ATO or v is None or v.get("totalValue"):
        return False
    from cong_cu import ngay_nghi
    return not ngay_nghi.nghi(luc.to_pydatetime())


def _cho_mo_cua(luc, ps, co_nen):
    """Phiên hôm nay (ps) mà VN-Index chưa có nến, trước 09:20: giá đang hiện là giá dự kiến khớp mở cửa."""
    return bool(ps == f"{luc:%Y-%m-%d}" and not co_nen and PHUT_MO <= luc.hour * 60 + luc.minute < PHUT_HET_ATO)


def _phu(ten, ham, neu_loi, in_tien_do=print):
    """Phần PHỤ của bảng: nguồn lỗi → ghi log, dùng neu_loi, không làm hỏng cả lượt (01/01/2027 thử cho từng nguồn chết: tham chiếu phái
    sinh, bảng cổ phiếu tác động, bảng chỉ số, danh sách mã – lỗi 1 lần là mất cả bảng)."""
    try:
        x = ham()
        return neu_loi if x is None else x
    except Exception as e:                                          # noqa: BLE001
        in_tien_do(f"⚠ thiếu {ten}: {type(e).__name__}: {str(e)[:100]}")
        return neu_loi


def _bu_chi_so(the, nen1, phien):
    """Bảng chỉ số lỗi / trả rỗng (trước 01/01/2027: rỗng thì trang vẫn đăng VN-Index trống, thanh khoản 0) → thẻ chỉ số còn thiếu lấy từ
    nến 1' cùng nguồn (giá cuối, đóng cửa phiên trước, GTGD luỹ kế). Không có VN-Index → ValueError (lượt lỗi, không đăng bảng hỏng)."""
    co = {x["ma"]: x for x in the if x.get("gia")}
    if "VNINDEX" in co:                                             # bảng chỉ số còn sống → giữ nguyên thẻ của nó
        return the
    for ma in nguon.CHI_SO:
        if ma not in co:
            x = the_du_phong(ma, nen1.get(ma), ps=f"{phien:%Y-%m-%d}")
            if x:
                df = tinh.nen_phien(nen1.get(ma), phien)
                if "gt_luy_ke" in df:
                    x["gt"] = _r(df["gt_luy_ke"].max(), 0)
                co[ma] = x
    if "VNINDEX" not in co:
        raise ValueError("không có VN-Index (bảng chỉ số và nến 1' đều trống)")
    return [co[m] for m in nguon.CHI_SO if m in co]


def chup(cb, ra=FILE_RA, luc=None, in_tien_do=print):
    luc = luc or tinh.gio_vn()
    ma_cs = list(nguon.CHI_SO) + ["VN30F1M"]
    nen1 = nguon.song_song(lambda m: nguon.nen(m, "ONE_MINUTE", 1600 if m == "VNINDEX" else 400), ma_cs, 6)
    ci = _phu("bảng chỉ số (dùng nến 1')", nguon.chi_so, [], in_tien_do)
    dv = tinh.nen_phien(nen1.get("VNINDEX"))
    phien = dv.index[-1].normalize() if len(dv) else luc.normalize()
    if phien_moi(luc, phien, nen1.get("VN30F1M"), ci):
        phien, dv = luc.normalize(), dv.iloc[:0]
    ps = f"{phien:%Y-%m-%d}"
    the = _bu_chi_so(_the_chi_so(ci, nen1, phien), nen1, phien)
    vn30 = next((x["gia"] for x in the if x["ma"] == "VN30"), None)
    f = _phai_sinh(nen1.get("VN30F1M"), _phu("tham chiếu phái sinh", lambda: nguon.nen("VN30F1M", "ONE_DAY", 5), None, in_tien_do),
                   vn30, phien)
    if f:
        the.append(f)
    # bảng giá: mọi mã HOSE (cả ETF / CW – tính GTGD & khối ngoại cả sàn) + mã lọc HNX / UPCoM
    tat = _phu("danh sách mã (chỉ dùng mã đã chuẩn bị)", nguon.tat_ca_ma, [], in_tien_do)
    hsx = [d["symbol"] for d in tat or [] if d.get("board") == "HSX"]
    B = tinh.chuan_bang(nguon.bang_gia(list(dict.fromkeys(hsx + cb["vu"]))))
    if not len(B) or B.index.isin(cb["vu"]).sum() < 0.9 * len(cb["vu"]):          # mất 1 lô 400 mã: bảng lọc cụt mà job vẫn xanh
        raise ValueError(f"bảng giá chỉ có {B.index.isin(cb['vu']).sum() if len(B) else 0}/{len(cb['vu'])} mã")
    in_tien_do(f"phiên {ps}: bảng giá {len(B)} mã")
    H = B[B["san"] == "HSX"]
    vni = next((x for x in the if x["ma"] == "VNINDEX"), {})
    if vni.get("tang") is None:                                       # thẻ bù từ nến 1': độ rộng đếm từ bảng giá
        cp_h = H[(H["loai"] == "STOCK") & H["co_gd"]]
        vni.update({"tang": int((cp_h["pt"] > 0).sum()), "giam": int((cp_h["pt"] < 0).sum()), "dung": int((cp_h["pt"] == 0).sum()),
                    "tran": int((cp_h["tt"] == "tran").sum()), "san": int((cp_h["tt"] == "san").sum())})
    # thanh khoản: khớp = tổng GT khớp các mã HOSE; tổng = GTGD chỉ số; dự kiến theo hồ sơ 1' 20 phiên
    ho_so = cb.get("ho_so")
    truoc = [v for d, v in (ho_so or {}).get("ngay", []) if d < ps][-20:]
    dang_gd = phien.normalize() == luc.normalize() and luc.hour * 60 + luc.minute < 15 * 60 + 5
    ty_le = tinh.ty_le_luc(ho_so, luc) if dang_gd else 1.0
    khop, tong = float(H["gt"].sum()), float(vni.get("gt") or 0)
    tk = {"khop": _r(khop, 0), "tong": _r(tong, 0), "thoa_thuan": _r(tong - khop, 0) if tong - khop > 0.01 * tong else None,
          "du_kien": _r(tong / ty_le, 0) if ty_le else None, "tb20": _r(np.mean(truoc), 0) if truoc else None,
          "ty_le": _r(ty_le, 3)}
    # khối ngoại & tự doanh cả sàn HOSE
    nn_nay = float(H["nn"].sum())
    nn_ls = [(d, v) for d, v in cb.get("nn_san", []) if d < ps]
    gt_nn = [nn_nay] + [v for _, v in nn_ls]
    kn = {"hom_nay": _r(nn_nay, 1), "chuoi": tinh.chuoi(gt_nn), "tong20": _r(sum(gt_nn[:20]), 0),
          "ls": [_r(v, 1) for v in gt_nn[:20]][::-1]}
    td_ls = cb.get("td_san", [])
    tdo = {"phien": td_ls[0][0] if td_ls else None, "rong": _r(td_ls[0][1], 1) if td_ls else None,
           "tong20": _r(sum(v for _, v in td_ls[:20]), 0) if td_ls else None,
           "ls": [_r(v, 1) for _, v in td_ls[:20]][::-1]}
    # tác động lên VN-Index
    tac = _phu("tác động lên VN-Index", nguon.tac_dong, {}, in_tien_do) or {}
    pt = B["pt"].to_dict()

    def _tac(ds):
        return [[x.get("symbol"), _r(x.get("impact")), _r(pt.get(x.get("symbol")))] for x in ds or []]

    tac_dong = {"rong": vni.get("td"), "len": _tac(tac.get("topUp")), "xuong": _tac(tac.get("topDown")),
                "n": tac_dong_n(H, cb, ps, vni.get("gia"), cb.get("vni_ngay", []))}
    # nhóm ngành chung (bản đồ nhiệt + lọc)
    ten_nganh = sorted(set(cb["nganh"].values()))
    so_nganh = {t: i for i, t in enumerate(ten_nganh)}
    # bản đồ nhiệt HOSE (cổ phiếu)
    hm = []
    for m, r in H[H["loai"] == "STOCK"].iterrows():
        vh = r["gia"] * r["cp"] / 1e9
        if vh <= 0:
            continue
        tdm = cb.get("td", {}).get(m)
        hm.append([m, so_nganh.get(cb["nganh"].get(m, "Khác"), so_nganh.get("Khác", 0)), _r(vh, 0), _r(r["pt"]),
                   _r(r["gt"]), _r(r["nn"]), _r(tdm[1]) if tdm else None, {"tran": 1, "san": -1}.get(r["tt"], 0)])
    # mua / bán chủ động: top GTGD
    cp = B[(B["loai"] == "STOCK") & B.index.isin(cb["vu"])]
    top = cp.sort_values("gt", ascending=False).head(SO_MA_CHU_DONG).index
    mcd = {m: tinh.mua_chu_dong(v) for m, v in nguon.song_song(nguon.buoc_gia, top, 8).items()}
    # bảng lọc
    dong = []
    for m, r in cp.iterrows():
        ls = _ls_truoc(cb, m, ps)
        kt = tinh.ky_thuat(ls, r["gia"])                              # lịch sử IQ & bảng giá cùng đơn vị đồng
        bit = sum(v for k, v in BIT.items() if kt.get(k))
        nn_ls = (ls or {}).get("nn") or []
        gia_nn = [float(r["nn"])] + nn_ls
        kl_x = None
        if ls and ls.get("kl20") and ty_le:
            kl_x = _r(r["kl"] / (ls["kl20"] * ty_le), 2)
        dong.append([m, r["san"], so_nganh.get(cb["nganh"].get(m, "Khác"), 0), _r(r["gia"] / 1000, 2), _r(r["pt"]),
                     _r(r["gt"]), kl_x, mcd.get(m), _r(r["nn"]), _r(sum(gia_nn[:5])), _r(sum(gia_nn[:20])),
                     tinh.chuoi(gia_nn), _r(r["tc"] / 1000, 2), _r(r["tran"] / 1000, 2), _r(r["san_gia"] / 1000, 2),
                     _r(r["cao"] / 1000, 2), _r(r["thap"] / 1000, 2), {"tran": 1, "san": -1}.get(r["tt"], 0),
                     _r((ls or {}).get("gt20"), 1), bit, kt.get("rsi"), int(bool(r["co_gd"])),
                     *[_r(doi_n_phien((ls or {}).get("c"), r["gia"], n)) for n in SO_PHIEN_DT], _r(sum(gia_nn[:10])),
                     *lai_nam(ls, r["gia"], ps)])
    vni_ngay = [x for x in cb.get("vni_ngay", []) if x[0] < ps] + ([[ps, vni.get("gia")]] if vni.get("gia") else [])
    w = _tuan(nen1.get("VNINDEX"))
    out = {"cap_nhat": f"{luc:%Y-%m-%d %H:%M:%S}", "phien": ps, "dang_gd": bool(dang_gd),
           "cho_mo_cua": _cho_mo_cua(luc, ps, len(dv)), "chi_so": the,
           "vni_ngay": vni_ngay[-260:], "vni_tuan": w, "thanh_khoan": tk, "khoi_ngoai": kn, "tu_doanh": tdo,
           "tac_dong": tac_dong, "nganh": ten_nganh,
           "ban_do": {"cot": ["ma", "nganh", "vh", "pt", "gt", "nn", "td", "tt"], "dong": hm},
           "loc": {"cot": ["ma", "san", "nganh", "gia", "pt", "gt", "kl_x", "mcd", "nn", "nn5", "nn20", "chuoi", "tc",
                           "tran", "san_gia", "cao", "thap", "tt", "gt20", "bit", "rsi", "co_gd", "p5", "p10", "p20", "nn10",
                           "pdn", "p1n"],
                   "dong": dong,
                   "bit": BIT, "du_tk": GT_DU_THANH_KHOAN},
           "ten": {m: cb.get("ten", {}).get(m, "") for m in cp.index},
           "nhom": cb.get("nhom", {}), "chuan_bi": cb.get("tao_luc"), "tin_hieu": tin_hieu_bot(), "danh_muc": ma_dang_giu(),
           "chien_luoc": cach_cam(chien_luoc(), cb, ps), "quy": {k: v for k, v in (cb.get("quy") or {}).items() if k != "ls"} or None}
    _ghi(out, ra)
    if (cb.get("quy") or {}).get("ls"):                              # lịch sử danh mục quỹ: file riêng (trang không tải)
        _ghi(cb["quy"]["ls"], os.path.join(os.path.dirname(ra), "quy_ls.json"))
    in_tien_do(f"  xong: {ra} ({os.path.getsize(ra) / 1e3:.0f} KB) · khớp {khop:,.0f} / tổng {tong:,.0f} tỷ · "
               f"NN {nn_nay:+,.0f} tỷ · {len(dong)} mã lọc · {len(hm)} ô bản đồ")
    return out


# ---------- DỰ PHÒNG khi Vietcap lỗi (vòng bảng – 29/12/2026) ----------
# 29/12/2026: Vietcap trả lời quá chậm với mọi máy GitHub 09:00–13:30 (vòng bảng 3 lượt / buổi sáng, workflow dữ liệu
# canh-bao-mua quá 25' mọi lượt) → bảng đứng 20–60 phút. DNSE chart-api vẫn nhanh: chỉ số / phái sinh (nguon.nen_dnse) +
# nến 1' hôm nay ~60 mã (vong_bang.nen_hom_nay – vốn đã lấy từ DNSE) → cập nhật giá trên nền lượt Vietcap gần nhất. Đo
# 29/12/2026: giá / cao / thấp / tham chiếu khớp Vietcap, GTGD lệch < 0,2 %.
GIU_THE = ("gt", "tang", "giam", "dung", "tran", "san")      # DNSE không có → giữ của lượt Vietcap cùng phiên
COT_PHIEN = ("pt", "gt", "kl_x", "mcd", "nn", "nn5", "nn10", "nn20", "chuoi", "tran", "san_gia", "cao", "thap", "rsi",
             "p5", "p10", "p20", "pdn", "p1n")            # nền là phiên trước: số của phiên đó → bỏ trống (mã DNSE điền lại)


def _nen_phien_cuoi(nen):
    """Nến 1' (dict t, c…) → (DataFrame phiên cuối – tinh.nen_phien, giá đóng cửa phiên liền trước | None)."""
    if not nen or not nen.get("t"):
        return pd.DataFrame(), None
    t = pd.to_datetime([int(float(x)) for x in nen["t"]], unit="s") + tinh.LECH_GIO
    c = pd.Series(pd.to_numeric(pd.Series(nen["c"]), errors="coerce").to_numpy(), index=t)
    c = c[~c.index.duplicated(keep="last")].sort_index().dropna()
    if not len(c):
        return pd.DataFrame(), None
    ph = c.index[-1].normalize()
    truoc = c[c.index.normalize() < ph]
    return tinh.nen_phien(nen, ph), (float(truoc.iloc[-1]) if len(truoc) else None)


def the_du_phong(ma, nen, cu=None, ps=None, cung=False):
    """Thẻ chỉ số từ nến 1' DNSE: giá cuối, tham chiếu = đóng cửa phiên trước, đường trong phiên. cung = nền cùng phiên
    → giữ GT / độ rộng của thẻ cũ (cu), không thì bỏ trống. DNSE không có nến phiên ps (VD HNX chưa giao dịch lại
    26–29/12/2026) → None (giữ thẻ cũ)."""
    df, tc = _nen_phien_cuoi(nen)
    if not len(df) or (ps and f"{df.index[-1]:%Y-%m-%d}" != ps):
        return None
    nd = 1 if ma == "VN30F1M" else 2
    gia = float(df["c"].iloc[-1])
    the = {"ma": ma, "ten": TEN_CHI_SO.get(ma, ma), "gia": _r(gia, nd), "tc": _r(tc, nd),
           "td": _r(gia - tc, nd) if tc else None, "pt": _r((gia / tc - 1) * 100) if tc else None}
    if ma != "VN30F1M":
        the.update({k: (cu or {}).get(k) if cung else None for k in GIU_THE})
    return {**the, **_duong(df)}


def _gia_dnse(nen_ma, ps):
    """{MÃ: (giá, cao, thấp, GTGD tỷ)} từ nến 1' hôm nay (dict gọn phut_web.ma_hoa – giá nghìn đồng), chỉ nến phiên ps."""
    from . import phut_web
    out = {}
    for m, d in (nen_ma or {}).items():
        try:
            t, _o, h, l_, c, v = phut_web.giai_ma(d)
        except (KeyError, TypeError, ValueError, IndexError):
            continue
        if not c or not c[-1] or c[-1] <= 0:
            continue
        ngay = [f"{pd.Timestamp(int(x), unit='s') + tinh.LECH_GIO:%Y-%m-%d}" for x in t]
        k = [j for j, x in enumerate(ngay) if x == ps]
        if not k:
            continue
        out[m] = (c[k[-1]], max(h[j] for j in k), min(l_[j] for j in k), sum(c[j] * (v[j] or 0) for j in k) / 1e6)
    return out


def _cap_nhat_ma(out, nen_ma, cb, ps, cung):
    """Giá các mã có nến DNSE vào bảng lọc + bản đồ nhiệt (tại chỗ). Nền là phiên trước (cung False): mọi mã bỏ trống số
    của phiên đó (COT_PHIEN), tham chiếu = giá cuối phiên đó. → số mã cập nhật."""
    loc = out.get("loc") or {}
    i = {k: j for j, k in enumerate(loc.get("cot") or [])}
    if not {"ma", "gia", "pt", "tc"} <= set(i):
        return 0
    moi = _gia_dnse(nen_ma, ps)
    doi = {}
    for r in loc.get("dong") or []:
        if not cung:
            r[i["tc"]] = r[i["gia"]]
            for k in COT_PHIEN:
                if k in i:
                    r[i[k]] = None
            for k, v in (("tt", 0), ("co_gd", 0), ("bit", 0)):
                if k in i:
                    r[i[k]] = v
        x = moi.get(r[0])
        if not x:
            continue
        gia, cao, thap, gt = x
        cu_gia, tc = r[i["gia"]], r[i["tc"]]
        r[i["gia"]], r[i["pt"]] = _r(gia, 2), (_r((gia / tc - 1) * 100) if tc else None)
        for k, v in (("cao", _r(cao, 2)), ("thap", _r(thap, 2)), ("gt", _r(gt)), ("co_gd", 1)):
            if k in i:
                r[i[k]] = v
        tran, san = r[i["tran"]] if "tran" in i else None, r[i["san_gia"]] if "san_gia" in i else None
        tt = 1 if tran and gia >= tran else -1 if san and gia <= san else 0
        if "tt" in i:
            r[i["tt"]] = tt
        ls = _ls_truoc(cb or {}, r[0], ps)
        kt = tinh.ky_thuat(ls, gia * 1000)                            # lịch sử IQ đơn vị đồng
        if "bit" in i:
            r[i["bit"]] = sum(v for k, v in BIT.items() if kt.get(k))
        if "rsi" in i:
            r[i["rsi"]] = kt.get("rsi")
        for n in SO_PHIEN_DT:
            if f"p{n}" in i:
                r[i[f"p{n}"]] = _r(doi_n_phien((ls or {}).get("c"), gia * 1000, n))
        for k, v in zip(("pdn", "p1n"), lai_nam(ls, gia * 1000, ps)):
            if k in i:
                r[i[k]] = v
        doi[r[0]] = (gia, cu_gia, r[i["pt"]], tt, r[i["gt"]] if "gt" in i else None)
    bd = out.get("ban_do") or {}
    j = {k: n for n, k in enumerate(bd.get("cot") or [])}
    if "ma" in j:
        for r in bd.get("dong") or []:
            if not cung:
                for k in ("pt", "gt", "nn"):
                    if k in j:
                        r[j[k]] = None
                if "tt" in j:
                    r[j["tt"]] = 0
            x = doi.get(r[j["ma"]])
            if not x:
                continue
            gia, cu_gia, pt, tt, gt = x
            if "vh" in j and cu_gia and r[j["vh"]]:
                r[j["vh"]] = _r(r[j["vh"]] * gia / cu_gia, 0)
            for k, v in (("pt", pt), ("tt", tt), ("gt", gt)):
                if k in j:
                    r[j[k]] = v
    return len(doi)


def chup_du_phong(cb, goc, luc, nen_ma=None, ra=None, lay=None):
    """Lượt DỰ PHÒNG (Vietcap lỗi): goc = du_lieu lượt Vietcap gần nhất (lượt trước của vòng / bản Pages – có thể là
    phiên trước) → bản sao cập nhật chỉ số + phái sinh (DNSE) và giá mã có nến 1' hôm nay (nen_ma); phần khác giữ của
    goc, ghi "du_phong": {"goc" (lúc lượt Vietcap của số còn lại), "phien_goc", "so_ma", "so_cs"} (nối lượt dự phòng sau;
    trang không hiện – chủ quỹ 29/12/2026: không cần ghi nguồn).
    Nền là phiên trước: bỏ trống số của phiên đó (thanh khoản, khối ngoại hôm nay, tác động, % mã không có nến DNSE).
    DNSE không có VN-Index / không có nền → ValueError."""
    if not goc or not goc.get("chi_so"):
        raise ValueError("dự phòng DNSE: chưa có dữ liệu nền")
    lay = lay or nguon.nen_dnse
    goc = {**goc, "chi_so": [x for x in goc["chi_so"]                 # bỏ thẻ chỉ số đã ngừng (HNX-Index, HNX30)
                             if x.get("ma") in nguon.CHI_SO or x.get("ma") == "VN30F1M"]}
    ma_cs = [x["ma"] for x in goc["chi_so"]]
    nen = nguon.song_song(lay, ma_cs, 6)
    df, _ = _nen_phien_cuoi(nen.get("VNINDEX"))
    if not len(df):
        raise ValueError("dự phòng DNSE: không có nến VN-Index")
    ps_cs = f"{df.index[-1]:%Y-%m-%d}"                               # phiên theo nến VN-Index (09:00–09:15: vẫn phiên trước)
    ps = f"{luc:%Y-%m-%d}" if (goc.get("phien") == f"{luc:%Y-%m-%d}"
                               or phien_moi(luc, df.index[-1].normalize(), nen.get("VN30F1M"))) else ps_cs
    cung = goc.get("phien") == ps
    out = json.loads(json.dumps(goc, default=_mac_dinh))             # bản sao sâu
    the, so_cs = [], 0
    for cu in out["chi_so"]:
        x = the_du_phong(cu["ma"], nen.get(cu["ma"]), cu, ps, cung)
        so_cs += x is not None
        if x is None and not cung and ps != ps_cs:                   # phiên mới chưa có nến: giá đóng cửa phiên trước, chưa có thay đổi
            cu = {**cu, "tc": cu.get("gia"), "td": None, "pt": None, "t": [], "c": [], **{k: None for k in GIU_THE if k in cu}}
        the.append(x or cu)
    vn30 = next((x.get("gia") for x in the if x.get("ma") == "VN30"), None)
    for x in the:
        if x.get("ma") == "VN30F1M" and x.get("gia") is not None:
            x["basis"] = _r(x["gia"] - vn30, 1) if vn30 else None
    out["chi_so"] = the
    vni = next((x.get("gia") for x in the if x.get("ma") == "VNINDEX"), None)
    if vni is not None and ps == ps_cs:
        out["vni_ngay"] = [x for x in out.get("vni_ngay") or [] if x[0] < ps] + [[ps, vni]]
        out["vni_tuan"] = _tuan(nen.get("VNINDEX"))
    if not cung:
        tk = out.get("thanh_khoan") or {}
        out["thanh_khoan"] = {**{k: None for k in tk}, "tb20": tk.get("tb20")}
        kn = out.get("khoi_ngoai") or {}
        out["khoi_ngoai"] = {**kn, "hom_nay": None, "chuoi": None, "tong20": None}
        out["tac_dong"] = {"rong": None, "len": [], "xuong": [], "n": {}}
    so_ma = _cap_nhat_ma(out, nen_ma, cb, ps, cung)
    dp = goc.get("du_phong") or {}
    out.update({"cap_nhat": f"{luc:%Y-%m-%d %H:%M:%S}", "phien": ps,
                "dang_gd": bool(ps == f"{luc:%Y-%m-%d}" and luc.hour * 60 + luc.minute < 15 * 60 + 5),
                "cho_mo_cua": _cho_mo_cua(luc, ps, ps == ps_cs),
                "tin_hieu": tin_hieu_bot(), "danh_muc": ma_dang_giu(),
                "du_phong": {"goc": dp.get("goc") or goc.get("cap_nhat"),
                             "phien_goc": dp.get("phien_goc") or goc.get("phien"), "so_ma": so_ma, "so_cs": so_cs}})
    if ra:
        _ghi(out, ra)
    return out


def _tuan(nen1):
    """5 phiên gần nhất, nến 5' (giờ VN dạng 'dd/mm HH:MM', đóng cửa)."""
    if not nen1 or not nen1.get("t"):
        return {"t": [], "c": []}
    t = pd.to_datetime([int(float(x)) for x in nen1["t"]], unit="s") + tinh.LECH_GIO
    s = pd.Series(pd.to_numeric(pd.Series(nen1["c"]), errors="coerce").to_numpy(), index=t)
    s = s[~s.index.duplicated(keep="last")].sort_index()
    ngay = sorted(set(s.index.normalize()))[-5:]
    s = s[s.index.normalize().isin(ngay)]
    s = s.groupby(s.index.floor("5min")).last()
    return {"t": [f"{x:%d/%m %H:%M}" for x in s.index], "c": [_r(v) for v in s]}
