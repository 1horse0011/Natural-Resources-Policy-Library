from __future__ import annotations

import csv
import json
import re
from pathlib import Path
from urllib.parse import quote

from professional_taxonomy import detect_region, keyword_tags, professional_domain

ROOT = Path(__file__).resolve().parents[1]
REPO = "1horse0011/Natural-Resources-Policy-Library"

TARGET_ROOTS = [
    ("A", ROOT / "标准规范"),
    ("A", ROOT / "法律法规"),
    ("B", ROOT / "林业和草原" / "标准规范"),
    ("B", ROOT / "林业和草原" / "法律法规"),
]

OUT_CSV = ROOT / "catalog_auto.csv"
OUT_MD = ROOT / "文件清单_自动生成.md"
DOCS_DIR = ROOT / "docs"
STANDARDS_JSON = DOCS_DIR / "standards.json"
LAWS_JSON = DOCS_DIR / "laws.json"
LEGAL_INDEX = ROOT / "法律法规索引.md"
MASTER_INDEX = ROOT / "总索引.json"

ALLOWED_SUFFIXES = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".txt", ".md"}
SKIP_NAMES = {"readme.md"}
STANDARD_RE = re.compile(r"^(?P<prefix>[A-Z][A-Z0-9._-]*)\s*(?P<number>\d+(?:\.\d+)?)\s*[-—]\s*(?P<year>\d{4})\s*(?P<title>.*)$")
LEGAL_ITEM_RE = re.compile(r"^- \[(?P<title>.+?)\]\((?P<path>.+?)\)\s*·\s*`(?P<date>[^`]*)`\s*·\s*`(?P<issuer>[^`]*)`\s*·\s*`(?P<tag>[^`]*)`")
SUMMARY_RE = re.compile(r"<summary><b>(?P<level>\d{2}\s+[^<]+)</b></summary>")
INDUSTRY_PREFIXES = ("CH", "DZ", "TD", "LY", "NY", "HY", "SL", "CJJ", "JGJ", "JTG", "NB", "HJ", "MH", "WS", "AQ", "JC", "DBJ")
ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff]")

# B/W 体系法律法规目录 -> 与 A 体系法律法规索引一致的效力层级名称
B_LEVELS = {
    "01-法律": "02 法律",
    "02-行政法规": "03 行政法规",
    "03-部门规章": "04 部门规章",
    "04-司法解释": "07 司法解释",
    "05-政策性文件": "08 规范性文件与政策文件",
    "06-名录": "09 名录",
    "07-相关法律摘录": "02 法律",
    "08-地方文件": "10 地方性法规与政策",
}


def iter_files():
    for system, base in TARGET_ROOTS:
        if not base.exists():
            continue
        for path in sorted(base.rglob("*"), key=lambda p: p.as_posix().lower()):
            if path.is_file() and path.suffix.lower() in ALLOWED_SUFFIXES and path.name.lower() not in SKIP_NAMES:
                yield system, path


def split_parts(system: str, path: Path):
    """返回 (资料类型, 一级分类, 二级分类, 三级分类)。"""
    rel = path.relative_to(ROOT)
    if system == "A":
        parts = rel.parts
        kind = parts[0]
        rest = parts[1:]
    else:
        parts = rel.parts
        kind = parts[1]
        rest = parts[2:]
    l1 = rest[0] if len(rest) > 1 else ""
    l2 = rest[1] if len(rest) > 2 else ""
    l3 = rest[2] if len(rest) > 3 else ""
    return kind, l1, l2, l3


def github_link(rel: Path) -> str:
    return "./" + "/".join(quote(part) for part in rel.parts)


def repo_blob_url(rel: Path) -> str:
    encoded = "/".join(quote(part) for part in rel.parts)
    return f"https://github.com/{REPO}/blob/main/{encoded}"


def repo_raw_url(rel: Path) -> str:
    encoded = "/".join(quote(part) for part in rel.parts)
    return f"https://raw.githubusercontent.com/{REPO}/main/{encoded}"


def clean_prefix(prefix: str) -> str:
    return re.sub(r"[._-]", "", prefix.upper())


def standard_level(prefix: str | None) -> str:
    if not prefix: return "其他资料"
    p = clean_prefix(prefix)
    if p.startswith("GB"): return "国家标准"
    if p.startswith("DB"): return "地方标准"
    if p.startswith("Q"): return "企业标准"
    if p.startswith("T") and not p.startswith(("TD", "TDT")): return "团体标准"
    if p.startswith(INDUSTRY_PREFIXES): return "行业标准"
    return "其他标准"


