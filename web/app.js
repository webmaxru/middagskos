"use strict";

(() => {
  const API = (window.MIDDAGSKOS_API || "/api").replace(/\/$/, "");
  const PROFIL_NOKKEL = "middagskos-profil-v1";
  const MAKS_JSON_TEGN = 200000;
  const VALGGRUPPER = ["unnga_protein", "favoritter", "unnga_tilbehor"];
  const IDEER = ["Ingen svin", "Grønn middagsuke", "Mer fisk i hverdagen", "Litt av det alle liker"];
  const TOMT_FILTER = "Fant ingen faste valg å lagre i teksten – KI valgte likevel ut fra ordene dine.";
  const $ = (id) => document.getElementById(id);
  const redusertBevegelse = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const rulling = () => (redusertBevegelse() ? "instant" : "smooth");
  const tall = (n) => (Number.isFinite(Number(n)) ? Number(n) : 0).toLocaleString("nb-NO");
  const sek = (s, d = 1) => `${Number(s || 0).toLocaleString("nb-NO", { minimumFractionDigits: d, maximumFractionDigits: d })} s`;
  const siffer = (n, l = 2) => String(n).padStart(l, "0");
  const klokke = (d) => `${siffer(d.getHours())}:${siffer(d.getMinutes())}:${siffer(d.getSeconds())}.${siffer(d.getMilliseconds(), 3)}`;
  const maskert = (kropp) => ({ ...kropp, bruker: `${String(kropp.bruker).slice(0, 8)}…` });
  const logg = $("utvikler-logg");
  const tomTekst = logg.querySelector(".logg-tom");

  let skjema, indeks, opptatt = false, menyKlar = false, menySekvens = 0, kvoteSekvens = 0;
  let midlertidigId = null, tilgjengeligePorsjoner = [], lagretFilter = null;
  let loggGen = 0, loggKo = Promise.resolve(), sesjon = [], tokenSum = { inn: 0, ut: 0 }, sisteTokens = { inn: 0, ut: 0 };
  let epostToken = "", epostFormal = "", epostKonto = null, epostOpptatt = false;
  let privatLenke = null;
  function lesEpostLenke() {
    privatLenke = new URLSearchParams(location.hash.slice(1)).get("epost");
    if (privatLenke === null) return;
    epostFormal = ""; epostToken = ""; epostKonto = null;
    const treff = /^(bekreft|endre|stopp)\.([A-Za-z0-9_-]{43})$/.exec(privatLenke);
    if (treff) [, epostFormal, epostToken] = treff;
    history.replaceState(null, "", location.pathname + location.search + "#epost-konto");
  }
  lesEpostLenke();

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

  const apiFeil = (tekst, status, data) => Object.assign(new Error(tekst), { status, data });

  async function hent(sti, valg = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), valg.method === "POST" ? 120000 : 20000);
    try {
      const svar = await fetch(API + sti, {
        ...valg, signal: controller.signal,
        headers: { ...(valg.body ? { "Content-Type": "application/json" } : {}), ...(valg.headers || {}) },
      });
      let data;
      try { data = await svar.json(); } catch (_) { throw apiFeil("Vi fikk et uventet svar. Prøv igjen om litt.", svar.status); }
      if (!svar.ok) throw apiFeil((data && data.feil) || `Tjenesten svarte med en feil (${svar.status}). Prøv igjen om litt.`, svar.status, data);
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

  // Eldre lagrede profiler har tilleggsgrense i kroner: 0 betyr «unngå tillegg», alt annet «tillegg er greit».
  function migrerProfil(p) {
    if (!p || typeof p !== "object" || Array.isArray(p) || typeof p.maks_tillegg_kr !== "number") return p;
    const { maks_tillegg_kr: grense, ...rest } = p;
    return { ...rest, unnga_tillegg: typeof rest.unnga_tillegg === "boolean" ? rest.unnga_tillegg : grense === 0 };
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
    for (const k of ["unnga_tillegg", "glutenfri", "laktosefri"]) {
      if (typeof profil[k] !== "boolean") throw new Error("Kostholdsvalgene og pristillegget kan ikke leses. Velg dem på nytt.");
    }
    for (const k of VALGGRUPPER) {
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
    for (const k of VALGGRUPPER) p[k] = Array.from($(k).querySelectorAll("input:checked"), (e) => e.value);
    return validerProfil(p);
  }

  function visProfil(data) {
    const p = validerProfil(data);
    for (const e of document.querySelectorAll("[data-profil]")) {
      const verdi = p[e.dataset.profil];
      if (e.type === "checkbox") e.checked = verdi;
      else e.value = verdi === null ? "" : String(verdi);
    }
    for (const k of VALGGRUPPER)
      for (const e of $(k).querySelectorAll("input")) e.checked = p[k].includes(e.value);
    oppdaterMatvalg();
  }

  function lesLagret() {
    let rå;
    try { rå = localStorage.getItem(PROFIL_NOKKEL); }
    catch (_) { return { feil: "Lagring er blokkert i denne nettleseren. Du kan fortsatt velge middager, men valgene huskes ikke." }; }
    if (!rå) return null;
    try {
      const data = JSON.parse(rå);
      return { profil: validerProfil(migrerProfil(data.profil)), leverandor: typeof data.leverandor === "string" ? data.leverandor : "" };
    } catch (_) {
      return { feil: "Det lagrede filteret kunne ikke leses, så det er ikke brukt. Lagre et nytt filter for å erstatte det." };
    }
  }

  function lagreFilter(profil, leverandor) {
    try { localStorage.setItem(PROFIL_NOKKEL, JSON.stringify({ profil, leverandor })); }
    catch (_) { return false; }
    lagretFilter = { profil, leverandor };
    oppdaterLagret();
    return true;
  }

  function lagChip(klasse, tekst) {
    return element("li", tekst, `chip ${klasse}`);
  }

  function lagChips(p, sk) {
    const valg = sk.valg, chips = [];
    const antall = (n, ent, fl) => `${n} ${n === 1 ? ent : fl}`;
    const navn = (gruppe, v) => (valg[gruppe][v] || v).toLowerCase();
    chips.push(lagChip("chip-info", `${antall(p.porsjoner, "person", "personer")} · ${antall(p.antall_retter, "middag", "middager")}`));
    chips.push(lagChip("chip-pris", p.unnga_tillegg ? "Unngår pristillegg" : "Pristillegg er greit"));
    if (p.kosthold !== "alle") chips.push(lagChip("chip-info", valg.kosthold[p.kosthold] || p.kosthold));
    for (const v of p.unnga_protein) chips.push(lagChip("chip-unnga", `Ingen ${navn("unnga_protein", v)}`));
    for (const v of p.unnga_tilbehor) chips.push(lagChip("chip-unnga", `Uten ${navn("unnga_tilbehor", v)}`));
    for (const v of p.favoritter) chips.push(lagChip("chip-liker", `Liker ${navn("favoritter", v)}`));
    if (p.fisk_min) chips.push(lagChip("chip-info", `Minst ${antall(p.fisk_min, "fiskemiddag", "fiskemiddager")}`));
    if (p.pasta_maks === 0) chips.push(lagChip("chip-unnga", "Ingen pastamiddager"));
    else if (p.pasta_maks != null) chips.push(lagChip("chip-info", `Maks ${antall(p.pasta_maks, "pastamiddag", "pastamiddager")}`));
    if (p.maks_kcal != null) chips.push(lagChip("chip-info", `Maks ${tall(p.maks_kcal)} kcal`));
    if (p.min_protein != null) chips.push(lagChip("chip-info", `Minst ${tall(p.min_protein)} g protein`));
    if (p.glutenfri) chips.push(lagChip("chip-info", "Uten oppgitt gluten"));
    if (p.laktosefri) chips.push(lagChip("chip-info", "Uten oppgitt melk/laktose"));
    return chips;
  }

  function oppdaterMatvalg() {
    for (const [gruppe, id] of [["favoritter", "antall-favoritter"], ["unnga_tilbehor", "antall-tilbehor"]]) {
      const n = $(gruppe).querySelectorAll("input:checked").length;
      $(id).textContent = n ? `(${n} valgt)` : "";
    }
    const n = ["fisk_min", "pasta_maks", "maks_kcal", "min_protein", "glutenfri", "laktosefri"]
      .filter((id) => $(id).type === "checkbox" ? $(id).checked : $(id).value !== "" && (id !== "fisk_min" || Number($(id).value) > 0)).length;
    $("antall-utvidet").textContent = n ? `(${n} valgt)` : "";
    if (!skjema) return;
    try {
      $("aktive-valg").replaceChildren(...lagChips(lesProfil(), skjema));
      $("epost-valg").replaceChildren(element("li", $("leverandor").selectedOptions[0]?.textContent || "", "chip"),
        ...lagChips(lesProfil(), skjema));
      $("filterstatus").textContent = "Bruk «Finn middager» når valgene passer dere.";
    } catch (feil) {
      $("aktive-valg").replaceChildren();
      $("epost-valg").replaceChildren(element("li", feil.message));
      $("filterstatus").textContent = feil.message;
    }
  }

  function ugyldigResultat() {
    $("resultat").hidden = true;
    $("tomtilstand").hidden = false;
  }

  function oppdaterErstatter() {
    $("lagre-erstatter").hidden = !(lagretFilter && $("lagre-filter").checked);
  }

  function oppdaterLagret() {
    $("lagret-filter").hidden = !lagretFilter;
    $("lagret-chips").replaceChildren(...(lagretFilter ? lagChips(lagretFilter.profil, skjema) : []));
    oppdaterErstatter();
  }

  function klargjorSkjema() {
    $("kosthold").replaceChildren(...Object.entries(skjema.valg.kosthold).map(([id, navn]) => {
      const o = element("option", navn); o.value = id; return o;
    }));
    for (const k of VALGGRUPPER) {
      $(k).replaceChildren(...Object.entries(skjema.valg[k]).map(([id, navn]) => {
        const label = element("label");
        const input = element("input"); input.type = "checkbox"; input.value = id; input.id = `${k}-${id}`;
        const tekst = element("span", navn);
        label.append(input, tekst); return label;
      }));
    }
    visProfil(skjema.standard);
  }

  function settTilgjengelighet() {
    $("arbeidsfelt").disabled = opptatt || !skjema;
    for (const id of ["knapp-regler", "knapp-ki", "lagre", "bruk-lagret"]) $(id).disabled = opptatt || !menyKlar;
    $("slett").disabled = opptatt;
    $("nullstill").disabled = opptatt || !skjema;
    $("middagsliste").setAttribute("aria-busy", String(opptatt));
    $("knapp-regler").firstChild.textContent = opptatt ? "Finner middager … " : "Finn middager ";
    $("knapp-ki").textContent = opptatt ? "Velger middager …" : "Velg middager med KI";
  }

  async function lastKvote() {
    const sekvens = ++kvoteSekvens;
    if (!menyKlar) return;
    try {
      const k = await hent(`/kvote?bruker=${encodeURIComponent(brukerId())}&leverandor=${encodeURIComponent($("leverandor").value)}&uke=${encodeURIComponent($("uke").value)}`);
      if (sekvens === kvoteSekvens) $("kvote").textContent = `${k.gjenstaar} av ${k.gratis_per_uke} gratis KI-valg igjen for ${ukeTekst(k.uke).toLowerCase()}. «Velg selv» er alltid gratis.`;
    } catch (_) {
      if (sekvens === kvoteSekvens) $("kvote").textContent = "Kvoten kunne ikke hentes nå. Du kan fortsatt bruke «Velg selv», som alltid er gratis.";
    }
  }

  function endret() {
    ugyldigResultat();
    oppdaterMatvalg();
    $("tom-tittel").textContent = "Klar for et nytt utvalg.";
    if ($("aktive-valg").children.length) $("filterstatus").textContent = "Matvalgene er endret. Trykk «Finn middager» for nye forslag.";
    $("lagringsstatus").textContent = "Valgene er endret. Lagre hvis du vil bruke dem neste gang.";
  }

  function tilpassPorsjoner() {
    if (!tilgjengeligePorsjoner.length) return;
    const naverende = Number($("porsjoner").value);
    for (const option of $("porsjoner").options) option.disabled = !tilgjengeligePorsjoner.includes(Number(option.value));
    if (!tilgjengeligePorsjoner.includes(naverende)) {
      const antall = tilgjengeligePorsjoner.includes(4) ? 4 : tilgjengeligePorsjoner[0];
      $("porsjoner").value = String(antall);
      oppdaterMatvalg();
      const tekst = `Denne menyen finnes for ${tilgjengeligePorsjoner.join(", ")} personer. Vi har satt ${antall}; se over valget før du fortsetter.`;
      melding(tekst);
      return tekst;
    }
  }

  async function lastMeny(byttUker = false) {
    const sekvens = ++menySekvens;
    menyKlar = false; settTilgjengelighet(); ugyldigResultat();
    $("menystatus").textContent = "Henter publisert meny …";
    $("kvote").textContent = "";
    ++kvoteSekvens;
    const lev = $("leverandor").value;
    const info = indeks.leverandorer[lev];
    if (byttUker) {
      $("uke").replaceChildren(...Object.keys(info.uker || {}).sort().map((uke) => {
        const o = element("option", ukeTekst(uke));
        o.value = uke; o.selected = uke === info.standard; return o;
      }));
    }
    $("leverandorinfo").textContent = lev === "oda"
      ? "Oda viser fire middagstips for inneværende uke. Dette er ikke en matkasse eller en framtidig salgsuke."
      : "";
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
    for (const [id, aktiv] of [["fane-ki", ki], ["fane-regler", !ki]]) {
      $(id).setAttribute("aria-selected", String(aktiv)); $(id).tabIndex = aktiv ? 0 : -1;
      if (aktiv && fokuser) $(id).focus();
    }
    $("panel-ki").hidden = !ki; $("panel-regler").hidden = ki;
    $("handling-ki").hidden = !ki; $("handling-regler").hidden = ki;
    $("aktive-valg").hidden = ki;
    $("filterstatus").textContent = ki
      ? "I KI-modus styrer teksten matvalgene. Kontroller tolkningen når forslagene kommer."
      : "Bruk «Finn middager» når valgene passer dere.";
    if (ki) lastKvote();
  }

  function tryggUrl(verdi) {
    try { const url = new URL(verdi); return ["https:", "http:"].includes(url.protocol) ? url.href : null; }
    catch (_) { return null; }
  }

  function chipsFraFilter(filter) {
    try { return lagChips(validerProfil(filter.profil), skjema); }
    catch (_) { return (Array.isArray(filter.oppsummering) ? filter.oppsummering : []).map((s) => lagChip("chip-info", String(s))); }
  }

  function filterBlokk(filter, utfall) {
    const blokk = element("div", undefined, "filter-info");
    blokk.append(element("h3", "Slik tolket vi ønskene dine"));
    const chips = filter.tomt ? [] : chipsFraFilter(filter);
    if (chips.length) { const ul = element("ul", undefined, "chips"); ul.append(...chips); blokk.append(ul); }
    if (utfall) blokk.append(element("p", utfall, "lagret-merknad"));
    for (const a of filter.advarsler || []) blokk.append(element("p", a, "advarsel"));
    return blokk;
  }

  function visResultat(res, filterTekst, profil) {
    const ki = res.modus === "ki";
    const r = $("resultat"); r.replaceChildren(); r.hidden = false;
    $("tomtilstand").hidden = true;
    const lev = indeks.leverandorer[res.leverandor]?.navn || res.leverandor;
    const hode = element("div", undefined, "resultathode");
    const tekst = element("div");
    const overlinje = element("p", undefined, "overlinje");
    if (ki) {
      const merke = element("span", undefined, "ki-merke");
      merke.textContent = `Valgt med KI-hjelp · ${lev}`;
      overlinje.append(merke);
    } else overlinje.textContent = `Valgt etter filteret ditt · ${lev}`;
    const antall = res.valgt.length;
    const tittel = element("h2", `${antall} ${antall === 1 ? "middag" : "middager"} som passer`); tittel.id = "resultat-tittel"; tittel.tabIndex = -1;
    tekst.append(tittel, overlinje, element("p", `${ukeTekst(res.uke)} · ${res.porsjoner} ${res.porsjoner === 1 ? "person" : "personer"}. Forslag, ikke en bestilling.`, "liten"));
    const skriv = element("button", "Skriv ut forslagene", "knapp sekundaer"); skriv.type = "button";
    skriv.addEventListener("click", () => window.print());
    const endre = element("button", "Endre matvalg", "knapp diskret"); endre.type = "button";
    endre.addEventListener("click", () => {
      document.querySelector(".filterhode").scrollIntoView({ block: "start", behavior: rulling() });
      $(ki ? "fane-ki" : "fane-regler").focus({ preventScroll: true });
    });
    const handlinger = element("div", undefined, "knapper"); handlinger.append(endre, skriv);
    const alternativer = Array.isArray(res.ikke_valgt) ? res.ikke_valgt : [];
    if (alternativer.length) {
      const andre = element("button", `Se andre retter (${alternativer.length})`, "knapp sekundaer");
      andre.type = "button";
      andre.addEventListener("click", () => {
        $("alternativer").open = true;
        $("alternativer").scrollIntoView({ block: "start", behavior: rulling() });
        $("alternativer").querySelector("summary").focus({ preventScroll: true });
      });
      handlinger.prepend(andre);
    }
    hode.append(tekst, handlinger); r.append(hode);
    if (!ki && profil) {
      const detaljer = element("details", undefined, "resultatfiltre");
      detaljer.append(element("summary", "Se filtrene som ble brukt"));
      const ul = element("ul", undefined, "chips"); ul.append(...lagChips(profil, skjema));
      detaljer.append(ul); r.append(detaljer);
    }
    if (ki && res.filter && typeof res.filter === "object") r.append(filterBlokk(res.filter, filterTekst));
    const vist = new Set(ki && res.filter ? res.filter.advarsler || [] : []);
    for (const a of res.advarsler || []) if (!vist.has(a)) r.append(element("p", a, "advarsel"));
    if (!res.valgt.length) r.append(element("p", "Ingen retter passer alle valgene nå. Se forklaringene under, prøv en annen uke eller juster et valgfritt ønske. Behold nødvendige allergikrav.", "advarsel"));
    if (res.leverandor === "oda") r.append(element("p", $("leverandorinfo").textContent, "merknad"));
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
      innhold.append(element("p", `Middag ${nr + 1} · ${tillegg}`, "rettmeta"));
      const h3 = element("h3"); const url = tryggUrl(v.lenke);
      if (url) {
        const a = element("a", v.navn); a.href = url; a.target = "_blank"; a.rel = v.annonselenke ? "sponsored noopener" : "noopener";
        h3.append(a);
      } else h3.textContent = v.navn;
      innhold.append(h3);
      if (v.annonselenke) innhold.append(element("span", "Annonselenke", "merke"));
      const hvorfor = element("ul", undefined, "hvorfor");
      for (const grunn of (v.hvorfor_valgt || []).slice(0, 4))
        hvorfor.append(element("li", grunn.replace(/\s+\([+-]\d+(?:[.,]\d+)?\)$/, "")));
      if (!hvorfor.children.length) hvorfor.append(element("li", "Passer valgene dine og gir variasjon i uka."));
      innhold.append(hvorfor);
      if (url) {
        const a = element("a", "Se retten hos leverandøren ↗", "tekstlenke");
        a.href = url; a.target = "_blank"; a.rel = v.annonselenke ? "sponsored noopener" : "noopener"; innhold.append(a);
      }
      li.append(innhold); liste.append(li);
    }
    r.append(liste);
    if (alternativer.length) {
      const detaljer = element("details", undefined, "alternativer"); detaljer.id = "alternativer";
      detaljer.append(element("summary", `${alternativer.length} andre retter som passer matfiltrene`));
      detaljer.append(element("p", "Disse er godkjent av matfiltrene, men er ikke med i forslaget. Fiskemål og pastagrense gjelder hele middagslisten, så kontroller dem hvis du velger andre retter.", "liten"));
      const ul = element("ul", undefined, "alternativliste");
      for (const v of alternativer) {
        const li = element("li");
        const url = tryggUrl(v.lenke);
        if (url) {
          const a = element("a", v.navn); a.href = url; a.target = "_blank";
          a.rel = v.annonselenke ? "sponsored noopener" : "noopener"; li.append(a);
        } else li.append(element("span", v.navn));
        if (v.annonselenke) li.append(element("span", "Annonselenke", "merke"));
        const tillegg = v.tillegg_kr == null ? "Tillegg ukjent" : v.tillegg_kr ? `+${v.tillegg_kr} kr per rett` : "Ingen pristillegg";
        li.append(element("p", tillegg, "liten"));
        if (v.hvorfor_ikke_valgt) li.append(element("p", `Ikke med i forslaget: ${v.hvorfor_ikke_valgt}`, "liten"));
        ul.append(li);
      }
      detaljer.append(ul); r.append(detaljer);
    }
    if (res.valgt.some((v) => (v.hvorfor_valgt || []).some((g) => /\([+-]\d/.test(g)))) {
      const detaljer = element("details", undefined, "poengdetaljer");
      detaljer.append(element("summary", "Poeng og prioritering"));
      const ul = element("ul");
      for (const v of res.valgt) ul.append(element("li", `${v.navn}: ${(v.hvorfor_valgt || []).join("; ")}`));
      detaljer.append(ul); r.append(detaljer);
    }
    if ((res.forkastet || []).length) {
      const detaljer = element("details", undefined, "resultatdetaljer");
      detaljer.append(element("summary", `Hvorfor ble ${res.forkastet.length} andre retter valgt bort?`));
      const ul = element("ul");
      for (const v of res.forkastet) ul.append(element("li", `${v.navn}: ${(v.hvorfor_forkastet || []).join("; ")}`));
      detaljer.append(ul); r.append(detaljer);
    }
    if (res.opplysning_annonselenker) r.append(element("p", res.opplysning_annonselenker, "liten"));
    tittel.focus({ preventScroll: true });
  }

  const rullTilResultat = () => $("resultat").scrollIntoView({ block: "start", behavior: rulling() });

  // Filteret fra KI lagres bare i nettleseren og bare hvis brukeren har bedt om det; avkrysningen sendes aldri til serveren.
  function behandleFilter(filter, lagre, leverandor) {
    if (!filter || typeof filter !== "object") return "";
    if (filter.tomt) return lagretFilter && lagre ? `${TOMT_FILTER} Filteret du har lagret fra før er beholdt.` : TOMT_FILTER;
    if (!lagre) return "Filteret er ikke lagret. Kryss av for «Lagre som filter jeg kan bruke uten KI» hvis du vil beholde det til neste gang.";
    let profil;
    try { profil = validerProfil(filter.profil); }
    catch (_) { return "Filteret fra KI kunne ikke leses her, så det er ikke lagret. Bruk «Velg selv» hvis du vil lage filteret selv."; }
    if (!lagreFilter(profil, leverandor)) return "Nettleseren tillater ikke lagring, så filteret huskes ikke til neste besøk. Du kan fortsatt bruke det nå.";
    visProfil(profil); tilpassPorsjoner();
    $("lagringsstatus").textContent = "Filteret fra KI er lagret og fylt inn her. Endre valgene og trykk «Lagre filteret» hvis du vil justere det.";
    return "Filteret er lagret – neste gang trenger du ikke KI";
  }

  async function kjorRegler(knapp, beholdMelding = false) {
    if (opptatt || !menyKlar) return;
    if (!beholdMelding) melding("");
    let kropp;
    try { kropp = { leverandor: $("leverandor").value, uke: $("uke").value, profil: lesProfil() }; }
    catch (feil) { melding(feil.message, true); $("melding").scrollIntoView({ block: "center", behavior: rulling() }); return; }
    opptatt = true; settTilgjengelighet();
    $("resultat").hidden = true;
    $("arbeidsstatus").textContent = "Finner middager som passer dere …"; $("arbeidsstatus").hidden = false;
    let feilet = false;
    try {
      visResultat(await hent("/velg", { method: "POST", body: JSON.stringify(kropp) }), undefined, kropp.profil);
      rullTilResultat();
    } catch (feil) {
      feilet = true;
      melding(feil.message, true); $("melding").scrollIntoView({ block: "center", behavior: rulling() });
    } finally {
      opptatt = false; $("arbeidsstatus").hidden = true; settTilgjengelighet();
      if (feilet && knapp) knapp.focus({ preventScroll: true });
    }
  }

  const kiFeilTekst = (feil) => (/velg selv/i.test(feil.message) ? feil.message : `${feil.message} «Velg selv» er alltid gratis.`);

  async function kjorKi() {
    if (opptatt || !menyKlar) return;
    melding("");
    const onsker = $("onsker").value.trim();
    if (!onsker) {
      melding("Skriv noen ord om hva dere liker, eller lån et eksempel under.", true);
      $("melding").scrollIntoView({ block: "center", behavior: rulling() });
      $("onsker").focus({ preventScroll: true });
      return;
    }
    const lagre = $("lagre-filter").checked, sporing = !$("utvikler").hidden;
    const kropp = {
      leverandor: $("leverandor").value, uke: $("uke").value, onsker, bruker: brukerId(), tolk: true,
      porsjoner: Number($("porsjoner").value), antall_retter: Number($("antall_retter").value),
      unnga_tillegg: $("unnga_tillegg").checked,
    };
    if (sporing) kropp.logg = true;
    const gen = loggGen, tid0 = new Date(), t0 = performance.now();
    const innslag = { tid: tid0.toISOString(), foresporsel: { metode: "POST", sti: "/velg-ki", kropp: maskert(kropp) } };
    let ventRad, ticker, feilet = false;
    if (sporing) {
      sesjon.push(innslag);
      ventRad = loggRad("vent", { tid: tid0, tekst: ventetekst(0) });
      ventRad.setAttribute("aria-hidden", "true");
      const ventTekst = ventRad.querySelector(".logg-tekst");
      ticker = setInterval(() => { ventTekst.textContent = ventetekst((performance.now() - t0) / 1000); }, 100);
      loggSekvens([loggRad("klient", { tid: tid0, tekst: "→ POST /velg-ki", json: innslag.foresporsel.kropp }), ventRad], gen);
      logg.scrollIntoView({ block: "center", behavior: rulling() });
    }
    opptatt = true; settTilgjengelighet();
    $("resultat").hidden = true;
    $("arbeidsstatus").textContent = "Gjør ønskene dine om til et filter og velger middager …"; $("arbeidsstatus").hidden = false;
    try {
      const data = await hent("/velg-ki", { method: "POST", body: JSON.stringify(kropp) });
      const varighet = (performance.now() - t0) / 1000;
      clearInterval(ticker);
      visResultat(data, behandleFilter(data.filter, lagre, kropp.leverandor));
      if (sporing) loggSvar(data, ventRad, varighet, innslag, gen); else rullTilResultat();
    } catch (feil) {
      feilet = true; clearInterval(ticker);
      melding(kiFeilTekst(feil), true);
      if (sporing) loggFeil(feil, ventRad, (performance.now() - t0) / 1000, innslag);
      else $("melding").scrollIntoView({ block: "center", behavior: rulling() });
    } finally {
      clearInterval(ticker);
      opptatt = false; $("arbeidsstatus").hidden = true; settTilgjengelighet();
      if (feilet) $("knapp-ki").focus({ preventScroll: true });
      lastKvote();
    }
  }

  const ventetekst = (s) => `Venter på beslutningsmodellen … ${sek(s)}`;

  function storrelse(data) {
    const n = JSON.stringify(data).length;
    return n < 1000 ? `${n} tegn` : `${(n / 1000).toLocaleString("nb-NO", { maximumFractionDigits: 1 })} kB`;
  }

  function jsonDetaljer(data) {
    const d = element("details", undefined, "logg-json");
    const pre = element("pre", undefined, "logg-json-innhold"); pre.tabIndex = 0;
    let ferdig = false;
    d.append(element("summary", `Vis JSON · ${storrelse(data)}`), pre);
    d.addEventListener("toggle", () => {
      if (!d.open || ferdig) return;
      ferdig = true;
      const full = JSON.stringify(data, null, 2);
      pre.textContent = full.length > MAKS_JSON_TEGN
        ? `${full.slice(0, MAKS_JSON_TEGN)}\n… avkortet (${tall(full.length)} tegn totalt). «Kopier som JSON» kopierer alt.` : full;
    });
    return d;
  }

  function loggRad(type, { tid = new Date(), merker = [], tekst, tokens, json } = {}) {
    const rad = element("div", undefined, `logg-rad logg-${type}`);
    const t = element("time", klokke(tid), "logg-tid"); t.dateTime = tid.toISOString();
    rad.append(t);
    for (const m of merker) rad.append(element("span", m, "logg-merke"));
    rad.append(element("span", tekst, "logg-tekst"));
    if (tokens) rad.append(element("span", tokens, "logg-tokens"));
    if (json !== undefined) rad.append(jsonDetaljer(json));
    return rad;
  }

  function leggTilRad(rad) {
    const nederst = logg.scrollHeight - logg.scrollTop - logg.clientHeight < 48;
    tomTekst.remove(); logg.append(rad);
    if (nederst) logg.scrollTop = logg.scrollHeight;
  }

  // Alle linjer går gjennom én kø, så rekkefølgen holder selv om et nytt kall starter mens forrige logg fortsatt vises.
  function loggSekvens(rader, gen) {
    loggKo = loggKo.then(async () => {
      for (const [i, rad] of rader.entries()) {
        if (i && !redusertBevegelse()) await new Promise((ferdig) => setTimeout(ferdig, 150));
        if (gen !== loggGen) return;
        leggTilRad(typeof rad === "function" ? rad() : rad);
      }
    }).catch(() => {});
  }

  function modellRader(e) {
    const merker = [e.trinn === "tolk" ? "tolk" : e.trinn === "velg" ? "velg" : String(e.trinn || "kall")];
    if (e.fra_buffer) merker.push("fra buffer – ingen nye tokens");
    const inn = `inn ${tall(e.input_tokens)}`;
    return [
      () => loggRad("sendt", { merker, tekst: `→ Forespørsel til modellen · ${e.tittel || merker[0]}`, tokens: inn, json: e.foresporsel }),
      () => loggRad("svar", {
        merker, tekst: `← Svar fra modellen · ${e.modell || "ukjent modell"} · ${sek(e.varighet_s, 2)}`,
        tokens: `${inn} · ut ${tall(e.output_tokens)}`, json: e.svar,
      }),
    ];
  }

  function svarUtenLogg(data) {
    const ki = data.info && data.info.ki;
    if (!ki || !Array.isArray(ki.logg)) return data;
    return { ...data, info: { ...data.info, ki: { ...ki, logg: `${ki.logg.length} innslag – vist som egne linjer i loggen` } } };
  }

  function oppdaterTokens() {
    $("tok-siste-inn").textContent = tall(sisteTokens.inn); $("tok-siste-ut").textContent = tall(sisteTokens.ut);
    $("tok-sum-inn").textContent = tall(tokenSum.inn); $("tok-sum-ut").textContent = tall(tokenSum.ut);
    $("tok-sum").textContent = tall(tokenSum.inn + tokenSum.ut);
  }

  function loggSvar(data, ventRad, varighet, innslag, gen) {
    try {
      const ki = (data.info && data.info.ki) || {};
      const spor = Array.isArray(ki.logg) ? ki.logg : [];
      const sum = (felt) => (Number.isFinite(ki[felt]) ? ki[felt] : spor.reduce((s, e) => s + (Number(e[felt]) || 0), 0));
      const inn = sum("input_tokens"), ut = sum("output_tokens");
      const svar = svarUtenLogg(data);
      ventRad.className = "logg-rad logg-klient"; ventRad.removeAttribute("aria-hidden");
      ventRad.querySelector(".logg-tekst").textContent = `← Svar fra serveren etter ${sek(varighet)} · HTTP 200`;
      ventRad.append(jsonDetaljer(svar));
      Object.assign(innslag, { status: 200, varighet_s: Math.round(varighet * 1000) / 1000, svar, modellkall: spor });
      const rader = spor.flatMap(modellRader);
      if (!spor.length) rader.push(() => loggRad("klient", { tekst: "Svaret inneholder ingen modellogg. Er API-et oppdatert?" }));
      rader.push(() => loggRad("total", {
        tekst: `Totalt for dette valget · ${spor.length} modellkall · ${tall(inn + ut)} tokens. Forslagene ligger i middagslisten.`,
        tokens: `inn ${tall(inn)} · ut ${tall(ut)}`,
      }));
      loggSekvens(rader, gen);
      if (gen === loggGen) { tokenSum = { inn: tokenSum.inn + inn, ut: tokenSum.ut + ut }; sisteTokens = { inn, ut }; oppdaterTokens(); }
    } catch (_) { /* Loggen skal aldri hindre resultatet. */ }
  }

  function loggFeil(feil, ventRad, varighet, innslag) {
    try {
      ventRad.className = "logg-rad logg-feil"; ventRad.removeAttribute("aria-hidden");
      ventRad.querySelector(".logg-tekst").textContent = `✗ Feil etter ${sek(varighet)}${feil.status ? ` · HTTP ${feil.status}` : ""}: ${feil.message}`;
      if (feil.data !== undefined) ventRad.append(jsonDetaljer(feil.data));
      Object.assign(innslag, { status: feil.status ?? null, varighet_s: Math.round(varighet * 1000) / 1000, feil: feil.message });
      if (feil.data !== undefined) innslag.svar = feil.data;
    } catch (_) { /* Loggen skal aldri hindre feilmeldingen. */ }
  }

  function settUtvikler(apen, fokus = true) {
    $("utvikler").hidden = !apen;
    $("utvikler-lenke").setAttribute("aria-expanded", String(apen));
    if (apen) {
      $("utvikler").scrollIntoView({ block: "start", behavior: rulling() });
      if (fokus) $("utvikler-tittel").focus({ preventScroll: true });
    } else if (fokus) $("utvikler-lenke").focus();
  }

  function kopierReserve(tekst) {
    const felt = element("textarea", undefined, "sr-only");
    felt.value = tekst; felt.readOnly = true; felt.setAttribute("aria-hidden", "true");
    document.body.append(felt); felt.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (_) { /* Ingen tilgang til utklippstavlen. */ }
    felt.remove();
    return ok;
  }

  async function kopierLogg() {
    const knapp = $("utvikler-kopier");
    const tekst = JSON.stringify({ eksportert: new Date().toISOString(), tokens: { siste: sisteTokens, totalt: tokenSum }, kall: sesjon }, null, 2);
    let ok = false;
    try { await navigator.clipboard.writeText(tekst); ok = true; } catch (_) { ok = kopierReserve(tekst); }
    let status = knapp.parentElement.querySelector("[role=status]");
    if (!status) {
      status = element("span", undefined, "sr-only"); status.setAttribute("role", "status");
      knapp.parentElement.append(status);
    }
    if (ok) {
      status.textContent = "Loggen er kopiert som JSON.";
      knapp.textContent = "Kopiert ✓";
      setTimeout(() => { knapp.textContent = "Kopier som JSON"; }, 2000);
    } else {
      status.textContent = "Kunne ikke kopiere automatisk. Loggen er markert; kopier den med Ctrl+C.";
      leggTilRad(loggRad("feil", { tekst: status.textContent }));
      getSelection().selectAllChildren(logg);
    }
    knapp.focus({ preventScroll: true });
  }

  function tomLogg() {
    loggGen++; sesjon = []; tokenSum = { inn: 0, ut: 0 }; sisteTokens = { inn: 0, ut: 0 };
    logg.replaceChildren(tomTekst); oppdaterTokens();
  }

  function eksempler() {
    const alle = window.MIDDAGSKOS_EKSEMPLER || [];
    for (const kategori of new Set(alle.map((e) => e[0]))) {
      const o = element("option", kategori); o.value = kategori; $("eksempel-filter").append(o);
    }
    for (const [kategori, navn, tekst] of alle) {
      const kort = element("article", undefined, "eksempelkort"); kort.dataset.kategori = kategori;
      const etikett = element("span", kategori, "etikett");
      kort.append(element("h3", navn), element("p", tekst));
      const knapp = element("button", "Bruk denne teksten ↗", "knapp sekundaer"); knapp.type = "button";
      knapp.setAttribute("aria-label", `Bruk eksempel: ${navn}`);
      knapp.addEventListener("click", () => {
        if (opptatt) return;
        byttFane(true); $("onsker").value = tekst; oppdaterTegn();
        melding("Eksempelet er satt inn. Endre teksten som du vil; ingenting sendes før du trykker «Velg middager med KI».");
        $("onsker").scrollIntoView({ block: "center", behavior: rulling() });
        $("onsker").focus({ preventScroll: true });
      });
      kort.append(knapp, etikett); $("eksempler").append(kort);
    }
  }

  function ideer() {
    for (const navn of IDEER) {
      const funnet = (window.MIDDAGSKOS_EKSEMPLER || []).find((e) => e[1] === navn);
      if (!funnet) continue;
      const knapp = element("button", navn, "ideebrikke"); knapp.type = "button";
      knapp.addEventListener("click", () => {
        $("onsker").value = funnet[2];
        $("onsker").dispatchEvent(new Event("input", { bubbles: true }));
        $("onsker").focus();
      });
      $("ideer").append(knapp);
    }
  }

  function oppdaterTegn() { $("tegn").textContent = `${$("onsker").value.length} / 2000 tegn`; }

  function epostMelding(id, tekst, feil = false) {
    $(id).textContent = tekst;
    $(id).setAttribute("role", feil ? "alert" : "status");
  }

  const epostPost = (sti, data) => hent(`/epost/${sti}`, { method: "POST", body: JSON.stringify(data) });

  function visEpostKonto(data) {
    epostKonto = data;
    $("epost-konto").hidden = false;
    $("epost-konto-valg").replaceChildren(...(data.oppsummering || []).map((s) => element("li", s)));
    $("epost-konto-handlinger").hidden = data.status === "slettet";
    const venter = epostFormal === "bekreft", stopp = data.status === "kan_avmeldes";
    for (const id of ["epost-rediger", "epost-pause", "epost-pause-felt"]) $(id).hidden = venter || stopp || data.status === "slettet";
    $("epost-bekreft").hidden = epostFormal !== "bekreft";
    $("epost-start").hidden = data.status !== "pause";
    $("epost-stopp").hidden = venter;
    const status = data.status === "slettet" ? data.melding : stopp ? "Trykk «Meld meg av og slett» for å stoppe mandagsbrevet."
      : venter ? `Bekreft mandagsbrevet til ${data.epost}. Se over matvalgene først.`
      : data.status === "pause" ? `Mandagsbrevet til ${data.epost} er satt på pause${data.pause_til ? ` til ${new Date(data.pause_til * 1000).toLocaleDateString("nb-NO")}` : " til du starter igjen"}.`
      : `Påmeldt: ${data.epost} · ${data.leverandor}. Nye forslag mandager fra kl. 08, norsk tid.`;
    epostMelding("epost-konto-status", status);
    $("epost-rediger").disabled = !skjema || !indeks;
  }

  async function epostHandling(handling, ekstra = {}) {
    if (epostOpptatt) return;
    epostOpptatt = true;
    const knapper = [...$("epost-konto").querySelectorAll("button"), $("epost-lagre")];
    knapper.forEach((b) => { b.disabled = true; });
    epostMelding("epost-konto-status", "Lagrer …");
    try {
      const data = await epostPost("administrer", { token: epostToken, handling, revisjon: epostKonto?.revisjon, ...ekstra });
      if (data.token) { epostToken = data.token; epostFormal = "endre"; }
      if (data.status === "slettet") { epostToken = ""; epostFormal = ""; }
      visEpostKonto(data);
      $("epost-rediger-handling").hidden = true;
      $("epost-konto").scrollIntoView({ block: "start", behavior: rulling() });
      $("epost-konto-tittel").focus({ preventScroll: true });
    } catch (feil) {
      epostMelding("epost-konto-status", feil.message, true);
      $("epost-konto").scrollIntoView({ block: "start", behavior: rulling() });
    } finally {
      epostOpptatt = false;
      knapper.forEach((b) => { b.disabled = false; });
      $("epost-rediger").disabled = !skjema || !indeks;
    }
  }

  async function lastEpostLenke() {
    if (privatLenke === null) return;
    $("epost-konto").hidden = false;
    $("epost-konto-handlinger").hidden = true;
    $("epost-konto-valg").replaceChildren();
    $("epost-rediger-handling").hidden = true;
    if (!epostToken) {
      epostMelding("epost-konto-status", "Lenken er ikke gyldig. Be om en ny lenke under «E-post på mandager».", true);
      return;
    }
    try { visEpostKonto(await epostPost("vis", { token: epostToken, formal: epostFormal })); }
    catch (feil) { epostMelding("epost-konto-status", feil.message, true); }
  }

  for (const [form, felt, status, gjenopprett] of [
    ["epost-pamelding", "epost-adresse", "epost-status", false],
    ["epost-lenkeskjema", "epost-lenke-adresse", "epost-lenke-status", true],
  ]) {
    $(form).addEventListener("submit", async (e) => {
      e.preventDefault();
      const knapp = $(form).querySelector("button");
      if (knapp.disabled) return;
      let data = { epost: $(felt).value };
      try {
        if (!gjenopprett) data = { ...data, profil: lesProfil(), leverandor: $("leverandor").value,
          samtykke: $("epost-samtykke").checked };
      } catch (feil) { epostMelding(status, feil.message, true); return; }
      knapp.disabled = true;
      epostMelding(status, "Sender forespørselen …");
      try {
        const svar = await epostPost(gjenopprett ? "lenke" : "pameld", data);
        epostMelding(status, svar.melding);
      } catch (feil) { epostMelding(status, feil.message, true); }
      finally { knapp.disabled = false; }
    });
  }
  $("epost-bekreft").addEventListener("click", () => epostHandling("bekreft"));
  $("epost-stopp").addEventListener("click", () => epostHandling("stopp"));
  $("epost-start").addEventListener("click", () => epostHandling("start"));
  $("epost-pause").addEventListener("click", () => epostHandling("pause", { uker: Number($("epost-pause-uker").value) }));
  $("epost-lagre").addEventListener("click", () => {
    try { epostHandling("lagre", { profil: lesProfil(), leverandor: $("leverandor").value }); }
    catch (feil) { melding(feil.message, true); }
  });
  $("epost-avbryt").addEventListener("click", () => {
    $("epost-rediger-handling").hidden = true;
    epostMelding("epost-konto-status", "Redigeringen er avbrutt. Mandagsbrevet er ikke endret.");
  });
  $("epost-rediger").addEventListener("click", async () => {
    if (!epostKonto || !skjema || !indeks || epostOpptatt) return;
    if (!Object.hasOwn(indeks.leverandorer, epostKonto.leverandor)) {
      epostMelding("epost-konto-status", "Leverandøren har ingen publisert meny nå. Du kan fortsatt pause eller melde deg av.", true);
      return;
    }
    byttFane(false);
    $("leverandor").value = epostKonto.leverandor;
    visProfil(epostKonto.profil);
    await lastMeny(true);
    ugyldigResultat();
    $("epost-rediger-handling").hidden = false;
    melding("Matvalgene fra mandagsbrevet er fylt inn. Kontroller personer og leverandør; lagre med «Lagre i mandagsbrevet».");
    $("kosthold").focus();
  });
  for (const id of ["epost", "epost-personvern"]) {
    document.querySelectorAll(`a[href="#${id}"]`).forEach((a) => a.addEventListener("click", () => { $(id).open = true; }));
  }

  $("fane-ki").addEventListener("click", () => byttFane(true));
  $("fane-regler").addEventListener("click", () => byttFane(false));
  for (const id of ["fane-ki", "fane-regler"]) $(id).addEventListener("keydown", (e) => {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
      e.preventDefault(); byttFane(e.key === "End" || (e.key !== "Home" && id === "fane-regler"), true);
    }
  });
  $("knapp-ki").addEventListener("click", kjorKi);
  $("knapp-regler").addEventListener("click", () => kjorRegler($("knapp-regler")));
  $("onsker").addEventListener("input", () => { oppdaterTegn(); ugyldigResultat(); });
  $("lagre-filter").addEventListener("change", oppdaterErstatter);
  $("arbeidsfelt").addEventListener("input", (e) => {
    if (e.target.matches("[data-profil], .valgbrikker input")) endret();
  });
  $("leverandor").addEventListener("change", () => { endret(); lastMeny(true); });
  $("uke").addEventListener("change", () => { endret(); lastMeny(); });
  $("eksempel-filter").addEventListener("change", () => {
    for (const kort of $("eksempler").children) kort.hidden = $("eksempel-filter").value !== "alle" && kort.dataset.kategori !== $("eksempel-filter").value;
  });
  $("bruk-lagret").addEventListener("click", () => {
    if (!lagretFilter || opptatt) return;
    byttFane(false);
    visProfil(lagretFilter.profil);
    if ($("leverandor").value !== lagretFilter.leverandor && Object.hasOwn(indeks.leverandorer, lagretFilter.leverandor)) {
      $("leverandor").value = lagretFilter.leverandor;
      lastMeny(true).then(() => kjorRegler($("bruk-lagret"), true));
      return;
    }
    kjorRegler($("bruk-lagret"), Boolean(tilpassPorsjoner()));
  });
  $("lagre").addEventListener("click", () => {
    let p;
    try { p = lesProfil(); } catch (feil) { melding(feil.message, true); return; }
    if (lagreFilter(p, $("leverandor").value)) {
      $("lagringsstatus").textContent = "Filteret er lagret i denne nettleseren. Neste gang vises det øverst på siden.";
    } else {
      $("lagringsstatus").textContent = "Nettleseren tillater ikke lagring, så filteret huskes ikke til neste besøk.";
      melding("Nettleseren tillater ikke lagring. Du kan bruke valgene nå, men de blir ikke husket til neste besøk.", true);
    }
  });
  $("slett").addEventListener("click", () => {
    if (!window.confirm("Slette det lagrede filteret og sette valgene tilbake? Andre nettleserdata og KI-kvoten endres ikke.")) return;
    try { localStorage.removeItem(PROFIL_NOKKEL); }
    catch (_) { melding("Kunne ikke slette filteret. Sjekk nettleserens innstillinger for nettsteddata.", true); return; }
    lagretFilter = null; visProfil(skjema.standard); tilpassPorsjoner(); oppdaterLagret();
    $("lagringsstatus").textContent = "Filteret er slettet. Du bruker standardvalgene.";
    ugyldigResultat();
    melding("Det lagrede filteret er slettet fra denne nettleseren.");
    document.querySelector("[role=tab][aria-selected=true]").focus();
  });
  $("utvikler-lenke").addEventListener("click", () => settUtvikler($("utvikler").hidden));
  $("utvikler-lukk").addEventListener("click", () => settUtvikler(false));
  $("utvikler-kopier").addEventListener("click", kopierLogg);
  $("utvikler-tom").addEventListener("click", tomLogg);
  $("nullstill").addEventListener("click", () => {
    const porsjoner = Number($("porsjoner").value), antall_retter = Number($("antall_retter").value);
    visProfil({ ...skjema.standard, porsjoner, antall_retter });
    byttFane(false); endret(); melding("");
    $("lagringsstatus").textContent = "Matvalgene er nullstilt. Et lagret filter er ikke endret.";
  });
  $("utvikler").addEventListener("keydown", (e) => {
    if (e.key === "Escape") { e.preventDefault(); settUtvikler(false); }
  });
  function apneAnker() {
    if (location.hash === "#utvikler") settUtvikler(true);
    for (const id of ["inspirasjon", "veiledning"]) {
      if (location.hash === `#${id}`) {
        $(id).open = true;
        $(id).scrollIntoView({ block: "start", behavior: rulling() });
      }
    }
  }
  window.addEventListener("hashchange", apneAnker);
  window.addEventListener("hashchange", () => {
    if (new URLSearchParams(location.hash.slice(1)).has("epost")) {
      lesEpostLenke(); lastEpostLenke();
    }
  });
  document.querySelectorAll('a[href="#inspirasjon"], a[href="#veiledning"]').forEach((a) => a.addEventListener("click", () => {
    $(a.hash.slice(1)).open = true;
  }));

  async function start() {
    lastEpostLenke();
    eksempler(); ideer(); oppdaterTegn();
    if (["#inspirasjon", "#veiledning"].includes(location.hash)) apneAnker();
    if (location.hash === "#utvikler") {
      settUtvikler(true, false);
      // Nettleseren tømmer fokus når den ruller til adressens mål etter innlasting, så overskriften får det etterpå.
      const fokuser = () => { if (!$("utvikler").hidden) $("utvikler-tittel").focus({ preventScroll: true }); };
      if (document.readyState === "complete") fokuser();
      else window.addEventListener("load", () => setTimeout(fokuser), { once: true });
    }
    try {
      [skjema, indeks] = await Promise.all([hent("/innstillinger"), hent("/uker")]);
      if (!skjema.standard || typeof skjema.standard.unnga_tillegg !== "boolean")
        throw new Error("Tjenesten bak siden er ikke oppdatert ennå.");
      const leverandorer = Object.entries(indeks.leverandorer || {});
      if (!leverandorer.length) throw new Error("Ingen menyer er publisert ennå. Prøv igjen senere.");
      $("leverandor").replaceChildren(...leverandorer.map(([id, info]) => {
        const o = element("option", info.navn || id); o.value = id; return o;
      }));
      if (indeks.leverandorer.godtlevert) $("leverandor").value = "godtlevert";
      klargjorSkjema();
      $("epost").hidden = !skjema.epost?.aktiv;
      $("epost-snarvei").hidden = !skjema.epost?.aktiv;
      $("epost-rediger").disabled = false;
      if (["#epost", "#epost-personvern"].includes(location.hash)) $(location.hash.slice(1)).open = true;
      const lagret = lesLagret();
      if (lagret && lagret.feil) $("lagringsstatus").textContent = lagret.feil;
      else if (lagret) {
        lagretFilter = lagret; visProfil(lagret.profil);
        if (Object.hasOwn(indeks.leverandorer, lagret.leverandor)) $("leverandor").value = lagret.leverandor;
        $("lagringsstatus").textContent = "Lagrede valg er hentet fra denne nettleseren.";
      }
      oppdaterLagret();
      await lastMeny(true);
    } catch (feil) {
      $("arbeidsfelt").disabled = true;
      melding(`${feil.message} Last siden på nytt for å prøve igjen. Bruksanvisningen og eksemplene kan fortsatt leses.`, true);
    }
  }
  start();
})();
