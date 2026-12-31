# -*- coding: utf-8 -*-
"""DỰ PHÒNG DỮ LIỆU TRANG (29/12/2026 – chủ quỹ: "làm chữa lỗi trước", để lỗi sau này không mất dữ liệu, không phải ngồi sửa).

Cache GitHub Actions có thể mất bất cứ lúc nào (7 ngày không dùng, quá 10 GB, dịch vụ cache lỗi). Trước đây mất cache là trang
được đăng TRẮNG dữ liệu, đè bản đang tốt; nguồn trả thiếu thì bản thiếu đè cache tốt. Bốn lớp chặn:

  lay      sau bước lấy cache: thiếu / hỏng → bù từ bản sao lưu trên Release (mới nhất → hôm trước → tuần trước), chỉ bù tệp
           thiếu hoặc hỏng, tệp đang tốt giữ nguyên. Ghi mốc số lượng để bước `kiem` so.
  kiem     trước khi lưu cache: tụt quá 20 % so với lúc đầu → bù từ bản sao lưu; vẫn thiếu → thoát 1, KHÔNG lưu (lượt sau lấy lại
           cache tốt cũ).
  chot     trước khi đăng trang: so với trang ĐANG CHẠY (dem.json), tụt quá 20 % → không đăng, trang cũ vẫn nguyên.
  sao_luu  đẩy bản nén lên Release: tải lên tên tạm, kiểm đủ dung lượng rồi mới đổi tên – không lúc nào mất bản cũ. Giữ 3 đời.
  day      đẩy 1 tệp bất kỳ lên Release cùng cách an toàn (kho nến 15'), nhỏ hơn hẳn bản cũ → từ chối. lay_tep: lấy tệp đó về.
  tuoi     kiểm hằng ngày: dữ liệu trên trang / bản sao lưu cũ quá → tự gọi lại workflow dựng; quá hạn cứng → thoát 1 (đồng hồ nhắn).
           + số trên trang Tra cứu mã lệch nhau ở quá nhiều mã (thi_truong/kiem_so.js ghi ds.json["kiem_so"]) → cũng thoát 1.
  dien_tap giải nén thử mọi bản sao lưu, đếm, so với trang – bản sao lưu chưa thử khôi phục thì chưa chắc dùng được.
  rieng_*  trạng thái riêng của bot (đã mã hoá) → nhánh sao-luu của repo kín danh-muc.

Chỉ dùng thư viện chuẩn + gh / tar / zstd có sẵn trên máy GitHub (chạy được trước bước cài thư viện)."""
import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

VN = timezone(timedelta(hours=7))
API = "https://api.github.com"
TAG = "sao-luu-tra-cuu"
GIU = 0.8                                       # còn ít hơn 80 % so với mốc → coi là mất dữ liệu
CU_GIO = 20                                     # bản sao lưu mới hơn ngần này giờ → chưa cần làm bản mới
TUAN_NGAY = 7
LECH_SO = 0.03                                  # quá 3 % số mã có P/E · P/B · nước ngoài lệch → lỗi chung của nguồn / code, không phải vài mã lẻ
# thu_muc: chỗ để trong repo · chinh: tệp danh mục (đếm mục ở khoá `dem`) · con: thư mục con bắt buộc · tep: tệp bắt buộc khác ·
# bo: thư mục con của kho khác · it: số mục tối thiểu khi không có mốc · ngay: khoá ngày dữ liệu · mem / cung: tuổi tối đa (ngày)
# trước khi tự gọi lại `wf` / trước khi báo lỗi
KHO = {
    "tra-cuu": {"thu_muc": "docs/ma/du_lieu", "nen": "du_lieu", "chinh": "ds.json", "dem": "ds", "it": 1000, "bo": ("quant",),
                "con": ("ma", "gia", "dn", "bctc", "bctc_dai", "gia_dai", "tl", "phut"), "tep": (),
                "ngay": "cap_nhat", "wf": "tra_cuu_web.yml", "mem": 3.2, "cung": 5.2},
    "quant": {"thu_muc": "docs/ma/du_lieu/quant", "nen": "quant", "chinh": "ds.json", "dem": "ma", "it": 500, "bo": (),
              "con": (), "tep": (), "ngay": "ngay", "wf": "quant_web.yml", "mem": 2.6, "cung": 4.6},
    "vi-mo": {"thu_muc": "docs/vi_mo", "nen": "vi_mo", "chinh": "du_lieu.json", "dem": "the", "it": 10, "bo": (),
              "con": (), "tep": ("hang_hoa.json", "chi_tieu.json"), "ngay": "cap_nhat", "wf": "vi_mo.yml", "mem": 1.6, "cung": 3.6},
}
DOI = ("", "truoc_", "tuan_")                    # bản mới nhất · lần trước · tuần trước