def standard_nature(prefix: str | None) -> str:
    if not prefix: return "未标注"
    p = clean_prefix(prefix)
    if p == "GB": return "强制性"
    if p == "GBT" or p.endswith("T"): return "推荐性"
    if p.endswith("Z"): return "指导性技术文件"
    if standard_level(prefix) == "团体标准": return "推荐性"
    return "未标注"


def material_status(stem: str, has_number: bool) -> str:
    rules=(("征求意见稿","征求意见稿"),("征求意见","征求意见稿"),("草案","草案"),("送审稿","送审稿"),("报批稿","报批稿"),("试行","试行"),("暂行","暂行"))
    for keyword,label in rules:
        if keyword in stem: return label
    return "编号标准" if has_number else "无编号资料"


def format_standard_no(prefix: str, number: str, year: str) -> str:
    p=clean_prefix(prefix)
    replacements={"GBT":"GB/T","CHT":"CH/T","CHZ":"CH/Z","DZT":"DZ/T","TDT":"TD/T","LYT":"LY/T","NYT":"NY/T","CJJT":"CJJ/T","HYT":"HY/T","SLT":"SL/T"}
    if p in replacements: official_prefix=replacements[p]
    elif p.startswith("DB") and p.endswith("T"): official_prefix=p[:-1]+"/T"
    elif p.startswith("T") and len(p)>1: official_prefix="T/"+p[1:]
    elif p.startswith("Q") and len(p)>1: official_prefix="Q/"+p[1:]
    else: official_prefix=prefix
    return f"{official_prefix} {number}-{year}"


def parse_standard(system: str, path: Path) -> dict:
    stem=re.sub(r"\s+"," ",path.stem.strip()); m=STANDARD_RE.match(stem); rel=path.relative_to(ROOT)
    if system == "A":
        domain = rel.parts[1] if len(rel.parts) > 2 else "未分类"
    else:
        domain = rel.parts[2] if len(rel.parts) > 3 else "未分类"
    if m:
        prefix=m.group("prefix"); title=m.group("title").strip() or stem
        std_no=format_standard_no(prefix,m.group("number"),m.group("year")); year=m.group("year")
        level=standard_level(prefix); nature=standard_nature(prefix); status=material_status(stem,True)
    else:
        prefix=None; title=stem; std_no="—"; ym=re.search(r"(?<!\d)(19|20)\d{2}(?!\d)",stem); year=ym.group(0) if ym else ""
        level="其他资料"; nature="未标注"; status=material_status(stem,False)
    return {
        "体系":system,"标准号":std_no,"标准名称":title,"标准层级":level,"标准性质":nature,"资料状态":status,
        "标准体系":domain,"专业分类":professional_domain(rel,title,domain),"地区":detect_region(rel,prefix),
        "关键词":keyword_tags(rel,title),"年份":year,"文件名":path.name,"链接":repo_blob_url(rel),"下载":repo_raw_url(rel)
    }


def build_laws_a() -> list[dict]:
    if not LEGAL_INDEX.exists(): return []
    laws=[]; current_level="未分类"; current_domain="未分类"
    for raw in LEGAL_INDEX.read_text(encoding="utf-8").splitlines():
        line=raw.strip(); m=SUMMARY_RE.search(line)
        if m:
            current_level=m.group("level").strip(); current_domain="未分类"; continue
        if line.startswith("### "):
            current_domain=line[4:].strip(); continue
        m=LEGAL_ITEM_RE.match(line)
        if not m: continue
        path_text=m.group("path").replace("%20"," ")
        if path_text.startswith("./"): path_text=path_text[2:]
        rel=Path(path_text)
        laws.append({"体系":"A","名称":m.group("title").strip(),"效力层级":current_level,"业务领域或地区":current_domain,"日期":m.group("date").strip(),"发布机关":m.group("issuer").strip(),"标签":m.group("tag").strip(),"链接":repo_blob_url(rel),"下载":repo_raw_url(rel)})
    return laws


def format_date(value: str | None) -> str:
    if not value: return ""
    v = str(value).strip()
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", v)
    if m: return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return v


