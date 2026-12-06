# personal-site

本地生成的个人主页 + 博客 + CV 静态站。nes.css 像素风，明暗主题，中英双语，
博客带即时搜索和 PCA 语义点云。

没有 CI、没有运行时：`python build.py` 把整站写进 `docs/`，发布时只上传
`docs/` 里的内容。首页、博客、CV、PDF 都是本地算出来的。

---

## 快速开始

```bash
pip install -r requirements.txt

# 1) 生成点云坐标（首次 / 改了 summary 之后）
python tools/embed.py --provider hash      # 无模型预览模式
# 或真实语义嵌入（见下文）

# 2) 生成网站
python build.py

# 3) 本地预览
python -m http.server 8000 --directory docs
# 打开 http://localhost:8000/
```

> 为什么需要本地服务器：搜索索引是运行时 `fetch` 的，`file://` 下浏览器会拦截。
> 其他功能（点云、主题、分页）在 `file://` 下也能看。

`build.py` 每次都会**删除并重建** `docs/`，不要手改生成结果。

---

## 目录结构

```
site.yml                 站点配置：语言、导航文案、分页、点云参数
cv.yml                   CV 内容（网页简化版 + PDF 完整版共用）
publications.yml         论文列表（首页与 CV 共用）
content/
  pages/{lang}/index.md  首页介绍
  blog/{lang}/*.md       博客文章（文件名即 URL slug）
  footer.html            footer 的自定义 HTML（Jinja 模板）
media/                   放图片，生成到 docs/assets/media/
assets/                  CSS / JS / 本地 nes.css
templates/               Jinja 模板
tools/embed.py           总结句 -> 嵌入 -> PCA -> data/cloud-{lang}.json
tools/make_pdf.py        Edge/Chrome headless 打印 PDF
data/                    点云坐标（生成物，可提交）
build.py                 生成 docs/
docs/                    生成的网站（提交 / 上传这个目录）
```

---

## 内容

### 站点配置：`site.yml`

常用的几项：

```yaml
site:
  name: "Your Name"
  default_language: zh
  languages: [zh, en]
  default_theme: auto          # auto | light | dark

blog:
  page_size: 6
  title: { zh: 博客, en: Blog }
  cloud:
    enabled: true
    lens_radius: 0.30
    magnification: 1.9
```

`i18n` 里是界面文案，`{n}` / `{year}` 这类占位符会在构建时替换。

### 博客文章

`content/blog/{lang}/{slug}.md`：

```markdown
---
title: "文章标题"
date: 2026-04-10
tags: [嵌入, PCA, Canvas]
author: "Your Name"          # 可选，默认 site.author
summary: "一句话总结，只用于点云，不会显示在页面上"
draft: false                 # 可选
---

正文用 Markdown 写。
```

- 文件名 `pca-blog-cloud.md` → URL `/{lang}/blog/pca-blog-cloud.html`
- `draft: true` 不生成页面
- **`summary: >-` 只用于点云**，文章顶部与卡片都不会显示它
- 把 `summary` 注释掉（或删掉），这篇文章就不进入点云，但仍在普通列表里
- 文章顶部会显示作者、日期、tags；语言由 URL 前缀决定，不额外显示

正文会先经过一次 Jinja 再转 Markdown，所以可以写：

```markdown
![截图]({{ root }}assets/media/screenshot.png)
```

（代码示例里如果要写 `{{`，需要用 Jinja 的方式转义。）

### 首页介绍与 footer

- `content/pages/{lang}/index.md`：首页名字下面的介绍，支持 `{{ root }}`
- `content/footer.html`：footer 的整段 HTML，可用 `site` / `s` / `year` / `root` / `lang`；
  想换 footer 样式直接改这个文件。删掉它会退回 `site.yml` 里的默认文案。

### CV

`cv.yml` 同时驱动网页简化版和 PDF 完整版：

- 中英双语字段写成 `{zh: ..., en: ...}`
- `Experience` 的 `bullets`、`Education` 的 `details` 只出现在 PDF 完整版里
- 网页版按块排列（Contact / Summary / Experience / Education / Publications / Skills）
- PDF 是完整单页简历，链接、备注、所有 bullet 都会带上

