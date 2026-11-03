"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const statuser = { aktiv: "Aktiv", venter: "Venter på bekreftelse", pause: "På pause",
    klar: "Klar", sender: "Sender", godtatt: "Godtatt av Azure", sendt: "Sendt",
    ukjent: "Uavklart", feil: "Feilet" };
  let side = 1;
  let opptatt = false;
  const dato = verdi => verdi ? new Date(verdi * 1000).toLocaleString("nb-NO", { timeZone: "Europe/Oslo" }) : "–";
  function node(tag, tekst, klasse) {
    const el = document.createElement(tag);
    if (tekst !== undefined) el.textContent = tekst;
    if (klasse) el.className = klasse;
    return el;
  }
  function melding(tekst, feil = false) {
    $("melding").textContent = tekst;
    $("melding").setAttribute("role", feil ? "alert" : "status");
  }
  function vis(data) {
    $("telling").replaceChildren(...[
      ["Totalt", data.antall], ["Aktive", data.telling.aktiv],
      ["Venter på bekreftelse", data.telling.venter], ["På pause", data.telling.pause]
    ].map(([navn, antall]) => {
      const el = node("div", navn, "kort");
      el.append(node("strong", antall));
      return el;
    }));
    $("resultat").textContent = `${data.treff} treff · oppdatert ${dato(data.hentet)} (norsk tid)`;
    const rader = data.abonnementer.map(a => {
      const el = node("details", undefined, "kort");
      const summary = node("summary");
      summary.append(node("span", a.epost, "epost"), node("span", a.leverandor, "leverandor"),
        node("span", statuser[a.status] || a.status, `status ${a.status}`));
      const innhold = node("div", undefined, "detaljer");
      el.append(summary, innhold);
      innhold.append(node("p", a.oppsummering.join(" · ")));
      const dl = node("dl");
      for (const [navn, verdi] of [
        ["Leverandør", a.leverandor], ["Status", statuser[a.status] || a.status],
        ["Påmeldt", dato(a.opprettet)], ["Bekreftet", dato(a.bekreftet)],
        ["Samtykkeversjon", a.samtykke], ["Pause til", a.status === "pause" && !a.pause_til ? "Til abonnenten starter igjen" : dato(a.pause_til)],
        ["Påmelding utløper", dato(a.utloper)]
      ]) dl.append(node("dt", navn), node("dd", verdi));
      innhold.append(dl);
      const profil = node("details");
      profil.append(node("summary", "Alle lagrede matvalg"), node("pre", JSON.stringify(a.profil, null, 2)));
      innhold.append(profil, node("h3", "Leveringslogg"));
      if (!a.leveranser.length) innhold.append(node("p", "Ingen leveranser i den gjenværende loggen.", "dempet"));
      else {
        const table = node("table");
        const head = node("tr");
        for (const navn of ["Opprettet", "Status", "Operasjons-ID"]) {
          const th = node("th", navn); th.scope = "col"; head.append(th);
        }
        const thead = node("thead"); thead.append(head); table.append(thead);
        const body = node("tbody");
        for (const l of a.leveranser) {
          const tr = node("tr");
          tr.append(node("td", dato(l.opprettet)), node("td", statuser[l.status] || l.status),
            node("td", l.operasjon || "–")); body.append(tr);
        }
        table.append(body);
        const wrapper = node("div", undefined, "tabell"); wrapper.append(table); innhold.append(wrapper);
      }
      return el;
    });
    $("abonnementer").replaceChildren(...(rader.length ? rader : [node("p", data.antall ? "Ingen abonnementer passer søket." : "Ingen abonnenter ennå.", "kort tom")]));
    const sider = Math.max(1, Math.ceil(data.treff / data.sidestorrelse));
    $("side").textContent = `Side ${data.side} av ${sider}`;
    document.querySelector(".sider").hidden = sider <= 1;
    $("forrige").disabled = side <= 1;
    $("neste").disabled = side * data.sidestorrelse >= data.treff;
  }
  async function last() {
    if (opptatt) return;
    opptatt = true;
    $("oversikt").setAttribute("aria-busy", "true");
    $("filter").querySelectorAll("button").forEach(el => { el.disabled = true; });
    $("forrige").disabled = true; $("neste").disabled = true;
    melding("Henter abonnementer …");
    try {
      const query = new URLSearchParams({ sok: $("sok").value.trim(), status: $("status").value, side: String(side) });
      const res = await fetch(`/api/oversikt/abonnement?${query}`, { cache: "no-store", signal: AbortSignal.timeout(50000) });
      if (!res.ok) {
        if (res.status === 401) {
          $("oversikt").hidden = true; $("innlogging").hidden = false;
          throw new Error("Innloggingen er utløpt. Logg inn på nytt.");
        }
        if (res.status === 403) {
          $("oversikt").hidden = true;
          throw new Error("GitHub-kontoen din har ikke administratortilgang.");
        }
        let tekst = "Kunne ikke hente abonnementer.";
        try { const body = await res.json(); if (typeof body.feil === "string") tekst = body.feil; } catch { /* ikke JSON */ }
        throw new Error(`${tekst} (HTTP ${res.status})`);
      }
      vis(await res.json());
      melding("");
    } catch (feil) {
      $("abonnementer").replaceChildren();
      $("telling").replaceChildren();
      $("resultat").textContent = ""; $("side").textContent = "";
      document.querySelector(".sider").hidden = true;
      melding(feil.name === "TimeoutError" ? "Tjenesten brukte for lang tid. Prøv «Oppdater» igjen." : feil.message, true);
    } finally {
      opptatt = false;
      $("oversikt").setAttribute("aria-busy", "false");
      $("filter").querySelectorAll("button").forEach(el => { el.disabled = false; });
    }
  }
  $("filter").addEventListener("submit", event => { event.preventDefault(); side = 1; last(); });
  $("oppdater").addEventListener("click", () => last());
  $("forrige").addEventListener("click", () => { if (!opptatt) { side--; last(); } });
  $("neste").addEventListener("click", () => { if (!opptatt) { side++; last(); } });
  (async () => {
    try {
      const res = await fetch("/.auth/me", { cache: "no-store", signal: AbortSignal.timeout(15000) });
      if (!res.ok) throw new Error("Kunne ikke kontrollere innloggingen. Last siden på nytt.");
      const { clientPrincipal: bruker } = await res.json();
      if (!bruker) { $("innlogging").hidden = false; melding("Logg inn for å åpne oversikten."); return; }
      $("logg-ut").hidden = false;
      if (bruker.identityProvider !== "github") {
        $("innlogging").hidden = false; melding("Bruk GitHub for administratortilgang.", true); return;
      }
      $("identitet").textContent = `${bruker.userDetails} · GitHub`;
      $("oversikt").hidden = false;
      await last();
    } catch (feil) { melding(feil.message, true); }
  })();
})();
