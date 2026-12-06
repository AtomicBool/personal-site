---
title: "Why I Made This Blog a Static Site"
date: 2026-01-18
tags: [static-site, python, tooling]
author: "First (nickname) Last Name"
summary: "Generate HTML locally, upload only the output, and keep the build reproducible."
---

A blog shouldn't need a whole service to stay alive. Posts are text, pages are
text, and what readers get is text. So why not compute it locally?

## One command builds the whole site

The workflow is:

1. Write Markdown in `content/blog/en/`
2. Run `python build.py`
3. Upload `docs/` to GitHub Pages

No CI, no runtime. The build script only needs the Python standard library plus
`markdown`, `PyYAML` and `Jinja2`.

```python
posts = load_posts("content/blog/en")
for post in posts:
    html = markdown.markdown(post["body"])
    write(f"docs/en/blog/{post['slug']}.html", html)
```

> The shorter the build, the more willing you are to change things.

## What it costs

A static site moves complexity from the server to the build script:

| Need | Static-site answer |
| --- | --- |
| Full-text search | Build an index, search in the browser |
| Comments | Third-party service, or none |
| Pagination | Emit a few more pages at build time |

For a personal site, that trade is easy to accept.