论文标题等共享内容放在 `publications.yml`，首页、CV 网页、CV PDF 都从这里读。

### 图片

放在 `media/` 下，构建时会复制到 `docs/assets/media/`，Markdown 里用
`{{ root }}assets/media/xxx.png` 引用。

---

## 点云（PCA 语义云）

博客第一页顶部的点云来自每篇文章的 `summary`：

```bash
# 真实嵌入（需要 sentence-transformers；首次会下载模型）
pip install sentence-transformers
python tools/embed.py --provider sentence-transformers \
    --model Qwen/Qwen3-Embedding-0.6B

# 只预览交互效果、不下载模型
python tools/embed.py --provider hash
```

脚本会：

1. 读取 `content/blog/{lang}/*.md` 里**有 summary** 的文章
2. 编码 summary → PCA 降到 2D → 归一化到 `[-1, 1]`
3. 写 `data/cloud-{lang}.json`

然后 `build.py` 把坐标和文章 slug 对上，生成内联点云数据。点云只在第一页出现；
没有对应文章、没有 summary、或 slug 对不上的点会被丢弃（构建时会提示）。

交互：鼠标靠近时局部鱼眼放大、显示最近文章的标题，点击方块进入文章。
点的颜色由 slug 稳定哈希得到，明暗主题下会自动调整亮度。背景色跟随主题。

**改了 summary 记得重跑 `tools/embed.py`**，否则点云位置还是旧的。删掉
`data/cloud-{lang}.json` 就不显示点云，普通列表不受影响。

也可以用自己的嵌入流程，只要生成同样格式的文件（x/y 在 `[-1, 1]`）：

```json
{
  "points": [
    { "slug": "pca-blog-cloud", "x": 0.31, "y": -0.22 },
    { "slug": "hello-static-site", "x": -0.44, "y": 0.18 }
  ]
}
```

---

## CV PDF

`build.py` 默认用本机 Edge/Chrome 的 headless `--print-to-pdf`，不需要
Playwright / WeasyPrint：

```bash
python build.py             # 生成网页 + PDF
python build.py --no-pdf    # 只生成网页
```

- 自动查找 Edge / Chrome；也可以用 `site.yml` 的 `pdf.browser` 指定路径
- 找不到浏览器或打印失败时，网页上的“下载 PDF”按钮会自动隐藏，构建继续
- PDF 内容在 `.build/cv-{lang}.html` 里，可用来调试打印样式
- 换版面：改 `templates/cv_pdf.html` 里的内联 CSS

---

## 搜索 / 分页 / 主题 / 语言

- **搜索**：构建时为每种语言生成 `assets/search-{lang}.json`；Header 和博客页的
  输入框共用一套前端逻辑，聚焦即显示，失焦/点外部关闭，支持 ↑↓/Enter。
- **分页**：`blog.page_size`；第一页 `/{lang}/blog/index.html`，后续为
  `/{lang}/blog/page/{n}.html`，点云只在第一页。
- **主题**：`site.default_theme`（`auto` 跟随系统），右上角切换，存在 localStorage。
- **语言**：URL 前缀 `/zh/`、`/en/`，右上角切换；文章 slug 在两种语言里相同时，
  切换会直接跳到对应文章，否则回到该语言的博客列表。
  新增语言：在 `site.yml` 的 `languages`/`i18n` 里加一项，再建
  `content/blog/{lang}/` 与 `content/pages/{lang}/index.md`。

---

## 发布

`docs/` 就是完整的站点，包含 `.nojekyll`。推送到 `username.github.io` 仓库后，
把 Pages 的根目录指到 `docs/`（或把 `docs/` 里的内容直接作为仓库根）即可，
不需要任何 Actions。

发布前建议：

```bash
python build.py
python -m http.server 8000 --directory docs   # 本地过一遍
```

---

## 依赖说明

- 构建：`PyYAML`、`Markdown`、`Jinja2`（见 `requirements.txt`）
- 点云：`numpy`、`scikit-learn`
- 真实嵌入：可选 `sentence-transformers`
- PDF：系统里的 Edge 或 Chrome，无需 Python 包
