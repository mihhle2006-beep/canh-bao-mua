# -*- coding: utf-8 -*-
"""Repo CÔNG KHAI: mọi workflow lấy repo kín danh-muc phải XOÁ file danh mục thật trước khi chạy code (log công khai) –
đủ danh sách, kể cả file mới thêm sau (VD trung_vang*.json – 11/2026). Thêm file riêng tư mới ở danh-muc → thêm vào FILE_THAT."""
import glob
import os

import yaml

FILE_THAT = ("danh_muc*.csv", "da_ban*.csv", "lenh_that*.csv", "tien_mat_*.json", "trang_thai_vi_the.json",
             "lich_su_danh_muc.csv", "nhap*.txt", "trung_vang*.json")
THU_MUC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".github", "workflows")


def _lay_danh_muc(steps):
    return any("danh-muc" in str((s.get("with") or {}).get("repository", "")) or
               "DANH_MUC_REPO" in str((s.get("with") or {}).get("repository", "")) for s in steps)


def test_workflow_lay_danh_muc_deu_xoa_du_file_that():
    thieu = {}
    for f in sorted(glob.glob(os.path.join(THU_MUC, "*.yml"))):
        if os.path.basename(f) == "danh_muc.yml":          # workflow danh mục thật: CẦN file thật, chạy kín (không in)
            continue
        d = yaml.safe_load(open(f, encoding="utf-8"))
        for ten, job in (d.get("jobs") or {}).items():
            steps = job.get("steps") or []
            if not _lay_danh_muc(steps):
                continue
            lenh = " ".join(str(s.get("run", "")) for s in steps)
            if all(f"*.{d}" in lenh for d in ("csv", "json", "txt")) and "rm -f" in lenh:   # xoá cả loại (VD _kho_dm/*.csv)
                continue
            mat = [x for x in FILE_THAT if x not in lenh]
            if mat:
                thieu[f"{os.path.basename(f)}:{ten}"] = mat
    assert not thieu, f"workflow lấy danh-muc nhưng không xoá đủ file thật: {thieu}"


def test_chi_mot_token_github_va_khoa_cache_khong_theo_token():
    """11/2026: gộp còn 1 token GitHub (DANH_MUC_TOKEN_GHI – repo kín danh-muc + gia_lap: Contents R/W, Actions R/W) cho
    dễ gia hạn; trạng thái riêng mã hoá bằng khoá cố định (CACHE_KEY / token bot Telegram) – tạo lại token GitHub không
    làm mất trạng thái (mất → báo bán lặp)."""
    import re
    bo = {"DANH_MUC_TOKEN_DOC", "SUC_KHOE_TOKEN", "BO_LOC_TOKEN"}
    dung = set()
    for f in glob.glob(os.path.join(THU_MUC, "*.yml")):
        dung |= set(re.findall(r"secrets\.([A-Z0-9_]+)", open(f, encoding="utf-8").read()))
    assert not (dung & bo), f"đã gộp vào DANH_MUC_TOKEN_GHI – bỏ {dung & bo}"
    assert "DANH_MUC_TOKEN_GHI" in dung
    d = yaml.safe_load(open(os.path.join(THU_MUC, "canh_bao.yml"), encoding="utf-8"))
    buoc = {s.get("name", ""): s for s in d["jobs"]["chay"]["steps"]}
    giai = next(v for k, v in buoc.items() if k.startswith("Giải mã trạng thái"))
    ma = next(v for k, v in buoc.items() if k.startswith("Mã hoá trạng thái"))
    for s in (giai, ma):
        assert "DANH_MUC_TOKEN_GHI" not in s["env"]["KHOA"] and "CACHE_KEY" in s["env"]["KHOA"]
    assert "KHOA_CU" in giai["run"]                      # đọc được cache cũ (mã bằng token)
    assert 'rm -f $ds' in ma["run"].splitlines()[-1]     # luôn xoá bản rõ


