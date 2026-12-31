# -*- coding: utf-8 -*-
"""
NGUỒN DỮ LIỆU bảng thị trường (dò 05/11/2026 – workflow "Chan doan nguon" --bang_thi_truong):
  • Vietcap trading: bảng giá theo mã (≤ 400 mã / lần), chỉ số + độ rộng, nến 1' / ngày, nhóm VN30, tác động
    lên chỉ số (top 10 kéo / đè), khớp theo bước giá có tách MUA / BÁN chủ động, danh sách mã (sàn, mã ngành ICB cấp 2).
  • Vietcap IQ: tên ngành ICB, lịch sử ngày (giá đã điều chỉnh, khối ngoại), tự doanh theo mã.
  • CafeF: khối ngoại & tự doanh cả sàn HOSE theo ngày.
  • DNSE chart-api (DỰ PHÒNG vòng bảng, 29/12/2026): nến 1' chỉ số / phái sinh khi Vietcap lỗi (nen_dnse).
Đơn vị gốc: giá ĐỒNG; GTGD bảng giá / chỉ số TRIỆU đồng; giá trị khối ngoại / tự doanh ĐỒNG.
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

TV = "https://trading.vietcap.com.vn/api"
IQ = "https://iq.vietcap.com.vn/api/iq-insight-service/v1"
CAFEF = "https://cafef.vn/du-lieu/Ajax/PageNew/DataHistory/{loai}.ashx?Symbol={ma}&StartDate=&EndDate=&PageIndex=1&PageSize={so}"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 "
                   "Safari/537.36", "Accept": "application/json, text/plain, */*",
     "Referer": "https://trading.vietcap.com.vn/", "Origin": "https://trading.vietcap.com.vn"}
CHI_SO = ("VNINDEX", "VN30", "HNXUpcomIndex")
# 28/12/2026: 299 cổ phiếu HNX chuyển sang HOSE, HNX-Index / HNX30 ngừng tính (giữ giá 23/12) → bỏ khỏi bảng
_LUONG = threading.local()
_THE_HE = [0]                                 # tăng → mọi luồng tạo Session mới ở lần gọi sau (lam_moi_phien)


def _phien():
    s = getattr(_LUONG, "s", None)
    if s is None or getattr(_LUONG, "the_he", None) != _THE_HE[0]:
        if s is not None:
            s.close()
        s = _LUONG.s = requests.Session()
        _LUONG.the_he = _THE_HE[0]
    return s


def lam_moi_phien():
    """Bỏ Session HTTP đang dùng ở mọi luồng (cookie / kết nối giữ lâu bị hỏng) – lần gọi sau mở Session mới. Vòng bảng
    17/12/2026: 77 lượt liền Vietcap trả HTTP 400 cho cùng 1 máy chạy, máy khác vẫn gọi được."""
    _THE_HE[0] += 1


_GIOI_HAN = {"cho": None, "han": None}       # vòng bảng: giây chờ tối đa mỗi lần gọi · hạn chót lượt (time.monotonic)


def gioi_han(cho=None, han=None):
    """Vòng bảng (29/12/2026: Vietcap trả lời quá chậm với máy GitHub 09:00–13:30 – mỗi lần gọi chờ 30 giây × 3 lần, 1 lượt
    lỗi mất ~3,5 phút, lượt "thành công" mất tới 23 phút → bảng đứng 20–60 phút): cho = giây chờ tối đa mỗi lần gọi (thay
    timeout 30–60 của từng hàm), han = số giây còn lại của lượt – hết hạn thì lần gọi sau lỗi ngay, không thử lại. Gọi
    không tham số = bỏ giới hạn (mặc định – việc khác ngoài vòng bảng như cũ). Áp cho mọi luồng."""
    _GIOI_HAN["cho"] = cho
    _GIOI_HAN["han"] = None if han is None else time.monotonic() + han


def _cho(timeout):
    """Giây chờ của lần gọi này theo gioi_han | None (hết hạn lượt)."""
    t = timeout if _GIOI_HAN["cho"] is None else min(timeout, _GIOI_HAN["cho"])
    if _GIOI_HAN["han"] is not None:
        con = _GIOI_HAN["han"] - time.monotonic()
        if con < 1:
            return None
        t = min(t, con)
    return t


def goi(url, body=None, so_lan=3, timeout=30, headers=None):
    """GET (body None) / POST JSON → JSON; thử lại khi lỗi mạng / 5xx / 429 (trong giới hạn gioi_han nếu có)."""
    loi = None
    for k in range(so_lan):
        t = _cho(timeout)
        if t is None:
            loi = loi or ValueError("hết hạn lượt")
            break
        try:
            h = {**H, **(headers or {})}
            r = (_phien().post(url, json=body, headers=h, timeout=t) if body is not None
                 else _phien().get(url, headers=h, timeout=t))
            if r.status_code != 200:
                raise ValueError(f"HTTP {r.status_code}")
            return r.json() if r.content else None
        except (requests.RequestException, ValueError) as e:
            loi = e
            if str(e).startswith("HTTP 4") and "429" not in str(e):
                break
            if k < so_lan - 1:
                time.sleep(0.8 * 2 ** k)
    raise ValueError(f"{url.split('?')[0][-60:]}: {str(loi)[:80]}")


def _ds(j):
    if isinstance(j, list):
        return j
    if isinstance(j, dict):
        return j.get("data") if isinstance(j.get("data"), list) else (j.get("Data") or [])
    return []


def song_song(ham, ds, luong=8):
    """{phần tử: ham(phần tử)} chạy song song; phần tử lỗi bị bỏ."""
    out = {}

    def _mot(x):
        try:
            return x, ham(x)
        except Exception:                                           # noqa: BLE001 – nguồn lỗi 1 mã không chặn cả bảng
            return x, None

    with ThreadPoolExecutor(luong) as ex:
        for x, v in ex.map(_mot, list(ds)):
            if v is not None:
                out[x] = v
    return out


def tat_ca_ma():
    """[{symbol, board (HSX / HNX / UPCOM / DELISTED…), type (STOCK / ETF / CW / FU…), icbCode2, organShortName…}]"""
    return _ds(goi(f"{TV}/price/symbols/getAll"))


def bang_gia(ds_ma, lo=400):
    """Bảng giá [{listingInfo, matchPrice, bidAsk}] cho mọi mã (gọi theo lô)."""
    ds_ma = list(ds_ma)
    lo_ma = [ds_ma[i:i + lo] for i in range(0, len(ds_ma), lo)]
    kq = song_song(lambda i: _ds(goi(f"{TV}/price/symbols/getList", {"symbols": lo_ma[i]}, timeout=60)),
                   range(len(lo_ma)), luong=4)
    if _GIOI_HAN["han"] is not None and len(kq) < len(lo_ma):
        # vòng bảng (có hạn chót lượt): thiếu lô = bảng mất ~1/4 số mã mà vẫn "thành công" → lượt lỗi, lượt dự phòng giữ đủ
        raise ValueError(f"bảng giá thiếu {len(lo_ma) - len(kq)}/{len(lo_ma)} lô")
    return [x for i in sorted(kq) for x in kq[i]]


def chi_so(ds=CHI_SO):
    return _ds(goi(f"{TV}/price/marketIndex/getList", {"symbols": list(ds)}))


def nen(ma, khung="ONE_MINUTE", so_nen=400, timeout=30):
    """Nến gap-chart 1 mã / chỉ số: {t (unix, chuỗi), o, h, l, c, v, accumulatedValue (triệu), accumulatedVolume}."""
    j = goi(f"{TV}/chart/OHLCChart/gap-chart", {"timeFrame": khung, "symbols": [ma], "to": int(time.time()),
                                                 "countBack": int(so_nen)}, timeout=timeout)
    return j[0] if isinstance(j, list) and j else None


def nhom(ten):
    return [d.get("symbol") for d in _ds(goi(f"{TV}/price/symbols/getByGroup?group={ten}")) if d.get("symbol")]


def tac_dong(chi_so_="VNINDEX", nhom_="HOSE"):
    """{topUp: [{symbol, impact (điểm), matchPrice, refPrice…}], topDown: […]} – 10 mã mỗi chiều."""
    return goi(f"{TV}/market-watch/v2/IndexImpactChart/getData",
               {"symbol": chi_so_, "group": nhom_, "timeFrame": "ONE_DAY"}) or {}


def buoc_gia(ma):
    """Khớp theo bước giá cả phiên: [{priceStep, accumulatedVolume, accumulatedBuyVolume, accumulatedSellVolume}]."""
    return _ds(goi(f"{TV}/market-watch/AccumulatedPriceStepVol/getSymbolData", {"symbol": ma}))


def ten_nganh():
    """{mã ICB: tên tiếng Việt} mọi cấp (IQ sectors/icb-codes)."""
    return {str(d.get("name")): d.get("viSector") for d in _ds(goi(f"{IQ}/sectors/icb-codes")) if d.get("viSector")}


def lich_su_ngay(ma, so=260):
    """Lịch sử ngày IQ (mới → cũ): giá & giá điều chỉnh, KL / GT khớp, khối ngoại ròng (đồng)."""
    j = goi(f"{IQ}/company/{ma}/price-history?timeFrame=ONE_DAY&page=0&size={so}")
    d = j.get("data", j) if isinstance(j, dict) else j
    return d.get("content", d) if isinstance(d, dict) else d


def dong_cua(x):
    """Giá đóng cửa điều chỉnh của 1 dòng price-history. closePriceAdjusted của mã UPCoM là giá BÌNH QUÂN phiên (tham chiếu hôm
    sau; CC1 30/12/2026: 29,41 trong khi khớp cuối 27,0) → giá khớp cuối × hệ số điều chỉnh (cao điều chỉnh ÷ cao gốc)."""
    try:
        c, h, h0 = float(x["closePrice"]), float(x["highestPriceAdjusted"]), float(x["highestPrice"])
        if c > 0 and h > 0 and h0 > 0:
            return c * h / h0
    except (KeyError, TypeError, ValueError):
        pass
    return x.get("closePriceAdjusted") or x.get("closePrice")


def tu_doanh_ma(ma, so=20):
    j = goi(f"{IQ}/company/{ma}/proprietary-history?timeFrame=ONE_DAY&page=0&size={so}")
    d = j.get("data", j) if isinstance(j, dict) else j
    return d.get("content", d) if isinstance(d, dict) else d


def cafef(loai, ma="VNINDEX", so=25):
    """CafeF GDKhoiNgoai / GDTuDoanh theo ngày (mới → cũ)."""
    j = goi(CAFEF.format(loai=loai, ma=ma, so=so), headers={"Referer": "https://cafef.vn/", "Origin": "https://cafef.vn"})
    d = (j or {}).get("Data") or {}
    x = d.get("Data")
    if isinstance(x, dict):
        x = x.get("ListDataTudoanh") or []
    return x or []


DNSE = "https://services.entrade.com.vn/chart-api/v2/ohlcs"
# tên Vietcap → (loại, mã DNSE) – đo 29/12/2026: "HNXUpcomIndex" DNSE trả HTTP 400, phải dùng "UPCOM"
MA_DNSE = {"VNINDEX": ("index", "VNINDEX"), "VN30": ("index", "VN30"), "HNXUpcomIndex": ("index", "UPCOM"),
           "VN30F1M": ("derivative", "VN30F1M")}


def nen_dnse(ma, so_ngay=7, timeout=10, so_lan=2):
    """Nguồn DỰ PHÒNG của vòng bảng (Vietcap lỗi – 29/12/2026): nến 1' DNSE chart-api so_ngay ngày gần nhất của chỉ số /
    phái sinh (tên như Vietcap, MA_DNSE) → {t (unix giây), o, h, l, c, v} như gap-chart | None. Không theo gioi_han (gọi
    sau khi lượt Vietcap đã hết hạn), không gửi header trình duyệt (DNSE trả lời bình thường – đo 29/12/2026)."""
    loai, ky = MA_DNSE.get(ma, ("stock", ma))
    den = int(time.time())
    for k in range(so_lan):
        try:
            r = requests.get(f"{DNSE}/{loai}", params={"symbol": ky, "resolution": "1", "from": den - so_ngay * 86400,
                                                       "to": den}, timeout=timeout)
            if r.status_code == 200:
                j = r.json() or {}
                return {x: j.get(x) for x in ("t", "o", "h", "l", "c", "v")} if j.get("t") and j.get("c") else None
            if 400 <= r.status_code < 500 and r.status_code != 429:
                return None
        except (requests.RequestException, ValueError):
            pass
        if k < so_lan - 1:
            time.sleep(0.5)
    return None
