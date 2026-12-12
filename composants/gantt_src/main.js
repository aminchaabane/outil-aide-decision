// Diagramme de Gantt interactif (vis-timeline) pour Streamlit — composant personnalisé minimal.
// Les périodes du modèle sont représentées par des temps fictifs (période p = 2000-01-01 + 10·p ms) : les pas
// de graduation de vis-timeline (10, 20, 50… ms puis 1, 2, 5… s) tombent alors sur des numéros de période
// ronds (1, 2, 5… puis 100, 200, 500…), et les étiquettes de l'axe affichent le numéro de période.
import { Timeline, DataSet } from "vis-timeline/standalone";

const JOUR = 10;
const BASE = Date.UTC(2000, 0, 1);
const d = (p) => new Date(BASE + p * JOUR);
const p = (date) => Math.round((date.valueOf() - BASE) / JOUR);

// ---------- protocole Streamlit (sans dépendance) ----------
function envoyer(type, data) {
  window.parent.postMessage(Object.assign({ isStreamlitMessage: true, type: type }, data || {}), "*");
}
function hauteur() { envoyer("streamlit:setFrameHeight", { height: document.body.scrollHeight + 4 }); }

let tl = null, cleCourante = null, groupes = null, txt = {};
const elTl = document.getElementById("tl");

