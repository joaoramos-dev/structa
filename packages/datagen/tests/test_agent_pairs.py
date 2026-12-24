"""The two agent stores must differ exactly where the memory experiment says (ADR 0007)."""

from pathlib import Path

from structa_core.gold import ColumnMapping
from structa_datagen.dataset import LoadedPair, load_pair
from structa_datagen.pairs.balcao__plataforma_z import PAIR_C, PAIR_D

DATASETS = Path(__file__).resolve().parents[3] / "datasets"


def _by_target(loaded: LoadedPair, tag: str) -> dict[str, ColumnMapping]:
    return {str(m.target): m for m in loaded.gold.mappings if tag in m.tags}


def _descriptions(loaded: LoadedPair) -> dict[str, str]:
    return {
        f"{table.name}.{column.name}": column.description
        for table in loaded.source.tables
        for column in table.columns
        if column.description
    }


TEACH, MEASURE = load_pair(DATASETS, PAIR_C), load_pair(DATASETS, PAIR_D)


def test_both_stores_fill_the_same_target() -> None:
    assert TEACH.target == MEASURE.target
    assert TEACH.target_rows != MEASURE.target_rows


def test_shared_conventions_are_the_same_in_both_stores() -> None:
    taught, measured = _by_target(TEACH, "shared"), _by_target(MEASURE, "shared")

    assert len(taught) == 21
    assert {t: m.transforms for t, m in taught.items()} == {
        t: m.transforms for t, m in measured.items()
    }


def test_swapped_conventions_use_the_same_codes_with_other_meanings() -> None:
    taught, measured = _by_target(TEACH, "swapped"), _by_target(MEASURE, "swapped")

    assert len(taught) == 5
    assert taught.keys() == measured.keys()
    for target, mapping in taught.items():
        [before], [after] = mapping.transforms, measured[target].transforms
        assert before.kind == after.kind == "map_values"
        assert before.mapping.keys() == after.mapping.keys()
        assert all(before.mapping[code] != after.mapping[code] for code in before.mapping)


def test_only_the_swapped_columns_are_documented_and_only_where_they_changed() -> None:
    assert _descriptions(TEACH) == {}
    assert _descriptions(MEASURE).keys() == {
        str(m.sources[0]) for m in _by_target(MEASURE, "swapped").values()
    }
