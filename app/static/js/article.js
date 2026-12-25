/* Article toolbar: listen-to-article (server-generated neural TTS) + share
   links.

   This used to run entirely on window.speechSynthesis. Two problems killed
   that: voice quality is whatever the visitor's OS happens to have
   installed (often flat and robotic), and Chrome has a long-standing bug
   where pause()/resume() silently stops working partway through a long
   utterance. A real MP3 generated server-side (see /media/tts/<kind>/<id>,
   app/public/tts.py) sidesteps both — this is just a normal <audio>
   element, so pause is exactly as reliable as pausing a podcast. */
(function () {
  var toolbars = document.querySelectorAll("[data-article-toolbar]");
  if (!toolbars.length) return;

  toolbars.forEach(function (toolbar) {
    initListen(toolbar);
  });

  document.querySelectorAll("[data-share-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var url = btn.getAttribute("data-share-url") || window.location.href;
      var icon = btn.querySelector("i");
      var original = icon ? icon.className : "";
      function confirmCopy() {
        if (!icon) return;
        icon.className = "fa-solid fa-check";
        setTimeout(function () { icon.className = original; }, 1600);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(confirmCopy).catch(function () {
          window.prompt("Copy this link:", url);
        });
      } else {
        window.prompt("Copy this link:", url);
      }
    });
  });

  if (navigator.share) {
    document.querySelectorAll("[data-share-native]").forEach(function (btn) {
      btn.hidden = false;
      btn.addEventListener("click", function () {
        var toolbar = btn.closest("[data-article-toolbar]");
        var title = (toolbar && toolbar.getAttribute("data-tts-title")) || document.title;
        navigator.share({ title: title, url: window.location.href }).catch(function () {});
      });
    });
  }

  function initListen(toolbar) {
    var btn = toolbar.querySelector("[data-tts-toggle]");
    var audioUrl = toolbar.getAttribute("data-tts-audio-url");
    if (!btn || !audioUrl) return;
    btn.disabled = false;

    // Wording comes from the page, where it can be edited.
    function say(key) { return toolbar.getAttribute("data-l-" + key) || ""; }

    var label = btn.querySelector("[data-tts-label]");
    var icon = btn.querySelector("i");
    var audio = null;
    var state = "idle"; // idle | loading | speaking | paused

    function setState(next) {
      state = next;
      toolbar.setAttribute("data-state", next);
      btn.disabled = state === "loading";
      if (state === "loading") {
        btn.setAttribute("aria-pressed", "false");
        if (icon) icon.className = "fa-solid fa-spinner fa-spin";
        if (label) label.textContent = say("loading");
      } else if (state === "speaking") {
        btn.setAttribute("aria-pressed", "true");
        if (icon) icon.className = "fa-solid fa-pause";
        if (label) label.textContent = say("pause");
      } else if (state === "paused") {
        btn.setAttribute("aria-pressed", "true");
        if (icon) icon.className = "fa-solid fa-play";
        if (label) label.textContent = say("resume");
      } else {
        btn.setAttribute("aria-pressed", "false");
        if (icon) icon.className = "fa-solid fa-headphones";
        if (label) label.textContent = say("idle");
      }
    }

    function ensureAudio() {
      if (audio) return audio;
      audio = new Audio(audioUrl);
      audio.preload = "none";
      audio.addEventListener("playing", function () { setState("speaking"); });
      audio.addEventListener("pause", function () {
        // "pause" also fires once playback reaches the end — only treat it
        // as a user-requested pause if it didn't.
        if (!audio.ended) setState("paused");
      });
      audio.addEventListener("ended", function () { setState("idle"); });
      audio.addEventListener("error", function () {
        setState("idle");
        if (label) label.textContent = say("error");
        setTimeout(function () {
          if (state === "idle" && label) label.textContent = say("idle");
        }, 3000);
      });
      return audio;
    }

    btn.addEventListener("click", function () {
      if (state === "idle") {
        setState("loading");
        ensureAudio().play().catch(function () { setState("idle"); });
      } else if (state === "speaking") {
        audio.pause();
      } else if (state === "paused") {
        audio.play();
      }
    });

    window.addEventListener("pagehide", function () { if (audio) audio.pause(); });
  }
})();
