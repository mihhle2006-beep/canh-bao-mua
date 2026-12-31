# -*- coding: utf-8 -*-
"""
NHÌN TRƯỚC – biết lỗi TRƯỚC khi tới ngày (01/01/2027, chủ quỹ: "làm trước hệ thống, về sau có lỗi thì biết đường mà fix trước").
Các giám sát khác (dong_ho.GiamSat, suc_khoe, kiem_du_lieu) chỉ thấy lỗi ĐÃ xảy ra. Nhiều lỗi nằm sẵn trong code, tới ngày mới nổ:
sang năm mới, sau Tết 8 ngày nghỉ, danh sách nhập tay hết hạn. Mỗi thứ Bảy:
  1. DANH SÁCH NHẬP TAY (han_danh_sach): lịch họp Fed, mục tiêu GDP / CPI, lịch nghỉ lễ… sắp hết → nhắc trước NHAC ngày.
  2. CHẠY TRƯỚC NGÀY (moc_ngay → chay_moc): cả 3 bộ test (canh-bao-mua, gia_lap, danh-muc) dưới đồng hồ giả (faketime) ở các mốc
     sắp tới: đầu / cuối tháng, quý, năm, trước / trong / sau kỳ nghỉ lễ, nửa đêm VN (GitHub giờ UTC còn ngày hôm trước), 29/02.
     Test đạt hôm nay mà hỏng ở mốc sau → lỗi sẽ tới, báo đúng ngày.
CHỈ BÁO, không tự sửa. Có việc → 1 tin Telegram kênh hệ thống; không có → không gửi (tin gọn). Log công khai: chỉ số lượng.
  python cong_cu/nhin_truoc.py --goc canh-bao-mua=. --goc gia_lap=gia_lap --goc danh-muc=danh-muc [--gui] [--moc 2027-02-11]
  python cong_cu/nhin_truoc.py --chi_han            # chỉ phần 1 (không cần faketime)
"""
import argparse
import os
import re
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone

VN = timezone(timedelta(hours=7))
GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SO_NGAY, TOI_DA_MOC = 100, 14                                        # nhìn tới 100 ngày, + 2 mốc xa (đầu năm sau, 29/02)
HAN_CHAY = 900                                                       # giây / bộ test / mốc
# test không phụ thuộc ngày mà nặng (vài phút / lượt) hoặc cần trình duyệt → bỏ ở lượt này, Kiem thu hằng ngày vẫn chạy
BO_TEST = {"canh-bao-mua": ["tests/test_trinh_duyet_web.py"],
           "danh-muc": ["tests/test_bt_phan_bo.py", "tests/test_bt_cach_cam.py", "tests/test_bt_chon_ma_v13.py"]}


# ---------------------------------------------------------------- 1. danh sách nhập tay
def han_danh_sach(hom_nay, fomc, muc_tieu, nghi_json, nghi_du_phong, nghi_le):
    """→ [câu nhắc]. fomc: [ISO] · muc_tieu: {năm: …} · nghi_json: {ISO: tên} · nghi_du_phong: [date] (ptcp.ngay.DU_PHONG) · nghi_le: hàm
    năm → tuple date. Hàm thuần: nhận dữ liệu, không đọc file / mạng."""
    ra, sau = [], hom_nay.year + 1
    con = (date.fromisoformat(max(fomc)) - hom_nay).days if fomc else -1
    if con < 60:
        ra.append(f"Lịch họp Fed còn {max(con, 0)} ngày là hết, trang Fed chưa có lịch mới hoặc máy không đọc được – kiểm "
                  "vi_mo_kt.doc_lich_fed (canh-bao-mua thi_truong/)")
    if hom_nay.year not in muc_tieu or (hom_nay.month == 12 and sau not in muc_tieu):
        nam = hom_nay.year if hom_nay.year not in muc_tieu else sau
        ra.append(f"Chưa có mục tiêu GDP / CPI năm {nam} – bổ sung MUC_TIEU (canh-bao-mua thi_truong/vi_mo_kt.py)")
    can = hom_nay + timedelta(days=60)                               # Tết phải có trong lịch trước ≥ 60 ngày
    if sum(x.startswith(f"{can.year}-") for x in nghi_json) < 8:      # 1 năm có ≥ 10 ngày lễ T2–T6 (27/07 ghi tay sẵn vài năm: không tính đủ)
        ra.append(f"Lịch nghỉ chưa có năm {can.year} – kiểm job lich_nghi (cong_cu/ngay_nghi.json)")
    if not nghi_du_phong or max(nghi_du_phong).year < sau:
        ra.append(f"Lịch nghỉ dự phòng chưa có năm {sau} – bổ sung DU_PHONG (danh-muc ptcp/ngay.py)")
    for nam in (hom_nay.year, sau):                                  # nghỉ hằng năm từ 2027, thư viện holidays có thể thiếu
        if nam >= 2027 and not any(d.month == 7 and 27 <= d.day <= 29 for d in nghi_le(nam) if d.year == nam):
            ra.append(f"Lịch lễ thiếu 27/07/{nam} – kiểm NGHI_THEM (danh-muc ptcp/ngay.py)")
    return ra


