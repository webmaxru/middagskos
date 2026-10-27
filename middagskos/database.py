"""Lokal SQLite-database som samler menyhistorikk over mange uker.

Tabeller (stabile ID-er: rett-ID er leverandørens egen oppskrifts-ID med prefiks,
f.eks. ``GL-133865`` eller ``HF-6a95a1ea…``):

* ``leverandor``      – godtlevert, hellofresh
* ``uke``             – ISO-uke per leverandør, når den sist ble hentet
* ``rett``            – én rad per rett (navn, protein, tilbehør, lenke, bilde …)
* ``meny``            – hvilke retter som var på menyen hvilken uke, med tillegg per porsjonsstørrelse
* ``ingrediens``      – unike ingrediensnavn
* ``rett_ingrediens`` – kobling rett ↔ ingrediens
* ``naeringsinnhold`` – kcal, protein, fett, karbohydrater, fiber, salt per porsjon (+ kilde)
* ``allergen``        – allergener per rett

All skriving er «upsert», så ``oppdater`` kan kjøres så ofte man vil (idempotent).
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


def standard_databasefil() -> Path:
    return Path(os.environ.get("MIDDAGSKOS_DATABASE") or (standard_bufferkatalog() / "middagskos.sqlite"))


def koble_til(sti: str | Path | None = None) -> sqlite3.Connection:
    sti = Path(sti) if sti else standard_databasefil()
    sti.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(sti)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SKJEMA)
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
                                 rettstyper, stikkord, lenke, bilde, vurdering, antall_vurderinger, tid_min, oppdatert)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET navn=excluded.navn, undertittel=excluded.undertittel,
                    hovedprotein=excluded.hovedprotein, leverandor_kategori=excluded.leverandor_kategori,
                    tilbehor=excluded.tilbehor, rettstyper=excluded.rettstyper, stikkord=excluded.stikkord,
                    lenke=excluded.lenke, bilde=excluded.bilde, vurdering=excluded.vurdering,
                    antall_vurderinger=excluded.antall_vurderinger, tid_min=excluded.tid_min,
                    oppdatert=excluded.oppdatert
            """, (r.id, leverandor, r.navn, r.undertittel, r.hovedprotein, r.leverandor_kategori,
                  json.dumps(r.tilbehor, ensure_ascii=False), json.dumps(r.rettstyper, ensure_ascii=False),
                  json.dumps(r.stikkord, ensure_ascii=False), r.lenke, r.bilde, r.vurdering,
                  r.antall_vurderinger, r.tid_min, naa))
            db.execute("INSERT OR REPLACE INTO meny(leverandor_id, uke, rett_id, tillegg, porsjoner) VALUES (?,?,?,?,?)",
                       (leverandor, uke, r.id, json.dumps({str(k): v for k, v in r.tillegg.items()}),
                        json.dumps(r.porsjoner)))
            if r.ingredienser:
                db.execute("DELETE FROM rett_ingrediens WHERE rett_id=?", (r.id,))
                for navn in r.ingredienser:
                    navn = navn.strip()
                    if not navn:
                        continue
                    db.execute("INSERT OR IGNORE INTO ingrediens(navn) VALUES (?)", (navn,))
                    (ingrediens_id,) = db.execute("SELECT id FROM ingrediens WHERE navn=?", (navn,)).fetchone()
                    db.execute("INSERT OR IGNORE INTO rett_ingrediens(rett_id, ingrediens_id) VALUES (?,?)",
                               (r.id, ingrediens_id))
            if r.naering:
                n = r.naering
                db.execute("INSERT OR REPLACE INTO naeringsinnhold VALUES (?,?,?,?,?,?,?,?)",
                           (r.id, n.get("kcal"), n.get("protein"), n.get("fett"), n.get("karbohydrater"),
                            n.get("fiber"), n.get("salt"), r.naering_kilde or "fra leverandør"))
            if r.allergener:
                db.execute("DELETE FROM allergen WHERE rett_id=?", (r.id,))
                db.executemany("INSERT OR IGNORE INTO allergen VALUES (?,?)", [(r.id, a) for a in r.allergener])
        db.execute("INSERT OR REPLACE INTO uke(leverandor_id, uke, antall_retter, hentet) VALUES (?,?,?,?)",
                   (leverandor, uke, len(retter), naa))
    return len(retter)


def oppdater(databasefil: str | Path | None = None, *, leverandorer: list[str] | None = None,
             fra_uke: str | None = None, antall_uker: int = 3, bufferkatalog: str | None = None,
             logg=sys.stderr) -> dict:
    """Henter ``antall_uker`` uker fra og med neste salgsuke (eller ``fra_uke``) og lagrer dem.

    Trygt å kjøre ukentlig fra cron eller GitHub Actions: bufferen og hastighetsbegrensningen
    gjør at hver uke hentes høyst én gang per bufferperiode.
    """
    db = koble_til(databasefil)
    buffer = Hurtigbuffer(Path(bufferkatalog) if bufferkatalog else standard_bufferkatalog())
    klient = HoefligKlient()
    start = IsoUke.fra_tekst(fra_uke) if fra_uke else neste_salgsuke()
    rapport = {"database": str(databasefil or standard_databasefil()), "uker": []}
    for navn in leverandorer or list(LEVERANDORER):
        lev = hent_leverandor(navn, buffer=buffer, klient=klient)
        for i in range(antall_uker):
            uke = start.pluss(i)
            try:
                meny = lev.ukemeny(uke)
                retter = [r for r in meny.retter if r.navn]
                if not retter:
                    rapport["uker"].append({"leverandor": navn, "uke": str(uke), "status": "tom (ikke publisert)"})
                    continue
                antall = lagre_uke(db, navn, lev.visningsnavn, str(uke), retter)
                rapport["uker"].append({"leverandor": navn, "uke": str(uke), "status": "ok", "retter": antall})
            except Exception as feil:  # én feilende uke skal ikke stoppe resten
                rapport["uker"].append({"leverandor": navn, "uke": str(uke), "status": f"feil: {feil}"[:200]})
            if logg:
                siste = rapport["uker"][-1]
                print(f"[oppdater] {navn} {uke}: {siste['status']} {siste.get('retter', '')}", file=logg)
    rapport["nettkall"] = klient.antall_kall
    db.close()
    return rapport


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
        n = db.execute("SELECT kcal, protein, fett, karbohydrater, fiber, salt, kilde FROM naeringsinnhold "
                       "WHERE rett_id=?", (id_,)).fetchone()
        if n:
            rett.naering = {k: v for k, v in zip(("kcal", "protein", "fett", "karbohydrater", "fiber", "salt"), n[:6])
                            if v is not None}
            rett.naering_kilde = n[6] or ""
        rett.allergener = [a for (a,) in db.execute("SELECT navn FROM allergen WHERE rett_id=?", (id_,))]
        rett.ingredienser = [i for (i,) in db.execute(
            "SELECT i.navn FROM rett_ingrediens ri JOIN ingrediens i ON i.id = ri.ingrediens_id WHERE ri.rett_id=?",
            (id_,))]
        retter.append(rett)
    return retter
