# -*- coding: utf-8 -*-
"""
VÒNG BẢNG THỊ TRƯỜNG – chạy ở repo bang-thi-truong (workflow bang.yml, bản gốc bang_rieng/bang.yml), người dùng
13/11/2026: bảng cập nhật ≤ 1 phút, workflow chạy ở bang-thi-truong thay vì ~170 lượt / ngày ở canh-bao-mua.
  • 1 job / buổi (sáng 08:35–11:36, chiều 12:35–15:12 – đồng hồ canh-bao-mua gọi; 29/12/2026: gọi sớm 25' trước giờ mở
    phiên – 22 & 25/12/2026 GitHub xếp hàng job chiều 23–25' mới chạy): nạp chuan_bi.json 1 lần (nhánh
    chuan-bi – canh-bao-mua đẩy sau lượt chuẩn bị 19:07), rồi mỗi CHU_KY giây trong giờ giao dịch: dung.chup() → nhánh
    "nhanh" p/<yyyymmdd>/<ô>.json (ô = giây trong ngày giờ VN // CHU_KY, mốc lúc chụp).
  • raw.githubusercontent.com cache 5' THEO ĐƯỜNG DẪN (bỏ qua ?t=) và cache cả 404 ~1' (đo 13/11/2026) → mỗi lượt 1 TÊN
    FILE MỚI; trang đọc ô (giờ máy − 25") – lượt đó đã đẩy xong – thiếu thì ô trước (trang_bang/index.html lay_o).
  • TRIEN_KHAI giây / lần + cuối buổi: nhánh du-lieu (trang + du_lieu.json) + gọi trien_khai.yml (Pages – bản nền khi mở
    trang, ngoài giờ giao dịch).
  • NẾN 1' HÔM NAY (trang Tra cứu mã khung 1' / 5' / 15' / 1 giờ – người dùng 13/11/2026): cùng lượt, song song với chụp
    bảng, tải nến phút từ 09:00 của SO_MA_NEN mã GTGD lớn nhất + mã đang giữ / bot / bộ lọc → n/<ngày>/<ô>/<MÃ>.json
    (mã hoá như phut_web: trang nối vào lịch sử phut/ của canh-bao-mua). DNSE / Vietcap không cho trình duyệt gọi thẳng
    (thiếu Access-Control-Allow-Origin – đo 13/11/2026) nên phải đi qua vòng này.
  • NGUỒN CHẬM / LỖI (29/12/2026): mỗi lần gọi Vietcap chờ ≤ CHO_GOI giây, cả lượt ≤ HAN_LUOT giây; Vietcap lỗi → lượt
    DỰ PHÒNG DNSE (dung.chup_du_phong: chỉ số + phái sinh + giá các mã có nến 1' hôm nay, phần khác giữ lượt Vietcap gần
    nhất); HAN_THOAT giây không có lượt Vietcap → thoát lỗi để đổi máy (chỉ lần chạy đầu).
  • Mã đang giữ (mục 💼): đọc từ du_lieu.json nhánh du-lieu (canh-bao-mua đẩy kèm mỗi lượt của nó); tín hiệu bot: file
    trang_thai_chien_luoc.json của canh-bao-mua (lấy lại TRIEN_KHAI giây / lần). Không cần token repo kín.
Token: GITHUB_TOKEN của bang-thi-truong (contents + actions: write) – gửi qua header, không ghi vào URL / log.
"""
import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

from . import dung, nguon, tinh