# ------------------------------------------------------------------------------------------------ đếm, xét hỏng
def hong(p):
    """Tệp rỗng / cụt (máy chết giữa lúc ghi, nguồn trả trang lỗi HTML)? Chỉ đọc đầu và cuối tệp – 12.000 tệp dưới 1 giây."""
    try:
        n = os.path.getsize(p)
        with open(p, "rb") as f:
            dau = f.read(2)
            if p.endswith(".gz"):
                return n < 20 or dau != b"\x1f\x8b"
            if not p.endswith(".json"):
                return n == 0
            f.seek(max(0, n - 16))
            cuoi = f.read().rstrip()
        return n < 2 or dau[:1] not in (b"{", b"[") or cuoi[-1:] not in (b"}", b"]")
    except OSError:
        return True


def _doc(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _cac_tep(k, goc):
    d = os.path.join(goc, k["thu_muc"])
    for dp, dn, fn in os.walk(d):
        if dp == d:
            dn[:] = [x for x in dn if x not in k["bo"]]
        for t in fn:
            yield os.path.relpath(os.path.join(dp, t), d)


def dem(k, goc="."):
    """→ {"so": số mục trong tệp danh mục, "tep": {thư mục con | "": số tệp tốt}}. Tệp hỏng không tính."""
    d = os.path.join(goc, k["thu_muc"])
    j = _doc(os.path.join(d, k["chinh"]))
    x = j.get(k["dem"]) if isinstance(j, dict) else None
    out = {"so": len(x) if hasattr(x, "__len__") else 0, "tep": {}}
    for t in _cac_tep(k, goc):
        if not hong(os.path.join(d, t)):
            con = t.split(os.sep)[0] if os.sep in t else ""
            out["tep"][con] = out["tep"].get(con, 0) + 1
    return out


def thieu(k, co, moc=(None,), goc="."):
    """Danh sách lý do dữ liệu KHÔNG đủ (rỗng = đủ). moc: các mốc phải đạt – số đếm trước đó (còn ≥ GIU phần) hoặc None = mức
    tối thiểu của kho. "goc" trong mốc: tên tệp ở thư mục gốc của kho lúc đầu lượt – mất tệp nào cũng tính."""
    ly, moc = [], list(moc)
    can = max(k["it"] if m is None else GIU * (m.get("so") or 0) for m in moc)
    if co["so"] < can or not co["so"]:
        ly.append(f"{k['chinh']}: {co['so']} mục, cần ≥ {max(1, can):.0f}")
    for c in k["con"] or ("",):
        n = co["tep"].get(c, 0)
        can = max((GIU * k["it"] if k["con"] else 0) if m is None else GIU * ((m.get("tep") or {}).get(c) or 0) for m in moc)
        if n < can:
            ly.append(f"{c or 'tệp'}: {n} tệp, cần ≥ {can:.0f}")
    for t in sorted(set(k["tep"]) | {t for m in moc if m for t in m.get("goc") or []}):
        if hong(os.path.join(goc, k["thu_muc"], t)):
            ly.append(f"{t}: thiếu / hỏng")
    return ly


# ------------------------------------------------------------------------------------------------ Release
class Release:
    """Release `tag` của repo qua gh api (GH_TOKEN). Mọi lệnh thử lại: 1 lần mạng chập chờn không được coi là "kho trống"."""

    def __init__(self, repo, tag=TAG, ten="Sao lưu dữ liệu trang", ghi="Bản nén dữ liệu công khai của trang – cong_cu/du_phong.py."):
        self.repo, self.tag, self.ten, self.ghi = repo, tag, ten, ghi

    def _gh(self, *a, lan=3, cho=5, gio=900):
        for i in range(lan):
            r = subprocess.run(["gh", *a], capture_output=True, text=True, timeout=gio)
            if r.returncode == 0:
                return r.stdout
            loi = (r.stderr or r.stdout).strip()
            if "404" in loi or "not found" in loi.lower():
                raise FileNotFoundError(loi[-200:])
            if i + 1 < lan:
                time.sleep(cho * (i + 1))
        raise RuntimeError(f"gh {a[0]} {a[1]} lỗi {lan} lần: {loi[-200:]}")

    def tep(self):
        """{tên: {"id", "size", "luc"}} · None = CHẮC CHẮN chưa có Release (404). Lỗi khác → RuntimeError."""
        try:
            j = json.loads(self._gh("api", f"repos/{self.repo}/releases/tags/{self.tag}"))
        except FileNotFoundError:
            return None
        return {a["name"]: {"id": a["id"], "size": a["size"], "luc": a["created_at"]} for a in j.get("assets") or []
                if a.get("state") == "uploaded"}

    def tao(self):
        self._gh("release", "create", self.tag, "-R", self.repo, "--latest=false", "--title", self.ten, "--notes", self.ghi)

    def tai(self, ten, dich):
        """Tải tài sản `ten` về thư mục `dich` → đường dẫn. Hai đường: liên kết công khai trước, hỏng / thiếu byte → gh."""
        p = os.path.join(dich, ten)
        try:
            with urllib.request.urlopen(urllib.request.Request(f"https://github.com/{self.repo}/releases/download/{self.tag}/{ten}",
                                                               headers={"User-Agent": "du-phong"}), timeout=60) as r, open(p, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
                du = int(r.headers.get("Content-Length") or 0)
            if du and os.path.getsize(p) == du:
                return p
        except OSError:
            pass
        self._gh("release", "download", self.tag, "-R", self.repo, "-p", ten, "-D", dich, "--clobber")
        return p

    def len(self, p):
        self._gh("release", "upload", self.tag, p, "-R", self.repo, "--clobber")

    def xoa(self, id_):
        self._gh("api", "-X", "DELETE", f"repos/{self.repo}/releases/assets/{id_}")

    def doi_ten(self, id_, ten):
        self._gh("api", "-X", "PATCH", f"repos/{self.repo}/releases/assets/{id_}", "-f", f"name={ten}")


def hoan_tat(kho, ten=None):
    """Lần đẩy trước đứt giữa chừng → làm nốt: bản tạm "moi_X" đã tải đủ mà X đang trống thì nhận tên X, X còn thì bỏ bản tạm.
    ten: chỉ xét tệp này (workflow khác có thể đang đẩy tệp của nó vào cùng Release).
    → {tên: …} như Release.tep (None = chưa có Release)."""
    t = kho.tep()
    for m in [x for x in t or {} if x.startswith("moi_") and ten in (None, x[4:])]:
        if m[4:] in t:
            kho.xoa(t.pop(m)["id"])
        else:
            kho.doi_ten(t[m]["id"], m[4:])
            t[m[4:]] = t.pop(m)
    return t


def day(kho, duong, giu_truoc=True, nguong=0.0, in_ra=print):
    """Đẩy tệp lên Release AN TOÀN: tên tạm "moi_…" → đủ dung lượng → bản cũ thành "truoc_…" → bản mới nhận tên thật → (không giữ
    đời trước thì mới xoá). Đứt ở bất kỳ bước nào vẫn còn bản cũ. Nhỏ hơn nguong × bản cũ → ValueError, không đụng bản cũ."""
    ten, co = os.path.basename(duong), os.path.getsize(duong)
    t = hoan_tat(kho, ten)
    if t is None:
        kho.tao()
        t = {}
    cu, truoc = t.get(ten), t.get("truoc_" + ten)
    if cu and co < nguong * cu["size"]:
        raise ValueError(f"{ten}: bản mới {co / 1e6:.1f} MB nhỏ hơn hẳn bản đang giữ {cu['size'] / 1e6:.1f} MB → không ghi đè")
    with tempfile.TemporaryDirectory() as d:
        tam = os.path.join(d, "moi_" + ten)
        try:
            os.link(duong, tam)
        except OSError:
            shutil.copyfile(duong, tam)
        kho.len(tam)
    moi = (kho.tep() or {}).get("moi_" + ten)
    if not moi or moi["size"] != co:
        if moi:
            kho.xoa(moi["id"])                                  # bản tạm cụt: bỏ ngay, đừng để lần sau nhận nhầm là đủ
        raise RuntimeError(f"{ten}: tải lên chưa đủ ({(moi or {}).get('size')} / {co} byte) – giữ bản cũ")
    if cu:
        if truoc:
            kho.xoa(truoc["id"])
        kho.doi_ten(cu["id"], "truoc_" + ten)
    kho.doi_ten(moi["id"], ten)
    if cu and not giu_truoc:
        kho.xoa(cu["id"])
    in_ra(f"Đã đẩy {ten} ({co / 1e6:.1f} MB) lên {kho.tag}")


# ------------------------------------------------------------------------------------------------ lấy, kiểm, sao lưu
def _mo_nen(p, dich):
    subprocess.run(["tar", "--zstd", "-xf", p, "-C", dich], check=True, timeout=600)


def bu(k, kho, goc=".", moc=(None,), in_ra=print):
    """Bù tệp thiếu / hỏng từ bản sao lưu cho tới khi đủ → danh sách lý do còn thiếu (rỗng = đã đủ)."""
    d = os.path.join(goc, k["thu_muc"])
    for t in list(_cac_tep(k, goc)):
        if hong(os.path.join(d, t)):
            os.remove(os.path.join(d, t))
    ly = thieu(k, dem(k, goc), moc, goc)
    try:
        co = kho.tep() or {}
    except Exception as e:                                      # noqa: BLE001 – không đọc được Release: báo rõ, để bước sau quyết
        in_ra(f"::warning::Không đọc được bản sao lưu ({type(e).__name__}: {str(e)[:120]})")
        return ly
    for dau in DOI:
        ten = f"{dau}{k['nen']}.tar.zst"
        if ten not in co:
            continue
        try:
            with tempfile.TemporaryDirectory() as tam:
                _mo_nen(kho.tai(ten, tam), tam)
                nguon = os.path.join(tam, os.path.basename(k["thu_muc"]))
                k2 = {**k, "thu_muc": os.path.basename(k["thu_muc"])}
                so, so_bk = dem(k, goc)["so"], dem(k2, tam)["so"]
                n = 0
                for t in _cac_tep(k2, tam):
                    a, b = os.path.join(nguon, t), os.path.join(d, t)
                    thay = t == k["chinh"] and so_bk > so and any(x.startswith(k["chinh"]) for x in ly)   # danh mục bị cụt
                    if hong(a) or (os.path.exists(b) and not thay):
                        continue
                    os.makedirs(os.path.dirname(b), exist_ok=True)
                    shutil.copyfile(a, b)
                    n += 1
        except Exception as e:                                  # noqa: BLE001 – bản này hỏng → thử đời trước
            in_ra(f"::warning::Bản sao lưu {ten} không dùng được ({type(e).__name__}: {str(e)[:120]})")
            continue
        ly = thieu(k, dem(k, goc), moc, goc)
        in_ra(f"::warning::Đã bù {n} tệp từ bản sao lưu {ten} ({co[ten]['luc'][:16]})" + ("" if not ly else " – vẫn thiếu: " + "; ".join(ly)))
        if not ly:
            break
    return ly


def _json_web(url, lan=3):
    for i in range(lan):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "du-phong"}), timeout=40) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
        except (OSError, ValueError):
            pass
        time.sleep(2 * (i + 1))
    return None