def test_workflow_ghi_danh_muc_dua_file_that_ra_ngoai_vung_lam_viec():
    """14/11/2026: job lấy danh-muc rồi ĐẨY lên (git push) – tệp thật đã xoá phải ra ngoài vùng làm việc (sparse-checkout):
    không thì pull --rebase --autostash cất cả việc xoá → xung đột (xoá ↔ sửa) với commit đồng bộ danh mục → đẩy hỏng
    (Kế hoạch ĐHCĐ mất kết quả 2,5 giờ đọc 12 & 13/11), và git add -A có thể commit việc xoá tệp thật."""
    thieu = []
    for f in sorted(glob.glob(os.path.join(THU_MUC, "*.yml"))):
        if os.path.basename(f) == "danh_muc.yml":
            continue
        d = yaml.safe_load(open(f, encoding="utf-8"))
        for ten, job in (d.get("jobs") or {}).items():
            steps = job.get("steps") or []
            lenh = " ".join(str(s.get("run", "")) for s in steps)
            if not _lay_danh_muc(steps) or "git push" not in lenh:
                continue
            xoa = [str(s.get("run", "")) for s in steps if "rm -f danh_muc" in str(s.get("run", ""))]
            if not xoa:                     # kiểu khác (VD backtest.yml: danh-muc ở _kho_dm chỉ đọc, đẩy repo này)
                continue
            if not all("sparse-checkout set --no-cone" in x and all(f"'!/{t}'" in x for t in FILE_THAT)
                                  for x in xoa):
                thieu.append(f"{os.path.basename(f)}:{ten}")
    assert not thieu, f"job đẩy lên danh-muc chưa đưa tệp thật ra ngoài vùng làm việc: {thieu}"


# lỗi của lệnh python được phép bỏ qua êm: vòng nhận tin (tự thử lại) · bấm tay (người bấm tự xem log)
NUOT_DUOC = ("canh_bao/lenh_tele.py", "thu_kenh_tele.yml", "tra_tai_lieu.yml", "con=$(python")


def test_khong_nuot_loi_lenh_python():
    """29/12/2026: `python -m ptcp.san || echo "…dùng file cũ"` → job xanh, danh sách sàn đứng 09/11 → 29/12 không ai biết.
    Lệnh python hỏng mà cho qua thì phải `|| echo "::warning::…"` – tin sức khoẻ (gia_lap/suc_khoe.py) gom các cảnh báo này."""
    import re
    sai = []
    for f in sorted(glob.glob(os.path.join(THU_MUC, "*.yml"))):
        for i, d in enumerate(open(f, encoding="utf-8"), 1):
            if d.lstrip().startswith("#") or any(x in d or x == os.path.basename(f) for x in NUOT_DUOC):
                continue
            nuot = re.search(r"\bpython3? .*\|\| *(true\b|:|echo\b|\{[^}]*echo)", d) or re.search(r"\bpython3? .*; *echo\b.*\$\?", d)
            if nuot and "::warning::" not in d and "::error::" not in d and "loi=" not in d:
                sai.append(f"{os.path.basename(f)}:{i}")
    assert not sai, f"lệnh python hỏng mà không để lại cảnh báo: {sai}"