def build_laws_bw() -> list[dict]:
    if not MASTER_INDEX.exists(): return []
    try:
        data = json.loads(MASTER_INDEX.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []
    laws=[]; seen=set()
    for entry in data.get("files", []):
        system = entry.get("system")
        if system not in ("B", "W"): continue
        if entry.get("status") == "pending": continue
        path_text = entry.get("path") or ""
        rel = Path(path_text)
        if rel.as_posix() in seen: continue
        if not (ROOT / rel).is_file(): continue
        seen.add(rel.as_posix())
        folder = rel.parts[2] if len(rel.parts) > 2 else ""
        level = B_LEVELS.get(folder, "未分类")
        title = ZERO_WIDTH_RE.sub("", str(entry.get("title") or rel.stem)).strip()
        source = str(entry.get("source") or "").strip()
        laws.append({
            "体系": system,
            "名称": title,
            "效力层级": level,
            "业务领域或地区": "未标注",
            "日期": format_date(entry.get("date")),
            "发布机关": "",
            "标签": source or ("林草法规汇编" if system == "B" else "政策大全"),
            "链接": repo_blob_url(rel),
            "下载": repo_raw_url(rel),
        })
    law_root = ROOT / "林业和草原" / "法律法规"
    if law_root.exists():
        for p in sorted(law_root.rglob("*"), key=lambda x: x.as_posix().lower()):
            if not p.is_file() or p.suffix.lower() not in ALLOWED_SUFFIXES or p.name.lower() in SKIP_NAMES:
                continue
            rel = p.relative_to(ROOT)
            rel_posix = rel.as_posix()
            if rel_posix in seen: continue
            seen.add(rel_posix)
            folder = rel.parts[2] if len(rel.parts) > 2 else ""
            laws.append({
                "体系": "W",
                "名称": ZERO_WIDTH_RE.sub("", rel.stem).strip(),
                "效力层级": B_LEVELS.get(folder, "未分类"),
                "业务领域或地区": "未标注",
                "日期": "",
                "发布机关": "",
                "标签": "未登记·自动补充",
                "链接": repo_blob_url(rel),
                "下载": repo_raw_url(rel),
            })
    return laws


def main():
    rows=[]; standards=[]
    for system, path in iter_files():
        kind, level1, level2, level3 = split_parts(system, path)
        rel = path.relative_to(ROOT)
        rows.append({"体系":system,"资料类型":kind,"一级分类":level1,"二级分类":level2,"三级分类":level3,"文件名":path.name,"扩展名":path.suffix.lower(),"相对路径":rel.as_posix()})
        if kind=="标准规范": standards.append(parse_standard(system, path))
    with OUT_CSV.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["体系","资料类型","一级分类","二级分类","三级分类","文件名","扩展名","相对路径"]); writer.writeheader(); writer.writerows(rows)
    groups={}
    for row in rows: groups.setdefault((row["体系"],row["资料类型"]),[]).append(row)
    lines=["# 📦 自动文件清单","","> 本文件由 `scripts/build_inventory.py` 自动生成，仅反映仓库当前文件结构，不替代人工维护的标准目录和法律法规目录。","",f"当前共扫描到 **{len(rows)}** 个资料文件。",""]
    system_names={"A":"A 体系","B":"B 体系"}
    for system in ["A","B"]:
        for kind in ["标准规范","法律法规"]:
            items=groups.get((system,kind),[]); 
            if not items: continue
            lines += [f"## {system_names[system]} · {kind}",""]
            by_level1={}
            for row in items: by_level1.setdefault(row["一级分类"] or "未分类",[]).append(row)
            for level1,level_items in sorted(by_level1.items()):
                lines += [f"### {level1}",""]
                for row in level_items: lines.append(f"- [{row['文件名']}]({github_link(Path(row['相对路径']))})")
                lines.append("")
    OUT_MD.write_text("\n".join(lines),encoding="utf-8")
    DOCS_DIR.mkdir(exist_ok=True); STANDARDS_JSON.write_text(json.dumps(standards,ensure_ascii=False,indent=2),encoding="utf-8")
    laws=build_laws_a()+build_laws_bw(); LAWS_JSON.write_text(json.dumps(laws,ensure_ascii=False,indent=2),encoding="utf-8")
    law_counts={s:sum(1 for x in laws if x["体系"]==s) for s in ("A","B","W")}
    print(f"Generated {OUT_CSV.name}, {OUT_MD.name}, docs/standards.json and docs/laws.json: {len(rows)} files / {len(standards)} standards / {len(laws)} laws (A {law_counts['A']}, B {law_counts['B']}, W {law_counts['W']})")


if __name__ == "__main__": main()
