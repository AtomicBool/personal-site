---
title: "NES.css and a Theme That Actually Toggles"
date: 2026-03-02
tags: [css, design, nes-css]
summary: "Wiring pixel borders and buttons to CSS variables for light and dark themes."
---

[nes.css](https://nostalgic-css.github.io/NES.css/) looks great, but it ships a
single palette: black pixel borders on white. A dark theme needs real variables,
not `filter: invert`.

## Define two sets of variables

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

Then override the fixed colors of nes.css:

```css
.nes-container {
  border-image: none;
  border: 4px solid var(--border);
  background: var(--panel);
  color: var(--text);
}
```

## Avoid the flash

Resolve the theme in `<head>` before any stylesheet loads:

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

The toggle then only flips `data-theme` and stores a value. Everything else is CSS.
