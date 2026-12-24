"""Schema pairs. Each module defines one source system and one target system."""

from structa_datagen.pairs import balcao__plataforma_z, loja_a__plataforma_x, loja_b__plataforma_y
from structa_datagen.spec import PairSpec

PAIRS: tuple[PairSpec, ...] = (
    loja_a__plataforma_x.PAIR,
    loja_b__plataforma_y.PAIR,
    balcao__plataforma_z.PAIR_C,
    balcao__plataforma_z.PAIR_D,
)