def test_workflow_goi_dung_module_va_dung_co():
    """29/12/2026 (chủ quỹ: "làm chữa lỗi trước"): mọi `python -m gói.mô_đun --cờ` / `python tệp.py --cờ` trong workflow phải trỏ tới tệp
    CÓ THẬT và cờ phải có trong mã nguồn – đổi tên hàm / bỏ cờ mà quên workflow thì test đỏ, không đợi tới 1 giờ sáng mới hỏng."""
    import re
    goc = os.path.dirname(os.path.dirname(THU_MUC))
    noi = [goc, os.path.join(goc, "danh-muc"), *os.environ.get("PYTHONPATH", "").split(os.pathsep)]
    noi = [x for x in noi if x and os.path.isdir(x)]
    co_dm = any(os.path.isfile(os.path.join(x, "ptcp", "cau_hinh.py")) for x in noi)
    sai, dem = [], 0
    for f in sorted(glob.glob(os.path.join(THU_MUC, "*.yml")) + glob.glob(os.path.join(goc, "bang_rieng", "*.yml"))):
        for job in (yaml.safe_load(open(f, encoding="utf-8")).get("jobs") or {}).values():
            for s in job.get("steps") or []:
                lenh = re.sub(r"\\\s*\n\s*", " ", str(s.get("run", "")))
                for m in re.finditer(r"python3? (?:-m ([a-z_]+(?:\.[a-z_0-9]+)*)|((?:cong_cu|thi_truong|canh_bao|bo_loc)/[a-z_0-9/]+\.py))([^\n|;&]*)", lenh):
                    mo, tep, duoi = m.groups()
                    if mo in ("pip", "pytest", "venv") or (mo and mo.split(".")[0] in ("ptcp", "bt_quy_b", "dmuc") and not co_dm):
                        continue
                    ds = [tep] if tep else [mo.replace(".", "/") + ".py", mo.replace(".", "/") + "/__main__.py"]
                    p = next((os.path.join(x, d) for x in noi for d in ds if os.path.isfile(os.path.join(x, d))), None)
                    noi_goi = f"{os.path.basename(f)}: {mo or tep}"
                    if not p:
                        if not mo or os.path.isdir(os.path.join(goc, mo.split(".")[0])) or mo.split(".")[0] in ("ptcp",):
                            sai.append(noi_goi + " – không có tệp")
                        continue
                    dem += 1
                    ma_nguon = open(p, encoding="utf-8").read()
                    sai += [f"{noi_goi} – không có cờ {c}" for c in re.findall(r"(?<![\w-])(--[a-z_]+)", re.sub(r"\$\{\{.*?\}\}", "", duoi))
                            if f'"{c}"' not in ma_nguon and f"'{c}'" not in ma_nguon]
    assert dem >= 30 and not sai, f"workflow gọi sai: {sai}"


def test_moi_buoc_luu_cache_dung_cho_trang_deu_kiem_truoc():
    """Kho dữ liệu của trang (tra-cuu / quant-web / vi-mo): lưu cache phải đứng SAU bước `du_phong.py kiem`, và phải có sao lưu –
    thêm kho mới mà quên thì mất cache là mất dữ liệu."""
    for f, kho, khoa in (("tra_cuu_web.yml", "tra-cuu", "tra-cuu-"), ("quant_web.yml", "quant", "quant-web-"), ("vi_mo.yml", "vi-mo", "vi-mo-")):
        d = yaml.safe_load(open(os.path.join(THU_MUC, f), encoding="utf-8"))
        st = d["jobs"]["dung"]["steps"]
        o = {v: [i for i, s in enumerate(st) if f"du_phong.py {v} --kho {kho}" in str(s.get("run", ""))] for v in ("kiem", "sao_luu")}
        luu = [i for i, s in enumerate(st) if "cache/save" in str(s.get("uses", "")) and str(s["with"]["key"]).startswith(khoa)]
        assert len(luu) == 1 and o["kiem"] and o["sao_luu"] and o["kiem"][0] < luu[0] < o["sao_luu"][0], f
        assert d["jobs"]["dung"]["permissions"]["contents"] == "write", f"{f}: thiếu quyền đẩy bản sao lưu"
    d = yaml.safe_load(open(os.path.join(THU_MUC, "bang_thi_truong.yml"), encoding="utf-8"))["jobs"]
    ten = [str(s.get("name") or s.get("uses")) for s in d["dung"]["steps"]]
    lay = next(i for i, x in enumerate(ten) if "bù từ bản sao lưu" in x)
    chot = next(i for i, x in enumerate(ten) if x.startswith("Chốt"))
    assert max(i for i, x in enumerate(ten) if x.startswith("Lấy ")) < lay < chot < ten.index("Gói trang")
    goi = [s for s in d["dung"]["steps"] if s.get("name") == "Gói trang" or "upload-pages" in str(s.get("uses"))]
    assert len(goi) == 2 and all("steps.chot.outputs.du == '1'" in s["if"] for s in goi)
    assert "du != '1'" in d["trien_khai"]["steps"][0]["if"] and "exit 1" in d["trien_khai"]["steps"][0]["run"]


