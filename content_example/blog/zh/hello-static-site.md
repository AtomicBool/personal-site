---
title: "为什么我把博客做成了静态站"
date: 2026-01-18
tags: [静态网站, Python, 工具]
author: "First (nickname) Last Name"
summary: "用本地脚本生成 HTML，只上传产物，构建过程完全可复现。"
---

我一直觉得，博客这种东西不应该需要一整套服务才能活着。文章是文本，
页面是文本，最后给读者的也是文本。既然如此，为什么不在本地把它算出来？

## 一条命令生成整站

现在的工作流是这样：

1. 在 `content/blog/zh/` 里写 Markdown
2. 运行 `python build.py`
3. 把 `docs/` 上传到 GitHub Pages

没有 CI，没有运行时依赖。构建脚本只用了 Python 标准库加上
`markdown`、`PyYAML` 和 `Jinja2`，几十行就能把整站渲染出来。

```python
posts = load_posts("content/blog/zh")
for post in posts:
    html = markdown.markdown(post["body"])
    write(f"docs/zh/blog/{post['slug']}.html", html)
```

> 构建过程越短，你越愿意改东西。这是我把整套 CI 删掉之后最大的感受。

## 代价是什么

静态站不是没有成本。它把复杂度从"服务器"挪到了"构建脚本"：

| 需求 | 静态站的做法 |
| --- | --- |
| 全文搜索 | 构建时生成索引，浏览器里搜 |
| 评论 | 外挂第三方服务，或者干脆不要 |
| 分页 | 生成时多写几个页面 |

对我来说这些都能接受。尤其是搜索，几十篇文章的索引只有几十 KB，
在浏览器里做子串匹配完全够用。
