// Visionneuse IFC (web-ifc + three.js) pour Streamlit — composant personnalisé minimal.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { IfcAPI } from "web-ifc";

// ---------- protocole Streamlit (sans dépendance) ----------
function envoyer(type, data) {
  window.parent.postMessage(Object.assign({ isStreamlitMessage: true, type: type }, data || {}), "*");
}
function hauteur(h) { envoyer("streamlit:setFrameHeight", { height: h }); }
function valeur(v) { envoyer("streamlit:setComponentValue", { value: v, dataType: "json" }); }

// ---------- scène ----------
const elApp = document.getElementById("app");
const elInfo = document.getElementById("info");
const elEtat = document.getElementById("etat");
const elLeg = document.getElementById("legende");
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(window.devicePixelRatio || 1);
elApp.appendChild(renderer.domElement);
const scene = new THREE.Scene();
scene.background = new THREE.Color(0xf3f6fa);
const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 5000);
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xffffff, 0x8899aa, 2.2));
const soleil = new THREE.DirectionalLight(0xffffff, 1.6);
soleil.position.set(60, 120, 80);
scene.add(soleil);
let grille = null;

const racine = new THREE.Group();
scene.add(racine);
let meshesParId = new Map();   // expressID -> [mesh]
let guidParId = new Map();     // expressID -> GlobalId
let infoParId = new Map();     // expressID -> {type, nom}
let cleModele = null;
let args = {};
let survole = null, choisi = null;

const api = new IfcAPI();
const pret = api.Init(function (path) { return new URL(path, document.baseURI).href; }, true);

