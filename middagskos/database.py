"""Lokal SQLite-database som samler menyhistorikk over mange uker.

Tabeller (stabile ID-er: rett-ID er leverandørens egen oppskrifts-ID med prefiks,
f.eks. ``GL-133865`` eller ``HF-6a95a1ea…``):

* ``leverandor``      – godtlevert, hellofresh, kokkeloren, oda
* ``uke``             – ISO-uke per leverandør, når den sist ble hentet (``status``: ok/tom)
* ``rett``            – én rad per rett (navn, protein, tilbehør, lenke, bilde …)
* ``meny``            – hvilke retter som var på menyen hvilken uke, med tillegg per porsjonsstørrelse
* ``ingrediens``      – unike ingrediensnavn
* ``rett_ingrediens`` – kobling rett ↔ ingrediens, med mengde/enhet for hele oppskriften
                        (``porsjoner`` sier hvor mange porsjoner mengden gjelder) og
                        Matvaretabellen-treff (``matvare``)
* ``naeringsinnhold`` – kcal, protein, fett, karbohydrater, fiber, salt per porsjon, med
                        ``kilde`` = «fra leverandør» eller «beregnet» (Matvaretabellen) og
                        ``dekning`` (andel av ingrediensene som ble regnet med, bare for beregnet)
* ``allergen``        – allergener per rett (``rett.allergener_kjent`` = 1 når leverandøren
                        faktisk har oppgitt allergeninformasjon, også om lista er tom)

All skriving er «upsert», så ``oppdater`` kan kjøres så ofte man vil (idempotent). Eldre
databasefiler får de nye kolonnene automatisk (``ALTER TABLE`` i ``koble_til``).

``oppdater(historikk=True)`` fyller også inn tidligere uker – så langt tilbake som hver
leverandørs API gir data (``Leverandor.tidligste_uke``). Uker som allerede ligger i
databasen hoppes over uten nettkall, så historikken kan hentes i flere omganger.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import sys
from pathlib import Path

from middagskos.leverandorer import LEVERANDORER, hent_leverandor
from middagskos.modell import Rett
from middagskos.nett import HoefligKlient, Hurtigbuffer, standard_bufferkatalog
from middagskos.uker import IsoUke, neste_salgsuke

SKJEMA = """
CREATE TABLE IF NOT EXISTS leverandor (
    id TEXT PRIMARY KEY,
    navn TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS uke (
    leverandor_id TEXT NOT NULL REFERENCES leverandor(id),
    uke TEXT NOT NULL,              -- ISO-uke, f.eks. 2026-W45
    antall_retter INTEGER NOT NULL,
    hentet TEXT NOT NULL,           -- tidspunkt (UTC)
    PRIMARY KEY (leverandor_id, uke)
);
CREATE TABLE IF NOT EXISTS rett (
    id TEXT PRIMARY KEY,            -- f.eks. GL-133865
    leverandor_id TEXT NOT NULL REFERENCES leverandor(id),
    navn TEXT NOT NULL,
    undertittel TEXT,
    hovedprotein TEXT,
    leverandor_kategori TEXT,
    tilbehor TEXT,                  -- JSON-liste
    rettstyper TEXT,                -- JSON-liste
    stikkord TEXT,                  -- JSON-liste
    lenke TEXT,
    bilde TEXT,
    vurdering REAL,
    antall_vurderinger INTEGER,
    tid_min INTEGER,
    oppdatert TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meny (
    leverandor_id TEXT NOT NULL,
    uke TEXT NOT NULL,
    rett_id TEXT NOT NULL REFERENCES rett(id),
    tillegg TEXT,                   -- JSON: {"porsjoner": kr}, "0" = alle størrelser
    porsjoner TEXT,                 -- JSON-liste
    PRIMARY KEY (leverandor_id, uke, rett_id)
);
CREATE TABLE IF NOT EXISTS ingrediens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    navn TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS rett_ingrediens (
    rett_id TEXT NOT NULL REFERENCES rett(id),
    ingrediens_id INTEGER NOT NULL REFERENCES ingrediens(id),
    PRIMARY KEY (rett_id, ingrediens_id)
);
CREATE TABLE IF NOT EXISTS naeringsinnhold (
    rett_id TEXT PRIMARY KEY REFERENCES rett(id),
    kcal REAL, protein REAL, fett REAL, karbohydrater REAL, fiber REAL, salt REAL,
    kilde TEXT                      -- «fra leverandør» eller «beregnet»
);
CREATE TABLE IF NOT EXISTS allergen (
    rett_id TEXT NOT NULL REFERENCES rett(id),
    navn TEXT NOT NULL,
    PRIMARY KEY (rett_id, navn)
);
CREATE INDEX IF NOT EXISTS meny_uke ON meny(uke);
"""

# Kolonner som er lagt til etter første versjon: (tabell, kolonne, definisjon).
NYE_KOLONNER = [
    ("uke", "status", "TEXT NOT NULL DEFAULT 'ok'"),
    ("rett", "allergener_kjent", "INTEGER NOT NULL DEFAULT 0"),
    ("rett_ingrediens", "mengde", "REAL"),
    ("rett_ingrediens", "enhet", "TEXT"),
    ("rett_ingrediens", "porsjoner", "INTEGER"),
    ("rett_ingrediens", "matvare", "TEXT"),
    ("naeringsinnhold", "dekning", "REAL"),
]


def _migrer(db: sqlite3.Connection) -> None:
    for tabell, kolonne, definisjon in NYE_KOLONNER:
        finnes = {rad[1] for rad in db.execute(f"PRAGMA table_info({tabell})")}
        if kolonne not in finnes:
            db.execute(f"ALTER TABLE {tabell} ADD COLUMN {kolonne} {definisjon}")
    db.commit()


def standard_databasefil() -> Path:
    return Path(os.environ.get("MIDDAGSKOS_DATABASE") or (standard_bufferkatalog() / "middagskos.sqlite"))


def koble_til(sti: str | Path | None = None) -> sqlite3.Connection:
    sti = Path(sti) if sti else standard_databasefil()
    sti.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(sti)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SKJEMA)
    _migrer(db)
    return db


def lagre_uke(db: sqlite3.Connection, leverandor: str, visningsnavn: str, uke: str, retter: list[Rett]) -> int:
    naa = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    with db:
        db.execute("INSERT INTO leverandor(id, navn) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET navn=excluded.navn",
                   (leverandor, visningsnavn))
        db.execute("DELETE FROM meny WHERE leverandor_id=? AND uke=?", (leverandor, uke))
        for r in retter:
            db.execute("""
                INSERT INTO rett(id, leverandor_id, navn, undertittel, hovedprotein, leverandor_kategori, tilbehor,
                                 rettstyper, stikkord, lenke, bilde, vurdering, antall_vurderinger, tid_min, oppdatert,
                                 allergener_kjent)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET navn=excluded.navn, undertittel=excluded.undertittel,
                    hovedprotein=excluded.hovedprotein, leverandor_kategori=excluded.leverandor_kategori,
                    tilbehor=excluded.tilbehor, rettstyper=excluded.rettstyper, stikkord=excluded.stikkord,
                    lenke=excluded.lenke, bilde=excluded.bilde, vurdering=excluded.vurdering,
                    antall_vurderinger=excluded.antall_vurderinger, tid_min=excluded.tid_min,
                    oppdatert=excluded.oppdatert,
                    allergener_kjent=MAX(rett.allergener_kjent, excluded.allergener_kjent)
            """, (r.id, leverandor, r.navn, r.undertittel, r.hovedprotein, r.leverandor_kategori,
                  json.dumps(r.tilbehor, ensure_ascii=False), json.dumps(r.rettstyper, ensure_ascii=False),
                  json.dumps(r.stikkord, ensure_ascii=False), r.lenke, r.bilde, r.vurdering,
                  r.antall_vurderinger, r.tid_min, naa, int(bool(r.allergener_kjent))))
            db.execute("INSERT OR REPLACE INTO meny(leverandor_id, uke, rett_id, tillegg, porsjoner) VALUES (?,?,?,?,?)",
                       (leverandor, uke, r.id, json.dumps({str(k): v for k, v in r.tillegg.items()}),
                        json.dumps(r.porsjoner)))
            if r.ingredienser or r.ingrediens_mengder:
                db.execute("DELETE FROM rett_ingrediens WHERE rett_id=?", (r.id,))
                mengder = {m["navn"].strip().lower(): m for m in r.ingrediens_mengder if m.get("navn")}
                navneliste = list(dict.fromkeys([*(n.strip() for n in r.ingredienser),
                                                 *(m["navn"].strip() for m in r.ingrediens_mengder if m.get("navn"))]))
                for navn in navneliste:
                    if not navn:
                        continue
                    db.execute("INSERT OR IGNORE INTO ingrediens(navn) VALUES (?)", (navn,))
                    (ingrediens_id,) = db.execute("SELECT id FROM ingrediens WHERE navn=?", (navn,)).fetchone()
                    m = mengder.get(navn.lower(), {})
                    db.execute("INSERT OR IGNORE INTO rett_ingrediens(rett_id, ingrediens_id, mengde, enhet, porsjoner, "
                               "matvare) VALUES (?,?,?,?,?,?)",
                               (r.id, ingrediens_id, m.get("mengde"), m.get("enhet"), m.get("porsjoner"),
                                m.get("matvare")))
            if r.naering:
                n = r.naering
                kilde = r.naering_kilde or "fra leverandør"
                eksisterende = db.execute("SELECT kilde FROM naeringsinnhold WHERE rett_id=?", (r.id,)).fetchone()
                # Leverandørens egne tall overskrives aldri av en beregning.
                if not (eksisterende and kilde == "beregnet" and eksisterende[0] != "beregnet"):
                    db.execute("INSERT OR REPLACE INTO naeringsinnhold(rett_id, kcal, protein, fett, karbohydrater, "
                               "fiber, salt, kilde, dekning) VALUES (?,?,?,?,?,?,?,?,?)",
                               (r.id, n.get("kcal"), n.get("protein"), n.get("fett"), n.get("karbohydrater"),
                                n.get("fiber"), n.get("salt"), kilde, r.naering_dekning))
            if r.allergener_kjent or r.allergener:
                db.execute("DELETE FROM allergen WHERE rett_id=?", (r.id,))
                db.executemany("INSERT OR IGNORE INTO allergen VALUES (?,?)", [(r.id, a) for a in r.allergener])
        db.execute("INSERT OR REPLACE INTO uke(leverandor_id, uke, antall_retter, hentet, status) VALUES (?,?,?,?,?)",
                   (leverandor, uke, len(retter), naa, "ok" if retter else "tom"))
    return len(retter)


def lagrede_uker(db: sqlite3.Connection, leverandor: str) -> set[str]:
    return {u for (u,) in db.execute("SELECT uke FROM uke WHERE leverandor_id=?", (leverandor,))}


def uker_mellom(fra: IsoUke, til: IsoUke) -> list[IsoUke]:
    """Alle ISO-uker fra og med ``fra`` til og med ``til``."""
    uker, uke = [], fra
    while (uke.aar, uke.uke) <= (til.aar, til.uke):
        uker.append(uke)
        uke = uke.pluss(1)
    return uker


def oppdater(databasefil: str | Path | None = None, *, leverandorer: list[str] | None = None,
             fra_uke: str | None = None, antall_uker: int = 3, bufferkatalog: str | None = None,
             logg=sys.stderr, historikk: bool = False, til_uke: str | None = None, maks_uker: int | None = None,
             maks_detaljkall: int | None = 60, beregn_naering: bool = True, tving: bool = False,
             klient: HoefligKlient | None = None) -> dict:
    """Henter uker fra leverandørene og lagrer dem i databasen.

    * Kommende uker: ``antall_uker`` uker fra og med neste salgsuke (eller ``fra_uke``). Disse
      hentes alltid på nytt (menyene kan endre seg frem til salg) – bufferen sørger for at det
      skjer høyst én gang per bufferperiode.
      Oda har bare inneværende ukes tips; uten eksplisitt ``fra_uke`` hentes bare denne uken.
    * ``historikk=True``: også alle tidligere uker fra leverandørens ``tidligste_uke`` frem til
      uken før start (eller til og med ``til_uke``). Uker som allerede ligger i databasen
      hoppes over uten nettkall (bruk ``tving=True`` for å hente dem igjen). ``maks_uker``
      begrenser hvor mange nye historiske uker som hentes per leverandør i én kjøring.
    * ``maks_detaljkall``: tak på ekstra kall per leverandør for oppskriftsdetaljer
      (HelloFresh: ingredienser/allergener per oppskrift). ``None`` = ingen grense.
    * ``beregn_naering``: retter uten næring fra leverandøren får beregnet næring fra
      ingrediensene via Matvaretabellen (merket «beregnet»).

    Trygt å kjøre ukentlig fra cron eller GitHub Actions. Den høflige klienten venter minst
    2 sekunder mellom kall til samme vert.
    """
    from middagskos.matvaretabellen import beregn_for_rett, standard_tabell

    db = koble_til(databasefil)
    buffer = Hurtigbuffer(Path(bufferkatalog) if bufferkatalog else standard_bufferkatalog())
    klient = klient or HoefligKlient()
    start = IsoUke.fra_tekst(fra_uke) if fra_uke else neste_salgsuke()
    tabell = standard_tabell() if beregn_naering else None
    rapport = {"database": str(databasefil or standard_databasefil()), "uker": []}
    for navn in leverandorer or list(LEVERANDORER):
        lev = hent_leverandor(navn, buffer=buffer, klient=klient)
        planlagt: list[tuple[IsoUke, bool]] = []  # (uke, er_historisk)
        if historikk and lev.tidligste_uke:
            siste = IsoUke.fra_tekst(til_uke) if til_uke else start.pluss(-1)
            finnes = set() if tving else lagrede_uker(db, navn)
            nye = [u for u in uker_mellom(IsoUke.fra_tekst(lev.tidligste_uke), siste) if str(u) not in finnes]
            hoppet = len(uker_mellom(IsoUke.fra_tekst(lev.tidligste_uke), siste)) - len(nye)
            if hoppet:
                rapport["uker"].append({"leverandor": navn, "uke": "historikk", "status": "finnes allerede",
                                        "antall": hoppet})
            if maks_uker is not None:
                nye = nye[-maks_uker:]  # nyeste først inn – eldre uker tas i neste kjøring
            planlagt += [(u, True) for u in nye]
        elif historikk and logg:
            print(f"[oppdater] {navn}: API-et har ingen eldre uker – bare kommende.", file=logg)
        if navn == "oda" and fra_uke is None and antall_uker > 0:
            planlagt.append((IsoUke.fra_dato(dt.date.today()), False))
        else:
            planlagt += [(start.pluss(i), False) for i in range(antall_uker)]
        detaljkall = 0
        for uke, historisk in planlagt:
            try:
                meny = lev.ukemeny(uke)
                retter = [r for r in meny.retter if r.navn]
                if not retter:
                    if historisk:
                        lagre_uke(db, navn, lev.visningsnavn, str(uke), [])  # husk at uken er tom
                    rapport["uker"].append({"leverandor": navn, "uke": str(uke), "status": "tom (ikke publisert)"})
                    _logg_uke(logg, rapport)
                    continue
                igjen = None if maks_detaljkall is None else max(0, maks_detaljkall - detaljkall)
                detaljkall += lev.berik(retter, igjen)
                for rett in retter:  # f.eks. HelloFresh-retter som nettopp fikk mengder i berik()
                    if tabell is not None:
                        beregn_for_rett(rett, tabell)
                if not beregn_naering:
                    for rett in retter:  # ukemeny() beregner alltid; fjern det når brukeren ber om det
                        if rett.naering_kilde == "beregnet":
                            rett.naering, rett.naering_kilde, rett.naering_dekning = {}, "", None
                beregnet = sum(1 for r in retter if r.naering_kilde == "beregnet")
                antall = lagre_uke(db, navn, lev.visningsnavn, str(uke), retter)
                rapport["uker"].append({"leverandor": navn, "uke": str(uke), "status": "ok", "retter": antall,
                                        "historisk": historisk, "beregnet_naering": beregnet})
            except Exception as feil:  # én feilende uke skal ikke stoppe resten
                rapport["uker"].append({"leverandor": navn, "uke": str(uke), "status": f"feil: {feil}"[:200]})
            _logg_uke(logg, rapport)
    rapport["nettkall"] = klient.antall_kall
    db.close()
    return rapport


def _logg_uke(logg, rapport: dict) -> None:
    if logg:
        rad = rapport["uker"][-1]
        print(f"[oppdater] {rad['leverandor']} {rad['uke']}: {rad['status']} {rad.get('retter', '')}", file=logg)


def dekning(db: sqlite3.Connection) -> dict:
    """Statistikk: uker og retter per leverandør, og hvor næringen kommer fra."""
    ut = {}
    for (lev,) in db.execute("SELECT id FROM leverandor ORDER BY id"):
        uker = db.execute("SELECT COUNT(*), MIN(uke), MAX(uke) FROM uke WHERE leverandor_id=? AND status='ok'",
                          (lev,)).fetchone()
        retter = db.execute("SELECT COUNT(*) FROM rett WHERE leverandor_id=?", (lev,)).fetchone()[0]
        kilder = dict(db.execute(
            "SELECT n.kilde, COUNT(*) FROM naeringsinnhold n JOIN rett r ON r.id=n.rett_id "
            "WHERE r.leverandor_id=? GROUP BY n.kilde", (lev,)).fetchall())
        allergener = db.execute("SELECT COUNT(*) FROM rett WHERE leverandor_id=? AND allergener_kjent=1",
                                (lev,)).fetchone()[0]
        mengder = db.execute("SELECT COUNT(DISTINCT ri.rett_id) FROM rett_ingrediens ri JOIN rett r ON r.id=ri.rett_id "
                             "WHERE r.leverandor_id=? AND ri.mengde IS NOT NULL", (lev,)).fetchone()[0]
        fra_lev = sum(v for k, v in kilder.items() if k and k.startswith("fra leverandør"))
        ut[lev] = {"uker": uker[0], "forste_uke": uker[1], "siste_uke": uker[2], "retter": retter,
                   "naering_fra_leverandor": fra_lev, "naering_beregnet": kilder.get("beregnet", 0),
                   "uten_naering": retter - fra_lev - kilder.get("beregnet", 0),
                   "allergener_kjent": allergener, "med_mengder": mengder}
    return ut


def retter_for_uke(db: sqlite3.Connection, leverandor: str, uke: str) -> list[Rett]:
    """Leser en lagret uke tilbake som Rett-objekter (uten nett)."""
    rader = db.execute("""
        SELECT r.id, r.navn, r.undertittel, r.hovedprotein, r.leverandor_kategori, r.tilbehor, r.rettstyper,
               r.stikkord, r.lenke, r.bilde, r.vurdering, r.antall_vurderinger, r.tid_min, m.tillegg, m.porsjoner
        FROM meny m JOIN rett r ON r.id = m.rett_id WHERE m.leverandor_id=? AND m.uke=? ORDER BY r.navn
    """, (leverandor, uke)).fetchall()
    retter = []
    for (id_, navn, under, protein, kat, tilb, typer, stikk, lenke, bilde, vurd, antv, tid, tillegg, pors) in rader:
        rett = Rett(leverandor=leverandor, id=id_, navn=navn, undertittel=under or "", uke=uke, hovedprotein=protein,
                    leverandor_kategori=kat or "", tilbehor=json.loads(tilb or "[]"),
                    rettstyper=json.loads(typer or "[]"), stikkord=json.loads(stikk or "[]"), lenke=lenke or "",
                    bilde=bilde or "", vurdering=vurd, antall_vurderinger=antv, tid_min=tid,
                    tillegg={int(k): float(v) for k, v in json.loads(tillegg or "{}").items()},
                    porsjoner=json.loads(pors or "[]"))
        n = db.execute("SELECT kcal, protein, fett, karbohydrater, fiber, salt, kilde, dekning FROM naeringsinnhold "
                       "WHERE rett_id=?", (id_,)).fetchone()
        if n:
            rett.naering = {k: v for k, v in zip(("kcal", "protein", "fett", "karbohydrater", "fiber", "salt"), n[:6])
                            if v is not None}
            rett.naering_kilde = n[6] or ""
            rett.naering_dekning = n[7]
        rett.allergener = [a for (a,) in db.execute("SELECT navn FROM allergen WHERE rett_id=?", (id_,))]
        rett.allergener_kjent = bool(db.execute("SELECT allergener_kjent FROM rett WHERE id=?", (id_,)).fetchone()[0])
        for (navn, mengde, enhet, porsjoner) in db.execute(
                "SELECT i.navn, ri.mengde, ri.enhet, ri.porsjoner FROM rett_ingrediens ri "
                "JOIN ingrediens i ON i.id = ri.ingrediens_id WHERE ri.rett_id=? ORDER BY ri.rowid", (id_,)):
            rett.ingredienser.append(navn)
            if mengde is not None:
                rett.ingrediens_mengder.append({"navn": navn, "mengde": mengde, "enhet": enhet or "",
                                                "porsjoner": porsjoner})
        retter.append(rett)
    return retter
