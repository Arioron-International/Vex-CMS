/* Input controls for the editor. Each control is built from a field
   definition (see app/cms/blocks.py) and reports changes through set(). */
(function () {
  "use strict";
  var B = window.B = {};
  var boot = B.boot = JSON.parse(document.getElementById("boot").textContent);
  var csrf = document.querySelector('meta[name="csrf-token"]').content;

  B.h = function h(tag, attrs) {
    var parts = tag.split("."), node = document.createElement(parts[0] || "div");
    if (parts.length > 1) node.className = parts.slice(1).join(" ");
    Object.keys(attrs || {}).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k.slice(0, 2) === "on") node.addEventListener(k.slice(2), v);
      else if (k === "html") node.innerHTML = v;
      else if (k === "value" || k === "checked" || k === "disabled" || k === "hidden") node[k] = v;
      else if (k === "class") node.className += " " + v;
      else node.setAttribute(k, v === true ? "" : v);
    });
    for (var i = 2; i < arguments.length; i++) {
      [].concat(arguments[i]).forEach(function (c) { if (c !== null && c !== undefined && c !== false) node.append(c); });
    }
    return node;
  };
  var h = B.h;
  B.icon = function (name) { return h("i", { class: /^fa-(solid|regular|brands) /.test(name) ? name : "fa-solid " + name, "aria-hidden": "true" }); };
  B.tool = function (name, title, run, more) {
    return h("button.icon-btn", Object.assign({ type: "button", title: title, "aria-label": title, onclick: function (e) { e.stopPropagation(); run(e); } }, more), B.icon(name));
  };
  B.copy = function (v) { return v === undefined ? undefined : JSON.parse(JSON.stringify(v)); };
  B.same = function (a, b) { return JSON.stringify(a) === JSON.stringify(b); };
  B.plain = function (v) { return String(v || "").replace(/<[^>]+>/g, "").replace(/\s+/g, " ").trim(); };

  B.api = function (path, body, raw, again) {
    var options = { credentials: "same-origin", headers: { "X-CSRFToken": csrf, Accept: "application/json" } };
    if (body) { options.method = "POST"; options.body = raw ? body : JSON.stringify(body); if (!raw) options.headers["Content-Type"] = "application/json"; }
    return fetch(boot.admin + path, options).then(function (r) {
      if (r.redirected && /login/.test(r.url)) throw Object.assign(new Error("You have been signed out. Sign in again in another tab, then carry on here. Your changes are kept."), { signedOut: true });
      return r.json().catch(function () { return {}; }).then(function (data) {
        // Refused before reaching the editor: the page's form token is out of date.
        if (r.status === 400 && !data.error && body && !again) {
          return B.api("/builder/token").then(function (fresh) {
            csrf = fresh.token;
            if (raw) body.set("csrf_token", csrf);
            return B.api(path, body, raw, true);
          });
        }
        if (!r.ok || data.ok === false) { var e = new Error(data.error || "The server could not do that (" + r.status + ")."); e.status = r.status; e.refused = !!data.error; e.data = data; throw e; }
        return data;
      });
    });
  };
  B.toast = function (message, bad) {
    var t = h("div.toast", { class: bad ? "is-bad" : "" }, message);
    document.getElementById("toasts").append(t);
    setTimeout(function () { t.remove(); }, bad ? 7000 : 3200);
  };

  /* --- Dialogs --------------------------------------------------------------- */

  B.modal = function (title, body, options) {
    options = options || {};
    var before = document.activeElement;
    var veil = h("div.veil", { onmousedown: function (e) { if (e.target === veil && !options.stay) close(); } });
    var box = h("div.modal", { role: "dialog", "aria-modal": "true", "aria-label": title, class: options.size ? "modal--" + options.size : "" },
      h("div.modal-head", null, h("h2", null, title), options.head || null, B.tool("fa-xmark", "Close", function () { close(); })),
      options.bare ? body : h("div.modal-body", null, body), options.foot ? h("div.modal-foot", null, options.foot) : null);
    function key(e) {
      if (e.key === "Escape" && document.getElementById("layer").lastElementChild === veil) { e.stopPropagation(); close(); }
      if (e.key === "Tab") {
        var all = box.querySelectorAll("button:not(:disabled), input, select, textarea, a[href]"), first = all[0], last = all[all.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    }
    function close() { document.removeEventListener("keydown", key, true); veil.remove(); if (options.closed) options.closed(); if (before && before.isConnected) before.focus(); }
    document.addEventListener("keydown", key, true);
    veil.append(box);
    document.getElementById("layer").append(veil);
    var first = box.querySelector("[autofocus], .modal-body input, .modal-body textarea");
    (first || box.querySelector("button")).focus();
    return close;
  };
  B.confirm = function (title, message, yes, run, bad) {
    var close = B.modal(title, h("p", { style: "margin:0;color:var(--t2)" }, message), { foot: [
      h("button.btn.quiet", { onclick: function () { close(); } }, "Cancel"),
      h("button.btn.solid", { onclick: function () { close(); run(); } }, yes)] });
  };
  B.ask = function (title, fields, yes, run) {
    var values = {}, error = h("p.f-help", { style: "color:var(--bad)" });
    var body = h("div", null, fields.map(function (f) {
      values[f.key] = f.value === undefined ? (f.kind === "bool" ? false : "") : f.value;
      return B.control(f, function () { return values[f.key]; }, function (v) { values[f.key] = v; if (f.changed) f.changed(v, values, body); }, {});
    }), error);
    function go() {
      Promise.resolve(run(values)).then(function () { close(); }, function (e) { error.textContent = e.message; });
    }
    body.addEventListener("keydown", function (e) { if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); go(); } });
    var close = B.modal(title, body, { foot: [h("button.btn.quiet", { onclick: function () { close(); } }, "Cancel"), h("button.btn.solid", { onclick: go }, yes)] });
  };

  /* --- Addresses ----------------------------------------------------------------- */

  function addresses() {
    var list = document.getElementById("addresses");
    if (list) list.remove();
    list = h("datalist", { id: "addresses" });
    boot.pages.forEach(function (p) {
      if (p.group === "Messages") return;
      if (p.records) p.records.forEach(function (r) { list.append(h("option", { value: r.url }, r.name)); });
      else list.append(h("option", { value: p.url }, p.name));
    });
    document.body.append(list);
  }
  B.addresses = addresses;
  addresses();
  B.askLink = function (run) {
    B.ask("Link", [{ key: "url", label: "Where should it go?", kind: "url", help: "Leave blank to remove the link." }], "Apply", function (v) { run(v.url.trim()); });
  };

  /* --- Media ------------------------------------------------------------------------ */

  var video = /\.(mp4|webm|mov|m4v)(\?|$)/i;
  function artUrl(value) { var p = value.split(":"); return "/art/" + p[1] + "/" + (p[2] || "1") + ".svg"; }
  B.thumb = function (value, kind) {
    if (!value) return h("span", null, "None");
    if (value.slice(0, 4) === "art:") return h("img", { src: artUrl(value), alt: "" });
    if (video.test(value) || kind === "video") return h("video", { src: value, muted: true, preload: "metadata" });
    return h("img", { src: value, alt: "", loading: "lazy", onerror: function () { this.replaceWith(B.icon("fa-file")); } });
  };

  B.upload = function (file) {
    var form = new FormData();
    form.append("file", file);
    form.append("csrf_token", csrf);
    return B.api("/media/upload", form, true);
  };

  B.media = function (pick, many) {
    var body = h("div"), tab = "library", seed = Math.floor(Math.random() * 90) + 1;
    var chooser = h("input", { type: "file", hidden: true, multiple: many, accept: "image/*,video/*,.svg", onchange: function () { send(chooser.files); } });
    var tabs = h("div.seg", null, [["library", "Library"], ["drawings", "Drawings"], ["address", "Web address"]].map(function (t) {
      return h("button", { type: "button", "data-t": t[0], onclick: function () { tab = t[0]; draw(); } }, t[1]);
    }));
    var close = B.modal("Choose an image or video", body, { size: "wide", head: tabs });
    function done(url, item) { pick(url, item); if (!many) close(); else B.toast("Added"); }
    function send(files) {
      var queue = Array.prototype.slice.call(files);
      (function next() {
        var file = queue.shift();
        if (!file) return;
        B.toast("Uploading " + file.name + "…");
        B.upload(file).then(function (r) { done(r.url, r); next(); }, function (e) { B.toast(e.message, true); next(); });
      })();
    }
    function draw() {
      tabs.querySelectorAll("button").forEach(function (b) { b.classList.toggle("is-on", b.dataset.t === tab); });
      body.replaceChildren(chooser);
      if (tab === "address") {
        var input = h("input", { type: "text", placeholder: "https://…" });
        body.append(h("p.note", null, "Use an image or video that is already online."), h("div.f-inline", null, input,
          h("button.btn.solid", { onclick: function () { if (input.value.trim()) done(input.value.trim()); } }, "Use it")));
        input.focus();
      } else if (tab === "drawings") {
        body.append(h("div.f-inline", { style: "margin-bottom:14px" }, h("p.note", { style: "margin:0;flex:1" }, "Line drawings in the site's own style. They follow your colours and dark mode."),
          h("button.btn.quiet", { onclick: function () { seed += 7; draw(); } }, B.icon("fa-shuffle"), "Show others")));
        var grid = h("div.media-grid");
        boot.art.forEach(function (style) {
          [0, 1].forEach(function (n) {
            var value = "art:" + style + ":" + (seed + n);
            grid.append(h("button.media-item", { type: "button", onclick: function () { done(value); } }, h("div", null, B.thumb(value)), h("span", null, style.charAt(0).toUpperCase() + style.slice(1))));
          });
        });
        body.append(grid);
      } else {
        var results = h("div.media-grid"), timer;
        var search = h("input", { type: "search", placeholder: "Search your files", oninput: function () { clearTimeout(timer); timer = setTimeout(load, 250); } });
        var drop = h("div.drop", { ondragover: function (e) { e.preventDefault(); drop.classList.add("is-over"); }, ondragleave: function () { drop.classList.remove("is-over"); },
          ondrop: function (e) { e.preventDefault(); drop.classList.remove("is-over"); send(e.dataTransfer.files); } },
          "Drop files here, or ", h("button", { type: "button", style: "text-decoration:underline", onclick: function () { chooser.click(); } }, "choose from your computer"));
        body.append(drop, h("div", { style: "margin-bottom:14px" }, search), results);
        load();
      }
      function load() {
        B.api("/media/picker?q=" + encodeURIComponent(search.value)).then(function (items) {
          items = items.filter(function (i) { return i.kind === "image" || i.kind === "video" || /\.(svg|png|jpe?g|webp|gif|avif|mp4|webm)$/i.test(i.filename); });
          results.replaceChildren.apply(results, items.map(function (i) {
            return h("button.media-item", { type: "button", title: i.filename, onclick: function () { done(i.url, i); } }, h("div", null, B.thumb(i.url, i.kind)), h("span", null, i.filename));
          }));
          if (!items.length) results.append(h("p.note", null, "Nothing here yet."));
        }, function (e) { B.toast(e.message, true); });
      }
    }
    draw();
  };

  /* --- Icons ------------------------------------------------------------------------- */

  var ICONS = ("arrow-right arrow-up arrow-down arrow-left bolt star heart check xmark plus minus circle square cube cubes layer-group server database network-wired microchip memory " +
    "hard-drive code terminal bug gears gear wrench screwdriver-wrench robot brain flask atom dna microscope vial chart-line chart-simple chart-pie chart-area gauge-high shield " +
    "shield-halved lock unlock key fingerprint eye eye-slash globe earth-asia map map-pin location-dot compass route truck plane ship train car bicycle house building city industry " +
    "store warehouse landmark school hospital user users user-group user-tie user-shield people-group handshake hand-pointer thumbs-up envelope inbox paper-plane phone mobile laptop " +
    "desktop display tablet print camera image images film video music microphone headphones volume-high podcast newspaper book book-open bookmark pen pen-nib pencil paintbrush palette " +
    "swatchbook ruler compass-drafting scissors file file-lines folder folder-open clipboard calendar calendar-days clock hourglass stopwatch bell flag tag tags gift trophy medal award " +
    "crown gem coins money-bill wallet credit-card cart-shopping bag-shopping basket-shopping receipt percent scale-balanced gavel briefcase id-badge id-card graduation-cap lightbulb " +
    "fire droplet leaf seedling tree sun moon cloud cloud-arrow-up cloud-arrow-down snowflake wind water mountain bolt-lightning rocket satellite satellite-dish tower-broadcast wifi " +
    "signal plug battery-full magnet infinity diagram-project sitemap share-nodes link circle-nodes puzzle-piece gamepad dice chess football mug-saucer utensils pizza-slice stethoscope " +
    "heart-pulse pills syringe notes-medical magnifying-glass filter sliders list list-check table table-columns bars ellipsis quote-left quote-right comment comments message circle-question " +
    "circle-info circle-check circle-exclamation triangle-exclamation ban recycle rotate arrows-rotate download upload up-right-from-square expand compress hashtag at asterisk language font").split(" ");
  var BRANDS = "github gitlab linkedin x-twitter facebook instagram youtube discord telegram whatsapp slack tiktok reddit medium google apple android windows linux ubuntu docker python js react node aws cloudflare stripe paypal bitcoin figma wordpress".split(" ");
  B.icons = function (pick) {
    var grid = h("div.icons"), search = h("input", { type: "search", placeholder: "Search icons", oninput: draw });
    var close = B.modal("Choose an icon", h("div", null, h("div", { style: "margin-bottom:14px" }, search), grid,
      h("p.f-help", null, "Any free icon from fontawesome.com also works: type its full class into the box beside the icon.")), { size: "wide" });
    function draw() {
      var q = search.value.toLowerCase().trim();
      grid.replaceChildren.apply(grid, ICONS.map(function (n) { return "fa-solid fa-" + n; }).concat(BRANDS.map(function (n) { return "fa-brands fa-" + n; }))
        .filter(function (n) { return n.indexOf(q) > -1; })
        .map(function (n) { return h("button", { type: "button", title: n.split("fa-").pop(), onclick: function () { pick(n); close(); } }, B.icon(n)); }));
    }
    draw(); search.focus();
  };

  /* --- Fonts --------------------------------------------------------------------------- */

  B.fontMenu = function (value, set, allowNone) {
    var custom = (B.themeValue ? B.themeValue("custom_fonts") : []) || [];
    var fonts = []; boot.theme.forEach(function (g) { if (g.fonts) fonts = g.fonts; });
    var names = custom.map(function (f) { return f.name; }).concat(fonts);
    if (value && names.indexOf(value) < 0) names.unshift(value);
    var menu = h("select", { onchange: function () {
      if (menu.value !== "…") { set(menu.value || null); return; }
      menu.value = value || "";
      B.ask("Another Google font", [{ key: "name", label: "Exact name, as on fonts.google.com", kind: "text" }], "Use it", function (v) { if (v.name.trim()) set(v.name.trim()); });
    } });
    if (allowNone) menu.append(h("option", { value: "" }, "Site font"));
    names.forEach(function (n) { menu.append(h("option", { value: n }, n)); });
    menu.append(h("option", { value: "…" }, "Another Google font…"));
    menu.value = value || "";
    return menu;
  };

  /* --- Controls --------------------------------------------------------------------------- */

  function shown(when, read) {
    return !when || Object.keys(when).every(function (k) { return when[k] === "*" ? !!read(k) : Array.isArray(when[k]) ? when[k].indexOf(read(k)) > -1 : read(k) === when[k]; });
  }
  B.shown = shown;

  B.defaultItem = function (field) {
    var out = {};
    (field.fields || []).forEach(function (f) { out[f.key] = B.copy(f.default); });
    return out;
  };

  function itemName(field, value, index) {
    var name = "";
    (field.fields || []).some(function (f) {
      var v = value[f.key];
      name = f.kind === "link" ? (v || {}).label : /text|markdown/.test(f.kind) ? v : "";
      name = B.plain(name).replace(/^#+\s*/, "");
      return name;
    });
    return name || (field.item || "Item") + " " + (index + 1);
  }

  /* set(value, more): `more` is true while someone is still typing or dragging,
     so the whole gesture becomes one step of undo. */
  B.control = function (field, get, set, ctx) {
    ctx = ctx || {};
    var id = "c" + Math.random().toString(36).slice(2), value = get(), body, head = true, kind = field.kind;
    var label = h("label", { for: id }, field.label);

    if (kind === "textarea" || kind === "markdown" || kind === "code" || kind === "lines") {
      body = h("textarea", { id: id, value: value === null || value === undefined ? "" : value, spellcheck: kind === "code" ? "false" : null,
        class: kind === "markdown" ? "tall" : kind === "code" ? "code" : "", oninput: function () { set(body.value, true); }, onchange: function () { set(body.value); } });
      if (kind !== "markdown" && kind !== "code") setTimeout(function () { if (body.isConnected) body.style.height = Math.min(320, Math.max(66, body.scrollHeight + 2)) + "px"; });
      if (kind === "markdown") {
        var area = body, wrap = function (a, b, line) {
          var s = area.selectionStart, e = area.selectionEnd, t = area.value, mid = t.slice(s, e) || "text";
          if (line) { s = t.lastIndexOf("\n", s - 1) + 1; mid = t.slice(s, e).split("\n").map(function (l) { return a + l; }).join("\n"); a = ""; }
          area.setRangeText(a + mid + (b || ""), s, e, "select"); area.focus(); set(area.value);
        };
        body = h("div", null, h("div.md-tools", null,
          B.tool("fa-heading", "Heading", function () { wrap("## ", "", true); }), B.tool("fa-bold", "Bold", function () { wrap("**", "**"); }), B.tool("fa-italic", "Italic", function () { wrap("*", "*"); }),
          B.tool("fa-list-ul", "List", function () { wrap("- ", "", true); }), B.tool("fa-list-ol", "Numbered list", function () { wrap("1. ", "", true); }), B.tool("fa-quote-left", "Quote", function () { wrap("> ", "", true); }),
          B.tool("fa-link", "Link", function () { B.askLink(function (u) { if (u) wrap("[", "](" + u + ")"); }); }),
          B.tool("fa-image", "Image", function () { B.media(function (u) { wrap("![", "](" + (u.slice(0, 4) === "art:" ? artUrl(u) : u) + ")"); }); }),
          B.tool("fa-table", "Table", function () { wrap("\n| One | Two |\n| --- | --- |\n| ", " | text |\n"); })), area);
      }
    } else if (kind === "bool") {
      var sw = h("button.switch", { type: "button", role: "switch", id: id, "aria-checked": String(!!value), onclick: function () {
        var on = sw.getAttribute("aria-checked") !== "true"; sw.setAttribute("aria-checked", String(on)); set(on); if (ctx.refresh) ctx.refresh(); } });
      return h("div.f", null, h("div.f-inline", null, h("label.f-label", { for: id }, field.label), sw), field.help ? h("div.f-help", null, field.help) : null);
    } else if (kind === "select") {
      body = h("select", { id: id, onchange: function () { set(body.value); if (ctx.refresh) ctx.refresh(); } }, (field.options || []).map(function (o) { return h("option", { value: o[0] }, o[1]); }));
      body.value = value === null || value === undefined ? "" : value;
      if (body.selectedIndex < 0 && field.options && field.options.length) body.selectedIndex = 0;
    } else if (kind === "range") {
      var auto = value === null || value === undefined || value === "";
      var slide = h("input", { type: "range", id: id, min: field.min, max: field.max, step: field.step, value: auto ? (field.auto === undefined ? field.min : field.auto) : value });
      var num = h("input.num", { type: "text", inputmode: "decimal", value: auto ? "" : value, placeholder: "auto", "aria-label": field.label });
      slide.oninput = function () { num.value = +slide.value; set(+slide.value, true); }; slide.onchange = function () { set(+slide.value); };
      num.onchange = function () { var v = parseFloat(num.value); if (isNaN(v)) { set(null); return; } v = Math.min(field.max, Math.max(field.min, v)); num.value = v; slide.value = v; set(v); };
      body = h("div.range", null, slide, num, h("span.unit", null, field.unit || ""));
    } else if (kind === "color") {
      var hex = h("input", { type: "text", id: id, value: value || "", placeholder: "Automatic" }), chip = h("span"), native = h("input", { type: "color", "aria-label": field.label + ", colour picker" });
      var paint = function (v) { chip.style.background = B.cssColor ? B.cssColor(v) : v; if (/^#[0-9a-f]{6}/i.test(v || "")) native.value = v.slice(0, 7); };
      native.oninput = function () { hex.value = native.value; paint(native.value); set(native.value, true); }; native.onchange = function () { set(native.value); };
      hex.onchange = function () { var v = hex.value.trim(); if (/^[0-9a-f]{3}([0-9a-f]{3})?$/i.test(v)) v = hex.value = "#" + v; paint(v); set(v); };
      paint(value);
      body = h("div", null, h("div.swatch-row", null, h("span.swatch", null, chip, native), hex),
        ctx.palette === false ? null : h("div.chips", null, [["var(--text)", "Text"], ["var(--text-muted)", "Secondary text"], ["var(--accent)", "Accent"], ["var(--bg)", "Background"], ["var(--bg-sunken)", "Tinted"], ["var(--bg-inverse)", "Dark"]].map(function (c) {
          var b = h("button.chip-color", { type: "button", title: c[1] + " (follows your design)", "aria-label": c[1], onclick: function () { hex.value = c[0]; paint(c[0]); set(c[0]); } });
          b.style.background = B.cssColor ? B.cssColor(c[0]) : ""; return b; })));
    } else if (kind === "image") {
      var view = h("div.img-view", null, B.thumb(value)), put = function (v) { value = v; view.replaceChildren(B.thumb(v)); set(v); };
      body = h("div.img", null, view, h("div.img-tools", null, h("button.btn.quiet.small", { type: "button", id: id, onclick: function () { B.media(put); } }, "Choose"),
        h("button.btn.quiet.small", { type: "button", onclick: function () { put(""); } }, "Remove")));
    } else if (kind === "icon") {
      var glyph = h("button.btn.quiet", { type: "button", title: "Choose an icon", style: "width:40px;height:34px;padding:0", onclick: function () { B.icons(function (n) { name.value = n; draw(); set(n); }); } });
      var name = h("input", { type: "text", id: id, value: value || "", placeholder: "No icon", onchange: function () { draw(); set(name.value.trim()); } });
      var draw = function () { glyph.replaceChildren(B.icon(name.value.trim() || "fa-plus")); }; draw();
      body = h("div.f-inline", null, glyph, name);
    } else if (kind === "link") {
      value = Object.assign({ label: "", url: "", new: false }, value);
      var change = function (k) { return function (v, more) { value = Object.assign({}, value); value[k] = v; set(value, more); }; };
      var looks = field.key === "link" && !ctx.button ? null : [["", "Default"], ["solid", "Solid"], ["quiet", "Outline"], ["text", "Text"]];
      return h("div.f", null, h("div.f-head", null, h("span.f-label", null, field.label)), h("div.item", null, h("div.item-body", { style: "padding-top:11px" },
        B.control({ kind: "text", label: "Text", key: "label" }, function () { return value.label; }, change("label"), {}),
        B.control({ kind: "url", label: "Goes to", key: "url" }, function () { return value.url; }, change("url"), {}),
        looks ? B.control({ kind: "select", label: "Look", key: "look", options: looks }, function () { return value.look || ""; }, change("look"), {}) : null,
        B.control({ kind: "bool", label: "Open in a new tab", key: "new" }, function () { return value.new; }, change("new"), {}))));
    } else if (kind === "list") {
      return list(field, get, set, ctx);
    } else if (kind === "gallery") {
      var urls = String(value || "").split("\n").map(function (s) { return s.trim(); }).filter(Boolean);
      return list({ label: field.label, item: "Image", fields: [{ key: "url", label: "Image", kind: "image", default: "" }] },
        function () { return urls.map(function (u) { return { url: u }; }); },
        function (rows, more) { set(rows.map(function (r) { return r.url; }).filter(Boolean).join("\n"), more); }, ctx);
    } else if (kind === "diagram") {
      body = h("div", null, h("button.btn.quiet.wide", { type: "button", id: id, onclick: function () { B.diagram(ctx.diagram(), function (data) { set(data); if (ctx.refresh) ctx.refresh(); }); } }, B.icon("fa-pen-ruler"), "Edit the diagram"),
        value ? h("button.btn.quiet.wide.small", { type: "button", style: "margin-top:7px", onclick: function () { set(null); if (ctx.refresh) ctx.refresh(); } }, "Draw it from my companies again") : null);
    } else if (kind === "font") {
      body = B.fontMenu(value, function (v) { set(v); if (ctx.refresh) ctx.refresh(); }); body.id = id;
    } else if (kind === "fontfiles") {
      body = fontFiles(value || [], function (v) { set(v); if (ctx.refresh) ctx.refresh(); });
    } else {
      body = h("input", { type: "text", id: id, value: value === null || value === undefined ? "" : value, list: kind === "url" ? "addresses" : null,
        placeholder: kind === "url" ? "/page, https://… or #section" : field.placeholder || null, oninput: function () { set(body.value, true); }, onchange: function () { set(body.value); } });
    }
    var reset = ctx.reset && ctx.reset();
    return h("div.f", null, head ? h("div.f-head", null, label, reset ? B.tool("fa-rotate-left", "Back to the original", function () { ctx.clear(); if (ctx.refresh) ctx.refresh(); }) : null) : null, body,
      field.help ? h("div.f-help", null, field.help) : null, ctx.after || null);
  };

  function fontFiles(fonts, set) {
    var file = h("input", { type: "file", hidden: true, accept: ".woff2,.woff,.ttf,.otf", onchange: function () {
      var f = file.files[0];
      if (!f) return;
      var guess = f.name.replace(/\.[^.]+$/, "").replace(/[-_](regular|bold|italic|medium|light|variable.*|semibold)$/i, "").replace(/[-_]+/g, " ");
      B.upload(f).then(function (r) {
        B.ask("Add this font", [{ key: "name", label: "Name in the font menus", kind: "text", value: guess },
          { key: "weight", label: "Weight", kind: "select", value: "100 900", options: [["100 900", "All weights (variable font)"], ["300", "Light"], ["400", "Regular"], ["500", "Medium"], ["600", "Semibold"], ["700", "Bold"], ["900", "Black"]] },
          { key: "style", label: "Style", kind: "select", value: "normal", options: [["normal", "Upright"], ["italic", "Italic"]] }], "Add font", function (v) {
          if (!v.name.trim()) throw new Error("Give the font a name.");
          set(fonts.concat([{ name: v.name.trim(), url: r.url, weight: v.weight, style: v.style, format: f.name.split(".").pop().toLowerCase() }]));
        });
      }, function (e) { B.toast(e.message, true); });
    } });
    return h("div", null, h("div.items", null, fonts.map(function (f, i) {
      return h("div.item", null, h("div.item-head", null, h("span", { style: "flex:1" }, f.name + " · " + (f.weight === "100 900" ? "all weights" : f.weight) + (f.style === "italic" ? " italic" : "")),
        B.tool("fa-trash", "Remove", function () { set(fonts.filter(function (_, n) { return n !== i; })); })));
    })), h("button.btn.quiet.wide.small", { type: "button", style: "margin-top:7px", onclick: function () { file.click(); } }, B.icon("fa-arrow-up-from-bracket"), "Upload a font"), file);
  }

  /* --- Repeating lists ---------------------------------------------------------------------- */

  function list(field, get, set, ctx) {
    var open = ctx.open || {}, box = h("div.items"), state = B.copy(get() || []), dragged = null;
    function commit(more) {
      var sent = B.copy(state);
      set(sent, more);
      // Renaming a question also changes the ones that wait for it (builder.js).
      state.forEach(function (item, i) { if (item && sent[i] && sent[i].if_question !== item.if_question) item.if_question = sent[i].if_question; });
    }
    function draw() {
      box.replaceChildren.apply(box, state.map(function (item, i) {
        item = item && typeof item === "object" ? item : (state[i] = {});
        var title = h("span", null, itemName(field, item, i));
        var toggle = h("button", { type: "button", "aria-expanded": String(!!open[i]), onclick: function () { var was = open[i]; open = {}; open[i] = !was; draw(); } }, title);
        var card = h("div.item", { draggable: false, ondragover: function (e) { if (dragged === null) return; e.preventDefault(); e.stopPropagation(); mark(e); }, ondragleave: function () { card.classList.remove("drop-before", "drop-after"); },
          ondrop: function (e) { if (dragged === null) return; e.preventDefault(); e.stopPropagation(); var to = i + (mark(e) ? 1 : 0), moved = state.splice(dragged, 1)[0]; state.splice(to > dragged ? to - 1 : to, 0, moved); open = {}; dragged = null; commit(); draw(); },
          ondragend: function () { card.draggable = false; dragged = null; } });
        function mark(e) { var r = card.getBoundingClientRect(), after = e.clientY > r.top + r.height / 2; card.classList.toggle("drop-after", after); card.classList.toggle("drop-before", !after); return after; }
        function move(by) { var to = i + by; if (to < 0 || to >= state.length) return; state.splice(to, 0, state.splice(i, 1)[0]); open = {}; commit(); draw(); }
        card.append(h("div.item-head", null, h("i.fa-solid.fa-grip-vertical.grip", { onmousedown: function () { card.draggable = true; }, onmouseup: function () { card.draggable = false; } }), toggle, h("div.item-tools", null,
          B.tool("fa-arrow-up", "Move up", function () { move(-1); }, { disabled: i === 0 }), B.tool("fa-arrow-down", "Move down", function () { move(1); }, { disabled: i === state.length - 1 }),
          B.tool("fa-clone", "Duplicate", function () { state.splice(i + 1, 0, B.copy(item)); commit(); draw(); }), B.tool("fa-trash", "Delete", function () { state.splice(i, 1); open = {}; commit(); draw(); }))));
        card.addEventListener("dragstart", function (e) { dragged = i; e.stopPropagation(); e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", ""); });
        if (open[i]) {
          var inner = h("div.item-body");
          var fill = function () {
            inner.replaceChildren.apply(inner, field.fields.filter(function (f) { return shown(f.when, function (k) { return item[k]; }); }).map(function (f) {
              return B.control(f, function () { return item[f.key] === undefined ? B.copy(f.default) : item[f.key]; }, function (v, more) { item[f.key] = v; title.textContent = itemName(field, item, i); commit(more); }, { refresh: fill, button: field.item === "Button" });
            }));
          };
          fill();
          card.append(inner);
        }
        return card;
      }));
      if (!state.length) box.append(h("p.f-help", { style: "margin:0" }, "Nothing here yet."));
    }
    draw();
    return h("div.f", null, h("div.f-head", null, h("span.f-label", null, field.label), ctx.reset && ctx.reset() ? B.tool("fa-rotate-left", "Back to the original", function () { ctx.clear(); if (ctx.refresh) ctx.refresh(); }) : null), box,
      h("button.btn.quiet.wide.small", { type: "button", style: "margin-top:7px", onclick: function () { state.push(B.defaultItem(field)); open = {}; open[state.length - 1] = true; commit(); draw(); } }, B.icon("fa-plus"), "Add " + (field.item || "item").toLowerCase()),
      field.help ? h("div.f-help", null, field.help) : null);
  }
})();
