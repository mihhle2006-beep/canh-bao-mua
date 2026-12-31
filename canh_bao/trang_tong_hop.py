# -*- coding: utf-8 -*-
"""
TRANG TỔNG HỢP – 1 file HTML tự chứa (không thư viện ngoài) gom những thứ đang rải rác qua Telegram & Excel:
  ① Sức khoẻ thị trường: điểm 8 chỉ báo, CL đang áp dụng, VN-Index đi ngang hay có xu hướng
  ② Tín hiệu hôm nay: danh sách mua phiên tới (tin tổng kết) + trạng thái điểm vào 15' trong phiên
  ③ Mã từ bộ lọc Bo_Loc: ngày thêm, hạn 4 phiên, đã đạt điểm mua chưa (ma_bo_loc.json)
  ④ Theo dõi khuyến nghị đã gửi: đủ danh sách lệnh giả định (theo_doi_kn.json)
  ⑤ Độ chính xác của bot: ĐÚNG/SAI theo từng loại tín hiệu (lich_su_danh_gia.csv) – CHỈ bản riêng, không lên web
  (chỉ bản RIÊNG) danh mục thật: lãi/lỗ, cắt lỗ, hành động – KHÔNG bao giờ ghi vào docs/

Chỉ đọc file trạng thái (không cần ptcp, không tải giá) → dựng lại được sau mỗi lần chạy, kể cả trong phiên.
Bản công khai: docs/index.html → bật GitHub Pages (Settings → Pages → Branch main, thư mục /docs).
"""
import html
import json
import os
import re

import numpy as np
import pandas as pd

from . import cau_hinh as C

FILE_RIENG = "trang_tong_hop_rieng.html"
FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' "
           "rx='7' fill='%232e7d32'/%3E%3Cpath d='M9 16.5l4.5 4.5L23 11.5' stroke='%23fff' stroke-width='3.2' fill='none' "
           "stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E")


IN_A4 = ("@media print{@page{size:A4 landscape;margin:8mm}body{background:#fff}main{max-width:none;margin:0;padding:0}"
         "header nav,body>main>nav{display:none}section{break-inside:avoid-page}h2{break-after:avoid}tr{break-inside:avoid}"
         "thead{display:table-header-group}img,svg{max-width:100%}}")


def a4(trang):
    """Màn hình: cuộn liền một mạch (chủ quỹ 27/11/2026 – trước chia tờ A4 bằng ptcp/kho_a4 → khoảng trắng lớn giữa các tờ);
    in / lưu PDF: khổ A4 ngang, mỗi mục không bị cắt ngang trang (CSS @media print)."""
    return trang.replace("</style>", IN_A4 + "</style>", 1)


def _f(x, le=2, dau=False):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return "–"
    if x != x:
        return "–"
    s = f"{x:+,.{le}f}" if dau else f"{x:,.{le}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")          # kiểu Việt Nam: 78.700,5


def _so_vn(s):
    """Số kiểu Anh trong câu (chi tiết chỉ báo do ptcp sinh – dùng chung tin Telegram) → kiểu Việt: 1,687.5 → 1.687,5 · 5.4% → 5,4%."""
    return re.sub(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d{1,2})(?!(?!R\b)\w|[.,]\d)",
                  lambda m: m[0].replace(",", "§").replace(".", ",").replace("§", "."), str(s))


def _ngay_gio(s):
    """"2026-12-29 15:20" → "15:20 29/12/2026" (như dòng cập nhật đầu trang); chuỗi khác giữ nguyên."""
    m = re.match(r"^(\d{4})-(\d\d)-(\d\d)[ T](\d\d:\d\d)", str(s or ""))
    return f"{m[4]} {m[3]}/{m[2]}/{m[1]}" if m else str(s or "")


def _e(x):
    return html.escape("" if x is None or (isinstance(x, float) and x != x) else str(x))


def _doc_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _doc_csv(path):
    try:
        return pd.read_csv(path, encoding="utf-8")
    except (OSError, ValueError, pd.errors.EmptyDataError):
        return pd.DataFrame()


def _sach(v):
    if isinstance(v, (pd.Timestamp, np.datetime64)):
        return f"{pd.Timestamp(v):%Y-%m-%d}"
    if isinstance(v, (np.floating, float)):
        return None if v != v else float(v)
    if isinstance(v, (np.integer, np.bool_)):
        return v.item()
    return v


# ------------------------------------------------------------------ lưu dữ liệu thị trường (gọi lúc tổng kết)
def ten_cong_khai(ten):
    """Tên chiến lược cho chỗ CÔNG KHAI (trang, JSON, log): bỏ phần tham số luật sau " – " (số mã tối đa, % rủi ro/lệnh,
    trần %/mã – chủ quỹ 11/2026: không đưa ngưỡng luật ra công khai); tin Telegram / Excel riêng vẫn ghi đủ."""
    return str(ten or "").split(" – ")[0].strip()


def luu_thi_truong(ra, bay_gio, ds=None, path=None):
    """Ghi điểm thị trường & toàn bộ khuyến nghị (đều CÔNG KHAI – đã có trong tin) vào trang_thai_chien_luoc.json."""
    path = path or C.FILE_TRANG_THAI_CL
    cu = _doc_json(path)
    d = ra["doc"]
    bang = d.get("bang")
    cu["thi_truong"] = {
        "ngay": f"{pd.Timestamp(d['ngay']):%Y-%m-%d}", "diem": int(d["diem"]), "so_chi_bao": int(d["so_chi_bao"]),
        "vni": _sach(ra.get("vni")), "cl": int(ra["cl"]), "ten_cl": ten_cong_khai(ra["ten_cl"][ra["cl"]]),
        "ty_trong": {k: _sach(v) for k, v in ra["ty_trong"].items()},   # điều kiện đổi CL (ngưỡng điểm) chỉ ở tin riêng
        "di_ngang": {k: _sach(v) for k, v in (ra.get("di_ngang") or {}).items()} or None,
        "nhiet": ra.get("nhiet"),
        "chi_bao": [{"ten": str(r["Chỉ báo"]), "dat": bool(r["Đạt"]), "chi_tiet": str(r.get("Chi tiết") or "")}
                    for _, r in bang.iterrows()] if bang is not None else [],
        "cap_nhat": f"{pd.Timestamp(bay_gio):%Y-%m-%d %H:%M}"}
    if ds is not None:
        cu["khuyen_nghi"] = [{k: _sach(k_[k]) for k in ("ma", "nhom", "tp", "gia", "tu", "den", "cl", "mt1", "mt3",
                                                         "rui_ro", "lai_ht", "ly_do", "hieu_luc") if k in k_}
                             for k_ in ds]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cu, f, ensure_ascii=False, indent=1)


