// Method page toys: the hero check tree, and the footer wordmark whose "I" is a 3D capsule, with a lens that follows the cursor.
// Plain WebGL: the CSP allows only local scripts, and a lathe mesh is all a pill needs.
(() => {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---------- meshes: a profile (radius, height) spun round the y axis, ordered bottom to top ----------
  const capsuleProfile = () => {  // two hemispheres on a cylinder
    const p = [], r = .4, L = .62;
    for (let i = 0; i <= 14; i++) { const a = -Math.PI / 2 + Math.PI / 2 * i / 14; p.push([r * Math.cos(a), -L + r * Math.sin(a)]); }
    for (let i = 1; i < 12; i++) p.push([r, -L + 2 * L * i / 12]);
    for (let i = 0; i <= 14; i++) { const a = Math.PI / 2 * i / 14; p.push([r * Math.cos(a), L + r * Math.sin(a)]); }
    return p;
  };
  const lathe = (prof, seg = 72) => {
    const pos = [], nor = [], idx = [];
    const n2 = prof.map((q, i) => {  // perpendicular to the local tangent, pointing outwards
      const a = prof[Math.max(0, i - 1)], b = prof[Math.min(prof.length - 1, i + 1)];
      let tx = b[0] - a[0], ty = b[1] - a[1]; const l = Math.hypot(tx, ty) || 1; tx /= l; ty /= l;
      return q[0] < 1e-4 ? [0, Math.sign(q[1]) || 1] : [ty, -tx];
    });
    for (let s = 0; s <= seg; s++) {
      const t = s / seg * Math.PI * 2, c = Math.cos(t), si = Math.sin(t);
      prof.forEach(([r, y], i) => { pos.push(r * c, y, r * si); nor.push(n2[i][0] * c, n2[i][1], n2[i][0] * si); });
    }
    const m = prof.length;
    for (let s = 0; s < seg; s++) for (let i = 0; i < m - 1; i++) { const a = s * m + i, b = a + m; idx.push(a, b, a + 1, b, b + 1, a + 1); }
    return {pos: new Float32Array(pos), nor: new Float32Array(nor), idx: new Uint16Array(idx)};
  };

  const VS = `attribute vec3 p; attribute vec3 n; uniform mat3 R; uniform float asp, sc; varying vec3 vn, op, on;
    void main() { op = p; on = n; vec3 q = R * p * sc; vn = R * n; q.z -= 4.2;
      gl_Position = vec4(q.x * 2.6 / asp, q.y * 2.6, (-q.z - 4.2) / 3.0 * -q.z, -q.z); }`;
  const FS = `precision mediump float; varying vec3 vn, op, on; uniform vec3 ca, cb; uniform float shape;
    void main() {
      vec3 N = normalize(vn), V = vec3(0., 0., 1.);
      vec3 col = shape > .5 ? (op.y > 0. ? ca : cb) : ca;
      if (shape > .5 && abs(op.y) < .015) col *= .7;                          // capsule seam
      vec3 L1 = normalize(vec3(-.5, .8, .7)), L2 = normalize(vec3(.8, -.2, .4));
      float d = max(dot(N, L1), 0.) * .75 + max(dot(N, L2), 0.) * .25;
      float sp = pow(max(dot(N, normalize(L1 + V)), 0.), 48.) * .55;
      float rim = pow(1. - max(dot(N, V), 0.), 3.) * .35;
      gl_FragColor = vec4(col * (.32 + d * .8) + sp + rim * vec3(1., .55, .4), 1.);
    }`;

  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
  const rot = (yaw, pitch, roll) => {  // Rx(pitch) * Ry(yaw) * Rz(roll), column-major for GL
    const [cy, sy, cx, sx, cz, sz] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch), Math.cos(roll), Math.sin(roll)];
    const Rz = [cz, sz, 0, -sz, cz, 0, 0, 0, 1], Ry = [cy, 0, -sy, 0, 1, 0, sy, 0, cy], Rx = [1, 0, 0, 0, cx, sx, 0, -sx, cx];
    const mul = (A, B) => { const o = []; for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) o[c * 3 + r] = A[r] * B[c * 3] + A[3 + r] * B[c * 3 + 1] + A[6 + r] * B[c * 3 + 2]; return o; };
    return new Float32Array(mul(Rx, mul(Ry, Rz)));
  };

  // one renderer per canvas; null when WebGL is missing
  const pill = (cv) => {
    const gl = cv.getContext("webgl", {antialias: true, alpha: true, premultipliedAlpha: false});
    if (!gl) return null;
    const sh = (t, s) => { const o = gl.createShader(t); gl.shaderSource(o, s); gl.compileShader(o); return o; };
    const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr); gl.useProgram(pr);
    const U = (n) => gl.getUniformLocation(pr, n), bufs = {};
    for (const [k, m] of Object.entries({capsule: lathe(capsuleProfile())})) {
      const mk = (data, type) => { const b = gl.createBuffer(); gl.bindBuffer(type, b); gl.bufferData(type, data, gl.STATIC_DRAW); return b; };
      bufs[k] = {p: mk(m.pos, gl.ARRAY_BUFFER), n: mk(m.nor, gl.ARRAY_BUFFER), i: mk(m.idx, gl.ELEMENT_ARRAY_BUFFER), count: m.idx.length};
    }
    gl.enable(gl.DEPTH_TEST);
    const size = () => { const d = Math.min(2, devicePixelRatio || 1), r = cv.getBoundingClientRect(); cv.width = r.width * d; cv.height = r.height * d; };
    new ResizeObserver(size).observe(cv); size();
    return (o) => {  // o: {shape, a, b, yaw, pitch, roll, scale}
      const b = bufs[o.shape];
      gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      for (const [name, buf] of [["p", b.p], ["n", b.n]]) { const l = gl.getAttribLocation(pr, name); gl.bindBuffer(gl.ARRAY_BUFFER, buf); gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, 3, gl.FLOAT, false, 0, 0); }
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, b.i);
      gl.uniformMatrix3fv(U("R"), false, rot(o.yaw, o.pitch, o.roll || 0));
      gl.uniform1f(U("asp"), cv.width / cv.height || 1); gl.uniform1f(U("sc"), o.scale || 1);
      gl.uniform3fv(U("ca"), hex(o.a)); gl.uniform3fv(U("cb"), hex(o.b || o.a)); gl.uniform1f(U("shape"), o.shape === "capsule" ? 1 : 0);
      gl.drawElements(gl.TRIANGLES, b.count, gl.UNSIGNED_SHORT, 0);
    };
  };

  const onScreen = (el) => { let v = true; new IntersectionObserver(([e]) => { v = e.isIntersecting; }).observe(el); return () => v; };

  // ---------- hero tree: connectors drawn from node positions; one check "runs" row by row ----------
  const tree = document.getElementById("tree");
  if (tree) {
    const svg = tree.querySelector("svg"), nodes = [...tree.querySelectorAll(".t-node")];
    const edges = nodes.flatMap((n) => (n.dataset.from ? n.dataset.from.split(",").map((f) => [nodes[+f], n]) : []));
    const lines = () => {
      // offset* are layout positions: entrance and hover transforms don't move them, so lines stay pinned to the boxes
      svg.innerHTML = edges.map(([a, b]) => {
        const x1 = a.offsetLeft + a.offsetWidth / 2, y1 = a.offsetTop + a.offsetHeight, x2 = b.offsetLeft + b.offsetWidth / 2, y2 = b.offsetTop, m = (y1 + y2) / 2;
        const r = Math.min(8, Math.abs(x2 - x1) / 2), s = Math.sign(x2 - x1);
        const d = r < 1 ? `M${x1} ${y1}V${y2}` : `M${x1} ${y1}V${m - r}Q${x1} ${m} ${x1 + s * r} ${m}H${x2 - s * r}Q${x2} ${m} ${x2} ${m + r}V${y2}`;
        return `<path data-a="${nodes.indexOf(a)}" data-b="${nodes.indexOf(b)}" d="${d}"/>`;
      }).join("");
    };
    new ResizeObserver(lines).observe(tree); lines(); document.fonts?.ready.then(lines);
    let timers = [];
    const run = () => {
      timers.forEach(clearTimeout); timers = [];
      nodes.forEach((n) => n.classList.remove("done", "found", "t-skip", "t-miss")); svg.querySelectorAll("path").forEach((l) => l.classList.remove("on"));
      for (let r = 0; r <= 4; r++) timers.push(setTimeout(() => nodes.forEach((n, i) => {
        if (+n.dataset.r !== r) return;
        if (n.dataset.end) n.classList.add(n.dataset.end, ...(n.dataset.end === "found" ? ["done"] : [])); else n.classList.add("done");
        svg.querySelectorAll("path").forEach((l) => { if (nodes[l.dataset.a].classList.contains("done") && nodes[l.dataset.b].classList.contains("done")) l.classList.add("on"); });
      }), still ? 0 : 500 + r * 650));
    };
    run();
    if (!still) tree.addEventListener("pointerenter", run);  // hover replays the check
  }

  // ---------- card glow: each card gets the cursor position in its own coordinates ----------
  for (const grid of document.querySelectorAll(".hard, .rules")) {
    const cards = [...grid.children];
    grid.addEventListener("pointermove", (e) => cards.forEach((c) => {
      const r = c.getBoundingClientRect(); c.style.setProperty("--mx", e.clientX - r.left + "px"); c.style.setProperty("--my", e.clientY - r.top + "px");
    }), {passive: true});
    grid.addEventListener("pointerleave", () => cards.forEach((c) => { c.style.setProperty("--mx", "-999px"); c.style.setProperty("--my", "-999px"); }));
  }

  // ---------- footer: the capsule is the "I" and turns to face the cursor; a lens follows the cursor over the bottom of the page ----------
  const word = document.querySelector(".close-word");
  if (word) {
    const cv = word.querySelector("canvas"), draw = pill(cv), band = word.closest("section") || word;
    let t = {yaw: 0, roll: 0, pitch: 0}, s = {yaw: 0, roll: 0, pitch: 0}, spin = 0;
    if (!draw) word.classList.add("no-gl");
    band.addEventListener("pointermove", (e) => {
      const r = cv.getBoundingClientRect(), dx = (e.clientX - (r.left + r.width / 2)) / innerWidth, dy = (e.clientY - (r.top + r.height / 2)) / innerHeight;
      t = {yaw: dx * 2.4, roll: -dx * .9, pitch: dy * 1.2};
    });
    band.addEventListener("pointerleave", () => { t = {yaw: 0, roll: 0, pitch: 0}; });
    const paint = () => draw && draw({shape: "capsule", a: "#ff5a2e", b: "#f1ede6", yaw: s.yaw + spin, pitch: s.pitch, roll: s.roll, scale: 1.18});

    // lens: from the wordmark to the bottom of the page, a glass circle follows the cursor and magnifies what is under it.
    // Inside it sit copies of that section and the footer at their page positions, scaled round the cursor; the capsule is copied from the GL canvas each frame.
    const zone = [band, document.querySelector("body > footer")].filter(Boolean);
    const lens = document.createElement("div"), stage = document.createElement("div"), K = 1.6;
    lens.className = "lens"; lens.setAttribute("aria-hidden", "true"); stage.className = "lens-stage"; lens.append(stage); document.body.append(lens);
    let lc = null, lx = null, at = null, pos = null, on = false, client = null, chrome = false;
    const copyZone = () => {  // fresh copies each time the lens appears, so revealed content and sizes are current
      stage.replaceChildren(...zone.map((el) => {
        const r = el.getBoundingClientRect(), c = el.cloneNode(true);
        c.removeAttribute("id"); c.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id"));
        Object.assign(c.style, {left: r.left + scrollX + "px", top: r.top + scrollY + "px", width: r.width + "px", height: r.height + "px"});
        const gl = c.querySelector(".close-word canvas");
        if (gl) { lc = document.createElement("canvas"); lc.width = cv.width; lc.height = cv.height; gl.replaceWith(lc); lx = lc.getContext("2d"); }
        return c;
      }));
    };
    const zoneTop = () => word.getBoundingClientRect().top + scrollY;  // starts below the "Your turn" panel, so its text stays readable
    const track = () => {
      if (!client) return;
      at = {x: client.x + scrollX, y: client.y + scrollY};
      const inside = at.y >= zoneTop() && !chrome;  // not over the sticky notice and nav
      if (inside && !on) { copyZone(); pos = {...at}; on = true; lens.classList.add("on"); }
      if (!inside && on) { on = false; lens.classList.remove("on"); }
    };
    document.addEventListener("pointermove", (e) => { client = {x: e.clientX, y: e.clientY}; chrome = !!e.target.closest?.(".top"); track(); }, {passive: true});
    addEventListener("scroll", track, {passive: true});
    document.documentElement.addEventListener("mouseleave", () => { on = false; lens.classList.remove("on"); });
    addEventListener("resize", () => { if (on) copyZone(); });
    const moveLens = () => {
      if (!pos || !at) return;
      const k = still ? 1 : .2; pos.x += (at.x - pos.x) * k; pos.y += (at.y - pos.y) * k;
      const R = lens.offsetWidth / 2;
      lens.style.transform = `translate(${pos.x - R}px, ${pos.y - R}px)`;
      stage.style.transform = `translate(${R - K * pos.x}px, ${R - K * pos.y}px) scale(${K})`;  // page point p lands at R + K(p - pos)
      if (on && lx && draw) { lx.clearRect(0, 0, lc.width, lc.height); lx.drawImage(cv, 0, 0); }
    };
    const vis = onScreen(band);
    const loop = () => {
      if (vis()) {
        for (const k of ["yaw", "roll", "pitch"]) s[k] += (t[k] - s[k]) * .08;
        spin += .004; paint();
      }
      if (on) moveLens();
      requestAnimationFrame(loop);
    };
    if (still) { paint(); document.addEventListener("pointermove", () => { paint(); moveLens(); }); } else requestAnimationFrame(loop);
  }
})();