def trang(repo):
    chu, ten = repo.split("/")
    return f"https://{chu}.github.io/{ten}"


def moc_trang(repo, doc=_json_web):
    """Số đếm của trang ĐANG CHẠY: {kho: {"so", "tep"}} – dem.json do lần đăng trước ghi; chưa có → đếm thẳng tệp danh mục."""
    j = doc(trang(repo) + "/dem.json")
    out = {t: v for t, v in (j or {}).items() if t in KHO and isinstance(v, dict)}
    for t, k in KHO.items():
        if t not in out:
            x = (doc(f"{trang(repo)}/{k['thu_muc'].split('/', 1)[1]}/{k['chinh']}") or {}).get(k["dem"])
            if hasattr(x, "__len__"):
                out[t] = {"so": len(x), "tep": {}}
    return out


def _tep_moc(ten):
    return os.path.join(os.environ.get("RUNNER_TEMP") or tempfile.gettempdir(), f"moc_{ten}.json")


def lay(ten, kho, goc=".", moc=None, in_ra=print):
    """moc: số đếm của trang đang chạy (moc_trang) – cache còn nhưng cụt cũng thấy."""
    k = KHO[ten]
    moc = [None] + ([moc] if moc else [])
    ly = bu(k, kho, goc, moc, in_ra) if thieu(k, dem(k, goc), moc, goc) or _co_hong(k, goc) else []
    co = dem(k, goc)
    ten_goc = [t for t in _cac_tep(k, goc) if os.sep not in t] if k["con"] else []       # kho phẳng: đếm là đủ
    with open(_tep_moc(ten), "w", encoding="utf-8") as f:
        json.dump({**co, "goc": ten_goc}, f)
    in_ra(f"{ten}: {co['so']} mục, {sum(co['tep'].values())} tệp" + (f" – CHƯA ĐỦ: {'; '.join(ly)}" if ly else " – đủ"))
    return ly