function redim() {
  const w = elApp.clientWidth || 800, h = args.height || 560;
  renderer.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", redim);

function b64EnOctets(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function vider() {
  racine.traverse(function (o) { if (o.isMesh) { o.geometry.dispose(); o.material.dispose(); } });
  racine.clear();
  meshesParId = new Map(); guidParId = new Map(); infoParId = new Map();
}

async function charger(b64) {
  await pret;
  vider();
  elEtat.textContent = args.txt_chargement || "Chargement…";
  const octets = b64EnOctets(b64);
  const id = api.OpenModel(octets, { COORDINATE_TO_ORIGIN: true });
  api.StreamAllMeshes(id, function (fm) {
    const eid = fm.expressID;
    const geos = fm.geometries;
    for (let i = 0; i < geos.size(); i++) {
      const pg = geos.get(i);
      if (pg.geomType !== undefined && pg.geomType !== 0) continue;
      const g = api.GetGeometry(id, pg.geometryExpressID);
      const v = api.GetVertexArray(g.GetVertexData(), g.GetVertexDataSize());
      const ix = api.GetIndexArray(g.GetIndexData(), g.GetIndexDataSize());
      const pos = new Float32Array(v.length / 2), nor = new Float32Array(v.length / 2);
      for (let k = 0, j = 0; k < v.length; k += 6, j += 3) {
        pos[j] = v[k]; pos[j + 1] = v[k + 1]; pos[j + 2] = v[k + 2];
        nor[j] = v[k + 3]; nor[j + 1] = v[k + 4]; nor[j + 2] = v[k + 5];
      }
      const bg = new THREE.BufferGeometry();
      bg.setAttribute("position", new THREE.BufferAttribute(pos, 3));
      bg.setAttribute("normal", new THREE.BufferAttribute(nor, 3));
      bg.setIndex(new THREE.BufferAttribute(ix, 1));
      const c = pg.color;
      const mat = new THREE.MeshLambertMaterial({ color: new THREE.Color(c.x, c.y, c.z), side: THREE.DoubleSide,
        transparent: c.w < 1, opacity: c.w });
      const m = new THREE.Mesh(bg, mat);
      m.userData = { eid: eid, couleurIfc: [c.x, c.y, c.z, c.w] };
      m.matrixAutoUpdate = false;
      m.matrix.fromArray(pg.flatTransformation);
      racine.add(m);
      if (!meshesParId.has(eid)) meshesParId.set(eid, []);
      meshesParId.get(eid).push(m);
      g.delete();
    }
  });
  meshesParId.forEach(function (_v, eid) {
    try {
      const l = api.GetLine(id, eid);
      guidParId.set(eid, l.GlobalId ? l.GlobalId.value : String(eid));
      infoParId.set(eid, { nom: l.Name ? l.Name.value : "", type: api.GetNameFromTypeCode ? api.GetNameFromTypeCode(l.type) : "" });
    } catch (e) { guidParId.set(eid, String(eid)); }
  });
  api.CloseModel(id);
  cadrer();
  elEtat.textContent = "";
}

function cadrer() {
  racine.updateMatrixWorld(true);
  const bb = new THREE.Box3().setFromObject(racine);
  if (bb.isEmpty()) return;
  const c = bb.getCenter(new THREE.Vector3()), t = bb.getSize(new THREE.Vector3());
  const r = Math.max(t.x, t.y, t.z) || 10;
  controls.target.copy(c);
  camera.near = r / 200; camera.far = r * 40; camera.updateProjectionMatrix();
  camera.position.set(c.x + r * 0.75, c.y + r * 0.5, c.z + r * 0.9);
  if (grille) scene.remove(grille);
  grille = new THREE.GridHelper(r * 3, 30, 0xb8c4d4, 0xdde3ea);
  grille.position.set(c.x, bb.min.y - 0.01, c.z);
  scene.add(grille);
}

function couleurDe(m) {
  const guid = guidParId.get(m.userData.eid);
  const cols = args.couleurs || {};
  if (cols[guid]) return cols[guid];
  if (args.couleur_defaut) return args.couleur_defaut;
  return m.userData.couleurIfc;
}

function appliquerCouleurs() {
  racine.children.forEach(function (m) {
    const c = couleurDe(m);
    const mat = m.material;
    mat.color.setRGB(c[0], c[1], c[2]);
    const a = c.length > 3 ? c[3] : 1;
    mat.opacity = a; mat.transparent = a < 1; mat.depthWrite = a >= 0.5;
    m.visible = a > 0.01;
    if (m.userData.eid === choisi || m.userData.eid === survole) mat.emissive = new THREE.Color(0x553300);
    else mat.emissive = new THREE.Color(0x000000);
  });
}

function legende() {
  const l = args.legende || [];
  elLeg.innerHTML = l.map(function (e) {
    const c = e.couleur;
    const css = "rgba(" + Math.round(c[0] * 255) + "," + Math.round(c[1] * 255) + "," + Math.round(c[2] * 255) + "," + (c.length > 3 ? Math.max(c[3], 0.35) : 1) + ")";
    return '<span class="li"><i style="background:' + css + '"></i>' + e.texte + "</span>";
  }).join("");
  elLeg.style.display = l.length ? "flex" : "none";
}

// ---------- sélection ----------
const ray = new THREE.Raycaster(), souris = new THREE.Vector2();
function pick(ev) {
  const r = renderer.domElement.getBoundingClientRect();
  souris.x = ((ev.clientX - r.left) / r.width) * 2 - 1;
  souris.y = -((ev.clientY - r.top) / r.height) * 2 + 1;
  ray.setFromCamera(souris, camera);
  const hits = ray.intersectObjects(racine.children.filter(function (m) { return m.visible; }), false);
  return hits.length ? hits[0].object.userData.eid : null;
}
function fiche(eid) {
  if (eid === null) { elInfo.style.display = "none"; return; }
  const guid = guidParId.get(eid), inf = infoParId.get(eid) || {};
  const det = (args.details || {})[guid];
  let h = "<b>" + (inf.nom || inf.type || "#" + eid) + "</b><br><span class='g'>" + (inf.type || "") + " · " + guid + "</span>";
  if (det) h += "<br>" + det;
  elInfo.innerHTML = h;
  elInfo.style.display = "block";
}
renderer.domElement.addEventListener("pointermove", function (ev) {
  const e = pick(ev);
  if (e !== survole) { survole = e; appliquerCouleurs(); if (choisi === null) fiche(e); }
});
let bas = null;
renderer.domElement.addEventListener("pointerdown", function (ev) { bas = [ev.clientX, ev.clientY]; });
renderer.domElement.addEventListener("pointerup", function (ev) {
  if (!bas || Math.abs(ev.clientX - bas[0]) + Math.abs(ev.clientY - bas[1]) > 4) return;
  choisi = pick(ev); appliquerCouleurs(); fiche(choisi);
  if (choisi !== null) valeur(guidParId.get(choisi));
});

function boucle() { requestAnimationFrame(boucle); controls.update(); renderer.render(scene, camera); }
boucle();

// ---------- rendu Streamlit ----------
let file = Promise.resolve();
window.addEventListener("message", function (ev) {
  const d = ev.data;
  if (!d || d.type !== "streamlit:render") return;
  args = d.args || {};
  file = file.then(async function () {
    redim();
    if (args.cle !== cleModele) {
      cleModele = args.cle;
      choisi = null; fiche(null);
      try { await charger(args.ifc); }
      catch (e) { elEtat.textContent = "Erreur IFC : " + e; }
    }
    legende();
    appliquerCouleurs();
    hauteur((args.height || 560) + 4);
  });
});
envoyer("streamlit:componentReady", { apiVersion: 1 });
hauteur(564);
