# personal-site

本地生成的个人主页 + 博客 + CV 静态站。像素风，明暗主题，中英双语，
博客带即时搜索、LaTeX 公式和 PCA 语义点云。

没有 CI、没有运行时：`python build.py` 把整站写进 `docs/`，发布时只上传
`docs/` 里的内容。首页、博客、CV、PDF、嵌入都是本地算出来的。

---

## 快速开始

```bash
# 推荐使用带 torch + transformers 的 conda 环境（笔者本机叫 transformer）
conda activate transformer
pip install -r requirements.txt      # 只缺 markdown 的话装它即可

# content_example/文件夹下包含了需要的格式文件
# 重命名哪个文件夹为content/
# 强烈建议给content/建立一个你自己的仓库, 然后使用目录下那个json工作区，这样vscode都能读到，方便

python build.py                      # 自动生成嵌入、网页和 CV PDF
python build.py -c ../my-content     # 用指定文件夹当作 content/（相对当前目录）
python -m http.server 8000 --directory docs
# 打开 http://localhost:8000/
```

也可以在默认 Python 里直接 `python build.py`：构建会自动找到
`transformer` 环境，把**缺失的**嵌入交给它算（见“点云”一节）。

> 为什么需要本地服务器：搜索索引是运行时 `fetch` 的，`file://` 下浏览器会拦截。
> 其他功能（点云、主题、分页、搜索）在 `file://` 下也能看；公式页面需要能访问 CDN。

`build.py` 每次都会**删除并重建** `docs/`，不要手改生成结果。

---

## 目录结构

```
content/                  所有可配置内容
  site.yml                站点配置：语言、导航文案、分页、点云、嵌入
  cv.yml                  CV 内容（网页简化版 + PDF 完整版共用）
  publications.yml        论文列表（首页与 CV 共用）
  pages/{lang}/index.md   首页介绍
  blog/{lang}/*.md        博客文章（文件名即 URL slug）
  footer.html             footer 的自定义 HTML（Jinja 模板）
media/                    放图片，生成到 docs/assets/media/
assets/                   CSS / JS
templates/                Jinja 模板
tools/
  embed.py                嵌入缓存 + 2D PCA + 可选 CLI
  embed_backend.py        transformers + torch.accelerator 后端
  embed_worker.py         给没有 torch 的 Python 调用的子进程
  markdown_math.py        Markdown 里的 LaTeX 保护
  make_pdf.py             Edge/Chrome headless 打印 PDF
  tmpdir.py               项目内临时目录 ./tmp（所有临时文件都放这里）
build.py                  生成 docs/
publish.py                把 docs/ 上传到 GitHub Pages
docs/                     最终输出目录（完整、自包含、.gitignore，不跟 git）
  data/
    search-{lang}.json    搜索索引（生成，打包/检查用）
    search-{lang}.js      同一份索引的 <script> 版本（file:// 也能搜）
```

站点生成物都在 `docs/` 里；临时文件和嵌入缓存放在项目根的 `tmp/`（gitignore）：

```
tmp/
  embedding-cache.npz    float32 npz 缓存，按 (provider, model) 分区
  personal-site-*/       浏览器 profile、embed 子进程 IPC 等临时目录（用完自动清）
```

系统临时目录（`%TEMP%` / `/tmp`）不再使用；`docs/` 被 wipe 重建也不影响 `tmp/` 里的缓存。

`docs/` 整个目录在 `.gitignore` 里，不跟 git。它构建后是完整、自包含的，
把整个目录打包上传到静态存储（或另一个 Pages 仓库）即可；生成 JSON 也都在
`docs/data/` 里一起走。

---

## 内容

### 站点配置：`content/site.yml`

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
    embed:
      provider: auto           # auto | transformers | hash
      model: Qwen/Qwen3-Embedding-0.6B
      device: auto             # auto -> torch.accelerator
      python: ""               # 留空自动查找带 torch 的 Python
      cache: tmp/embedding-cache.npz
```

`i18n` 里是界面文案，`{n}` / `{year}` 这类占位符会在构建时替换。

### 博客文章

`content/blog/{lang}/{slug}.md`：

```markdown
---
title: "文章标题"
date: 2026-04-10
tags: [嵌入, PCA, Canvas]
author: "Your Name"          # 必填，每篇文章自己配
summary: "一句话总结，只用于点云，不会显示在页面上"
draft: false                 # 可选
---

