# -*- coding: utf-8 -*-
"""
TỔNG KẾT 15:20 THEO CHIẾN LƯỢC THỊ TRƯỜNG – tin Telegram GỌN, chi tiết nằm trong file Excel.

  📊 thị trường & CL đang áp dụng
  🟢 MUA MỚI / ✅ VÀO NHƯ LỆNH MỚI / 🟡 VÀO ½   mã | vùng mua | mục tiêu 1R → 3R | cắt lỗ | đạt điểm mua
                    (Quỹ Bứt Phá 10/2026: ✅ = vào trễ trong biên giá vào hệ thống; không còn nhóm 🟡 · 20/10/2026:
                     vào trễ chỉ đặt lệnh ATC, huỷ nếu chạm cắt lỗ trong phiên – canh_bao/diem_vao.vao_tre_atc)
  ⏳ CHỜ ĐIỀU CHỈNH   mã + vùng chờ           ⛔ KHÔNG VÀO   hệ thống đang lỗ / sắp bán
  💼 ĐANG GIỮ (danh mục thật – tin riêng tư)  lãi/lỗ theo giá vốn · cắt lỗ hệ thoát · hành động · mốc tiếp ·
                                              ➕ mua thêm khi đủ điều kiện (luật nhồi lệnh đã backtest)
Danh sách mua (công khai) được lưu vào trang_thai_chien_luoc.json → cảnh báo 15 phút phiên tới chỉ quét đúng các mã
này, đúng vùng giá này (canh_bao/diem_vao.py).
"""
import json
import math
import re

import numpy as np
import pandas as pd

from . import cau_hinh as C
from .ma_bo_loc import phien_ke, phien_tu

NHOM_MUA = ("MUA_MOI", "VAO_NHU_MOI", "VAO_NUA")
TIEU_DE = {"MUA_MOI": "🟢 MUA MỚI", "VAO_NHU_MOI": "✅ VÀO NHƯ LỆNH MỚI", "VAO_NUA": "🟡 VÀO ½ KHỐI LƯỢNG",
           "CHO": "⏳ CHỜ ĐIỀU CHỈNH", "DUOI_VON": "⛔ KHÔNG VÀO – hệ thống đang lỗ", "BAN": "⛔ KHÔNG VÀO – hệ thống sắp bán",
           "NGOAI_TOP": "⛔ KHÔNG VÀO – ngoài top GTGD / RS 3T quá nóng / biến động mạnh"}
KHUYEN_NGHI = {"MUA_MOI": "MUA – TÍN HIỆU MỚI", "VAO_NHU_MOI": "MUA – VÀO NHƯ LỆNH MỚI", "VAO_NUA": "MUA TỪNG PHẦN",
               "CHO": "CHỜ ĐIỀU CHỈNH", "DUOI_VON": "CHỜ – HỆ THỐNG ĐANG LỖ", "BAN": "KHÔNG MUA – HỆ THỐNG ĐANG BÁN",
               "NGOAI_TOP": "KHÔNG MUA – NGOÀI TOP GTGD / RS 3T QUÁ NÓNG / BIẾN ĐỘNG MẠNH"}


def _f(x, le=2):
    return "–" if x is None or x != x else f"{x:,.{le}f}"


def _so(x):
    try:
        x = float(x)
        return x if x == x else np.nan
    except (TypeError, ValueError):
        return np.nan


def _ngay(x):
    try:
        return pd.Timestamp(x) if x is not None and x == x and str(x) else None
    except (ValueError, TypeError):
        return None


# ------------------------------------------------------------------ 1 dòng khuyến nghị
def muc_gia(r, atr=None):
    """Cắt lỗ, R, mục tiêu tạm thời 1R / 3R theo giá khuyến nghị (= giá đóng cửa). MUA MỚI: cắt lỗ chuẩn theo ATR."""
    g, cl = _so(r.get("Giá đóng cửa")), _so(r.get("Cắt lỗ"))
    if not (g == g and cl == cl and cl < g):
        return {"cl": cl, "R": np.nan, "mt1": np.nan, "mt3": np.nan}
    R = g - cl
    return {"cl": cl, "R": R, "mt1": g + R, "mt3": g + 3 * R}


def dat_diem_mua(r, ngay_du_lieu=None, di_ngang=False):
    """Lý do mua ngắn gọn (khớp tiêu chí chiến lược A0 / B; thị trường đi ngang: A0 cũng đòi MACD tuần)."""
    nhom, tp = r.get("Nhóm"), str(r.get("Thành phần", ""))
    loc = " + MACD tuần > Signal" if (tp.startswith("B") or (di_ngang and nhom == "MUA_MOI")) else ""
    if nhom == "MUA_MOI":
        ng = _ngay(ngay_du_lieu)
        return f"MACD ngày cắt lên{loc}" + (f" {ng:%d/%m}" if ng is not None else "")
    vao = _ngay(r.get("HT mua ngày"))
    lai = _so(r.get("Lãi HT (R)"))
    return (f"tín hiệu MACD{loc}, HT vào {vao:%d/%m}" if vao is not None else f"tín hiệu MACD{loc}") + \
        (f" · đang {lai:+.1f}R" if lai == lai else "")


def ds_khuyen_nghi(ra):
    """Bảng hành động của ra → list dict đã chuẩn hoá (cả nhóm chờ / không vào)."""
    hd = ra.get("hanh_dong")
    if hd is None or not len(hd):
        return []
    ngay = ra["doc"].get("ngay")
    out = []
    for _, r in hd.iterrows():
        m = muc_gia(r)
        out.append({"ma": r["Mã"], "nhom": r["Nhóm"], "tp": str(r.get("Thành phần", "")),
                    "gia": _so(r.get("Giá đóng cửa")), "tu": _so(r.get("Vùng mua từ")),
                    "den": _so(r.get("Vùng mua đến")), "cl": m["cl"], "R": m["R"], "mt1": m["mt1"], "mt3": m["mt3"],
                    "rui_ro": _so(r.get("Rủi ro %")), "lai_ht": _so(r.get("Lãi HT (R)")),
                    "ly_do": dat_diem_mua(r, ngay, bool((ra.get("di_ngang") or {}).get("dang"))),
                    "khoi_luong": r.get("Khối lượng", ""),
                    "hieu_luc": (lambda d: d if d is None else phien_tu(d))(_ngay(r.get("Hiệu lực"))), "vo_hieu": r.get("Vô hiệu khi", ""),
                    "atr": _so((ra.get("atr") or {}).get(r["Mã"])),
                    "uu_tien": _so(r.get("Ưu tiên")), "diem_ut": _so(r.get("Điểm ưu tiên"))})
        k_ = out[-1]
        k_["he_so_kl"], k_["atr_pct"] = he_so_kl(k_["gia"], k_["atr"], k_["nhom"] == "VAO_NUA")
        nh = ra.get("nhiet") or {}
        k_["nhiet"], k_["he_so_nhiet"] = nh.get("diem"), float(nh.get("he_so", 1.0))
        lq = _loc_quy(k_["ma"], ra.get("vni_df")) if k_["nhom"] in NHOM_MUA else None
        if lq:                  # Quỹ Bứt Phá: rổ thanh khoản · RS 3T nóng · biến động · ĐẮT · nhiệt dài hạn
            k_["he_so_quy"], k_["loc_quy"] = lq["he_so"], "; ".join(lq["ly_do"])
            k_["manh_b"] = bool(lq.get("manh_b"))            # tín hiệu MẠNH B → được dùng suất dự phòng
            k_["dau_hieu_manh"] = ", ".join(lq.get("dau_hieu_manh") or [])
            k_["he_so_vni"] = lq.get("he_so_vni", 1.0)        # gia_lap: × trần tổng rủi ro mở (gồm độ rộng)
            k_["he_so_rong"] = lq.get("he_so_rong", 1.0)
            if "he_so_ma" in lq:                              # in tin: phần riêng của mã (nhiệt dài hạn ở dòng 🌡)
                k_["he_so_quy_ma"], k_["loc_quy_ma"] = lq["he_so_ma"], "; ".join(lq["ly_do_ma"])
            if lq["bo"]:
                k_["nhom"] = "NGOAI_TOP"
    # xếp hạng ưu tiên lại CHỈ trong các mã còn mua (mã ngoài top GTGD bị loại không giữ chỗ ★)
    mua = sorted((k for k in out if k["nhom"] in NHOM_MUA and k["uu_tien"] == k["uu_tien"]), key=lambda k: k["uu_tien"])
    for i, k in enumerate(xep_sao_theo_nganh(mua), 1):
        k["uu_tien"] = float(i)
    return out


