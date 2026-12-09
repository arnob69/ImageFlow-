/*
 * Image Flow landing page
 * Fills every [data-mount] stage with a live template preview using the sample images.
 * Everything plays on its own. Stages that scroll out of view are paused to save power.
 */
(function () {
  "use strict";

  var config = JSON.parse(document.getElementById("if-config").textContent);
  var templates = {};
  config.templates.forEach(function (t) { templates[t.id] = t; });
  var images = config.samples.map(function (s) { return s.url; });
  var mounts = Array.prototype.slice.call(document.querySelectorAll("[data-mount]"));

  function mount(stage, index) {
    var tpl = templates[stage.dataset.template];
    if (!tpl) return;
    var count = Number(stage.dataset.count) || 10;
    var start = (index * 3) % images.length;
    var list = images.slice(start).concat(images.slice(0, start)).slice(0, count);

    var aspect = Number(stage.dataset.aspect) || 0;
    if (!aspect) {
      var box = stage.getBoundingClientRect();
      aspect = box.width && box.height ? box.width / box.height : 1;
    }

    var options = Object.assign({}, tpl.options);
    try { Object.assign(options, JSON.parse(stage.dataset.options || "{}")); } catch (e) { /* ignore bad data */ }

    if (stage.dataset.bg) stage.style.setProperty("--bg", stage.dataset.bg);
    var time = window.ImageFlow.clock(stage);
    stage.replaceChildren(window.ImageFlow.build(tpl.scene, options, list, { aspect: aspect, loop: tpl.loop }));
    stage.dataset.aspectUsed = aspect;
    if (time) window.ImageFlow.seek(stage, time);
  }

  mounts.forEach(mount);

  // Re-build stages whose shape changed (for example when the bento grid reflows on resize).
  var timer;
  window.addEventListener("resize", function () {
    clearTimeout(timer);
    timer = setTimeout(function () {
      mounts.forEach(function (stage, index) {
        if (stage.dataset.aspect) return;
        var box = stage.getBoundingClientRect();
        if (!box.width || !box.height) return;
        if (Math.abs(box.width / box.height - Number(stage.dataset.aspectUsed)) > 0.08) mount(stage, index);
      });
    }, 250);
  });

  // Pause stages that are off screen.
  if ("IntersectionObserver" in window) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) entry.target.removeAttribute("data-paused");
        else entry.target.setAttribute("data-paused", "");
      });
    }, { rootMargin: "200px 0px" });
    mounts.forEach(function (stage) { observer.observe(stage); });
  }
})();
