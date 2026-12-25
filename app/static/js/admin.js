/* Vex CMS — admin behaviour: theme, command palette, autosave */

(function () {
  "use strict";

  /* --- Theme ------------------------------------------------------------- */
  function currentTheme() {
    var explicit = document.documentElement.getAttribute("data-theme");
    if (explicit) return explicit;
    return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  document.querySelectorAll("[data-theme-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var next = currentTheme() === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      try { localStorage.setItem("vex-theme", next); } catch (e) {}
    });
  });

  /* --- Mobile sidebar drawer ----------------------------------------------- */
  var side = document.querySelector(".side");
  var sideToggle = document.querySelector("[data-side-toggle]");
  var sideBackdrop = document.querySelector("[data-side-backdrop]");
  if (side && sideToggle && sideBackdrop) {
    function closeSide() {
      side.classList.remove("is-open");
      sideBackdrop.classList.remove("is-open");
      sideToggle.setAttribute("aria-expanded", "false");
    }
    function openSide() {
      side.classList.add("is-open");
      sideBackdrop.classList.add("is-open");
      sideToggle.setAttribute("aria-expanded", "true");
    }
    sideToggle.addEventListener("click", function () {
      side.classList.contains("is-open") ? closeSide() : openSide();
    });
    sideBackdrop.addEventListener("click", closeSide);
    side.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", closeSide);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeSide();
    });
  }

  /* --- Command palette ---------------------------------------------------- */
  var backdrop = document.querySelector("[data-palette]");
  var input = document.querySelector("[data-palette-input]");
  var list = document.querySelector("[data-palette-list]");
  var cursor = 0;
  var items = [];
  var fetchTimer;

  function openPalette() {
    if (!backdrop) return;
    backdrop.classList.add("is-open");
    input.value = "";
    input.focus();
    load("");
  }

  function closePalette() {
    if (backdrop) backdrop.classList.remove("is-open");
  }

  function render() {
    if (!items.length) {
      list.innerHTML = '<div class="palette-empty">Nothing matches that.</div>';
      return;
    }
    list.innerHTML = items.map(function (item, i) {
      return '<a class="palette-item' + (i === cursor ? " is-cursor" : "") + '" href="' + item.url + '">' +
              '<span>' + item.label + '</span><span class="hint">' + item.hint + '</span></a>';
    }).join("");
  }

  function load(term) {
    fetch("/admin/api/palette?q=" + encodeURIComponent(term))
      .then(function (r) { return r.json(); })
      .then(function (data) { items = data; cursor = 0; render(); })
      .catch(function () { items = []; render(); });
  }

  document.querySelectorAll("[data-palette-open]").forEach(function (btn) {
    btn.addEventListener("click", openPalette);
  });

  document.addEventListener("keydown", function (e) {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      backdrop && backdrop.classList.contains("is-open") ? closePalette() : openPalette();
      return;
    }
    if (!backdrop || !backdrop.classList.contains("is-open")) return;

    if (e.key === "Escape") { closePalette(); }
    else if (e.key === "ArrowDown") { e.preventDefault(); cursor = Math.min(cursor + 1, items.length - 1); render(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); cursor = Math.max(cursor - 1, 0); render(); }
    else if (e.key === "Enter" && items[cursor]) { e.preventDefault(); window.location.href = items[cursor].url; }
  });

  if (input) {
    input.addEventListener("input", function () {
      clearTimeout(fetchTimer);
      var term = input.value;
      fetchTimer = setTimeout(function () { load(term); }, 130);
    });
  }

  if (backdrop) {
    backdrop.addEventListener("click", function (e) {
      if (e.target === backdrop) closePalette();
    });
  }

  /* --- Markdown editor -----------------------------------------------------
     EasyMDE keeps the underlying textarea's value in sync automatically, so
     form submission needs no special handling. It does that sync via its own
     CodeMirror change handler rather than a native DOM event, though, so the
     autosave/draft-recovery logic below (which listens for `input` on the
     form) would otherwise never see markdown edits — we re-dispatch one. */
  // Set below once the media-library picker (further down this file) has
  // initialised, so the richtext editor's "media library" toolbar button can
  // reuse the same modal instead of duplicating upload/browse UI.
  var mediaPickerOpen = null;

  document.querySelectorAll("[data-markdown-editor]").forEach(function (textarea) {
    var mde = new EasyMDE({
      element: textarea,
      autoDownloadFontAwesome: false,
      spellChecker: false,
      status: ["lines", "words"],
      toolbar: [
        "bold", "italic", "heading", "|",
        "quote", "code", "unordered-list", "ordered-list", "|",
        "link", "image", "table", "horizontal-rule", "|",
        {
          name: "media-library",
          action: function (editorInstance) {
            if (mediaPickerOpen) mediaPickerOpen("multi", null, editorInstance);
          },
          className: "fa-solid fa-photo-film",
          title: "Insert from media library (supports multiple images)",
        },
        "|",
        "preview", "side-by-side", "fullscreen", "|",
        "guide",
      ],
    });
    mde.codemirror.on("change", function () {
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
    });
  });

  /* --- Slug helper -------------------------------------------------------- */
  var titleField = document.querySelector("[data-slug-source]");
  var slugField = document.querySelector("[data-slug-target]");
  if (titleField && slugField) {
    titleField.addEventListener("input", function () {
      if (slugField.dataset.touched === "true" || slugField.value.trim()) return;
      slugField.value = titleField.value.toLowerCase()
        .replace(/[^\w\s-]/g, "").trim().replace(/[\s_]+/g, "-").slice(0, 90);
    });
    slugField.addEventListener("input", function () { slugField.dataset.touched = "true"; });
  }

  /* --- Draft recovery -----------------------------------------------------
     Keeps an editor's work if the browser dies before they hit save. Cleared
     as soon as the form is submitted successfully. */
  var form = document.querySelector("[data-editor-form]");
  if (form) {
    var storageKey = "vex-draft:" + window.location.pathname;
    var status = document.querySelector("[data-save-status]");

    try {
      var cached = localStorage.getItem(storageKey);
      if (cached) {
        var parsed = JSON.parse(cached);
        var banner = document.querySelector("[data-recovery]");
        if (banner && parsed.savedAt) {
          banner.hidden = false;
          banner.querySelector("[data-recovery-time]").textContent =
            new Date(parsed.savedAt).toLocaleString();
          banner.querySelector("[data-recovery-apply]").addEventListener("click", function () {
            Object.keys(parsed.fields).forEach(function (name) {
              var el = form.elements[name];
              if (el && el.type !== "checkbox") el.value = parsed.fields[name];
            });
            banner.hidden = true;
          });
          banner.querySelector("[data-recovery-dismiss]").addEventListener("click", function () {
            localStorage.removeItem(storageKey);
            banner.hidden = true;
          });
        }
      }
    } catch (e) {}

    var saveTimer;
    form.addEventListener("input", function () {
      clearTimeout(saveTimer);
      if (status) status.textContent = "Unsaved changes";
      saveTimer = setTimeout(function () {
        var fields = {};
        Array.prototype.forEach.call(form.elements, function (el) {
          if (el.name && el.type !== "checkbox" && el.type !== "hidden") fields[el.name] = el.value;
        });
        try {
          localStorage.setItem(storageKey, JSON.stringify({ savedAt: Date.now(), fields: fields }));
          if (status) status.textContent = "Draft kept locally";
        } catch (e) {}
      }, 900);
    });

    form.addEventListener("submit", function () {
      try { localStorage.removeItem(storageKey); } catch (e) {}
    });
  }

  /* --- Uploads -------------------------------------------------------------
     Shared by inline image-field pickers and the media library dropzone.
     Both POST to /admin/media/upload, which returns JSON rather than a
     redirect so the caller can react without leaving the page. */
  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  function uploadFile(file, onDone) {
    var body = new FormData();
    body.append("file", file);
    fetch("/admin/media/upload", {
      method: "POST",
      headers: { "X-CSRFToken": csrfToken() },
      body: body,
    })
      .then(function (r) { return r.json().then(function (data) { return { ok: r.ok, data: data }; }); })
      .then(function (result) { onDone(result.ok && result.data.ok, result.data); })
      .catch(function () { onDone(false, { error: "Upload failed — check your connection." }); });
  }

  /* --- Inline image/media field upload -------------------------------------
     Every "image" field in the editor renders a URL input plus this widget,
     so a hero image can be dropped in directly instead of pasted as a link. */
  document.querySelectorAll("[data-image-field]").forEach(function (field) {
    var urlInput = field.querySelector("[data-image-url]");
    var trigger = field.querySelector("[data-image-upload-trigger]");
    var fileInput = field.querySelector("[data-image-upload-input]");
    var preview = field.querySelector("[data-image-preview]");
    var previewImg = preview ? preview.querySelector("img") : null;
    var status = field.querySelector("[data-image-status]");

    function showPreview(url, kind) {
      if (!preview || !previewImg) return;
      if (kind && kind !== "image") {
        preview.hidden = true;
        return;
      }
      previewImg.src = url;
      preview.hidden = !url;
    }

    if (urlInput) {
      urlInput.addEventListener("input", function () { showPreview(urlInput.value); });
    }
    if (trigger && fileInput) {
      trigger.addEventListener("click", function () { fileInput.click(); });
      fileInput.addEventListener("change", function () {
        var file = fileInput.files[0];
        if (!file) return;
        if (status) status.textContent = "Uploading " + file.name + "…";
        trigger.disabled = true;
        uploadFile(file, function (ok, data) {
          trigger.disabled = false;
          fileInput.value = "";
          if (!ok) {
            if (status) status.textContent = data.error || "Upload failed.";
            return;
          }
          if (urlInput) {
            urlInput.value = data.url;
            urlInput.dispatchEvent(new Event("input", { bubbles: true }));
          }
          showPreview(data.url, data.kind);
          if (status) status.textContent = "Uploaded " + data.filename + " (" + data.size_label + ").";
        });
      });
    }

    var dropTarget = field.querySelector(".image-field-preview") || field;
    ["dragover", "dragleave", "drop"].forEach(function (evt) {
      dropTarget.addEventListener(evt, function (e) { e.preventDefault(); });
    });
    dropTarget.addEventListener("dragover", function () { field.classList.add("is-drag"); });
    dropTarget.addEventListener("dragleave", function () { field.classList.remove("is-drag"); });
    dropTarget.addEventListener("drop", function (e) {
      field.classList.remove("is-drag");
      var file = e.dataTransfer.files[0];
      if (file && fileInput) {
        fileInput.files = e.dataTransfer.files;
        fileInput.dispatchEvent(new Event("change"));
      }
    });
  });

  /* --- Gallery field upload --------------------------------------------------
     A "gallery" field is a plain newline-delimited textarea of image URLs
     under the hood (matches every other list field on the site — facts,
     features, capabilities), so existing content stays editable by hand.
     This just adds an upload shortcut that appends a line per file. */
  document.querySelectorAll("[data-gallery-field]").forEach(function (field) {
    var textarea = field.querySelector("[data-gallery-textarea]");
    var trigger = field.querySelector("[data-gallery-upload-trigger]");
    var fileInput = field.querySelector("[data-gallery-upload-input]");
    var preview = field.querySelector("[data-gallery-preview]");
    var status = field.querySelector("[data-gallery-status]");

    function urls() {
      return textarea.value.split("\n").map(function (l) { return l.trim(); }).filter(Boolean);
    }

    function renderPreview() {
      if (!preview) return;
      preview.innerHTML = urls().map(function (url) {
        return '<span class="gallery-thumb"><img src="' + url + '" alt="" loading="lazy"></span>';
      }).join("");
    }

    function appendUrl(url) {
      var list = urls();
      list.push(url);
      textarea.value = list.join("\n");
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
      renderPreview();
    }

    function uploadQueue(files) {
      var remaining = Array.prototype.slice.call(files);
      if (!remaining.length) return;
      trigger.disabled = true;
      (function next() {
        if (!remaining.length) {
          trigger.disabled = false;
          if (status) status.textContent = "Done.";
          return;
        }
        var file = remaining.shift();
        if (status) status.textContent = "Uploading " + file.name + "…";
        uploadFile(file, function (ok, data) {
          if (ok) appendUrl(data.url);
          else if (status) status.textContent = data.error || "Upload failed.";
          next();
        });
      })();
    }

    renderPreview();
    textarea.addEventListener("input", renderPreview);

    if (trigger && fileInput) {
      trigger.addEventListener("click", function () { fileInput.click(); });
      fileInput.addEventListener("change", function () {
        uploadQueue(fileInput.files);
        fileInput.value = "";
      });
    }

    ["dragover", "dragleave", "drop"].forEach(function (evt) {
      field.addEventListener(evt, function (e) { e.preventDefault(); });
    });
    field.addEventListener("dragover", function () { field.classList.add("is-drag"); });
    field.addEventListener("dragleave", function () { field.classList.remove("is-drag"); });
    field.addEventListener("drop", function (e) {
      field.classList.remove("is-drag");
      if (e.dataTransfer.files.length) uploadQueue(e.dataTransfer.files);
    });
  });

  /* --- Media library dropzone ----------------------------------------------
     Progressive enhancement over a plain <input type=file multiple>: drag
     files onto the label, see them listed, then the native form submit
     uploads them all in one request. Works with JS disabled too. */
  var dropzone = document.querySelector("[data-dropzone]");
  if (dropzone) {
    var dzInput = dropzone.querySelector("input[type=file]");
    var dzList = dropzone.querySelector("[data-dropzone-list]");

    function listFiles(files) {
      if (!dzList) return;
      dzList.innerHTML = Array.prototype.map.call(files, function (f) {
        return '<span class="dropzone-chip">' + f.name + '</span>';
      }).join("");
    }

    if (dzInput) {
      dzInput.addEventListener("change", function () { listFiles(dzInput.files); });
    }
    ["dragover", "dragleave", "drop"].forEach(function (evt) {
      dropzone.addEventListener(evt, function (e) { e.preventDefault(); });
    });
    dropzone.addEventListener("dragover", function () { dropzone.classList.add("is-drag"); });
    dropzone.addEventListener("dragleave", function () { dropzone.classList.remove("is-drag"); });
    dropzone.addEventListener("drop", function (e) {
      dropzone.classList.remove("is-drag");
      if (e.dataTransfer.files.length && dzInput) {
        dzInput.files = e.dataTransfer.files;
        listFiles(dzInput.files);
      }
    });
  }

  /* --- Media library picker --------------------------------------------------
     The "Browse" button on any image or gallery field opens this shared
     modal instead of re-uploading — pick something already in the library.
     Single mode (image fields) selects and closes immediately; multi mode
     (gallery fields) lets you tick several, then adds them all at once. */
  var mediaPicker = document.querySelector("[data-media-picker]");
  if (mediaPicker) {
    var mpGrid = mediaPicker.querySelector("[data-media-picker-grid]");
    var mpSearch = mediaPicker.querySelector("[data-media-picker-search]");
    var mpFoot = mediaPicker.querySelector("[data-media-picker-foot]");
    var mpConfirm = mediaPicker.querySelector("[data-media-picker-confirm]");
    var mpHint = mediaPicker.querySelector("[data-media-picker-hint]");
    var mpMode = "single";
    var mpTargetField = null;
    var mpTargetMDE = null;
    var mpSelected = {};
    var mpSearchTimer;

    var KIND_ICON = { video: "circle-play", audio: "music", pdf: "file-pdf" };

    function mpRenderItem(asset) {
      var thumb = asset.kind === "image"
        ? '<img src="' + asset.url + '" alt="" loading="lazy">'
        : '<i class="fa-solid fa-' + (KIND_ICON[asset.kind] || "file") + '"></i>';
      return '<button type="button" class="media-picker-item' + (mpSelected[asset.id] ? " is-selected" : "") + '"' +
        ' data-media-picker-id="' + asset.id + '" data-media-picker-url="' + asset.url.replace(/"/g, "&quot;") + '">' +
        thumb + '<span class="media-picker-name">' + asset.filename + '</span>' +
        '<span class="media-picker-check"><i class="fa-solid fa-check"></i></span>' +
        '</button>';
    }

    function mpLoad(term) {
      mpGrid.innerHTML = '<p class="help">Loading…</p>';
      fetch("/admin/media/picker" + (term ? "?q=" + encodeURIComponent(term) : ""))
        .then(function (r) { return r.json(); })
        .then(function (assets) {
          mpGrid.innerHTML = assets.length
            ? assets.map(mpRenderItem).join("")
            : '<p class="help">No media found. Upload something first from the Media library.</p>';
        })
        .catch(function () { mpGrid.innerHTML = '<p class="help">Could not load the media library.</p>'; });
    }

    function mpUpdateFoot() {
      var count = Object.keys(mpSelected).length;
      mpFoot.hidden = mpMode !== "multi" || count === 0;
      mpConfirm.textContent = "Add " + count + " selected";
    }

    function mpOpen(mode, field, mdeInstance) {
      mpMode = mode;
      mpTargetField = field;
      mpTargetMDE = mdeInstance || null;
      mpSelected = {};
      mpHint.textContent = mode === "multi"
        ? "Click to select multiple, then add them."
        : "Click an item to use it.";
      mediaPicker.classList.add("is-open");
      mpSearch.value = "";
      mpUpdateFoot();
      mpLoad("");
      mpSearch.focus();
    }

    function mpClose() {
      mediaPicker.classList.remove("is-open");
      mpTargetField = null;
      mpTargetMDE = null;
    }

    function mpApplySingle(url) {
      if (!mpTargetField) return;
      var urlInput = mpTargetField.querySelector("[data-image-url]");
      var preview = mpTargetField.querySelector("[data-image-preview]");
      if (urlInput) {
        urlInput.value = url;
        urlInput.dispatchEvent(new Event("input", { bubbles: true }));
      }
      if (preview) {
        var img = preview.querySelector("img");
        if (img) img.src = url;
        preview.hidden = false;
      }
    }

    function mpApplyMulti(urls) {
      if (!urls.length) return;

      // Richtext body: insert a markdown image per selected asset at the
      // cursor, so a writer can drop several uploaded images straight into
      // an article without leaving the editor or hand-typing URLs.
      if (mpTargetMDE) {
        var cm = mpTargetMDE.codemirror;
        var doc = cm.getDoc();
        var cursor = doc.getCursor();
        var snippet = urls.map(function (u) { return "![](" + u + ")"; }).join("\n") + "\n";
        doc.replaceRange(snippet, cursor);
        cm.focus();
        return;
      }

      if (!mpTargetField) return;
      var textarea = mpTargetField.querySelector("[data-gallery-textarea]");
      if (!textarea) return;
      var existing = textarea.value.split("\n").map(function (l) { return l.trim(); }).filter(Boolean);
      textarea.value = existing.concat(urls).join("\n");
      textarea.dispatchEvent(new Event("input", { bubbles: true }));
    }

    mediaPickerOpen = mpOpen;

    document.querySelectorAll("[data-media-browse-trigger]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var mode = btn.getAttribute("data-media-browse-mode") || "single";
        var field = btn.closest("[data-image-field], [data-gallery-field]");
        mpOpen(mode, field);
      });
    });

    mpGrid.addEventListener("click", function (e) {
      var item = e.target.closest("[data-media-picker-id]");
      if (!item) return;
      var url = item.getAttribute("data-media-picker-url");
      var id = item.getAttribute("data-media-picker-id");
      if (mpMode === "single") {
        mpApplySingle(url);
        mpClose();
      } else {
        if (mpSelected[id]) {
          delete mpSelected[id];
          item.classList.remove("is-selected");
        } else {
          mpSelected[id] = url;
          item.classList.add("is-selected");
        }
        mpUpdateFoot();
      }
    });

    mpConfirm.addEventListener("click", function () {
      mpApplyMulti(Object.keys(mpSelected).map(function (id) { return mpSelected[id]; }));
      mpClose();
    });

    mpSearch.addEventListener("input", function () {
      clearTimeout(mpSearchTimer);
      var term = mpSearch.value;
      mpSearchTimer = setTimeout(function () { mpLoad(term); }, 200);
    });

    mediaPicker.addEventListener("click", function (e) {
      if (e.target === mediaPicker) mpClose();
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && mediaPicker.classList.contains("is-open")) mpClose();
    });
  }

  /* --- Copy full URL --------------------------------------------------------
     Stored asset URLs are root-relative (portable across dev/staging/prod).
     This resolves the full address against wherever you're actually looking
     at the page right now, so what you copy always matches the real host —
     never a stale one baked in at upload time. */
  document.querySelectorAll("[data-copy-url]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var full = new URL(btn.getAttribute("data-copy-url"), window.location.origin).href;
      var done = function () {
        var original = btn.innerHTML;
        btn.innerHTML = '<i class="fa-solid fa-check"></i> Copied';
        setTimeout(function () { btn.innerHTML = original; }, 1400);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(full).then(done).catch(function () { prompt("Copy this URL:", full); });
      } else {
        prompt("Copy this URL:", full);
      }
    });
  });

  /* --- Bulk selection ------------------------------------------------------ */
  var selectAll = document.querySelector("[data-select-all]");
  if (selectAll) {
    selectAll.addEventListener("change", function () {
      document.querySelectorAll("[data-row-select]").forEach(function (box) {
        box.checked = selectAll.checked;
      });
    });
  }
})();
