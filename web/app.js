"use strict";

const API = (window.MIDDAGSKOS_API || "/api").replace(/\/$/, "");
const PROFIL_NOKKEL = "middagskos-profil-v1";
const RULLING = window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth";
const $ = (id) => document.getElementById(id);
let skjema, indeks, opptatt = false, menyKlar = false, menySekvens = 0, kvoteSekvens = 0;
let forslag = null, midlertidigId = null, tilgjengeligePorsjoner = [];

function element(tag, tekst, klasse) {
  const e = document.createElement(tag);
  if (tekst !== undefined) e.textContent = tekst;
  if (klasse) e.className = klasse;
  return e;
}

function melding(tekst, feil = false) {
  $("melding").textContent = tekst;
  $("melding").className = feil ? "melding feil" : "melding";
  $("melding").setAttribute("role", feil ? "alert" : "status");
  $("melding").hidden = !tekst;
}

async function hent(sti, valg = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), valg.method === "POST" ? 120000 : 20000);
  try {
    const svar = await fetch(API + sti, {
      ...valg, signal: controller.signal,
      headers: { ...(valg.body ? { "Content-Type": "application/json" } : {}), ...(valg.headers || {}) },
    });
    let data;
    try { data = await svar.json(); } catch (_) { throw new Error("Vi fikk et uventet svar. Prøv igjen om litt."); }
    if (!svar.ok) throw new Error(data.feil || `Tjenesten svarte med en feil (${svar.status}). Prøv igjen om litt.`);
    return data;
  } catch (feil) {
    if (feil.name === "AbortError") throw new Error("Dette tok for lang tid. Prøv igjen om litt; et KI-forsøk kan ha brukt kvote.");
    if (feil instanceof TypeError) throw new Error("Fikk ikke kontakt. Sjekk nettforbindelsen og prøv igjen.");
    throw feil;
  } finally { clearTimeout(timer); }
}

function brukerId() {
  if (midlertidigId) return midlertidigId;
  try { midlertidigId = localStorage.getItem("middagskos-bruker"); } catch (_) { /* Bruk siden uten lokal lagring. */ }
  if (!/^[A-Za-z0-9-]{8,64}$/.test(midlertidigId || "")) {
    midlertidigId = crypto.randomUUID ? crypto.randomUUID() : `bruker-${Date.now()}-${Math.random().toString(16).slice(2)}`;
    try { localStorage.setItem("middagskos-bruker", midlertidigId); } catch (_) { /* IP-grensen gjelder fortsatt. */ }
  }
  return midlertidigId;
}

function ukeTekst(uke) {
  const m = /^(\d{4})-W(\d{2})$/.exec(uke);
  return m ? `Uke ${Number(m[2])}, ${m[1]}` : uke;
}

function validerProfil(p) {
  if (!p || typeof p !== "object" || Array.isArray(p) || p.versjon !== 1 ||
      Object.keys(p).some((k) => !(k in skjema.standard))) throw new Error("Den lagrede profilen kan ikke leses. Velg på nytt og lagre en ny profil.");
  const profil = structuredClone(skjema.standard);
  Object.assign(profil, p);
  for (const [k, regel] of Object.entries(skjema.tall)) {
    const verdi = profil[k];
    if (verdi === null && regel.valgfritt) continue;
    if (!Number.isInteger(verdi) || verdi < regel.min || verdi > regel.maks)
      throw new Error(`${regel.navn}: velg et heltall mellom ${regel.min} og ${regel.maks}.`);
  }
  if (!Object.hasOwn(skjema.valg.kosthold, profil.kosthold)) throw new Error("Velg et kosthold fra listen.");
  for (const k of ["glutenfri", "laktosefri"]) {
    if (typeof profil[k] !== "boolean") throw new Error("Kostholdsvalgene kan ikke leses. Velg dem på nytt.");
  }
  for (const k of ["unnga_protein", "favoritter", "unnga_tilbehor"]) {
    if (!Array.isArray(profil[k]) || profil[k].length > Object.keys(skjema.valg[k]).length ||
        profil[k].some((v) => typeof v !== "string" || !Object.hasOwn(skjema.valg[k], v)))
      throw new Error("Et lagret matvalg støttes ikke. Velg på nytt.");
  }
  if (profil.fisk_min > profil.antall_retter) throw new Error("Du kan ikke be om flere fiskemiddager enn middager totalt.");
  if (profil.fisk_min && (profil.kosthold === "vegetar" || profil.unnga_protein.includes("fisk")))
    throw new Error("Du har både bedt om fisk og valgt den bort. Endre ett av valgene.");
  if (profil.kosthold === "vegetar" && profil.unnga_protein.includes("vegetar"))
    throw new Error("Du har både valgt vegetar og valgt vegetarretter bort.");
  return profil;
}

