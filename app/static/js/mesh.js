/* ==========================================================================
   Gravitational Mesh Field
   A fine continuous mesh deformed by invisible gravitational wells. Depth
   comes from curvature and density, never from glow. Slow, subtle, and
   quiet enough to read as environment rather than decoration.
   ========================================================================== */

(function () {
  "use strict";

  var root = document.documentElement;
  var reduceMotion = root.hasAttribute("data-still") || window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function setting(name, fallback) {
    var value = parseFloat(getComputedStyle(root).getPropertyValue(name));
    return isNaN(value) ? fallback : value;
  }

  function MeshField(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d", { alpha: true });
    this.t = 0;
    this.running = false;
    this.dpr = Math.min(window.devicePixelRatio || 1, 2);

    this.resize();
    this.seedWells();
    this.bind();

    if (reduceMotion) {
      this.draw();          // one static frame
    } else {
      this.observe();
    }
  }

  MeshField.prototype.config = function () {
    var w = this.w;
    var mobile = w < 760;
    // Density and speed are design settings; read once, not every frame.
    if (!this.spacing) { this.spacing = setting("--mesh-spacing", 56); this.pace = setting("--mesh-speed", 1); }
    return {
      spacing: mobile ? Math.max(this.spacing, 64) : Math.max(this.spacing, 16),
      wellCount: mobile ? 2 : 3,
      speed: 0.00012 * this.pace
    };
  };

  MeshField.prototype.resize = function () {
    var rect = this.canvas.getBoundingClientRect();
    this.w = Math.max(rect.width, 1);
    this.h = Math.max(rect.height, 1);
    this.canvas.width = Math.round(this.w * this.dpr);
    this.canvas.height = Math.round(this.h * this.dpr);
    this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    this.seedWells();
  };

  MeshField.prototype.seedWells = function () {
    var cfg = this.config();
    var w = this.w, h = this.h;
    // Wells drift on slow independent lissajous paths so the field never
    // visibly loops or pulses.
    this.wells = [];
    for (var i = 0; i < cfg.wellCount; i++) {
      this.wells.push({
        ax: 0.18 + 0.28 * i,
        ay: 0.2 + 0.22 * i,
        fx: 0.6 + i * 0.37,
        fy: 0.45 + i * 0.29,
        phase: i * 2.1,
        // Wide radius + low strength keeps the deformation a gentle bend
        // rather than a visible dimple.
        radius: (i === 0 ? 0.62 : 0.48) * Math.max(w, h) + 200,
        strength: i === 0 ? 22 : 15
      });
    }
  };

  MeshField.prototype.wellPositions = function () {
    var w = this.w, h = this.h, t = this.t, out = [];
    for (var i = 0; i < this.wells.length; i++) {
      var s = this.wells[i];
      out.push({
        x: w * (0.5 + s.ax * Math.sin(t * s.fx + s.phase)),
        y: h * (0.5 + s.ay * Math.cos(t * s.fy + s.phase * 0.7)),
        radius: s.radius,
        strength: s.strength
      });
    }
    return out;
  };

  // Displace a point toward every active well; falloff is smooth and local.
  MeshField.prototype.displace = function (x, y, wells, cfg) {
    var dx = 0, dy = 0, i, w, ox, oy, d2, d, fall;

    for (i = 0; i < wells.length; i++) {
      w = wells[i];
      ox = w.x - x; oy = w.y - y;
      d2 = ox * ox + oy * oy;
      d = Math.sqrt(d2) || 1;
      fall = w.strength / (1 + d2 / (w.radius * w.radius));
      dx += (ox / d) * fall;
      dy += (oy / d) * fall;
    }

    return [x + dx, y + dy];
  };

  MeshField.prototype.strokeStyle = function () {
    // Read from the canvas, so contrast sections get the right line colour.
    var styles = getComputedStyle(this.canvas);
    var rgb = (styles.getPropertyValue("--mesh-rgb") || "28,28,28").trim();
    var alpha = parseFloat(styles.getPropertyValue("--mesh-alpha")) || 0.1;
    return "rgba(" + rgb + "," + alpha + ")";
  };

  MeshField.prototype.draw = function () {
    var ctx = this.ctx, cfg = this.config();
    if (!this.ink) this.ink = this.strokeStyle();
    var w = this.w, h = this.h;
    var step = cfg.spacing;

    // A margin of off-canvas nodes keeps deformation continuous at the edges.
    var pad = step * 2;
    var cols = Math.ceil((w + pad * 2) / step);
    var rows = Math.ceil((h + pad * 2) / step);
    var wells = this.wellPositions();

    ctx.clearRect(0, 0, w, h);
    ctx.strokeStyle = this.ink;
    ctx.lineWidth = 1;

    var r, c, x, y, p, prev;

    // Horizontal lines, drawn as smooth curves through displaced nodes.
    for (r = 0; r <= rows; r++) {
      y = -pad + r * step;
      ctx.beginPath();
      prev = null;
      for (c = 0; c <= cols; c++) {
        x = -pad + c * step;
        p = this.displace(x, y, wells, cfg);
        if (!prev) { ctx.moveTo(p[0], p[1]); }
        else { ctx.quadraticCurveTo(prev[0], prev[1], (prev[0] + p[0]) / 2, (prev[1] + p[1]) / 2); }
        prev = p;
      }
      if (prev) ctx.lineTo(prev[0], prev[1]);
      ctx.stroke();
    }

    // Vertical lines.
    for (c = 0; c <= cols; c++) {
      x = -pad + c * step;
      ctx.beginPath();
      prev = null;
      for (r = 0; r <= rows; r++) {
        y = -pad + r * step;
        p = this.displace(x, y, wells, cfg);
        if (!prev) { ctx.moveTo(p[0], p[1]); }
        else { ctx.quadraticCurveTo(prev[0], prev[1], (prev[0] + p[0]) / 2, (prev[1] + p[1]) / 2); }
        prev = p;
      }
      if (prev) ctx.lineTo(prev[0], prev[1]);
      ctx.stroke();
    }
  };

  MeshField.prototype.frame = function (now) {
    if (!this.running) return;
    if (!this.canvas.isConnected) { this.running = false; return; }
    this.t = now * this.config().speed;
    this.draw();
    window.requestAnimationFrame(this.frame.bind(this));
  };

  MeshField.prototype.start = function () {
    if (this.running || reduceMotion) return;
    this.running = true;
    window.requestAnimationFrame(this.frame.bind(this));
  };

  MeshField.prototype.stop = function () { this.running = false; };

  // Only animate while the canvas is actually on screen.
  MeshField.prototype.observe = function () {
    var self = this;
    if (!("IntersectionObserver" in window)) { this.start(); return; }
    new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) self.start();
        else self.stop();
      });
    }, { rootMargin: "120px" }).observe(this.canvas);
  };

  MeshField.prototype.bind = function () {
    var self = this;
    var resizeTimer;

    window.addEventListener("resize", function () {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(function () {
        self.resize();
        if (reduceMotion) self.draw();
      }, 160);
    });

    // Repaint on theme change so mesh contrast follows the surface.
    window.addEventListener("vex:themechange", function () {
      self.ink = null;
      self.spacing = 0;
      if (!self.running) self.draw();
    });
  };

  /* ==========================================================================
     Gravity sheet
     The same mesh, laid flat and seen at an angle: every company is a mass
     resting in it. Wells drift slowly and each label is pinned to its own well.
     ========================================================================== */

  function Sheet(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.nodes = Array.prototype.slice.call(canvas.parentElement.querySelectorAll("[data-node]"));
    this.depth = (parseFloat(canvas.getAttribute("data-depth")) || 100) / 100;
    this.yaw = this.toYaw = -0.5;
    this.tilt = this.toTilt = 0.5;
    this.t = 0;
    var count = Math.max(this.nodes.length, 1), self = this;
    // The heaviest mass sits in the middle; the rest settle around it.
    this.masses = [{ x: 0, z: 0, m: 1.5, p: 0 }];
    // Two flanks, right and left, so none stands right behind or in front of it.
    var rest = count - 1, right = Math.ceil(rest / 2);
    for (var i = 1; i <= rest; i++) {
      var onRight = i <= right, n = onRight ? right : rest - right, k = onRight ? i - 1 : i - 1 - right;
      var seen = (onRight ? 0 : Math.PI) + (n > 1 ? k / (n - 1) - 0.5 : 0) * (n > 2 ? 1.9 : 1.35) + 0.08, a = seen - this.yaw, r = (onRight ? 0.8 : 0.66) + (i % 2) * 0.08;
      this.masses.push({ x: Math.cos(a) * r, z: Math.sin(a) * r, m: 0.62 + (i % 3) * 0.14, p: i * 1.7 });
    }
    this.resize();
    window.addEventListener("resize", function () { self.resize(); if (!self.running) self.draw(); });
    window.addEventListener("vex:themechange", function () { self.rgb = null; if (!self.running) self.draw(); });
    if (reduceMotion) { this.draw(); return; }
    new IntersectionObserver(function (entries) {
      var on = entries[0].isIntersecting;
      if (on && !self.running) { self.running = true; requestAnimationFrame(self.frame.bind(self)); }
      self.running = on;
    }).observe(canvas);
  }

  Sheet.prototype.resize = function () {
    var dpr = Math.min(window.devicePixelRatio || 1, 2), box = this.canvas.getBoundingClientRect();
    this.w = Math.max(box.width, 1); this.h = Math.max(box.height, 1);
    this.canvas.width = this.w * dpr; this.canvas.height = this.h * dpr;
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  };

  Sheet.prototype.drop = function (x, z) {
    var y = 0;
    for (var i = 0; i < this.live.length; i++) {
      var b = this.live[i], dx = x - b.x, dz = z - b.z;
      y += b.m * 0.034 / (dx * dx + dz * dz + 0.034);
    }
    return y * 0.7 * this.depth + Math.sin(x * 3 + this.t * 0.5) * Math.cos(z * 2.6 - this.t * 0.4) * 0.012;
  };

  Sheet.prototype.project = function (x, y, z) {
    var X = x * this.cy - z * this.sy, Z = x * this.sy + z * this.cy;
    var Y = y * this.ct + Z * this.st, D = Z * this.ct - y * this.st;
    var s = 3.1 / (3.1 - D) * this.scale;
    return [this.w * (this.w > 600 ? 0.54 : 0.5) + X * s, this.h * 0.4 + Y * s, D];
  };

  Sheet.prototype.draw = function () {
    var ctx = this.ctx, w = this.w, h = this.h, i, j, self = this;
    if (!this.rgb) this.rgb = getComputedStyle(this.canvas).getPropertyValue("--mesh-rgb").trim() || "28,28,28";
    this.scale = Math.min(w * 0.46, h * 0.62);
    this.cy = Math.cos(this.yaw); this.sy = Math.sin(this.yaw);
    this.ct = Math.cos(this.tilt); this.st = Math.sin(this.tilt);
    this.live = this.masses.map(function (b) {
      return { m: b.m, x: b.x + Math.sin(self.t * 0.21 + b.p) * 0.05, z: b.z + Math.cos(self.t * 0.17 + b.p) * 0.05 };
    });
    ctx.clearRect(0, 0, w, h);

    var N = w < 520 ? 34 : 46, R = 1.42, P = [];
    for (i = 0; i <= N; i++) {
      P.push([]);
      for (j = 0; j <= N; j++) {
        var x = (i / N * 2 - 1) * R, z = (j / N * 2 - 1) * R, p = this.project(x, this.drop(x, z), z);
        // Lines thin out towards the rim, so the sheet has no hard edge.
        var edge = 1 - Math.min(1, Math.sqrt(x * x + z * z) / R);
        p[3] = Math.min(1, edge * 1.9) * (0.3 + 0.42 * Math.max(0, Math.min(1, (p[2] + 1.2) / 2.2)));
        if (w > 600) p[3] *= Math.max(0, Math.min(1, p[0] / (w * 0.24)));
        P[i].push(p);
      }
    }
    // Segments are grouped by opacity: a few strokes instead of thousands.
    var bands = [];
    for (i = 0; i < 9; i++) bands.push([]);
    function seg(a, b) {
      var band = Math.round((a[3] + b[3]) * 0.5 * 11);
      if (band > 0) bands[Math.min(band, 8)].push(a, b);
    }
    for (i = 0; i <= N; i++) for (j = 0; j < N; j++) { seg(P[i][j], P[i][j + 1]); seg(P[j][i], P[j + 1][i]); }
    for (i = 1; i < 9; i++) {
      ctx.beginPath();
      for (j = 0; j < bands[i].length; j += 2) {
        ctx.moveTo(bands[i][j][0], bands[i][j][1]); ctx.lineTo(bands[i][j + 1][0], bands[i][j + 1][1]);
      }
      ctx.strokeStyle = "rgba(" + this.rgb + "," + i / 11 + ")";
      ctx.lineWidth = 0.6 + i * 0.07;
      ctx.stroke();
    }

    var taken = [], balls = this.live.map(function (b) {
      var radius = 0.052 + b.m * 0.026, c = self.project(b.x, self.drop(b.x, b.z) - radius * 1.1, b.z);
      return [c[0], c[1], radius * self.scale * 1.05];
    });
    this.live.forEach(function (b, n) {
      var radius = 0.052 + b.m * 0.026, y = self.drop(b.x, b.z), c = self.project(b.x, y - radius * 1.1, b.z);
      var r = radius * self.scale * 1.05;
      ctx.globalCompositeOperation = "destination-out";
      ctx.beginPath(); ctx.arc(c[0], c[1], r, 0, 7); ctx.fill();
      ctx.globalCompositeOperation = "source-over";
      // One flat tone: matte, no highlight.
      ctx.fillStyle = "rgb(" + self.rgb + ")"; ctx.fill();
      var label = self.nodes[n];
      if (!label) return;
      var half = label.offsetWidth / 2, lift = r + (n ? 30 : 58);
      var lx = Math.max(half + 8, Math.min(w - half - 8, c[0])), top = c[1] - lift - label.offsetHeight;
      // Two names never overlap: lift the later one, or on a narrow screen,
      // where there is no room for every name, leave it out.
      function hit() { return taken.filter(function (t) { return Math.abs(t[0] - lx) < t[1] + half + 6 && Math.abs(t[2] - top) < 36; })[0]; }
      for (var tries = 0, other; w > 600 && tries < 4 && (other = hit()); tries++) top = other[2] - 38;
      var clear = !hit() && (w > 600 || !balls.some(function (o, i) {
        return i !== n && Math.abs(o[0] - lx) < half + o[2] && o[1] + o[2] > top && o[1] - o[2] < top + label.offsetHeight;
      }));
      label.classList.toggle("is-placed", clear);
      if (!clear) return;
      taken.push([lx, half, top]);
      ctx.beginPath(); ctx.moveTo(c[0], c[1] - r); ctx.lineTo(c[0], top + label.offsetHeight);
      ctx.strokeStyle = "rgba(" + self.rgb + ",0.5)"; ctx.lineWidth = 1; ctx.stroke();
      label.style.transform = "translate(" + (lx - half).toFixed(1) + "px," + top.toFixed(1) + "px)";
    });
  };

  Sheet.prototype.frame = function (now) {
    if (!this.running || !this.canvas.isConnected) { this.running = false; return; }
    this.pace = this.pace === undefined ? setting("--mesh-speed", 1) : this.pace;
    this.t = now / 1000 * this.pace;
    this.yaw += (this.toYaw + Math.sin(this.t * 0.12) * 0.08 - this.yaw) * 0.045;
    this.tilt += (this.toTilt - this.tilt) * 0.045;
    this.draw();
    requestAnimationFrame(this.frame.bind(this));
  };

  window.VexCanvas = function (scope) {
    scope.querySelectorAll("canvas[data-mesh]").forEach(function (el) { new MeshField(el); });
    scope.querySelectorAll("canvas[data-sheet]").forEach(function (el) { new Sheet(el); });
  };
})();
