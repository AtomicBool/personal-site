---
title: "Projecting Post Summaries Into a Magnifiable Point Cloud"
date: 2026-04-10
tags: [embeddings, pca, canvas]
summary: "Sentence embeddings plus PCA map posts onto a 2D plane, navigated with a fisheye lens."
---

A blog index can sort by date, or it can let you wander. Encode each post's
summary, project it to two dimensions, and draw the result as a point cloud.
Hovering magnifies the area around the pointer and reveals titles.

## Where the data comes from

Each post has a `summary` in its frontmatter. It is used only for embeddings and
is never rendered:

```yaml
---
title: "Projecting Post Summaries Into a Point Cloud"
date: 2026-04-10
summary: "Sentence embeddings plus PCA map posts onto a 2D plane."
---
```

A local script encodes the summaries with Qwen3 embeddings and runs PCA:

```python
emb = model.encode(summaries, normalize_embeddings=True)
xy = PCA(n_components=2).fit_transform(emb)
```

The result lands in `data/cloud-en.json` and is joined back to post slugs at build time.

## The lens is just a displacement function

Points first sit at their projected coordinates. When the pointer enters a radius,
push them outward along the radial direction:

```js
const t = 1 - d / R;
const f = 1 + (magnification - 1) * t * t;
x = pointer.x + (x - pointer.x) * f;
y = pointer.y + (y - pointer.y) * f;
```

Points near the center move the most and grow largest; the edge returns smoothly
to the original layout. The plain list stays below, so the lens is only an extra entrance.

> Two PCA dimensions are not much. Clusters are expected. Short, distinct summaries
> make a prettier cloud.