CHU_KY = 30                                   # giây / lượt chụp (chụp ~10–15 giây)
TRIEN_KHAI = 600                              # giây / lần cập nhật nhánh du-lieu + Pages
GIU_O = 12                                    # số file ô gần nhất giữ trên nhánh nhanh
GIU_O_NEN = 3                                 # số ô nến phút gần nhất giữ (mỗi ô 1 thư mục, 1 file / mã)
SO_MA_NEN = 60                                # nến 1' hôm nay: mã GTGD lớn nhất + mã đang giữ / bot / bộ lọc / ma_them.txt
FILE_BO_LOC = "ma_mua_bo_loc.json"
CUA_SO = ((8 * 60 + 35, 11 * 60 + 36), (12 * 60 + 35, 15 * 60 + 12))      # phút trong ngày: job chạy trong khoảng này
GIO_GD = ((9 * 60, 11 * 60 + 31), (13 * 60, 15 * 60 + 5))                # chụp khi đang giao dịch
LOI_LAM_MOI = 5                               # lỗi LIÊN TỤC ngần này lượt → mở Session HTTP mới (cookie / kết nối hỏng)
# 29/12/2026: Vietcap trả lời quá chậm với mọi máy GitHub 09:00–13:30 – mỗi lần gọi chờ 30 giây × 3 lần → 1 lượt lỗi ~3,5',
# lượt "thành công" tới 23' → bảng đứng 20–60'; 20 lượt lỗi liền (mốc thoát cũ, tưởng ~10') thành 70' và lượt tốt lẻ đếm lại
# từ 0 → không bao giờ thoát. Đo lượt bình thường: ~12 giây, lần gọi chậm nhất 6,6 giây.
CHO_GOI = 12                                  # giây chờ tối đa mỗi lần gọi Vietcap trong vòng (nguon.gioi_han)
HAN_LUOT = 60                                 # giây – hạn chót 1 lượt chụp Vietcap (quá → lượt lỗi, dùng dự phòng)
THU_LAI_VC = 120                              # Vietcap lỗi liền ≥ 2 lượt: lượt giữa chỉ dự phòng DNSE, ngần này giây thử lại
HAN_THOAT = 600                               # giây không có lượt Vietcap nào thành công → thoát LỖI ở lần chạy đầu: đồng hồ
                                              # (GiamSat, CHAY_LAI) chạy lại job 1 lần trên máy khác (17/12/2026: 1 máy bị
                                              # Vietcap trả HTTP 400 cả buổi); lần chạy lại thì không thoát
TRANG = ("index.html", "manifest.webmanifest", "icon-180.png", "icon-192.png", "icon-512.png")


def _phut(luc):
    return luc.hour * 60 + luc.minute


def cua_so(luc):
    """(đầu, cuối) phút của buổi chứa luc (T2–T6) | None."""
    if luc.weekday() >= 5:
        return None
    return next(((a, b) for a, b in CUA_SO if a <= _phut(luc) < b), None)


def dang_gd(luc):
    return luc.weekday() < 5 and any(a <= _phut(luc) < b for a, b in GIO_GD)


def o_cua(luc):
    """Ô CHU_KY giây trong ngày (giờ VN) của luc."""
    return (luc.hour * 3600 + luc.minute * 60 + luc.second) // CHU_KY


def ten_o(luc):
    return f"p/{luc:%Y%m%d}/{o_cua(luc):04d}.json"


def cho_toi_o_sau(luc):
    """Giây tới đầu ô kế tiếp + 1."""
    giay = luc.hour * 3600 + luc.minute * 60 + luc.second + luc.microsecond / 1e6
    return (o_cua(luc) + 1) * CHU_KY - giay + 1


class Git:
    """Đẩy 1 commit (ghi đè) lên 1 nhánh – mỗi nhánh 1 thư mục làm việc riêng; token qua http.extraheader."""

    def __init__(self, goc, repo, token, url=None):
        self.goc, self.url = goc, url or f"https://github.com/{repo}.git"
        self.hdr = "AUTHORIZATION: basic " + base64.b64encode(f"x-access-token:{token}".encode()).decode()
        self.co = set()

    def _g(self, thu_muc, *a, check=True):
        r = subprocess.run(["git", "-c", f"http.extraheader={self.hdr}", "-C", thu_muc, *a], capture_output=True,
                           text=True, timeout=120)
        if check and r.returncode:
            raise RuntimeError(f"git {a[0]} lỗi {r.returncode}: {r.stderr.strip()[-200:]}")
        return r

    def thu_muc(self, nhanh):
        d = os.path.join(self.goc, nhanh)
        if not os.path.isdir(os.path.join(d, ".git")):
            os.makedirs(d, exist_ok=True)
            subprocess.run(["git", "init", "-q", "-b", nhanh, d], check=True, capture_output=True)
            for k, v in (("user.name", "github-actions[bot]"),
                         ("user.email", "41898283+github-actions[bot]@users.noreply.github.com")):
                subprocess.run(["git", "-C", d, "config", k, v], check=True, capture_output=True)
        return d

    def doc(self, nhanh, duong):
        """Nội dung 1 file trên nhánh (bản mới nhất ở GitHub) | None."""
        d = self.thu_muc("_doc")
        if self._g(d, "fetch", "-q", "--depth", "1", self.url, nhanh, check=False).returncode:
            return None
        r = self._g(d, "show", f"FETCH_HEAD:{duong}", check=False)
        return r.stdout if not r.returncode else None

    def day(self, nhanh, thong_diep):
        """Commit thư mục nhánh (ghi đè commit trước – nhánh chỉ 1 commit) + đẩy."""
        d = self.thu_muc(nhanh)
        self._g(d, "add", "-A")
        self._g(d, "commit", "-q", "--allow-empty", *(["--amend"] if nhanh in self.co else []), "-m", thong_diep)
        self.co.add(nhanh)
        self._g(d, "push", "-qf", self.url, f"HEAD:{nhanh}")