def xep_sao_theo_nganh(mua, so_sao=None, toi_da=None):
    """★ tối đa QUY_TOI_DA_MOI_NGANH mã cùng ngành (ptcp/nganh.py): mã thứ 3 trở đi của 1 ngành nhường chỗ ★ cho mã
    ngành khác, xuống sau các mã ★ (vẫn giữ thứ tự ưu tiên). → list đã xếp lại."""
    so_sao = getattr(C, "SO_MA_MOI_TUAN", 4) if so_sao is None else so_sao
    try:
        from ptcp import cau_hinh as P
        from ptcp.loc_quy_b import nganh_cua
        toi_da = getattr(P, "QUY_TOI_DA_MOI_NGANH", None) if toi_da is None else toi_da
    except ImportError:                             # ptcp cũ
        return list(mua)
    if not toi_da:
        return list(mua)
    sao, dem = [], {}
    for k in mua:
        ng = nganh_cua(k["ma"])
        if len(sao) < so_sao and (ng is None or dem.get(ng, 0) < toi_da):
            sao.append(k)
            if ng:
                dem[ng] = dem.get(ng, 0) + 1
    return sao + [k for k in mua if k not in sao]


def _quy(ten, mac_dinh):
    """Tham số Quỹ Bứt Phá của ptcp/cau_hinh.py (ptcp cũ → mặc định)."""
    try:
        from ptcp import cau_hinh as P
        return getattr(P, ten, mac_dinh)
    except ImportError:
        return mac_dinh


def _loc_quy(ma, vni):
    """ptcp.loc_quy_b.he_so (ptcp cũ / lỗi → None: không lọc)."""
    try:
        from ptcp.loc_quy_b import he_so
        return he_so(ma, vni)
    except Exception as e:                          # noqa: BLE001 – không lọc mã này, nhưng phải cho biết (loi_phu)
        from . import loi_phu
        loi_phu.ghi("lọc Quỹ B", e)
        return None


def dong_nhiet(nh, rr=None):
    """Dòng 🌡 NHIỆT THỊ TRƯỜNG (công khai – chỉ dữ liệu thị trường), 2 phần nhân với nhau: DÀI HẠN (theo trạng thái VN-Index,
    MA50 dốc mạnh, độ rộng rổ "tăng giả" / "hẹp" – hệ số ở ptcp) · NGẮN HẠN (6 chỉ báo) → rủi ro/lệnh
    mới sau cả hai hệ số. Tin gọn (29/10/2026): 2 dòng, MA50 dốc / độ rộng chỉ ghi khi đang bật; luật sụt danh mục ở README."""
    if not nh:
        return None
    rr = getattr(C, "RUI_RO_MOI_LENH_PCT", 0.75) if rr is None else rr
    bat = [c["ten"] for c in nh.get("chi_bao", []) if c.get("dat")]
    hs = float(nh.get("he_so", 1.0))
    dai = nh.get("dai_han") or {}
    hd = float(dai.get("he_so", 1.0)) if dai else 1.0
    muc = "NÓNG" if nh["diem"] >= 5 else "ấm" if nh["diem"] >= 3 else "nguội"
    phan = []
    if dai:
        tt = dai.get("trang_thai") or ("Tăng" if dai.get("tang") else "Ngang")
        htt = float(dai.get("he_so_tt", hd))
        so = (f" (MA200 {dai['cach_ma200']:+.1f}%, 3T {dai['lai_3t']:+.1f}%)"
              if dai.get("cach_ma200") is not None and dai.get("lai_3t") is not None else "")
        mo_ta = {"Tăng": ("Tăng nóng" if dai.get("nong") else "Tăng nhẹ") + so, "Giảm": "Giảm"}.get(tt, "đi ngang")
        phan.append(f"Dài hạn: VNI {mo_ta} ×{htt:g}")
        if dai.get("doc_manh"):
            phan.append(f"MA50 VNI dốc {dai.get('doc_ma50', 0):+.1f}%/10 phiên ×{float(dai.get('he_so_doc', 1.0)):g}")
        rong = dai.get("do_rong") or {}
        if rong and float(rong.get("he_so", 1.0)) != 1:                 # độ rộng rổ thanh khoản (29/10/2026)
            ly = [x for x, co in (("tăng giả – VNI không Giảm, đa số mã trong rổ Giảm", rong.get("tang_gia")),
                                  (f"hẹp – VNI 60 phiên {rong.get('vni_60p') or 0:+.1f}% · trung vị rổ "
                                   f"{rong.get('tv_60p') or 0:+.1f}%", rong.get("hep"))) if co]
            phan.append(f"Độ rộng: {'; '.join(ly)} ×{float(rong['he_so']):g}"
                        + (f" (số phiên {pd.Timestamp(rong['ngay']):%d/%m})" if rong.get("tre") else ""))
    phan.append(f"Ngắn hạn: {nh['diem']}/{nh.get('so_chi_bao', 6)} ({muc}) ×{hs:g}"
                + (f" – {len(bat)} chỉ báo bật" if bat else ""))
    return f"🌡 Rủi ro/lệnh mới {rr:g}% × {hd:g} × {hs:g} = {rr * hd * hs:.2f}% vốn\n   " + " · ".join(phan)


def gia_lo(tu, den, ma=None):
    """Giá đặt lệnh LO cho phiên tới = ⅓ dưới vùng (như ptcp.diem_vao_15p), làm tròn XUỐNG theo bước giá. ma → bước giá
    THEO SÀN của mã (HNX / UPCoM 0,1 – diem_vao.gia_lo_dong); 12/11/2026: trước luôn theo bước HOSE → mã HNX / UPCoM có
    thể ra giá lẻ 0,05 / 0,01 sàn không nhận."""
    x = tu + (den - tu) / 3
    if ma and x == x:
        from .diem_vao import gia_lo_dong
        return gia_lo_dong(x, ma) / 1000
    from ptcp.chien_luoc import lam_tron_buoc
    return lam_tron_buoc(x, False)


def _tran_ma_pct():
    """% NAV tối đa / mã (ptcp QUY_TRAN_MA_PCT, mặc định 20)."""
    try:
        from ptcp import cau_hinh as P
        return float(getattr(P, "QUY_TRAN_MA_PCT", 20.0))
    except ImportError:
        return 20.0


def _hs(x):
    return float(x) if x is not None and x == x else 1.0


def von_lenh(k):
    """VỐN CHO LỆNH đã nhân sẵn mọi hệ số (người đọc không phải tự tính): rủi ro % NAV = RUI_RO_MOI_LENH_PCT × nhiệt ngắn
    hạn × lọc Quỹ Bứt Phá (nhiệt dài hạn VN-Index · ĐẮT …) × khối lượng (nhóm 🟡 ½ / ATR) → tỷ trọng mua = rủi ro % ÷ khoảng
    cách cắt lỗ %, ≤ trần %/mã. → {"rr", "ty_trong", "he_so": [(nhãn, hệ số)]} (ty_trong NaN khi thiếu cắt lỗ)."""
    rr0 = float(getattr(C, "RUI_RO_MOI_LENH_PCT", 0.75))
    hn, hq, hk = _hs(k.get("he_so_nhiet")), _hs(k.get("he_so_quy")), _hs(k.get("he_so_kl"))
    hv = _hs(k.get("he_so_vni")) if "he_so_quy_ma" in k else 1.0
    hr = _hs(k.get("he_so_rong")) if "he_so_quy_ma" in k else 1.0       # độ rộng – đã nằm trong he_so_vni
    hm = _hs(k.get("he_so_quy_ma")) if "he_so_quy_ma" in k else hq
    ds = []
    if hn != 1:
        ds.append(("nhiệt", hn))
    if hv / hr != 1:
        ds.append(("VNI", hv / hr))
    if hr != 1:
        ds.append(("độ rộng", hr))
    if hm != 1:                                      # nhãn ngắn: "ĐẮT (định giá −32%) ×0.5" → "ĐẮT"
        ly = [re.sub(r"\s*(\(.*|×\s*[\d.,]+)$", "", x).strip() for x in
              str(k.get("loc_quy_ma", k.get("loc_quy", "")) or "lọc").split(";")]
        ds.append((", ".join(x for x in ly if x) or "lọc", hm))
    if hk != 1:
        ds.append(("🟡" if k.get("nhom") == "VAO_NUA" else "khối lượng", hk))
    rr = rr0 * hn * hq * hk
    R = _so(k.get("rui_ro"))
    if not (R == R and R > 0):
        den, cl = _so(k.get("den")), _so(k.get("cl"))
        R = (den - cl) / den * 100 if den == den and cl == cl and den > cl > 0 else np.nan
    tt = min(rr / R * 100, _tran_ma_pct()) if R == R and R > 0 else np.nan
    return {"rr": rr, "ty_trong": tt, "he_so": ds, "rr0": rr0}


