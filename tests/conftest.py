import shutil
from pathlib import Path

import pytest

from brauen import daten

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def wurzel(tmp_path):
    """Leeres Datenverzeichnis mit den echten Katalogen."""
    shutil.copytree(REPO / "data" / "katalog", tmp_path / "data" / "katalog")
    (tmp_path / "data" / "lager").mkdir()
    (tmp_path / "data" / "biere").mkdir()
    (tmp_path / "rezepte" / "angepasst").mkdir(parents=True)
    alt = daten.WURZEL
    daten.setze_wurzel(tmp_path)
    yield tmp_path
    daten.setze_wurzel(alt)


@pytest.fixture
def alex():
    from brauen.mmum import importiere
    return importiere(REPO / "rezepte" / "import" / "Hier_kommt_Alex.json")