function lesProfil() {
  const p = structuredClone(skjema.standard);
  for (const e of document.querySelectorAll("[data-profil]")) {
    const k = e.dataset.profil;
    p[k] = e.type === "checkbox" ? e.checked : k in skjema.tall ? (e.value === "" ? null : Number(e.value)) : e.value;
  }
  for (const k of ["unnga_protein", "favoritter", "unnga_tilbehor"])
    p[k] = Array.from($(k).querySelectorAll("input:checked"), (e) => e.value);
  return validerProfil(p);
}

function visProfil(data) {
  const p = validerProfil(data);
  for (const e of document.querySelectorAll("[data-profil]")) {
    const verdi = p[e.dataset.profil];
    if (e.type === "checkbox") e.checked = verdi;
    else e.value = verdi === null ? "" : String(verdi);
  }
  for (const k of ["unnga_protein", "favoritter", "unnga_tilbehor"])
    for (const e of $(k).querySelectorAll("input")) e.checked = p[k].includes(e.value);
}

function klargjorSkjema() {
  $("kosthold").replaceChildren(...Object.entries(skjema.valg.kosthold).map(([id, navn]) => {
    const o = element("option", navn); o.value = id; return o;
  }));
  for (const k of ["unnga_protein", "favoritter", "unnga_tilbehor"]) {
    $(k).replaceChildren(...Object.entries(skjema.valg[k]).map(([id, navn]) => {
      const label = element("label");
      const input = element("input"); input.type = "checkbox"; input.value = id; input.id = `${k}-${id}`;
      label.append(input, element("span", navn)); return label;
    }));
  }
  visProfil(skjema.standard);
  try {
    const lagret = localStorage.getItem(PROFIL_NOKKEL);
    if (lagret) {
      $("slett").disabled = false;
      const data = JSON.parse(lagret);
      visProfil(data.profil);
      if (Object.hasOwn(indeks.leverandorer, data.leverandor)) $("leverandor").value = data.leverandor;
      $("lagringsstatus").textContent = "Lagrede valg er hentet fra denne nettleseren.";
    }
  } catch (_) {
    $("lagringsstatus").textContent = "Lagring er blokkert, eller profilen kunne ikke leses. Du kan fortsatt velge middager.";
  }
}

function settTilgjengelighet() {
  $("arbeidsfelt").disabled = opptatt || !skjema;
  for (const id of ["knapp-regler", "knapp-ki", "knapp-tolk", "lagre"])
    $(id).disabled = opptatt || !menyKlar;
  $("bruk-tolking").disabled = opptatt || !forslag || !$("tolk-bekreft").checked;
}

async function lastKvote() {
  const sekvens = ++kvoteSekvens;
  if (!menyKlar) return;
  try {
    const k = await hent(`/kvote?bruker=${encodeURIComponent(brukerId())}&leverandor=${encodeURIComponent($("leverandor").value)}&uke=${encodeURIComponent($("uke").value)}`);
    if (sekvens === kvoteSekvens) $("kvote").textContent = `${k.gjenstaar} av ${k.gratis_per_uke} gratis KI-valg igjen for ${ukeTekst(k.uke).toLowerCase()}. Å velge uten KI er alltid gratis.`;
  } catch (_) {
    if (sekvens === kvoteSekvens) $("kvote").textContent = "Kvoten kunne ikke hentes nå. Du kan fortsatt velge uten KI.";
  }
}