def chu_von_lenh(k):
    """'≤5.4% NAV (VNI ×0.5 · ĐẮT ×0.5)' – tỷ trọng mua tối đa, đã nhân mọi hệ số (rủi ro % ÷ khoảng cắt lỗ)."""
    v = von_lenh(k)
    if v["ty_trong"] != v["ty_trong"]:
        return ""
    ct = " · ".join(f"{t} ×{h:g}" for t, h in v["he_so"])
    return f"≤{v['ty_trong']:.1f}% NAV" + (f" ({ct})" if ct else "")


DK_ATC = {"_VWAP": " và giá ≥ VWAP phiên", "_XANH": " và giá ≥ giá mở cửa", "_TREN": " và giá ở nửa trên biên độ phiên"}


def mo_ta_cach_vao(bien_the):
    """Dòng cách vào chung cho tin tổng kết (in 1 lần; từng mã chỉ ghi vùng / giá LO). Tin gọn 29/10/2026: tiêu chí 15'
    chi tiết nằm ở tin MUA NGAY."""
    if not bien_the:
        return None
    goc, atc, dk = bien_the.partition("+ATC")
    if goc.startswith("15P"):
        mo = "chờ tin MUA NGAY 15'" + (" (cần MACD giờ > Signal)" if "GIO" in goc else "") + " rồi mua giá thị trường"
    elif goc == "LO":
        mo = "đặt LO ở ⅓ dưới vùng mua từ đầu phiên"
    elif goc == "VWAP":
        mo = "mua khi nến 15' (từ 9:30) đóng cửa ≥ VWAP, trong vùng"
    else:
        mo = "mua ATO nếu giá mở cửa trong vùng"
    if atc:
        mo += f" · {C.GIO_ATC} chưa mua → ATC nếu còn trong vùng{DK_ATC.get(dk, '')}"
    return f"🎯 Cách vào ({bien_the}): {mo} · mở cửa > vùng hoặc thủng vùng trước khi mua → bỏ (không đuổi)"


def canh_bao_nganh(ma, dang_giu):
    """'⚠ đã giữ 2 mã ngành X (…) – không mua thêm mã ngành này' khi danh mục đang giữ đủ QUY_TOI_DA_MOI_NGANH mã cùng
    ngành với mã tín hiệu (ptcp/nganh.py); không có / ptcp cũ → ''. Chỉ dùng ở bản tin RIÊNG (có danh mục)."""
    if not dang_giu or ma in dang_giu:
        return ""
    try:
        from ptcp.loc_quy_b import nganh_cua
    except ImportError:
        return ""
    toi_da, ng = _quy("QUY_TOI_DA_MOI_NGANH", 2), nganh_cua(ma)
    cung = sorted(m for m in dang_giu if ng and nganh_cua(m) == ng)
    if not toi_da or len(cung) < toi_da:
        return ""
    return f"⚠ đã giữ {len(cung)} mã ngành {ng} ({', '.join(cung)}) – không mua thêm (tối đa {toi_da}/ngành)"


def nhan_uu_tien(ut):
    """Hạng ưu tiên → "★1" … "★<SO_MA_MOI_TUAN>" (nên mua trước, ★1 cao nhất) · "#6" … (sau các mã ★) · "" nếu không có hạng
    (người dùng 27/10/2026: nhiều tin mua cùng lúc phải thấy mã nào ưu tiên cao nhất)."""
    if ut is None or ut != ut:
        return ""
    return f"★{int(ut)}" if ut <= getattr(C, "SO_MA_MOI_TUAN", 2) else f"#{int(ut)}"


def dong_mua(k, dang_giu=(), bien_the=None):
    """Mã trong nhóm mua – 3 dòng, ghi đủ chữ (người dùng 19/10/2026 đọc trên điện thoại; 29/10/2026 tin ngắn hơn):
    ★1 FPT 100.00 | MUA MỚI · lý do / Vùng mua · Đặt LO · Cắt lỗ / Mục tiêu 1R → 3R · 💰 khối lượng.
    Cách vào 15' / ATC / bỏ khi mở cửa vượt vùng: dòng 🎯 chung của tin (không lặp từng mã)."""
    sao = (nhan_uu_tien(k.get("uu_tien")) + " ").lstrip()
    manh = "💪" if k.get("manh_b") else ""
    g, cl = _so(k.get("gia")), _so(k.get("cl"))
    nhom = TIEU_DE.get(k.get("nhom"), str(k.get("nhom") or "")).split(" ", 1)[-1]     # "🟢 MUA MỚI" → "MUA MỚI"
    goc = (bien_the or "").partition("+ATC")[0]
    lo = (f" · Đặt LO {_f(gia_lo(k['tu'], k['den'], k.get('ma')))}" if goc == "LO" and k.get("tu") == k.get("tu")
          and k.get("den") == k.get("den") and k.get("tu") is not None and k.get("den") is not None else "")
    von, nganh = chu_von_lenh(k), canh_bao_nganh(k["ma"], dang_giu)
    d = [f"{sao}{k['ma']}{manh}" + (f" {_f(g)}" if g == g else "") + (f" | {nhom}" if nhom else "")
         + (f" · {k['ly_do']}" if k.get("ly_do") else ""),
         f"   Vùng mua {_f(k['tu'])} – {_f(k['den'])}{lo} · Cắt lỗ {_f(cl)}"
         + (f" ({(cl / g - 1) * 100:+.1f}%)" if g == g and cl == cl and g else ""),
         f"   Mục tiêu 1R {_f(k['mt1'])} → 3R {_f(k['mt3'])}" + (f" · {von}" if von else "")]
    d += ["   ➕ đang giữ – đủ điều kiện MUA THÊM (số CP ở mục ĐANG GIỮ)"] if k["ma"] in dang_giu else []
    d += [f"   {nganh}"] if nganh else []
    return "\n".join(d)


