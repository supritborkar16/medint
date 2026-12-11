// Hero background: a flowing grainy gradient the cursor can stir, after React Bits' Grainient (Ember preset).
// Written as plain WebGL because the CSP allows only local scripts. Mounts on every <canvas data-grainient>.
(() => {
  const COLORS = ["#120f17", "#2a0f0a", "#9a3412", "#f97316", "#fed7aa"];  // base to highlight
  const ANGLE = 55, FLOW = .8, SCALE = 1, SPEED = 1, SILK = .35, GRAIN = .08, GRAIN_PX = 1.2, STIR = 1, TRAIL = 10;
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const VS = `attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }`;
  const FS = `precision highp float;
    uniform vec2 res; uniform float t, intro, frame; uniform vec3 col[5]; uniform vec4 trail[${TRAIL}]; uniform float life[${TRAIL}];
    float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float n(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f);
      return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
    float fbm(vec2 p) { float v = 0., a = .5; for (int i = 0; i < 4; i++) { v += a * n(p); p = p * 2.03 + 7.1; a *= .5; } return v; }
    vec3 ramp(float g) { g = clamp(g, 0., 1.) * 4.;
      vec3 c = col[0]; c = mix(c, col[1], smoothstep(0., 1., g)); c = mix(c, col[2], smoothstep(1., 2., g));
      c = mix(c, col[3], smoothstep(2., 3., g)); return mix(c, col[4], smoothstep(3., 4., g)); }
    void main() {
      vec2 uv = gl_FragCoord.xy / res, asp = vec2(res.x / res.y, 1.), p = uv * asp;
      for (int i = 0; i < ${TRAIL}; i++) {              // the cursor drags the paint; each trail point fades out
        vec2 d = p - trail[i].xy * asp; float k = exp(-dot(d, d) / .03) * life[i];
        p -= trail[i].zw * asp * k * ${STIR.toFixed(1)} * 6.;
      }
      vec2 q = p * ${SCALE.toFixed(2)} * 1.6;
      vec2 w = vec2(fbm(q + vec2(0., t * .05)), fbm(q + vec2(5.2, 1.3) - t * .04));
      p += (w - .5) * ${FLOW.toFixed(2)} * .7;
      float a = radians(${ANGLE}.); vec2 dir = vec2(sin(a), cos(a));
      float g = dot(p / asp - .5, dir) * 1.1 + .5;
      vec3 c = ramp(g);
      c *= 1. + ${SILK.toFixed(2)} * .35 * sin((g + w.x) * 14.);               // satin folds
      float r = length((uv - .5) * asp);                                      // intro: colours bloom out from the middle
      c = mix(col[0], c, smoothstep(intro * 1.4, intro * 1.4 - .5, r));
      c += (h(floor(gl_FragCoord.xy / ${GRAIN_PX.toFixed(1)}) + frame) - .5) * ${(GRAIN * 2).toFixed(2)};  // film grain
      gl_FragColor = vec4(c, 1.);
    }`;

  const hex = (s) => [1, 3, 5].map((i) => parseInt(s.slice(i, i + 2), 16) / 255);

  for (const cv of document.querySelectorAll("canvas[data-grainient]")) {
    const gl = cv.getContext("webgl", {antialias: false, alpha: false});
    if (!gl) continue;  // the CSS fallback gradient behind the canvas stays
    const sh = (type, src) => { const o = gl.createShader(type); gl.shaderSource(o, src); gl.compileShader(o); return o; };
    const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(pr); gl.useProgram(pr);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(pr, "p"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const U = (name) => gl.getUniformLocation(pr, name);
    gl.uniform3fv(U("col"), new Float32Array(COLORS.flatMap(hex)));
    const size = () => { const d = Math.min(1.5, devicePixelRatio || 1), r = cv.getBoundingClientRect(); cv.width = r.width * d; cv.height = r.height * d; gl.viewport(0, 0, cv.width, cv.height); };
    new ResizeObserver(size).observe(cv); size();

    // cursor trail: last positions with their velocity, in 0..1 canvas space (y up)
    const trail = new Float32Array(TRAIL * 4), life = new Float32Array(TRAIL); let head = 0, last = null;
    const host = cv.parentElement;
    host.addEventListener("pointermove", (e) => {
      const r = cv.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = 1 - (e.clientY - r.top) / r.height;
      if (last) { trail.set([x, y, (x - last.x), (y - last.y)], head * 4); life[head] = 1; head = (head + 1) % TRAIL; }
      last = {x, y};
    }, {passive: true});
    host.addEventListener("pointerleave", () => { last = null; });

    let vis = true, frame = 0, t0 = performance.now();
    new IntersectionObserver(([e]) => { vis = e.isIntersecting; }).observe(cv);
    const draw = (now) => {
      const t = (now - t0) / 1000;
      gl.uniform2f(U("res"), cv.width, cv.height); gl.uniform1f(U("t"), still ? 0 : t * SPEED);
      gl.uniform1f(U("intro"), still ? 1 : Math.min(1, t / 1.6)); gl.uniform1f(U("frame"), still ? 0 : frame++ % 64);
      for (let i = 0; i < TRAIL; i++) life[i] *= .94;  // the trail settles back
      gl.uniform4fv(U("trail"), trail); gl.uniform1fv(U("life"), life);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };
    const loop = (now) => { if (vis) draw(now); requestAnimationFrame(loop); };
    if (still) { draw(performance.now()); host.addEventListener("pointermove", () => draw(performance.now())); } else requestAnimationFrame(loop);
  }
})();
