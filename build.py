#!/usr/bin/env python3
"""Generate the static site into ./docs.

Usage:
    python build.py            # full build, including CV PDFs
    python build.py --no-pdf   # skip Edge/Chrome PDF generation
    python build.py -c DIR     # use DIR instead of ./content

Everything is rendered locally. `docs/` is disposable output: it is deleted
and recreated on every build.
"""
from __future__ import annotations

import argparse
import hashlib
import html as htmlmod
import json
import math
import re
import shutil
from datetime import date, datetime, time
from pathlib import Path

import markdown
import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

from tools import embed as embed_mod
from tools.make_pdf import html_to_pdf
from tools.markdown_math import MathExtension
from tools.tmpdir import project_tempdir

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
DOCS = ROOT / "docs"
TEMPLATES = ROOT / "templates"

MD_EXTENSIONS = ["extra", "sane_lists", "toc"]
FM_RE = re.compile(r"^---[ \t]*\n(.*?)\n---[ \t]*\n?", re.S)
MONTHS_EN = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

env = Environment(
    loader=FileSystemLoader(str(TEMPLATES)),
    autoescape=select_autoescape(["html", "xml"]),
    trim_blocks=True,
    lstrip_blocks=True,
)

site_cfg: dict = {}
cfg: dict = {}
languages: list[str] = []
default_lang = "zh"
YEAR = date.today().year


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def read_yaml(path: Path) -> dict:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


def read_yaml_list(path: Path) -> list:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, list) else []


def strings_for(lang: str) -> dict:
    table = cfg.get("i18n", {})
    base = dict(table.get(default_lang, {}))
    base.update(table.get(lang, {}))
    return base


def pick(value, lang: str, fallback: str):
    """Resolve a field that may be a plain value or a {zh: ..., en: ...} map."""
    if isinstance(value, dict):
        if lang in value or fallback in value:
            chosen = value.get(lang)
            if chosen not in (None, ""):
                return chosen
            return value.get(fallback, "")
    return value


def fmt_date(value, lang: str) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, date):
        if lang == "zh":
            return f"{value.year} 年 {value.month} 月 {value.day} 日"
        return f"{MONTHS_EN[value.month - 1]} {value.day}, {value.year}"

    text = str(value).strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})", text)
    if m:
        year, month = int(m.group(1)), int(m.group(2))
        if lang == "zh":
            return f"{year}.{month:02d}"
        return f"{MONTHS_EN[month - 1]} {year}"

    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m:
        return fmt_date(date(int(m.group(1)), int(m.group(2)), int(m.group(3))), lang)

    if text.lower() in ("present", "now", "current", "至今"):
        return "至今" if lang == "zh" else "Present"
    return text


def as_url(value) -> str:
    text = str(value or "").strip()
    if not text:
        return "#"
    if re.match(r"^[a-z][a-z0-9+.\-]*:", text, re.I) or text.startswith("//"):
        return text
    return "https://" + text