# ------------------------------------------------------------------ danh sách mua cho cảnh báo 15 phút
def luu_ds_mua(ra, bay_gio, path=None):
    """Ghi danh sách nhóm mua (công khai) + phiên hiệu lực vào file trạng thái chiến lược."""
    path = path or C.FILE_TRANG_THAI_CL
    try:
        with open(path, encoding="utf-8") as f:
            cu = json.load(f)
    except (OSError, ValueError):
        cu = {}
    ds = [k for k in ds_khuyen_nghi(ra) if k["nhom"] in NHOM_MUA]
    hl = next((k["hieu_luc"] for k in ds if k["hieu_luc"] is not None), None)
    cu["ds_mua"] = {"hieu_luc": f"{hl:%Y-%m-%d}" if hl is not None else None,
                    "ngay_du_lieu": f"{pd.Timestamp(ra['doc']['ngay']):%Y-%m-%d}",
                    "cl": int(ra["cl"]), "tao_luc": f"{pd.Timestamp(bay_gio):%Y-%m-%d %H:%M}",
                    "ma": [{k_: (None if isinstance(v, float) and v != v else
                                 (f"{v:%Y-%m-%d}" if isinstance(v, pd.Timestamp) else v))
                            for k_, v in k.items()} for k in ds]}
    cu["suat"] = {"so_ma": int(_quy("QUY_SO_MA", 8)), "dp": int(_quy("QUY_SUAT_DU_PHONG", 1) or 0),
                  "td": int(_quy("QUY_MOI_TUAN_TOI_DA", 5))}                  # nút đặt lệnh (lenh_tele) kiểm suất – không có ptcp
    bd = ra.get("bat_day")
    if bd and not bd.get("loi") and bd.get("ngay"):   # hệ bắt đáy: lệnh ATO phiên tới (công khai – dữ liệu thị trường)
        cu["bat_day"] = {"ngay_du_lieu": bd["ngay"],
                         "hieu_luc": f"{phien_ke(bd['ngay']):%Y-%m-%d}",
                         "mua": list(bd.get("cho_mua") or []), "ban": dict(bd.get("cho_ban") or {}),
                         "giu": {m: {"ngay_mua": v.get("ngay_mua"), "gia_mua": v.get("gia_mua")}
                                 for m, v in (bd.get("giu") or {}).items()}}
    if cu["ds_mua"]["hieu_luc"]:                  # lưu theo phiên để chạy lại phiên cũ (python chay.py --gio …)
        ls = {**(cu.get("lich_su_ds_mua") or {}), cu["ds_mua"]["hieu_luc"]: cu["ds_mua"]}
        cu["lich_su_ds_mua"] = dict(sorted(ls.items())[-30:])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cu, f, ensure_ascii=False, indent=1)
    return len(ds)


# ------------------------------------------------------------------ mua thêm (luật nhồi lệnh kiểu B đã backtest)
def mua_them(vt, dn, kb, bay_gio=None):
    """
    → {"du": bool, "ly_do", "tu", "den", "so_cp", "cl", "gia_von_moi"} cho 1 vị thế thật.
    Đủ khi: lãi ≥ NGUONG_KHUNG_TUAN_R (tầng tuần, Quỹ Bứt Phá 2R) · đóng cửa hôm nay lập đỉnh đóng cửa mới kể từ ngày mua · cách lần mua gần nhất
    ≥ MUA_THEM_GIAN_CACH phiên · số lần mua thêm < MUA_THEM_TOI_DA · cắt lỗ hiện tại ≥ giá vốn BQ mới + phí.
    """
    from .vi_the import _ngay as ngay_vt, _phien_da_dong
    out = {"du": False, "ly_do": ""}
    if not kb or not kb.get("he_thoat") or dn is None or not vt.get("gia_von"):
        return out
    d = _phien_da_dong(dn, bay_gio)
    c = d.close
    gv, so_cp, lo = vt["gia_von"], vt["so_cp"], kb["cat_lo"]
    R = kb.get("R") or np.nan
    moc3 = gv + C.NGUONG_KHUNG_TUAN_R * R if R == R else np.nan
    if kb.get("tang", 0) < 2:
        out["ly_do"] = f"chưa – cần lãi ≥ {C.NGUONG_KHUNG_TUAN_R:g}R ({_f(moc3)}) rồi đóng cửa lập đỉnh mới"
        return out
    if int(vt.get("so_lan_mua_them") or 0) >= C.MUA_THEM_TOI_DA:
        out["ly_do"] = f"đã mua thêm {C.MUA_THEM_TOI_DA} lần – đủ"
        return out
    moc = ngay_vt(vt.get("ngay_mua_them")) or ngay_vt(vt.get("ngay_mua"))
    sau = c[c.index >= moc] if moc is not None else c
    if len(sau) < 2:
        return out
    dinh_truoc = float(sau.iloc[:-1].max())
    so_phien = len(sau) - 1
    if not c.iloc[-1] > dinh_truoc:
        out["ly_do"] = f"chờ đóng cửa > {_f(dinh_truoc)} (đỉnh từ lúc mua)"
        return out
    if so_phien < C.MUA_THEM_GIAN_CACH:
        out["ly_do"] = f"chờ đủ {C.MUA_THEM_GIAN_CACH} phiên từ lần mua gần nhất (mới {so_phien})"
        return out
    try:
        from ptcp.thong_ke import _chi_phi
        phi = _chi_phi() / 100
    except ImportError:
        phi = 0.003
    them = max(1, math.floor(so_cp * C.MUA_THEM_TY_LE))
    gia = float(c.iloc[-1])
    von_moi = (so_cp * gv + them * gia) / (so_cp + them)
    if lo < von_moi * (1 + phi):
        out["ly_do"] = f"chưa – cắt lỗ {_f(lo)} < giá vốn mới {_f(von_moi)} (+ phí): mua thêm sẽ có rủi ro lỗ"
        return out
    try:
        from ptcp.chien_luoc import lam_tron_buoc
        den = lam_tron_buoc(gia * 1.03, False)
    except ImportError:
        den = gia * 1.03
    return {"du": True, "ly_do": f"lãi ≥ {C.NGUONG_KHUNG_TUAN_R:g}R + đóng cửa lập đỉnh mới", "tu": gia, "den": den, "so_cp": them,
            "cl": lo, "gia_von_moi": von_moi}


# ------------------------------------------------------------------ vị thế đang giữ (riêng tư)
def dong_giu(vt, kb, mt):
    """Mã đang giữ – 1 dòng: mã giá · lãi/lỗ · hành động · cắt lỗ (+ mốc thoát tuần / ➕ mua thêm khi đủ). Tin gọn
    29/10/2026: ngày mua, giá vốn, mục tiêu tiếp nằm ở tin 📊 DANH MỤC (cùng hệ thoát ptcp) – không lặp ở đây."""
    from .vi_the import NHAN
    hanh = {"CAT_LO": "🔴 BÁN – chạm cắt lỗ", "BAN_TUAN": "🔴 BÁN ATO phiên tới – gãy MA10 tuần",
            "HET_HAN": "🟠 BÁN – lệnh không chạy", "DOI_CAT_LO": "GIỮ · dời cắt lỗ lên",
            "GAN_CAT_LO": "🟠 GIỮ – sát cắt lỗ, chuẩn bị bán", "GIU": "GIỮ",
            "BD_BAN": "🔻 BÁN ATO phiên tới – hệ bắt đáy"}.get(kb["muc"], NHAN.get(kb["muc"], ""))
    if kb["muc"] == "CHAM_CHUA_VE":               # chạm cắt lỗ lúc CP chưa về (T+2)
        from .vi_the import _ngay_ve
        hanh = f"🟠 GIỮ – chạm cắt lỗ, CP chưa về (T+2) → BÁN ATO phiên {_ngay_ve(kb)}"
    if kb["muc"] == "BAN_YEU_CAU":                # cột ban_ato của danh_muc.csv
        hanh = f"🔴 BÁN ATO phiên {pd.Timestamp(kb['ngay_lenh']):%d/%m} – theo yêu cầu"
    g, lo = _so(kb.get("gia")), _so(kb.get("cat_lo"))
    lai = kb.get("lai_lo_pct")
    lai = (f" {lai:+.1f}%" + (f" ({kb['lai_R']:+.1f}R)" if kb.get("lai_R") is not None and kb["lai_R"] == kb["lai_R"]
                              else "")) if lai is not None and lai == lai else ""
    if kb.get("bat_day"):                         # mã hệ bắt đáy: theo lệnh hệ, không cắt lỗ / nhồi như B
        ly = "; ".join(kb.get("ly_do") if kb["muc"] != "GIU" else [])
        return [f"🎣 {vt['ma']} {_f(g)}{lai} · " + (hanh if kb["muc"] != "GIU" else "GIỮ – hệ bắt đáy")
                + (f" ({ly})" if ly else "")]
    d = (f"{vt['ma']} {_f(g)}{lai} · {hanh}" + ("" if kb["muc"] == "DOI_CAT_LO" else " · Cắt lỗ") + f" {_f(lo)}"
         + (f" ({(lo / g - 1) * 100:+.1f}%)" if g == g and lo == lo and g else ""))
    if kb.get("he_thoat") and kb.get("tang", 0) >= 2 and (kb.get("nguong_ma10") or kb.get("ma10_tuan")):
        d += f" · bán ATO phiên đầu tuần sau nếu đóng cửa tuần < {_f(kb.get('nguong_ma10') or kb['ma10_tuan'])} (MA10 tuần)"
    if any("T+2" in x for x in kb.get("ghi_chu", [])):
        d += " · CP chưa về (T+2)"
    out = [d]
    if mt and mt.get("du"):
        out.append(f"   ➕ MUA THÊM {mt['so_cp']:,.0f} CP · vùng mua {_f(mt['tu'])} – {_f(mt['den'])} · cắt lỗ cả vị thế "
                   f"{_f(mt['cl'])} ({mt['ly_do']})")
    return out