def _co_hong(k, goc):
    d = os.path.join(goc, k["thu_muc"])
    return any(hong(os.path.join(d, t)) for t in _cac_tep(k, goc))


def kiem(ten, kho, goc=".", in_ra=print):
    """Trước khi lưu cache: so với mốc lúc đầu lượt (đang dựng lại từ số 0 thì mốc nhỏ → vẫn lưu được phần đã có).
    → danh sách lý do (rỗng = lưu được)."""
    k, moc = KHO[ten], [_doc(_tep_moc(ten))]
    co = dem(k, goc)
    ly = thieu(k, co, moc, goc)
    if ly or _co_hong(k, goc):
        in_ra(f"::warning::{ten}: dữ liệu vừa dựng thiếu / hỏng ({'; '.join(ly) or 'có tệp cụt'}) → bù từ bản sao lưu")
        ly = bu(k, kho, goc, moc, in_ra)
        if ly:
            in_ra(f"::error::{ten}: vẫn thiếu {'; '.join(ly)} → KHÔNG lưu, trang và cache giữ bản cũ")
        return ly
    in_ra(f"{ten}: {co['so']} mục, {sum(co['tep'].values())} tệp – đủ, lưu được")
    return []


def _tuoi_gio(luc, bay_gio):
    return (bay_gio - datetime.fromisoformat(luc.replace("Z", "+00:00"))).total_seconds() / 3600


