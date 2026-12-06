(function () {
  "use strict";

  var cfg = window.BLOG_CLOUD;
  var canvas = document.getElementById("blog-cloud");
  if (!cfg || !canvas || !cfg.points || !cfg.points.length) return;

  var ctx = canvas.getContext("2d");
  var wrap = canvas.parentElement;
  var reduced = window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var points = cfg.points;
  var W = 1;
  var H = 1;
  var dpr = 1;
  var cx = 0;
  var cy = 0;
  var R = 1;
  var pointer = null;
  var raf = 0;
  var theme = {};

  function readTheme() {
    var styles = getComputedStyle(document.documentElement);
    theme.dark = document.documentElement.dataset.theme === "dark";
    theme.labelBg = styles.getPropertyValue("--cloud-label-bg").trim() || "#fff";
    theme.labelFg = styles.getPropertyValue("--cloud-label-fg").trim() || "#111";
    theme.labelBorder = styles.getPropertyValue("--cloud-label-border").trim() || "#111";
  }

  function basePos(point) {
    return {
      x: cx + point.x * W * 0.40,
      y: cy + point.y * H * 0.38
    };
  }

  function pointColor(point) {
    var lightness = theme.dark ? 64 : 46;
    return "hsl(" + point.hue + ", 78%, " + lightness + "%)";
  }

  function nearestTo(px, py) {
    var best = null;
    var bestDist = Infinity;
    for (var i = 0; i < points.length; i += 1) {
      var pos = basePos(points[i]);
      var dx = pos.x - px;
      var dy = pos.y - py;
      var dist = Math.sqrt(dx * dx + dy * dy);
      if (dist < bestDist) {
        bestDist = dist;
        best = points[i];
      }
    }
    return best ? { point: best, dist: bestDist } : null;
  }

  function drawLabel(text, px, py) {
    var padX = 8;
    var padY = 5;
    var fontSize = 13;
    var maxWidth = Math.min(W - 24, 360);
    ctx.font = '600 ' + fontSize + 'px "Segoe UI", "Microsoft YaHei", sans-serif';

    var label = String(text || "");
    if (ctx.measureText(label).width > maxWidth - padX * 2) {
      while (label.length > 3 &&
             ctx.measureText(label + "…").width > maxWidth - padX * 2) {
        label = label.slice(0, -1);
      }
      label += "…";
    }

    var boxW = ctx.measureText(label).width + padX * 2;
    var boxH = fontSize + padY * 2;
    var x = px + 14;
    var y = py - boxH - 14;
    if (x + boxW > W - 8) x = px - boxW - 14;
    if (x < 8) x = 8;
    if (y < 8) y = py + 16;
    if (y + boxH > H - 8) y = H - boxH - 8;

    ctx.globalAlpha = 1;
    ctx.fillStyle = theme.labelBg;
    ctx.fillRect(x, y, boxW, boxH);
    ctx.strokeStyle = theme.labelBorder;
    ctx.lineWidth = 2;
    ctx.strokeRect(x + 1, y + 1, boxW - 2, boxH - 2);
    ctx.fillStyle = theme.labelFg;
    ctx.textBaseline = "middle";
    ctx.fillText(label, x + padX, y + boxH / 2 + 0.5);
  }

  function draw() {
    raf = 0;
    ctx.clearRect(0, 0, W, H);

    var lensR = R;
    var mag = Math.max(1, cfg.magnification || 1.6);
    var nearest = pointer ? nearestTo(pointer.x, pointer.y) : null;

    if (pointer && !reduced) {
      ctx.save();
      ctx.beginPath();
      ctx.arc(pointer.x, pointer.y, lensR, 0, Math.PI * 2);
      ctx.strokeStyle = theme.dark
        ? "rgba(255,255,255,0.18)"
        : "rgba(0,0,0,0.14)";
      ctx.lineWidth = 2;
      ctx.setLineDash([6, 6]);
      ctx.stroke();
      ctx.restore();
    }

    points.forEach(function (point) {
      var base = basePos(point);
      var x = base.x;
      var y = base.y;
      var scale = 1;
      var alpha = 0.92;

      if (pointer) {
        var dx = base.x - pointer.x;
        var dy = base.y - pointer.y;
        var dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < lensR) {
          if (!reduced) {
            var t = 1 - dist / lensR;
            var f = 1 + (mag - 1) * t * t;
            x = pointer.x + dx * f;
            y = pointer.y + dy * f;
            scale = 1 + 1.15 * t;
            alpha = 0.55 + 0.45 * t;
          }
        }
      }

      var side = Math.max(3, Math.round((point.size || 4) * 2 * scale));
      var left = Math.round(x - side / 2);
      var top = Math.round(y - side / 2);
      var color = pointColor(point);
      ctx.globalAlpha = alpha;
      ctx.fillStyle = color;
      ctx.shadowColor = color;
      ctx.shadowBlur = 8 * scale;
      ctx.fillRect(left, top, side, side);
      ctx.shadowBlur = 0;
      ctx.globalAlpha = 1;
    });

    var showLabel = cfg.showLabels !== false && nearest &&
      nearest.dist < lensR * 0.92;
    if (showLabel) {
      drawLabel(nearest.point.title, pointer.x, pointer.y);
      canvas.style.cursor = "pointer";
    } else {
      canvas.style.cursor = "default";
    }
  }

  function schedule() {
    if (!raf) raf = requestAnimationFrame(draw);
  }

  function resize() {
    var rect = wrap.getBoundingClientRect();
    W = Math.max(1, rect.width);
    H = Math.max(1, rect.height);
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.round(W * dpr);
    canvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cx = W / 2;
    cy = H / 2;
    R = Math.min(W, H) * (cfg.lensRadius || 0.3);
    schedule();
  }

  function updatePointer(event) {
    var rect = canvas.getBoundingClientRect();
    pointer = {
      x: event.clientX - rect.left,
      y: event.clientY - rect.top
    };
    schedule();
  }

  canvas.addEventListener("pointermove", updatePointer, { passive: true });
  canvas.addEventListener("pointerenter", updatePointer, { passive: true });
  canvas.addEventListener("pointerleave", function () {
    pointer = null;
    schedule();
  });

  canvas.addEventListener("click", function (event) {
    var rect = canvas.getBoundingClientRect();
    var nearest = nearestTo(event.clientX - rect.left, event.clientY - rect.top);
    if (nearest && nearest.dist < R * 0.92) {
      window.location.href = nearest.point.url;
    }
  });

  if (window.ResizeObserver) {
    new ResizeObserver(resize).observe(wrap);
  } else {
    window.addEventListener("resize", resize);
  }

  new MutationObserver(function () {
    readTheme();
    schedule();
  }).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["data-theme"]
  });

  readTheme();
  resize();
})();