function endret() {
  $("resultat").hidden = true;
  $("lagringsstatus").textContent = "Valgene er endret. Lagre hvis du vil bruke dem neste gang.";
}

function tilpassPorsjoner() {
  if (!tilgjengeligePorsjoner.length) return;
  const naverende = Number($("porsjoner").value);
  for (const option of $("porsjoner").options) option.disabled = !tilgjengeligePorsjoner.includes(Number(option.value));
  if (!tilgjengeligePorsjoner.includes(naverende)) {
    const antall = tilgjengeligePorsjoner.includes(4) ? 4 : tilgjengeligePorsjoner[0];
    $("porsjoner").value = String(antall);
    const tekst = `Denne menyen finnes for ${tilgjengeligePorsjoner.join(", ")} personer. Vi har satt ${antall}; se over valget før du fortsetter.`;
    melding(tekst);
    return tekst;
  }
}

async function lastMeny(byttUker = false) {
  const sekvens = ++menySekvens;
  menyKlar = false; settTilgjengelighet(); $("resultat").hidden = true;
  $("menystatus").textContent = "Henter publisert meny …";
  $("kvote").textContent = "";
  ++kvoteSekvens;
  const lev = $("leverandor").value;
  const info = indeks.leverandorer[lev];
  if (byttUker) {
    $("uke").replaceChildren(...Object.keys(info.uker || {}).sort().map((uke) => {
      const o = element("option", ukeTekst(uke) + (uke === info.standard ? (lev === "oda" ? " · siste tips" : " · anbefalt uke") : ""));
      o.value = uke; o.selected = uke === info.standard; return o;
    }));
  }
  $("leverandorinfo").textContent = lev === "kokkeloren"
    ? "Kokkeløren er en fast kasse med tre retter. Vi viser hvilke som passer – du kan ikke bestille bare disse rettene separat."
    : lev === "oda" ? "Oda viser fire middagstips for inneværende uke. Dette er ikke en matkasse eller en framtidig salgsuke."
      : "Forslagene bestiller du selv hos leverandøren. Kontroller alltid pris, frist og tilgjengelighet der.";
  try {
    if (!$("uke").value) throw new Error("Ingen meny er publisert for denne leverandøren ennå.");
    const data = await hent(`/meny/${encodeURIComponent(lev)}/${encodeURIComponent($("uke").value)}`);
    if (sekvens !== menySekvens) return;
    if (!Array.isArray(data.retter) || !data.retter.length) throw new Error("Denne menyen er tom. Prøv en annen uke.");
    tilgjengeligePorsjoner = [...new Set(data.retter.flatMap((r) => r.porsjoner || []))].filter((n) => Number.isInteger(n) && n >= 1 && n <= 6).sort((a, b) => a - b);
    for (const option of $("porsjoner").options) option.disabled = false;
    tilpassPorsjoner();
    const dato = new Date(data.publisert || info.uker[$("uke").value]?.hentet);
    const tidsstempel = Number.isNaN(dato.getTime()) ? "Publiseringstidspunkt er ikke oppgitt" : `Menydata publisert ${dato.toLocaleString("nb-NO", { dateStyle: "short", timeStyle: "short" })}`;
    $("menystatus").textContent = `${data.retter.length} retter · ${tidsstempel}. Menyen kan endres hos leverandøren.`;
    menyKlar = true;
  } catch (feil) {
    if (sekvens !== menySekvens) return;
    $("menystatus").textContent = feil.message;
    melding(feil.message, true);
  } finally {
    if (sekvens === menySekvens) {
      settTilgjengelighet();
      if (!$("panel-ki").hidden) lastKvote();
    }
  }
}