# ------------------------------------------------------------------ tin tổng kết
def dong_su_kien(gia_ma, bay_gio):
    """
    gia_ma {mã: giá đóng cửa} → dòng báo trước GDKHQ trong SO_NGAY_BAO_QUYEN ngày tới (lịch VNDirect).
    Vùng / cắt lỗ trong tin là giá TRƯỚC GDKHQ – bot 15' tự quy đổi theo tỷ lệ khi tới ngày.
    """
    if not getattr(C, "BAO_SU_KIEN_QUYEN", False) or not gia_ma:
        return []
    try:
        from ptcp.su_kien_quyen import he_so_gia, sap_toi
    except ImportError:
        return []
    out = []
    for ma in sorted(gia_ma):
        try:
            sk = sap_toi(ma, getattr(C, "SO_NGAY_BAO_QUYEN", 10), bay_gio)
        except Exception as e:                                   # noqa: BLE001 – lịch lỗi không chặn tin
            from . import loi_phu
            loi_phu.ghi("lịch quyền sắp tới", e)
            continue
        for d, x in sk.items():
            qm = "quyền mua" in str(x.get("mo_ta", ""))
            if qm and x["he_so_cp"] == 1 and not x["tien"]:              # chỉ quyền mua: tỷ lệ giá theo tham chiếu sở hôm đó
                out.append(f"• {ma} GDKHQ {d:%d/%m}: {x['mo_ta'].split(' (')[0]} → giá theo tham chiếu sở ngày GDKHQ")
                continue
            f = he_so_gia(x, gia_ma[ma])
            out.append(f"• {ma} GDKHQ {d:%d/%m}: {x['mo_ta']} → giá × {f:.3f}"
                       + (f" (≈ {_f(gia_ma[ma] * f)})" if gia_ma[ma] == gia_ma[ma] and gia_ma[ma] else "")
                       + (f", số CP × {x['he_so_cp']:.2f}" if x["he_so_cp"] != 1 else "")
                       + (" + quyền mua (theo tham chiếu sở)" if qm else ""))
    return (["", "📅 SẮP GDKHQ – vùng / cắt lỗ tự quy đổi theo giá tham chiếu sở khi tới ngày"] + out) if out else []


def tin_tong_ket(ra, bay_gio, giu=None, kq_bt=None):
    """
    ra: chien_luoc_bot.chay_chien_luoc · giu: [(vt, kb, mt)] (None/[] → tin công khai) · kq_bt: ket_qua_backtest.json.
    → (tin đầy đủ, tin công khai) – tin công khai không có gì về danh mục (in ra log được).
    """
    dang_giu = {vt["ma"] for vt, _, _ in (giu or [])}
    st = None
    if giu:                                      # bản riêng: hết suất → mã ★ chỉ 1 dòng "theo dõi" (13/11/2026)
        hl = next((k["hieu_luc"] for k in ds_khuyen_nghi(ra) if k.get("hieu_luc") is not None), None)
        try:
            st = tinh_suat({vt["ma"]: vt for vt, _, _ in giu}, hl if hl is not None else bay_gio)
        except Exception as e:                   # noqa: BLE001 – không tính được suất → tin đủ như cũ
            from . import loi_phu
            loi_phu.ghi("suất Quỹ Bứt Phá (tin tổng kết)", e, an=True)
    nhoi = {vt["ma"] for vt, _, mt in (giu or []) if (mt or {}).get("du")}      # đủ điều kiện mua thêm
    day_du = _tin(ra, bay_gio, kq_bt, dang_giu, suat=st, nhoi=nhoi)
    ds = dong_suat(ra, giu)
    if ds:                                       # bản riêng: còn bao nhiêu suất → mua lần lượt theo ★ tới hết suất
        i = next((j for j, x in enumerate(day_du) if x.startswith(tuple(TIEU_DE[n] for n in NHOM_MUA))), len(day_du))
        day_du[i:i] = [ds, ""] if i < len(day_du) else ["", ds]
    if giu:                      # tin gọn 02/11/2026: chỉ mã CẦN LÀM – mã chỉ GIỮ đã có từng dòng ở tin 📊 DANH MỤC
        lam = [x for x in giu if (x[1] or {}).get("muc", "GIU") != "GIU" or (x[2] or {}).get("du")]
        day_du += ["", f"💼 ĐANG GIỮ {len(giu)} mã – " + (f"{len(lam)} mã cần làm:" if lam else "không có việc cần làm")
                   + " (từng mã: tin 📊 DANH MỤC)"]
        for vt, kb, mt in lam:
            day_du += dong_giu(vt, kb, mt)
        sk = dong_su_kien({vt["ma"]: (kb or {}).get("gia", np.nan) for vt, kb, _ in giu}, bay_gio)
        day_du += [x.replace("vùng / cắt lỗ tự quy đổi theo tỷ lệ khi tới ngày", "mã đang giữ: cắt lỗ / giá vốn đổi theo "
                             "tỷ lệ – danh_muc tự quy đổi") for x in sk]
    from . import loi_phu
    loi = loi_phu.dong_tin()                     # luật tạm không áp dụng vì phần phụ lỗi → chủ quỹ phải biết (bản riêng)
    return "\n".join(day_du).rstrip() + (f"\n\n{loi}" if loi else ""), "\n".join(_tin(ra, bay_gio, kq_bt, set())).rstrip()


def dong_suat(ra, giu):
    """'Phiên 20/10 (tuần 43): đã mua a/b mã mới tuần này → còn c suất · đang giữ d/e mã (+suất 💪) – mua lần lượt
    theo ★ tới hết suất' – theo danh mục thật (ngày mua trong tuần của phiên hiệu lực). Không có danh mục → None."""
    if giu is None:
        return None
    hl = next((k["hieu_luc"] for k in ds_khuyen_nghi(ra) if k.get("hieu_luc") is not None), None)
    if hl is None:
        return None
    tuan = pd.Timestamp(hl).isocalendar()[:2]
    st = tinh_suat({vt["ma"]: vt for vt, _, _ in giu}, hl)
    moi, td, so_ma, dp = st["moi"], st["td"], st["so_ma"], st["dp"]
    con, con_ma = max(td - moi, 0), max(so_ma - st["giu"], 0)
    goi_y = (f"mua tối đa {min(con, con_ma)} mã theo thứ tự ★1 → ★{min(con, con_ma)}" if min(con, con_ma) else
             ("hết suất tuần – chỉ chờ ✅ vào trễ tuần sau" if not con else
              f"đủ {so_ma} mã – chỉ mua thêm mã tín hiệu mạnh 💪 (suất dự phòng)"))
    return (f"Tuần {tuan[1]}: đã mua {moi}/{td} mã mới tuần này → còn {con} suất · đang giữ {st['giu']}/{so_ma} mã"
            + (f" (+{dp} suất dự phòng)" if dp else "") + f" → {goi_y}")