def doc_han(hom_nay, dm=None, lay_fed=None):
    """Đọc danh sách thật trong code rồi gọi han_danh_sach. dm: thư mục danh-muc (có ptcp). lay_fed: hàm đọc lịch trên trang Fed (tự cập
    nhật – vi_mo_web.tai_lich_fed); None / lỗi → chỉ danh sách nhập tay."""
    for p in (GOC, dm):
        if p and p not in sys.path:
            sys.path.append(p)
    from cong_cu import ngay_nghi
    from ptcp import ngay
    from thi_truong import vi_mo_kt
    web = []
    if lay_fed:
        try:
            web = lay_fed()
        except Exception as e:                                       # noqa: BLE001
            print(f"⚠ không đọc được lịch Fed: {type(e).__name__}")
    return han_danh_sach(hom_nay, vi_mo_kt.gop_lich_fed(web), vi_mo_kt.MUC_TIEU, ngay_nghi.doc(), ngay.DU_PHONG, ngay.nghi_le)


# ---------------------------------------------------------------- 2. chạy trước ngày
def _utc(d, gio=3):
    return datetime(d.year, d.month, d.day, gio, tzinfo=timezone.utc)


def moc_ngay(hom_nay, nghi, so_ngay=SO_NGAY, toi_da=TOI_DA_MOC):
    """Các thời điểm (UTC) cần thử, tăng dần. nghi: tập date nghỉ lễ. 03:00 UTC = 10:00 VN (giữa phiên); 18:00 UTC = 01:00 VN hôm sau
    (máy GitHub giờ UTC còn ngày cũ). Quá toi_da → giữ kỳ nghỉ dài trước, rồi mốc gần trước."""
    nghi = set(nghi)
    la_nghi = lambda d: d.weekday() >= 5 or d in nghi                 # noqa: E731
    diem = {}                                                        # thời điểm → ưu tiên (nhỏ = giữ trước)

    def them(d, uu, gio=3):
        if d > hom_nay:
            diem[_utc(d, gio)] = min(uu, diem.get(_utc(d, gio), 9))
    het = hom_nay + timedelta(days=so_ngay)
    d = hom_nay + timedelta(days=1)
    while d <= het:
        if la_nghi(d) and not la_nghi(d - timedelta(days=1)):        # bắt đầu 1 kỳ nghỉ
            c = d
            while la_nghi(c):
                c += timedelta(days=1)
            if any(d + timedelta(days=i) in nghi for i in range((c - d).days)):     # có ngày lễ (cuối tuần thường thì bỏ)
                dai = (c - d).days >= 5
                them(c, 0 if dai else 2)                             # phiên đầu sau nghỉ
                them(d + timedelta(days=(c - d).days // 2), 1 if dai else 4)
                if dai:
                    them(d - timedelta(days=1), 1)
        if d.day == 1:
            them(d, 2 if d.month in (1, 4, 7, 10) else 3)
            them(d - timedelta(days=1), 3, gio=18)                   # 01:00 VN ngày 1, UTC còn tháng cũ
        d += timedelta(days=1)
    chon = sorted(sorted(diem, key=lambda x: (diem[x], x))[:toi_da])
    xa = [_utc(date(hom_nay.year + 1, 1, 4))]                         # năm sau: mọi thứ gắn cứng năm nay lộ ra
    nam = next(y for y in range(hom_nay.year, hom_nay.year + 9) if y % 4 == 0 and date(y, 2, 29) > hom_nay)
    if (date(nam, 2, 29) - hom_nay).days < 800:
        xa.append(_utc(date(nam, 2, 29)))
    return chon + [x for x in xa if x not in chon]


SHIM = '''import os, time
_goc, _lech = os.path.getmtime, float(os.environ.get("LECH_GIAY", 0))
_that = time.time() - _lech
def _tuoi(f):
    m = _goc(f)
    return m + _lech if abs(m - _that) < 7200 else m
os.path.getmtime = _tuoi
'''                                                                  # faketime không dời giờ file: file vừa ghi trông như cũ cả tháng


def lenh_test(moc, repo, so_nhan):
    """Câu lệnh pytest dưới đồng hồ giả ở moc (None = giờ thật)."""
    dau = ["faketime", "-f", f"@{moc:%Y-%m-%d %H:%M:%S}"] if moc else []
    return dau + [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-p", "_doi_gio", "-n", str(so_nhan),
                  *[f"--ignore={x}" for x in BO_TEST.get(repo, [])]]


def doc_hong(chu):
    """Đầu ra pytest → {tên test hỏng} (bỏ tham số trong ngoặc)."""
    return {re.sub(r"\[.*", "", m.group(1)) for m in re.finditer(r"^(?:FAILED|ERROR) (\S+)", chu, re.M)}


def chay_moc(moc, repo, thu_muc, tam, chi=None, so_nhan=4):
    """→ (tập test hỏng, đạt bao nhiêu). Pytest không chạy được (thoát ≥ 2, không có tên test) → {"(bộ test không chạy được)"}."""
    env = {**os.environ, "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1",
           "LECH_GIAY": str(int(moc.timestamp() - time.time()) if moc else 0),
           "PYTHONPATH": os.pathsep.join(x for x in (tam, os.environ.get("PYTHONPATH", "")) if x)}
    for k in [k for k in env if k.startswith("TELEGRAM_") or "TOKEN" in k or k == "CONG_KHAI"]:     # test không được gửi tin / gọi API thật;
        env.pop(k)                                                   # CONG_KHAI đổi hành vi vài test danh-muc
    lenh = lenh_test(moc, repo, so_nhan) + sorted(chi or [])
    try:
        r = subprocess.run(lenh, cwd=thu_muc, env=env, capture_output=True, text=True, timeout=HAN_CHAY)
    except subprocess.TimeoutExpired:
        return {"(bộ test chạy quá giờ)"}, 0
    m = re.search(r"(\d+) passed", r.stdout)
    hong = doc_hong(r.stdout)
    if r.returncode not in (0, 1) and not hong:
        hong = {"(bộ test không chạy được)"}
    return hong, int(m.group(1)) if m else 0


def so_moc(ds_moc, goc, chay):
    """chay(moc, repo, chi=None) → (tập hỏng, số đạt) → [(repo, test, mốc hỏng đầu tiên, mốc cuối còn đạt | None)]. Hỏng ngay hôm nay →
    không tính (Kiem thu đã báo). Hỏng ở mốc sau → chạy lại riêng test đó 1 lần, vẫn hỏng mới ghi."""
    ra, nen = {}, {r: chay(None, r)[0] for r in goc}
    truoc = None
    for m in ds_moc:
        for r in goc:
            moi = {t for t in chay(m, r)[0] - nen[r] if (r, t) not in ra}
            that = {t for t in moi if t.startswith("tests/")}
            if that:
                moi = (moi - that) | (chay(m, r, that)[0] & that)
            for t in moi:
                ra[(r, t)] = (m, truoc)
        truoc = m
    return [(r, t, m, tr) for (r, t), (m, tr) in sorted(ra.items(), key=lambda x: (x[1][0], x[0]))], nen


def tin(han, hong, hom_nay, url=""):
    """→ nội dung Telegram | "" (không có việc)."""
    if not han and not hong:
        return ""
    d = ["🔭 NHÌN TRƯỚC – lỗi sẽ tới nếu chưa sửa"]
    for r, t, m, tr in hong[:12]:
        ngay = m.astimezone(VN).date()
        d.append(f"• {ngay:%d/%m/%Y} (còn {(ngay - hom_nay).days} ngày): {r} {t.replace('tests/', '')}"
                 + (f" – mốc {tr.astimezone(VN):%d/%m} vẫn đạt" if tr else ""))
    if len(hong) > 12:
        d.append(f"• … và {len(hong) - 12} test nữa")
    d += [f"• {x}" for x in han]
    return "\n".join(d + ([url] if url else []))


def main(argv=None):
    p = argparse.ArgumentParser(description="Nhìn trước: danh sách sắp hết hạn, test hỏng khi tới ngày")
    p.add_argument("--goc", action="append", default=[], help="tên=thư mục (canh-bao-mua, gia_lap, danh-muc)")
    p.add_argument("--moc", default="", help="chỉ thử các mốc này (YYYY-MM-DD, cách nhau dấu phẩy)")
    p.add_argument("--chi_han", action="store_true")
    p.add_argument("--gui", action="store_true", help="gửi Telegram khi có việc")
    p.add_argument("--tam", default=os.environ.get("RUNNER_TEMP") or "/tmp")
    a = p.parse_args(argv)
    goc = dict(x.split("=", 1) for x in a.goc)
    hom_nay = datetime.now(VN).date()
    def lay_fed():
        from thi_truong.vi_mo_web import tai_lich_fed
        return tai_lich_fed()
    han = doc_han(hom_nay, os.path.abspath(goc["danh-muc"]) if "danh-muc" in goc else None, lay_fed)
    print(f"Danh sách nhập tay: {len(han)} mục cần bổ sung")
    hong = []
    if not a.chi_han and goc:
        from cong_cu import ngay_nghi
        with open(os.path.join(a.tam, "_doi_gio.py"), "w", encoding="utf-8") as f:
            f.write(SHIM)
        ds = ([_utc(date.fromisoformat(x.strip())) for x in a.moc.split(",")] if a.moc
              else moc_ngay(hom_nay, {date.fromisoformat(x) for x in ngay_nghi.doc()}))
        goc = {k: os.path.abspath(v) for k, v in goc.items()}

        def chay(m, r, chi=None):
            t = time.time()
            h, dat = chay_moc(m, r, goc[r], a.tam, chi, os.cpu_count() or 2)
            print(f"  {(m.astimezone(VN).strftime('%d/%m/%Y %H:%M') if m else 'hôm nay'):<16} {r:<13} đạt {dat} · hỏng {len(h)} · "
                  f"{time.time() - t:.0f} giây", flush=True)
            return h, dat
        hong, nen = so_moc(ds, goc, chay)
        if any(x == "(bộ test không chạy được)" for h in nen.values() for x in h):
            print("::error::bộ test không chạy được ngay cả ở giờ thật")
            return 1
    print(f"Lỗi sẽ tới: {len(hong)} test")
    nd = tin(han, hong, hom_nay, os.environ.get("URL", ""))
    if nd and a.gui:
        sys.path.append(GOC)
        from canh_bao.thong_bao import gui
        gui(nd, rieng_tu=True)
    elif nd and not os.environ.get("CONG_KHAI"):
        print(nd)
    return 0


if __name__ == "__main__":
    if GOC not in sys.path:
        sys.path.insert(0, GOC)
    sys.exit(main())