function byttFane(ki, fokuser = false) {
  for (const [id, aktiv] of [["fane-regler", !ki], ["fane-ki", ki]]) {
    $(id).setAttribute("aria-selected", String(aktiv)); $(id).tabIndex = aktiv ? 0 : -1;
    if (aktiv && fokuser) $(id).focus();
  }
  $("panel-regler").hidden = ki; $("panel-ki").hidden = !ki;
  if (ki) lastKvote();
}

function tryggUrl(verdi) {
  try { const url = new URL(verdi); return ["https:", "http:"].includes(url.protocol) ? url.href : null; }
  catch (_) { return null; }
}

function visResultat(res) {
  const r = $("resultat"); r.replaceChildren(); r.hidden = false;
  const hode = element("div", undefined, "resultathode");
  const tekst = element("div");
  tekst.append(element("p", `${res.modus === "ki" ? "MED KI-HJELP" : "VALGT UTEN KI"} · ${indeks.leverandorer[res.leverandor]?.navn || res.leverandor}`, "overlinje"));
  const tittel = element("h2", `${res.valgt.length} middager som passer`); tittel.id = "resultat-tittel"; tittel.tabIndex = -1;
  tekst.append(tittel, element("p", `${ukeTekst(res.uke)} · ${res.porsjoner} personer. Forslag, ikke en bestilling.`, "liten"));
  const skriv = element("button", "Skriv ut forslagene", "knapp sekundaer"); skriv.addEventListener("click", () => window.print());
  hode.append(tekst, skriv); r.append(hode);
  for (const a of res.advarsler || []) r.append(element("p", a, "advarsel"));
  if (!res.valgt.length) r.append(element("p", "Ingen retter passer alle valgene nå. Se forklaringene under, prøv en annen uke eller juster et valgfritt ønske. Behold nødvendige allergikrav.", "advarsel"));
  if (["kokkeloren", "oda"].includes(res.leverandor)) r.append(element("p", $("leverandorinfo").textContent, "merknad"));
  const liste = element("ol", undefined, "retter");
  for (const [nr, v] of res.valgt.entries()) {
    const li = element("li", undefined, "rettkort");
    const bilde = tryggUrl(v.bilde);
    if (bilde) {
      const img = element("img"); img.src = bilde; img.alt = ""; img.loading = "lazy";
      img.addEventListener("error", () => { img.hidden = true; }); li.append(img);
    }
    const innhold = element("div", undefined, "rettinnhold");
    const tillegg = v.tillegg_kr == null ? "Tillegg ukjent" : v.tillegg_kr ? `+${v.tillegg_kr} kr per rett` : "Ingen pristillegg";
    innhold.append(element("p", `MIDDAG ${nr + 1} · ${tillegg}`, "rettmeta"));
    const h3 = element("h3"); const url = tryggUrl(v.lenke);
    if (url) {
      const a = element("a", v.navn); a.href = url; a.target = "_blank"; a.rel = v.annonselenke ? "sponsored noopener" : "noopener";
      h3.append(a);
    } else h3.textContent = v.navn;
    innhold.append(h3);
    if (v.annonselenke) innhold.append(element("span", "Annonselenke", "merke"));
    const hvorfor = element("ul", undefined, "hvorfor");
    for (const grunn of (v.hvorfor_valgt || []).slice(0, 4)) hvorfor.append(element("li", grunn));
    if (!hvorfor.children.length) hvorfor.append(element("li", "Passer valgene dine og gir variasjon i uka."));
    innhold.append(hvorfor);
    if (url) {
      const a = element("a", "Se retten hos leverandøren ↗", "tekstlenke");
      a.href = url; a.target = "_blank"; a.rel = v.annonselenke ? "sponsored noopener" : "noopener"; innhold.append(a);
    }
    li.append(innhold); liste.append(li);
  }
  r.append(liste);
  if ((res.forkastet || []).length) {
    const detaljer = element("details", undefined, "resultatdetaljer");
    detaljer.append(element("summary", `Hvorfor ble ${res.forkastet.length} andre retter valgt bort?`));
    const ul = element("ul");
    for (const v of res.forkastet) ul.append(element("li", `${v.navn}: ${(v.hvorfor_forkastet || []).join("; ")}`));
    detaljer.append(ul); r.append(detaljer);
  }
  if (res.opplysning_annonselenker) r.append(element("p", res.opplysning_annonselenker, "liten"));
  tittel.focus({ preventScroll: true }); r.scrollIntoView({ block: "start", behavior: RULLING });
}

