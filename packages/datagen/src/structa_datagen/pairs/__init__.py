"""Schema pairs. Each module defines one source system and one target system."""

from structa_datagen.pairs import loja_a__plataforma_x
from structa_datagen.spec import PairSpec

PAIRS: tuple[PairSpec, ...] = (loja_a__plataforma_x.PAIR,)