def sao_luu(ten, kho, goc=".", ep=False, bay_gio=None, in_ra=print):
    """Bản nén của kho → Release, giữ 3 đời. Bản mới nhất chưa quá CU_GIO giờ → bỏ qua. Dữ liệu không đủ → không sao lưu."""
    k, bay_gio = KHO[ten], bay_gio or datetime.now(timezone.utc)
    ly = thieu(k, dem(k, goc), [None, _doc(_tep_moc(ten))], goc)
    if ly:
        in_ra(f"::warning::{ten}: {'; '.join(ly)} → không sao lưu bản thiếu")
        return False
    co, tep = kho.tep() or {}, f"{k['nen']}.tar.zst"
    if tep in co and not ep and _tuoi_gio(co[tep]["luc"], bay_gio) < CU_GIO:
        in_ra(f"{ten}: bản sao lưu mới {_tuoi_gio(co[tep]['luc'], bay_gio):.0f} giờ → chưa cần")
        return False
    cha, con = os.path.split(os.path.join(goc, k["thu_muc"]))
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, tep)
        subprocess.run(["tar", "--zstd", *[f"--exclude={con}/{b}" for b in k["bo"]], "-cf", p, "-C", cha, con], check=True, timeout=600)
        day(kho, p, in_ra=in_ra)
        tuan = co.get("tuan_" + tep)
        if not tuan or _tuoi_gio(tuan["luc"], bay_gio) >= TUAN_NGAY * 24:
            pt = os.path.join(d, "tuan_" + tep)
            os.rename(p, pt)
            day(kho, pt, giu_truoc=False, in_ra=in_ra)
    return True


