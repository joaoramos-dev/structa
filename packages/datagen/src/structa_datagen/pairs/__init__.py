"""Schema pairs. Each module defines one source system and one target system."""

from structa_datagen.pairs import loja_a__plataforma_x, loja_b__plataforma_y
from structa_datagen.spec import PairSpec

PAIRS: tuple[PairSpec, ...] = (loja_a__plataforma_x.PAIR, loja_b__plataforma_y.PAIR)
