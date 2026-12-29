// Homepage banner: wind streaks over the Boulder region, colored by temperature anomaly.
// Frames run from a ten-day AI weather forecast to CMIP6 decadal projections.
(function () {
  "use strict";
  var root = document.getElementById("region");
  if (!root || !window.fetch) return;
  var canvas = root.querySelector("canvas"), ctx = canvas.getContext("2d");
  var controls = root.querySelector(".region-controls"), button = root.querySelector(".region-play");
  var slider = root.querySelector("input"), readout = root.querySelector(".region-readout");
  var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var BOULDER = [-105.27, 40.01], LAT0 = 40.1, COS = Math.cos(LAT0 * Math.PI / 180);
  // State borders in this region follow meridians and parallels.
  var BORDERS = [
    [[-109.05, 37], [-102.05, 37], [-102.05, 41], [-109.05, 41], [-109.05, 37]],   // Colorado
    [[-109.05, 41], [-111.05, 41], [-111.05, 45]], [[-111.05, 42], [-115, 42]],    // Utah, Wyoming
    [[-104.05, 41], [-104.05, 45]], [[-102.05, 40], [-95, 40]],                    // Nebraska, Kansas
    [[-109.05, 37], [-115, 37]], [[-102.05, 37], [-95, 37]]
  ];
  var STATES = [["Colorado", -107.6, 38.6], ["Wyoming", -107.6, 42.1], ["Utah", -111.3, 39.4],
                ["Nebraska", -100.6, 41.6], ["Kansas", -99.9, 38.9]];
  // Anomaly (deg C) to color; the same stops are used by .region-key in site.css.
  var STOPS = [[-10, 32, 110, 235], [-4, 110, 185, 255], [0, 245, 242, 232], [3, 245, 179, 53], [6, 240, 100, 30], [10, 214, 30, 30]];

  var data, frames, pos = 0, target = null, playing = !still, visible = true, last = 0, raf = 0;
  var W, H, dpr, scale, trails, tctx, field, fctx, bits, parts = [], fade = 0, climate = 0, T, U, V;

  function color(t) {
    if (t <= STOPS[0][0]) return STOPS[0].slice(1);
    for (var i = 1; i < STOPS.length; i++) if (t <= STOPS[i][0]) {
      var a = STOPS[i - 1], b = STOPS[i], f = (t - a[0]) / (b[0] - a[0]);
      return [a[1] + f * (b[1] - a[1]), a[2] + f * (b[2] - a[2]), a[3] + f * (b[3] - a[3])];
    }
    return STOPS[STOPS.length - 1].slice(1);
  }
  function decode(s, k) {
    var b = atob(s), out = new Float32Array(b.length);
    for (var i = 0; i < b.length; i++) out[i] = (b.charCodeAt(i) << 24 >> 24) * k;   // int8
    return out;
  }
  function toX(lon) { return W / 2 + (lon + 105) * COS * scale; }
  function toY(lat) { return H / 2 - (lat - LAT0) * scale; }
  function toLon(x) { return (x - W / 2) / (COS * scale) - 105; }
  function toLat(y) { return LAT0 - (y - H / 2) / scale; }

  // Bilinear sample at canvas position (x, y)
  function sample(f, x, y) {
    var c = Math.min(Math.max((toLon(x) - data.west) / data.step, 0), data.nlon - 1.001);
    var r = Math.min(Math.max((data.north - toLat(y)) / data.step, 0), data.nlat - 1.001);
    var i = c | 0, j = r | 0, k = j * data.nlon + i; c -= i; r -= j;
    return (f[k] * (1 - c) + f[k + 1] * c) * (1 - r) + (f[k + data.nlon] * (1 - c) + f[k + data.nlon + 1] * c) * r;
  }
  function blend() {   // fields at the current (fractional) frame
    var a = frames[Math.floor(pos)], b = frames[Math.ceil(pos)], f = pos % 1;
    climate = (a.kind === "projection" ? 1 - f : 0) + (b.kind === "projection" ? f : 0);
    for (var i = 0; i < T.length; i++) {
      T[i] = a.t[i] + f * (b.t[i] - a.t[i]); U[i] = a.u[i] + f * (b.u[i] - a.u[i]); V[i] = a.v[i] + f * (b.v[i] - a.v[i]);
      var c = color(T[i]);
      bits.data[4 * i] = c[0]; bits.data[4 * i + 1] = c[1]; bits.data[4 * i + 2] = c[2]; bits.data[4 * i + 3] = 255;
    }
    fctx.putImageData(bits, 0, 0);
  }
  function spawn(p) { p.x = Math.random() * W; p.y = Math.random() * H; p.age = 0; p.life = 1.5 + Math.random() * 4; return p; }

  function advect(dt) {
    // Fade in steps of about 10%: smaller ones round to nothing in 8 bits and leave ghosts
    fade += dt;
    if (fade > 0.09) {
      tctx.globalCompositeOperation = "destination-out";
      tctx.fillStyle = "rgba(0,0,0," + (1 - Math.exp(-fade * 1.1)) + ")"; tctx.fillRect(0, 0, W, H);
      fade = 0;
    }
    tctx.globalCompositeOperation = "source-over"; tctx.lineCap = "round";
    // Pixels per second for a 1 m/s wind. Long-term mean winds are weak because opposing
    // winds cancel, so projection frames are drawn faster to keep their direction visible.
    var k = (W < 600 ? 7 : 11) * (1 + 3 * climate), lift = 0.45 * climate;
    for (var i = 0; i < parts.length; i++) {
      var p = parts[i], u = sample(U, p.x, p.y), v = sample(V, p.x, p.y);
      var x = p.x + u * k * dt, y = p.y - v * k * dt, c = color(sample(T, p.x, p.y)).map(function (q) { return q + lift * (255 - q); });
      p.age += dt;
      tctx.strokeStyle = "rgba(" + (c[0] | 0) + "," + (c[1] | 0) + "," + (c[2] | 0) + "," + Math.min(1, p.age * 2) * 0.9 + ")";
      tctx.lineWidth = p.w; tctx.beginPath(); tctx.moveTo(p.x, p.y); tctx.lineTo(x, y); tctx.stroke();
      p.x = x; p.y = y;
      if (p.age > p.life || x < 0 || x > W || y < 0 || y > H) spawn(p);
    }
  }
  function draw() {
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
    // Temperature as a dim wash (cell centers sit half a pixel inside the small image)
    ctx.globalAlpha = 0.34 + 0.3 * climate; ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = "high";
    var h = data.step / 2, x0 = toX(data.west - h), y0 = toY(data.north + h);
    ctx.drawImage(field, x0, y0, data.nlon * data.step * COS * scale, data.nlat * data.step * scale);
    ctx.globalAlpha = 1; ctx.drawImage(trails, 0, 0, W, H);
    ctx.strokeStyle = "rgba(255,255,255,.5)"; ctx.lineWidth = 1; ctx.beginPath();
    BORDERS.forEach(function (l) { l.forEach(function (q, i) { ctx[i ? "lineTo" : "moveTo"](toX(q[0]), toY(q[1])); }); });
    ctx.stroke();
    ctx.shadowColor = "#000"; ctx.shadowBlur = 5; ctx.fillStyle = "#fff"; ctx.textAlign = "center";
    ctx.font = "500 14px Archivo, sans-serif";
    STATES.forEach(function (s) {
      var x = toX(s[1]), y = toY(s[2]);
      if (x > 40 && x < W - 40 && y > 90 && y < H - 12) ctx.fillText(s[0], x, y);
    });
    var bx = toX(BOULDER[0]), by = toY(BOULDER[1]);
    ctx.beginPath(); ctx.arc(bx, by, 5, 0, 7); ctx.fill(); ctx.strokeStyle = "#000"; ctx.lineWidth = 2; ctx.stroke();
    ctx.textAlign = "left"; ctx.font = "700 17px Archivo, sans-serif"; ctx.fillText("Boulder", bx + 11, by + 6);
    ctx.shadowBlur = 0;
  }
  function describe() {
    var f = frames[Math.round(pos)], t = Math.abs(f.boulder).toFixed(1);
    var text = f.label + ": " + (t === "0.0" ? "Boulder near average" : "Boulder " + t + " °C " + (f.boulder > 0 ? "above" : "below") + " average");
    if (readout.textContent !== text) { readout.textContent = text; slider.setAttribute("aria-valuetext", text); }
    slider.value = Math.round(pos);
  }
  function settle() {   // still image: grow the streaks without animating them
    tctx.clearRect(0, 0, W, H); blend();
    for (var i = 0; i < 90; i++) advect(1 / 30);
    draw(); describe();
  }
  function size() {
    var r = canvas.getBoundingClientRect(); if (!r.width) return;
    W = r.width; H = r.height; dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = trails.width = Math.round(W * dpr); canvas.height = trails.height = Math.round(H * dpr);
    tctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    // Fill the canvas without running past the edge of the data
    scale = Math.max(W / (15.2 * COS), H / 5.6);
    parts = []; for (var i = Math.min(1900, W * H / 330) | 0; i--;) { var p = spawn({ w: 0.8 + Math.random() * 1.5 }); p.age = Math.random() * 2; parts.push(p); }
    settle();
  }
  function tick(now) {
    raf = 0; if (!playing || !visible) return;
    var dt = Math.min(Math.max(now - last, 0) / 1000, 0.05);   // a frame can be stamped before `last`
    last = now;
    var n = frames.length - 1;
    if (target !== null) {   // ease to the frame chosen on the slider
      pos += (target - pos) * Math.min(1, dt * 5); if (Math.abs(target - pos) < 0.01) { pos = target; }
    } else if (pos < n) pos = Math.min(n, pos + dt / (frames[Math.floor(pos)].kind === "forecast" ? 1.5 : 1.9));
    blend(); advect(dt); draw(); describe();
    start();
  }
  function start() { if (!raf && playing && visible) raf = requestAnimationFrame(tick); }
  function setPlaying(on) { playing = on; button.textContent = on ? "Pause" : "Play"; last = performance.now(); start(); }

  fetch(root.dataset.src).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
    data = d;
    frames = d.frames.map(function (f) {
      return { kind: f.kind, label: f.label, boulder: f.boulder, t: decode(f.t, d.tScale), u: decode(f.u, d.wScale), v: decode(f.v, d.wScale) };
    });
    var n = d.nlat * d.nlon; T = new Float32Array(n); U = new Float32Array(n); V = new Float32Array(n);
    trails = document.createElement("canvas"); tctx = trails.getContext("2d");
    field = document.createElement("canvas"); field.width = d.nlon; field.height = d.nlat;
    fctx = field.getContext("2d"); bits = fctx.createImageData(d.nlon, d.nlat);
    controls.hidden = false; size();
    slider.addEventListener("input", function () {
      if (playing) target = +slider.value; else { pos = +slider.value; settle(); }
    });
    button.addEventListener("click", function () {
      if (!playing) { target = null; if (pos >= frames.length - 1) pos = 0; }
      setPlaying(!playing);
    });
    window.addEventListener("resize", function () { if (canvas.getBoundingClientRect().width !== W || canvas.getBoundingClientRect().height !== H) size(); });
    if (window.IntersectionObserver) new IntersectionObserver(function (e) { visible = e[0].isIntersecting; last = performance.now(); start(); }).observe(canvas);
    setPlaying(playing);
  }).catch(function (e) { canvas.hidden = true; console.error("Banner data did not load:", e); });
})();