def don_o(thu_muc, giu=GIU_O):
    """Chỉ giữ giu file ô mới nhất trong <thu_muc>/p (thư mục ngày cũ xoá hẳn)."""
    goc = os.path.join(thu_muc, "p")
    if not os.path.isdir(goc):
        return
    ds = sorted((ngay, f) for ngay in os.listdir(goc) for f in os.listdir(os.path.join(goc, ngay)))
    for ngay, f in ds[:-giu] if giu else ds:
        os.remove(os.path.join(goc, ngay, f))
    for ngay in os.listdir(goc):
        if not os.listdir(os.path.join(goc, ngay)):
            os.rmdir(os.path.join(goc, ngay))


def don_o_nen(thu_muc, giu=GIU_O_NEN):
    """Chỉ giữ giu thư mục ô mới nhất trong <thu_muc>/n/<ngày>/<ô>/ (ngày cũ xoá hẳn)."""
    goc = os.path.join(thu_muc, "n")
    if not os.path.isdir(goc):
        return
    ds = sorted((ngay, o) for ngay in os.listdir(goc) for o in os.listdir(os.path.join(goc, ngay)))
    for ngay, o in ds[:-giu] if giu else ds:
        shutil.rmtree(os.path.join(goc, ngay, o))
    for ngay in os.listdir(goc):
        if not os.listdir(os.path.join(goc, ngay)):
            os.rmdir(os.path.join(goc, ngay))


def ma_nen(out, so_ma=SO_MA_NEN, file_ra=None):
    """Mã lấy nến 1' hôm nay: so_ma mã GTGD trong phiên lớn nhất (bảng lọc của lượt trước; mã chưa có GTGD hôm nay – lượt
    dự phòng trên nền phiên trước – theo GTGD TB 20 phiên "gt20") + mã đang giữ (MA_GIU_FILE) + mã bot khuyến nghị
    (file_ra – du_lieu.json) + bộ lọc (ma_mua_bo_loc.json) + thi_truong/ma_them.txt."""
    from . import phut_web
    loc = (out or {}).get("loc") or {}
    cot = loc.get("cot") or []
    i_gt = cot.index("gt") if "gt" in cot else None
    i_20 = cot.index("gt20") if "gt20" in cot else None

    def gt(r):
        for j in (i_gt, i_20):
            if j is not None and j < len(r) and isinstance(r[j], (int, float)):
                return r[j]
        return None
    dong = [r for r in loc.get("dong") or [] if gt(r) is not None]
    top = [r[0] for r in sorted(dong, key=lambda r: -gt(r))[:so_ma]]
    them = phut_web.ma_them(them_file=os.environ.get("MA_GIU_FILE"), tin_hieu=file_ra,
                            bo_loc=FILE_BO_LOC if os.path.exists(FILE_BO_LOC) else None)
    return list(dict.fromkeys(top + them))


