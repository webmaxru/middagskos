"""KI-modus: preferanser i fritekst, vurdert av en beslutningsmodell.

Flyt:
1. Regelmotoren kjører de harde filtrene (tillegg, porsjoner, forbudte ting).
2. De gjenværende rettene og husholdningens fritekst sendes i ÉN forespørsel til en
   *beslutningsmodell* (System One-API: TypeSafe «Jev» eller Microsoft-Decision-1),
   som svarer med en sannsynlighet per rett for at den passer ønskene.
3. Koden velger 5 retter med variasjonsreglene (maks én pasta/burger/taco osv.).
4. Forklaringene («hvorfor valgt») lages av koden ut fra rettens egenskaper,
   reglene og modellens sannsynlighet – modellen skriver ingen tekst selv.

Modellen kan bare svare på spørsmål om retter vi har sendt inn, så den kan ikke
finne på retter. Valgene sjekkes likevel mot ukemenyen og filtrene til slutt.
"""

from middagskos.ki.klient import (
    Beslutningsklient,
    KIFeil,
    MockKlient,
    SystemOneKlient,
    klient_fra_miljo,
)
from middagskos.ki.velger import ki_velg

__all__ = ["Beslutningsklient", "KIFeil", "MockKlient", "SystemOneKlient", "klient_fra_miljo", "ki_velg"]
