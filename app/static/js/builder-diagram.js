/* The diagram editor: boxes that can be dragged, resized and connected.
   Data shape and routing are the same as app/cms/diagram.py, which draws the
   published version. */
(function () {
  "use strict";
  var NS = "http://www.w3.org/2000/svg";

  function route(a, b, style) {
    var ax = a.x + a.w / 2, ay = a.y + a.h / 2, bx = b.x + b.w / 2, by = b.y + b.h / 2;
    var vertical = Math.max(b.y - (a.y + a.h), a.y - (b.y + b.h)) >= 0, x1, y1, x2, y2;
    if (vertical) { x1 = ax; x2 = bx; if (by > ay) { y1 = a.y + a.h; y2 = b.y; } else { y1 = a.y; y2 = b.y + b.h; } }
    else { y1 = ay; y2 = by; if (bx > ax) { x1 = a.x + a.w; x2 = b.x; } else { x1 = a.x; x2 = b.x + b.w; } }
    var mx = (x1 + x2) / 2, my = (y1 + y2) / 2, path;
    if (style === "straight") path = ["M", x1, y1, "L", x2, y2];
    else if (style === "curve") path = vertical ? ["M", x1, y1, "C", x1, my, x2, my, x2, y2] : ["M", x1, y1, "C", mx, y1, mx, y2, x2, y2];
    else path = vertical ? ["M", x1, y1, "L", x1, my, "L", x2, my, "L", x2, y2] : ["M", x1, y1, "L", mx, y1, "L", mx, y2, "L", x2, y2];
    return { d: path.join(" "), x: mx, y: my };
  }
  function s(tag, attrs, parent) {
    var e = document.createElementNS(NS, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (parent) parent.append(e);
    return e;
  }

  window.addEventListener("DOMContentLoaded", function () {
    var B = window.B, h = B.h;
    B.diagramRoute = route;
    B.diagram = function (initial, done) {
      var data = B.copy(initial && initial.nodes ? initial : { w: 880, h: 420, nodes: [], edges: [] });
      data.nodes.forEach(function (n) { n.shape = n.shape || "box"; n.fill = n.fill || "line"; });
      var past = [], future = [], picked = [], edge = null, link = null, scale = 1, guides = [];
      var side = h("div.dg-side"), canvas = h("div.dg-canvas"), svg = s("svg", { class: "dg" });
      canvas.append(svg);
      function snap(v) { return Math.round(v / 4) * 4; }
      function keep() { past.push(JSON.stringify(data)); if (past.length > 80) past.shift(); future = []; }
      function step(from, to) { if (!from.length) return; to.push(JSON.stringify(data)); data = JSON.parse(from.pop()); picked = []; edge = null; draw(); panel(); }
      function node(id) { return data.nodes.filter(function (n) { return n.id === id; })[0]; }
      function change(run) { keep(); run(); draw(); }
      function at(e) { var r = svg.getBoundingClientRect(); return { x: (e.clientX - r.left) / scale, y: (e.clientY - r.top) / scale }; }

      function add(shape) {
        change(function () {
          var id = "n" + Date.now().toString(36), n = { id: id, x: 40, y: 20 + Math.max.apply(0, [0].concat(data.nodes.map(function (o) { return o.y + o.h; }))), w: shape === "circle" ? 130 : 190, h: shape === "circle" ? 130 : shape === "pill" ? 50 : shape === "plain" ? 40 : 90,
            title: shape === "plain" ? "" : "New box", text: shape === "plain" ? "Text" : "", tag: "", url: "", shape: shape, fill: "soft" };
          data.nodes.push(n); picked = [id]; edge = null; grow();
        });
        panel();
      }
      function remove() {
        if (edge !== null) change(function () { data.edges.splice(edge, 1); edge = null; });
        else if (picked.length) change(function () {
          data.nodes = data.nodes.filter(function (n) { return picked.indexOf(n.id) < 0; });
          data.edges = data.edges.filter(function (e) { return node(e.from) && node(e.to); });
          picked = [];
        });
        panel();
      }
      function duplicate() {
        change(function () {
          picked = picked.map(function (id, i) { var n = B.copy(node(id)); n.id = "n" + Date.now().toString(36) + i; n.x += 24; n.y += 24; data.nodes.push(n); return n.id; });
        });
        panel();
      }
      function align(how) {
        var ns = picked.map(node);
        change(function () {
          var min = function (k) { return Math.min.apply(0, ns.map(function (n) { return n[k]; })); };
          var x2 = Math.max.apply(0, ns.map(function (n) { return n.x + n.w; })), y2 = Math.max.apply(0, ns.map(function (n) { return n.y + n.h; })), x1 = min("x"), y1 = min("y");
          if (how === "space-x" || how === "space-y") {
            var p = how === "space-x" ? "x" : "y", z = p === "x" ? "w" : "h", total = 0;
            ns.sort(function (a, b) { return a[p] - b[p]; }); ns.forEach(function (n) { total += n[z]; });
            var gap = ((p === "x" ? x2 - x1 : y2 - y1) - total) / (ns.length - 1), pos = p === "x" ? x1 : y1;
            ns.forEach(function (n) { n[p] = snap(pos); pos += n[z] + gap; });
          } else ns.forEach(function (n) {
            if (how === "left") n.x = x1; if (how === "right") n.x = x2 - n.w; if (how === "center") n.x = (x1 + x2 - n.w) / 2;
            if (how === "top") n.y = y1; if (how === "bottom") n.y = y2 - n.h; if (how === "middle") n.y = (y1 + y2 - n.h) / 2;
          });
        });
      }

      function draw() {
        scale = Math.min(1.25, Math.max(0.45, (canvas.clientWidth - 64) / data.w));
        svg.setAttribute("viewBox", "0 0 " + data.w + " " + data.h); svg.setAttribute("width", data.w * scale); svg.setAttribute("height", data.h * scale);
        svg.replaceChildren();
        var defs = s("defs", {}, svg), m = s("marker", { id: "dgm-arrow", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" }, defs);
        s("path", { d: "M1 1L9 5L1 9", fill: "none", stroke: "context-stroke" }, m);
        data.edges.forEach(function (e, i) {
          var r = route(node(e.from), node(e.to), e.route || "elbow");
          var p = s("path", { class: "dgm-edge dgm-edge--" + (e.line || "solid"), d: r.d }, svg);
          if (e.arrow) p.setAttribute("marker-end", "url(#dgm-arrow)");
          if (edge === i) s("path", { class: "sel", d: r.d }, svg);
          if (e.label) s("text", { class: "dgm-label", x: r.x, y: r.y - 6, "text-anchor": "middle" }, svg).textContent = e.label;
          s("path", { class: "hit", d: r.d }, svg).addEventListener("pointerdown", function (ev) { ev.stopPropagation(); edge = i; picked = []; draw(); panel(); });
        });
        data.nodes.forEach(function (n) {
          var g = s("g", { class: "node dgm dgm--" + n.fill }, svg);
          if (n.shape === "circle") s("ellipse", { class: "dgm-shape", cx: n.x + n.w / 2, cy: n.y + n.h / 2, rx: n.w / 2, ry: n.h / 2 }, g);
          else s("rect", { class: "dgm-shape", x: n.x, y: n.y, width: n.w, height: n.h, rx: n.shape === "pill" ? n.h / 2 : 14, style: n.shape === "plain" ? "stroke:none;fill:transparent" : "" }, g);
          var f = s("foreignObject", { x: n.x, y: n.y, width: n.w, height: n.h }, g), t = h("div.dgm-node");
          if (n.title) t.append(h("strong", null, n.title)); if (n.text) t.append(h("span", null, n.text)); if (n.tag) t.append(h("em", null, n.tag));
          f.append(t);
          g.addEventListener("pointerdown", function (e) { grab(e, n); });
          g.addEventListener("dblclick", function () { picked = [n.id]; edge = null; panel(); var i = side.querySelector("input,textarea"); if (i) { i.focus(); i.select(); } });
          if (picked.indexOf(n.id) > -1) {
            s("rect", { class: "sel", x: n.x - 4, y: n.y - 4, width: n.w + 8, height: n.h + 8, rx: 6 }, svg);
            if (picked.length === 1) {
              [[n.x + n.w / 2, n.y - 14], [n.x + n.w / 2, n.y + n.h + 14], [n.x - 14, n.y + n.h / 2], [n.x + n.w + 14, n.y + n.h / 2]].forEach(function (c) {
                s("circle", { class: "dot", cx: c[0], cy: c[1], r: 6 }, svg).addEventListener("pointerdown", function (e) { connect(e, n); });
              });
              s("rect", { class: "size", x: n.x + n.w - 1, y: n.y + n.h - 1, width: 10, height: 10, rx: 2 }, svg).addEventListener("pointerdown", function (e) { size(e, n); });
            }
          }
        });
        if (link) s("path", { class: "sel", d: "M" + link.x1 + " " + link.y1 + "L" + link.x2 + " " + link.y2 }, svg);
        guides.forEach(function (g) { s("line", { class: "guide", x1: g[0], y1: g[1], x2: g[2], y2: g[3] }, svg); });
      }
      function drag(move, up) {
        function m(e) { move(e); draw(); }
        function u(e) { window.removeEventListener("pointermove", m); window.removeEventListener("pointerup", u); guides = []; if (up) up(e); draw(); panel(); }
        window.addEventListener("pointermove", m); window.addEventListener("pointerup", u);
      }
      function grab(e, n) {
        e.stopPropagation(); e.preventDefault();
        if (document.activeElement && side.contains(document.activeElement)) document.activeElement.blur();
        if (e.shiftKey) { var k = picked.indexOf(n.id); if (k > -1) picked.splice(k, 1); else picked.push(n.id); } else if (picked.indexOf(n.id) < 0) picked = [n.id];
        edge = null;
        var from = at(e), was = picked.map(function (id) { var x = node(id); return { n: x, x: x.x, y: x.y }; }), kept = false;
        draw(); panel();
        drag(function (ev) {
          var p = at(ev), dx = p.x - from.x, dy = p.y - from.y;
          if (!kept) { if (Math.abs(dx) + Math.abs(dy) < 3) return; keep(); kept = true; }
          // Line up with the other boxes when close.
          var lead = was.filter(function (w) { return w.n === n; })[0]; guides = [];
          if (lead) {
            var x = snap(lead.x + dx), y = snap(lead.y + dy);
            data.nodes.some(function (o) { if (picked.indexOf(o.id) > -1) return false; var c = o.x + o.w / 2; if (Math.abs(x + n.w / 2 - c) < 6) { x = c - n.w / 2; guides.push([c, 0, c, data.h]); return true; } if (Math.abs(x - o.x) < 6) { x = o.x; guides.push([x, 0, x, data.h]); return true; } return false; });
            data.nodes.some(function (o) { if (picked.indexOf(o.id) > -1) return false; var c = o.y + o.h / 2; if (Math.abs(y + n.h / 2 - c) < 6) { y = c - n.h / 2; guides.push([0, c, data.w, c]); return true; } if (Math.abs(y - o.y) < 6) { y = o.y; guides.push([0, y, data.w, y]); return true; } return false; });
            dx = x - lead.x; dy = y - lead.y;
          }
          was.forEach(function (w) { w.n.x = Math.max(0, w.x + dx); w.n.y = Math.max(0, w.y + dy); });
          grow();
        });
      }
      function size(e, n) {
        e.stopPropagation(); keep(); var from = at(e), w = n.w, z = n.h;
        drag(function (ev) { var p = at(ev); n.w = Math.max(40, snap(w + p.x - from.x)); n.h = Math.max(24, snap(z + p.y - from.y)); grow(); });
      }
      function connect(e, n) {
        e.stopPropagation(); link = { x1: n.x + n.w / 2, y1: n.y + n.h / 2 };
        link.x2 = link.x1; link.y2 = link.y1;
        drag(function (ev) { var p = at(ev); link.x2 = p.x; link.y2 = p.y; }, function (ev) {
          var p = at(ev); link = null;
          var to = data.nodes.filter(function (o) { return o !== n && p.x >= o.x && p.x <= o.x + o.w && p.y >= o.y && p.y <= o.y + o.h; }).pop();
          if (to) { keep(); data.edges.push({ from: n.id, to: to.id, label: "", line: "solid", route: "elbow", arrow: false }); edge = data.edges.length - 1; picked = []; }
        });
      }
      function grow() { data.nodes.forEach(function (n) { data.w = Math.min(3000, Math.max(data.w, Math.ceil(n.x + n.w + 8))); data.h = Math.min(3000, Math.max(data.h, Math.ceil(n.y + n.h + 8))); }); }

      function bind(target, f) {
        return B.control(f, function () { return target[f.key]; }, function (v, more) { if (!bind.typing) keep(); bind.typing = !!more; target[f.key] = v; draw(); }, { refresh: panel });
      }
      function panel() {
        bind.typing = false;
        var tools = h("div.dg-tools", { style: "margin-bottom:18px" }, [["box", "Box", "fa-square"], ["pill", "Pill", "fa-capsules"], ["circle", "Circle", "fa-circle"], ["plain", "Text", "fa-font"]].map(function (t) {
          return h("button.btn.quiet.small", { type: "button", onclick: function () { add(t[0]); } }, B.icon(t[2]), t[1]); }));
        side.replaceChildren(h("div.group-name", null, "Add"), tools);
        if (edge !== null && data.edges[edge]) {
          var e = data.edges[edge];
          side.append(h("div.group-name", null, "Line"), bind(e, { key: "label", label: "Label", kind: "text" }),
            bind(e, { key: "line", label: "Style", kind: "select", options: [["solid", "Solid"], ["dashed", "Dotted"], ["flow", "Moving pulse"]] }),
            bind(e, { key: "route", label: "Path", kind: "select", options: [["elbow", "Right angles"], ["straight", "Straight"], ["curve", "Curved"]] }),
            bind(e, { key: "arrow", label: "Arrowhead", kind: "bool" }),
            h("div.btns", null, h("button", { onclick: function () { change(function () { var f = e.from; e.from = e.to; e.to = f; }); } }, "Reverse"), h("button", { onclick: remove }, "Delete line")));
        } else if (picked.length === 1) {
          var n = node(picked[0]);
          side.append(h("div.group-name", null, "Box"), bind(n, { key: "title", label: "Title", kind: "text" }), bind(n, { key: "text", label: "Text", kind: "textarea" }), bind(n, { key: "tag", label: "Small code", kind: "text" }),
            bind(n, { key: "url", label: "Link", kind: "url" }), h("div.pair", null, bind(n, { key: "shape", label: "Shape", kind: "select", options: [["box", "Box"], ["pill", "Pill"], ["circle", "Circle"], ["plain", "No outline"]] }),
              bind(n, { key: "fill", label: "Fill", kind: "select", options: [["line", "Outline"], ["soft", "Soft"], ["solid", "Solid"]] })),
            h("div", null, bind(n, { key: "w", label: "Width", kind: "range", min: 40, max: 900, step: 4 }), bind(n, { key: "h", label: "Height", kind: "range", min: 24, max: 600, step: 4 })),
            h("div.btns", null, h("button", { onclick: duplicate }, "Duplicate"), h("button", { onclick: remove }, "Delete")));
        } else if (picked.length > 1) {
          side.append(h("div.group-name", null, picked.length + " boxes"), h("div.dg-tools", null, [["left", "fa-align-left", "Line up left"], ["center", "fa-align-center", "Line up centres"], ["right", "fa-align-right", "Line up right"],
            ["top", "fa-arrow-up", "Line up tops"], ["middle", "fa-arrows-left-right-to-line", "Line up middles"], ["bottom", "fa-arrow-down", "Line up bottoms"], ["space-x", "fa-arrows-left-right", "Space evenly across"], ["space-y", "fa-arrows-up-down", "Space evenly down"]].map(function (a) {
            return B.tool(a[1], a[2], function () { align(a[0]); }); })), h("div.btns", { style: "margin-top:14px" }, h("button", { onclick: duplicate }, "Duplicate"), h("button", { onclick: remove }, "Delete")));
        } else {
          side.append(h("div.group-name", null, "Canvas"), h("div", null, bind(data, { key: "w", label: "Width", kind: "range", min: 300, max: 2400, step: 20 }), bind(data, { key: "h", label: "Height", kind: "range", min: 120, max: 1800, step: 10 })),
            h("p.f-help", null, "Drag boxes to move them. Click one, then pull a line from its white dots to another box to connect them. Shift-click picks several. Double-click to rename."));
        }
      }
      svg.addEventListener("pointerdown", function () { picked = []; edge = null; draw(); panel(); });
      function key(e) {
        if (!canvas.isConnected) { document.removeEventListener("keydown", key); return; }
        if (/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
        var mod = e.ctrlKey || e.metaKey, move = { ArrowLeft: [-4, 0], ArrowRight: [4, 0], ArrowUp: [0, -4], ArrowDown: [0, 4] }[e.key];
        if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); remove(); }
        else if (mod && e.key.toLowerCase() === "z") { e.preventDefault(); e.stopImmediatePropagation(); if (e.shiftKey) step(future, past); else step(past, future); }
        else if (mod && e.key.toLowerCase() === "d" && picked.length) { e.preventDefault(); duplicate(); }
        else if (move && picked.length) { e.preventDefault(); change(function () { picked.map(node).forEach(function (n) { n.x = Math.max(0, n.x + move[0]); n.y = Math.max(0, n.y + move[1]); }); }); }
      }
      document.addEventListener("keydown", key);
      var close = B.modal("Diagram", h("div.dg", null, canvas, side), { size: "full", bare: true, stay: true, closed: function () { document.removeEventListener("keydown", key); window.removeEventListener("resize", draw); },
        head: h("div.f-inline", { style: "gap:6px" }, B.tool("fa-rotate-left", "Undo", function () { step(past, future); }), B.tool("fa-rotate-right", "Redo", function () { step(future, past); }),
          h("button.btn.solid", { onclick: function () { done(data); close(); } }, "Use this diagram")) });
      window.addEventListener("resize", draw);
      draw(); panel();
    };
  });
})();