async function kjor(modus) {
  if (opptatt || !menyKlar) return;
  melding("");
  let kropp;
  try {
    kropp = { leverandor: $("leverandor").value, uke: $("uke").value, profil: lesProfil() };
    if (modus !== "regler") {
      kropp.onsker = $("onsker").value.trim();
      if (!kropp.onsker) throw new Error("Skriv noen ord om hva dere liker, eller lån et eksempel under.");
      kropp.bruker = brukerId();
    }
  } catch (feil) { melding(feil.message, true); $("melding").scrollIntoView({ block: "center" }); return; }
  opptatt = true; settTilgjengelighet(); $("slett").disabled = true;
  $("arbeidsstatus").textContent = modus === "tolk" ? "Gjør ønskene dine til et forslag du kan kontrollere …" : "Finner middager som passer dere …";
  $("arbeidsstatus").hidden = false;
  if (modus === "tolk") {
    forslag = null; $("tolking").hidden = true; $("tolk-bekreft").checked = false;
  }
  try {
    const data = await hent(modus === "tolk" ? "/tolk-onsker" : modus === "ki" ? "/velg-ki" : "/velg", {
      method: "POST", body: JSON.stringify(kropp),
    });
    if (modus === "tolk") {
      forslag = validerProfil(data.profil);
      $("tolk-oppsummering").replaceChildren(...data.oppsummering.map((s) => element("li", s)));
      $("tolk-advarsler").replaceChildren(...(data.advarsler || []).map((s) => element("p", s, "advarsel")));
      $("tolking").hidden = false;
      $("tolk-tittel").focus({ preventScroll: true });
      $("tolking").scrollIntoView({ block: "center", behavior: RULLING });
    } else visResultat(data);
  } catch (feil) {
    melding(feil.message, true); $("melding").scrollIntoView({ block: "center", behavior: RULLING });
  } finally {
    opptatt = false; $("arbeidsstatus").hidden = true; settTilgjengelighet();
    try { $("slett").disabled = !localStorage.getItem(PROFIL_NOKKEL); } catch (_) { $("slett").disabled = true; }
    if (modus !== "regler") lastKvote();
  }
}

function eksempler() {
  const alle = window.MIDDAGSKOS_EKSEMPLER || [];
  for (const kategori of new Set(alle.map((e) => e[0]))) {
    const o = element("option", kategori); o.value = kategori; $("eksempel-filter").append(o);
  }
  for (const [kategori, navn, tekst] of alle) {
    const kort = element("article", undefined, "eksempelkort"); kort.dataset.kategori = kategori;
    kort.append(element("span", kategori, "etikett"), element("h3", navn), element("p", tekst));
    const knapp = element("button", "Bruk denne teksten ↗", "knapp sekundaer");
    knapp.setAttribute("aria-label", `Bruk eksempel: ${navn}`);
    knapp.addEventListener("click", () => {
      if (opptatt) return;
      byttFane(true); $("onsker").value = tekst; oppdaterTekst();
      $("onsker").focus({ preventScroll: true }); $("smak-tittel").scrollIntoView({ block: "start" });
      melding("Eksempelet er satt inn. Endre teksten som du vil; ingenting er sendt til KI ennå.");
    });
    kort.append(knapp); $("eksempler").append(kort);
  }
}

function oppdaterTekst() {
  $("tegn").textContent = `${$("onsker").value.length} / 2000 tegn`;
  forslag = null; $("tolking").hidden = true; $("tolk-bekreft").checked = false; settTilgjengelighet();
}