# ------------------------------------------------------------------ độ chính xác
def do_chinh_xac(nk):
    """Nhật ký (lich_su_danh_gia.csv) → bảng theo loại + nhóm: số tín hiệu, đúng, sai, chờ, % đúng, TB lãi/lỗ."""
    if nk is None or not len(nk) or "ket_qua" not in nk:
        return pd.DataFrame(columns=["Loại", "Nhóm", "Tổng", "Đúng", "Sai", "Đang chờ", "Đúng %", "TB lãi/lỗ %"])
    nk = nk.copy()
    nk["nhom"] = nk.get("nhom", "").fillna("")
    out = []
    for (loai, nhom), g in nk.groupby(["loai", "nhom"], sort=True):
        kq = g.ket_qua.astype(str)
        dung, sai = int((kq == "ĐÚNG").sum()), int((kq == "SAI").sum())
        p = pd.to_numeric(g.loc[kq.isin(["ĐÚNG", "SAI"]), "ket_qua_pct"], errors="coerce").dropna()
        out.append({"Loại": loai, "Nhóm": nhom, "Tổng": len(g), "Đúng": dung, "Sai": sai,
                    "Đang chờ": int((kq == "ĐANG CHỜ").sum()),
                    "Đúng %": dung / (dung + sai) * 100 if dung + sai else np.nan,
                    "TB lãi/lỗ %": float(p.mean()) if len(p) else np.nan})
    return pd.DataFrame(out)


# ------------------------------------------------------------------ các khối HTML
COT_RONG = ("Lý do", "Hành động", "Ghi chú", "Chiến lược")           # điện thoại: cột chữ dài chiếm cả hàng thẻ


def _bang(cot, dong, lop="", the=False, an=()):
    """Bảng. Điện thoại (≤ 560 px): the=True → mỗi dòng 1 thẻ (ô có nhãn cột data-label, cột đầu = tiêu đề thẻ);
    còn lại giữ bảng, ẩn các cột trong `an` cho vừa màn hình."""
    if not dong:
        return '<p class="mo">Không có.</p>'

    def lop_o(i):
        c = cot[i] if i < len(cot) else ""
        k = (["rong"] if c in COT_RONG else []) + (["an-dt"] if c in an else [])
        return f' class="{" ".join(k)}"' if k else ""
    th = "".join(f"<th{lop_o(i)}>{_e(c)}</th>" for i, c in enumerate(cot))
    tr = "".join("<tr>" + "".join(f'<td data-label="{_e(cot[i]) if i < len(cot) else ""}"{lop_o(i)}>{c}</td>'
                                  for i, c in enumerate(d)) + "</tr>" for d in dong)
    kieu = "the-dt" if the else "gon-dt"
    return f'<div class="cuon"><table class="{kieu} {lop}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def _the(nhan, gia, phu="", lop=""):
    import re
    dai = " dai" if len(re.sub(r"<[^>]+>|&\w+;", "x", str(gia))) > 12 else ""     # chữ dài (VD nhiệt thị trường) → cỡ nhỏ hơn
    return (f'<div class="the {lop}"><div class="nhan">{_e(nhan)}</div><div class="gia{dai}">{gia}</div>'
            f'<div class="phu">{phu}</div></div>')


