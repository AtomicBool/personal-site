---
title: "把博客总结投影成一片可放大的点云"
date: 2026-04-10
tags: [嵌入, PCA, Canvas]
author: "First (nickname) Last Name"
summary: "用句向量加 PCA 把文章铺到二维平面上，再用一个鱼眼放大镜做导航。"
---

博客列表除了按时间排，还可以换一种找法：把每篇文章的总结句变成向量，
压到二维，画成一片点云。鼠标移过去像放大镜一样把附近的点推开，
中间的点放大，顺带显示标题。

## 数据从哪来

每篇文章的 frontmatter 里有一个 `summary` 字段，只用来算嵌入，不在页面上显示：

```yaml
---
title: "把博客总结投影成一片可放大的点云"
date: 2026-04-10
summary: "用句向量加 PCA 把文章铺到二维平面上。"
---
```

构建时用 Qwen3 embedding 把没命中缓存的总结编码，再对每种语言做一次 PCA：

```python
vec = cache.get(sha256(summary)) or qwen3_embed(summary)
xy = pca_2d([cache[sha256(s)] for s in summaries])
```

嵌入按 `sha256(summary)` 缓存在 `data/embedding-cache.json`，所以只改一篇文章
就只重算一篇。坐标最后再和文章 slug 对上。

## 放大镜其实是个位移函数

画布上的每个点先按原始坐标画好。指针落在某个半径内时，把点沿径向往外推：

```js
const t = 1 - d / R;
const f = 1 + (magnification - 1) * t * t;
x = pointer.x + (x - pointer.x) * f;
y = pointer.y + (y - pointer.y) * f;
```

`t` 越接近中心越大，所以中心附近的点被推得更开、画得更大，
边缘平滑地回到原位。点云下面仍然保留普通列表，放大镜只是额外的一种入口。

> PCA 只有两个维度，点挤在一起是正常的。总结写得越短、主题越分散，
> 这片云就越好看。