def chot(repo, goc=".", bo_qua=False, doc=_json_web, in_ra=print):
    """Trước khi đăng trang: mọi kho đủ so với trang đang chạy → ghi docs/dem.json, True. Thiếu → False (không đăng)."""
    moc, du, ghi = moc_trang(repo, doc), True, {"luc": f"{datetime.now(VN):%Y-%m-%d %H:%M}"}
    for ten, k in KHO.items():
        co = dem(k, goc)
        ly = thieu(k, co, [moc.get(ten)], goc)
        ghi[ten] = co
        in_ra(f"{ten}: {co['so']} mục, {sum(co['tep'].values())} tệp · trang đang chạy {(moc.get(ten) or {}).get('so', '?')} mục"
              + (f" → THIẾU {'; '.join(ly)}" if ly else " → đủ"))
        du = du and not ly
    if not du and not bo_qua:
        in_ra("::error::Dữ liệu thiếu so với trang đang chạy → KHÔNG đăng, trang cũ giữ nguyên")
        return False
    with open(os.path.join(goc, "docs", "dem.json"), "w", encoding="utf-8") as f:
        json.dump(ghi, f, ensure_ascii=False, separators=(",", ":"))
    return True


# ------------------------------------------------------------------------------------------------ kiểm hằng ngày, diễn tập
def _ngay(s):
    return datetime.strptime(str(s)[:10], "%Y-%m-%d").replace(tzinfo=VN)


def soi_so(s, in_ra=print):
    """ds.json["kiem_so"] → danh sách lỗi (rỗng = ổn)."""
    if not (s or {}).get("n"):
        return ["tra-cuu: chưa soi được số (thi_truong/kiem_so.js)"]
    loi = []
    for k, ten in (("pe", "P/E biểu đồ khác đầu trang"), ("pb", "P/B biểu đồ khác đầu trang"), ("nn", "nước ngoài giữ về 0")):
        ds = s.get(k) or []
        in_ra(f"  {ten}: {len(ds)}/{s['n']} mã")
        if len(ds) > LECH_SO * s["n"]:
            loi.append(f"tra-cuu: {ten} {len(ds)}/{s['n']} mã ({', '.join(ds[:5])}…)")
    return loi


