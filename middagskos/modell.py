"""Normalisert rettmodell som er felles for alle leverandører."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields

# Kanoniske verdier for hovedprotein.
PROTEINER = [
    "laks", "torsk", "blaaskjell", "reker", "annen_fisk", "annen_sjomat",
    "storfe", "svin", "kylling", "lam", "vilt", "vegetar", "ukjent",
]

PROTEIN_VISNING = {
    "laks": "laks", "torsk": "torsk", "blaaskjell": "blåskjell", "reker": "reker",
    "annen_fisk": "annen fisk", "annen_sjomat": "annen sjømat", "storfe": "storfe",
    "svin": "svin", "kylling": "kylling/fjærfe", "lam": "lam", "vilt": "vilt",
    "vegetar": "vegetar", "ukjent": "ukjent",
}


@dataclass
class Rett:
    """Én rett på ukemenyen, normalisert på tvers av leverandører."""

    leverandor: str
    id: str
    navn: str
    undertittel: str = ""
    uke: str = ""
    hovedprotein: str = "ukjent"
    protein_forklaring: str = ""
    leverandor_kategori: str = ""  # leverandørens egen hovedingrediens, f.eks. «Storfe»
    tilbehor: list[str] = field(default_factory=list)  # potet, ris, pasta, ...
    rettstyper: list[str] = field(default_factory=list)  # pasta, burger, taco, karbonader, ...
    stikkord: list[str] = field(default_factory=list)  # panert, kjottdeig, laksefilet, ...
    leverandor_stikkord: list[str] = field(default_factory=list)  # leverandørens egne tagger
    ingredienser: list[str] = field(default_factory=list)
    # Tillegg i kroner for retten per porsjonsstørrelse. Nøkkel 0 = gjelder alle størrelser.
    tillegg: dict[int, float] = field(default_factory=dict)
    tillegg_merknad: str = ""
    porsjoner: list[int] = field(default_factory=list)
    lenke: str = ""
    bilde: str = ""
    vurdering: float | None = None
    antall_vurderinger: int | None = None
    tid_min: int | None = None
    merknader: list[str] = field(default_factory=list)
    variant_av: str = ""  # HelloFresh: proteinvariant av en annen rett
    # Næringsinnhold per porsjon: kcal, protein, fett, karbohydrater, fiber, salt (gram).
    naering: dict[str, float] = field(default_factory=dict)
    naering_kilde: str = ""  # «fra leverandør» eller «beregnet»
    # Ved beregnet næring: andel av ingrediensene (etter vekt) som ble funnet i Matvaretabellen (0–1).
    naering_dekning: float | None = None
    allergener: list[str] = field(default_factory=list)  # allergener leverandøren oppgir (ikke «spor av»)
    # True når leverandøren faktisk har oppgitt allergeninformasjon (også når lista er tom).
    allergener_kjent: bool = False
    # Ingrediensmengder for hele oppskriften: [{"navn", "mengde", "enhet", "porsjoner"}].
    # Brukes til å beregne næring via Matvaretabellen når leverandøren ikke oppgir den.
    ingrediens_mengder: list[dict] = field(default_factory=list)

    def tillegg_for(self, porsjoner: int) -> float | None:
        """Tillegg i kr for gitt porsjonsstørrelse; ``None`` hvis ukjent."""
        if porsjoner in self.tillegg:
            return self.tillegg[porsjoner]
        if 0 in self.tillegg:
            return self.tillegg[0]
        return None

    def har(self, stikkord: str) -> bool:
        return stikkord in self.stikkord

    @property
    def fullt_navn(self) -> str:
        return f"{self.navn} {self.undertittel}".strip()

    def til_dict(self) -> dict:
        d = asdict(self)
        d["tillegg"] = {str(k): v for k, v in self.tillegg.items()}
        return d

    @classmethod
    def fra_dict(cls, d: dict) -> "Rett":
        kjente = {f.name for f in fields(cls)}
        d = {k: v for k, v in d.items() if k in kjente}  # tål eldre/nyere JSON med andre felt
        d["tillegg"] = {int(k): float(v) for k, v in (d.get("tillegg") or {}).items()}
        return cls(**d)

    def kort_linje(self, porsjoner: int) -> str:
        """Kompakt beskrivelse (brukes også i KI-prompten for å spare tokens)."""
        tillegg = self.tillegg_for(porsjoner)
        tillegg_tekst = "ukjent" if tillegg is None else ("0" if tillegg == 0 else f"+{tillegg:g} kr")
        deler = [
            self.id,
            self.fullt_navn,
            f"protein={PROTEIN_VISNING.get(self.hovedprotein, self.hovedprotein)}",
        ]
        if self.rettstyper:
            deler.append("type=" + ",".join(self.rettstyper))
        if self.tilbehor:
            deler.append("tilbehør=" + ",".join(self.tilbehor))
        deler.append(f"tillegg@{porsjoner}p={tillegg_tekst}")
        if self.merknader:
            deler.append("merknad=" + "; ".join(self.merknader))
        return " | ".join(deler)