def nen_hom_nay(ds_ma, luc, luong=8, tai=None):
    """Nến 1' từ 09:00 hôm nay (giờ VN) tới luc của ds_ma → {MÃ: dict gọn phut_web.ma_hoa} (mã lỗi / chưa có nến bỏ)."""
    from concurrent.futures import ThreadPoolExecutor
    from . import phut_web
    tai = tai or (lambda m, tu, den: phut_web.tai(m, "1", tu, den, so_lan=1))
    import pandas as pd
    goc = pd.Timestamp(luc).normalize() + pd.Timedelta(hours=9) - tinh.LECH_GIO          # 09:00 VN → UTC
    tu = int(goc.tz_localize("UTC").timestamp()) if goc.tzinfo is None else int(goc.timestamp())
    den = tu + 7 * 3600

    def mot(m):
        try:
            x = tai(m, tu, den)
            return m, phut_web.ma_hoa(*x) if x and x[0] else None
        except Exception:                                               # noqa: BLE001 – 1 mã lỗi bỏ qua
            return m, None
    with ThreadPoolExecutor(luong) as ex:
        return {m: d for m, d in ex.map(mot, ds_ma) if d}


def ma_giu(du_lieu):
    """Mã đang giữ từ du_lieu.json (chuỗi JSON) nhánh du-lieu → list."""
    try:
        return [m for m in (json.loads(du_lieu or "{}").get("danh_muc") or []) if isinstance(m, str)]
    except ValueError:
        return []


def goi_trien_khai(repo, token, wf="trien_khai.yml"):
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/workflows/{wf}/dispatches",
                                 data=json.dumps({"ref": "main"}).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status in (200, 204)


class XuatGit:
    """Nơi xuất của vòng (bản thật): nhánh nhanh / du-lieu của repo bang-thi-truong."""

    def __init__(self, repo, token, goc, trang="trang_bang", file_giu=None):
        self.repo, self.token, self.trang, self.file_giu = repo, token, trang, file_giu
        self.git = Git(goc, repo, token)

    def lam_moi(self):
        """Mã đang giữ (nhánh du-lieu) → file MA_GIU_FILE; trang_thai_chien_luoc.json + trang mới nhất của canh-bao-mua."""
        ds = ma_giu(self.git.doc("du-lieu", "du_lieu.json"))
        if ds and self.file_giu:
            with open(self.file_giu, "w", encoding="utf-8") as f:
                f.write(",".join(ds))
        r = subprocess.run(["git", "fetch", "-q", "--depth", "1", "origin", "main"], capture_output=True, timeout=120)
        if not r.returncode:
            subprocess.run(["git", "checkout", "-q", "FETCH_HEAD", "--", dung.FILE_CHIEN_LUOC, self.trang],
                           capture_output=True, timeout=60)
        return len(ds)

    def nhanh(self, ten, du_lieu, nen=None):
        """ten p/<ngày>/<ô>.json; nen {MÃ: dict gọn} → n/<ngày>/<ô>/<MÃ>.json (cùng 1 commit)."""
        d = self.git.thu_muc("nhanh")
        os.makedirs(os.path.dirname(os.path.join(d, ten)), exist_ok=True)
        with open(os.path.join(d, ten), "w", encoding="utf-8") as f:
            f.write(du_lieu)
        if nen:
            tm = os.path.join(d, "n", ten[2:-5])
            os.makedirs(tm, exist_ok=True)
            for m, x in nen.items():
                with open(os.path.join(tm, f"{m}.json"), "w", encoding="utf-8") as f:
                    json.dump(x, f, separators=(",", ":"))
        don_o(d)
        don_o_nen(d)
        self.git.day("nhanh", f"Bảng {ten}")

    def ban_nen(self):
        """du_lieu.json bản Pages (nhánh du-lieu – lượt gần nhất, có thể phiên trước): nền của lượt dự phòng khi vòng chưa
        có lượt Vietcap nào → dict | None."""
        try:
            return json.loads(self.git.doc("du-lieu", "du_lieu.json") or "null")
        except ValueError:
            return None

    def nghi(self, ngay):
        """Ngày nghỉ: 1 commit "Nghỉ <ngày>" nhánh nhanh (đồng hồ thấy → không báo bảng đứng)."""
        self.git.thu_muc("nhanh")
        self.git.day("nhanh", f"Nghỉ {ngay}")

    def nen(self, file_du_lieu):
        d = self.git.thu_muc("du-lieu")
        for t in TRANG:
            if os.path.exists(os.path.join(self.trang, t)):
                shutil.copy(os.path.join(self.trang, t), d)
        with open(os.path.join(d, "index.html"), encoding="utf-8") as f:
            h = f.read()
        with open(os.path.join(self.trang, "index.html"), "rb") as f:
            ban = hashlib.sha1(f.read()).hexdigest()[:10]
        with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
            f.write(h.replace("__BAN__", ban))
        shutil.copy(file_du_lieu, os.path.join(d, "du_lieu.json"))
        self.git.day("du-lieu", f"Bảng thị trường {tinh.gio_vn():%Y-%m-%d %H:%M}")
        return goi_trien_khai(self.repo, self.token)