def tuoi(repo, kho, bay_gio=None, doc=_json_web, goi=None, in_ra=print):
    """Dữ liệu trên trang và bản sao lưu cũ quá? → danh sách lỗi cứng (rỗng = ổn). Quá hạn mềm → goi(workflow)."""
    bay_gio, loi = bay_gio or datetime.now(VN), []
    try:
        sl = kho.tep() or {}
    except Exception as e:                                      # noqa: BLE001
        sl, _ = None, in_ra(f"::warning::Không đọc được Release ({type(e).__name__})")
    for ten, k in KHO.items():
        j = doc(f"{trang(repo)}/{k['thu_muc'].split('/', 1)[1]}/{k['chinh']}")
        try:
            t = (bay_gio - _ngay(j[k["ngay"]])).total_seconds() / 86400
        except (TypeError, KeyError, ValueError):
            t = 99.0
        n = len((j or {}).get(k["dem"]) or [])
        in_ra(f"{ten}: {n} mục, dữ liệu {'KHÔNG ĐỌC ĐƯỢC' if t == 99 else f'{t:.1f} ngày tuổi'}")
        if t > k["mem"] and goi:
            in_ra(f"::warning::{ten} cũ → gọi lại {k['wf']}")
            goi(k["wf"])
        if t > k["cung"]:
            loi.append(f"{ten}: " + ("không đọc được trên trang" if t == 99 else f"{t:.0f} ngày chưa có bản mới"))
        if ten == "tra-cuu" and j:
            loi += soi_so(j.get("kiem_so"), in_ra)
        if sl is not None:
            x = sl.get(f"{k['nen']}.tar.zst")
            g = _tuoi_gio(x["luc"], bay_gio) / 24 if x else 99.0
            in_ra("  bản sao lưu: " + (f"{g:.1f} ngày, {x['size'] / 1e6:.0f} MB" if x else "CHƯA CÓ"))
            if g > TUAN_NGAY + 2:
                loi.append(f"{ten}: " + ("chưa có bản sao lưu" if not x else f"bản sao lưu {g:.0f} ngày"))
    return loi


def dien_tap(repo, kho, doc=_json_web, in_ra=print):
    """Khôi phục thử từng kho từ con số 0 vào thư mục tạm → danh sách lỗi."""
    moc, loi = moc_trang(repo, doc), []
    for ten, k in KHO.items():
        with tempfile.TemporaryDirectory() as d:
            ly = bu(k, kho, d, [None, moc.get(ten)], lambda s: in_ra(s.replace("::warning::", "  ")))
            co = dem(k, d)
            in_ra(f"{ten}: khôi phục được {co['so']} mục, {sum(co['tep'].values())} tệp" + (f" – THIẾU {'; '.join(ly)}" if ly else " – đủ"))
            if ly:
                loi.append(f"{ten}: khôi phục thử thiếu {'; '.join(ly)}")
    return loi


# ------------------------------------------------------------------------------------------------ trạng thái riêng của bot
NHANH_RIENG, TEP_RIENG = "sao-luu", "canh_bao/rieng.enc"