def test_workflow_goi_code_repo_nay_phai_checkout_repo_nay():
    """29/12/2026: kho_bctc.yml gọi `python -m thi_truong.ds_san` nhưng chỉ checkout danh-muc → ModuleNotFoundError, danh sách sàn
    vẫn đứng ngày cũ – chạy thử trên GitHub mới lộ. Job nào chạy gói Python / script của repo này thì phải checkout repo này."""
    import re
    goi = {"thi_truong", "bo_loc", "canh_bao", "cong_cu"}      # ghi rõ, không liệt kê thư mục: Kiem thu chép thêm ptcp của danh-muc vào đây
    sai, dem = [], 0
    for f in sorted(glob.glob(os.path.join(THU_MUC, "*.yml"))):
        for ten, job in (yaml.safe_load(open(f, encoding="utf-8")).get("jobs") or {}).items():
            steps = job.get("steps") or []
            lenh = "\n".join(d for s in steps for d in str(s.get("run") or "").splitlines() if not d.lstrip().startswith("#"))
            dung = {m for m in re.findall(r"python3? (?:-m )?([a-z_]+)[./]", lenh) if m in goi}
            if dung:
                dem += 1
                co = [s.get("with") or {} for s in steps if "actions/checkout" in str(s.get("uses") or "")]
                if not any("path" not in w and "danh-muc" not in str(w.get("repository", "")) for w in co):
                    sai.append(f"{os.path.basename(f)}:{ten} {sorted(dung)}")
    assert dem >= 6 and not sai, f"gọi code repo này mà không checkout repo này: {sai}"


def test_ma_nguon_chay_duoc_ban_python_cua_workflow():
    """29/12/2026: du_phong.py dùng f-string lồng cùng dấu nháy (chỉ Python ≥ 3.12 hiểu), máy viết code là 3.13, workflow là 3.11 → công cụ
    sập, trang không đăng được. Biên dịch MỌI tệp .py bằng đúng bản Python của workflow (đang chạy bản đó, hoặc máy có cài sẵn)."""
    import re
    import shutil
    import subprocess
    import sys
    goc = os.path.dirname(os.path.dirname(THU_MUC))
    ban = {m for f in glob.glob(os.path.join(THU_MUC, "*.yml")) for m in re.findall(r'python-version: "([\d.]+)"', open(f, encoding="utf-8").read())}
    assert ban == {"3.11"}, f"workflow dùng nhiều bản Python: {ban}"
    may = sys.executable if sys.version_info[:2] == (3, 11) else shutil.which("python3.11")
    if not may:
        import pytest
        pytest.skip("máy này không có Python 3.11 (Kiem thu trên GitHub vẫn kiểm)")
    ma = ("import sys\nfor f in sys.stdin.read().split('\\n'):\n    try:\n        compile(open(f, encoding='utf-8').read(), f, 'exec')\n"
          "    except SyntaxError as e:\n        print(f, e.lineno, e.msg)")
    # Kiem thu đặt danh-muc / gia_lap cạnh code repo này: danh-muc có test riêng cùng loại (tests/test_ma_nguon.py)
    ngoai = tuple(os.path.join(goc, x) + os.sep for x in ("danh-muc", "gia_lap", "ptcp", "bt_quy_b", "dmuc", "node_modules"))
    tep = [f for f in glob.glob(os.path.join(goc, "**", "*.py"), recursive=True) if not f.startswith(ngoai)]
    assert len(tep) > 40
    r = subprocess.run([may, "-c", ma], input="\n".join(tep), capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and not r.stdout, f"không chạy được trên Python 3.11: {r.stdout}{r.stderr[-500:]}"