class LoiLienTuc(RuntimeError):
    """HAN_THOAT giây không có lượt Vietcap nào thành công (lần chạy đầu) – thoát lỗi để đồng hồ chạy lại job trên máy khác."""


def vong(cb, xuat, file_ra, luc_fn=tinh.gio_vn, ngu=time.sleep, chup=None, so_luot=0, in_ra=print, nen_fn=None,
         du_phong=None, nen_goc=None, lan_chay=1):
    """so_luot > 0: chạy thử đúng so_luot lượt bất kể giờ (rồi cập nhật nền). nen_fn(ds_mã, luc) → {MÃ: nến 1' hôm nay}
    (None = nen_hom_nay; chạy song song với chụp, danh sách mã theo bảng lượt trước). → (số lượt đẩy được, số lượt lỗi).
    Mỗi lượt Vietcap: mỗi lần gọi chờ ≤ CHO_GOI giây, cả lượt ≤ HAN_LUOT giây (nguon.gioi_han – 29/12/2026).
    du_phong(cb, nền, luc, nến_mã, ra=file_ra) → du_lieu (dung.chup_du_phong – DNSE): lượt Vietcap lỗi → đẩy lượt dự phòng
    trên nền lượt trước (chưa có → nen_goc(): bản Pages); đang lỗi liền ≥ 2 lượt → lượt giữa chỉ dự phòng, THU_LAI_VC
    giây thử lại Vietcap 1 lần. None = không dự phòng (lượt lỗi không đẩy gì).
    Lỗi liên tục: mỗi LOI_LAM_MOI lượt Vietcap lỗi → mở Session HTTP mới; HAN_THOAT giây không có lượt Vietcap nào thành
    công → LoiLienTuc ở lần chạy đầu (lan_chay = GITHUB_RUN_ATTEMPT 1: đồng hồ chạy lại trên máy khác), lần chạy lại thì
    không thoát (29/12/2026: mọi máy GitHub cùng chậm – đổi máy không giúp, dự phòng chạy tới hết buổi). Chạy thử không thoát."""
    from concurrent.futures import ThreadPoolExecutor
    chup = chup or dung.chup
    nen_fn = nen_fn or nen_hom_nay
    if du_phong is not None and nen_goc is None:
        nen_goc = getattr(xuat, "ban_nen", None)
    ex = ThreadPoolExecutor(1)
    out_truoc = dang = nen_cu = lan_vc = lan_tot = goc_pages = None
    luot = loi = lien = dp = so_vong = 0
    lan_nen, chot, da_bao, dang_dp = None, False, False, False
    in_ra(f"Mã đang giữ: {xuat.lam_moi()} mã")
    if nen_goc is not None:                                             # bản Pages: nền lượt dự phòng đầu + mã lấy nến
        try:
            goc_pages = nen_goc() or {}
        except Exception as e:                                          # noqa: BLE001
            in_ra(f"⚠ bản nền Pages: {type(e).__name__}")
            goc_pages = {}
    while True:
        luc = luc_fn()
        if so_luot:
            if so_vong >= so_luot:
                break
        else:
            cs = cua_so(luc)
            if cs is None:
                break
            if not dang_gd(luc):
                if _phut(luc) >= 15 * 60 + 5 and not chot:          # chốt phiên (ATC, thoả thuận) – 1 lượt rồi thôi
                    chot = True
                else:
                    ngu(min(60.0, max(1.0, (cs[1] - _phut(luc)) * 60.0)))
                    continue
        so_vong += 1
        lan_tot = lan_tot or luc                                    # mốc "chưa có lượt Vietcap nào thành công"
        t0 = time.monotonic()
        thu_vc = du_phong is None or lien < 2 or lan_vc is None or (luc - lan_vc).total_seconds() >= THU_LAI_VC
        out = loi_vc = None
        cua_luot = dang is None or dang.done()                          # lượt nến trước còn chạy (nguồn chậm) → bỏ lượt này
        if cua_luot:
            dang = ex.submit(nen_fn, ma_nen(out_truoc or goc_pages, file_ra=file_ra if os.path.exists(file_ra) else None),
                             luc)
        if thu_vc:
            lan_vc = luc
            nguon.gioi_han(CHO_GOI, HAN_LUOT)
            try:
                out = chup(cb, file_ra, luc=luc, in_tien_do=lambda *_: None)
            except Exception as e:                                      # noqa: BLE001 – 1 lượt lỗi, lượt sau chạy tiếp
                loi_vc = e
            finally:
                nguon.gioi_han()
        nen = None
        if cua_luot:                                                    # chụp lỗi vẫn chờ lượt nến xong (không chồng lượt)
            try:
                nen = dang.result(timeout=10 if out is not None else 20)
            except Exception as e:                                      # noqa: BLE001 – lượt này không có nến phút
                in_ra(f"⚠ nến phút {luc:%H:%M:%S}: {type(e).__name__}")
        nen_cu = nen or nen_cu
        if loi_vc is not None:
            loi += 1
            lien += 1
            in_ra(f"⚠ lượt {luc:%H:%M:%S}: {type(loi_vc).__name__}: {str(loi_vc)[:150]}")
            if not so_luot and lien % LOI_LAM_MOI == 0:
                nguon.lam_moi_phien()
                in_ra(f"↻ {lien} lượt lỗi liên tục → mở kết nối mới tới nguồn")
        elif out is not None:
            lien, lan_tot = 0, luc
            if dang_dp:
                in_ra(f"✓ {luc:%H:%M:%S} Vietcap trả lời lại → hết dự phòng")
                dang_dp = False
        tu_vc = out is not None
        if out is None and du_phong is not None:
            goc = out_truoc or goc_pages or None
            try:
                out = du_phong(cb, goc, luc, nen_cu, ra=file_ra)
                dp += 1
                if not dang_dp:
                    in_ra(f"↷ {luc:%H:%M:%S} dự phòng DNSE: {(out.get('du_phong') or {}).get('so_cs')} chỉ số · "
                          f"{(out.get('du_phong') or {}).get('so_ma')} mã")
                    dang_dp = True
            except Exception as e:                                      # noqa: BLE001 – DNSE cũng lỗi: lượt này không đẩy
                if loi_vc is None:                                      # lượt chỉ dự phòng: vẫn là lượt lỗi
                    loi += 1
                in_ra(f"⚠ dự phòng {luc:%H:%M:%S}: {type(e).__name__}: {str(e)[:150]}")
        if out is not None:
            if (tu_vc and not so_luot and out.get("phien") and out["phien"] != f"{luc:%Y-%m-%d}"
                    and _phut(luc) >= 9 * 60 + 20):
                # ngày lễ (đồng hồ chỉ xét T2–T6): bảng giá vẫn là phiên trước sau 09:20 → dừng, ghi commit "Nghỉ <ngày>"
                # (đồng hồ BangTre thấy thì không báo bảng đứng); 09:00–09:20 chưa kết luận (ATO chưa có chỉ số).
                # Chỉ xét lượt Vietcap (lượt dự phòng lấy phiên theo nến DNSE).
                in_ra(f"{luc:%d/%m} không giao dịch (phiên mới nhất {out['phien']}) → dừng vòng")
                xuat.nghi(f"{luc:%Y-%m-%d}")
                break
            try:
                xuat.nhanh(ten_o(luc), json.dumps({**out, "nen_ma": sorted(nen or {})}, ensure_ascii=False,
                                                  separators=(",", ":"), default=dung._mac_dinh), nen)
                out_truoc = out
                luot += 1
            except Exception as e:                                      # noqa: BLE001 – đẩy lỗi: lượt sau đẩy lại
                if loi_vc is None:
                    loi += 1
                in_ra(f"⚠ đẩy lượt {luc:%H:%M:%S}: {type(e).__name__}: {str(e)[:150]}")
        cho = (luc - lan_tot).total_seconds()
        if not so_luot and not chot and cho >= HAN_THOAT:                 # lượt chốt 15:05: sắp hết khung, đổi máy vô ích
            if lan_chay <= 1:
                ex.shutdown(wait=False)
                raise LoiLienTuc(f"{int(cho // 60)} phút không có lượt Vietcap nào thành công, {lien} lượt lỗi liên tục "
                                 f"(lượt cuối {luc:%H:%M:%S})") from loi_vc
            if not da_bao:
                da_bao = True
                in_ra(f"… {int(cho // 60)} phút chưa có lượt Vietcap – lần chạy lại thứ {lan_chay}: không thoát, thử tiếp"
                      + (" (giữ dự phòng DNSE)" if du_phong is not None else ""))
        if luot and luot % 20 == 0 and out is not None:
            in_ra(f"{luc:%H:%M:%S} · {luot} lượt · lỗi {loi}" + (f" · dự phòng {dp}" if dp else "")
                  + f" · lượt này {time.monotonic() - t0:.1f}s")
        if chot or (so_luot and so_vong >= so_luot):
            break
        if lan_nen is None or (luc - lan_nen).total_seconds() >= TRIEN_KHAI:
            lan_nen = luc
            _nen(xuat, file_ra, in_ra)
        ngu(cho_toi_o_sau(luc_fn()))
    if luot:                                                            # cuối buổi / chốt phiên: bản nền mới nhất
        _nen(xuat, file_ra, in_ra)
    if dp:
        in_ra(f"Dự phòng DNSE: {dp} lượt")
    ex.shutdown(wait=False)
    return luot, loi


