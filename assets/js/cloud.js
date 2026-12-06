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
  var MAG = Math.max(1, cfg.magnification || 1.6);
  var MAX_SPREAD = 14 + 10 * MAG;
  var EASE = 0.28;
  var GOLDEN = 2.399963229728653;
  var W = 1;
  var H = 1;
  var dpr = 1;
  var cx = 0;
  var cy = 0;
  var R = 1;
  var pointer = null;
  var raf = 0;
  var theme = {};

  points.forEach(function (point, index) {
    point._index = index;
    point._sepX = 0;
    point._sepY = 0;
    point._sx = 0;
    point._sy = 0;
    point._scale = 1;
    point._alpha = 0.92;
  });
  if (cfg.debug) window.__cloudPoints = points;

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
      var point = points[i];
      var dx = point._sx - px;
      var dy = point._sy - py;
      var dist = Math.sqrt(dx * dx + dy * dy);
      if (dist < bestDist) {
        bestDist = dist;
        best = point;
      }
    }
    return best ? { point: best, dist: bestDist } : null;
  }

  function lensInfo(base) {
    if (!pointer || reduced) {
      return { x: base.x, y: base.y, scale: 1, alpha: 0.92, t: 0 };
    }
    var dx = base.x - pointer.x;
    var dy = base.y - pointer.y;
    var dist = Math.sqrt(dx * dx + dy * dy);
    if (dist >= R) {
      return { x: base.x, y: base.y, scale: 1, alpha: 0.92, t: 0 };
    }
    var t = 1 - dist / R;
    var factor = 1 + (MAG - 1) * t * t;
    return {
      x: pointer.x + dx * factor,
      y: pointer.y + dy * factor,
      scale: 1 + 1.15 * t,
      alpha: 0.55 + 0.45 * t,
      t: t
    };
  }

  function angleFor(point) {
    return point._index * GOLDEN + (point.hue || 0) * Math.PI / 180;
  }

  /* Lay out fisheye positions, then push points apart near the lens. The
     separation scales with the same t as the magnification, so it grows out of
     the zoom instead of popping in. Current offsets ease toward the target for
     a springy "bounce open" feel. */
  function updateLayout() {
    var count = points.length;
    var infos = new Array(count);
    var targetX = new Array(count);
    var targetY = new Array(count);
    var i;

    for (i = 0; i < count; i += 1) {
      infos[i] = lensInfo(basePos(points[i]));
      targetX[i] = 0;
      targetY[i] = 0;
    }

    if (pointer && !reduced && count > 1) {
      var active = [];
      for (i = 0; i < count; i += 1) {
        if (infos[i].t > 0) active.push(i);
      }

      if (active.length > 1) {
        var ox = new Array(count);
        var oy = new Array(count);
        for (i = 0; i < count; i += 1) {
          ox[i] = 0;
          oy[i] = 0;
        }

        for (var pass = 0; pass < 8; pass += 1) {
          for (var a = 0; a < active.length; a += 1) {
            var ia = active[a];
            for (var b = a + 1; b < active.length; b += 1) {
              var ib = active[b];
              var dx = (infos[ib].x + ox[ib]) - (infos[ia].x + ox[ia]);
              var dy = (infos[ib].y + oy[ib]) - (infos[ia].y + oy[ia]);
              var dist = Math.sqrt(dx * dx + dy * dy);
              var t = Math.min(infos[ia].t, infos[ib].t);
              var minDist = MAX_SPREAD * t * t;
              if (dist >= minDist) continue;

              var ux;
              var uy;
              if (dist < 0.01) {
                var angle = angleFor(points[ia]);
                ux = Math.cos(angle);
                uy = Math.sin(angle);
              } else {
                ux = dx / dist;
                uy = dy / dist;
              }
              var push = (minDist - dist) * 0.5;
              ox[ia] -= ux * push;
              oy[ia] -= uy * push;
              ox[ib] += ux * push;
              oy[ib] += uy * push;
            }
          }
        }

        for (i = 0; i < count; i += 1) {
          targetX[i] = ox[i];
          targetY[i] = oy[i];
        }
      }
    }

    var settling = false;
    var ease = reduced ? 1 : EASE;
    for (i = 0; i < count; i += 1) {
      var point = points[i];
      var diffX = targetX[i] - point._sepX;
      var diffY = targetY[i] - point._sepY;

      if (Math.abs(diffX) > 0.05 || Math.abs(diffY) > 0.05) {
        point._sepX += diffX * ease;
        point._sepY += diffY * ease;
        if (Math.abs(targetX[i] - point._sepX) > 0.05 ||
            Math.abs(targetY[i] - point._sepY) > 0.05) {
          settling = true;
        }
      } else {
        point._sepX = targetX[i];
        point._sepY = targetY[i];
      }

      point._sx = infos[i].x + point._sepX;
      point._sy = infos[i].y + point._sepY;
      point._scale = infos[i].scale;
      point._alpha = infos[i].alpha;
    }

    return settling;
  }

  function drawPoint(point) {
    var side = Math.max(3, Math.round((point.size || 4) * 2 * point._scale));
    var left = Math.round(point._sx - side / 2);
    var top = Math.round(point._sy - side / 2);
    var color = pointColor(point);
    ctx.globalAlpha = point._alpha;
    ctx.fillStyle = color;
    ctx.shadowColor = color;
    ctx.shadowBlur = 8 * point._scale;
    ctx.fillRect(left, top, side, side);
    ctx.shadowBlur = 0;
    ctx.globalAlpha = 1;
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

    var settling = updateLayout();
    var lensR = R;
    var nearest = pointer ? nearestTo(pointer.x, pointer.y) : null;
    if (cfg.debug) window.__cloudNearest = nearest;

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

    points.forEach(drawPoint);

    var showLabel = cfg.showLabels !== false && nearest &&
      nearest.dist < lensR * 0.92;
    if (showLabel) {
      /* Redraw the hovered point last so its color matches its label even if
         something is still overlapping. */
      drawPoint(nearest.point);
      drawLabel(nearest.point.title, nearest.point._sx, nearest.point._sy);
      canvas.style.cursor = "pointer";
    } else {
      canvas.style.cursor = "default";
    }

    if (settling) schedule();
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
