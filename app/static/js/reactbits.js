/*!
 * Vanilla-JS ports of four React Bits components, for this Flask/Jinja site (no React build step).
 *   BlurText   - text animation  (ported onto GSAP instead of motion/react)
 *   LightRays  - WebGL2 background (shader and render loop from React Bits; see note in FRAGMENT)
 *   CountUp    - number counter   (count mode, ported onto GSAP)
 *   StarBorder - orbiting light on a button border (canvas logic from React Bits)
 *
 * React Bits © David Haz — MIT + Commons Clause. https://github.com/DavidHDev/react-bits
 * Needs window.gsap. Every component honours prefers-reduced-motion.
 */
(() => {
  'use strict';

  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const reducedQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  const prefersReduced = () => reducedQuery.matches;

  /* ------------------------------------------------------------------ BlurText */
  // Splits the *existing* markup of an element into words (keeping <em>, <br>, spacing)
  // so the copy is never rewritten, then animates each word: blur -> sharp, drifting in.
  function BlurText(el, opts = {}) {
    const o = Object.assign({
      delay: 0.11, stepDuration: 0.4, blur: 9, distance: 24, direction: 'top', onComplete: null
    }, opts);

    const pieces = [];
    const spoken = [];
    const walk = node => {
      Array.from(node.childNodes).forEach(child => {
        if (child.nodeType === 3) {
          const frag = document.createDocumentFragment();
          child.nodeValue.split(/(\s+)/).forEach(part => {
            if (!part) return;
            if (/^\s+$/.test(part)) { frag.appendChild(document.createTextNode(part)); return; }
            const span = document.createElement('span');
            span.className = 'rb-piece';
            span.setAttribute('aria-hidden', 'true');
            span.textContent = part;
            frag.appendChild(span);
            pieces.push(span);
          });
          spoken.push(child.nodeValue);
          child.replaceWith(frag);
        } else if (child.nodeName === 'BR') {
          spoken.push(' ');
        } else if (child.nodeType === 1) {
          walk(child);
        }
      });
    };
    walk(el);

    // Screen readers get one clean copy of the text; the split pieces are hidden from them.
    const sr = document.createElement('span');
    sr.className = 'rb-sr';
    sr.textContent = spoken.join('').replace(/\s+/g, ' ').trim();
    el.prepend(sr);

    const sign = o.direction === 'bottom' ? 1 : -1;
    const from = { filter: `blur(${o.blur}px)`, opacity: 0, y: sign * o.distance };

    const api = {
      el, pieces,
      prepare() { if (!prefersReduced()) gsap.set(pieces, from); },
      play() {
        if (prefersReduced() || !pieces.length) { o.onComplete && o.onComplete(); return null; }
        const tl = gsap.timeline({
          onComplete: () => { gsap.set(pieces, { clearProps: 'filter,opacity,transform' }); o.onComplete && o.onComplete(); }
        });
        pieces.forEach((p, i) => {
          tl.fromTo(p, from, {
            keyframes: [
              { filter: `blur(${o.blur / 2}px)`, opacity: 0.55, y: -sign * o.distance * 0.1, duration: o.stepDuration, ease: 'power1.out' },
              { filter: 'blur(0px)', opacity: 1, y: 0, duration: o.stepDuration, ease: 'power3.out' }
            ]
          }, i * o.delay);
        });
        return tl;
      }
    };
    api.prepare();
    return api;
  }

  /* ------------------------------------------------------------------ CountUp */
  // Counts an element's own number up from `from` to its current value. Final text is
  // restored exactly as authored (separators/decimals are inferred from it).
  function CountUp(el, opts = {}) {
    const o = Object.assign({ from: 0, duration: 1.8, delay: 0, ease: 'power3.out', start: 'top 92%' }, opts);
    const raw = el.textContent.trim();
    const match = raw.match(/^([^\d-]*)(-?[\d,]*\.?\d+)(.*)$/);
    if (!match) return null;
    const [, prefix, numText, suffix] = match;
    const grouped = numText.includes(',');
    const decimals = (numText.split('.')[1] || '').length;
    const target = parseFloat(numText.replace(/,/g, ''));
    if (!isFinite(target)) return null;

    const fmt = v => {
      const s = v.toFixed(decimals);
      if (!grouped) return prefix + s + suffix;
      const [i, f] = s.split('.');
      return prefix + i.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (f ? '.' + f : '') + suffix;
    };

    // Accessible final value + aria-hidden animated copy.
    const live = document.createElement('span');
    live.setAttribute('aria-hidden', 'true');
    live.style.fontVariantNumeric = 'tabular-nums';
    const sr = document.createElement('span');
    sr.className = 'rb-sr';
    sr.textContent = raw;
    el.textContent = '';
    el.append(sr, live);
    live.textContent = fmt(prefersReduced() ? target : o.from);

    if (prefersReduced()) return { el };

    const state = { v: o.from };
    const play = () => gsap.to(state, {
      v: target, duration: o.duration, delay: o.delay, ease: o.ease,
      onUpdate: () => { live.textContent = fmt(state.v); },
      onComplete: () => { live.textContent = fmt(target); }
    });
    if (window.ScrollTrigger) {
      ScrollTrigger.create({ trigger: el, start: o.start, once: true, onEnter: play });
    } else play();
    return { el };
  }

  /* ---------------------------------------------------------------- LightRays */
  const MAX_PULSES = 4;
  const ORIGINS = {
    'top-left': { anchor: [0, -0.2], dir: [0, 1] },
    'top-center': { anchor: [0.5, -0.2], dir: [0, 1] },
    'top-right': { anchor: [1, -0.2], dir: [0, 1] },
    left: { anchor: [-0.2, 0.5], dir: [1, 0] },
    right: { anchor: [1.2, 0.5], dir: [-1, 0] },
    'bottom-left': { anchor: [0, 1.2], dir: [0, -1] },
    'bottom-center': { anchor: [0.5, 1.2], dir: [0, -1] },
    'bottom-right': { anchor: [1, 1.2], dir: [0, -1] }
  };
  const VERTEX = `#version 300 es
const vec2 corners[3] = vec2[3](vec2(-1.0, -1.0), vec2(3.0, -1.0), vec2(-1.0, 3.0));
void main() { gl_Position = vec4(corners[gl_VertexID], 0.0, 1.0); }`;

  // Identical to React Bits' shader except the `uLight` (light-background) branch at the end:
  // upstream re-derives a saturated ink colour from the hue; here the rays are tinted with the
  // supplied colour itself, so they stay exactly on the site's palette.
  const FRAGMENT = `#version 300 es
precision highp float;
uniform vec2 uResolution; uniform float uScale; uniform float uTime;
uniform vec2 uSource; uniform vec2 uAim; uniform float uReach; uniform vec3 uColor;
uniform float uSpread; uniform float uLength; uniform float uFade; uniform float uSaturation;
uniform float uPulsating; uniform float uNoise; uniform float uDistortion; uniform float uDensity;
uniform float uSharpness; uniform float uGlow; uniform float uHaze; uniform float uAtmosphere;
uniform float uIntensity; uniform vec4 uShadow; uniform vec4 uPulses[${MAX_PULSES}];
uniform vec2 uIntro; uniform float uLight; uniform float uOpacity;
out vec4 fragColor;
float hash(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float valueNoise(vec2 p){
  vec2 i = floor(p); vec2 f = p - i;
  vec2 w = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
  return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), w.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), w.x), w.y);
}
float shape(float strength, float width){
  float edge = max(mix(0.5, 0.08, uSharpness), width);
  return mix(strength, smoothstep(0.62 - edge, 0.62 + edge, strength), uSharpness);
}
void main(){
  vec2 coord = vec2(gl_FragCoord.x, uResolution.y - gl_FragCoord.y) / uScale;
  vec2 delta = coord - uSource;
  float distance = length(delta);
  vec2 dir = delta / max(distance, 1e-4);
  float cosAngle = dot(dir, uAim);
  float angle = cosAngle + uDistortion * sin(uTime * 2.0 + distance * 0.02) * 0.2;
  float slope = fwidth(angle);
  float depth = distance / uReach;
  float source = exp(-depth * depth * 9.0) * 0.9 + exp(-depth * 3.2) * 0.25;
  float glowLight = uGlow * source * smoothstep(-0.2, 0.6, cosAngle);
  float spread = pow(max(angle, 0.0), 1.0 / uSpread);
  float lengthFalloff = clamp(1.0 - distance / (uReach * uLength), 0.0, 1.0);
  float fadeFalloff = clamp(1.0 - distance / (uReach * uFade), 0.5, 1.0);
  float envelope = spread * lengthFalloff * fadeFalloff;
  float reveal = uIntensity * uIntro.y * (1.0 - smoothstep(uIntro.x - 0.35, uIntro.x, depth));
  if ((envelope * 1.6 + glowLight) * reveal < 0.0015) { fragColor = vec4(0.0); return; }
  float phaseA = angle * 36.2214 * uDensity + uTime * 1.5;
  float phaseB = -angle * 21.11349 * uDensity + uTime * 1.5;
  float phaseC = angle * 22.3991 * uDensity + uTime * 1.1;
  float phaseD = -angle * 18.0234 * uDensity + uTime * 1.1;
  float strengthA = clamp(0.75 + 0.15 * sin(phaseA) + 0.2 * cos(phaseB), 0.0, 1.0);
  float strengthB = clamp(0.75 + 0.15 * sin(phaseC) + 0.2 * cos(phaseD), 0.0, 1.0);
  float widthA = abs(0.15 * 36.2214 * cos(phaseA) + 0.2 * 21.11349 * sin(phaseB)) * uDensity * slope;
  float widthB = abs(0.15 * 22.3991 * cos(phaseC) + 0.2 * 18.0234 * sin(phaseD)) * uDensity * slope;
  float pulseA = uPulsating > 0.5 ? 0.8 + 0.2 * sin(uTime * 4.5) : 1.0;
  float pulseB = uPulsating > 0.5 ? 0.8 + 0.2 * sin(uTime * 3.3) : 1.0;
  float rayLight = envelope * (0.5 * shape(strengthA, widthA) * pulseA + 0.4 * shape(strengthB, widthB) * pulseB);
  if (uHaze > 0.0) {
    float around = atan(uAim.x * dir.y - uAim.y * dir.x, cosAngle);
    vec2 drift = vec2(around * 2.2 + uTime * 0.035, depth * 2.6 - uTime * 0.11);
    float fog = 0.65 * valueNoise(drift * vec2(3.0, 1.0)) + 0.35 * valueNoise(drift * vec2(7.0, 2.3) + 4.1);
    rayLight *= mix(1.0, 0.25 + 1.2 * fog, uHaze);
  }
  if (uShadow.z > 0.0) {
    vec2 toCursor = uShadow.xy - uSource;
    float cursorDistance = length(toCursor);
    float along = dot(delta, toCursor) / max(cursorDistance * cursorDistance, 1e-4);
    float side = abs(delta.x * toCursor.y - delta.y * toCursor.x) / max(cursorDistance, 1e-4);
    float trail = max(along - 1.0, 0.0);
    float width = uShadow.w * along + 0.22 * trail * cursorDistance;
    float behind = smoothstep(0.97, 1.25, along) * exp(-trail * 1.1);
    float shade = (1.0 - smoothstep(width * 0.3, width * 1.6, side)) * behind;
    rayLight *= 1.0 - uShadow.z * 0.62 * shade;
  }
  float boost = 0.0;
  for (int i = 0; i < ${MAX_PULSES}; i++) {
    vec4 wave = uPulses[i];
    if (wave.z <= 0.0) continue;
    float x = (depth - wave.x) / wave.y;
    boost += wave.z * exp(-x * x);
  }
  float light = (rayLight * (1.0 + boost) + glowLight) * reveal;
  if (uNoise > 0.0) {
    float n = fract(sin(dot(coord * 0.02 + uTime * 0.1, vec2(12.9898, 78.233))) * 43758.5453123);
    light *= 1.0 - uNoise + uNoise * n;
  }
  float near = clamp(1.2 - distance / (uResolution.y / uScale), 0.0, 1.0);
  vec3 tint = mix(vec3(0.9), vec3(0.1, 0.3, 0.5) + near * vec3(0.8, 0.6, 0.5), uAtmosphere);
  float gray = dot(tint, vec3(0.299, 0.587, 0.114));
  vec3 hue = max(mix(vec3(gray), tint, uSaturation), 0.0) * uColor;
  float grain = (fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) - 0.5) / 255.0;
  if (uLight > 0.5) {
    float energy = max(hue.r, max(hue.g, hue.b)) * light;
    vec3 ink = uColor * (1.0 - 0.1 * smoothstep(0.4, 1.2, energy));
    float density = clamp(0.82 * (1.0 - exp(-1.5 * energy * energy)) * uOpacity + grain, 0.0, 1.0);
    fragColor = vec4(ink * density, density);
    return;
  }
  float level = light < 0.75 ? light : 0.75 + 0.25 * (1.0 - exp(-(light - 0.75) / 0.25));
  float top = max(hue.r, max(hue.g, hue.b));
  hue = mix(hue, vec3(top), smoothstep(0.8, 1.0, level) * 0.45);
  vec3 shown = clamp(hue * level, 0.0, 1.0) * level;
  fragColor = vec4(clamp(shown + grain, 0.0, level) * uOpacity, level * uOpacity);
}`;

  const parseColor = value => {
    const t = String(value || '').trim();
    const hex = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(t);
    if (!hex) return [1, 1, 1];
    const full = hex[1].length === 3 ? hex[1].replace(/./g, d => d + d) : hex[1];
    return [0, 2, 4].map(i => parseInt(full.slice(i, i + 2), 16) / 255);
  };
  const smoother = t => { const x = clamp(t, 0, 1); return x * x * x * (x * (x * 6 - 15) + 10); };

  function LightRays(container, opts = {}) {
    const reduced = prefersReduced();
    const s = Object.assign({
      raysOrigin: 'top-center', raysColor: '#ffffff', raysSpeed: 1, lightSpread: 0.5, rayLength: 3,
      rayDensity: 1, tilt: 0, raySharpness: 0.35, glow: 0.6, haze: 0.25, atmosphere: 1, intensity: 1,
      pulsating: false, fadeDistance: 1, saturation: 1, followMouse: true, mouseInfluence: 0.1,
      noiseAmount: 0, distortion: 0, intro: true, lightMode: false, opacity: 1, maxDevicePixelRatio: 2
    }, opts);
    // Reduced motion: one still frame — no drift, no intro, no pointer tracking.
    if (reduced) Object.assign(s, { raysSpeed: 0, intro: false, followMouse: false });

    const canvas = document.createElement('canvas');
    canvas.className = 'light-rays__canvas';
    container.appendChild(canvas);
    const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false });
    if (!gl) { canvas.remove(); return null; }

    const compile = (type, src) => {
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src); gl.compileShader(sh);
      if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) { console.error(gl.getShaderInfoLog(sh)); return null; }
      return sh;
    };
    const vs = compile(gl.VERTEX_SHADER, VERTEX), fs = compile(gl.FRAGMENT_SHADER, FRAGMENT);
    if (!vs || !fs) { canvas.remove(); return null; }
    const program = gl.createProgram();
    gl.attachShader(program, vs); gl.attachShader(program, fs); gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) { console.error(gl.getProgramInfoLog(program)); canvas.remove(); return null; }
    const u = {};
    for (let i = 0, n = gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); i < n; i++) {
      const info = gl.getActiveUniform(program, i);
      u[info.name.replace(/\[0\]$/, '')] = gl.getUniformLocation(program, info.name);
    }

    const origin = ORIGINS[s.raysOrigin] || ORIGINS['top-center'];
    const color = parseColor(s.raysColor);
    const tilt = (clamp(s.tilt, -90, 90) * Math.PI) / 180;
    const vao = gl.createVertexArray();
    const size = { w: 1, h: 1, ratio: 1 };
    const pointer = { x: 0.5, y: 0.5, seen: false };
    const aim = { x: 0.5, y: 0.5 };
    const pulseData = new Float32Array(MAX_PULSES * 4);
    let time = 0, opening = s.intro ? 0 : 1, raf = 0, last = 0, visible = true, pageVisible = !document.hidden, lost = false;

    const resize = () => {
      const r = container.getBoundingClientRect();
      const cw = Math.max(1, r.width), ch = Math.max(1, r.height);
      const detail = s.rayDensity * (0.35 + 0.65 * s.raySharpness);
      const sampling = clamp(0.35 + 0.3 * detail, 0.5, 2);
      const ratio = Math.min(window.devicePixelRatio || 1, s.maxDevicePixelRatio, sampling, Math.sqrt(2.4e6 / (cw * ch)));
      const w = Math.max(1, Math.round(cw * ratio)), h = Math.max(1, Math.round(ch * ratio));
      if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
      size.w = cw; size.h = ch; size.ratio = w / cw;
    };

    const frame = now => {
      raf = 0;
      if (lost) return;
      const dt = clamp((now - last) / 1000 || 0, 0, 0.05);
      last = Math.max(last, now);
      time += dt * s.raysSpeed;
      if (opening < 1) opening = Math.min(1, opening + dt / 1.8);

      const steer = 1 - Math.exp(-dt / 0.2);
      const ax = s.followMouse && pointer.seen ? pointer.x : 0.5;
      const ay = s.followMouse && pointer.seen ? pointer.y : 0.5;
      aim.x += (ax - aim.x) * steer; aim.y += (ay - aim.y) * steer;

      const sx = origin.anchor[0] * size.w, sy = origin.anchor[1] * size.h;
      const cos = Math.cos(tilt), sin = Math.sin(tilt);
      let dx = origin.dir[0] * cos - origin.dir[1] * sin, dy = origin.dir[0] * sin + origin.dir[1] * cos;
      if (s.followMouse && s.mouseInfluence > 0) {
        const mx = aim.x * size.w - sx, my = aim.y * size.h - sy, ml = Math.hypot(mx, my) || 1;
        const bx = dx + (mx / ml - dx) * s.mouseInfluence, by = dy + (my / ml - dy) * s.mouseInfluence, bl = Math.hypot(bx, by) || 1;
        dx = bx / bl; dy = by / bl;
      }
      const eased = 1 - Math.pow(1 - opening, 3);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.useProgram(program); gl.bindVertexArray(vao);
      gl.uniform2f(u.uResolution, canvas.width, canvas.height);
      gl.uniform1f(u.uScale, size.ratio);
      gl.uniform1f(u.uTime, time);
      gl.uniform2f(u.uSource, sx, sy);
      gl.uniform2f(u.uAim, dx, dy);
      gl.uniform1f(u.uReach, Math.max(size.w, size.h));
      gl.uniform3f(u.uColor, color[0], color[1], color[2]);
      gl.uniform1f(u.uSpread, Math.max(0.001, s.lightSpread));
      gl.uniform1f(u.uLength, Math.max(0.01, s.rayLength));
      gl.uniform1f(u.uFade, Math.max(0.01, s.fadeDistance));
      gl.uniform1f(u.uSaturation, Math.max(0, s.saturation));
      gl.uniform1f(u.uPulsating, s.pulsating ? 1 : 0);
      gl.uniform1f(u.uNoise, clamp(s.noiseAmount, 0, 1));
      gl.uniform1f(u.uDistortion, s.distortion);
      gl.uniform1f(u.uDensity, clamp(s.rayDensity, 0.1, 6));
      gl.uniform1f(u.uSharpness, clamp(s.raySharpness, 0, 1));
      gl.uniform1f(u.uGlow, Math.max(0, s.glow));
      gl.uniform1f(u.uHaze, clamp(s.haze, 0, 1));
      gl.uniform1f(u.uAtmosphere, clamp(s.atmosphere, 0, 1));
      gl.uniform1f(u.uIntensity, Math.max(0, s.intensity));
      gl.uniform4f(u.uShadow, 0, 0, 0, 16);            // cursor shadow disabled (calmer)
      gl.uniform4fv(u.uPulses, pulseData);              // click pulses disabled
      gl.uniform2f(u.uIntro, eased * 2.6, smoother(opening / 0.5));
      gl.uniform1f(u.uLight, s.lightMode ? 1 : 0);
      gl.uniform1f(u.uOpacity, clamp(s.opacity, 0, 1));
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      const settling = Math.abs(aim.x - ax) > 1e-4 || Math.abs(aim.y - ay) > 1e-4;
      if ((s.raysSpeed > 0 || opening < 1 || settling) && visible && pageVisible) raf = requestAnimationFrame(frame);
    };
    const wake = () => { if (raf || lost || !visible || !pageVisible) return; last = performance.now(); raf = requestAnimationFrame(frame); };

    const onMove = e => {
      const r = container.getBoundingClientRect();
      pointer.x = (e.clientX - r.left) / Math.max(1, r.width);
      pointer.y = (e.clientY - r.top) / Math.max(1, r.height);
      pointer.seen = true; wake();
    };
    if (s.followMouse) window.addEventListener('pointermove', onMove, { passive: true });
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); lost = true; cancelAnimationFrame(raf); });
    new ResizeObserver(() => { resize(); wake(); }).observe(container);
    new IntersectionObserver(en => { visible = en.some(x => x.isIntersecting); wake(); }).observe(container);
    document.addEventListener('visibilitychange', () => { pageVisible = !document.hidden; wake(); });
    resize(); wake();
    return { canvas };
  }

  /* --------------------------------------------------------------- StarBorder */
  const BLEED = 48, LAP = 0.9, TAU = Math.PI * 2, WHITE = [255, 255, 255];
  const wrap = (v, t) => ((v % t) + t) % t;
  const easeLap = t => (t < 0.5 ? 4 * t * t * t : 1 - (2 - 2 * t) ** 3 / 2);
  const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  const rgba = (c, a) => `rgba(${Math.round(c[0])}, ${Math.round(c[1])}, ${Math.round(c[2])}, ${clamp(a, 0, 1).toFixed(3)})`;
  let colorCtx = null;
  const toRgb = color => {
    colorCtx = colorCtx || document.createElement('canvas').getContext('2d');
    colorCtx.fillStyle = '#000000'; colorCtx.fillStyle = color;
    const v = String(colorCtx.fillStyle);
    if (v.startsWith('#')) { const h = parseInt(v.slice(1, 7), 16); return [(h >> 16) & 255, (h >> 8) & 255, h & 255]; }
    const p = v.match(/[\d.]+/g); return p ? [+p[0], +p[1], +p[2]] : WHITE;
  };
  const outline = (w, h, radius) => {
    const r = Math.max(0, Math.min(radius, w / 2, h / 2)), arc = (Math.PI * r) / 2;
    const across = Math.max(0, w - 2 * r), down = Math.max(0, h - 2 * r);
    const segments = [
      { length: across, x: r, y: 0, dx: 1, dy: 0, angle: null }, { length: arc, x: w - r, y: r, dx: 0, dy: 0, angle: -Math.PI / 2 },
      { length: down, x: w, y: r, dx: 0, dy: 1, angle: null }, { length: arc, x: w - r, y: h - r, dx: 0, dy: 0, angle: 0 },
      { length: across, x: w - r, y: h, dx: -1, dy: 0, angle: null }, { length: arc, x: r, y: h - r, dx: 0, dy: 0, angle: Math.PI / 2 },
      { length: down, x: 0, y: h - r, dx: 0, dy: -1, angle: null }, { length: arc, x: r, y: r, dx: 0, dy: 0, angle: Math.PI }
    ];
    return { r, segments, total: Math.max(1, segments.reduce((t, sg) => t + sg.length, 0)) };
  };
  const pointAt = (shape, distance, pt) => {
    let s = wrap(distance, shape.total);
    for (const sg of shape.segments) {
      if (sg.length > 0 && s <= sg.length) {
        if (sg.angle === null) { pt.x = sg.x + sg.dx * s; pt.y = sg.y + sg.dy * s; pt.nx = sg.dy; pt.ny = -sg.dx; }
        else { const a = sg.angle + s / shape.r; pt.nx = Math.cos(a); pt.ny = Math.sin(a); pt.x = sg.x + pt.nx * shape.r; pt.y = sg.y + pt.ny * shape.r; }
        return pt;
      }
      s -= sg.length;
    }
    return pt;
  };
  const project = (shape, px, py) => {
    let best = Infinity, found = 0, offset = 0;
    shape.segments.forEach(sg => {
      if (sg.length > 0) {
        let s = 0, x = 0, y = 0;
        if (sg.angle === null) { s = clamp((px - sg.x) * sg.dx + (py - sg.y) * sg.dy, 0, sg.length); x = sg.x + sg.dx * s; y = sg.y + sg.dy * s; }
        else {
          let a = wrap(Math.atan2(py - sg.y, px - sg.x) - sg.angle, TAU);
          if (a > Math.PI / 2) a = a > Math.PI * 1.25 ? 0 : Math.PI / 2;
          s = a * shape.r; x = sg.x + Math.cos(sg.angle + a) * shape.r; y = sg.y + Math.sin(sg.angle + a) * shape.r;
        }
        const d = (px - x) ** 2 + (py - y) ** 2;
        if (d < best) { best = d; found = offset + s; }
      }
      offset += sg.length;
    });
    return found;
  };

  // Enhances an existing <a>/<button>: keeps its own background, padding and text colour,
  // and adds the orbiting light on top of its border.
  function StarBorder(root, opts = {}) {
    const reduce = prefersReduced();
    const base = Object.assign({
      color: '#ffffff', trailColor: null, duration: 4.5, thickness: 1, radius: 2, trailLength: 0.3,
      stars: 1, glow: 0.5, sparkle: false, direction: 1, hover: 'lap', clickPulse: true, light: false
    }, opts);
    base.trailColor = base.trailColor || base.color;

    root.classList.add('star-border');
    const canvas = document.createElement('canvas');
    canvas.className = 'star-border__light';
    canvas.setAttribute('aria-hidden', 'true');
    root.prepend(canvas);
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;

    const pt = { x: 0, y: 0, nx: 0, ny: -1 };
    const st = { width: 0, height: 0, dpr: 1, phase: 0, velocity: 0, motion: 0, lap: -1, time: 0, reveal: 1, boost: 0, flash: 0, emit: 0, hovered: false, focused: false, visible: true };
    const pulses = [], dust = [];
    const colors = { head: toRgb(base.color), tail: toRgb(base.trailColor) };
    let raf = 0, last = performance.now(), resizePending = false;

    const measure = () => {
      st.width = root.offsetWidth; st.height = root.offsetHeight; st.dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.max(1, Math.round((st.width + BLEED * 2) * st.dpr));
      canvas.height = Math.max(1, Math.round((st.height + BLEED * 2) * st.dpr));
    };
    const shapeFor = () => outline(Math.max(1, st.width - base.thickness), Math.max(1, st.height - base.thickness), base.radius - base.thickness / 2);
    const stroke = (x1, y1, x2, y2, w, style) => { ctx.lineWidth = w; ctx.strokeStyle = style; ctx.beginPath(); ctx.moveTo(x1, y1); ctx.lineTo(x2, y2); ctx.stroke(); };

    const drawTrail = (s, shape, head, length, sign, intensity, tip = true) => {
      if (length < 0.5 || intensity <= 0) return;
      const steps = clamp(Math.ceil(length / 2), 2, 90);
      pointAt(shape, head, pt);
      let px = pt.x, py = pt.y;
      for (let i = 1; i <= steps; i++) {
        pointAt(shape, head - sign * length * (i / steps), pt);
        const u0 = 1 - (i - 0.5) / steps, fade = u0 * u0 * intensity;
        let tone = mix(colors.tail, colors.head, u0);
        if (!s.light) tone = mix(tone, WHITE, u0 ** 6 * 0.65);
        ctx.lineCap = tip && i === 1 ? 'round' : 'butt';
        stroke(px, py, pt.x, pt.y, 2 + 6 * s.glow, rgba(tone, fade * (s.light ? 0.1 : 0.2) * s.glow));
        stroke(px, py, pt.x, pt.y, s.thickness, rgba(tone, fade));
        px = pt.x; py = pt.y;
      }
    };
    const drawHead = (s, x, y, intensity) => {
      if (intensity <= 0) return;
      const tone = colors.head, reach = (12 + 40 * s.glow) * (s.light ? 0.6 : 1);
      const bloom = ctx.createRadialGradient(x, y, 0, x, y, reach), k = (s.light ? 0.08 : 0.4) * s.glow * intensity;
      bloom.addColorStop(0, rgba(tone, k)); bloom.addColorStop(0.2, rgba(tone, k * 0.4)); bloom.addColorStop(0.5, rgba(tone, k * 0.1)); bloom.addColorStop(1, rgba(tone, 0));
      ctx.fillStyle = bloom; ctx.fillRect(x - reach, y - reach, reach * 2, reach * 2);
    };

    const draw = (s, shape) => {
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, canvas.width, canvas.height);
      if (st.width < 2 || st.height < 2) return;
      const off = (BLEED + s.thickness / 2) * st.dpr;
      ctx.setTransform(st.dpr, 0, 0, st.dpr, off, off);
      ctx.globalCompositeOperation = s.light ? 'source-over' : 'lighter';
      ctx.lineCap = 'butt';
      const total = shape.total, spacing = total / s.stars, speed = Math.abs(st.motion), sign = st.motion >= 0 ? 1 : -1;
      const length = Math.min(speed * s.trailLength * s.duration, spacing * 0.92, total * 0.6);
      const intensity = st.reveal * (1 + 0.4 * st.boost + 0.6 * st.flash);
      const ring = st.flash * (s.light ? 0.18 : 0.32);
      if (ring > 0.005) {
        ctx.lineWidth = s.thickness + 2 * s.glow; ctx.strokeStyle = rgba(colors.head, ring); ctx.beginPath();
        ctx.roundRect(0, 0, Math.max(1, st.width - s.thickness), Math.max(1, st.height - s.thickness), Math.max(0, shape.r)); ctx.stroke();
      }
      const still = clamp(1 - speed / Math.max(1, (total / s.duration) * 0.6), 0, 1) * Math.min(1, intensity);
      const rest = (10 + 14 * s.glow + s.thickness * 2) * still;
      for (let i = 0; i < s.stars; i++) {
        const head = st.phase + i * spacing;
        drawTrail(s, shape, head, length, sign, Math.min(1, intensity));
        if (still > 0.01) { drawTrail(s, shape, head, rest, 1, still, false); drawTrail(s, shape, head, rest, -1, still, false); }
      }
      pulses.forEach(p => {
        const prog = p.age / 0.65, fade = (1 - prog) ** 2, travel = (total / 2) * (1 - (1 - Math.min(1, p.age / 0.5)) ** 2), tail = Math.min(travel, total * 0.16);
        [1, -1].forEach(way => { const front = p.origin + way * travel; drawTrail(s, shape, front, tail, way, fade); pointAt(shape, front, pt); drawHead(s, pt.x, pt.y, fade * 0.8); });
      });
      for (let i = 0; i < s.stars; i++) { pointAt(shape, st.phase + i * spacing, pt); drawHead(s, pt.x, pt.y, Math.min(1.3, intensity)); }
    };

    const frame = now => {
      raf = 0;
      if (resizePending) { resizePending = false; measure(); }
      const dt = Math.min(0.05, Math.max(0.001, (now - last) / 1000)); last = now; st.time += dt;
      const shape = shapeFor(), total = shape.total, engaged = st.hovered || st.focused;
      const cruise = reduce ? 0 : (base.direction * total) / base.duration;
      st.boost += ((base.hover === 'brighten' && engaged ? 1 : 0) - st.boost) * (1 - Math.exp(-dt / 0.3));
      st.flash *= Math.exp(-dt / 0.22);
      st.velocity += (cruise - st.velocity) * (1 - Math.exp(-dt / 0.45));
      let extra = 0;
      if (st.lap >= 0) {
        const before = easeLap(Math.min(1, st.lap / LAP)); st.lap += dt;
        extra = (easeLap(Math.min(1, st.lap / LAP)) - before) * total * base.direction;
        if (st.lap >= LAP) st.lap = -1;
      }
      st.motion = st.velocity + extra / dt;
      st.phase = wrap(st.phase + st.velocity * dt + extra, total);
      for (let i = pulses.length - 1; i >= 0; i--) { pulses[i].age += dt; if (pulses[i].age >= 0.65) pulses.splice(i, 1); }
      draw(base, shape);
      const moving = Math.abs(st.motion) > 0.05 || cruise !== 0 || st.lap >= 0;
      if (st.visible && (moving || st.flash > 0.01 || pulses.length || st.hovered)) raf = requestAnimationFrame(frame);
    };
    const wake = () => { if (raf || !st.visible) return; last = performance.now(); raf = requestAnimationFrame(frame); };
    const local = e => { const r = root.getBoundingClientRect(); return [(e.clientX - r.left) * (r.width ? st.width / r.width : 1), (e.clientY - r.top) * (r.height ? st.height / r.height : 1)]; };
    const pulse = origin => { if (!base.clickPulse || reduce) return; pulses.push({ origin, age: 0 }); if (pulses.length > 4) pulses.shift(); st.flash = 1; wake(); };

    root.addEventListener('pointerenter', () => { st.hovered = true; if (base.hover === 'lap' && st.lap < 0 && !reduce) st.lap = 0; wake(); });
    root.addEventListener('pointerleave', () => { st.hovered = false; wake(); });
    root.addEventListener('pointerdown', e => { if (e.button !== 0 && e.pointerType === 'mouse') return; const [x, y] = local(e); pulse(project(shapeFor(), x - base.thickness / 2, y - base.thickness / 2)); });
    root.addEventListener('focus', () => { st.focused = root.matches(':focus-visible'); if (st.focused && base.hover === 'lap' && st.lap < 0 && !reduce) st.lap = 0; wake(); });
    root.addEventListener('blur', () => { st.focused = false; wake(); });
    new ResizeObserver(() => { resizePending = true; wake(); }).observe(root);
    new IntersectionObserver(en => { st.visible = en.some(x => x.isIntersecting); if (st.visible) wake(); }).observe(root);
    measure(); wake();
    return { root };
  }

  window.ReactBits = { BlurText, CountUp, LightRays, StarBorder };
})();