def _nen(xuat, file_ra, in_ra):
    try:
        xuat.lam_moi()
        if os.path.exists(file_ra):
            xuat.nen(file_ra)
    except Exception as e:                                              # noqa: BLE001
        in_ra(f"⚠ cập nhật trang (Pages): {type(e).__name__}: {str(e)[:150]}")


def main(argv=None):
    p = argparse.ArgumentParser(description="Vòng bảng thị trường (repo bang-thi-truong)")
    p.add_argument("--repo", required=True)
    p.add_argument("--so_luot", type=int, default=0, help="chạy thử N lượt bất kể giờ")
    p.add_argument("--goc", default=os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "bang_git"))
    a = p.parse_args(argv)
    token = os.environ.get("GH_TOKEN", "").strip()
    if not token:
        print("Thiếu GH_TOKEN")
        return 1
    luc = tinh.gio_vn()
    if not a.so_luot and cua_so(luc) is None:
        print(f"{luc:%H:%M} ngoài khung chạy (sáng 08:35–11:36, chiều 12:35–15:12, T2–T6) → thoát")
        return 0
    file_giu = os.path.join(os.path.dirname(a.goc), "ma_giu.txt")
    os.environ["MA_GIU_FILE"] = file_giu
    xuat = XuatGit(a.repo, token, a.goc, file_giu=file_giu)
    os.makedirs(dung.THU_MUC_CACHE, exist_ok=True)
    cb_json = xuat.git.doc("chuan-bi", "chuan_bi.json")
    if cb_json:
        with open(dung.FILE_CB, "w", encoding="utf-8") as f:
            f.write(cb_json)
    cb = dung.doc_chuan_bi()
    if cb is None:
        print("Chưa có chuan_bi.json (nhánh chuan-bi) → tự dựng")
        cb = dung.chuan_bi()
    print(f"Dữ liệu chuẩn bị: {cb.get('tao_luc')} · {len(cb.get('vu') or [])} mã lọc")
    ra = os.path.join(os.path.dirname(a.goc), "ra", "du_lieu.json")
    os.makedirs(os.path.dirname(ra), exist_ok=True)
    try:
        luot, loi = vong(cb, xuat, ra, so_luot=a.so_luot, du_phong=dung.chup_du_phong,
                         lan_chay=int(os.environ.get("GITHUB_RUN_ATTEMPT") or 1))
    except LoiLienTuc as e:
        print(f"✖ {e} → thoát lỗi để đồng hồ chạy lại job trên máy khác (địa chỉ IP / kết nối mới)")
        return 1
    print(f"Xong: {luot} lượt chụp · {loi} lượt lỗi")
    return 0 if luot or not loi else 1


if __name__ == "__main__":
    sys.exit(main())