def _mau(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return ""
    return "" if x != x or x == 0 else ("tang" if x > 0 else "giam")


def _khoi_thi_truong(tt):
    if not tt:
        return '<p class="mo">Chưa có dữ liệu – chờ lần tổng kết 15:20 đầu tiên.</p>'
    w = tt.get("ty_trong") or {}
    TEN_TP = {"VNI": "VN-Index", "TIEN": "tiền nhàn rỗi"}
    chia = " · ".join(f"{TEN_TP.get(k, k)} {float(w[k]) * 100:.0f}%" for k in ("A0", "B", "TIEN", "VNI")
                      if float(w.get(k) or 0) > 0)
    n, d = tt["so_chi_bao"], tt["diem"]
    vach = "".join(f'<span class="{"bat" if i < d else ""}"></span>' for i in range(n))
    ng = tt.get("di_ngang")
    xu = ("↔ Đi ngang" if ng["dang"] else "↗ Có xu hướng") + f" (biên {_f(ng['bien'], 1)}%)" if ng else "–"
    the = (_the("VN-Index", _f(tt.get("vni")), f"phiên {pd.Timestamp(tt['ngay']):%d/%m/%Y}")
           + _the("Điểm thị trường", f"{d}/{n}", f'<span class="vach">{vach}</span>')
           + _the("Chiến lược", f"CL{tt['cl']}", _e(chia))
           + _the("Trạng thái VN-Index", _e(xu.split(" (")[0]), _e(xu[len(xu.split(" (")[0]):].strip(" ()")))
           + (_the("Nhiệt thị trường", _e(_nhiet_gon(tt["nhiet"])),
                   _so_vn(f"rủi ro/lệnh mới × {tt['nhiet'].get('he_so_tong', tt['nhiet'].get('he_so', 1)):g}"))
              if tt.get("nhiet") else ""))
    ds = "".join(f'<li class="{"dat" if c["dat"] else "truot"}"><b>{"✔" if c["dat"] else "✘"}</b> {_e(c["ten"])}'
                 + (f' <span class="mo">– {_e(_so_vn(c["chi_tiet"]))}</span>' if c.get("chi_tiet") else "") + "</li>"
                 for c in tt.get("chi_bao", []))
    return (f'<div class="luoi-the">{the}</div><p><b>{_e(ten_cong_khai(tt.get("ten_cl")))}</b>'
            + f'</p><ul class="chi-bao">{ds}</ul>')


def _nhiet_gon(nh):
    """Nhiệt thị trường 2 phần: dài hạn (VN-Index Tăng) · ngắn hạn (x/6)."""
    dai = nh.get("dai_han")
    ngan = f"ngắn hạn {nh['diem']}/{nh.get('so_chi_bao', 6)}"
    tt = (dai or {}).get("trang_thai") or ("Tăng" if (dai or {}).get("tang") else "Ngang")
    if dai and tt == "Tăng" and "nong" in dai:
        tt += " nóng" if dai["nong"] else " nhẹ"
    if dai and dai.get("doc_manh"):
        tt += ", MA50 dốc"
    return (f"dài hạn {tt} · " if dai else "") + ngan


NHOM_MUA = ("MUA_MOI", "VAO_NHU_MOI", "VAO_NUA")
TEN_NHOM = {"MUA_MOI": "🟢 Mua mới", "VAO_NHU_MOI": "✅ Vào như lệnh mới", "VAO_NUA": "🟡 Vào ½",
            "CHO": "⏳ Chờ điều chỉnh", "DUOI_VON": "⛔ HT đang lỗ", "BAN": "⛔ HT sắp bán",
            "NGOAI_TOP": "⛔ bị lọc (top GTGD / RS nóng / biến động)"}


def _mua_theo_sao(cl, kn=None):
    """Nhóm mua theo thứ tự ★ (thứ tự danh sách mua ds_mua của tin tổng kết) → (khuyến nghị [dict], {mã: hạng ★})."""
    kn = cl.get("khuyen_nghi") if kn is None else kn
    kn = kn if kn is not None else (cl.get("ds_mua") or {}).get("ma") or []
    mua = [k for k in kn if k.get("nhom") in NHOM_MUA]
    thu_tu = [k.get("ma") for k in (cl.get("ds_mua") or {}).get("ma") or [] if k.get("nhom") in NHOM_MUA]
    sao = {m: i for i, m in enumerate(thu_tu, 1)}
    mua.sort(key=lambda k: sao.get(k.get("ma"), 99))
    return mua, sao


def _sao(k, sao):
    return f"★{sao[k['ma']]} " if k.get("ma") in sao else ""


def _phien_mua(cl):
    """Phiên danh sách mua có hiệu lực (file ghi trúng ngày nghỉ lễ → phiên mở cửa lại); chưa có → None."""
    from .ma_bo_loc import phien_tu
    hl = (cl.get("ds_mua") or {}).get("hieu_luc")
    return phien_tu(hl) if hl else None


def _khoi_tin_hieu(cl, cb):
    kn = cl.get("khuyen_nghi")
    if kn is None:                                                   # file cũ: chỉ có danh sách mua
        kn = (cl.get("ds_mua") or {}).get("ma") or []
    hl = _phien_mua(cl)
    mua, sao = _mua_theo_sao(cl, kn)
    khac = [k for k in kn if k.get("nhom") not in NHOM_MUA]
    out = [(f"<h3>Danh sách mua phiên {pd.Timestamp(hl):%d/%m}" if hl else "<h3>Danh sách mua phiên tới")
           + ' <span class="mo">· ★ = thứ tự nên mua</span></h3>',
           _bang(["Mã", "Nhóm", "Giá", "Vùng mua", "Cắt lỗ", "MT 1R → 3R", "Lý do"],
                 [[f"<b>{_e(k['ma'])}</b>" + (f' <span class="sao">★{sao[k["ma"]]}</span>' if k["ma"] in sao else ""),
                   TEN_NHOM.get(k.get("nhom"), _e(k.get("nhom"))), _f(k.get("gia")),
                   f"{_f(k.get('tu'))}–{_f(k.get('den'))}", _f(k.get("cl")),
                   f"{_f(k.get('mt1'))} → {_f(k.get('mt3'))}", f'<span class="mo">{_e(_so_vn(k.get("ly_do") or ""))}</span>']
                  for k in mua], the=True)]
    bd = cl.get("bat_day")
    if isinstance(bd, dict):
        phan = [f"{t} {', '.join(_e(m) for m in ds)}" for t, ds in (("mua", bd.get("mua") or []),
                                                                  ("đang giữ", list(bd.get("giu") or {})),
                                                                  ("bán", list(bd.get("ban") or {}))) if ds]
        out.append(f'<p class="mo">🎣 Hệ bắt đáy: {" · ".join(phan) if phan else "chưa có tín hiệu"}</p>')
    if khac:
        out.append('<p class="mo">' + " · ".join(f"{TEN_NHOM.get(k.get('nhom'), _e(k.get('nhom')))} "
                                                 f"<b>{_e(k['ma'])}</b>" for k in khac) + "</p>")
    p = cb.get("_15p_hom_nay")
    if p and p.get("ds"):
        out += [f"<h3>Điểm vào 15' phiên {pd.Timestamp(p['ngay']):%d/%m} · cách vào {_e(p.get('cach_vao'))}</h3>",
                _bang(["Mã", "Nhóm", "Vùng", "Giá", "Trạng thái", "Giờ", "Giá mua", "Lý do"],
                      [[f"<b>{_e(r.get('Mã'))}</b>", _e(r.get("Nhóm")), _e(_so_vn(r.get("Vùng") or "")), _f(r.get("Giá")),
                        f'<span class="nhan-tt {"tang" if r.get("Trạng thái") == "MUA" else ""}">'
                        f'{_e(r.get("Trạng thái"))}</span>', _e(r.get("Giờ")), _f(r.get("Giá mua")),
                        f'<span class="mo">{_e(_so_vn(r.get("Lý do") or ""))}</span>'] for r in p["ds"]],
                      an=("Nhóm", "Vùng", "Giá", "Giờ"))]
    return "".join(out)


def _khoi_chinh_xac(nk):
    b = do_chinh_xac(nk)
    if not len(b):
        return '<p class="mo">Chưa có tín hiệu nào được chấm.</p>'
    dong = [[_e(r["Loại"]), _e(r["Nhóm"]), r["Tổng"], r["Đúng"], r["Sai"], r["Đang chờ"],
             (f'<span class="thanh"><i style="width:{r["Đúng %"]:.0f}%"></i></span> {_f(r["Đúng %"], 0)}%'
              if r["Đúng %"] == r["Đúng %"] else "–")
             + (' <span class="mo">(ít mẫu)</span>' if 0 < r["Đúng"] + r["Sai"] < 30 else ""),
             f'<span class="{_mau(r["TB lãi/lỗ %"])}">{_f(r["TB lãi/lỗ %"], 2, True)}%</span>'
             if r["TB lãi/lỗ %"] == r["TB lãi/lỗ %"] else "–"]
            for _, r in b.iterrows()]
    return _bang(["Loại", "Nhóm", "Tổng", "Đúng", "Sai", "Đang chờ", "Đúng %", "TB lãi/lỗ"], dong)


_RE_MO = re.compile(r"^(?P<bieu>\S+)\s+(?P<ma>[A-Z0-9]{3,5})\s+(?P<gia>[\d.,]+)\s*\|\s*(?P<lam>.+?)"
                    r"(?:\s*·\s*Cắt lỗ\s*(?P<cl>[\d.,]+))?\s*·\s*Đã vào lệnh:\s*(?P<ngay>\d{1,2}/\d{1,2})\s*giá vốn\s*"
                    r"(?P<von>[\d.,]+)\s*·\s*hiện (?:lãi|lỗ)\s*(?P<pct>[+-]?[\d.,]+)%\s*\((?P<r>[+-]?[\d.,]+)R\)(?P<them>.*)$",
                    re.DOTALL)
_RE_DONG = re.compile(r"^(?P<bieu>\S+)\s+(?P<ma>[A-Z0-9]{3,5})\s+–\s+mua\s+(?P<ngay_mua>\d{1,2}/\d{1,2})\s+giá\s+"
                      r"(?P<mua>[\d.,]+),\s*đã bán\s+(?P<ban>[\d.,–-]+)(?:\s+ngày\s+(?P<ngay_ban>\d{1,2}/\d{1,2}))?\s*"
                      r"\((?P<pct>[+-]?[\d.,]+)%\)")


def _so(x):
    try:
        return float(str(x).replace(",", ""))
    except ValueError:
        return float("nan")


def tach_theo_doi(mo, dong):
    """Dòng chữ theo_doi_kn (tin Telegram) → (lệnh mở [dict], lệnh vừa đóng [dict], dòng không tách được) – chỉ để trình
    bày; định dạng dòng đổi thì dòng đó hiện nguyên chữ."""
    a, b, le = [], [], []
    for d in mo:
        m = _RE_MO.match(str(d).strip())
        if m:
            x = m.groupdict()
            lam = x["lam"].strip()
            loai = "ban" if x["bieu"].startswith("🔴") or lam.startswith("BÁN") else \
                "giu" if lam.startswith("GIỮ") else "chu-y"
            a.append({**x, "lam": lam, "loai": loai, "pct_f": _so(x["pct"]), "them": x["them"].strip(" ·")})
        else:
            le.append(d)
    for d in dong:
        m = _RE_DONG.match(str(d).strip())
        (b.append({**m.groupdict(), "pct_f": _so(m["pct"])}) if m else le.append(d))
    thu_tu = {"ban": 0, "chu-y": 1, "giu": 2}
    a.sort(key=lambda x: (thu_tu[x["loai"]], -x["pct_f"] if x["pct_f"] == x["pct_f"] else 0))
    return a, b, le


def _khoi_theo_doi(tt):
    """Đủ danh sách "nếu đã mua theo khuyến nghị" (theo_doi_kn.tom_tat ghi tt["bang"])."""
    b = (tt or {}).get("bang") or {}
    mo, dong = b.get("dang_mo") or [], b.get("da_dong") or []
    if not mo and not dong:
        return '<p class="mo">Chưa có lệnh giả định nào đang mở.</p>'
    a, xong, le = tach_theo_doi(mo, dong)
    lai = [x["pct_f"] for x in a if x["pct_f"] == x["pct_f"]]
    tom = (f'<div class="tom"><span><b>{len(mo)}</b> lệnh đang mở</span>'
           + (f'<span class="tang"><b>{sum(v > 0 for v in lai)}</b> đang lãi</span>'
              f'<span class="giam"><b>{sum(v < 0 for v in lai)}</b> đang lỗ</span>'
              f'<span>TB <b class="{_mau(np.mean(lai))}">{_f(np.mean(lai), 1, True)}%</b></span>' if lai else "")
           + f'<span class="mo">cập nhật {_e(_ngay_gio(b.get("luc")))}</span></div>')
    nhan = {"ban": "chip giam", "chu-y": "chip vang", "giu": "chip tang"}
    bang = _bang(["Mã", "Hành động", "Giá", "Lãi/lỗ", "Cắt lỗ", "Vào lệnh", "Giá vốn", "Ghi chú"],
                 [[f"<b>{_e(x['ma'])}</b>", f'<span class="{nhan[x["loai"]]}">{_e(_so_vn(x["lam"]))}</span>', _e(_so_vn(x["gia"])),
                   f'<b class="{_mau(x["pct_f"])}">{_e(_so_vn(x["pct"]))}%</b> <span class="mo">({_e(_so_vn(x["r"]))}R)</span>',
                   _e(_so_vn(x["cl"] or "–")), _e(x["ngay"]), _e(_so_vn(x["von"])), f'<span class="mo">{_e(_so_vn(x["them"]))}</span>' if x["them"] else ""]
                  for x in a], the=True) if a else ""
    bang_dong = _bang(["Mã", "Mua", "Bán", "Kết quả"],
                      [[f"<b>{_e(x['ma'])}</b>", f"{_e(x['ngay_mua'])} · {_e(_so_vn(x['mua']))}",
                        f"{_e(x['ngay_ban'] or '–')} · {_e(_so_vn(x['ban']))}",
                        f'<b class="{_mau(x["pct_f"])}">{_e(_so_vn(x["pct"]))}%</b>'] for x in xong]) if xong else ""
    con = "".join(f"<li>{_e(_so_vn(d)).replace(chr(10), '<br>')}</li>" for d in le)
    return (tom + bang + (f"<h3>Vừa đóng</h3>{bang_dong}" if bang_dong else "")
            + (f'<ul class="chi-bao">{con}</ul>' if con else "")
            + '<p class="mo nho">Lệnh giả định: giá vào = mở cửa phiên sau khuyến nghị nếu trong vùng mua; thoát theo hệ thoát '
              'như danh mục thật.</p>')


def _khoi_tom_tat(cl, tdk):
    """Đầu trang – việc của phiên tới: mã mua (②) + lệnh giả định cần làm (④: bán / dời cắt lỗ / sát cắt lỗ)."""
    hl = _phien_mua(cl)
    mua, sao = _mua_theo_sao(cl)
    b = (tdk or {}).get("bang") or {}
    a, _, _ = tach_theo_doi(b.get("dang_mo") or [], [])
    lam = [x for x in a if x["loai"] != "giu"]
    if not mua and not lam:
        return ""
    o = []
    if mua:
        o.append(f'<div class="viec"><span class="nhan-viec tang">Mua{f" phiên {pd.Timestamp(hl):%d/%m}" if hl else ""}</span>'
                 + "".join(f'<span class="ma-chip">{_sao(k, sao)}'
                           f'<b>{_e(k["ma"])}</b> {_f(k.get("tu"))}–{_f(k.get("den"))}</span>' for k in mua) + "</div>")
    if lam:
        o.append('<div class="viec"><span class="nhan-viec giam">Cần làm</span>'
                 + "".join(f'<span class="ma-chip"><b>{_e(x["ma"])}</b> {_e(x["lam"].split(" – ")[0])}</span>'
                           for x in lam) + "</div>")
    return '<section id="tom-tat" class="tom-tat"><h2>Phiên tới</h2>' + "".join(o) + "</section>"


TEN_CL_LOC = {"quy_b": "Quỹ Bứt Phá", "xu_huong": "Xu hướng", "tuy_chinh": "Tùy chỉnh"}   # = bo_loc/gui_html.TEN_CL


def _ten_loc(x):
    """'quy_b' → 'Quỹ Bứt Phá'; 'xu_huong ½' → 'Xu hướng ½' (½ = nhóm mua thăm dò)."""
    x = str(x).strip()
    goc, _, du = x.partition(" ")
    return (TEN_CL_LOC.get(goc, goc) + (f" {du}" if du else "")).strip()


def _con_phien(hom_nay, het):
    """Số phiên giao dịch còn theo dõi (sau hôm nay tới hết hạn, gồm ngày hết hạn) – lịch lễ như canh_bao.ma_bo_loc."""
    if het < hom_nay:
        return -1
    try:
        from .ma_bo_loc import _lich_phien
        return len(pd.date_range(hom_nay + pd.Timedelta(days=1), het, freq=_lich_phien(hom_nay)))
    except Exception:                                                   # noqa: BLE001 – thiếu lịch lễ → ngày thường T2–T6
        return len(pd.bdate_range(hom_nay + pd.Timedelta(days=1), het))


def _khoi_bo_loc(bl, hom_nay=None, quet=None):
    """③ Bộ lọc quét định kỳ (bo_loc – quét toàn sàn HOSE + HNX mỗi phiên 15:02): kết quả lần quét gần nhất (ma_mua_bo_loc.json)
    + mã đang theo dõi (ma_bo_loc.json, hạn C.BO_LOC_SO_PHIEN phiên)."""
    ma = (bl or {}).get("ma") or {}
    hom_nay = pd.Timestamp(hom_nay).normalize() if hom_nay is not None else pd.Timestamp.today().normalize()
    dau = ""
    if quet and (quet.get("phien") or quet.get("ngay_quet")):
        moi = quet.get("ma") or {}
        dau = (f'<div class="viec"><span class="nhan-viec">Quét {pd.Timestamp(quet.get("phien") or quet["ngay_quet"]):%d/%m}</span>'
               f'<span class="mo">{_e(", ".join(_ten_loc(c) for c in quet.get("chien_luoc") or []))} · '
               f'{len(moi)} mã MUA</span>'
               + "".join(f'<span class="ma-chip"><b>{_e(m)}</b> {_e(", ".join(_ten_loc(c) for c in (v if isinstance(v, list) else [v])))}'
                         f'</span>' for m, v in sorted(moi.items())) + "</div>")
    if not ma:
        return dau + '<p class="mo">Chưa có mã nào đang theo dõi – quét định kỳ chạy 15:02 mỗi phiên.</p>'
    dong = []
    for m, v in sorted(ma.items(), key=lambda x: (x[1].get("het_han") or "", x[0])):
        het = pd.Timestamp(v["het_han"]) if v.get("het_han") else None
        con = _con_phien(hom_nay, het) if het is not None else None
        han = ("–" if het is None else f"{het:%d/%m}" + (
            ' <span class="canh-bao">(phiên cuối)</span>' if con == 0 else
            f' <span class="{"canh-bao" if con == 1 else "mo"}">(còn {con} phiên)</span>' if con and con > 0
            else ' <span class="canh-bao">(quá hạn)</span>'))
        dong.append([f"<b>{_e(m)}</b>", _e(", ".join(_ten_loc(c) for c in v.get("chien_luoc") or [])),
                     f"{pd.Timestamp(v['ngay_them']):%d/%m}" if v.get("ngay_them") else "–",
                     f"{pd.Timestamp(v['loc_gan_nhat']):%d/%m}" if v.get("loc_gan_nhat") else "–", han,
                     f'<span class="nhan-tt tang">✔ {pd.Timestamp(v["dat_mua"]):%d/%m}</span>' if v.get("dat_mua")
                     else '<span class="mo">chưa</span>'])
    return (dau + _bang(["Mã", "Chiến lược", "Thêm", "Lọc gần nhất", "Hạn", "Đạt điểm mua"], dong,
                        an=("Chiến lược", "Thêm", "Lọc gần nhất"))
            + f'<p class="mo nho">Quét định kỳ toàn sàn HOSE + HNX mỗi phiên 15:02; mã MUA được theo dõi {C.BO_LOC_SO_PHIEN} phiên kế '
              f'tiếp – lọc lại hoặc vào nhóm mua thì tính lại {C.BO_LOC_SO_PHIEN} phiên; hết hạn tự xoá. <b>½</b> = nhóm mua thăm dò '
              f'(½ vị thế).</p>')


def _khoi_rieng(giu):
    from .vi_the import NHAN
    dong = []
    for vt, kb, mt in giu:
        dong.append([f"<b>{_e(vt['ma'])}</b>", f"{vt['so_cp']:,.0f}".replace(",", "."), _f(vt.get("gia_von")),
                     _f(kb.get("gia")),
                     f'<span class="{_mau(kb.get("lai_lo_pct"))}">{_f(kb.get("lai_lo_pct"), 1, True)}%</span>',
                     _f(kb.get("cat_lo")), _e(NHAN.get(kb.get("muc"), kb.get("muc")))
                     + (" · ➕ đủ điều kiện mua thêm" if (mt or {}).get("du") else "")])
    return _bang(["Mã", "Số CP", "Giá vốn", "Giá", "Lãi/lỗ", "Cắt lỗ", "Hành động"], dong, the=True)


CSS = """
/* tông XANH LÁ + TRẮNG (không có chế độ tối) – cùng mã với ptcp/mau.py (1B5E20 · 2E7D32 · 66BB6A · E8F5E9) */
:root{--nen:#fff;--the:#fff;--chu:#17211b;--mo:#5c6b62;--vien:#C8E6C9;--nhan:#2E7D32;--nhan-dam:#1B5E20;
--nen-nhan:#E8F5E9;--tang:#2E7D32;--giam:#C62828;--vang:#9a6700;--vni:#8a94a3;color-scheme:light}
*{box-sizing:border-box}body{margin:0;background:var(--nen);color:var(--chu);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:1080px;margin:0 auto;padding:20px 16px 48px}
header{background:linear-gradient(135deg,#43A047,var(--nhan-dam));color:#fff;border-radius:14px;padding:18px 20px;
text-shadow:0 1px 2px rgba(0,60,20,.35)}
header h1{font-size:22px;margin:0}header p{margin:4px 0 0;color:#f0fff4}
nav{display:flex;gap:6px;flex-wrap:wrap;margin:16px 0}nav a{color:var(--nhan);text-decoration:none;font-weight:500;
padding:4px 12px;border:1px solid var(--vien);border-radius:999px;font-size:13px;background:var(--the)}
nav a:hover{background:var(--nen-nhan);border-color:var(--nhan)}
section{background:var(--the);border:1px solid var(--vien);border-radius:12px;padding:16px;margin:16px 0}
section h2{font-size:17px;margin:0 0 12px;padding-left:10px;border-left:4px solid var(--nhan)}
h3{font-size:14px;margin:18px 0 8px;color:var(--mo)}
.luoi-the{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px}
.the{border:1px solid var(--vien);border-radius:10px;padding:10px 12px;background:var(--nen-nhan)}
.the .nhan{font-size:12px;color:var(--mo)}
.the .gia{font-size:22px;font-weight:650;font-variant-numeric:tabular-nums;color:var(--nhan)}
.the .phu{font-size:12px;color:var(--mo)}
.vach{display:inline-flex;gap:3px;margin-top:4px}.vach span{width:14px;height:8px;border-radius:2px;
background:var(--vien)}.vach span.bat{background:var(--nhan)}
.chi-bao{list-style:none;padding:0;margin:8px 0 0;columns:2 280px}.chi-bao li{margin:2px 0;break-inside:avoid;padding-left:18px}.chi-bao li>b{float:left;margin-left:-18px}
.chi-bao .dat b{color:var(--tang)}.chi-bao .truot b{color:var(--giam)}
.cuon{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{padding:6px 8px;border-bottom:1px solid var(--vien);text-align:left;white-space:nowrap}
th{font-weight:600;color:var(--nhan);font-size:12px;background:var(--nen-nhan)}td{font-variant-numeric:tabular-nums}
tbody tr:hover td{background:var(--nen-nhan)}
.mo{color:var(--mo)}.tang{color:var(--tang)}.giam{color:var(--giam)}
.nhan-tt{padding:1px 6px;border-radius:4px;border:1px solid var(--vien)}
.nhan-tt.tang{background:var(--nen-nhan);border-color:var(--tang)}
.canh-bao{color:var(--vang)}.tot{color:var(--tang)}
.thanh{display:inline-block;width:60px;height:6px;background:var(--vien);border-radius:3px;vertical-align:middle}
.thanh i{display:block;height:100%;background:var(--tang);border-radius:3px}
.bieu-do{overflow-x:auto}svg{width:100%;min-width:520px;height:auto;margin-top:8px}svg text{fill:var(--mo);font-size:11px}
.luoi{stroke:var(--vien)}.truc{stroke:var(--mo);stroke-dasharray:3 3}
.dg-nav{fill:none;stroke:var(--nhan);stroke-width:2.2}.dg-vni{fill:none;stroke:var(--vni);stroke-width:1.6}
.chu-giai{font-size:12px;color:var(--mo)}.chu-giai span{display:inline-block;width:14px;height:3px;
margin:0 4px 3px 10px;vertical-align:middle}.k-nav{background:var(--nhan)}.k-vni{background:var(--vni)}
section.rieng{border-color:var(--vang)}footer{color:var(--mo);font-size:12px;text-align:center}
.the .gia.dai{font-size:16px;line-height:1.35}
@media (max-width:560px){.the .gia{font-size:19px}.the .gia.dai{font-size:15px}th,td{padding:5px 6px}
main{padding:12px 12px 40px}header{padding:12px 14px;border-radius:12px}header h1{font-size:18px}
nav{position:sticky;top:0;z-index:5;background:var(--nen);flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;
-webkit-overflow-scrolling:touch;margin:4px -12px;padding:8px 12px}   /* điện thoại: 1 hàng cuộn ngang, dính trên cùng */
nav::-webkit-scrollbar{display:none}nav a{white-space:nowrap;flex:none}
section{padding:12px;margin:12px 0}.luoi-the{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.luoi-the .the:last-child:nth-child(odd){grid-column:1/-1}}
/* giao diện 26/11/2026 – cùng bộ với Tra cứu mã / Bảng thị trường: thẻ nổi nhẹ (chỉ hình thức) */
@font-face{font-family:Inter;font-style:normal;font-weight:400 800;font-display:swap;src:url("ma/lib/inter-vi.woff2") format("woff2");unicode-range:U+0102-0103, U+0110-0111, U+0128-0129, U+0168-0169, U+01A0-01A1, U+01AF-01B0, U+0300-0301, U+0303-0304, U+0308-0309, U+0323, U+0329, U+1EA0-1EF9, U+20AB}
@font-face{font-family:Inter;font-style:normal;font-weight:400 800;font-display:swap;src:url("ma/lib/inter-latin.woff2") format("woff2");unicode-range:U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329, U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD}
body{font-family:Inter,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-font-smoothing:antialiased}
header{background:linear-gradient(100deg,#123f1a 0%,#1B5E20 32%,#2E7D32 72%,#43A047 100%);
box-shadow:0 8px 24px -10px rgba(16,60,24,.5)}header h1{letter-spacing:-.3px}
section{border-color:#dfeae2;border-radius:14px;box-shadow:0 1px 2px rgba(16,42,24,.05),0 2px 10px -3px rgba(16,42,24,.08)}
section h2{letter-spacing:-.1px}.the{border-color:#d3e6d6;border-radius:12px}
nav a{transition:background .12s,border-color .12s}th{letter-spacing:.03em}
header{display:flex;align-items:center;gap:12px;flex-wrap:wrap}header>div{flex:1 1 auto}
nav a.ngoai{border-style:dashed;color:var(--mo)}nav a.ngoai:hover{color:var(--nhan)}
.chuyen{display:flex;gap:2px;padding:3px;border-radius:999px;background:rgba(0,0,0,.2);box-shadow:inset 0 0 0 1px rgba(255,255,255,.12);
text-shadow:none;margin:0;position:static;overflow:visible}
.chuyen a{padding:4px 12px;border-radius:999px;color:#e8f5e9;font-size:12.5px;font-weight:550;white-space:nowrap;text-decoration:none;
border:0;background:none}
.chuyen a:hover{background:rgba(255,255,255,.14);color:#fff}
.chuyen a[aria-current=page]{background:#fff;color:#1B5E20;font-weight:650;box-shadow:0 1px 3px rgba(0,0,0,.18)}
@media (max-width:560px){.chuyen a[aria-current]{display:none}.chuyen a{padding:3px 10px;font-size:12px}}
/* thiết kế lại 29/11/2026: tóm tắt phiên tới · chip trạng thái · bảng thành thẻ trên điện thoại */
.tom-tat{background:linear-gradient(180deg,#f3faf4,#fff);border-color:#cfe5d3}
.viec{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:6px 0}
.nhan-viec{font-size:12px;font-weight:650;text-transform:uppercase;letter-spacing:.04em;padding:3px 10px;border-radius:999px;
color:#fff;background:var(--tang)}.nhan-viec.giam{background:var(--giam)}
.ma-chip{font-size:13px;padding:3px 10px;border-radius:999px;border:1px solid var(--vien);background:#fff;
font-variant-numeric:tabular-nums}.ma-chip b{color:var(--nhan-dam);margin-right:2px}
.chip{display:inline-block;font-size:12.5px;font-weight:550;padding:2px 9px;border-radius:999px;white-space:nowrap}
.chip.tang{background:var(--nen-nhan);color:var(--tang)}.chip.giam{background:#fdecea;color:var(--giam)}
.chip.vang{background:#fff4d6;color:var(--vang)}.sao{font-size:12px;font-weight:650;color:var(--vang);margin-left:4px}
.nhan-viec:not(.tang):not(.giam){background:var(--nhan-dam)}
.tom{display:flex;flex-wrap:wrap;gap:6px 16px;align-items:baseline;margin:0 0 10px;font-size:14px}
.tom b{font-size:17px;font-variant-numeric:tabular-nums}.nho{font-size:12.5px;margin:10px 0 0}
td.rong{white-space:normal;min-width:220px}
@media (max-width:560px){
.cuon:has(table.the-dt){overflow:visible}table.the-dt,table.the-dt tbody{display:block}table.the-dt thead{display:none}
table.the-dt tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:3px 10px;padding:8px 10px;margin:0 0 6px;
border:1px solid #dfeae2;border-radius:10px;background:#fff}
table.the-dt td{display:block;border:0;padding:0;white-space:normal;min-width:0;font-size:13.5px;line-height:1.35}
table.the-dt td::before{content:attr(data-label);display:block;font-size:10.5px;color:var(--mo);font-weight:500}
table.the-dt td:first-child{grid-column:1/-1;font-size:15px}
table.the-dt td:first-child::before,table.the-dt td[data-label="Hành động"]::before{display:none}
table.the-dt td:first-child:has(~[data-label="Hành động"]){grid-column:1}table.the-dt td.rong[data-label="Hành động"]{grid-column:2/-1;text-align:right}table.the-dt .chip{white-space:normal;border-radius:12px}
table.the-dt td.rong{grid-column:1/-1;font-size:12.5px}
table.the-dt td.rong::before{display:none}
.an-dt{display:none}table.gon-dt td.rong{min-width:0;font-size:12.5px}table.gon-dt th,table.gon-dt td{padding:5px 6px}
tbody tr:hover td{background:none}}
"""


# thanh dưới trên điện thoại – y hệt Bảng thị trường (trang_bang/index.html), chỉ bản công khai
THANH_DUOI = """<nav class="day" aria-label="Điều hướng nhanh"><a href="../bang-thi-truong/"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="8" height="11" rx="1.5"/><rect x="13" y="3" width="8" height="6" rx="1.5"/><rect x="13" y="11" width="8" height="10" rx="1.5"/><rect x="3" y="16" width="8" height="5" rx="1.5"/></svg>Thị trường</a><a href="ma/"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20.5 20.5l-4.6-4.6"/></svg>Tra cứu</a><a href="ma/#bieu-do"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 4v3M7 15v4M17 3v5M17 16v5"/><rect x="4.5" y="7" width="5" height="8" rx="1"/><rect x="14.5" y="8" width="5" height="8" rx="1"/></svg>Biểu đồ</a><a href="../bang-thi-truong/#theo-doi"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round" aria-hidden="true"><path d="M12 3.2l2.7 5.6 6.1.8-4.5 4.2 1.1 6.1L12 17l-5.4 2.9 1.1-6.1L3.2 9.6l6.1-.8z"/></svg>Theo dõi</a><details class="day-them"><summary><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>Thêm</summary><div class="nen" onclick="this.parentNode.open=false"><div class="muc"><a href="ma/#loc">Lọc cổ phiếu</a><a href="ma/#nganh">Ngành</a><a href="ma/#lich">Lịch sự kiện</a><a href="ma/#rrg">RRG</a><a href="ma/#danh-muc">Danh mục của tôi</a><a href="./" class=dang aria-current=page>Tổng hợp</a></div></div></details></nav>"""
CSS_THANH = """.day{display:none}
@media (max-width:600px){
  :root{--day:calc(56px + env(safe-area-inset-bottom,0px))}body{padding-bottom:var(--day)}.chuyen{display:none!important}
  .day{position:fixed;left:0;right:0;top:auto;bottom:0;margin:0;z-index:60;height:var(--day);padding:0 0 env(safe-area-inset-bottom,0px);display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:0;overflow:visible;background:#fff;border:0;border-top:1px solid #dfe5e1}
  .day>a,.day>button,.day summary{all:unset;box-sizing:border-box;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:3px;height:100%;color:#667085;font-size:12px;font-weight:550;line-height:1.2;text-align:center;cursor:pointer;-webkit-tap-highlight-color:transparent}
  .day svg{width:22px;height:22px;min-width:0;margin:0}.day .dang,.day [aria-pressed=true],.day details[open] summary{color:#1B5E20;font-weight:700}.day summary::-webkit-details-marker{display:none}
  .day>a:focus-visible,.day>button:focus-visible,.day summary:focus-visible{outline:2px solid #2E7D32;outline-offset:-3px;border-radius:10px}
  .day .nen{position:fixed;inset:0 0 var(--day);background:rgba(10,25,15,.45);display:flex;align-items:flex-end}
  .day .muc{flex:1;display:grid;grid-template-columns:1fr 1fr;gap:8px;padding:18px 16px;background:#fff;border-radius:18px 18px 0 0}
  .day .muc a{padding:14px;border:0;border-radius:12px;background:#f4f7f5;color:#1d2430;font-size:14px;font-weight:600;text-decoration:none}.day .muc a.dang{background:#e8f5e9}
}
@media (pointer:coarse) and (max-height:520px){.day{display:none}body{padding-bottom:0}}
"""


def tao(path=None, giu=None, bay_gio=None, kq_bt=None):
    """Dựng trang. giu = [(vt, kb, mt)] → thêm mục danh mục thật (chỉ dùng cho bản RIÊNG, không ghi vào docs/)."""
    path = path or (FILE_RIENG if giu else C.FILE_TRANG)
    cl, cb = _doc_json(C.FILE_TRANG_THAI_CL), _doc_json(C.FILE_TRANG_THAI)
    luc = pd.Timestamp(bay_gio) if bay_gio is not None else None
    muc = [("thi-truong", "① Sức khoẻ thị trường", _khoi_thi_truong(cl.get("thi_truong"))),
           ("tin-hieu", "② Tín hiệu hôm nay", _khoi_tin_hieu(cl, cb)),
           ("bo-loc", "③ Bộ lọc quét định kỳ", _khoi_bo_loc(_doc_json(getattr(C, "FILE_MA_BO_LOC", "")), luc,
                                                            _doc_json("ma_mua_bo_loc.json"))),
           ("theo-doi", "④ Theo dõi khuyến nghị đã gửi", _khoi_theo_doi(_doc_json("theo_doi_kn.json")))]
    if giu:                                                # độ chính xác ĐÚNG/SAI: chỉ bản riêng (06/11/2026 – không lên web)
        muc.append(("chinh-xac", "⑤ Độ chính xác của bot", _khoi_chinh_xac(_doc_csv("lich_su_danh_gia.csv"))))
        muc.insert(0, ("danh-muc", "💼 Danh mục thật (riêng tư)", _khoi_rieng(giu)))
    nav = "".join(f'<a href="#{i}">{_e(t)}</a>' for i, t, _ in muc)
    if not giu:                                            # bản công khai (docs/) – cùng site Pages với bảng thị trường
        nav += ('<a class="ngoai" href="ma/#bieu-do">Biểu đồ ↗</a>'
                '<a class="ngoai" href="../bang-thi-truong/#vi-mo">Vĩ mô ↗</a>')
    # nút chuyển trang – cùng kiểu Bảng thị trường / Tra cứu mã (bản riêng không có: mở từ file, không cùng site)
    chuyen = "" if giu else ('<nav class="chuyen" aria-label="Chuyển trang"><a href="../bang-thi-truong/">Thị trường</a>'
                             '<a href="ma/">Tra cứu mã</a><a href="./" aria-current="page">Tổng hợp</a></nav>')
    lop = {"danh-muc": ' class="rieng"'}
    than = _khoi_tom_tat(cl, _doc_json("theo_doi_kn.json")) + "".join(
        f'<section id="{i}"{lop.get(i, "")}><h2>{_e(t)}</h2>{k}</section>' for i, t, k in muc)
    trang = (f'<!doctype html><html lang="vi"><head><meta charset="utf-8">'
             f'<meta name="viewport" content="width=device-width,initial-scale=1">'
             f'<link rel="icon" href="{FAVICON}">'
             f'<title>Bảng tổng hợp{" (riêng)" if giu else ""}</title><style>{CSS}{"" if giu else CSS_THANH}</style></head><body><main>'
             f'<header><div><h1>Bảng tổng hợp cảnh báo</h1><p>Cập nhật '
             f'{f"{luc:%H:%M %d/%m/%Y}" if luc is not None else "–"} (giờ VN)'
             f'{" · bản RIÊNG – không chia sẻ" if giu else ""}</p></div>{chuyen}</header><nav>{nav}</nav>{than}'
             f'<footer>Công cụ tham khảo – không phải khuyến nghị đầu tư.</footer></main>{"" if giu else THANH_DUOI}</body></html>')
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(a4(trang))
    return path
