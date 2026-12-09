/*
 * Image Flow scene engine
 * Builds the DOM for a template. All motion is plain CSS animation (see style.css),
 * so no 3D library is needed. Used by the landing page, the studio and the export renderer.
 */
(function () {
  "use strict";

  var uid = 0;
  var GOLDEN = 137.508;

  function el(tag, cls, vars) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (vars) setVars(node, vars);
    return node;
  }

  function setVars(node, vars) {
    for (var key in vars) {
      if (Object.prototype.hasOwnProperty.call(vars, key)) {
        node.style.setProperty("--" + key, vars[key]);
      }
    }
  }

  function card(src, vars) {
    var node = el("div", "if-card", vars);
    var img = document.createElement("img");
    img.src = src;
    img.alt = "";
    img.draggable = false;
    img.decoding = "async";
    node.appendChild(img);
    return node;
  }

  function pick(images, index) {
    return images[((index % images.length) + images.length) % images.length];
  }

  function frac(x) {
    return x - Math.floor(x);
  }

  function smooth(a) {
    a = Math.max(0, Math.min(1, a));
    return a * a * (3 - 2 * a);
  }

  function stageSpan(aspect) {
    // Stage size in cqmin units: the short side is always 100.
    return { w: 100 * Math.max(1, aspect), h: 100 * Math.max(1, 1 / aspect) };
  }

  function round(n) {
    return Math.round(n * 1000) / 1000;
  }

  /* ---------------------------------------------------------------- scenes */

  var builders = {};

  builders.ring = function (o, images) {
    var n = o.cards;
    var dir = o.direction >= 0 ? 1 : -1;
    var r = (o.size / 2) / Math.tan(Math.PI / n) * (1 + o.gap / 100);
    var world = el("div", "if-world", { tilt: o.tilt });
    var spin = el("div", "if-spin", { dir: dir });
    for (var i = 0; i < n; i++) {
      spin.appendChild(card(pick(images, i), {
        a: round(i * 360 / n),
        y: round((i - (n - 1) / 2) * o.rise),
        ph: round(dir > 0 ? i / n : frac(1 - i / n)),
        fa: round(o.fade / 100 * 0.9)
      }));
    }
    world.appendChild(spin);
    return { vars: { r: round(r) }, children: [world] };
  };

  builders.globe = function (o, images) {
    var n = o.cards;
    var dir = o.direction >= 0 ? 1 : -1;
    var world = el("div", "if-world", { tilt: o.tilt });
    var spin = el("div", "if-spin", { dir: dir });
    for (var i = 0; i < n; i++) {
      var y = 1 - 2 * (i + 0.5) / n;
      var lat = Math.asin(y) * 180 / Math.PI;
      var lon = (i * GOLDEN) % 360;
      var ph = dir > 0 ? lon / 360 : frac(1 - lon / 360);
      spin.appendChild(card(pick(images, i), {
        lon: round(lon),
        lat: round(lat),
        ph: round(ph),
        fa: round(o.fade / 100 * 0.9 * Math.cos(lat * Math.PI / 180))
      }));
    }
    world.appendChild(spin);
    return { vars: { r: o.globe }, children: [world] };
  };

  builders.tunnel = function (o, images, ctx) {
    var n = o.cards;
    var world = el("div", "if-world if-sway", {});
    for (var i = 0; i < n; i++) {
      var ang = (i * GOLDEN) * Math.PI / 180;
      var item = card(pick(images, i), {
        x: round(Math.cos(ang) * o.spread * Math.max(1, ctx.aspect)),
        y: round(Math.sin(ang) * o.spread * Math.max(1, 1 / ctx.aspect)),
        ph: round(i / n)
      });
      world.appendChild(item);
    }
    return {
      vars: { zmin: -o.depth, zmax: round(o.perspective * 0.55), sway: o.sway },
      children: [world]
    };
  };

  builders.cascade = function (o, images, ctx) {
    var n = o.cards;
    var rad = o.angle * Math.PI / 180;
    var world = el("div", "if-world", {});
    for (var i = 0; i < n; i++) {
      world.appendChild(card(pick(images, i), { ph: round(i / n) }));
    }
    return {
      vars: {
        dx: round(Math.cos(rad) * o.distance * Math.max(1, ctx.aspect)),
        dy: round(Math.sin(rad) * o.distance * Math.max(1, 1 / ctx.aspect)),
        cz: 30,
        ct: o.cardTilt,
        rev: o.direction >= 0 ? "normal" : "reverse"
      },
      children: [world]
    };
  };

  builders.coverflow = function (o, images, ctx) {
    var n = o.cards;
    var id = "if-cf-" + (++uid);
    var steps = 60;
    var sx = Math.max(1, ctx.aspect);
    var gap1 = o.spacing * 1.5;
    var css = "@keyframes " + id + "{";
    for (var s = 0; s <= steps; s++) {
      var p = s / steps;
      var k = (0.5 - p) * n;
      var ak = Math.abs(k);
      var sign = k < 0 ? -1 : 1;
      var near = smooth(Math.min(ak, 1));
      var x = ak < 1 ? near * gap1 : gap1 + (ak - 1) * o.spacing;
      x *= sign * sx;
      var rot = -sign * o.sideAngle * near;
      var z = -o.sideDepth * near;
      var scale = 1 + 0.14 * (1 - near);
      var edge = Math.max(0, Math.min(1, (n / 2 - ak) / 1.2));
      css += (p * 100).toFixed(2) + "%{transform:translate3d(" + round(x) + "cqmin,0," + round(z) +
        "cqmin) rotateY(" + round(rot) + "deg) scale(" + round(scale) + ");opacity:" + round(edge) + "}";
    }
    css += "}";
    var style = document.createElement("style");
    style.textContent = css;
    var world = el("div", "if-world", {});
    for (var i = 0; i < n; i++) {
      world.appendChild(card(pick(images, i), { ph: round(i / n) }));
    }
    return {
      vars: { kf: id, rev: o.direction >= 0 ? "normal" : "reverse" },
      children: [style, world]
    };
  };

  function strips(o, images, ctx, vertical) {
    var span = stageSpan(ctx.aspect);
    var count = vertical ? o.columns : o.rows;
    var gap = o.gap;
    var ratio = o.ratio; // height / width
    var along = vertical ? 260 : 260 * Math.max(1, ctx.aspect);
    var cross = (vertical ? 132 * Math.max(1, ctx.aspect) : 132 * Math.max(1, 1 / ctx.aspect));
    var lane = (cross - gap * (count - 1)) / count; // lane thickness
    // card length along the travel direction
    var len = vertical ? lane * ratio : lane / ratio;
    var needed = Math.ceil((along * 0.9) / (len + gap));
    var m = Math.min(24, Math.max(needed, Math.min(images.length, 12)));
    var world = el("div", "if-world", {});
    var lanes = el("div", "if-lanes", {});
    for (var c = 0; c < count; c++) {
      var laneEl = el("div", "if-lane", {});
      var track = el("div", "if-track", {
        rev: (o.alternate && c % 2 === 1) ? "reverse" : "normal",
        off: round(-((c * 0.137) % 1))
      });
      for (var pass = 0; pass < 2; pass++) {
        for (var j = 0; j < m; j++) {
          track.appendChild(card(pick(images, j + c * 3), {}));
        }
      }
      laneEl.appendChild(track);
      lanes.appendChild(laneEl);
    }
    world.appendChild(lanes);
    return {
      vars: { lane: round(lane), len: round(len), count: count, along: along, cross: round(cross), sp: o.speed, tilt: o.tilt, gap: o.gap },
      children: [world]
    };
  }

  builders.drift = function (o, images, ctx) {
    var out = strips(o, images, ctx, true);
    out.vars.rotz = o.rotate;
    return out;
  };

  builders.marquee = function (o, images, ctx) {
    var out = strips(o, images, ctx, false);
    out.vars.rotz = o.rotate;
    return out;
  };

  builders.grid = function (o, images, ctx) {
    var cols = o.columns, rows = o.rows, gap = o.gap, car = o.ratio;
    var span = stageSpan(ctx.aspect);
    var availW = span.w * 0.88, availH = span.h * 0.88;
    var cw = Math.min((availW - gap * (cols - 1)) / cols, (availH - gap * (rows - 1)) / (rows * car));
    var world = el("div", "if-world", {});
    var grid = el("div", "if-gridbox", {});
    var total = cols * rows;
    var diag = Math.max(1, cols + rows - 2);
    for (var k = 0; k < total; k++) {
      var c = k % cols, r = Math.floor(k / cols);
      var f = (c + r) / diag * (o.wave / 100);
      grid.appendChild(card(pick(images, k), { ph: round(f) }));
    }
    world.appendChild(grid);
    return {
      vars: { cols: cols, rows: rows, cw: round(cw), lift: 6, rotz: o.rotate, tilt: o.tilt, gap: o.gap },
      children: [world],
      cls: "if-effect-" + o.effect
    };
  };

  /* ------------------------------------------------------------------ build */

  /**
   * build(sceneId, options, images, ctx) -> <div class="if-scene">
   *   options: values from the template's controls
   *   images:  array of image URLs (cycled to fill the scene)
   *   ctx:     { aspect: width / height of the stage, loop: seconds }
   */
  function build(sceneId, options, images, ctx) {
    var builder = builders[sceneId];
    if (!builder) throw new Error("Unknown scene: " + sceneId);
    if (!images || !images.length) images = [""];
    ctx = ctx || {};
    ctx.aspect = ctx.aspect || 1;
    var loop = ctx.loop || 16;

    var o = {};
    for (var key in options) {
      if (Object.prototype.hasOwnProperty.call(options, key)) {
        var v = options[key];
        if (typeof v === "boolean") o[key] = v ? 1 : 0;
        else if (typeof v === "string" && v !== "" && !isNaN(Number(v))) o[key] = Number(v);
        else o[key] = v;
      }
    }

    var out = builder(o, images, ctx);
    var root = el("div", "if-scene if-scene--" + sceneId + (out.cls ? " " + out.cls : ""), {
      loop: loop + "s",
      perspective: o.perspective || 120,
      radius: o.radius == null ? 4 : o.radius,
      shadow: o.shadow == null ? 40 : o.shadow,
      size: o.size || 24,
      car: o.ratio || 1
    });
    if (out.vars) setVars(root, out.vars);
    out.children.forEach(function (child) { root.appendChild(child); });
    return root;
  }

  /* ----------------------------------------------------------- stage helpers */

  function animations(stage) {
    return stage.getAnimations ? stage.getAnimations({ subtree: true }) : [];
  }

  function seek(stage, ms) {
    animations(stage).forEach(function (a) { a.currentTime = ms; });
  }

  function clock(stage) {
    var list = animations(stage);
    return list.length ? Number(list[0].currentTime) || 0 : 0;
  }

  window.ImageFlow = {
    build: build,
    seek: seek,
    clock: clock,
    animations: animations
  };
})();
