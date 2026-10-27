"""Leverandøradaptere. Hver adapter henter ukemenyen og gir normaliserte retter."""

from __future__ import annotations

from middagskos.leverandorer.base import Leverandor, Ukemeny
from middagskos.leverandorer.godtlevert import Godtlevert
from middagskos.leverandorer.hellofresh import HelloFresh

LEVERANDORER = {
    "godtlevert": Godtlevert,
    "hellofresh": HelloFresh,
}


def hent_leverandor(navn: str, **kwargs) -> Leverandor:
    try:
        klasse = LEVERANDORER[navn.lower()]
    except KeyError:
        gyldige = ", ".join(sorted(LEVERANDORER))
        raise ValueError(f"Ukjent leverandør «{navn}». Gyldige: {gyldige}.") from None
    return klasse(**kwargs)


__all__ = ["Leverandor", "Ukemeny", "Godtlevert", "HelloFresh", "LEVERANDORER", "hent_leverandor"]
