/*
 * Image Flow studio
 * Plain JavaScript, no framework. Uses ImageFlow.build() from scene.js to draw
 * the stage, and builds the side panel from the template controls in the config.
 */
(function () {
  "use strict";

  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };

  var CONFIG = JSON.parse($("#if-config").textContent);
  var BODY = document.body;
  var MAX_IMAGES = Number(BODY.dataset.maxImages) || 40;
  var MAX_MB = Number(BODY.dataset.maxMb) || 25;
  var STORE_KEY = "imageflow:project:v1";
  
  var templates = {};
  CONFIG.templates.forEach(function (t) { templates[t.id] = t; });
  var samples = CONFIG.samples;
  var sampleById = {};
  samples.forEach(function (s) { sampleById[s.id] = s; });

  /* ------------------------------------------------------------------ state */

  var state = {
    title: "Untitled flow",
    template: CONFIG.default_template,
    options: {},
    frame: "1:1",
    loop: 16,
    loopTouched: false,
    bg: CONFIG.backgrounds[0].id,
    images: [],
    playing: true
  };

  var els = {
    stage: $("#stage"),
    title: $("#if-title"),
    thumbs: $("#thumbs"),
    file: $("#file"),
    count: $("#img-count"),
    source: $("#img-source"),
    controls: $("#controls"),
    frame: $("#seg-frame"),
    loop: $("#seg-loop"),
    swatches: $("#swatches"),
    play: $("#btn-play"),
    scrub: $("#scrub"),
    time: $("#time"),
    layout: $("#layout"),
    picker: $("#picker"),
    pickerList: $("#picker-list"),
    changeBtn: $("#btn-change-template"),
    currentStage: $("#current-stage"),
    dlgStart: $("#dlg-start"),
    dlgExport: $("#dlg-export"),
    hint: $("#stage-hint")
  };


  /* ---------------------------------------------------------------- helpers */

  function uid() { return "i" + Math.random().toString(36).slice(2, 9); }
  function clone(o) { return JSON.parse(JSON.stringify(o)); }
  function frameAspect(id) { var p = id.split(":"); return Number(p[0]) / Number(p[1]); }
  function fmtTime(ms) {
    var s = Math.max(0, Math.floor(ms / 1000));
    return Math.floor(s / 60) + ":" + (s % 60 < 10 ? "0" : "") + (s % 60);
  }
  function icon(name) {
    return '<svg class="if-icon" aria-hidden="true"><use href="#i-' + name + '"></use></svg>';
  }
  // Read a fetch response as JSON. If the server sent an HTML error page instead,
  // return a readable message rather than a confusing parse error.
  function readJson(response) {
    return response.text().then(function (text) {
      var data = null;
      try { data = JSON.parse(text); } catch (e) { /* not JSON */ }
      if (data === null) {
        var hint = response.status === 403
          ? "Your session expired. Refresh the page and try again."
          : "The server had a problem (error " + response.status + "). Check the terminal running Django for details.";
        data = { error: hint };
      }
      return { ok: response.ok, status: response.status, json: data };
    });
  }

  function csrf() {
    var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  }
  function raf(fn) {
    var pending = false;
    return function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(function () { pending = false; fn(); });
    };
  }
  function debounce(fn, ms) {
    var t;
    return function () { clearTimeout(t); t = setTimeout(fn, ms); };
  }
  function sampleItem(s) {
    return { id: uid(), src: s.url, name: s.title, kind: "sample", sampleId: s.id, status: "ready" };
  }
  function defaultSamples() {
    return samples.slice(0, 12).map(sampleItem);
  }

  function optionsFor(tid) {
    if (!state.options[tid]) state.options[tid] = clone(templates[tid].options);
    return state.options[tid];
  }

  /* ----------------------------------------------------------------- toast */

  var toastEl = null;
  var toastTimer = null;
  function toast(message, action) {
    if (toastEl) toastEl.remove();
    clearTimeout(toastTimer);
    toastEl = document.createElement("div");
    toastEl.className = "if-toast";
    toastEl.setAttribute("role", "status");
    var text = document.createElement("span");
    text.textContent = message;
    toastEl.appendChild(text);
    if (action) {
      var btn = document.createElement("button");
      btn.className = "btn";
      btn.type = "button";
      btn.textContent = action.label;
      btn.addEventListener("click", function () {
        action.run();
        toastEl.remove();
      });
      toastEl.appendChild(btn);
    }
    document.body.appendChild(toastEl);
    toastTimer = setTimeout(function () { if (toastEl) toastEl.remove(); }, action ? 8000 : 4000);
  }

  /* ----------------------------------------------------------- persistence */

  var save = debounce(function () {
    try {
      var data = {
        title: state.title,
        template: state.template,
        options: state.options,
        frame: state.frame,
        loop: state.loop,
        loopTouched: state.loopTouched,
        bg: state.bg,
        images: state.images
          .filter(function (i) { return i.status === "ready"; })
          .map(function (i) { return i.kind === "sample" ? { k: "s", id: i.sampleId } : { k: "u", src: i.src, name: i.name }; })
      };
      localStorage.setItem(STORE_KEY, JSON.stringify(data));
    } catch (e) { /* storage can be unavailable; the studio still works */ }
  }, 400);

  function load() {
    try {
      var raw = localStorage.getItem(STORE_KEY);
      if (!raw) return false;
      var d = JSON.parse(raw);
      if (!d || !templates[d.template]) return false;
      state.title = d.title || state.title;
      state.template = d.template;
      state.options = d.options || {};
      state.frame = d.frame || state.frame;
      state.loop = d.loop || state.loop;
      state.loopTouched = !!d.loopTouched;
      state.bg = (d.bg && d.bg !== "#181A26") ? d.bg : state.bg;
      state.images = (d.images || []).map(function (i) {
        if (i.k === "s" && sampleById[i.id]) return sampleItem(sampleById[i.id]);
        if (i.k === "u" && /^\/media\/uploads\//.test(i.src)) {
          return { id: uid(), src: i.src, name: i.name || "Image", kind: "upload", status: "ready" };
        }
        return null;
      }).filter(Boolean);
      return state.images.length > 0;
    } catch (e) {
      return false;
    }
  }

  /* --------------------------------------------------------------- stage */

  var lastTime = 0;

  function sceneImages() {
    var list = state.images.filter(function (i) { return i.status !== "failed"; }).map(function (i) { return i.src; });
    if (!list.length) list = samples.slice(0, 12).map(function (s) { return s.url; });
    return list;
  }

  function renderStage() {
    var tpl = templates[state.template];
    var stage = els.stage;
    var t = window.ImageFlow.clock(stage);
    stage.style.setProperty("--ar", frameAspect(state.frame));
    stage.style.setProperty("--bg", state.bg);
    var scene = window.ImageFlow.build(tpl.scene, optionsFor(state.template), sceneImages(), {
      aspect: frameAspect(state.frame),
      loop: state.loop
    });
    stage.replaceChildren(scene);
    if (t) window.ImageFlow.seek(stage, t % (state.loop * 1000));
    applyPlay();
  }
  var renderStageSoon = raf(renderStage);

  function applyPlay() {
    if (state.playing) els.stage.removeAttribute("data-paused");
    else els.stage.setAttribute("data-paused", "");
    els.play.innerHTML = icon(state.playing ? "pause" : "play");
    els.play.setAttribute("aria-label", state.playing ? "Pause" : "Play");
  }

  function tick() {
    var total = state.loop * 1000;
    var ms = window.ImageFlow.clock(els.stage) % total;
    if (state.playing && !scrubbing) {
      els.scrub.value = Math.round(ms / total * 1000);
    }
    els.time.textContent = fmtTime(ms) + " / " + fmtTime(total);
    requestAnimationFrame(tick);
  }

  var scrubbing = false;
  var resumeAfterScrub = false;

  function bindTransport() {
    els.play.addEventListener("click", function () {
      state.playing = !state.playing;
      applyPlay();
    });

    els.scrub.addEventListener("pointerdown", function () {
      scrubbing = true;
      resumeAfterScrub = state.playing;
      state.playing = false;
      applyPlay();
    });
    els.scrub.addEventListener("input", function () {
      window.ImageFlow.seek(els.stage, Number(els.scrub.value) / 1000 * state.loop * 1000);
    });
    var endScrub = function () {
      if (!scrubbing) return;
      scrubbing = false;
      state.playing = resumeAfterScrub;
      applyPlay();
    };
    els.scrub.addEventListener("pointerup", endScrub);
    els.scrub.addEventListener("pointercancel", endScrub);
    els.scrub.addEventListener("keydown", function (e) {
      if (["ArrowLeft", "ArrowRight", "Home", "End"].indexOf(e.key) > -1) {
        state.playing = false;
        applyPlay();
      }
    });

    document.addEventListener("keydown", function (e) {
      if (e.code !== "Space") return;
      var tag = (e.target.tagName || "").toLowerCase();
      if (["input", "textarea", "select", "button"].indexOf(tag) > -1) return;
      if (document.querySelector("dialog[open]")) return;
      e.preventDefault();
      state.playing = !state.playing;
      applyPlay();
    });
  }

  /* ------------------------------------------------------------ images step */

  var dragIndex = -1;

  function renderThumbs() {
    var wrap = els.thumbs;
    wrap.replaceChildren();
    state.images.forEach(function (img, index) {
      var li = document.createElement("div");
      li.className = "if-thumb" + (img.status === "uploading" ? " is-uploading" : "");
      li.draggable = true;
      li.dataset.index = index;
      li.innerHTML = '<img alt="" src="' + img.src + '"><span class="num">' + (index + 1) + "</span>";
      var rm = document.createElement("button");
      rm.type = "button";
      rm.className = "remove";
      rm.setAttribute("aria-label", "Remove image " + (index + 1));
      rm.innerHTML = icon("x");
      rm.addEventListener("click", function () { removeImage(img.id); });
      li.appendChild(rm);

      li.addEventListener("dragstart", function (e) {
        dragIndex = index;
        li.classList.add("is-dragging");
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", String(index));
      });
      li.addEventListener("dragend", function () {
        dragIndex = -1;
        li.classList.remove("is-dragging");
        $$(".is-over", wrap).forEach(function (n) { n.classList.remove("is-over"); });
      });
      li.addEventListener("dragover", function (e) {
        if (dragIndex < 0) return;
        e.preventDefault();
        li.classList.add("is-over");
      });
      li.addEventListener("dragleave", function () { li.classList.remove("is-over"); });
      li.addEventListener("drop", function (e) {
        if (dragIndex < 0) return;
        e.preventDefault();
        e.stopPropagation();
        var moved = state.images.splice(dragIndex, 1)[0];
        state.images.splice(index, 0, moved);
        dragIndex = -1;
        imagesChanged();
      });
      wrap.appendChild(li);
    });

    if (state.images.length < MAX_IMAGES) {
      var add = document.createElement("button");
      add.type = "button";
      add.className = "if-add";
      add.innerHTML = icon("plus") + "<span>Add</span>";
      add.addEventListener("click", function () { els.file.click(); });
      wrap.appendChild(add);
    }

    var n = state.images.length;
    els.count.textContent = n + (n === 1 ? " image" : " images");
    var allSamples = n > 0 && state.images.every(function (i) { return i.kind === "sample"; });
    els.source.textContent = allSamples ? "Samples" : "Your images";
  }

  function imagesChanged() {
    renderThumbs();
    renderStageSoon();
    previewsChanged();
    save();
  }

  function removeImage(id) {
    state.images = state.images.filter(function (i) { return i.id !== id; });
    imagesChanged();
  }

  function replaceImages(next, message) {
    var before = state.images.slice();
    state.images = next;
    imagesChanged();
    if (message) {
      toast(message, {
        label: "Undo",
        run: function () { state.images = before; imagesChanged(); }
      });
    }
  }

  function addFiles(fileList) {
    var files = Array.prototype.slice.call(fileList || []).filter(function (f) { return /^image\//.test(f.type); });
    if (!files.length) {
      toast("Please choose image files (JPG, PNG or WebP).");
      return;
    }
    if (state.images.length && state.images.every(function (i) { return i.kind === "sample"; })) {
      state.images = [];
    }
    var room = MAX_IMAGES - state.images.length;
    if (files.length > room) {
      toast("Only " + MAX_IMAGES + " images fit in one flow. Extra files were skipped.");
      files = files.slice(0, Math.max(0, room));
    }
    var queue = files.map(function (f) {
      var item = { id: uid(), src: URL.createObjectURL(f), name: f.name, kind: "upload", status: "uploading", file: f };
      state.images.push(item);
      return item;
    });
    imagesChanged();
    var active = 0;
    var next = 0;
    function pump() {
      while (active < 3 && next < queue.length) {
        upload(queue[next++]);
      }
    }
    function upload(item) {
      active++;
      var body = new FormData();
      body.append("files", item.file);
      fetch("/api/images/", { method: "POST", body: body, headers: { "X-CSRFToken": csrf() }, credentials: "same-origin" })
        .then(readJson)
        .then(function (res) {
          if (!res.ok || !res.json.assets || !res.json.assets.length) {
            var err = (res.json.errors && res.json.errors[0] && res.json.errors[0].error) || res.json.error || "Upload failed.";
            throw new Error(item.name + ": " + err);
          }
          var url = res.json.assets[0].url;
          var probe = new Image();
          probe.onload = function () {
            URL.revokeObjectURL(item.src);
            item.src = url;
            item.status = "ready";
            delete item.file;
            imagesChanged();
          };
          probe.onerror = function () { item.status = "ready"; delete item.file; imagesChanged(); };
          probe.src = url;
        })
        .catch(function (e) {
          state.images = state.images.filter(function (i) { return i !== item; });
          imagesChanged();
          toast(e.message || "Upload failed.");
        })
        .finally(function () { active--; pump(); });
    }
    pump();
  }

  function bindImages() {
    els.file.addEventListener("change", function () {
      addFiles(els.file.files);
      els.file.value = "";
      if (els.dlgStart.open) els.dlgStart.close();
    });

    $("#btn-shuffle").addEventListener("click", function () {
      var a = state.images.slice();
      for (var i = a.length - 1; i > 0; i--) {
        var j = Math.floor(Math.random() * (i + 1));
        var t = a[i]; a[i] = a[j]; a[j] = t;
      }
      state.images = a;
      imagesChanged();
    });

    $("#btn-samples").addEventListener("click", function () {
      replaceImages(defaultSamples(), "Sample images loaded.");
    });

    $("#btn-clear").addEventListener("click", function () {
      if (!state.images.length) return;
      replaceImages([], "All images removed. Samples show until you add more.");
    });

    // Drop files anywhere
    var depth = 0;
    function hasFiles(e) {
      return e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types || [], "Files") > -1;
    }
    window.addEventListener("dragenter", function (e) {
      if (!hasFiles(e)) return;
      depth++;
      els.hint.hidden = false;
    });
    window.addEventListener("dragleave", function (e) {
      if (!hasFiles(e)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) els.hint.hidden = true;
    });
    window.addEventListener("dragover", function (e) { if (hasFiles(e)) e.preventDefault(); });
    window.addEventListener("drop", function (e) {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth = 0;
      els.hint.hidden = true;
      if (els.dlgStart.open) els.dlgStart.close();
      addFiles(e.dataTransfer.files);
    });
  }

  /* ------------------------------------------------- current template + picker */

  var pickerDirty = true;
  var renderCurrentSoon = raf(renderCurrent);

  function previewImages() {
    return sceneImages().slice(0, 10);
  }

  function miniStage(t, aspect) {
    var stage = document.createElement("div");
    stage.className = "if-stage";
    stage.style.setProperty("--ar", aspect);
    stage.style.setProperty("--bg", state.bg);
    stage.setAttribute("data-paused", "");
    stage.appendChild(window.ImageFlow.build(t.scene, t.options, previewImages(), { aspect: aspect, loop: t.loop }));
    return stage;
  }

  function stillFrame(stage, t) {
    window.ImageFlow.seek(stage, t.loop * 1000 * 0.3);
  }

  function renderCurrent() {
    var t = templates[state.template];
    $("#current-name").textContent = t.name;
    $("#current-desc").textContent = t.description;
    var fresh = miniStage(t, 1);
    els.currentStage.style.setProperty("--bg", state.bg);
    els.currentStage.setAttribute("data-paused", "");
    els.currentStage.replaceChildren(fresh.firstChild);
    stillFrame(els.currentStage, t);
  }

  function previewsChanged() {
    pickerDirty = true;
    renderCurrentSoon();
    if (els.picker.classList.contains("is-open")) renderPicker();
  }

  function renderPicker() {
    els.pickerList.replaceChildren();
    CONFIG.templates.forEach(function (t) {
      var item = document.createElement("button");
      item.type = "button";
      item.className = "if-pitem";
      item.setAttribute("aria-pressed", String(t.id === state.template));
      var stage = miniStage(t, 16 / 9);
      var meta = document.createElement("div");
      meta.className = "if-pitem-meta";
      var name = document.createElement("div");
      name.className = "if-pitem-name";
      var label = document.createElement("span");
      label.textContent = t.name;
      name.appendChild(label);
      if (t.id === state.template) {
        var badge = document.createElement("span");
        badge.className = "badge";
        badge.textContent = "Selected";
        name.appendChild(badge);
      }
      var desc = document.createElement("span");
      desc.className = "if-caption";
      desc.textContent = t.description;
      meta.appendChild(name);
      meta.appendChild(desc);
      item.appendChild(stage);
      item.appendChild(meta);
      item.addEventListener("click", function () {
        chooseTemplate(t.id);
        closePicker();
      });
      els.pickerList.appendChild(item);
      stillFrame(stage, t);
    });
    pickerDirty = false;
  }

  function openPicker() {
    if (pickerDirty || !els.pickerList.children.length) renderPicker();
    els.picker.classList.add("is-open");
    els.picker.setAttribute("aria-hidden", "false");
    var current = $('.if-pitem[aria-pressed="true"]', els.pickerList);
    if (current) {
      var top = current.getBoundingClientRect().top - els.pickerList.getBoundingClientRect().top + els.pickerList.scrollTop;
      els.pickerList.scrollTop = Math.max(0, top - 16);
    }
    $("#picker-close").focus({ preventScroll: true });
  }

  function closePicker() {
    els.picker.classList.remove("is-open");
    els.picker.setAttribute("aria-hidden", "true");
    els.changeBtn.focus({ preventScroll: true });
  }

  function chooseTemplate(id) {
    if (!templates[id]) return;
    state.template = id;
    if (!state.loopTouched) state.loop = templates[id].loop;
    optionsFor(id);
    pickerDirty = true;
    buildControls();
    syncOutput();
    renderStage();
    renderCurrent();
    save();
  }

  function bindTemplates() {
    els.changeBtn.addEventListener("click", openPicker);
    $("#picker-close").addEventListener("click", closePicker);
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && els.picker.classList.contains("is-open") && !document.querySelector("dialog[open]")) {
        closePicker();
      }
    });
  }

  /* -------------------------------------------------------------- tweak step */

  function syncOutput() {
    $$("button", els.frame).forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.value === state.frame)); });
    $$("button", els.loop).forEach(function (b) { b.setAttribute("aria-pressed", String(Number(b.dataset.value) === state.loop)); });
    $$(".if-swatch", els.swatches).forEach(function (b) {
      b.setAttribute("aria-pressed", String(b.dataset.value && b.dataset.value.toLowerCase() === state.bg.toLowerCase()));
    });
    var custom = $(".if-swatch-custom input", els.swatches);
    if (custom) custom.value = state.bg;
  }

  function buildOutputControls() {
    els.frame.replaceChildren();
    CONFIG.frames.forEach(function (f) {
      var b = document.createElement("button");
      b.type = "button";
      b.dataset.value = f.id;
      b.textContent = f.id;
      b.title = f.label;
      b.addEventListener("click", function () {
        state.frame = f.id;
        syncOutput();
        renderStage();
        save();
      });
      els.frame.appendChild(b);
    });

    els.loop.replaceChildren();
    CONFIG.loops.forEach(function (n) {
      var b = document.createElement("button");
      b.type = "button";
      b.dataset.value = n;
      b.textContent = n + " sec";
      b.addEventListener("click", function () {
        state.loop = n;
        state.loopTouched = true;
        syncOutput();
        renderStage();
        save();
      });
      els.loop.appendChild(b);
    });

    els.swatches.replaceChildren();
    CONFIG.backgrounds.forEach(function (c) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "if-swatch";
      b.style.background = c.id;
      b.dataset.value = c.id;
      b.title = c.label;
      b.setAttribute("aria-label", c.label + " background");
      b.addEventListener("click", function () {
        state.bg = c.id;
        syncOutput();
        renderStage();
        previewsChanged();
        save();
      });
      els.swatches.appendChild(b);
    });
    var custom = document.createElement("label");
    custom.className = "if-swatch if-swatch-custom";
    custom.title = "Pick any color";
    custom.innerHTML = '<span class="if-sr">Custom background color</span><input type="color" value="' + state.bg + '">';
    custom.querySelector("input").addEventListener("input", function (e) {
      state.bg = e.target.value.toUpperCase();
      syncOutput();
      renderStageSoon();
      previewsChanged();
      save();
    });
    els.swatches.appendChild(custom);
  }

  function buildControls() {
    var tpl = templates[state.template];
    var values = optionsFor(state.template);
    els.controls.replaceChildren();
    var groups = {};
    var order = [];
    tpl.controls.forEach(function (c) {
      if (!groups[c.group]) { groups[c.group] = []; order.push(c.group); }
      groups[c.group].push(c);
    });
    order.forEach(function (g) {
      var group = document.createElement("div");
      group.className = "if-group";
      var label = document.createElement("div");
      label.className = "if-label";
      label.textContent = g;
      group.appendChild(label);
      groups[g].forEach(function (c) { group.appendChild(controlField(c, values)); });
      els.controls.appendChild(group);
    });
  }

  function controlField(c, values) {
    var field = document.createElement("div");
    field.className = "if-field";
    var id = "ctl-" + c.key;

    if (c.type === "range") {
      var row = document.createElement("div");
      row.className = "if-field-row";
      var lab = document.createElement("label");
      lab.htmlFor = id;
      lab.textContent = c.label;
      var out = document.createElement("output");
      out.htmlFor = id;
      row.appendChild(lab);
      row.appendChild(out);
      var input = document.createElement("input");
      input.type = "range";
      input.id = id;
      input.min = c.min;
      input.max = c.max;
      input.step = c.step;
      input.value = values[c.key];
      var show = function () { out.textContent = input.value + (c.unit || ""); };
      show();
      input.addEventListener("input", function () {
        values[c.key] = Number(input.value);
        show();
        renderStageSoon();
        save();
      });
      field.appendChild(row);
      field.appendChild(input);
    } else if (c.type === "choice") {
      var name = document.createElement("div");
      name.className = "if-field-name";
      name.textContent = c.label;
      var seg = document.createElement("div");
      seg.className = "if-seg";
      seg.setAttribute("role", "group");
      seg.setAttribute("aria-label", c.label);
      var paint = function () {
        $$("button", seg).forEach(function (b) {
          b.setAttribute("aria-pressed", String(String(values[c.key]) === b.dataset.value));
        });
      };
      c.options.forEach(function (o) {
        var b = document.createElement("button");
        b.type = "button";
        b.dataset.value = String(o.value);
        b.textContent = o.label;
        b.addEventListener("click", function () {
          values[c.key] = o.value;
          paint();
          renderStageSoon();
          save();
        });
        seg.appendChild(b);
      });
      paint();
      field.appendChild(name);
      field.appendChild(seg);
    } else {
      var line = document.createElement("div");
      line.className = "if-switch-row";
      var l = document.createElement("label");
      l.htmlFor = id;
      l.textContent = c.label;
      var sw = document.createElement("span");
      sw.className = "if-switch";
      var cb = document.createElement("input");
      cb.type = "checkbox";
      cb.id = id;
      cb.checked = !!values[c.key];
      cb.addEventListener("change", function () {
        values[c.key] = cb.checked;
        renderStageSoon();
        save();
      });
      sw.appendChild(cb);
      sw.appendChild(document.createElement("span"));
      line.appendChild(l);
      line.appendChild(sw);
      field.appendChild(line);
    }

    if (c.hint) {
      var hint = document.createElement("div");
      hint.className = "if-hint";
      hint.textContent = c.hint;
      field.appendChild(hint);
    }
    return field;
  }

  /* ----------------------------------------------------------- panels (mobile) */

  function bindPanels() {
    $$(".if-mtab").forEach(function (b) {
      b.addEventListener("click", function () {
        els.layout.dataset.panel = b.dataset.panel;
        $$(".if-mtab").forEach(function (o) { o.setAttribute("aria-pressed", String(o === b)); });
      });
    });
    $("#btn-reset-opts").addEventListener("click", function () {
      state.options[state.template] = clone(templates[state.template].options);
      buildControls();
      renderStage();
      save();
      toast("Template settings reset.");
    });
  }

  /* ---------------------------------------------------------------- dialogs */

  function bindDialogs() {
    $$("[data-close]").forEach(function (b) {
      b.addEventListener("click", function () { b.closest("dialog").close(); });
    });
    $$("dialog").forEach(function (d) {
      d.addEventListener("click", function (e) { if (e.target === d) d.close(); });
    });

    $("#choice-upload").addEventListener("click", function () { els.file.click(); });
    $("#choice-sample").addEventListener("click", function () { els.dlgStart.close(); });

    var choice = $("#choice-upload");
    ["dragenter", "dragover"].forEach(function (n) {
      choice.addEventListener(n, function () { choice.classList.add("is-over"); });
    });
    ["dragleave", "drop"].forEach(function (n) {
      choice.addEventListener(n, function () { choice.classList.remove("is-over"); });
    });

  }

  /* ----------------------------------------------------------------- export */

  var exportTimer = null;
  var exportState = { format: "mp4", size: 720 };

  function showExport(which) {
    ["form", "run", "done"].forEach(function (n) { $("#export-" + n).hidden = n !== which; });
  }

  function openExport() {
    showExport("form");
    $("#export-error").hidden = true;
    $("#export-loop").textContent = state.loop + " second";
    els.dlgExport.showModal();
  }

  function seg(container, key, onChange) {
    $$("button", container).forEach(function (b) {
      b.addEventListener("click", function () {
        var v = isNaN(Number(b.dataset.value)) ? b.dataset.value : Number(b.dataset.value);
        exportState[key] = v;
        $$("button", container).forEach(function (o) { o.setAttribute("aria-pressed", String(o === b)); });
        if (onChange) onChange();
      });
    });
  }

  function bindExport() {
    $("#btn-export").addEventListener("click", openExport);
    seg($("#exp-format"), "format");
    seg($("#exp-size"), "size");

    els.dlgExport.addEventListener("close", function () { clearInterval(exportTimer); });
    $("#export-again").addEventListener("click", function () { showExport("form"); });

    $("#export-start").addEventListener("click", function () {
      var pending = state.images.some(function (i) { return i.status === "uploading"; });
      if (pending) {
        showError("Some images are still uploading. Try again in a moment.");
        return;
      }
      var srcs = state.images.filter(function (i) { return i.status === "ready"; }).map(function (i) { return i.src; });
      if (!srcs.length) srcs = samples.slice(0, 12).map(function (s) { return s.url; });

      var payload = {
        title: state.title,
        format: exportState.format,
        size: exportState.size,
        fps: exportState.format === "gif" ? 12 : 24,
        project: {
          template: state.template,
          options: optionsFor(state.template),
          frame: state.frame,
          loop: state.loop,
          bg: state.bg,
          images: srcs
        }
      };
      $("#export-error").hidden = true;
      showExport("run");
      $("#export-msg").textContent = "Starting";
      $("#export-bar").style.width = "0%";

      fetch("/api/export/", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() },
        credentials: "same-origin",
        body: JSON.stringify(payload)
      })
        .then(readJson)
        .then(function (res) {
          if (!res.ok) throw new Error(res.json.error || "The export could not start.");
          poll(res.json.id);
        })
        .catch(function (e) {
          showExport("form");
          showError(e.message);
        });
    });
  }

  function showError(msg) {
    var box = $("#export-error");
    box.textContent = msg;
    box.hidden = false;
  }

  function poll(id) {
    clearInterval(exportTimer);
    exportTimer = setInterval(function () {
      fetch("/api/export/" + id + "/", { credentials: "same-origin" })
        .then(readJson)
        .then(function (res) {
          var job = res.json;
          if (!res.ok && !job.status) {
            clearInterval(exportTimer);
            showExport("form");
            showError(job.error || "Could not read the export progress.");
            return;
          }
          if (job.status === "error") {
            clearInterval(exportTimer);
            showExport("form");
            showError(job.message || "The export failed.");
            return;
          }
          $("#export-msg").textContent = job.message || "Working";
          $("#export-bar").style.width = (job.progress || 0) + "%";
          if (job.status === "done") {
            clearInterval(exportTimer);
            var link = $("#export-link");
            link.href = job.url;
            link.setAttribute("download", job.filename || "");
            $("#export-size").textContent = job.size_mb + " MB";
            showExport("done");
          }
        })
        .catch(function () { /* keep polling; a single failed request is fine */ });
    }, 800);
  }

  /* ------------------------------------------------------------------ boot */

  function applyEverything() {
    els.title.value = state.title;
    optionsFor(state.template);
    buildControls();
    syncOutput();
    renderThumbs();
    renderStage();
    renderCurrent();
    pickerDirty = true;
    save();
  }

  function boot() {
    var returning = load();
    if (!returning) state.images = defaultSamples();

    var params = new URLSearchParams(location.search);
    var want = params.get("t");
    if (want && templates[want]) {
      state.template = want;
      if (!state.loopTouched) state.loop = templates[want].loop;
    } else if (!returning) {
      state.loop = templates[state.template].loop;
    }

    buildOutputControls();
    bindImages();
    bindTemplates();
    bindPanels();
    bindDialogs();
    bindExport();
    bindTransport();

    els.title.addEventListener("input", function () {
      state.title = els.title.value.slice(0, 60);
      save();
    });

    applyEverything();
    requestAnimationFrame(tick);

    if (!returning && !(want && templates[want])) {
      els.dlgStart.showModal();
    }
  }

  boot();
})();