def tinh_suat(vt, bay_gio, mua_that=None):
    """Suất Quỹ Bứt Phá theo danh mục thật vt {mã: vị thế} + lệnh MUA thật (lenh_that.csv – mã mua rồi bán trong tuần vẫn
    tính mã mới) → {giu: số mã hệ B (mã hệ bắt đáy không tính), so_ma, dp: suất dự phòng cho tín hiệu mạnh, moi: mã mới
    trong tuần của bay_gio, td: tối đa mã mới / tuần} – đếm ở canh_bao/suat.py (dùng chung với nút đặt lệnh)."""
    from . import suat
    from .vi_the import bat_day_cua, doc_lenh_that
    mua_that = doc_lenh_that() if mua_that is None else mua_that

    def la_bd(m, n):
        v = vt.get(m) or {"ma": m, "ngay_mua": f"{n:%Y-%m-%d}" if n else None}
        return bool(bat_day_cua({**v, "ma": m}))
    giu, moi = suat.dem({m: v.get("ngay_mua") for m, v in vt.items()}, mua_that, pd.Timestamp(bay_gio).date(), la_bd)
    return {"giu": giu, "so_ma": int(_quy("QUY_SO_MA", 8)), "dp": int(_quy("QUY_SUAT_DU_PHONG", 1) or 0),
            "moi": moi, "td": int(_quy("QUY_MOI_TUAN_TOI_DA", 5))}


def het_suat(st):
    """Không còn suất THƯỜNG cho mã mới: đủ so_ma mã hoặc đã mua đủ td mã mới tuần này."""
    return st["giu"] >= st["so_ma"] or st["moi"] >= st["td"]


def tin_het_suat(st):
    """Tin 1 lần / ngày khi hết suất (người dùng 13/11/2026: đủ 8/8 thì báo đủ danh mục, chờ suất trống)."""
    giu, so_ma, td = st["giu"], st["so_ma"], st["td"]
    if giu < so_ma:                                                      # chỉ hết suất tuần
        return f"ĐÃ MUA ĐỦ {td} MÃ MỚI TUẦN NÀY – không mua mã mới tới tuần sau (đang giữ {giu}/{so_ma} mã)."
    con_dp = 0 if st["moi"] >= td else max(so_ma + st["dp"] - giu, 0)
    dau = f"DANH MỤC ĐỦ {giu}/{so_ma} MÃ" if giu == so_ma else f"DANH MỤC ĐỦ {giu} MÃ (tối đa {so_ma} + {st['dp']} dự phòng)"
    return (dau + " – hôm nay không mua mã mới" + (f", trừ tín hiệu mạnh (còn {con_dp} suất dự phòng)" if con_dp else "")
            + ". Khi bán bớt mã sẽ báo suất trống.")


def tin_co_suat(st, cho=()):
    """Tin khi vừa có suất trống (bán bớt mã / sang tuần mới) – kèm mã đang chờ suất sẽ báo ngay sau."""
    con = min(st["so_ma"] - st["giu"], st["td"] - st["moi"])
    return (f"CÓ SUẤT TRỐNG – đang giữ {st['giu']}/{st['so_ma']} mã, tuần này đã mua {st['moi']}/{st['td']} mã mới → "
            f"mua được {max(con, 0)} mã mới." + (f" Mã chờ suất báo ngay sau tin này: {', '.join(cho)}." if cho else ""))


def loc_suat_mua(ds, vt, bay_gio):
    """Mã MỚI báo MUA trong phiên (ds) → (được báo, bị bỏ [(mã, lý do)]) theo suất Quỹ Bứt Phá (tinh_suat): ≤ QUY_SO_MA
    mã hệ B + QUY_SUAT_DU_PHONG chỉ cho tín hiệu mạnh (manh_b), ≤ QUY_MOI_TUAN_TOI_DA mã mới / tuần – xét theo thứ tự ưu
    tiên, mã được báo chiếm suất. 13/11/2026: danh mục đã đủ suất mà tin 15' vẫn báo MUA mã mới kèm nút đặt lệnh – trước
    chỉ tin tổng kết ghi "đủ N mã". Danh mục rỗng / không đọc được → báo hết như cũ."""
    if not vt:
        return list(ds), []
    from . import suat
    from .diem_vao import _theo_uu_tien
    st = tinh_suat(vt, bay_gio)
    return suat.quyet(_theo_uu_tien(ds), st["giu"], st["moi"], st["so_ma"], st["dp"], st["td"])


def dong_thu_tu(ks):
    """'👉 THỨ TỰ MUA: ★1 FPT → ★2 HPG → ★3 VNM (+2 mã sau)' khi có ≥ 2 mã nhóm mua (mọi nhóm, theo hạng ưu tiên);
    1 mã hoặc không có hạng → None."""
    x = sorted((k for k in ks if k["nhom"] in NHOM_MUA and nhan_uu_tien(k.get("uu_tien"))), key=lambda k: k["uu_tien"])
    if len(x) < 2:
        return None
    sao = [k for k in x if nhan_uu_tien(k["uu_tien"]).startswith("★")]
    return ("👉 THỨ TỰ MUA: " + " → ".join(f"{nhan_uu_tien(k['uu_tien'])} {k['ma']}" for k in sao)
            + (f" (+{len(x) - len(sao)} mã sau)" if len(x) > len(sao) else ""))


