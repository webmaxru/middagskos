"use strict";

const API = (window.MIDDAGSKOS_API || "/api").replace(/\/$/, "");
const $ = (id) => document.getElementById(id);

// Anonym bruker-ID for KI-kvoten (ingen innlogging, ingen personopplysninger).
function brukerId() {
  let id = localStorage.getItem("middagskos-bruker");
  if (!id) {
    id = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2));
    localStorage.setItem("middagskos-bruker", id);
  }
  return id;
}

async function hent(sti, valg = {}) {
  const svar = await fetch(API + sti, {
    ...valg,
    headers: { "Content-Type": "application/json", ...(valg.headers || {}) },
  });
  let data = {};
  try { data = await svar.json(); } catch (_) { /* tomt svar */ }
  if (!svar.ok) throw new Error(data.feil || `Noe gikk galt (HTTP ${svar.status}).`);
  return data;
}

function ukeTekst(uke) {
  const m = /^(\d{4})-W(\d{2})$/.exec(uke);
  return m ? `Uke ${Number(m[2])}, ${m[1]}` : uke;
}

async function lastUker() {
  try {
    const indeks = await hent("/uker");
    // Leverandørlisten følger det som faktisk er publisert (nye leverandører dukker opp automatisk).
    const levValg = $("leverandor");
    const navn = Object.entries(indeks.leverandorer || {});
    if (navn.length && levValg.dataset.fylt !== "1") {
      const valgt = levValg.value;
      levValg.innerHTML = "";
      for (const [id, info] of navn) {
        const o = document.createElement("option");
        o.value = id; o.textContent = info.navn || id; o.selected = id === valgt;
        levValg.appendChild(o);
      }
      levValg.dataset.fylt = "1";
    }
    const lev = levValg.value;
    const info = (indeks.leverandorer || {})[lev];
    const valg = $("uke");
    valg.innerHTML = "";
    const uker = info ? Object.keys(info.uker || {}).sort() : [];
    if (!uker.length) {
      valg.innerHTML = '<option value="neste">Neste uke</option>';
      return;
    }
    for (const uke of uker) {
      const o = document.createElement("option");
      o.value = uke;
      o.textContent = ukeTekst(uke) + (uke === info.standard ? (lev === "oda" ? " (siste tips)" : " (neste)") : "");
      if (uke === info.standard) o.selected = true;
      valg.appendChild(o);
    }
  } catch (feil) {
    visFeil(feil.message);
  }
}

async function lastKvote() {
  try {
    const k = await hent(`/kvote?bruker=${encodeURIComponent(brukerId())}&leverandor=${$("leverandor").value}`);
    $("kvote").textContent = `Gratis KI-valg igjen denne uka: ${k.gjenstaar} av ${k.gratis_per_uke}.`;
  } catch (_) {
    $("kvote").textContent = "";
  }
}

function element(tag, tekst, klasse) {
  const e = document.createElement(tag);
  if (tekst !== undefined) e.textContent = tekst;
  if (klasse) e.className = klasse;
  return e;
}

function visFeil(melding) {
  const r = $("resultat");
  r.innerHTML = "";
  r.appendChild(element("p", melding, "feil"));
}

function visResultat(res) {
  const r = $("resultat");
  r.innerHTML = "";
  const kort = element("div", undefined, "kort");
  kort.appendChild(element("h2", `${res.valgt.length} middager – ${ukeTekst(res.uke)}`));
  for (const a of res.advarsler || []) kort.appendChild(element("p", "⚠️ " + a, "advarsel"));

  const liste = element("ol", undefined, "retter");
  for (const v of res.valgt) {
    const li = document.createElement("li");
    if (v.bilde) {
      const img = document.createElement("img");
      img.src = v.bilde; img.alt = ""; img.loading = "lazy";
      li.appendChild(img);
    }
    const tekst = element("div");
    const tittel = element("h3");
    if (v.lenke) {
      const a = element("a", v.navn);
      a.href = v.lenke; a.target = "_blank"; a.rel = v.annonselenke ? "sponsored noopener" : "noopener";
      tittel.appendChild(a);
      if (v.annonselenke) tittel.appendChild(element("span", "annonselenke", "merke"));
    } else {
      tittel.textContent = v.navn;
    }
    tekst.appendChild(tittel);
    const tillegg = v.tillegg_kr ? `+${v.tillegg_kr} kr` : "ingen tillegg";
    tekst.appendChild(element("p", `${v.hovedprotein} · ${tillegg}`, "liten"));
    const hvorfor = element("ul", undefined, "hvorfor");
    for (const g of v.hvorfor_valgt || []) hvorfor.appendChild(element("li", g));
    tekst.appendChild(hvorfor);
    li.appendChild(tekst);
    liste.appendChild(li);
  }
  kort.appendChild(liste);

  if ((res.forkastet || []).length) {
    const d = element("details");
    d.appendChild(element("summary", `Hvorfor ble ${res.forkastet.length} retter forkastet?`));
    const ul = element("ul", undefined, "liten");
    for (const v of res.forkastet) ul.appendChild(element("li", `${v.navn}: ${(v.hvorfor_forkastet || []).join("; ")}`));
    d.appendChild(ul);
    kort.appendChild(d);
  }
  if (res.opplysning_annonselenker) kort.appendChild(element("p", res.opplysning_annonselenker, "liten"));
  r.appendChild(kort);
}

async function velg(modus) {
  const knapp = modus === "ki" ? $("knapp-ki") : $("knapp-regler");
  knapp.disabled = true;
  const opprinnelig = knapp.textContent;
  knapp.textContent = "Velger …";
  try {
    const kropp = {
      leverandor: $("leverandor").value,
      uke: $("uke").value,
      porsjoner: Number($("porsjoner").value),
    };
    let res;
    if (modus === "ki") {
      kropp.onsker = $("onsker").value;
      kropp.bruker = brukerId();
      res = await hent("/velg-ki", { method: "POST", body: JSON.stringify(kropp) });
      lastKvote();
    } else {
      if ($("regler").value.trim()) kropp.regler_toml = $("regler").value;
      res = await hent("/velg", { method: "POST", body: JSON.stringify(kropp) });
    }
    visResultat(res);
  } catch (feil) {
    visFeil(feil.message);
  } finally {
    knapp.disabled = false;
    knapp.textContent = opprinnelig;
  }
}

function byttFane(ki) {
  $("fane-regler").setAttribute("aria-selected", String(!ki));
  $("fane-ki").setAttribute("aria-selected", String(ki));
  $("panel-regler").hidden = ki;
  $("panel-ki").hidden = !ki;
  if (ki) lastKvote();
}

$("fane-regler").addEventListener("click", () => byttFane(false));
$("fane-ki").addEventListener("click", () => byttFane(true));
$("knapp-regler").addEventListener("click", () => velg("regler"));
$("knapp-ki").addEventListener("click", () => velg("ki"));
$("leverandor").addEventListener("change", () => { lastUker(); });
lastUker();