def plain_text(markup: str) -> str:
    text = re.sub(r"<script\b.*?</script>|<style\b.*?</style>", " ", markup,
                  flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = htmlmod.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def excerpt_of(text: str, length: int = 180) -> str:
    if len(text) <= length:
        return text
    cut = text[:length]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip("，。,.、;；:：") + "…"


def render_markdown(source: str, *, lang: str, root: str, s: dict) -> str:
    prepared = env.from_string(source).render(
        root=root, lang=lang, site=site_cfg, s=s
    )
    math_ext = MathExtension()
    md = markdown.Markdown(extensions=[*MD_EXTENSIONS, math_ext])
    return math_ext.postprocess(md.convert(prepared))


def hue_for(slug: str) -> int:
    digest = hashlib.sha1(slug.encode("utf-8")).digest()
    return int.from_bytes(digest[:2], "big") % 360


def size_for(slug: str) -> float:
    digest = hashlib.sha1(slug.encode("utf-8")).digest()
    return round(4.1 + (digest[2] % 4) * 0.42, 2)


# ---------------------------------------------------------------------------
# content loading
# ---------------------------------------------------------------------------
def parse_post(path: Path, lang: str) -> dict | None:
    source = path.read_text(encoding="utf-8")
    meta: dict = {}
    body = source
    match = FM_RE.match(source)
    if match:
        loaded = yaml.safe_load(match.group(1)) or {}
        if not isinstance(loaded, dict):
            raise SystemExit(f"{path}: frontmatter must be a YAML mapping")
        meta = loaded
        body = source[match.end():]

    if meta.get("draft"):
        return None

    slug = path.stem
    title = str(meta.get("title") or "").strip()
    if not title:
        raise SystemExit(f"{path}: missing `title` in frontmatter")

    raw_date = meta.get("date")
    if raw_date is None:
        raise SystemExit(f"{path}: missing `date` in frontmatter")
    if isinstance(raw_date, datetime):
        post_datetime = raw_date
    elif isinstance(raw_date, date):
        post_datetime = datetime.combine(raw_date, time.min)
    else:
        text = str(raw_date).strip()
        try:
            post_datetime = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            try:
                post_datetime = datetime.combine(
                    date.fromisoformat(text[:10]), time.min
                )
            except ValueError as exc:
                raise SystemExit(
                    f"{path}: invalid date {raw_date!r}"
                ) from exc
    # Drop any timezone so posts sort consistently with naive datetimes.
    post_datetime = post_datetime.replace(tzinfo=None)
    post_date = post_datetime.date()

    tags = meta.get("tags") or []
    if isinstance(tags, str):
        tags = [t.strip() for t in tags.split(",") if t.strip()]
    else:
        tags = [str(t) for t in tags]

    summary = str(meta.get("summary") or "").strip()
    author = str(meta.get("author") or "").strip()
    if not author:
        raise SystemExit(
            f"{path}: missing `author` in frontmatter "
            f"(the author is configured per post, not in site.yml)"
        )
    root = "../../"
    s = strings_for(lang)
    html = render_markdown(body, lang=lang, root=root, s=s)
    plain = plain_text(html)
    prose_only = re.sub(r"<pre\b.*?</pre>", " ", html, flags=re.S | re.I)
    has_math = 'class="math' in html

    return {
        "slug": slug,
        "title": title,
        "date": post_date,
        "datetime": post_datetime,
        "date_iso": post_date.isoformat(),
        "date_display": fmt_date(post_date, lang),
        "tags": tags,
        "author": author,
        "summary": summary,
        "html": html,
        "plain": plain,
        "excerpt": excerpt_of(plain_text(prose_only)),
        "has_math": has_math,
        "url": f"{lang}/blog/{slug}.html",
    }


def load_posts(lang: str) -> list[dict]:
    folder = CONTENT / "blog" / lang
    posts: list[dict] = []
    if not folder.exists():
        print(f"  [posts] {lang}: no content/blog/{lang}/ directory")
        return posts
    for path in sorted(folder.glob("*.md")):
        post = parse_post(path, lang)
        if post:
            posts.append(post)
    posts.sort(key=lambda p: p["slug"])
    posts.sort(key=lambda p: p["datetime"], reverse=True)
    return posts


def build_cloud(lang: str, root: str, posts: list[dict],
                coords: dict[str, tuple[float, float]] | None) -> dict | None:
    cloud_cfg = cfg.get("blog", {}).get("cloud", {})
    if not cloud_cfg.get("enabled", True) or not coords:
        return None

    points: list[dict] = []
    for post in posts:
        xy = coords.get(post["slug"])
        if xy is None:
            continue
        x, y = xy
        points.append({
            "x": round(max(-1.0, min(1.0, float(x))), 4),
            "y": round(max(-1.0, min(1.0, float(y))), 4),
            "title": post["title"],
            "url": f"{root}{lang}/blog/{post['slug']}.html",
            "hue": hue_for(post["slug"]),
            "size": size_for(post["slug"]),
        })

    if len(points) < 2:
        return None

    return {
        "points": points,
        "lensRadius": float(cloud_cfg.get("lens_radius", 0.30)),
        "magnification": float(cloud_cfg.get("magnification", 1.9)),
        "showLabels": bool(cloud_cfg.get("show_labels", True)),
    }


# ---------------------------------------------------------------------------
# page context / rendering
# ---------------------------------------------------------------------------
def footer_html(lang: str, root: str, s: dict) -> str:
    path = CONTENT / "footer.html"
    if path.exists():
        source = path.read_text(encoding="utf-8")
        return env.from_string(source).render(
            root=root, lang=lang, site=site_cfg, s=s, year=YEAR
        )
    return str(s.get("footer_default", "")).format(
        year=YEAR, name=site_cfg.get("name", "")
    )


def base_context(lang: str, depth: int, nav: str,
                 page_title: str = "", page_description: str = "") -> dict:
    root = "../" * depth
    s = strings_for(lang)
    description = page_description or pick(
        site_cfg.get("description", ""), lang, default_lang
    )
    description = re.sub(r"\s+", " ", str(description)).strip()

    return {
        "root": root,
        "lang": lang,
        "site": site_cfg,
        "s": s,
        "nav": nav,
        "page_title": page_title,
        "page_description": description,
        "page_has_math": False,
        "math_cdn": str((cfg.get("math") or {}).get("cdn") or ""),
        "theme_default": site_cfg.get("default_theme", "auto"),
        "footer_html": footer_html(lang, root, s),
        "year": YEAR,
        "loc": lambda value: pick(value, lang, default_lang),
        "fmt": lambda value: fmt_date(value, lang),
        "as_url": as_url,
        "site_js": {
            "root": root,
            "lang": lang,
            "searchIndexUrl": f"{root}data/search-{lang}.json",
            "strings": {
                "recent": s.get("search_recent", ""),
                "results": s.get("search_results", ""),
                "empty": s.get("search_empty", ""),
                "noResults": s.get("search_no_results", ""),
            },
        },
    }


def attach_language_links(ctx: dict, lang: str, path_for) -> None:
    root = ctx["root"]
    ctx["language_links"] = [
        {
            "code": code,
            "label": strings_for(code).get("language_name", code.upper()),
            "url": root + path_for(code),
            "active": code == lang,
        }
        for code in languages
    ]


def emit(relative_path: str, markup: str) -> None:
    out = DOCS / relative_path
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(markup, encoding="utf-8")


def blog_page_path(lang: str, page_num: int) -> str:
    if page_num <= 1:
        return f"{lang}/blog/index.html"
    return f"{lang}/blog/page/{page_num}.html"


def blog_page_count(lang: str, page_size: int) -> int:
    posts = load_posts_cache.get(lang, [])
    return max(1, math.ceil(len(posts) / page_size))


def safe_blog_page_path(lang: str, page_num: int, page_size: int) -> str:
    return blog_page_path(lang, min(page_num, blog_page_count(lang, page_size)))


def write_search_index(lang: str, posts: list[dict]) -> None:
    entries = []
    for post in posts:
        entries.append({
            "title": post["title"],
            "url": post["url"],
            "date": post["date_iso"],
            "date_display": post["date_display"],
            "tags": post["tags"],
            "excerpt": post["excerpt"],
            "text": (post["title"] + " " + " ".join(post["tags"]) + " "
                     + post["plain"])[:8000],
        })
    payload = json.dumps(entries, ensure_ascii=False, separators=(",", ":"))
    out_dir = DOCS / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    # JSON for packaging/inspection, plus a tiny script for file://-safe search.
    (out_dir / f"search-{lang}.json").write_text(payload, encoding="utf-8")
    (out_dir / f"search-{lang}.js").write_text(
        "window.SEARCH_INDEX = " + payload + ";\n", encoding="utf-8"
    )


# ---------------------------------------------------------------------------
# build
# ---------------------------------------------------------------------------
load_posts_cache: dict[str, list[dict]] = {}


def build(args) -> None:
    global cfg, site_cfg, languages, default_lang, CONTENT

    content_dir = Path(args.content).expanduser()
    if not content_dir.is_absolute():
        content_dir = Path.cwd() / content_dir
    content_dir = content_dir.resolve()
    if not content_dir.is_dir():
        raise SystemExit(f"content directory not found: {content_dir}")
    CONTENT = content_dir

    cfg = read_yaml(CONTENT / "site.yml")
    if not cfg:
        raise SystemExit(f"{CONTENT / 'site.yml'} is missing or empty")
    site_cfg = cfg.get("site", {})
    languages = list(site_cfg.get("languages") or [])
    if not languages:
        raise SystemExit("content/site.yml: site.languages is empty")
    default_lang = site_cfg.get("default_language") or languages[0]

    # The embedding cache lives in ./tmp so it survives the docs/ wipe.
    # If a config still points it inside docs/, preserve it across the wipe.
    cloud_cfg = cfg.get("blog", {}).get("cloud", {})
    embed_cfg = dict(cloud_cfg.get("embed") or {})
    cache_setting = str(embed_cfg.get("cache") or "tmp/embedding-cache.npz")
    cache_path = Path(cache_setting)
    if not cache_path.is_absolute():
        cache_path = ROOT / cache_path
    cache_resolved = cache_path.resolve()
    docs_resolved = DOCS.resolve()
    cache_in_docs = docs_resolved in cache_resolved.parents
    cache_backup = (
        cache_path.read_bytes()
        if cache_in_docs and cache_path.exists()
        else None
    )

    cv = read_yaml(CONTENT / cfg.get("cv", {}).get("file", "cv.yml"))
    pubs = read_yaml_list(CONTENT / "publications.yml")

    page_size = int(cfg.get("blog", {}).get("page_size", 6)) or 6
    recent_n = int(cfg.get("home", {}).get("recent_posts", 3))
    pub_n = int(cfg.get("home", {}).get("publications_count", 4))
    publications_enabled = bool(cfg.get("home", {}).get("publications", True)) and bool(pubs)
    pdf_name = cfg.get("cv", {}).get("pdf_name", "cv.pdf")
    pdf_browser = cfg.get("pdf", {}).get("browser") or None
    want_pdf = bool(cfg.get("cv", {}).get("generate_pdf", True)) and not args.no_pdf

    print(f"Building site into docs/ from {CONTENT} ...")
    if DOCS.exists():
        shutil.rmtree(DOCS)
    DOCS.mkdir(parents=True)

    if cache_backup is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(cache_backup)

    shutil.copytree(ROOT / "assets", DOCS / "assets")
    media = ROOT / "media"
    if media.exists():
        shutil.copytree(media, DOCS / "assets" / "media")
    (DOCS / ".nojekyll").write_text("", encoding="utf-8")

    posts_by_lang: dict[str, list[dict]] = {}
    posts_index: dict[str, dict[str, dict]] = {}
    for lang in languages:
        posts = load_posts(lang)
        posts_by_lang[lang] = posts
        posts_index[lang] = {p["slug"]: p for p in posts}
        load_posts_cache[lang] = posts
        write_search_index(lang, posts)

    # ---- embeddings for the point cloud (cached by summary hash) ----------
    cloud_enabled = bool(cloud_cfg.get("enabled", True)) and not args.no_embed
    cloud_coords: dict[str, dict[str, tuple[float, float]]] = {}
    if cloud_enabled:
        cloud_posts = {
            lang: [p for p in posts_by_lang[lang] if p["summary"]]
            for lang in languages
        }
        all_texts = [
            post["summary"]
            for lang in languages
            for post in cloud_posts[lang]
        ]
        if all_texts:
            try:
                vectors, info = embed_mod.ensure_embeddings(all_texts, embed_cfg)
                print(f"  [embed] {info['provider']} · {info['hits']} hit / "
                      f"{info['computed']} new · {info['device']}")
                offset = 0
                for lang in languages:
                    lang_posts = cloud_posts[lang]
                    count = len(lang_posts)
                    if count:
                        coords = embed_mod.project_points(
                            vectors[offset:offset + count]
                        )
                        cloud_coords[lang] = {
                            post["slug"]: (float(x), float(y))
                            for post, (x, y) in zip(lang_posts, coords)
                        }
                    offset += count
            except Exception as exc:  # noqa: BLE001 - cloud is optional
                print(f"  [embed] failed: {exc}")
                print("  [embed] cloud hidden for this build")

    for lang in languages:
        posts = posts_by_lang[lang]
        s = strings_for(lang)
        blog_title = pick(cfg.get("blog", {}).get("title", ""), lang, default_lang)
        build_date_display = fmt_date(date.today(), lang)

        # ---- CV PDF (full layout) -------------------------------------
        pdf_available = False
        if want_pdf:
            ctx = base_context(lang, 2, "cv", s.get("cv_title", "CV"))
            ctx.update({
                "cv": cv,
                "pubs": pubs,
                "build_date_display": build_date_display,
            })
            try:
                markup = env.get_template("cv_pdf.html").render(**ctx)
            except Exception as exc:  # noqa: BLE001
                import traceback
                traceback.print_exc()
                raise SystemExit(f"cv_pdf.html failed for {lang}: {exc}") from exc
            pdf_path = DOCS / lang / "cv" / pdf_name
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            with project_tempdir(
                prefix=f"personal-site-cv-{lang}-"
            ) as tmp:
                print_html = Path(tmp) / f"cv-{lang}.html"
                print_html.write_text(markup, encoding="utf-8")
                pdf_available, message = html_to_pdf(
                    print_html, pdf_path, browser=pdf_browser
                )
            if pdf_available:
                print(f"  [pdf] {lang}: {pdf_path.relative_to(ROOT)}")
            else:
                print(f"  [pdf] {lang}: skipped ({message})")

        # ---- home ------------------------------------------------------
        root = "../"
        intro_path = CONTENT / "pages" / lang / "index.md"
        intro_html = ""
        if intro_path.exists():
            intro_html = render_markdown(
                intro_path.read_text(encoding="utf-8"), lang=lang, root=root, s=s
            )
        ctx = base_context(lang, 1, "about")
        ctx.update({
            "page_has_math": 'class="math' in intro_html,
            "headline": pick(site_cfg.get("headline", ""), lang, default_lang),
            "intro_html": intro_html,
            "contacts": site_cfg.get("contacts", []),
            "posts": posts[:recent_n],
            "pubs": pubs[:pub_n],
            "publications_enabled": publications_enabled,
        })
        attach_language_links(ctx, lang, lambda code: f"{code}/index.html")
        emit(f"{lang}/index.html", env.get_template("home.html").render(**ctx))

        # ---- blog list + pagination -----------------------------------
        total_pages = max(1, math.ceil(len(posts) / page_size))
        for page_num in range(1, total_pages + 1):
            depth = 2 if page_num == 1 else 3
            page_root = "../" * depth
            start = (page_num - 1) * page_size
            page_posts = posts[start:start + page_size]
            cloud = None
            if page_num == 1:
                cloud = build_cloud(lang, page_root, posts,
                                    cloud_coords.get(lang))

            page_title = blog_title
            page_sub = s.get("post_count", "{n}").format(n=len(posts))
            if page_num > 1:
                page_number = s.get("page_number", "Page {n}").format(n=page_num)
                page_title = f"{blog_title} · {page_number}"
                page_sub = f"{page_sub} · {page_number}"

            page_links = []
            for n in range(1, total_pages + 1):
                page_links.append({
                    "n": n,
                    "url": page_root + safe_blog_page_path(lang, n, page_size),
                    "current": n == page_num,
                })

            ctx = base_context(lang, depth, "blog", page_title)
            ctx.update({
                "blog_title": blog_title,
                "posts_page": page_posts,
                "total_posts": len(posts),
                "page_num": page_num,
                "total_pages": total_pages,
                "page_sub": page_sub,
                "cloud": cloud,
                "page_links": page_links,
                "prev_url": (page_root + safe_blog_page_path(lang, page_num - 1, page_size))
                if page_num > 1 else None,
                "next_url": (page_root + safe_blog_page_path(lang, page_num + 1, page_size))
                if page_num < total_pages else None,
            })
            attach_language_links(
                ctx, lang,
                lambda code, n=page_num: safe_blog_page_path(code, n, page_size),
            )
            emit(blog_page_path(lang, page_num),
                 env.get_template("blog_list.html").render(**ctx))

        # ---- posts -----------------------------------------------------
        for post in posts:
            ctx = base_context(lang, 2, "blog", post["title"], post["excerpt"])
            ctx["post"] = post
            ctx["page_has_math"] = post["has_math"]
            attach_language_links(
                ctx, lang,
                lambda code, slug=post["slug"]: (
                    f"{code}/blog/{slug}.html"
                    if slug in posts_index.get(code, {})
                    else f"{code}/blog/index.html"
                ),
            )
            emit(post["url"], env.get_template("blog_post.html").render(**ctx))

        # ---- CV (web, simplified) -------------------------------------
        cv_desc = pick(cv.get("headline", ""), lang, default_lang)
        ctx = base_context(lang, 2, "cv", s.get("cv_title", "CV"),
                           str(cv_desc))
        ctx.update({
            "cv": cv,
            "pubs": pubs,
            "pdf_available": pdf_available,
            "pdf_name": pdf_name,
        })
        attach_language_links(ctx, lang, lambda code: f"{code}/cv/index.html")
        emit(f"{lang}/cv/index.html", env.get_template("cv.html").render(**ctx))

    # ---- root redirect --------------------------------------------------
    default_dir = default_lang
    redirect = f"""<!doctype html>
<html lang="{default_lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="0; url={default_dir}/index.html">
<title>{site_cfg.get('name', '')}</title>
<script>location.replace("{default_dir}/index.html" + location.hash);</script>
</head>
<body>
<p><a href="{default_dir}/index.html">Continue</a></p>
</body>
</html>
"""
    emit("index.html", redirect)

    total_posts = sum(len(v) for v in posts_by_lang.values())
    print(f"Done: {total_posts} post(s), {len(languages)} language(s) -> docs/")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the static site into docs/")
    parser.add_argument("--no-pdf", action="store_true",
                        help="skip CV PDF generation")
    parser.add_argument("--no-embed", action="store_true",
                        help="skip embeddings and hide the point cloud")
    parser.add_argument("-c", "--content", default="content", metavar="DIR",
                        help="content directory to build from "
                             "(default: content; relative to the current "
                             "directory)")
    args = parser.parse_args()
    build(args)


if __name__ == "__main__":
    main()