function echapper(s) {
  return String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function construire(args) {
  txt = args.textes || {};
  const items = new DataSet((args.items || []).map((it, i) => {
    const o = {
      id: it.id || "i" + i, group: it.group, content: it.content ? echapper(it.content) : "",
      start: d(it.start), type: it.type || (it.end != null ? "range" : "point"),
      title: it.title || "", className: it.classe || "",
    };
    if (it.end != null) o.end = d(Math.max(it.end, it.start + 0.05));
    if (it.couleur) o.style = "background-color:" + it.couleur + ";border-color:" + (it.bord || it.couleur) + ";" + (it.style || "");
    else if (it.style) o.style = it.style;
    return o;
  }));
  groupes = new DataSet((args.groupes || []).map((g) => {
    const o = { id: g.id, content: g.content, className: g.classe || "", title: g.title || "" };
    if (g.enfants && g.enfants.length) { o.nestedGroups = g.enfants; o.showNested = !!g.ouvert; }
    if (g.niveau) o.treeLevel = g.niveau;
    if (g.ordre != null) o.ordre = g.ordre;
    return o;
  }));
  const tmax = Math.max(args.tmax || 10, 5);
  const options = {
    stack: args.empiler !== false, stackSubgroups: true, orientation: { axis: "both" },
    margin: { item: { horizontal: 0, vertical: 4 }, axis: 4 },
    min: d(-tmax * 0.1), max: d(tmax * 1.5 + 20),
    zoomMin: 10 * JOUR, zoomMax: (tmax * 1.6 + 40) * JOUR, zoomKey: args.zoom_libre ? "" : "ctrlKey",
    horizontalScroll: false, verticalScroll: true, maxHeight: args.hauteur || 520,
    groupOrder: (a, b) => (a.ordre || 0) - (b.ordre || 0),
    showCurrentTime: false, selectable: true, multiselect: false,
    tooltip: { followMouse: true, overflowMethod: "cap", delay: 80 },
    xss: { disabled: true }, showMajorLabels: false,
    format: {
      minorLabels: function (date) { return String(p(date)); },
    },
  };
  options.timeAxis = pasAxe(tmax * 1.05, elTl.clientWidth || 900);
  if (tl) tl.destroy();
  elTl.innerHTML = "";
  tl = new Timeline(elTl, items, groupes, options);
  const fen = args.fenetre || [-tmax * 0.02, tmax * 1.03];
  tl.setWindow(d(fen[0]), d(fen[1]), { animation: false });
  // repères verticaux (échéance, fin du projet) : éléments d'arrière-plan sur toute la hauteur
  (args.reperes || []).forEach((r, k) => {
    const c = r.couleur || "#e0452b";
    items.add({ id: "rep" + k, start: d(r.t - 0.25), end: d(r.t + 0.25), type: "background",
      className: "repere", content: '<span style="color:' + c + '">' + echapper(r.label || "") + "</span>",
      style: "background:" + c + ";opacity:.85" });
  });
  tl.on("select", (e) => {
    const info = document.getElementById("info");
    if (!e.items.length) { info.style.display = "none"; return; }
    const it = items.get(e.items[0]);
    info.innerHTML = it.title || "";
    info.style.display = "block";
  });
  document.getElementById("titre").textContent = args.titre || "";
  const lg = document.getElementById("legende");
  lg.innerHTML = (args.legende || []).map((l) =>
    '<span class="li"><i style="background:' + l.couleur + (l.bord ? ";border-color:" + l.bord : "") + '"></i>' +
    echapper(l.texte) + "</span>").join("");
  document.getElementById("b_tout").textContent = txt.tout || "Tout afficher";
  document.getElementById("b_ouvrir").textContent = txt.ouvrir || "Tout déplier";
  document.getElementById("b_fermer").textContent = txt.fermer || "Tout replier";
  const aNid = (args.groupes || []).some((g) => g.enfants && g.enfants.length);
  document.getElementById("b_ouvrir").style.display = aNid ? "" : "none";
  document.getElementById("b_fermer").style.display = aNid ? "" : "none";
  document.getElementById("aide").textContent = txt.aide || "";
  dernierPas = 0;
  tl.on("rangechanged", ajusterAxe);
  setTimeout(() => { if (tl) { tl.redraw(); ajusterAxe(); } hauteur(); }, 120);
  tl.on("changed", () => setTimeout(hauteur, 30));
}

// pas des graduations (en périodes) : 1, 2, 5, 10, 20, 50… selon la largeur visible
function pasAxe(etendue, largeur) {
  const brut = etendue * JOUR / Math.max(4, largeur / 70);  // en millisecondes fictives
  for (const m of [10, 20, 50, 100, 200, 500]) if (m >= brut) return { scale: "millisecond", step: m };
  for (const m of [1, 2, 5, 10, 15, 30]) if (m * 1000 >= brut) return { scale: "second", step: m };
  return { scale: "minute", step: 1 };
}
let dernierPas = 0;
function ajusterAxe() {
  if (!tl) return;
  const w = tl.getWindow(), et = (w.end - w.start) / JOUR, pas = pasAxe(et, elTl.clientWidth || 900);
  const k = pas.scale + pas.step;
  if (k !== dernierPas) { dernierPas = k; tl.setOptions({ timeAxis: pas }); }
}

function zoom(f) {
  if (!tl) return;
  const w = tl.getWindow(), c = (w.start.valueOf() + w.end.valueOf()) / 2, h = (w.end - w.start) * f / 2;
  tl.setWindow(new Date(c - h), new Date(c + h), { animation: { duration: 250 } });
}
function deplier(v) {
  if (!groupes) return;
  groupes.forEach((g) => { if (g.nestedGroups) groupes.update({ id: g.id, showNested: v }); });
}
document.getElementById("b_plus").onclick = () => zoom(0.6);
document.getElementById("b_moins").onclick = () => zoom(1.6);
document.getElementById("b_tout").onclick = () => tl && tl.fit({ animation: { duration: 300 } });
document.getElementById("b_ouvrir").onclick = () => deplier(true);
document.getElementById("b_fermer").onclick = () => deplier(false);
document.getElementById("b_gauche").onclick = () => { if (!tl) return; const w = tl.getWindow(), s = (w.end - w.start) * 0.3; tl.setWindow(new Date(w.start - s), new Date(w.end - s)); };
document.getElementById("b_droite").onclick = () => { if (!tl) return; const w = tl.getWindow(), s = (w.end - w.start) * 0.3; tl.setWindow(new Date(w.start.valueOf() + s), new Date(w.end.valueOf() + s)); };

window.addEventListener("message", (ev) => {
  const m = ev.data;
  if (!m || m.type !== "streamlit:render") return;
  const a = m.args || {};
  if (a.cle === cleCourante && tl) { hauteur(); return; }
  cleCourante = a.cle;
  construire(a);
});
envoyer("streamlit:componentReady", { apiVersion: 1 });
new ResizeObserver(() => hauteur()).observe(document.body);
// un Gantt dessiné dans un onglet caché a une largeur nulle : le redessiner quand il devient visible
let largeurPrec = 0;
new ResizeObserver(() => {
  const l = elTl.clientWidth;
  if (tl && l > 0 && Math.abs(l - largeurPrec) > 2) { largeurPrec = l; tl.redraw(); ajusterAxe(); }
}).observe(elTl);
