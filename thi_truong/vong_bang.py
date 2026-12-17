# -*- coding: utf-8 -*-
"""
VÒNG BẢNG THỊ TRƯỜNG – chạy ở repo bang-thi-truong (workflow bang.yml, bản gốc bang_rieng/bang.yml), người dùng
13/11/2026: bảng cập nhật ≤ 1 phút, workflow chạy ở bang-thi-truong thay vì ~170 lượt / ngày ở canh-bao-mua.
  • 1 job / buổi (sáng 08:50–11:36, chiều 12:50–15:12 – đồng hồ canh-bao-mua gọi): nạp chuan_bi.json 1 lần (nhánh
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
CUA_SO = ((8 * 60 + 50, 11 * 60 + 36), (12 * 60 + 50, 15 * 60 + 12))      # phút trong ngày: job chạy trong khoảng này
GIO_GD = ((9 * 60, 11 * 60 + 31), (13 * 60, 15 * 60 + 5))                # chụp khi đang giao dịch
LOI_LAM_MOI = 5                               # lỗi LIÊN TỤC ngần này lượt → mở Session HTTP mới (cookie / kết nối hỏng)
LOI_THOAT = 20                                # lỗi liên tục ngần này lượt (~10') → thoát LỖI: đồng hồ (GiamSat, CHAY_LAI) chạy lại
                                              # job 1 lần trên máy GitHub khác (17/12/2026: 1 máy bị Vietcap trả HTTP 400 cả buổi)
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
    """Mã lấy nến 1' hôm nay: so_ma mã GTGD trong phiên lớn nhất (bảng lọc của lượt trước) + mã đang giữ (MA_GIU_FILE) +
    mã bot khuyến nghị (file_ra – du_lieu.json) + bộ lọc (ma_mua_bo_loc.json) + thi_truong/ma_them.txt."""
    from . import phut_web
    loc = (out or {}).get("loc") or {}
    cot = loc.get("cot") or []
    i_gt = cot.index("gt") if "gt" in cot else None
    dong = [r for r in loc.get("dong") or [] if i_gt is not None and isinstance(r[i_gt], (int, float))]
    top = [r[0] for r in sorted(dong, key=lambda r: -r[i_gt])[:so_ma]]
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
    """Vòng lỗi LOI_THOAT lượt liền – thoát lỗi để đồng hồ chạy lại job trên máy khác."""


def vong(cb, xuat, file_ra, luc_fn=tinh.gio_vn, ngu=time.sleep, chup=None, so_luot=0, in_ra=print, nen_fn=None):
    """so_luot > 0: chạy thử đúng so_luot lượt bất kể giờ (rồi cập nhật nền). nen_fn(ds_mã, luc) → {MÃ: nến 1' hôm nay}
    (None = nen_hom_nay; chạy song song với chụp, danh sách mã theo bảng lượt trước). → (số lượt chụp được, số lượt lỗi).
    Lỗi liên tục: mỗi LOI_LAM_MOI lượt → mở Session HTTP mới; LOI_THOAT lượt → LoiLienTuc (không áp dụng khi chạy thử)."""
    from concurrent.futures import ThreadPoolExecutor
    chup = chup or dung.chup
    nen_fn = nen_fn or nen_hom_nay
    ex = ThreadPoolExecutor(1)
    out_truoc = dang = None
    luot = loi = lien = 0
    lan_nen, chot = None, False
    in_ra(f"Mã đang giữ: {xuat.lam_moi()} mã")
    while True:
        luc = luc_fn()
        if so_luot:
            if luot + loi >= so_luot:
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
        t0 = time.monotonic()
        try:
            cua_luot = dang is None or dang.done()                      # lượt nến trước còn chạy (nguồn chậm) → bỏ lượt này
            if cua_luot:
                dang = ex.submit(nen_fn, ma_nen(out_truoc, file_ra=file_ra if os.path.exists(file_ra) else None), luc)
            try:
                out = chup(cb, file_ra, luc=luc, in_tien_do=lambda *_: None)
            finally:                                                    # chụp lỗi vẫn chờ lượt nến xong (không chồng lượt)
                nen = None
                if cua_luot:
                    try:
                        nen = dang.result(timeout=10)
                    except Exception as e:                              # noqa: BLE001 – lượt này không có nến phút
                        in_ra(f"⚠ nến phút {luc:%H:%M:%S}: {type(e).__name__}")
            if not so_luot and out.get("phien") and out["phien"] != f"{luc:%Y-%m-%d}" and _phut(luc) >= 9 * 60 + 20:
                # ngày lễ (đồng hồ chỉ xét T2–T6): bảng giá vẫn là phiên trước sau 09:20 → dừng, ghi commit "Nghỉ <ngày>"
                # (đồng hồ BangTre thấy thì không báo bảng đứng); 09:00–09:20 chưa kết luận (ATO chưa có chỉ số)
                in_ra(f"{luc:%d/%m} không giao dịch (phiên mới nhất {out['phien']}) → dừng vòng")
                xuat.nghi(f"{luc:%Y-%m-%d}")
                break
            xuat.nhanh(ten_o(luc), json.dumps({**out, "nen_ma": sorted(nen or {})}, ensure_ascii=False,
                                              separators=(",", ":"), default=dung._mac_dinh), nen)
            out_truoc = out
            luot += 1
            lien = 0
        except Exception as e:                                          # noqa: BLE001 – 1 lượt lỗi, lượt sau chạy tiếp
            loi += 1
            lien += 1
            in_ra(f"⚠ lượt {luc:%H:%M:%S}: {type(e).__name__}: {str(e)[:150]}")
            if not so_luot and lien >= LOI_THOAT:
                ex.shutdown(wait=False)
                raise LoiLienTuc(f"{lien} lượt lỗi liên tục (lượt cuối {luc:%H:%M:%S})") from e
            if not so_luot and lien % LOI_LAM_MOI == 0:
                nguon.lam_moi_phien()
                in_ra(f"↻ {lien} lượt lỗi liên tục → mở kết nối mới tới nguồn")
        if luot and luot % 20 == 0:
            in_ra(f"{luc:%H:%M:%S} · {luot} lượt · lỗi {loi} · lượt này {time.monotonic() - t0:.1f}s")
        if chot or (so_luot and luot + loi >= so_luot):
            break
        if lan_nen is None or (luc - lan_nen).total_seconds() >= TRIEN_KHAI:
            lan_nen = luc
            _nen(xuat, file_ra, in_ra)
        ngu(cho_toi_o_sau(luc_fn()))
    if luot:                                                            # cuối buổi / chốt phiên: bản nền mới nhất
        _nen(xuat, file_ra, in_ra)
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
        print(f"{luc:%H:%M} ngoài khung chạy (sáng 08:50–11:36, chiều 12:50–15:12, T2–T6) → thoát")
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
        luot, loi = vong(cb, xuat, ra, so_luot=a.so_luot)
    except LoiLienTuc as e:
        print(f"✖ {e} → thoát lỗi để đồng hồ chạy lại job trên máy khác (địa chỉ IP / kết nối mới)")
        return 1
    print(f"Xong: {luot} lượt chụp · {loi} lượt lỗi")
    return 0 if luot or not loi else 1


if __name__ == "__main__":
    sys.exit(main())