def _tin(ra, bay_gio, kq_bt, dang_giu, suat=None, nhoi=frozenset()):
    d = ra["doc"]
    try:
        bt = cach_vao(kq_bt)[0]
    except ImportError:
        bt = None
    ks = ds_khuyen_nghi(ra)
    if dang_giu:                  # bản riêng (người dùng 13/11/2026): mã ĐANG GIỮ không nằm ở mục mua mới – trừ khi đủ điều
        # kiện mua thêm (nhoi – luật nhồi lệnh, chi tiết ở mục 💼 ĐANG GIỮ); bản công khai giữ nguyên
        ks = [k for k in ks if not (k["nhom"] in NHOM_MUA and k["ma"] in dang_giu and k["ma"] not in nhoi)]
    n = d["so_chi_bao"]
    w = ra["ty_trong"]
    chia = " + ".join(f"{ {'VNI': 'VN-Index', 'TIEN': 'tiền nhàn rỗi'}.get(k, k)} {w[k] * 100:.0f}%"
                      for k in ("A0", "B", "TIEN", "VNI")
                      if w.get(k, 0) > 0)
    hl = next((k["hieu_luc"] for k in ks if k["hieu_luc"] is not None), None)
    dong = [f"📊 TỔNG KẾT {pd.Timestamp(bay_gio):%d/%m} · VN-Index {_f(ra['vni'])} · {d['diem']}/{n} điểm · "
            f"CL{ra['cl']} ({chia})"]
    if d.get("dieu_kien_doi"):
        dong.append(f"↪ {d['dieu_kien_doi']}")
    ng = ra.get("di_ngang")
    if ng:
        dong.append(f"↔ VNI đi ngang (biên {ng['phien']} phiên {ng['bien']:.1f}% < {ng['nguong']:g}%) → chỉ lấy tín hiệu "
                    f"có MACD tuần > Signal" if ng["dang"] else
                    f"↗ VNI có xu hướng (biên {ng['phien']} phiên {ng['bien']:.1f}% ≥ {ng['nguong']:g}%) → lấy mọi "
                    f"tín hiệu MACD ngày")
    dn = dong_nhiet(ra.get("nhiet"))
    if dn:
        dong.append(dn)
    n_max = C.SO_MA_MOI_NHOM
    if any(k["nhom"] in NHOM_MUA for k in ks) and mo_ta_cach_vao(bt):
        dong.append(mo_ta_cach_vao(bt))
    tt = dong_thu_tu(ks) if suat is None or not het_suat(suat) else None     # hết suất: không có "thứ tự mua"
    if tt:
        dong += ["", tt]
    if sum(k["nhom"] in NHOM_MUA for k in ks) >= 2:                  # nghĩa ★ / 💪: 1 dòng ngắn (luật ở README)
        n_sao = getattr(C, "SO_MA_MOI_TUAN", 2)
        dong.append(f"   ★ = thứ tự nên mua, tối đa {n_sao} mã mới/tuần; #{n_sao + 1}+ chỉ khi mã ★ không vào được"
                    + (f" · 💪 = tín hiệu mạnh, đủ {_quy('QUY_SO_MA', 8)} mã vẫn được mua "
                       f"{_quy('QUY_SUAT_DU_PHONG', 1)} mã" if any(k["nhom"] in NHOM_MUA and k.get("manh_b") for k in ks)
                       else ""))
    for nhom in NHOM_MUA:
        x = [k for k in ks if k["nhom"] == nhom]
        if not x:
            continue
        atc = (" · vào trễ: lệnh ATC, huỷ nếu chạm cắt lỗ"
               if nhom != "MUA_MOI" and _quy("QUY_VAO_TRE_KHOP", "mo") == "dong" else "")
        dong += ["", (f"{TIEU_DE[nhom]} ({len(x)}) – đặt lệnh phiên {hl:%d/%m}" if hl is not None else
                      f"{TIEU_DE[nhom]} ({len(x)})") + atc]
        x = sorted(x, key=lambda k: (k["uu_tien"] if k.get("uu_tien") == k.get("uu_tien") and k.get("uu_tien")
                                     is not None else 999, k["rui_ro"] if k["rui_ro"] == k["rui_ro"] else 99))
        sao = [k for k in x if nhan_uu_tien(k.get("uu_tien")).startswith("★")]
        if not any(nhan_uu_tien(k.get("uu_tien")) for k in x):           # chưa xếp hạng → như cũ (đủ, tối đa n_max)
            sao = x[:n_max]
        if suat is not None and het_suat(suat):     # HẾT SUẤT (người dùng 13/11/2026: đủ 8/8 vẫn liệt kê ★ như lệnh mua → mua
            # nhầm): chỉ mã mạnh còn suất dự phòng đủ dòng, còn lại 1 dòng "chỉ theo dõi"
            con_dp = suat["moi"] < suat["td"] and suat["giu"] < suat["so_ma"] + suat["dp"]
            day = [k for k in sao if con_dp and k.get("manh_b")]
            dong += [dong_mua(k, dang_giu, bt) for k in day]
            theo = [k for k in x if k not in day]
            if theo:
                dong.append("   Hết suất – chỉ theo dõi, KHÔNG mua: " + " · ".join(
                    f"{(nhan_uu_tien(k.get('uu_tien')) + ' ').lstrip()}{k['ma']} {_f(k['tu'])}–{_f(k['den'])}"
                    for k in theo[:n_max]) + (f" · … +{len(theo) - n_max} mã" if len(theo) > n_max else ""))
            continue
        dong += [dong_mua(k, dang_giu, bt) for k in sao]                 # ★: đủ 3 dòng (30/10/2026)
        du = [k for k in x if k not in sao]                              # #6+ / quá n_max: 1 dòng (mua khi ★ không vào)
        if du:
            dong.append("   Dự phòng (chỉ khi mã ★ không vào được): " + " · ".join(
                f"{(nhan_uu_tien(k.get('uu_tien')) + ' ').lstrip()}{k['ma']} {_f(k['tu'])}–{_f(k['den'])}"
                for k in du[:n_max]) + (f" · … +{len(du) - n_max} mã" if len(du) > n_max else ""))
    cho = [k for k in ks if k["nhom"] == "CHO"]
    if cho:                                                          # 1 dòng: mã + vùng chờ
        dong += ["", f"{TIEU_DE['CHO']} ({len(cho)}): " + " · ".join(
            (f"{k['ma']} {_f(k['tu'])}–{_f(k['den'])}" if k.get("den") == k.get("den") and k.get("den") is not None
             else f"{k['ma']} chờ tín hiệu mới") for k in cho[:n_max]) + (f" · … +{len(cho) - n_max} mã"
                                                                         if len(cho) > n_max else "")]
    ko = [k for k in ks if k["nhom"] in ("DUOI_VON", "BAN")]
    if ko:
        dong.append(f"⛔ KHÔNG VÀO ({len(ko)}): " + ", ".join(k["ma"] for k in ko))
    ngoai = [k for k in ks if k["nhom"] == "NGOAI_TOP"]
    if ngoai:
        dong.append(f"⛔ Có tín hiệu nhưng bị lọc – ngoài top GTGD / RS nóng / biến động ({len(ngoai)}): "
                    + ", ".join(k["ma"] + (" (RS nóng)" if "RS 3T" in str(k.get("loc_quy", "")) else "")
                                + (" (biến động)" if "biến động mạnh" in str(k.get("loc_quy", "")) else "")
                                for k in ngoai))
    if not any(k["nhom"] in NHOM_MUA for k in ks):
        dong += ["", "Không có mã nào để mua phiên tới."]
    dong += dong_bat_day(ra.get("bat_day"), hl)
    dong += dong_su_kien({k["ma"]: k["gia"] for k in ks if k["nhom"] in NHOM_MUA + ("CHO",)}, bay_gio)
    # (bỏ đoạn giải thích luật cuối tin – người dùng 17/10/2026: tin ngắn; luật ở README / cau_hinh)
    return dong


def dong_bat_day(bd, hl=None):
    """Mục 🎣 HỆ BẮT ĐÁY (ptcp/bat_day.py – tiền B để không ≤ QUY_BD_TRAN_PCT % NAV, QUY_BD_SO_SUAT suất): lệnh MUA / BÁN
    ATO phiên tới, mã hệ đang giữ, việc đã làm mở cửa hôm nay. Chưa có tín hiệu & không giữ mã → 1 dòng. bd None (ptcp
    cũ / tắt) → []."""
    if not bd:
        return []
    tran, so = float(_quy("QUY_BD_TRAN_PCT", 0.0) or 0.0), int(_quy("QUY_BD_SO_SUAT", 6) or 6)
    if not tran:
        return []
    if bd.get("loi"):
        return ["", f"🎣 Hệ bắt đáy: chưa tính được ({bd['loi']})"]
    suat = tran / so
    if hl is None and bd.get("ngay"):
        hl = phien_ke(bd["ngay"])
    giu, ban, mua = bd.get("giu") or {}, bd.get("cho_ban") or {}, bd.get("cho_mua") or []
    lai = lambda v: (v["gia"] / v["gia_mua"] - 1) * 100 if v.get("gia") and v.get("gia_mua") else np.nan    # noqa: E731
    hom = [f"mua {', '.join(bd['mua_moi'])}"] if bd.get("mua_moi") else []
    hom += [f"bán {x['ma']} {x['lai_pct']:+.1f}% ({x['ly_do']})" for x in bd.get("lenh_moi") or []]
    if not giu and not mua and not hom:
        return ["", "🎣 Hệ bắt đáy: chưa có tín hiệu"]
    dong = ["", f"🎣 HỆ BẮT ĐÁY – tiền B để không, {so} mã × ≤ {suat:g}% NAV"
                + (f" · lệnh phiên {pd.Timestamp(hl):%d/%m}" if hl is not None else "")]
    if ban:
        dong.append("   🔻 BÁN ATO: " + " · ".join(f"{m} ({ly}, {lai(giu[m]):+.1f}%)" if m in giu else f"{m} ({ly})"
                                               for m, ly in ban.items()))
    if mua:
        gi = bd.get("giam_60p") or {}
        dong.append("   🟢 MUA ATO: " + " · ".join(m + (f" (−{abs(gi[m]):.0f}% từ đỉnh 60p)" if m in gi else "") for m in mua)
                    + f" → mỗi mã ≤ {suat:g}% NAV")
    con = {m: v for m, v in giu.items() if m not in ban}
    if con:
        dong.append(f"   Đang giữ ({len(con)}/{so}): " + " · ".join(
            f"{m} {pd.Timestamp(v['ngay_mua']):%d/%m} {lai(v):+.1f}% (phiên {int(v['phien']) + 1}/30)"
            for m, v in con.items()))
    if hom:
        dong.append("   Mở cửa hôm nay (hệ): " + " · ".join(hom))
    return dong


def cach_vao(kq_bt=None):
    """Cách vào 15' đang dùng: cấu hình cố định, hoặc tốt nhất theo backtest, hoặc mặc định."""
    from ptcp.diem_vao_15p import BIEN_THE, MAC_DINH
    if C.CACH_VAO_15P != "tu_dong" and C.CACH_VAO_15P in BIEN_THE:
        return C.CACH_VAO_15P, "cấu hình"
    b15 = (kq_bt or {}).get("15p") or {}
    top = b15.get("top_gtgd") or {}
    if top.get("tot_nhat") in BIEN_THE:                       # Quỹ Bứt Phá chỉ mua top GTGD → chọn theo đúng rổ đó
        return top["tot_nhat"], "tốt nhất theo backtest rổ top GTGD"
    tot = b15.get("tot_nhat")
    if tot in BIEN_THE:
        return tot, "tốt nhất theo backtest"
    return MAC_DINH, "mặc định – chưa backtest 15'"