正文用 Markdown 写，公式用 `$...$` 或 `$$...$$`。
```

- 文件名 `pca-blog-cloud.md` → URL `/{lang}/blog/pca-blog-cloud.html`
- `date` 可以只写日期，也可以带上时间（`2026-04-10 21:30` 或 `2026-04-10T21:30`）；
  列表和首页的「最近文章」都按这个时间从新到旧排序，同一天的文章也会按具体时间排
- `author` 必须写在每个 md 里；缺了会在构建时报错
- `draft: true` 不生成页面
- **`summary` 只用于点云**，文章顶部与卡片都不会显示它
- 把 `summary` 注释掉（或删掉），这篇文章就不进入点云，但仍在普通列表里
- 文章顶部会显示作者、日期、tags；语言由 URL 前缀决定，不额外显示

正文会先经过一次 Jinja 再转 Markdown，所以可以写：

```markdown
![截图]({{ root }}assets/media/screenshot.png)
```

（代码示例里如果要写 `{{`，需要用 Jinja 的方式转义。）

### LaTeX 公式

正文和首页介绍里支持：

```markdown
行内：$x_i^2$
块级：$$P \neq NP$$
```

`tools/markdown_math.py` 会在 Markdown 处理前把公式保护起来（不会把 `_`、`*`
当成强调，也不会把代码块里的 `$` 当公式），最后再还原成 `\(...\)` / `\[...\]`。

公式渲染用 MathJax 3.2.2，默认从免费 CDN 加载：

```yaml
math:
  cdn: "https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-svg.js"
```

- 只有含公式的页面才加载；`tex-svg.js` 原始 2.1MB，但 CDN 会用 gzip/Brotli，
  实际传输约 0.5MB
- 备选：cdnjs（`https://cdnjs.cloudflare.com/ajax/libs/mathjax/3.2.2/es5/tex-svg.min.js`）、
  unpkg；国内镜像直接改 `math.cdn` 即可
- 想完全离线/自托管：把 `tex-svg.js` 放回 `assets/vendor/`，把 `math.cdn` 设为 `""`

### 首页介绍与 footer

- `content/pages/{lang}/index.md`：首页名字下面的介绍，支持 `{{ root }}` 和公式
- `content/footer.html`：footer 的整段 HTML，可用 `site` / `s` / `year` / `root` / `lang`；
  想换 footer 样式直接改这个文件。删掉它会退回 `site.yml` 里的默认文案。

### CV

`content/cv.yml` 同时驱动网页简化版和 PDF 完整版：

- 中英双语字段写成 `{zh: ..., en: ...}`
- `Experience` 的 `bullets`、`Education` 的 `details` 只出现在 PDF 完整版里
- 网页版按块排列（Contact / Summary / Experience / Education / Publications / Skills）
- PDF 是完整单页简历，链接、备注、所有 bullet 都会带上

论文标题等共享内容放在 `content/publications.yml`，首页、CV 网页、CV PDF 都从这里读。

### 图片

放在 `media/` 下，构建时会复制到 `docs/assets/media/`，Markdown 里用
`{{ root }}assets/media/xxx.png` 引用。

---

## 点云（PCA 语义云）

博客第一页顶部的点云来自每篇文章的 `summary`。构建时自动完成，不需要先跑脚本：

1. 读取有 `summary` 的文章
2. 对 summary 做 SHA-256，命中 `tmp/embedding-cache.npz` 就直接复用向量
3. 只把**没命中**的 summary 送进 Qwen3 embedding
4. 每种语言做 PCA 降到 2D，归一化到 `[-1, 1]`，内联进第一页

缓存是单个 `tmp/embedding-cache.npz`（float32，`numpy.savez` 写出），按 `(provider, model)`
分成多个 section，所以不同 content 文件夹、不同模型共用同一个文件也不会互相覆盖：

```
meta         JSON: {"version": 2, "sections": [{provider, model, dim}, ...]}
hashes_<i>   "<sha256(summary)>"
vectors_<i>  float32 (n, dim)
```

同一个 summary 哈希在不同 content 文件夹里复用同一向量（同一模型下结果相同），
整个项目只保留这一份缓存，先跑 `-c` 指向别的 content 目录也不会清掉已有条目。

所以：

- 只改一篇文章的 summary → 只重算这一篇
- 新增文章 → 只算新的
- 什么都没改 → 0 次模型调用，连 torch 都不会 import
- 想全部重算 → 删掉 `tmp/embedding-cache.npz`
- 换模型 / 换 provider → 读对应的 section，互不影响；旧 section 保留

嵌入设备由 `torch.accelerator.current_accelerator()` 决定（本机是 `xpu:0`），
没有加速器时回落到 CPU；`device: cpu` 可以强制 CPU。

如果当前 Python 没有 torch/transformers，构建会自动找 `transformer` conda 环境，
用 `tools/embed_worker.py` 子进程计算；也可以在 `blog.cloud.embed.python` 里写死路径。
`--provider hash` 是无模型预览，`--no-embed` / `blog.cloud.enabled: false` 直接隐藏点云。
缓存命中时完全不需要 ML 环境。

可选的 CLI 只用来预热缓存和查看坐标（build 会自己做这些）：

```bash
python tools/embed.py                              # 用 config，补缺失的
python tools/embed.py --provider hash              # 预览坐标，写 ./tmp/embedding-cache-hash.npz
python tools/embed.py --lang zh --cache tmp/x.npz
```

交互：鼠标靠近时局部鱼眼放大、显示最近文章的标题，点击方块进入文章。
靠得太近或完全重叠的点会顺着放大效果平滑弹开（缓动回位），因此相同 summary
的文章在点云里也能分别 hover/点击。点的颜色由 slug 稳定哈希得到，明暗主题下会
自动调整亮度。背景色跟随主题；`prefers-reduced-motion` 下不启用放大/弹开动画。

---

## CV PDF

`build.py` 默认用本机 Edge/Chrome 的 headless `--print-to-pdf`，不需要
Playwright / WeasyPrint：

```bash
python build.py             # 生成网页 + PDF
python build.py --no-pdf    # 只生成网页
python build.py --no-embed  # 只隐藏点云，其他照常
python build.py -c DIR      # 从 DIR 读取站点内容（默认 ./content）
```

`-c/--content` 的目录结构必须和 `content/` 一样（`site.yml`、`cv.yml`、
`publications.yml`、`pages/`、`blog/`、`footer.html`）。相对路径按当前工作目录解析。

- 自动查找 Edge / Chrome；也可以用 `content/site.yml` 的 `pdf.browser` 指定路径
- 找不到浏览器或打印失败时，网页上的“下载 PDF”按钮会自动隐藏，构建继续
- 打印用的 HTML 在临时目录里生成，构建结束就删掉，不会留在项目里
- 换版面：改 `templates/cv_pdf.html` 里的内联 CSS

---

## 搜索 / 分页 / 主题 / 语言

- **搜索**：构建时为每种语言生成 `data/search-{lang}.json` 和 `data/search-{lang}.js`；
  页面用 `<script>` 加载 `.js` 版本，所以直接双击 `file://` 打开 HTML 也能搜，
  不依赖 fetch。Header 和博客页的
  输入框共用一套前端逻辑，聚焦即显示，点外部关闭，支持 ↑↓/Enter。
- **分页**：`blog.page_size`；第一页 `/{lang}/blog/index.html`，后续为
  `/{lang}/blog/page/{n}.html`，点云只在第一页。
- **主题**：`site.default_theme`（`auto` 跟随系统），右上角切换，存在 localStorage。
- **语言**：URL 前缀 `/zh/`、`/en/`，右上角切换；文章 slug 在两种语言里相同时，
  切换会直接跳到对应文章，否则回到该语言的博客列表。
  新增语言：在 `content/site.yml` 的 `languages`/`i18n` 里加一项，再建
  `content/blog/{lang}/` 与 `content/pages/{lang}/index.md`。

---

## 发布

`docs/` 就是完整站点：HTML、CSS/JS、CV PDF、`docs/data/search-*.{json,js}`
全在里面；除了公式页面从 CDN 加载 MathJax，没有外部依赖。（嵌入缓存只在
本地 `tmp/`，不随站点上传。）
它不在 git 里；把 **`docs/` 整个目录**打包上传到静态存储（或另一个 Pages 仓库）
即可，不需要 Actions。站内链接全是相对路径，所以放在 `owner.github.io/<repo>/`
这种项目页路径下也能直接跑。

发布前建议：

```bash
python build.py
python -m http.server 8000 --directory docs   # 本地过一遍
```

### 上传到 GitHub Pages

在内容目录（默认 `content/publish.yml`）建一个 `publish.yml`：

```yaml
remote: HTTP格式的github仓库，方便
branch: gh-pages        # 可选，默认 gh-pages
```

构建完运行：

```bash
python build.py
python publish.py
```

`publish.py` 也支持 `-c DIR`，会从 DIR 里读 `publish.yml`；要和构建时
`build.py -c DIR` 用同一个目录。

`publish.py` 把 `docs/` 的内容作为一个 commit 强推到远端分支，不需要 Actions。
第一次发布后，在仓库 **Settings → Pages → Deploy from a branch** 里选
`gh-pages` / `(root)` 即可。

---

## 依赖说明

- 构建：`PyYAML`、`Markdown`、`Jinja2`（见 `requirements.txt`）
- 嵌入：一个带 `torch` + `transformers` 的 Python（本项目用 conda env `transformer`）；
  首次会从 Hugging Face 缓存里加载 `Qwen/Qwen3-Embedding-0.6B`
- 点云投影：纯 Python（不依赖 numpy/sklearn 的 LAPACK），几十篇文章足够快
- PDF：系统里的 Edge 或 Chrome，无需 Python 包
- 公式：MathJax 3.2.2 `tex-svg.js`，默认走 jsDelivr CDN（需要网络；可改 `math.cdn` 或自托管）
