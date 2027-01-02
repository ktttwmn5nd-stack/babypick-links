#!/usr/bin/env python3
"""베이비픽(@babypick_kr) SEO 블로그 정적 사이트 생성기.

소스:
  work/blog/*.md                     (네이버 블로그 원고)
  work/instagram/partners_links.json (제목·가격·쿠팡파트너스 링크)
  work/instagram/posts/post_NN.jpg   (있으면 카드뉴스 썸네일로 사용)

사용법:
  python3 work/blog_site/build.py
  python3 work/blog_site/build.py --out work/blog_site/links_repo/blog --publish

사이트 주소: https://ktttwmn5nd-stack.github.io/babypick-links/blog/
--publish 를 주면 빌드 후 --out 폴더의 git 저장소에 add/commit/pull --rebase/push 한다.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

try:
    from PIL import Image
except Exception:  # Pillow가 없으면 이미지 없이 텍스트 카드로만 만든다.
    Image = None

SITE_URL = "https://ktttwmn5nd-stack.github.io/babypick-links/blog"
LINKS_URL = "https://ktttwmn5nd-stack.github.io/babypick-links/"
INSTAGRAM_URL = "https://www.instagram.com/babypick_kr/"
YOUTUBE_URL = "https://www.youtube.com/@babypick_kr"
BRAND = "베이비픽"
BRAND_TITLE = "베이비픽 | 육아꿀템 비교 가이드"
BRAND_DESC = "육아하면서 진짜 써본 것만 골라 비교하는 베이비픽(@babypick_kr)의 육아용품 가이드 블로그입니다."
DISCLOSURE = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
KST = timezone(timedelta(hours=9))

# 카테고리: (키, 이름, 이모지)
CATEGORIES = [
    ("feeding", "수유·이유식", "🍼"),
    ("outdoor", "외출·이동", "🚼"),
    ("sleep", "잠·놀이", "🌙"),
    ("safety", "안전·위생", "🧼"),
    ("living", "생활·가구", "🏠"),
]
CAT_INFO = {k: {"key": k, "label": label, "emoji": emoji} for k, label, emoji in CATEGORIES}

# 게시 번호별 수동 분류 (2027-01-02 기준 78편 전수 확인)
CATEGORY_BY_POST = {
    "feeding": [1, 11, 13, 14, 19, 25, 28, 30, 31, 41, 72, 79],
    "outdoor": [4, 10, 16, 17, 20, 42, 54, 62, 66, 69, 75, 82, 99],
    "sleep": [8, 22, 59, 60, 67, 68, 71, 73, 76, 77, 78, 80, 81, 83, 84, 85, 87, 88, 89, 93, 95, 97],
    "safety": [6, 26, 36, 38, 39, 47, 50, 51, 53, 57, 63, 65, 94, 96, 100],
    "living": [3, 23, 33, 35, 44, 45, 48, 56, 70, 74, 86, 90, 91, 92, 98, 101],
}
POST_TO_CATEGORY = {no: key for key, nos in CATEGORY_BY_POST.items() for no in nos}

# 새 글(post_102+)은 키워드로 자동 분류한다.
CATEGORY_KEYWORDS = [
    ("feeding", ["분유", "이유식", "젖병", "빨대컵", "턱받이", "스푼", "쪽쪽이", "과즙망", "하이체어", "소독기", "죽통"]),
    ("outdoor", ["유모차", "아기띠", "카시트", "외출", "우주복", "장갑", "신발", "귀마개", "힙시트", "변기커버", "방한", "핸드머프"]),
    ("sleep", ["침대", "매트", "속싸개", "백색소음", "바운서", "모빌", "인형", "블록", "퍼즐", "텐트", "트램폴린", "악기", "볼풀", "주방놀이", "병풍", "체육관", "보행기", "사운드북", "목쿠션", "담요", "소파", "역류방지"]),
    ("safety", ["안전", "손톱", "로션", "칫솔", "비데", "목욕", "샴푸", "머리", "무릎", "손끼임", "콘센트", "기저귀", "베이비룸"]),
]


def classify(no: int, topic: str, title: str) -> str:
    if no in POST_TO_CATEGORY:
        return POST_TO_CATEGORY[no]
    text = f"{topic} {title}"
    for key, words in CATEGORY_KEYWORDS:
        if any(w in text for w in words):
            return key
    return "living"


# ────────────────────────── 소스 탐색 ──────────────────────────

def find_source_dirs(script_path: Path):
    """스크립트 위치에서 위로 올라가며 work/blog 와 work/instagram 를 찾는다."""
    for anc in [script_path.parent, *script_path.parents]:
        blog = anc / "blog"
        partners = anc / "instagram" / "partners_links.json"
        if not blog.is_dir():
            blog = anc / "work" / "blog"
            partners = anc / "work" / "instagram" / "partners_links.json"
        if blog.is_dir() and partners.is_file():
            return blog, anc if (anc / "instagram").is_dir() else anc / "work"
    raise SystemExit("work/blog 와 work/instagram/partners_links.json 을 찾지 못했습니다.")


# ────────────────────────── 파싱 ──────────────────────────

def split_sections(raw: str):
    matches = list(re.finditer(r"^##\s+(제목|본문|태그)\s*$", raw, re.M))
    sections = {}
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        sections[m.group(1)] = raw[start:end].strip()
    meta = raw[: matches[0].start()] if matches else raw
    return meta, sections


def clean_body_lines(body: str):
    out = []
    for ln in body.splitlines():
        s = ln.strip()
        if s:
            if re.match(r"^(👉\s*)?제품\s*보러가기\s*[:：]", s):
                continue
            if s.startswith("※ 이 포스팅은 쿠팡 파트너스"):
                continue
            if re.match(r"^인스타그램\s*@babypick_kr\s*[·|]\s*링크모음", s):
                continue
        out.append(ln.rstrip())
    return "\n".join(out).strip()


def strip_md(text: str) -> str:
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    t = re.sub(r"https?://\S+", "", t)
    t = re.sub(r"[*_`#>|]+", "", t)
    return t.strip()


def make_excerpt(body: str, limit: int = 150) -> str:
    for raw in body.splitlines():
        s = raw.strip()
        if not s:
            continue
        if re.match(r"^(#{1,6}\s|\d+[\).]\s|[·•\-*]\s)", s):
            continue
        plain = strip_md(s)
        if len(plain) < 20:
            continue
        if len(plain) > limit:
            cut = plain[: limit + 1]
            sp = cut.rfind(" ")
            if sp > limit * 0.6:
                cut = cut[:sp]
            plain = cut.rstrip(" ,·、") + "…"
        return plain
    return ""


def load_posts(blog_dir: Path, partners_path: Path):
    partners = {}
    if partners_path.is_file():
        data = json.loads(partners_path.read_text(encoding="utf-8"))
        partners = {int(p["no"]): p for p in data.get("posts", [])}

    posts = []
    skipped = []
    for md in sorted(blog_dir.glob("*.md")):
        m = re.match(r"^(\d{4}-\d{2}-\d{2})-post(\d+)-(.+)\.md$", md.name)
        if not m:
            skipped.append((md.name, "파일명 형식 불일치"))
            continue
        date, no, slug = m.group(1), int(m.group(2)), m.group(3)
        raw = md.read_text(encoding="utf-8")
        meta, sections = split_sections(raw)
        title = ""
        if sections.get("제목"):
            title = sections["제목"].strip().splitlines()[0].strip()
        if not title:
            skipped.append((md.name, "제목 없음"))
            continue
        body = clean_body_lines(sections.get("본문", ""))
        if not body:
            skipped.append((md.name, "본문 없음"))
            continue

        tags = []
        if sections.get("태그"):
            tags = [t.strip().lstrip("#") for t in re.split(r"[,\n]+", sections["태그"]) if t.strip()]
        if not tags:
            mt = re.search(r"^-\s*태그[^:]*:\s*(.+)$", meta, re.M)
            if mt:
                tags = [t.strip().lstrip("#") for t in re.split(r"[,\s]*,[,\s]*", mt.group(1).strip()) if t.strip()]

        pinfo = partners.get(no, {})
        meta_link = re.search(r"파트너스 링크:\s*(https://link\.coupang\.com/a/\S+)", meta)
        link = (pinfo.get("link") or (meta_link.group(1) if meta_link else "")).strip()
        if not link and meta_link:
            link = meta_link.group(1)
        product_title = (pinfo.get("product_title") or "").strip()
        if not product_title:
            mt = re.search(r"파트너스 링크:.*?\((.*?)(?:\s+—\s+|\s+-\s+)", meta)
            product_title = mt.group(1).strip() if mt else ""
        price = (pinfo.get("price") or "").strip()
        if not price:
            mp = re.search(r"파트너스 링크:.*?(\d[\d,]*원)", meta)
            price = mp.group(1) if mp else ""
        topic = (pinfo.get("topic") or "").strip()
        if not topic:
            mtp = re.match(r"^#\s+.*?post_\d+\s*·\s*(.+?)\)\s*$", meta.splitlines()[0] if meta else "")
            topic = mtp.group(1).strip() if mtp else ""

        cat_key = classify(no, topic, title)
        excerpt = make_excerpt(body)
        plain_chars = len(re.findall(r"[가-힣A-Za-z0-9]", strip_md(body)))
        read_min = max(1, round(plain_chars / 500))

        posts.append({
            "no": no,
            "slug": slug,
            "date": date,
            "title": title,
            "body": body,
            "tags": tags,
            "topic": topic,
            "cat": cat_key,
            "link": link,
            "product_title": product_title,
            "price": price,
            "excerpt": excerpt,
            "read_min": read_min,
            "source": md.name,
            "has_link": bool(link),
        })

    # 슬러그 중복 방지
    seen = {}
    for p in posts:
        if p["slug"] in seen:
            p["slug"] = f"{p['slug']}-{p['no']}"
        seen[p["slug"]] = p["no"]

    posts.sort(key=lambda p: (p["date"], p["no"]))
    return posts, skipped


# ────────────────────────── 마크다운 → HTML ──────────────────────────

INLINE_RE = re.compile(
    r"\[([^\]]+)\]\((https?://[^)\s]+)\)"
    r"|(https?://[^\s<>\"']+)"
    r"|`([^`]+)`"
    r"|\*\*([^*]+)\*\*"
    r"|__([^_]+)__"
    r"|\*([^*\n]+)\*"
)


def _anchor(url: str, label_html: str) -> str:
    u = html.escape(url, quote=True)
    rel = "noopener sponsored" if "link.coupang.com" in url else "noopener"
    return f'<a href="{u}" target="_blank" rel="{rel}">{label_html}</a>'


def inline(text: str) -> str:
    out, pos = [], 0
    for m in INLINE_RE.finditer(text):
        out.append(html.escape(text[pos:m.start()]))
        if m.group(1) is not None:
            out.append(_anchor(m.group(2), html.escape(m.group(1))))
        elif m.group(3) is not None:
            url = m.group(3)
            trail = ""
            while url and url[-1] in ".,;:)":
                trail = url[-1] + trail
                url = url[:-1]
            out.append(_anchor(url, html.escape(url)) + html.escape(trail))
        elif m.group(4) is not None:
            out.append("<code>" + html.escape(m.group(4)) + "</code>")
        elif m.group(5) is not None:
            out.append("<strong>" + html.escape(m.group(5)) + "</strong>")
        elif m.group(6) is not None:
            out.append("<strong>" + html.escape(m.group(6)) + "</strong>")
        elif m.group(7) is not None:
            out.append("<em>" + html.escape(m.group(7)) + "</em>")
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out)


TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")


def md_to_html(text: str) -> str:
    lines = [l.rstrip() for l in text.splitlines()]
    out, i, n = [], 0, len(lines)
    while i < n:
        s = lines[i].strip()
        if not s:
            i += 1
            continue

        if s.startswith("```"):
            code, i = [], i + 1
            while i < n and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1
            out.append("<pre><code>" + html.escape("\n".join(code)) + "</code></pre>")
            continue

        hm = re.match(r"^(#{1,6})\s+(.+?)\s*#*$", s)
        if hm:
            lvl = min(len(hm.group(1)) + 1, 4)
            out.append(f'<h{lvl} class="sec">{inline(hm.group(2))}</h{lvl}>')
            i += 1
            continue

        if re.match(r"^(\*{3,}|-{3,}|_{3,})$", s):
            out.append("<hr>")
            i += 1
            continue

        if "|" in s and i + 1 < n and TABLE_SEP_RE.match(lines[i + 1].strip()):
            header = [c.strip() for c in s.strip().strip("|").split("|")]
            i += 2
            rows = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            t = ['<div class="table-wrap"><table><thead><tr>']
            t += [f"<th>{inline(c)}</th>" for c in header]
            t.append("</tr></thead><tbody>")
            for r in rows:
                t.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
            t.append("</tbody></table></div>")
            out.append("".join(t))
            continue

        if s.startswith(">"):
            b = []
            while i < n and lines[i].strip().startswith(">"):
                b.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            out.append("<blockquote>" + "".join(f"<p>{inline(x)}</p>" for x in b) + "</blockquote>")
            continue

        if re.match(r"^([·•\-*])\s+", s):
            items = []
            while i < n:
                cur = lines[i].strip()
                if re.match(r"^([·•\-*])\s+", cur):
                    items.append(re.sub(r"^([·•\-*])\s+", "", cur))
                    i += 1
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and re.match(r"^([·•\-*])\s+", lines[j].strip()):
                        i = j
                        continue
                break
            out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
            continue

        nm = re.match(r"^(\d+)[\).]\s+(.+)$", s)
        if nm:
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            is_list = j < n and re.match(r"^\d+[\).]\s+", lines[j].strip()) is not None
            if is_list:
                items = []
                while i < n and re.match(r"^\d+[\).]\s+", lines[i].strip()):
                    items.append(re.sub(r"^\d+[\).]\s+", "", lines[i].strip()))
                    i += 1
                out.append("<ol>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ol>")
                continue
            out.append(
                f'<h3 class="sec"><span class="sec-num">{nm.group(1)}</span>{inline(nm.group(2))}</h3>'
            )
            i += 1
            continue

        if s.startswith("※"):
            notes = []
            while i < n:
                cur = lines[i].strip()
                if cur.startswith("※"):
                    notes.append(cur)
                    i += 1
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n and lines[j].strip().startswith("※"):
                        i = j
                        continue
                break
            out.append('<p class="note">' + "<br>".join(inline(x) for x in notes) + "</p>")
            continue

        out.append(f"<p>{inline(s)}</p>")
        i += 1
    return "\n".join(out)


# ────────────────────────── 스타일 ──────────────────────────

CSS = r"""
:root{
  --cream:#FBF5EC; --panel:#FFFDF9; --ink:#2B2622; --ink-soft:#6B625B;
  --accent:#C0714C; --accent-deep:#A85C3B; --accent-soft:#F3E2D6;
  --line:#EADFD2; --radius:18px;
}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
[hidden]{display:none!important}
html,body{margin:0;padding:0}
html{scroll-behavior:smooth}
body{
  background:radial-gradient(120% 55% at 50% 0%, #FFF7EC 0%, var(--cream) 42%, #F6EDE1 100%) fixed;
  color:var(--ink);
  font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",-apple-system,BlinkMacSystemFont,system-ui,sans-serif;
  line-height:1.5;-webkit-font-smoothing:antialiased;min-height:100vh;
}
a{color:var(--accent-deep)}
img{max-width:100%;height:auto}
.wrap{width:100%;max-width:1040px;margin:0 auto;padding:0 18px 48px}
.post-wrap{width:100%;max-width:760px;margin:0 auto;padding:0 16px 48px}

/* ── 홈 헤더 ── */
.hero{text-align:center;padding:38px 4px 22px}
.avatar{width:84px;height:84px;border-radius:50%;margin:0 auto 12px;background:var(--panel);
  border:3px solid #fff;box-shadow:0 8px 22px rgba(139,96,66,.16);display:flex;align-items:center;
  justify-content:center;font-size:40px;overflow:hidden;text-decoration:none}
.hero h1{font-size:23px;font-weight:800;letter-spacing:-.4px;margin:0 0 8px}
.handle{display:inline-block;font-size:13px;color:var(--accent);font-weight:700;text-decoration:none;
  background:var(--accent-soft);padding:5px 12px;border-radius:999px;margin-bottom:12px}
.tagline{font-size:13.8px;color:var(--ink-soft);margin:0 auto;max-width:360px;word-break:keep-all;line-height:1.65}
.quick-links{display:flex;gap:9px;justify-content:center;flex-wrap:wrap;margin-top:18px}
.quick-links a{display:inline-flex;align-items:center;gap:6px;padding:11px 16px;border-radius:999px;
  font-size:13.5px;font-weight:700;text-decoration:none;border:1px solid var(--line);background:var(--panel);color:var(--ink)}
.quick-links a.primary{background:linear-gradient(135deg,#C0714C 0%,#A85C3B 100%);color:#fff;border-color:transparent;
  box-shadow:0 8px 18px rgba(168,92,59,.24)}

/* ── 검색·필터 ── */
.tools{background:rgba(255,253,249,.94);border:1px solid var(--line);border-radius:20px;
  padding:14px;box-shadow:0 6px 18px rgba(139,96,66,.07);margin:8px 0 14px}
.search-box{position:relative}
.search-box::before{content:"🔍";position:absolute;left:15px;top:50%;transform:translateY(-50%);font-size:15px;opacity:.7;pointer-events:none}
#search{width:100%;padding:14px 16px 14px 42px;border-radius:14px;border:1px solid var(--line);
  background:#fff;color:var(--ink);font-size:16px;font-family:inherit;outline:none;appearance:none}
#search:focus{border-color:var(--accent);box-shadow:0 0 0 3px rgba(192,113,76,.14)}
#search::placeholder{color:#A99C90}
.chips{display:flex;gap:8px;overflow-x:auto;margin-top:11px;padding-bottom:2px;scrollbar-width:none}
.chips::-webkit-scrollbar{display:none}
.chip{flex:0 0 auto;border:1px solid var(--line);background:var(--panel);border-radius:999px;
  padding:8px 13px;font-size:13px;font-weight:700;color:var(--ink-soft);font-family:inherit;cursor:pointer;
  white-space:nowrap;transition:background .12s,color .12s,border-color .12s}
.chip.active{background:var(--accent);border-color:var(--accent);color:#fff}
.count{font-size:13px;color:var(--ink-soft);margin:4px 4px 12px;display:flex;justify-content:space-between;gap:10px}
.count strong{color:var(--accent-deep)}

/* ── 목록 카드 ── */
.grid{display:grid;grid-template-columns:1fr;gap:13px}
.card{display:flex;gap:14px;background:var(--panel);border:1px solid var(--line);border-radius:var(--radius);
  padding:15px;text-decoration:none;color:inherit;box-shadow:0 4px 14px rgba(139,96,66,.06);
  transition:transform .12s ease,box-shadow .12s ease}
.card:active{transform:scale(.99)}
.card:hover{transform:translateY(-2px);box-shadow:0 10px 24px rgba(139,96,66,.12)}
.thumb{flex:0 0 88px;width:88px;height:110px;border-radius:12px;object-fit:cover;background:var(--accent-soft)}
.thumb.placeholder{display:flex;align-items:center;justify-content:center;font-size:34px;
  background:linear-gradient(160deg,#FBF0E4,#F3E2D6)}
.card-body{min-width:0;flex:1;display:flex;flex-direction:column}
.card-meta{display:flex;align-items:center;flex-wrap:wrap;gap:6px;font-size:11.5px;color:var(--ink-soft)}
.cat-tag{display:inline-block;font-size:11.5px;font-weight:700;color:var(--accent-deep);
  background:var(--accent-soft);padding:3px 8px;border-radius:999px;line-height:1.2;white-space:nowrap}
.card-title{display:block;font-size:16px;font-weight:800;line-height:1.42;letter-spacing:-.2px;
  margin:7px 0 6px;word-break:keep-all;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.card-excerpt{display:block;font-size:13px;color:var(--ink-soft);line-height:1.6;word-break:keep-all;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.empty{text-align:center;padding:44px 16px;color:var(--ink-soft);font-size:14px;background:var(--panel);
  border:1px dashed var(--line);border-radius:var(--radius)}

/* ── 글 페이지 ── */
.topbar{display:flex;justify-content:space-between;align-items:center;padding:16px 2px;font-size:14px}
.brand-mini{font-weight:800;text-decoration:none;color:var(--ink);font-size:15px}
.brand-mini span{color:var(--accent);font-weight:700;font-size:13px;margin-left:2px}
.back-link{text-decoration:none;color:var(--ink-soft);font-weight:600;font-size:13.5px;
  background:var(--panel);border:1px solid var(--line);padding:7px 12px;border-radius:999px}
article.post{background:var(--panel);border:1px solid var(--line);border-radius:22px;padding:22px 18px;
  box-shadow:0 8px 26px rgba(139,96,66,.07)}
.post-kicker{display:flex;align-items:center;flex-wrap:wrap;gap:8px;font-size:12px;color:var(--ink-soft)}
.post-title{font-size:24px;line-height:1.34;font-weight:800;letter-spacing:-.5px;word-break:keep-all;margin:12px 0 6px}
.post-meta{font-size:12.5px;color:var(--ink-soft);display:flex;flex-wrap:wrap;gap:8px}
.hero-img{display:block;width:100%;max-width:420px;margin:18px auto 2px;border-radius:16px;
  border:1px solid var(--line);box-shadow:0 8px 20px rgba(139,96,66,.10)}
.cta-card{margin:20px 0 24px;padding:16px;border-radius:16px;
  background:linear-gradient(180deg,#FFF4E8 0%,#FBEBDB 100%);border:1px solid #F0D8C2}
.cta-label{font-size:11.5px;font-weight:800;color:var(--accent-deep);letter-spacing:.2px;margin:0 0 6px}
.cta-product{font-size:14px;font-weight:600;line-height:1.5;margin:0;word-break:keep-all;color:#3B322B}
.cta-price{font-size:20px;font-weight:800;color:var(--accent-deep);margin:4px 0 12px;letter-spacing:-.3px}
.cta-btn{display:flex;align-items:center;justify-content:center;gap:6px;width:100%;padding:14px 16px;
  border-radius:14px;background:linear-gradient(135deg,#C0714C 0%,#A85C3B 100%);color:#fff;
  font-size:15.5px;font-weight:800;text-decoration:none;text-align:center;
  box-shadow:0 8px 18px rgba(168,92,59,.26);transition:transform .12s ease}
.cta-btn:active{transform:scale(.99)}
.disclosure{font-size:11.5px;color:#8A7C70;line-height:1.55;margin:10px 0 0;word-break:keep-all}
.post-body{margin-top:8px}
.post-body p{font-size:16px;line-height:1.85;margin:0 0 14px;word-break:keep-all;color:#332D28}
.post-body h2,.post-body h3.sec{font-size:18.5px;font-weight:800;line-height:1.45;margin:28px 0 12px;
  padding-left:12px;border-left:4px solid var(--accent);word-break:keep-all;letter-spacing:-.2px}
.post-body h3.sec{font-size:17px}
.sec-num{display:inline-block;color:var(--accent);margin-right:6px;font-weight:800}
.post-body ul{list-style:none;margin:0 0 16px;padding:0}
.post-body ul li{position:relative;padding-left:18px;margin:8px 0;font-size:15.5px;line-height:1.78;
  word-break:keep-all;color:#332D28}
.post-body ul li::before{content:"";position:absolute;left:3px;top:.72em;width:6px;height:6px;
  border-radius:50%;background:var(--accent);opacity:.78}
.post-body ol{margin:0 0 16px;padding-left:22px}
.post-body ol li{margin:8px 0;font-size:15.5px;line-height:1.78;word-break:keep-all;color:#332D28;
  padding-left:3px}
.post-body ol li::marker{color:var(--accent);font-weight:800}
.post-body .note{font-size:13px;color:var(--ink-soft);background:#FAF4EB;border:1px solid #EFE3D4;
  padding:10px 12px;border-radius:10px;line-height:1.65;margin:2px 0 16px}
.post-body a{color:var(--accent-deep);font-weight:700;word-break:break-all}
.post-body strong{font-weight:800}
.post-body code{background:#F3E9DC;padding:2px 5px;border-radius:5px;font-size:.9em}
.post-body blockquote{margin:0 0 16px;padding:10px 14px;border-left:3px solid var(--line);
  color:var(--ink-soft);background:#FAF5EE;border-radius:0 10px 10px 0}
.post-body blockquote p{margin:0 0 6px;font-size:15px}
.post-body blockquote p:last-child{margin:0}
.post-body pre{overflow-x:auto;background:#2B2622;color:#F8F1E7;padding:14px;border-radius:12px;font-size:13px}
.post-body pre code{background:none;padding:0;color:inherit}
.table-wrap{overflow-x:auto;margin:0 0 16px;border:1px solid var(--line);border-radius:12px}
.post-body table{width:100%;border-collapse:collapse;font-size:13.5px;min-width:320px}
.post-body th,.post-body td{padding:9px 11px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
.post-body th{background:#F8EFE3;font-weight:800;white-space:nowrap}
.post-body tr:last-child td{border-bottom:none}
.post-body hr{border:none;border-top:1px solid var(--line);margin:24px 0}

.cta-bottom{margin:28px 0 6px}
.tags{display:flex;gap:6px;flex-wrap:wrap;margin-top:22px}
.tag{font-size:12.5px;color:#8A6A56;background:#F7ECE0;padding:5px 10px;border-radius:999px;
  text-decoration:none;font-weight:600}
.tag:hover{background:var(--accent-soft)}

.post-nav{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:16px}
.post-nav a{display:block;background:var(--panel);border:1px solid var(--line);border-radius:14px;
  padding:12px 14px;text-decoration:none;color:var(--ink);min-width:0}
.post-nav a.next{text-align:right}
.post-nav .label{display:block;font-size:11.5px;font-weight:700;color:var(--accent);margin-bottom:4px}
.post-nav .t{display:block;font-size:13px;font-weight:700;line-height:1.45;word-break:keep-all;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.post-nav .spacer{display:block}

.related{margin-top:30px}
.related h2{font-size:16px;font-weight:800;margin:0 0 10px;letter-spacing:-.2px}
.related ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}
.related a{display:flex;justify-content:space-between;align-items:center;gap:10px;
  background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;
  text-decoration:none;color:var(--ink);font-size:13.5px;font-weight:700;line-height:1.45;word-break:keep-all}
.related a span.date{flex:0 0 auto;font-size:11.5px;color:var(--ink-soft);font-weight:500}
.back-home{margin-top:22px}
.home-btn{display:block;text-align:center;padding:14px;border-radius:14px;text-decoration:none;
  font-weight:800;font-size:14.5px;color:var(--accent-deep);background:var(--accent-soft);border:1px solid #EBD4BF}

/* ── 푸터 ── */
.site-footer{max-width:760px;margin:26px auto 0;padding:22px 18px 40px;text-align:center;
  font-size:12px;color:var(--ink-soft);line-height:1.7;border-top:1px solid var(--line)}
.foot-links{display:flex;gap:14px;justify-content:center;flex-wrap:wrap;margin-bottom:10px}
.foot-links a{color:var(--accent-deep);font-weight:700;text-decoration:none;font-size:12.5px}
.site-footer p{margin:4px 0}
.site-footer .copy{opacity:.7;margin-top:10px}

@media(min-width:720px){
  .hero{padding:52px 4px 26px}
  .hero h1{font-size:27px}
  .grid{grid-template-columns:repeat(2,1fr);gap:15px}
  .card{padding:17px}
  .thumb{flex-basis:104px;width:104px;height:130px}
  .card-title{font-size:16.5px}
  article.post{padding:38px 42px}
  .post-title{font-size:29px}
  .post-body p{font-size:16.5px}
}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
"""

HOME_JS = r"""
(function(){
  var cards = Array.prototype.slice.call(document.querySelectorAll('.card[data-cat]'));
  var chips = Array.prototype.slice.call(document.querySelectorAll('.chip'));
  var q = document.getElementById('search');
  var count = document.getElementById('count');
  var empty = document.getElementById('empty');
  var total = cards.length;
  var cat = 'all';
  function apply(){
    var s = q.value.trim().toLowerCase();
    var n = 0;
    cards.forEach(function(c){
      var okCat = (cat === 'all' || c.getAttribute('data-cat') === cat);
      var okQ = (!s || c.getAttribute('data-search').indexOf(s) !== -1);
      var show = okCat && okQ;
      c.hidden = !show;
      if(show) n++;
    });
    var filtered = (s !== '' || cat !== 'all');
    count.innerHTML = filtered ? ('검색 결과 <strong>' + n + '</strong>편') : ('전체 <strong>' + total + '</strong>편');
    empty.hidden = (n !== 0);
  }
  q.addEventListener('input', apply);
  chips.forEach(function(ch){
    ch.addEventListener('click', function(){
      cat = ch.getAttribute('data-cat');
      chips.forEach(function(x){
        var on = (x === ch);
        x.classList.toggle('active', on);
        x.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      apply();
    });
  });
  try{
    var p = new URLSearchParams(location.search);
    var q0 = p.get('q'); if(q0){ q.value = q0; }
    var c0 = p.get('cat');
    if(c0){
      var target = chips.filter(function(x){ return x.getAttribute('data-cat') === c0; })[0];
      if(target){ target.click(); return; }
    }
  }catch(e){}
  apply();
})();
"""


# ────────────────────────── HTML 조각 ──────────────────────────

def esc(s: str) -> str:
    return html.escape(s or "", quote=True)


def date_dot(date: str) -> str:
    return date.replace("-", ".")


def jsonld_script(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{raw}</script>'


def head_html(title: str, desc: str, canonical: str, og_type: str, assets: str,
              og_image: str = "", extra: str = "") -> str:
    og_img = ""
    if og_image:
        og_img = (
            f'\n<meta property="og:image" content="{esc(og_image)}">'
            f'\n<meta name="twitter:image" content="{esc(og_image)}">'
        )
    twitter_card = "summary_large_image" if og_image else "summary"
    return (
        '<!DOCTYPE html>\n<html lang="ko">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
        f'<title>{esc(title)}</title>\n'
        f'<meta name="description" content="{esc(desc)}">\n'
        f'<link rel="canonical" href="{esc(canonical)}">\n'
        '<meta name="robots" content="index,follow,max-image-preview:large">\n'
        '<meta name="theme-color" content="#FBF5EC">\n'
        f'<meta property="og:site_name" content="{esc(BRAND)} 육아꿀템">\n'
        '<meta property="og:locale" content="ko_KR">\n'
        f'<meta property="og:type" content="{og_type}">\n'
        f'<meta property="og:title" content="{esc(title)}">\n'
        f'<meta property="og:description" content="{esc(desc)}">\n'
        f'<meta property="og:url" content="{esc(canonical)}">{og_img}\n'
        f'<meta name="twitter:card" content="{twitter_card}">\n'
        f'<meta name="twitter:title" content="{esc(title)}">\n'
        f'<meta name="twitter:description" content="{esc(desc)}">\n'
        f'<link rel="icon" href="{assets}favicon.svg" type="image/svg+xml">\n'
        f'<link rel="stylesheet" href="{assets}style.css">\n'
        f'{extra}\n</head>\n'
    )


FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect width="64" height="64" rx="16" fill="#FBF5EC"/>
<circle cx="32" cy="32" r="25" fill="#F3E2D6"/>
<text x="32" y="43" font-size="30" text-anchor="middle">🍼</text>
</svg>
"""


def footer_html(prefix: str) -> str:
    return f"""<footer class="site-footer">
  <div class="foot-links">
    <a href="{INSTAGRAM_URL}" target="_blank" rel="noopener">인스타그램 @babypick_kr</a>
    <a href="{YOUTUBE_URL}" target="_blank" rel="noopener">유튜브 쇼츠</a>
    <a href="{LINKS_URL}" target="_blank" rel="noopener">제품 링크 모음</a>
  </div>
  <p>이 블로그의 글에는 쿠팡 파트너스 활동의 일환으로 일정액의 수수료를 제공받는 링크가 포함되어 있습니다.</p>
  <p>가격·리뷰는 각 글의 조회 시점 기준이며 판매처 사정에 따라 달라질 수 있습니다.</p>
  <p class="copy">© {BRAND} · 육아꿀템</p>
</footer>"""


# ────────────────────────── 페이지 생성 ──────────────────────────

def render_index(posts, out_dir: Path, images: dict) -> str:
    cards = []
    for p in sorted(posts, key=lambda x: (x["date"], x["no"]), reverse=True):
        cat = CAT_INFO[p["cat"]]
        thumb = ""
        if p["no"] in images:
            thumb = f'<img class="thumb" src="assets/img/thumb_{p["no"]}.jpg" alt="" loading="lazy" width="88" height="110">'
        else:
            thumb = f'<span class="thumb placeholder" aria-hidden="true">{cat["emoji"]}</span>'
        search = " ".join([
            p["title"], p["topic"], p["excerpt"], " ".join(p["tags"]),
            p["product_title"], cat["label"], f"post {p['no']}",
        ]).lower()
        cards.append(
            f'<a class="card" href="posts/{p["slug"]}.html" data-cat="{p["cat"]}" data-search="{esc(search)}">'
            f'{thumb}'
            f'<span class="card-body">'
            f'<span class="card-meta"><span class="cat-tag">{cat["emoji"]} {cat["label"]}</span>'
            f'<time datetime="{p["date"]}">{date_dot(p["date"])}</time><span>#{p["no"]:03d}</span></span>'
            f'<span class="card-title">{esc(p["title"])}</span>'
            f'<span class="card-excerpt">{esc(p["excerpt"])}</span>'
            f'</span></a>'
        )

    counts = {k: sum(1 for p in posts if p["cat"] == k) for k, _, _ in CATEGORIES}
    chips = [f'<button type="button" class="chip active" data-cat="all" aria-pressed="true">전체 {len(posts)}</button>']
    for k, label, emoji in CATEGORIES:
        chips.append(
            f'<button type="button" class="chip" data-cat="{k}" aria-pressed="false">{emoji} {label} {counts[k]}</button>'
        )

    title = BRAND_TITLE
    desc = BRAND_DESC
    canonical = SITE_URL + "/"
    ld = {
        "@context": "https://schema.org",
        "@type": "Blog",
        "name": f"{BRAND} 육아꿀템",
        "url": canonical,
        "description": desc,
        "inLanguage": "ko",
        "author": {"@type": "Organization", "name": BRAND, "url": INSTAGRAM_URL},
        "publisher": {"@type": "Organization", "name": BRAND},
    }
    head = head_html(title, desc, canonical, "website", "assets/", "", jsonld_script(ld))
    body = f"""<body>
<div class="wrap">
  <header class="hero">
    <a class="avatar" href="index.html" aria-label="베이비픽 홈">🍼</a>
    <h1>베이비픽 육아꿀템</h1>
    <a class="handle" href="{INSTAGRAM_URL}" target="_blank" rel="noopener">@babypick_kr</a>
    <p class="tagline">육아하면서 진짜 써본 것만 골라 비교합니다.<br>형태·가격·주의점까지 한 편에 정리했어요.</p>
    <div class="quick-links">
      <a class="primary" href="{LINKS_URL}" target="_blank" rel="noopener">🛒 제품 링크 모음 보기</a>
      <a href="{INSTAGRAM_URL}" target="_blank" rel="noopener">📸 인스타그램</a>
      <a href="{YOUTUBE_URL}" target="_blank" rel="noopener">▶ 유튜브 쇼츠</a>
    </div>
  </header>

  <section class="tools" aria-label="글 검색과 분류">
    <div class="search-box">
      <input id="search" type="search" inputmode="search" autocomplete="off"
        placeholder="제품·키워드 검색 (예: 유모차, 이유식, 안전마개)" aria-label="글 검색">
    </div>
    <div class="chips" role="group" aria-label="카테고리">
      {''.join(chips)}
    </div>
  </section>

  <div class="count"><span id="count">전체 <strong>{len(posts)}</strong>편</span><span>최신순</span></div>
  <main class="grid" id="grid">
    {''.join(cards)}
  </main>
  <div class="empty" id="empty" hidden>검색 결과가 없습니다.<br>다른 키워드로 찾아보세요.</div>

  {footer_html('')}
</div>
<script>{HOME_JS}</script>
</body>
</html>
"""
    return head + body


def render_post(p: dict, posts: list, out_dir: Path, images: dict) -> str:
    cat = CAT_INFO[p["cat"]]
    url = f"{SITE_URL}/posts/{p['slug']}.html"
    title_tag = f'{p["title"]} | {BRAND}'
    desc = p["excerpt"] or BRAND_DESC
    og_image = f"{SITE_URL}/assets/img/hero_{p['no']}.jpg" if p["no"] in images else ""
    ld = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": p["title"],
        "description": desc,
        "datePublished": f'{p["date"]}T09:00:00+09:00',
        "dateModified": f'{p["date"]}T09:00:00+09:00',
        "inLanguage": "ko",
        "url": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "author": {"@type": "Organization", "name": BRAND, "url": INSTAGRAM_URL},
        "publisher": {"@type": "Organization", "name": BRAND},
        "articleSection": cat["label"],
    }
    if p["tags"]:
        ld["keywords"] = ", ".join(p["tags"])
    if og_image:
        ld["image"] = [og_image]
    breadcrumb = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": f"{BRAND} 육아꿀템", "item": SITE_URL + "/"},
            {"@type": "ListItem", "position": 2, "name": p["title"], "item": url},
        ],
    }
    extra = jsonld_script(ld) + "\n" + jsonld_script(breadcrumb)
    head = head_html(title_tag, desc, url, "article", "../assets/", og_image, extra)

    hero = ""
    if p["no"] in images:
        hero = f'<img class="hero-img" src="../assets/img/hero_{p["no"]}.jpg" alt="{esc(p["title"])}" width="640" height="800">'

    cta_top = ""
    cta_bottom = ""
    if p["has_link"]:
        link = esc(p["link"])
        product = esc(p["product_title"] or p["topic"] or p["title"])
        price = esc(p["price"])
        price_html = f'<p class="cta-price">{price}</p>' if price else ""
        disclosure = f'<p class="disclosure">※ {DISCLOSURE}</p>'
        cta_top = f"""<div class="cta-card">
  <p class="cta-label">이 글의 비교 기준 제품</p>
  <p class="cta-product">{product}</p>
  {price_html}
  <a class="cta-btn" href="{link}" target="_blank" rel="noopener sponsored">쿠팡에서 최저가 확인하기 →</a>
  {disclosure}
</div>"""
        cta_bottom = f"""<div class="cta-card cta-bottom">
  <p class="cta-label">이 글에서 소개한 제품, 쿠팡에서 확인하기</p>
  <p class="cta-product">{product}</p>
  {price_html}
  <a class="cta-btn" href="{link}" target="_blank" rel="noopener sponsored">쿠팡에서 보러가기 →</a>
  {disclosure}
</div>"""

    tags_html = ""
    if p["tags"]:
        tag_links = "".join(
            f'<a class="tag" href="../index.html?q={quote(t)}">#{esc(t)}</a>' for t in p["tags"]
        )
        tags_html = f'<div class="tags" aria-label="태그">{tag_links}</div>'

    # 이전(더 오래된 글) / 다음(더 새 글)
    idx = next(i for i, x in enumerate(posts) if x["no"] == p["no"])
    prev_p = posts[idx - 1] if idx > 0 else None
    next_p = posts[idx + 1] if idx + 1 < len(posts) else None
    prev_html = (
        f'<a class="prev" href="{prev_p["slug"]}.html"><span class="label">← 이전 글</span>'
        f'<span class="t">{esc(prev_p["title"])}</span></a>' if prev_p else '<span class="spacer"></span>'
    )
    next_html = (
        f'<a class="next" href="{next_p["slug"]}.html"><span class="label">다음 글 →</span>'
        f'<span class="t">{esc(next_p["title"])}</span></a>' if next_p else '<span class="spacer"></span>'
    )

    # 같은 카테고리 최신 글 3편
    related = [x for x in reversed(posts) if x["cat"] == p["cat"] and x["no"] != p["no"]][:3]
    related_html = ""
    if related:
        items = "".join(
            f'<li><a href="{r["slug"]}.html"><span>{esc(r["title"])}</span>'
            f'<span class="date">{date_dot(r["date"])}</span></a></li>' for r in related
        )
        related_html = f'<section class="related"><h2>같은 카테고리의 다른 글 · {cat["emoji"]} {cat["label"]}</h2><ul>{items}</ul></section>'

    body_html = md_to_html(p["body"])

    body = f"""<body>
<div class="post-wrap">
  <nav class="topbar" aria-label="상단">
    <a class="brand-mini" href="../index.html">🍼 {BRAND} <span>육아꿀템</span></a>
    <a class="back-link" href="../index.html">← 전체 목록</a>
  </nav>

  <article class="post">
    <header class="post-head">
      <div class="post-kicker">
        <span class="cat-tag">{cat["emoji"]} {cat["label"]}</span>
        <time datetime="{p["date"]}">{date_dot(p["date"])}</time>
        <span>post #{p["no"]:03d}</span>
        <span>약 {p["read_min"]}분</span>
      </div>
      <h1 class="post-title">{esc(p["title"])}</h1>
      {hero}
    </header>

    {cta_top}

    <div class="post-body">
{body_html}
    </div>

    {cta_bottom}
    {tags_html}
  </article>

  <nav class="post-nav" aria-label="이전 글과 다음 글">
    {prev_html}
    {next_html}
  </nav>

  {related_html}

  <div class="back-home">
    <a class="home-btn" href="../index.html">🍼 전체 육아꿀템 목록 보기</a>
  </div>

  {footer_html('../')}
</div>
</body>
</html>
"""
    return head + body


def render_sitemap(posts) -> str:
    last = max((p["date"] for p in posts), default="2027-01-02")
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    lines.append("  <url>")
    lines.append(f"    <loc>{SITE_URL}/</loc>")
    lines.append(f"    <lastmod>{last}</lastmod>")
    lines.append("    <changefreq>daily</changefreq>")
    lines.append("    <priority>1.0</priority>")
    lines.append("  </url>")
    for p in sorted(posts, key=lambda x: (x["date"], x["no"]), reverse=True):
        lines.append("  <url>")
        lines.append(f"    <loc>{SITE_URL}/posts/{p['slug']}.html</loc>")
        lines.append(f"    <lastmod>{p['date']}</lastmod>")
        lines.append("    <changefreq>monthly</changefreq>")
        lines.append("    <priority>0.8</priority>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def render_robots() -> str:
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {SITE_URL}/sitemap.xml\n"
    )


# ────────────────────────── 이미지 ──────────────────────────

def make_image(src: Path, dst: Path, max_w: int):
    if Image is None:
        return False
    try:
        im = Image.open(src).convert("RGB")
        if im.width > max_w:
            im = im.resize((max_w, round(im.height * max_w / im.width)), Image.LANCZOS)
        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst, "JPEG", quality=80, optimize=True, progressive=True)
        return True
    except Exception as e:
        print(f"  ! 이미지 변환 실패 {src.name}: {e}", file=sys.stderr)
        return False


# ────────────────────────── 빌드 ──────────────────────────

def build(blog_dir: Path, partners_path: Path, posts_img_dir: Path, out_dir: Path):
    posts, skipped = load_posts(blog_dir, partners_path)
    if not posts:
        raise SystemExit("게시물을 하나도 읽지 못했습니다.")

    out_dir.mkdir(parents=True, exist_ok=True)
    posts_out = out_dir / "posts"
    if posts_out.exists():
        shutil.rmtree(posts_out)
    posts_out.mkdir(parents=True, exist_ok=True)
    img_out = out_dir / "assets" / "img"
    if img_out.exists():
        shutil.rmtree(img_out)
    img_out.mkdir(parents=True, exist_ok=True)
    (out_dir / "assets").mkdir(parents=True, exist_ok=True)

    # 이미지 (있는 글만)
    images = {}
    for p in posts:
        src = posts_img_dir / f"post_{p['no']:02d}.jpg"
        if not src.is_file():
            continue
        ok_t = make_image(src, img_out / f"thumb_{p['no']}.jpg", 240)
        ok_h = make_image(src, img_out / f"hero_{p['no']}.jpg", 640)
        if ok_t or ok_h:
            images[p["no"]] = True

    (out_dir / "assets" / "style.css").write_text(CSS.strip() + "\n", encoding="utf-8")
    (out_dir / "assets" / "favicon.svg").write_text(FAVICON_SVG, encoding="utf-8")
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")

    (out_dir / "index.html").write_text(render_index(posts, out_dir, images), encoding="utf-8")
    for i, p in enumerate(posts):
        (posts_out / f"{p['slug']}.html").write_text(render_post(p, posts, out_dir, images), encoding="utf-8")

    (out_dir / "sitemap.xml").write_text(render_sitemap(posts), encoding="utf-8")
    (out_dir / "robots.txt").write_text(render_robots(), encoding="utf-8")

    return posts, skipped, images


def publish(out_dir: Path, posts, skipped):
    repo = out_dir.resolve()
    while not (repo / ".git").exists() and repo.parent != repo:
        repo = repo.parent

    def run(args, check=True):
        r = subprocess.run(args, cwd=str(repo), capture_output=True, text=True)
        if check and r.returncode != 0:
            raise SystemExit(f"git 명령 실패: {' '.join(args)}\n{r.stdout}\n{r.stderr}")
        return r

    if not (repo / ".git").exists():
        print("! --publish 를 줬지만 출력 폴더가 git 저장소 안이 아닙니다:", out_dir, file=sys.stderr)
        return
    run(["git", "add", "-A"])
    st = run(["git", "status", "--porcelain"]).stdout.strip()
    if not st:
        print("변경 사항 없음 — 커밋/푸시 생략")
        return
    msg = f"Rebuild blog: {len(posts)} posts ({datetime.now(KST).strftime('%Y-%m-%d %H:%M')} KST)"
    run(["git", "commit", "-m", msg])
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip() or "main"
    # 링크모음 일일 커밋이 먼저 올라가 있을 수 있으니 재배치 후 푸시
    run(["git", "pull", "--rebase", "origin", branch])
    run(["git", "push", "origin", "HEAD"])
    head = run(["git", "rev-parse", "--short", "HEAD"]).stdout.strip()
    print(f"pushed {head}: {msg}")


def main():
    ap = argparse.ArgumentParser(description="베이비픽 SEO 블로그 정적 사이트 빌드")
    ap.add_argument("--blog-dir", default=None, help="work/blog 경로")
    ap.add_argument("--partners", default=None, help="partners_links.json 경로")
    ap.add_argument("--images", default=None, help="work/instagram/posts 경로")
    ap.add_argument("--out", default=None, help="출력 폴더")
    ap.add_argument("--publish", action="store_true", help="빌드 후 git add/commit/push")
    args = ap.parse_args()

    script = Path(__file__).resolve()
    if args.blog_dir:
        blog_dir = Path(args.blog_dir).resolve()
        base = blog_dir.parent
        partners_path = Path(args.partners).resolve() if args.partners else base / "instagram" / "partners_links.json"
        posts_img_dir = Path(args.images).resolve() if args.images else base / "instagram" / "posts"
    else:
        blog_dir, base = find_source_dirs(script)
        partners_path = Path(args.partners).resolve() if args.partners else base / "instagram" / "partners_links.json"
        posts_img_dir = Path(args.images).resolve() if args.images else base / "instagram" / "posts"

    if args.out:
        out_dir = Path(args.out).resolve()
    elif (script.parent / ".git").exists():
        out_dir = script.parent
    else:
        out_dir = script.parent / "site"

    posts, skipped, images = build(blog_dir, partners_path, posts_img_dir, out_dir)

    no_link = [p["no"] for p in posts if not p["has_link"]]
    print(f"빌드 완료: {len(posts)}편 · 이미지 {len(images)}편 · 출력 {out_dir}")
    if no_link:
        print("  ! 쿠팡 링크 없는 글:", no_link)
    if skipped:
        print("  ! 건너뛴 파일:", skipped)
    print(f"  최신: post_{posts[-1]['no']} {posts[-1]['title']}")
    print(f"  사이트맵 URL {len(posts) + 1}개")

    if args.publish:
        publish(out_dir, posts, skipped)


if __name__ == "__main__":
    main()
