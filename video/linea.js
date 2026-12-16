// Línea de tiempo del video: window.render(t) dibuja el cuadro del segundo t (determinista, sin reloj).
import * as THREE from "three";
import {EffectComposer} from "three/addons/postprocessing/EffectComposer.js";
import {RenderPass} from "three/addons/postprocessing/RenderPass.js";
import {ShaderPass} from "three/addons/postprocessing/ShaderPass.js";
import {OutputPass} from "three/addons/postprocessing/OutputPass.js";
import {crearMundo, SALA, asiento, PUERTA, CAMARAS} from "./mundo.js";

const W = 1920, H = 1080;
const T = await (await fetch("/salida/tiempos.json")).json();
const F = Object.fromEntries(T.frases.map(f => [f.id, f])), total = T.total;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mezcla = (a, b, k) => a + (b - a) * k;
const suave = k => k * k * (3 - 2 * k), salida = k => 1 - Math.pow(1 - clamp(k), 3);
const cuantizar = (t, fps = 15) => Math.floor(t * fps + 1e-6) / fps; // los personajes se mueven "a doses": 15 dibujos por segundo; la cámara va fluida

const renderer = new THREE.WebGLRenderer({canvas: document.getElementById("gl"), antialias: false, preserveDrawingBuffer: true});
renderer.setPixelRatio(1); renderer.setSize(W, H, false); renderer.toneMapping = THREE.NoToneMapping;
const mundo = crearMundo();
const cam = new THREE.PerspectiveCamera(38, W / H, 0.1, 120);
const estilo = new ShaderPass({
  uniforms: {tDiffuse: {value: null}, cort: {value: 0}, tiempo: {value: 0}},
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float cort, tiempo; varying vec2 vUv;
    float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    void main(){
      vec2 uv = vUv, d = uv - 0.5; float a = 0.0016;
      vec3 col = vec3(texture2D(tDiffuse, uv + d * a).r, texture2D(tDiffuse, uv).g, texture2D(tDiffuse, uv - d * a).b);
      col *= mix(0.92, 1.0, smoothstep(1.0, 0.4, length(d)));
      col += (h(gl_FragCoord.xy + tiempo) - 0.5) * 0.018;
      float p = uv.x * 0.85 + uv.y * 0.15, hi = cort * 2.3, lo = hi - 1.2;
      if (cort > 0.0 && cort < 1.0 && p > lo && p < hi) col = p > hi - 0.07 ? vec3(0.784, 0.065, 0.074) : vec3(1.0, 0.565, 0.107);
      gl_FragColor = vec4(col, 1.0);
    }`,
});
const pasoRender = new RenderPass(mundo.escena, cam);
const composer = new EffectComposer(renderer, new THREE.WebGLRenderTarget(W, H, {samples: 4, type: THREE.HalfFloatType}));
composer.setSize(W, H); composer.addPass(pasoRender); composer.addPass(estilo); composer.addPass(new OutputPass());

// --- escenas y cortes
const NOMBRES = ["problema", "puerta", "adentro", "pasada", "veedor"];
const CORTES = [F.b1.inicio - 0.25, F.b2.inicio - 0.25, F.b3.inicio - 0.25, F.c1.inicio - 0.25];
const [c0, c1, c2, c3] = CORTES;
const S = asiento(5, 6), B = mundo.sitioB.p, G = PUERTA;
const tSosp = F.a1.inicio + (F.a1.fin - F.a1.inicio) * 0.52, tCel = F.a1.inicio + (F.a1.fin - F.a1.inicio) * 0.78;
const tComp = F.c1.inicio + 2.4, tComp2 = tComp + 1.6;
const ruta = {
  problema: [{t: 0, p: [S.x + 1.3, 1.9, S.z + 3.4], m: [S.x, 1.25, S.z]}, {t: 3.2, p: [0, 19, 15.5], m: [0, 0, 0.8]}, {t: c0, p: [3, 18.5, 14.5], m: [0, 0, 0.8]}],
  puerta: [{t: c0, p: [G.x - 3.5, 2.9, 11], m: [G.x - 3.5, 1.4, 0]}, {t: c1, p: [G.x + 6.5, 2.9, 11], m: [G.x + 6.5, 1.4, 0]}],
  adentro: [{t: c1, p: [-8, 7.5, -10.5], m: [0, 1, 8]}, {t: c2, p: [-3, 6.2, -8.5], m: [0, 1, 9]}],
  pasada: [{t: c2, p: [-8, 17, 15], m: [-5, 0, -1]}, {t: c3, p: [-2, 17.5, 13], m: [-3, 0, -1]}],
  veedor: [{t: c3, p: [0, 13, 25], m: [0, 2.0, 0]}, {t: F.c1.fin - 0.4, p: [0, 12, 20], m: [0, 1.5, 1]}, {t: F.c2.inicio - 0.05, p: [0, 11, 9], m: [B.x, 0, B.z]},
    {t: F.c2.inicio + 0.7, p: [B.x + 1.6, 4.8, B.z + 6.4], m: [B.x, 1.0, B.z]}, {t: F.c2.fin + 0.1, p: [B.x + 1.9, 5.0, B.z + 6.8], m: [B.x, 1.0, B.z]},
    {t: F.c3.inicio + 0.3, p: [0, 15, 24], m: [0, 1.5, 0]}, {t: total, p: [1, 14.5, 23], m: [0, 1.5, 0]}],
};
function camara(t, nombre) {
  const ks = ruta[nombre]; let i = ks.findIndex(k => t < k.t); if (i < 0) return posicionar(ks[ks.length - 1]); if (i === 0) return posicionar(ks[0]);
  const a = ks[i - 1], b = ks[i], k = suave(clamp((t - a.t) / (b.t - a.t)));
  cam.position.set(...a.p.map((v, j) => mezcla(v, b.p[j], k))); cam.lookAt(...a.m.map((v, j) => mezcla(v, b.m[j], k))); cam.updateProjectionMatrix();
}
function posicionar(k) { cam.position.set(...k.p); cam.lookAt(...k.m); cam.updateProjectionMatrix(); }

// --- subtítulos: cada frase se parte en trozos
const trozos = [];
for (const f of T.frases) {
  const partes = f.texto.split(/(?<=\.)\s+/).filter(Boolean), tot = partes.reduce((s, p) => s + p.length, 0);
  let t = f.inicio; for (const p of partes) { const d = (f.fin - f.inicio) * p.length / tot; trozos.push({texto: p, ini: t, fin: t + d}); t += d; }
}
trozos.forEach((z, i) => { const sig = trozos[i + 1]; z.fin = sig && sig.ini - z.fin < 0.8 ? sig.ini : z.fin + 0.35; });
const sub = document.getElementById("sub"), subSpan = sub.firstElementChild;

// --- riel: cada paso suma al anterior
const PASOS = [["Control en la puerta: una sola vez", c0], ["+ Pasada por los asientos", c2], ["+ Veedor", c3]];
const riel = document.getElementById("riel");
const chips = PASOS.map(([txt], i) => { const d = document.createElement("div"); d.className = "paso" + (i === PASOS.length - 1 ? " veedor" : ""); d.innerHTML = `<b>${i + 1}</b>${txt.replace(/^\+ /, "")}`; riel.appendChild(d); return d; });

const salto = (t, b, ancho) => clamp(1 - Math.abs(t - b) / ancho);
async function render(t) {
  await document.fonts.ready;
  const idx = CORTES.filter(c => t >= c).length, escena = NOMBRES[idx], tq = cuantizar(t);
  camara(t, escena);
  const dist = cam.position.length(), ancha = escena === "problema" ? clamp((t - 1.5) / 2.2) : 0;
  const estado = {
    escena, camara: cam,
    sospecha: t < tSosp ? -1 : (escena === "puerta" ? -1 : tq - tSosp),
    celular: t < tCel ? -1 : (escena === "puerta" ? -1 : tq - tCel),
    escalaIcono: escena === "problema" ? 1 + 0.7 * ancha : escena === "adentro" ? 0.8 : escena === "pasada" ? 1.2 : escena === "veedor" ? clamp(dist / 14, 1, 1.5) : 1,
    puerta: escena === "puerta" ? tq - c0 : -1,
    recorrido: escena === "pasada" ? tq - c2 : -1,
    puertaSala: escena === "adentro" ? (tq - c1) / 0.9 : escena === "pasada" ? 1 : -1,
    camaras: escena === "veedor" ? tq - (c3 + 0.3) : -1,
    barrido: escena === "veedor" ? tq - (F.c1.inicio + 1.2) : -1,
    escalaMarcos: clamp(dist / 15, 1, 1.7),
    marcoA: escena === "veedor" ? tq - (tComp2 + 0.25) : -1,
    marcoB: escena === "veedor" ? tq - (F.c2.inicio + 0.1) : -1,
    verdeOp: 1 - 0.5 * clamp((t - (F.c2.inicio - 0.1)) / 0.5),
    comp: null,
  };
  if (escena === "veedor" && t > tComp && t < F.c1.fin + 0.25) estado.comp = {entra: (t - tComp) / 0.35, fase: t < tComp2 ? t - tComp : t - tComp2, igual: t < tComp2, sale: (t - (F.c1.fin - 0.15)) / 0.4};
  mundo.actualizar(tq, estado);
  const cortina = CORTES.map(c => (t - c) / 0.55 + 0.5).find(k => k > 0 && k < 1) ?? 0;
  estilo.uniforms.cort.value = cortina; estilo.uniforms.tiempo.value = tq;
  composer.render();

  // riel de pasos
  chips.forEach((ch, i) => {
    const k = clamp((t - PASOS[i][1] - 0.15) / 0.3), e = salida(k), ultimo = PASOS.filter(p => t >= p[1] + 0.15).length - 1;
    ch.style.opacity = String(e); ch.style.transform = `translateY(${(1 - e) * -30}px) scale(${0.85 + 0.15 * e})`; ch.classList.toggle("activo", i === ultimo && i < PASOS.length - 1);
  });
  // subtítulos
  const z = trozos.find(x => t >= x.ini && t < x.fin);
  if (z) { const e = clamp((t - z.ini) / 0.16); subSpan.textContent = z.texto; sub.style.opacity = String(Math.min(1, e * 1.6) * clamp((z.fin - t) / 0.12 + 0.5)); subSpan.style.transform = `scale(${0.94 + 0.06 * salida(e)}) translateY(${(1 - salida(e)) * 16}px)`; } else sub.style.opacity = "0";
  return true;
}
window.render = render; window.total = total; window.listo = true;
