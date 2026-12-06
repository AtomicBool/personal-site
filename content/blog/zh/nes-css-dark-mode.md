---
title: "NES.css 与一套能切换的暗色主题"
date: 2026-03-02
tags: [CSS, 设计, nes.css]
author: "First (nickname) Last Name"
summary: "用本地脚本生成 HTML，只上传产物，构建过程完全可复现。"
---

[nes.css](https://nostalgic-css.github.io/NES.css/) 的像素风很好看，但它
默认只有一套深色描边、白色背景的配色。想加暗色主题，光靠 `filter: invert`
是不行的，得把颜色全部换成变量。

## 先定义两套变量

```css
:root {
  --bg: #f7f5ef;
  --panel: #ffffff;
  --text: #212529;
  --border: #212529;
}

:root[data-theme="dark"] {
  --bg: #121418;
  --panel: #1a1d23;
  --text: #e9e9e6;
  --border: #cfd2d6;
}
```

然后把 nes.css 的固定颜色覆盖掉：

```css
.nes-container {
  border-image: none;
  border: 4px solid var(--border);
  background: var(--panel);
  color: var(--text);
}
```

## 别让页面闪一下

主题要在 `<head>` 里、CSS 之前决定，否则深色模式下打开页面会先白一下：

```html
<script>
(function () {
  var t = localStorage.getItem("theme");
  if (t !== "light" && t !== "dark") {
    t = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.documentElement.dataset.theme = t;
})();
</script>
```

这样切换按钮只负责改 `data-theme` 和往 `localStorage` 里写一个值，
其余全部交给 CSS。
