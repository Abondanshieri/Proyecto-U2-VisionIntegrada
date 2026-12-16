// Mundo 3D del video: tres escenarios (salón de examen, puerta de control, sala de cámaras) en un fondo claro,
// estilo plano con contorno grueso. Todo es una función del tiempo: actualizar(t, estado) deja la escena lista para dibujar.
import * as THREE from "three";
import {mergeGeometries, mergeVertices} from "three/addons/utils/BufferGeometryUtils.js";

export const COLOR = {
  fondo: 0xe8f5f0, piso: 0xcfe8df, tinta: 0x06201e, petroleo: 0x0b3d3a, mesa: 0x14564f, silla: 0x0d3f3a,
  ambar: 0xffc65c, verde: 0x12a37f, verdeClaro: 0x22d3a6, coral: 0xe5484d, blanco: 0xffffff,
};
const PIEL = [0xf1c9a3, 0xd9a67a, 0xb97d56, 0x8a5a3c, 0xe8b894];
const ROPA = [0x1d6b63, 0x2a8a7e, 0x3f6f9a, 0x6a5acd, 0x8a8f98, 0x2f7d5b, 0xa6667a, 0xd98a3d];
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mezclaN = (a, b, k) => a + (b - a) * k, suave = k => k * k * (3 - 2 * k);

export const FILAS = 10, COLS = 12, DX = 1.9, DZ = 1.7;
export const SALA = {A: {fila: 4, col: 4}, B: {fila: 6, col: 7}}; // A: no registrado · B: celular (ambos en el centro, lejos de los vigilantes)
export const asiento = (f, c) => new THREE.Vector3((c - (COLS - 1) / 2) * DX, 0, (f - (FILAS - 1) / 2) * DZ);
export const PUERTA = new THREE.Vector3(60, 0, 0);
export const CAMARAS = new THREE.Vector3(-60, 0, 0);