def _goi(repo, token, duong, du_lieu=None, phuong=None):
    req = urllib.request.Request(f"{API}/repos/{repo}/{duong}", method=phuong or ("POST" if du_lieu else "GET"),
                                 data=json.dumps(du_lieu).encode() if du_lieu else None,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "User-Agent": "du-phong"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def rieng_luu(repo, token, duong, goi=_goi):
    """Tệp ĐÃ MÃ HOÁ → 1 commit nhánh sao-luu repo kín (nhánh riêng, không kéo theo tệp nào của main)."""
    with open(duong, "rb") as f:
        nd = f.read()
    if not nd.startswith(b"Salted__"):                          # openssl enc -salt; bản rõ thì không bao giờ gửi đi
        raise ValueError("tệp chưa mã hoá")
    try:
        cha = goi(repo, token, f"git/ref/heads/{NHANH_RIENG}")["object"]["sha"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        cha = None
    b = goi(repo, token, "git/blobs", {"content": base64.b64encode(nd).decode(), "encoding": "base64"})["sha"]
    cay = goi(repo, token, "git/trees", {"tree": [{"path": TEP_RIENG, "mode": "100644", "type": "blob", "sha": b}]})["sha"]
    c = goi(repo, token, "git/commits", {"message": "Sao lưu trạng thái bot (mã hoá)", "tree": cay, "parents": [cha] if cha else []})["sha"]
    if cha:
        goi(repo, token, f"git/refs/heads/{NHANH_RIENG}", {"sha": c}, "PATCH")
    else:
        goi(repo, token, "git/refs", {"ref": f"refs/heads/{NHANH_RIENG}", "sha": c})


def rieng_lay(repo, token, duong, goi=_goi):
    """Cache mất → lấy bản sao lưu mã hoá. → True khi lấy được."""
    try:
        j = goi(repo, token, "git/blobs/" + goi(repo, token, f"contents/{TEP_RIENG}?ref={NHANH_RIENG}")["sha"])   # tệp > 1 MB vẫn đủ
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return False
        raise
    os.makedirs(os.path.dirname(duong), exist_ok=True)
    with open(duong, "wb") as f:
        f.write(base64.b64decode(j["content"]))
    return True


# ------------------------------------------------------------------------------------------------ dòng lệnh
def main(argv=None):
    p = argparse.ArgumentParser(description="Dự phòng dữ liệu trang")
    p.add_argument("viec", choices=["lay", "kiem", "chot", "sao_luu", "day", "lay_tep", "tuoi", "dien_tap", "rieng_luu", "rieng_lay"])
    p.add_argument("--kho", default="", help="tra-cuu | quant | vi-mo (nhiều kho: cách nhau dấu phẩy)")
    p.add_argument("--ep", action="store_true", help="sao_luu: làm bản mới dù bản cũ còn mới · chot: vẫn đăng dù thiếu")
    p.add_argument("--tep", default="", help="day / rieng_*: đường dẫn tệp")
    p.add_argument("--tag", default=TAG)
    p.add_argument("--nguong", type=float, default=0.9, help="day: nhỏ hơn ngần này lần bản cũ → từ chối")
    a = p.parse_args(argv)
    repo = os.environ["GITHUB_REPOSITORY"]
    kho, ds = Release(repo, a.tag), [x for x in a.kho.split(",") if x]
    if a.viec == "lay":
        moc = moc_trang(repo)
        for t in ds:                                            # chưa đủ vẫn chạy tiếp: workflow dựng lại được; đăng trang có `chot`
            lay(t, kho, moc=moc.get(t))
        return 0
    if a.viec == "kiem":
        moc = {} if all(os.path.exists(_tep_moc(t)) for t in ds) else moc_trang(repo)
        for t in ds:                                            # lượt dựng mới hoàn toàn (vi_mo) → so với trang đang chạy
            if t in moc and not os.path.exists(_tep_moc(t)):
                with open(_tep_moc(t), "w", encoding="utf-8") as f:
                    json.dump(moc[t], f)
        return 1 if any([kiem(t, kho) for t in ds]) else 0
    if a.viec == "sao_luu":
        for t in ds:
            sao_luu(t, kho, ep=a.ep)
        return 0
    if a.viec == "chot":
        du = chot(repo, bo_qua=a.ep)
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write(f"du={int(du)}\n")
        return 0
    if a.viec == "day":
        day(kho, a.tep, nguong=a.nguong)
        return 0
    if a.viec == "lay_tep":                                     # lỗi mạng → thoát 1 (đồng hồ chạy lại), không đi tiếp như kho trống
        if hoan_tat(kho, os.path.basename(a.tep)) is None:
            print(f"Chưa có Release {a.tag}")
        else:
            print("Đã lấy", kho.tai(os.path.basename(a.tep), os.path.dirname(os.path.abspath(a.tep))))
        return 0
    if a.viec in ("tuoi", "dien_tap"):
        def goi(wf):
            kho._gh("api", "-X", "POST", f"repos/{repo}/actions/workflows/{wf}/dispatches", "-f", "ref=main")
        loi = tuoi(repo, kho, goi=goi) if a.viec == "tuoi" else dien_tap(repo, kho)
        for x in loi:
            print(f"::error::{x}")
        return 1 if loi else 0
    kin, token = os.environ.get("REPO_KIN") or "mihhle2006-beep/danh-muc", os.environ.get("TOKEN", "").strip()
    if not token:
        print("Thiếu token repo kín → bỏ qua")
        return 0
    if a.viec == "rieng_luu":
        if os.path.exists(a.tep):
            rieng_luu(kin, token, a.tep)
            print("Đã sao lưu trạng thái riêng (mã hoá)")
        return 0
    if not os.path.exists(a.tep):
        print("Mất cache → " + ("đã lấy lại trạng thái riêng từ bản sao lưu" if rieng_lay(kin, token, a.tep) else "chưa có bản sao lưu"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