$("fane-regler").addEventListener("click", () => byttFane(false));
$("fane-ki").addEventListener("click", () => byttFane(true));
for (const id of ["fane-regler", "fane-ki"]) $(id).addEventListener("keydown", (e) => {
  if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
    e.preventDefault(); byttFane(e.key === "End" || (e.key !== "Home" && id === "fane-regler"), true);
  }
});
$("knapp-regler").addEventListener("click", () => kjor("regler"));
$("knapp-ki").addEventListener("click", () => kjor("ki"));
$("knapp-tolk").addEventListener("click", () => kjor("tolk"));
$("tolk-bekreft").addEventListener("change", settTilgjengelighet);
$("onsker").addEventListener("input", oppdaterTekst);
$("bruk-tolking").addEventListener("click", () => {
  if (!forslag || !$("tolk-bekreft").checked) return;
  visProfil(forslag); const porsjonsmelding = tilpassPorsjoner(); byttFane(false, true); endret();
  forslag = null; $("tolking").hidden = true; $("tolk-bekreft").checked = false;
  melding((porsjonsmelding ? porsjonsmelding + " " : "") + "Valgene er satt inn. Se over dem, prøv «Finn middager uten KI» og lagre på enheten hvis du vil beholde dem.");
  $("smak-tittel").scrollIntoView({ block: "start" });
});
$("arbeidsfelt").addEventListener("change", (e) => {
  if (e.target.matches("[data-profil], .valgbrikker input")) endret();
});
$("leverandor").addEventListener("change", () => { endret(); lastMeny(true); });
$("uke").addEventListener("change", () => lastMeny());
$("eksempel-filter").addEventListener("change", () => {
  for (const kort of $("eksempler").children) kort.hidden = $("eksempel-filter").value !== "alle" && kort.dataset.kategori !== $("eksempel-filter").value;
});
$("lagre").addEventListener("click", () => {
  let p;
  try { p = lesProfil(); } catch (feil) { melding(feil.message, true); return; }
  try {
    localStorage.setItem(PROFIL_NOKKEL, JSON.stringify({ profil: p, leverandor: $("leverandor").value }));
    $("lagringsstatus").textContent = "Lagret på denne enheten. Klart til neste middagsuke.";
    $("slett").disabled = false;
    melding("Valgene er lagret i denne nettleseren. Teksten til KI er ikke lagret.");
  } catch (_) {
    melding("Nettleseren tillater ikke lagring. Du kan bruke valgene nå, men de blir ikke husket til neste besøk.", true);
  }
});
$("slett").addEventListener("click", () => {
  if (!window.confirm("Slette den lagrede Middagskos-profilen og sette valgene tilbake? Andre nettleserdata og KI-kvoten endres ikke.")) return;
  try {
    localStorage.removeItem(PROFIL_NOKKEL); visProfil(skjema.standard); tilpassPorsjoner();
    $("slett").disabled = true; $("lagringsstatus").textContent = "Profilen er slettet. Du bruker nøytrale valg.";
    forslag = null; $("tolking").hidden = true; $("resultat").hidden = true;
    melding("Den lagrede profilen er slettet fra denne nettleseren.");
  } catch (_) { melding("Kunne ikke slette profilen. Sjekk nettleserens innstillinger for nettsteddata.", true); }
});

async function start() {
  eksempler();
  try {
    [skjema, indeks] = await Promise.all([hent("/innstillinger"), hent("/uker")]);
    const leverandorer = Object.entries(indeks.leverandorer || {});
    if (!leverandorer.length) throw new Error("Ingen menyer er publisert ennå. Prøv igjen senere.");
    $("leverandor").replaceChildren(...leverandorer.map(([id, info]) => {
      const o = element("option", info.navn || id); o.value = id; return o;
    }));
    if (indeks.leverandorer.godtlevert) $("leverandor").value = "godtlevert";
    klargjorSkjema(); await lastMeny(true);
  } catch (feil) {
    $("arbeidsfelt").disabled = true;
    melding(`${feil.message} Last siden på nytt for å prøve igjen. Bruksanvisningen og eksemplene kan fortsatt leses.`, true);
  }
}
start();