function azar(semilla) {
  return () => { semilla |= 0; semilla = (semilla + 0x6d2b79f5) | 0; let t = Math.imul(semilla ^ (semilla >>> 15), 1 | semilla); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
const escalon = (() => {
  const d = new Uint8Array([95, 185, 255, 255]);
  const t = new THREE.DataTexture(d, d.length, 1, THREE.RedFormat); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t;
})();
export const toon = (color, extra = {}) => new THREE.MeshToonMaterial({color, gradientMap: escalon, ...extra});

// Contorno grueso: el mismo objeto inflado hacia afuera y pintado de tinta (grosor constante en pantalla).
const contornoMat = (grosor, color) => new THREE.ShaderMaterial({
  uniforms: {grosor: {value: grosor}, color: {value: new THREE.Color(color)}, aspecto: {value: 16 / 9}}, side: THREE.BackSide,
  vertexShader: `
    uniform float grosor; uniform float aspecto;
    void main() {
      vec4 p = vec4(position, 1.0); vec3 n = normal;
      #ifdef USE_INSTANCING
        p = instanceMatrix * p; n = mat3(instanceMatrix) * n;
      #endif
      vec4 clip = projectionMatrix * modelViewMatrix * p;
      vec3 nv = normalize(normalMatrix * n);
      vec2 d = normalize((projectionMatrix * vec4(nv, 0.0)).xy + 1e-5);
      clip.xy += d * clip.w * grosor * vec2(1.0 / aspecto, 1.0) * 2.0;
      gl_Position = clip;
    }`,
  fragmentShader: `uniform vec3 color; void main() { gl_FragColor = vec4(color, 1.0); }`,
});
const huecos = new WeakMap();
const casco = g => { if (!huecos.has(g)) { const c = g.clone(); c.deleteAttribute("normal"); c.deleteAttribute("uv"); const m = mergeVertices(c, 1e-4); m.computeVertexNormals(); huecos.set(g, m); } return huecos.get(g); };
export const contorno = (malla, grosor = 0.003, color = COLOR.tinta) => {
  const o = malla.isInstancedMesh ? new THREE.InstancedMesh(casco(malla.geometry), contornoMat(grosor, color), malla.count) : new THREE.Mesh(casco(malla.geometry), contornoMat(grosor, color));
  if (malla.isInstancedMesh) o.instanceMatrix = malla.instanceMatrix;
  o.frustumCulled = false; malla.add(o); return o;
};

const lienzo = (w, h, dibujar) => { const c = document.createElement("canvas"); c.width = w; c.height = h; dibujar(c.getContext("2d"), w, h); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; };
const texMarco = colorCss => lienzo(256, 256, (x, w) => {
  x.strokeStyle = colorCss; x.lineWidth = 18; x.lineCap = "round"; const m = 30, l = 62;
  for (const [px, py, dx, dy] of [[m, m, 1, 1], [w - m, m, -1, 1], [m, w - m, 1, -1], [w - m, w - m, -1, -1]]) { x.beginPath(); x.moveTo(px + dx * l, py); x.lineTo(px, py); x.lineTo(px, py + dy * l); x.stroke(); }
});
const texEtiqueta = (texto, fondo, color, w = 384, fuente = 58) => lienzo(w, 112, (x, W, h) => {
  x.fillStyle = "#06201e"; x.beginPath(); x.roundRect(2, 2, W - 4, h - 4, 48); x.fill();
  x.fillStyle = fondo; x.beginPath(); x.roundRect(8, 8, W - 16, h - 16, 44); x.fill();
  x.fillStyle = color; x.font = `800 ${fuente}px 'Plus Jakarta Sans', sans-serif`; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(texto, W / 2, h / 2 + 3);
});
const texBurbuja = (texto = "?", fondo = "#e5484d") => lienzo(256, 256, x => {
  x.fillStyle = "#06201e"; x.beginPath(); x.arc(128, 118, 100, 0, 7); x.moveTo(98, 205); x.lineTo(128, 246); x.lineTo(158, 205); x.fill();
  x.fillStyle = fondo; x.beginPath(); x.arc(128, 118, 88, 0, 7); x.fill();
  x.fillStyle = "#fff"; x.font = "800 130px 'Plus Jakarta Sans', sans-serif"; x.textAlign = "center"; x.textBaseline = "middle"; x.fillText(texto, 128, 126);
});
const texHalo = rgb => lienzo(128, 128, (x, w) => { const g = x.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2); g.addColorStop(0, `rgba(${rgb},.85)`); g.addColorStop(1, `rgba(${rgb},0)`); x.fillStyle = g; x.fillRect(0, 0, w, w); });
const texCortina = () => lienzo(8, 128, (x, w, h) => { const g = x.createLinearGradient(0, 0, 0, h); g.addColorStop(0, "rgba(34,211,166,0)"); g.addColorStop(0.5, "rgba(34,211,166,.55)"); g.addColorStop(1, "rgba(34,211,166,0)"); x.fillStyle = g; x.fillRect(0, 0, w, h); });

function persona(ropa, piel, escala = 1) { // figura de cuerpo entero, de pie
  const g = new THREE.Group();
  const c = new THREE.Mesh(new THREE.CapsuleGeometry(0.27, 0.72, 4, 10).translate(0, 0.95, 0), toon(ropa)), h = new THREE.Mesh(new THREE.SphereGeometry(0.23, 14, 10).translate(0, 1.78, 0), toon(piel));
  g.add(c, h); contorno(c, 0.0034); contorno(h, 0.0034); g.scale.setScalar(escala); g.userData = {c, h}; return g;
}
function conoVista(largo, abre, rgb = "1.0, 0.62, 0.10", op = 0.62) { // sector translucido sobre el piso
  const mat = new THREE.ShaderMaterial({uniforms: {op: {value: op}}, transparent: true, depthWrite: false, side: THREE.DoubleSide,
    vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`,
    fragmentShader: `uniform float op; varying vec2 vUv; void main(){ float r = length(vUv - 0.5) * 2.0; float a = (1.0 - smoothstep(0.82, 1.0, r)) * (0.95 - 0.45 * r); gl_FragColor = vec4(${rgb}, a * op); }`});
  const m = new THREE.Mesh(new THREE.CircleGeometry(largo, 28, -Math.PI / 2 - abre / 2, abre), mat); m.rotation.x = -Math.PI / 2; return m;
}

export function crearMundo() {
  const escena = new THREE.Scene(); escena.background = new THREE.Color(COLOR.fondo);
  const ambiente = new THREE.AmbientLight(0xffffff, 1.7); escena.add(ambiente);
  const sol = new THREE.DirectionalLight(0xfff4e0, 2.1); sol.position.set(-8, 16, 10); escena.add(sol);
  const sprite = (mapa, extra = {}) => new THREE.Sprite(new THREE.SpriteMaterial({map: mapa, transparent: true, depthTest: false, ...extra}));
  const texQ = texBurbuja(), texHaloCoral = texHalo("229,72,77"), texVerde = texMarco("#12a37f"), texCoral = texMarco("#e5484d");

  // ===================== SALÓN =====================
  const piso = new THREE.Mesh(new THREE.PlaneGeometry(46, 36), toon(COLOR.piso)); piso.rotation.x = -Math.PI / 2; escena.add(piso);
  const rejilla = new THREE.GridHelper(46, 46, 0x9fcfc0, 0x9fcfc0); rejilla.material.transparent = true; rejilla.material.opacity = 0.5; rejilla.position.y = 0.01; escena.add(rejilla);

  const mesa = mergeGeometries([new THREE.BoxGeometry(1.15, 0.07, 0.72).translate(0, 0.78, 0), new THREE.BoxGeometry(0.06, 0.78, 0.6).translate(-0.5, 0.39, 0), new THREE.BoxGeometry(0.06, 0.78, 0.6).translate(0.5, 0.39, 0)]);
  const silla = mergeGeometries([new THREE.BoxGeometry(0.56, 0.07, 0.52).translate(0, 0.5, 0.78), new THREE.BoxGeometry(0.56, 0.52, 0.06).translate(0, 0.78, 1.04)]);
  const gCuerpo = new THREE.CapsuleGeometry(0.23, 0.34, 4, 10).translate(0, 0.92, 0.82), gCabeza = new THREE.SphereGeometry(0.19, 14, 10).translate(0, 1.42, 0.78);
  const N = FILAS * COLS;
  const mMesa = new THREE.InstancedMesh(mesa, toon(COLOR.mesa), N), mSilla = new THREE.InstancedMesh(silla, toon(COLOR.silla), N);
  const mCuerpo = new THREE.InstancedMesh(gCuerpo, toon(0xffffff), N), mCabeza = new THREE.InstancedMesh(gCabeza, toon(0xffffff), N);
  const r = azar(11), m4 = new THREE.Matrix4(), asientos = [];
  for (let f = 0, i = 0; f < FILAS; f++) for (let c = 0; c < COLS; c++, i++) {
    const p = asiento(f, c); m4.makeTranslation(p.x, 0, p.z); mMesa.setMatrixAt(i, m4); mSilla.setMatrixAt(i, m4);
    mCuerpo.setColorAt(i, new THREE.Color(ROPA[Math.floor(r() * ROPA.length)])); mCabeza.setColorAt(i, new THREE.Color(PIEL[Math.floor(r() * PIEL.length)]));
    asientos.push({f, c, i, p, cabeza: new THREE.Vector3(p.x, 1.42, p.z + 0.78)});
  }
  for (const m of [mMesa, mSilla, mCuerpo, mCabeza]) { m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true; escena.add(m); contorno(m, 0.0028); m.frustumCulled = false; }
  const sitioA = asientos[SALA.A.fila * COLS + SALA.A.col], sitioB = asientos[SALA.B.fila * COLS + SALA.B.col];

  // la sospecha (?) sobre A y el celular de B
  const burbujaA = sprite(texQ, {depthTest: true}); burbujaA.scale.set(1.5, 1.5, 1); burbujaA.center.set(0.5, 0.05); escena.add(burbujaA);
  const celB = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.04, 0.54), new THREE.MeshBasicMaterial({color: COLOR.coral})); celB.position.set(sitioB.p.x + 0.12, 0.88, sitioB.p.z + 0.2); celB.rotation.x = -0.25; escena.add(celB); contorno(celB, 0.004);
  const haloB = sprite(texHaloCoral); haloB.position.copy(celB.position); haloB.material.depthTest = true; escena.add(haloB);
  const ondaB = new THREE.Mesh(new THREE.RingGeometry(0.9, 1.0, 48), new THREE.MeshBasicMaterial({color: COLOR.coral, transparent: true, depthWrite: false, side: THREE.DoubleSide})); ondaB.rotation.x = -Math.PI / 2; ondaB.position.set(sitioB.p.x, 0.04, sitioB.p.z + 0.5); escena.add(ondaB);

  // el vigilante que recorre asiento por asiento (serpiente por las filas) y su estela
  const LARGO_X = 10.8, camino = [];
  for (let f = 0; f < FILAS; f++) { const z = (f - (FILAS - 1) / 2) * DZ + 1.2, a = f % 2 === 0 ? -LARGO_X : LARGO_X, b = -a; camino.push([a, z], [b, z]); }
  const tramos = []; let largoTotal = 0;
  for (let i = 0; i < camino.length - 1; i++) { const d = Math.hypot(camino[i + 1][0] - camino[i][0], camino[i + 1][1] - camino[i][1]); tramos.push({d, ini: largoTotal, a: camino[i], b: camino[i + 1]}); largoTotal += d; }
  const sobreCamino = d => { const k = Math.min(Math.max(d, 0), largoTotal - 0.001), tr = tramos.find(x => k < x.ini + x.d) ?? tramos[tramos.length - 1], u = (k - tr.ini) / tr.d; return {x: mezclaN(tr.a[0], tr.b[0], u), z: mezclaN(tr.a[1], tr.b[1], u), ang: Math.atan2(tr.b[0] - tr.a[0], tr.b[1] - tr.a[1])}; };
  const PASO_ESTELA = 0.45, nEstela = Math.floor(largoTotal / PASO_ESTELA);
  const estela = new THREE.InstancedMesh(new THREE.BoxGeometry(0.34, 0.05, 0.34), new THREE.MeshBasicMaterial({color: COLOR.ambar}), nEstela); estela.frustumCulled = false; estela.count = 0; escena.add(estela);
  { const q = new THREE.Matrix4(); for (let i = 0; i < nEstela; i++) { const pt = sobreCamino(i * PASO_ESTELA); q.makeTranslation(pt.x, 0.07, pt.z); estela.setMatrixAt(i, q); } estela.instanceMatrix.needsUpdate = true; }
  const vig = new THREE.Group(); vig.visible = false; escena.add(vig);
  const vigP = persona(COLOR.ambar, PIEL[1], 1.3); vig.add(vigP); vig.scale.setScalar(1.7);
  const aro = new THREE.Mesh(new THREE.RingGeometry(0.55, 0.7, 40), new THREE.MeshBasicMaterial({color: COLOR.ambar, side: THREE.DoubleSide})); aro.rotation.x = -Math.PI / 2; aro.position.y = 0.04; vig.add(aro);
  const hazVig = new THREE.Group(); hazVig.position.y = 1.0; vig.add(hazVig); hazVig.add(conoVista(3.6, 0.9));
  // reloj grande: pasa el tiempo mientras el vigilante apenas avanza
  const relojCv = document.createElement("canvas"); relojCv.width = relojCv.height = 512; const relojTex = new THREE.CanvasTexture(relojCv); relojTex.colorSpace = THREE.SRGBColorSpace;
  const reloj = new THREE.Mesh(new THREE.PlaneGeometry(5.2, 5.2), new THREE.MeshBasicMaterial({map: relojTex, transparent: true, toneMapped: false})); reloj.visible = false; escena.add(reloj);
  function dibujarReloj(t) {
    const x = relojCv.getContext("2d"); x.clearRect(0, 0, 512, 512); x.fillStyle = "#06201e"; x.beginPath(); x.arc(256, 256, 250, 0, 7); x.fill(); x.fillStyle = "#fff"; x.beginPath(); x.arc(256, 256, 232, 0, 7); x.fill();
    x.strokeStyle = "#06201e"; x.lineCap = "round"; for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6; x.lineWidth = i % 3 === 0 ? 14 : 7; x.beginPath(); x.moveTo(256 + Math.sin(a) * 196, 256 - Math.cos(a) * 196); x.lineTo(256 + Math.sin(a) * 218, 256 - Math.cos(a) * 218); x.stroke(); }
    const ah = t * 2.1, am = ah * 12; x.lineWidth = 20; x.beginPath(); x.moveTo(256, 256); x.lineTo(256 + Math.sin(ah) * 105, 256 - Math.cos(ah) * 105); x.stroke(); x.lineWidth = 12; x.beginPath(); x.moveTo(256, 256); x.lineTo(256 + Math.sin(am) * 170, 256 - Math.cos(am) * 170); x.stroke();
    x.fillStyle = "#e5484d"; x.beginPath(); x.arc(256, 256, 18, 0, 7); x.fill(); relojTex.needsUpdate = true;
  }
  // puerta de la sala (se cierra: el control de la entrada ya pasó)
  const puertaSala = new THREE.Group(); puertaSala.position.set(0, 0, 11.4); escena.add(puertaSala);
  for (const x of [-1.8, 1.8]) { const m = new THREE.Mesh(new THREE.BoxGeometry(0.4, 4.2, 0.4), toon(COLOR.petroleo)); m.position.set(x, 2.1, 0); puertaSala.add(m); contorno(m); }
  const dintel = new THREE.Mesh(new THREE.BoxGeometry(4.0, 0.5, 0.4), toon(COLOR.petroleo)); dintel.position.set(0, 4.25, 0); puertaSala.add(dintel); contorno(dintel);
  const hoja = new THREE.Mesh(new THREE.BoxGeometry(3.2, 3.9, 0.16), toon(COLOR.ambar)); hoja.position.set(0, 1.95, 0); puertaSala.add(hoja); contorno(hoja);
  const visto = sprite(texBurbuja("✓", "#12a37f"), {depthTest: true}); visto.scale.set(1.7, 1.7, 1); visto.center.set(0.5, 0.05); visto.position.set(0, 4.7, 0); visto.visible = false; puertaSala.add(visto);
  // cámaras del techo: cada una cubre una zona del salón
  const camaras = [[-11.4, 6.6, -9.4, -5.4, -4.2], [11.4, 6.6, -9.4, 5.4, -4.2], [-11.4, 6.6, 9.4, -5.4, 4.2], [11.4, 6.6, 9.4, 5.4, 4.2]].map(([x, y, z, tx, tz], i) => {
    const g = new THREE.Group(); g.position.set(x, y, z); escena.add(g);
    const varilla = new THREE.Mesh(new THREE.BoxGeometry(0.14, 3.4, 0.14), toon(COLOR.petroleo)); varilla.position.y = 1.7; g.add(varilla);
    const cuerpo = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.6, 0.7), toon(COLOR.petroleo)); g.add(cuerpo); contorno(cuerpo);
    const lente = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.3, 20), toon(0x1c1c24)); lente.rotation.z = Math.PI / 2; lente.position.x = 0.5 * Math.sign(tx - x); g.add(lente);
    g.lookAt(tx, 0, tz); const dir = new THREE.Vector3(tx - x, -y, tz - z), len = dir.length();
    const cono = new THREE.Mesh(new THREE.ConeGeometry(6.3, len, 40, 1, true), new THREE.MeshBasicMaterial({color: 0x22d3a6, transparent: true, opacity: 0.0, side: THREE.DoubleSide, depthWrite: false}));
    cono.position.set((x + tx) / 2, y / 2, (z + tz) / 2); cono.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(x - tx, y, z - tz).normalize()); escena.add(cono);
    const zona = new THREE.Mesh(new THREE.RingGeometry(5.9, 6.3, 48), new THREE.MeshBasicMaterial({color: 0x12a37f, transparent: true, opacity: 0, side: THREE.DoubleSide, depthWrite: false})); zona.rotation.x = -Math.PI / 2; zona.position.set(tx, 0.1, tz); zona.scale.set(1.0, 0.66, 1); escena.add(zona);
    g.visible = false; return {g, cono, zona, i};
  });

  // ===================== MARCOS (Veedor) =====================
  const cod = azar(31), pool = Array.from({length: 18}, () => texEtiqueta(String(210000 + Math.floor(cod() * 89999)), "#22d3a6", "#06201e"));
  const texNoReg = texEtiqueta("No registrado", "#e5484d", "#ffffff", 560, 50), texCel = texEtiqueta("Celular", "#e5484d", "#ffffff", 420, 56);
  const marcos = asientos.map(s => {
    const esA = s === sitioA, esB = s === sitioB;
    const mk = sprite(esA || esB ? texCoral : texVerde), et = sprite(esA ? texNoReg : esB ? texCel : pool[(s.i * 7) % pool.length]);
    mk.renderOrder = et.renderOrder = 10; mk.visible = et.visible = false; escena.add(mk, et);
    return {s, mk, et, esA, esB, rel: esA || esB ? 0 : (s.p.x + 12.5) / 25};
  });
  const cortina = new THREE.Mesh(new THREE.PlaneGeometry(20, 3.4), new THREE.MeshBasicMaterial({map: texCortina(), transparent: true, depthWrite: false, side: THREE.DoubleSide})); cortina.rotation.y = Math.PI / 2; cortina.position.y = 1.7; cortina.visible = false; escena.add(cortina);

  // ===================== PUERTA DE CONTROL =====================
  const G = PUERTA;
  const pisoP = new THREE.Mesh(new THREE.PlaneGeometry(46, 16), toon(COLOR.piso)); pisoP.rotation.x = -Math.PI / 2; pisoP.position.set(G.x, 0, 0); escena.add(pisoP);
  const rejP = new THREE.GridHelper(46, 46, 0x9fcfc0, 0x9fcfc0); rejP.material.transparent = true; rejP.material.opacity = 0.5; rejP.position.set(G.x, 0.01, 0); escena.add(rejP);
  const paredP = new THREE.Mesh(new THREE.BoxGeometry(46, 4.6, 0.3), toon(0xbfe0d6)); paredP.position.set(G.x, 2.3, -6.5); escena.add(paredP); contorno(paredP);
  const poste = (z) => { const m = new THREE.Mesh(new THREE.BoxGeometry(0.34, 3.6, 0.34), toon(COLOR.petroleo)); m.position.set(G.x, 1.8, z); escena.add(m); contorno(m); };
  poste(-1.7); poste(1.7);
  const viga = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.6, 3.9), toon(COLOR.petroleo)); viga.position.set(G.x, 3.7, 0); escena.add(viga); contorno(viga);
  const luzPuerta = new THREE.Mesh(new THREE.SphereGeometry(0.2, 16, 12), new THREE.MeshBasicMaterial({color: COLOR.coral})); luzPuerta.position.set(G.x + 0.32, 3.7, 0); escena.add(luzPuerta);
  // cámara de fotos en trípode, apuntando a la fila
  const tripode = new THREE.Group(); tripode.position.set(G.x - 2.6, 0, 3.0); escena.add(tripode);
  const pata = new THREE.Mesh(new THREE.BoxGeometry(0.12, 1.8, 0.12), toon(COLOR.petroleo)); pata.position.y = 0.9; tripode.add(pata);
  const cuerpoCam = new THREE.Mesh(new THREE.BoxGeometry(0.9, 0.6, 0.7), toon(COLOR.petroleo)); cuerpoCam.position.set(0, 2.0, 0); tripode.add(cuerpoCam); contorno(cuerpoCam);
  const lente = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.3, 20), toon(0x1c1c24)); lente.rotation.z = Math.PI / 2; lente.position.set(-0.55, 2.0, 0); tripode.add(lente); contorno(lente);
  const destello = sprite(texHalo("255,255,255")); destello.scale.setScalar(0.01); destello.position.set(G.x - 3.2, 2.0, 3.0); destello.material.depthTest = false; escena.add(destello);
  // archivo (donde queda la foto)
  const archivo = new THREE.Mesh(new THREE.BoxGeometry(1.5, 2.3, 1.0), toon(COLOR.mesa)); archivo.position.set(G.x + 2.8, 1.15, -4.3); escena.add(archivo); contorno(archivo);
  for (let k = 0; k < 3; k++) { const c = new THREE.Mesh(new THREE.BoxGeometry(1.3, 0.62, 0.06), toon(COLOR.ambar)); c.position.set(G.x + 2.8, 0.45 + k * 0.72, -3.78); escena.add(c); contorno(c, 0.0025); }
  // puerta hacia el salón
  const marcoSalida = new THREE.Mesh(new THREE.BoxGeometry(0.4, 3.9, 3.4), toon(COLOR.ambar)); marcoSalida.position.set(G.x + 13.5, 1.95, 0); escena.add(marcoSalida); contorno(marcoSalida);
  const hueco = new THREE.Mesh(new THREE.BoxGeometry(0.42, 3.4, 2.9), toon(0x0e4a44)); hueco.position.set(G.x + 13.55, 1.75, 0); escena.add(hueco);
  const tarjetaTex = lienzo(256, 160, x => { x.fillStyle = "#fff"; x.beginPath(); x.roundRect(4, 4, 248, 152, 20); x.fill(); x.lineWidth = 8; x.strokeStyle = "#06201e"; x.stroke();
    x.fillStyle = "#14564f"; x.fillRect(22, 26, 84, 108); x.fillStyle = "#f1c9a3"; x.beginPath(); x.arc(64, 66, 22, 0, 7); x.fill(); x.fillStyle = "#1d6b63"; x.beginPath(); x.ellipse(64, 134, 34, 28, 0, Math.PI, 0); x.fill();
    x.fillStyle = "#06201e"; x.fillRect(124, 34, 108, 14); x.fillRect(124, 66, 84, 12); x.fillRect(124, 92, 96, 12); });
  const noCel = lienzo(256, 256, x => { x.fillStyle = "#fff"; x.beginPath(); x.arc(128, 128, 118, 0, 7); x.fill(); x.lineWidth = 16; x.strokeStyle = "#e5484d"; x.stroke();
    x.fillStyle = "#06201e"; x.beginPath(); x.roundRect(92, 56, 72, 134, 14); x.fill(); x.fillStyle = "#fff"; x.fillRect(100, 70, 56, 90); x.strokeStyle = "#e5484d"; x.lineWidth = 18; x.lineCap = "round"; x.beginPath(); x.moveTo(52, 204); x.lineTo(204, 52); x.stroke(); });
  const cartelPost = new THREE.Mesh(new THREE.BoxGeometry(0.12, 2.0, 0.12), toon(COLOR.petroleo)); cartelPost.position.set(G.x - 5.2, 1.0, 2.2); escena.add(cartelPost);
  const cartel = new THREE.Mesh(new THREE.CircleGeometry(0.9, 40), new THREE.MeshBasicMaterial({map: noCel, transparent: true})); cartel.position.set(G.x - 5.2, 2.5, 2.3); escena.add(cartel);
  const fila = Array.from({length: 8}, (_, i) => {
    const p = persona(ROPA[(i * 3 + 1) % ROPA.length], PIEL[(i + 2) % PIEL.length], 1.3); p.rotation.y = Math.PI / 2; escena.add(p);
    const q = {visible: false, position: {set() {}}, scale: {setScalar() {}}};
    const tj = new THREE.Mesh(new THREE.PlaneGeometry(0.8, 0.5), new THREE.MeshBasicMaterial({map: tarjetaTex, transparent: true, side: THREE.DoubleSide})); tj.visible = false; escena.add(tj);
    return {p, q, tj};
  });

  // ===================== comparación foto de inscripción ↔ rostro del salón =====================
  const compCv = document.createElement("canvas"); compCv.width = 1400; compCv.height = 640;
  const compTex = new THREE.CanvasTexture(compCv); compTex.colorSpace = THREE.SRGBColorSpace;
  const compPlano = new THREE.Mesh(new THREE.PlaneGeometry(5.8, 2.65), new THREE.MeshBasicMaterial({map: compTex, transparent: true, depthTest: false, toneMapped: false})); compPlano.renderOrder = 30; compPlano.visible = false; escena.add(compPlano);
  function cara(x, cx, cy, piel, pelo, camisa, marcoCss) {
    x.fillStyle = camisa; x.beginPath(); x.ellipse(cx, cy + 215, 150, 110, 0, Math.PI, 0); x.fill();
    x.fillStyle = piel; x.beginPath(); x.arc(cx, cy + 40, 112, 0, 7); x.fill();
    x.fillStyle = pelo; x.beginPath(); x.arc(cx, cy + 20, 118, Math.PI, 0); x.fill();
    x.fillStyle = "#06201e"; x.beginPath(); x.arc(cx - 40, cy + 44, 9, 0, 7); x.arc(cx + 40, cy + 44, 9, 0, 7); x.fill(); x.lineWidth = 7; x.lineCap = "round"; x.strokeStyle = "#06201e"; x.beginPath(); x.arc(cx, cy + 82, 34, 0.25, Math.PI - 0.25); x.stroke();
    if (marcoCss) { x.strokeStyle = marcoCss; x.lineWidth = 14; const a = 170, l = 60; for (const [sx, sy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) { x.beginPath(); x.moveTo(cx + sx * a, cy + 40 + sy * (a - l)); x.lineTo(cx + sx * a, cy + 40 + sy * a); x.lineTo(cx + sx * (a - l), cy + 40 + sy * a); x.stroke(); } }
  }
  function dibujarComp(fase, igual) { // fase 0..1: entra; igual: true = coincide, false = no registrado
    const x = compCv.getContext("2d"), w = compCv.width, h = compCv.height; x.clearRect(0, 0, w, h);
    x.fillStyle = "rgba(255,255,255,.97)"; x.beginPath(); x.roundRect(10, 10, w - 20, h - 20, 70); x.fill(); x.lineWidth = 12; x.strokeStyle = "#06201e"; x.stroke();
    x.font = "800 50px 'Plus Jakarta Sans', sans-serif"; x.textAlign = "center"; x.fillStyle = "#06201e";
    x.fillText("Foto de inscripción", 330, 90); x.fillText("En el salón", 1070, 90);
    x.fillStyle = "#e8f5f0"; x.beginPath(); x.roundRect(110, 120, 440, 400, 40); x.fill(); x.beginPath(); x.roundRect(850, 120, 440, 400, 40); x.fill();
    cara(x, 330, 220, "#f1c9a3", "#3b2a20", "#1d6b63", null);
    if (igual) cara(x, 1070, 220, "#f1c9a3", "#3b2a20", "#3f6f9a", "#12a37f"); else cara(x, 1070, 220, "#8a5a3c", "#16100c", "#a6667a", "#e5484d");
    const p = clamp(fase / 0.35), col = igual ? "#12a37f" : "#e5484d";
    x.fillStyle = col; x.beginPath(); x.arc(700, 300, 92 * (0.4 + 0.6 * p), 0, 7); x.fill();
    x.strokeStyle = "#fff"; x.lineCap = "round"; x.lineJoin = "round"; x.lineWidth = 22;
    if (igual) { x.beginPath(); x.moveTo(655, 305); x.lineTo(688, 340); x.lineTo(750, 262); x.stroke(); }
    else { x.beginPath(); x.moveTo(660, 278); x.lineTo(740, 278); x.moveTo(660, 322); x.lineTo(740, 322); x.stroke(); x.beginPath(); x.moveTo(672, 350); x.lineTo(728, 250); x.stroke(); }
    x.fillStyle = col; x.font = "800 64px 'Plus Jakarta Sans', sans-serif"; x.fillText(igual ? "Coincide" : "No registrado", 700, 580);
    compTex.needsUpdate = true;
  }

  // ===================== actualizar =====================
  const fwd = new THREE.Vector3(), v3 = new THREE.Vector3(), mm = new THREE.Matrix4();
  function actualizar(t, c) {
    const pulso = 0.5 + 0.5 * Math.sin(t * 9);
    // alumnos respirando
    for (const s of asientos) { const b = 0.022 * Math.sin(t * 3 + s.i * 1.7) + (s === sitioA && c.sospecha ? 0.02 * Math.sin(t * 17) : 0); mm.makeTranslation(s.p.x, b, s.p.z); mCuerpo.setMatrixAt(s.i, mm); mCabeza.setMatrixAt(s.i, mm); }
    mCuerpo.instanceMatrix.needsUpdate = mCabeza.instanceMatrix.needsUpdate = true;
    // sospechas
    const sa = c.sospecha ?? -1; burbujaA.visible = sa >= 0 && (c.marcoA ?? -1) < 0;
    if (burbujaA.visible) { const e = 1 - Math.pow(1 - clamp(sa / 0.35), 3); burbujaA.position.set(sitioA.cabeza.x, 2.0 + 0.1 * Math.sin(t * 5), sitioA.cabeza.z); burbujaA.scale.setScalar(1.55 * (0.2 + 0.8 * e) * (c.escalaIcono ?? 1)); }
    const sb = c.celular ?? -1; celB.visible = haloB.visible = sb >= 0; ondaB.visible = sb >= 0;
    if (sb >= 0) { const e = clamp(sb / 0.4); haloB.scale.setScalar((1.6 + 1.2 * pulso) * e * (c.escalaIcono ?? 1)); haloB.material.opacity = 0.4 + 0.5 * pulso; const ciclo = (t * 0.9) % 1; ondaB.scale.setScalar((0.4 + ciclo * 2.4) * (c.escalaIcono ?? 1)); ondaB.material.opacity = (1 - ciclo) * 0.9 * e; }
    // el vigilante que recorre
    const rec = c.recorrido ?? -1; vig.visible = estela.visible = rec >= 0; reloj.visible = rec >= 0 && !!c.camara;
    if (rec >= 0) {
      const pt = sobreCamino(rec * 2.6); vig.position.set(pt.x, 0.04 * Math.abs(Math.sin(rec * 8)), pt.z); vigP.rotation.y = pt.ang; hazVig.rotation.y = pt.ang + Math.sin(t * 2.0) * 0.5; aro.scale.setScalar(1 + 0.08 * pulso);
      estela.count = Math.min(nEstela, Math.floor(rec * 2.6 / PASO_ESTELA));
      dibujarReloj(rec); reloj.position.set(-14.8, 5.5, -4.5); reloj.quaternion.copy(c.camara.quaternion); const e = 1 - Math.pow(1 - clamp(rec / 0.6), 3); reloj.scale.setScalar(0.4 + 0.6 * e);
    }
    // puerta de la sala y cámaras del techo
    const ps = c.puertaSala ?? -1; puertaSala.visible = ps >= 0; if (ps >= 0) { const k = clamp(ps); hoja.position.y = 1.95 + 3.9 * (1 - suave(k)); visto.visible = k > 0.9; }
    const cm = c.camaras ?? -1;
    camaras.forEach((m, i) => { const k = cm < 0 ? 0 : clamp((cm - i * 0.28) / 0.5); m.g.visible = k > 0; if (k > 0) { m.g.scale.setScalar(0.3 + 0.7 * (1 - Math.pow(1 - k, 3))); m.cono.material.opacity = 0.17 * k * (0.75 + 0.25 * pulso); m.zona.material.opacity = 0.9 * k; } else { m.cono.material.opacity = 0; m.zona.material.opacity = 0; } });
    // marcos de Veedor
    const dist = c.escalaMarcos ?? 1, barrido = c.barrido ?? -1;
    const ciclo = barrido < 0 ? -1 : (barrido % 3.2); cortina.visible = ciclo >= 0 && ciclo < 2.4; if (cortina.visible) { cortina.position.x = (Math.floor(barrido / 3.2) % 2 === 0 ? -12.5 + 25 * clamp(ciclo / 2.2) : 12.5 - 25 * clamp(ciclo / 2.2)); cortina.position.z = 0; }
    for (const m of marcos) {
      let desde = -1; if (m.esA) desde = c.marcoA ?? -1; else if (m.esB) desde = c.marcoB ?? -1; else if (barrido >= 0) desde = Math.min(barrido, 3.1) - 2.2 * m.rel;
      const k = desde < 0 ? 0 : clamp(desde / 0.35); m.mk.visible = m.et.visible = k > 0; if (k <= 0) continue;
      const e = 1 - Math.pow(1 - k, 3), esp = m.esA || m.esB ? 1.9 : 1;
      m.mk.position.set(m.s.cabeza.x, 1.44, m.s.cabeza.z); m.et.position.set(m.s.cabeza.x, 2.25 + (esp - 1) * 0.5, m.s.cabeza.z);
      m.mk.scale.setScalar(0.95 * dist * esp * (1.9 - 0.9 * e)); const ancho = m.esA ? 2.7 : m.esB ? 2.0 : 0.92; m.et.scale.set(ancho * dist * esp * (m.esA || m.esB ? 0.78 : 1), 0.27 * dist * esp * (m.esA || m.esB ? 0.78 : 1), 1);
      const op = (m.esA || m.esB) ? 1 : (c.verdeOp ?? 1); m.mk.material.opacity = e * op * ((m.esA || m.esB) ? 0.75 + 0.25 * pulso : 1); m.et.material.opacity = Math.min(1, e * 1.4) * op;
    }
    // puerta de control
    const g = c.puerta ?? -1; for (const f of fila) { f.p.visible = g >= -50 && c.escena === "puerta"; }
    if (c.escena === "puerta") {
      const V = 2.3, tg = i => 0.62 * i + 0.9; let luz = COLOR.coral, flash = 0;
      fila.forEach((f, i) => {
        const s = g - tg(i), s2 = s < 0 ? s : (s < 0.4 ? 0 : s - 0.4), x = G.x - 0.4 + V * s2;
        f.p.position.set(x, 0.05 * Math.abs(Math.sin(s2 * 7)) * (s < 0 || s >= 0.4 ? 1 : 0), 0.0); f.p.rotation.z = 0.04 * Math.sin(s2 * 7);
        if (s > 0.05 && s < 0.9) luz = COLOR.verdeClaro; if (s > 0.12 && s < 0.4) flash = Math.max(flash, 1 - Math.abs(s - 0.2) / 0.1);
        const kt = clamp((s - 0.2) / 0.75); f.tj.visible = kt > 0 && kt < 1; if (f.tj.visible) { const q = suave(kt); f.tj.position.set(mezcla(G.x - 0.4, G.x + 2.8, q), mezcla(2.4, 2.1, q) + Math.sin(q * Math.PI) * 1.0, mezcla(0.4, -3.6, q)); f.tj.rotation.y = q * 1.1; f.tj.scale.setScalar(1.2 - 0.5 * q); }
        const kq = clamp((x - (G.x + 4.0)) / 0.5 + 0.0); f.q.visible = kq > 0 && s > 0; if (f.q.visible) { f.q.position.set(x, 2.15 + 0.08 * Math.sin(t * 6 + i), 0); f.q.scale.setScalar(1.3 * (0.2 + 0.8 * (1 - Math.pow(1 - kq, 3)))); }
      });
      luzPuerta.material.color.set(luz); destello.scale.setScalar(flash > 0 ? 0.6 + 4.0 * flash : 0.01); destello.material.opacity = flash;
    }
    // sala de cámaras
    // comparación
    const cp = c.comp; compPlano.visible = !!cp && !!c.camara;
    if (compPlano.visible) {
      dibujarComp(cp.fase, cp.igual); c.camara.getWorldDirection(fwd);
      const e = 1 - Math.pow(1 - clamp(cp.entra), 3), sal = clamp(cp.sale ?? 0);
      compPlano.position.copy(c.camara.position).addScaledVector(fwd, 6.6).add(v3.set(0, 0.45, 0)); compPlano.quaternion.copy(c.camara.quaternion);
      compPlano.scale.setScalar((0.55 + 0.45 * e) * (1 - 0.4 * sal)); compPlano.material.opacity = Math.min(1, cp.entra * 3) * (1 - sal);
    }
    ambiente.intensity = 1.7; sol.intensity = 2.1;
  }
  const mezcla = mezclaN;
  return {escena, actualizar, asientos, sitioA, sitioB};
}