def doc_ket_qua_backtest(path=None):
    try:
        with open(path or C.FILE_BACKTEST, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ nhật ký khuyến nghị chiến lược (công khai)
def ghi_nhat_ky(ra, path=None):
    """Ghi khuyến nghị nhóm mua & chờ (khi đổi) – chấm theo hệ thoát (ptcp/nhat_ky.cham_he_thoat). Trả số dòng ghi."""
    from ptcp import nhat_ky as nk
    from .nhat_ky import san_cua
    path = path or "lich_su_danh_gia.csv"
    n = 0
    for k in ds_khuyen_nghi(ra):
        if k["nhom"] not in NHOM_MUA + ("CHO",):
            continue
        info = {"cach_cham": nk.HE_THOAT, "chien_luoc": f"CL{ra['cl']}", "diem_tt": ra["doc"]["diem"],
                "nhom_hd": k["nhom"], "vung_tu": k["tu"], "vung_den": k["den"],
                "gia_kn_mua": k["gia"] if k["nhom"] in NHOM_MUA else np.nan, "gia_kn_ban": k["cl"],
                "muc_tieu_2": k["mt3"]}
        n += bool(nk.ghi_khuyen_nghi(k["ma"], ra["doc"]["ngay"], k["gia"], KHUYEN_NGHI[k["nhom"]], k["cl"], k["mt1"],
                                     C.KY_HAN_MUA, san_cua(k["ma"]), loai=C.LOAI_NHAT_KY_CL, path=path,
                                     chien_luoc=info))
    return n


FILE_SAO = "lich_su_sao.csv"
COT_SAO = ["thoi_diem", "ngay", "ma", "nhom", "hang", "sao", "manh_b"]


def ghi_sao(ra, path=None, bay_gio=None, giu_ngay=120):
    """Lưu thứ tự ưu tiên / ★ của nhóm mua mỗi lần tổng kết (công khai: chỉ khuyến nghị) – danh-muc so lệnh thật với ★
    (dmuc/tuan_thu.py). Cùng ngày dữ liệu ghi lại thì thay bản cũ; giữ giu_ngay ngày. Trả số dòng ghi."""
    path = path or FILE_SAO
    so_sao = getattr(C, "SO_MA_MOI_TUAN", 2)
    td = f"{pd.Timestamp(bay_gio) if bay_gio is not None else pd.Timestamp.now(tz='Asia/Ho_Chi_Minh').tz_localize(None):%Y-%m-%d %H:%M}"
    ngay = f"{pd.Timestamp(ra['doc']['ngay']):%Y-%m-%d}"
    moi = [{"thoi_diem": td, "ngay": ngay, "ma": k["ma"], "nhom": k["nhom"], "hang": int(k["uu_tien"]),
            "sao": int(k["uu_tien"] <= so_sao), "manh_b": int(bool(k.get("manh_b")))}
           for k in ds_khuyen_nghi(ra) if k["nhom"] in NHOM_MUA and k.get("uu_tien") == k.get("uu_tien")
           and k.get("uu_tien") is not None]
    try:
        cu = pd.read_csv(path, dtype=str, keep_default_na=False)
    except (OSError, ValueError):
        cu = pd.DataFrame(columns=COT_SAO)
    han = f"{pd.Timestamp(ngay) - pd.Timedelta(days=giu_ngay):%Y-%m-%d}"
    cu = cu[cu["ngay"].ne(ngay) & cu["ngay"].ge(han)]
    pd.concat([cu, pd.DataFrame(moi, columns=COT_SAO).astype(str)], ignore_index=True)[COT_SAO].to_csv(path, index=False)
    return len(moi)


# ------------------------------------------------------------------ khối lượng theo biến động
def he_so_kl(gia, atr, nua=False):
    """→ (hệ số khối lượng, ATR % / ngày). hệ số = min(1, ATR mục tiêu ÷ ATR% của mã) × (½ nếu nhóm 🟡)."""
    atr_pct = atr / gia * 100 if gia and atr == atr and atr else np.nan
    hs = 1.0
    if getattr(C, "KL_THEO_BIEN_DONG", False) and atr_pct == atr_pct and atr_pct > 0:
        hs = min(1.0, C.ATR_MUC_TIEU_PCT / atr_pct)
    return hs * (0.5 if nua else 1.0), atr_pct


def dong_khoi_luong(gia, cl, atr, nua=False, von_trieu=None, he_so_nhiet=None):
    """Dòng 'Khối lượng: …' cho tin mua (công thức + hệ số; có VON_TRIEU → số CP làm tròn lô 100).
    he_so_nhiet: hệ số nhiệt thị trường của tin tổng kết (< 1 → rủi ro/lệnh nhân theo)."""
    hs, atr_pct = he_so_kl(gia, atr, nua)
    rr = getattr(C, "RUI_RO_MOI_LENH_PCT", 1.0)
    if he_so_nhiet is not None and he_so_nhiet == he_so_nhiet and he_so_nhiet != 1:   # nhiệt × lọc Quỹ Bứt Phá (kể cả ×1,5)
        rr = round(rr * he_so_nhiet, 4)
    ly = []
    if getattr(C, "KL_THEO_BIEN_DONG", False) and atr_pct == atr_pct:
        ly.append(f"ATR {atr_pct:.1f}%/ngày" + (f" > {C.ATR_MUC_TIEU_PCT:g}% → giảm" if atr_pct > C.ATR_MUC_TIEU_PCT
                                                else f" ≤ {C.ATR_MUC_TIEU_PCT:g}% → đủ"))
    if nua:
        ly.append("nhóm 🟡 ½")
    if gia and cl == cl and 0 < cl < gia:              # tính sẵn: tỷ trọng % NAV = rủi ro % ÷ khoảng cách cắt lỗ %
        r_pct, rr_hs = (gia - cl) / gia * 100, rr * hs
        tt = min(rr_hs / r_pct * 100, _tran_ma_pct())
        s = (f"Khối lượng: mua {tt:.1f}% NAV (rủi ro {rr_hs:.2f}% ÷ cắt lỗ {r_pct:.1f}%"
             + (", chạm trần/mã" if tt >= _tran_ma_pct() - 1e-9 else "") + ")"
             + (f" – {', '.join(ly)}" if ly else ""))
    elif getattr(C, "KL_THEO_BIEN_DONG", False):
        s = f"Khối lượng: {rr:g}% vốn ÷ (giá mua − cắt lỗ) × {hs:.2f}" + (f" ({', '.join(ly)})" if ly else "")
    else:
        s = (f"Khối lượng: ½ – {rr / 2:g}% vốn ÷ (giá mua − cắt lỗ)" if nua else
             f"Khối lượng: {rr:g}% vốn ÷ (giá mua − cắt lỗ)")
    von = von_trieu if von_trieu is not None else getattr(C, "VON_TRIEU", None)
    if von and gia and cl == cl and cl < gia:
        cp = min(von * 1e6 * rr / 100 * hs / ((gia - cl) * 1000), von * 1e6 * _tran_ma_pct() / 100 / (gia * 1000))
        cp = int(cp)                                    # không tròn LÊN 1 lô (backtest von50: vượt rủi ro, kém hơn)
        if cp > 0:
            chan, le = cp // 100 * 100, cp % 100
            lo = (f"{chan:,.0f} lô chẵn + {le} lô lẻ" if chan and le else f"{cp} CP LÔ LẺ – 1 lô chẵn vượt rủi ro"
                  if not chan else f"{chan:,.0f} CP")
            s += f" ≈ {lo} (≈ {cp * gia / 1000:,.1f} triệu, mất ≈ {cp * (gia - cl) / 1000:,.1f} triệu nếu chạm cắt lỗ)"
    return s
