"""Classification used by scripts/near_misses.py."""

import importlib.util

import pytest

from src.filters import FilterSet
from tests.conftest import ROOT

spec = importlib.util.spec_from_file_location("near_misses", ROOT / "scripts" / "near_misses.py")
near_misses = importlib.util.module_from_spec(spec)
spec.loader.exec_module(near_misses)
FLT = FilterSet.load(ROOT / "config" / "filters.yaml").default


@pytest.mark.parametrize("title, locations, expected", [
    ("Quantitative Analyst", ("Madrid",), "titulo"),             # data-ish, in your city, no role
    ("Head of Reporting & Insights", ("2 Locations",), "titulo"),  # unknown city at listing time
    ("Data Engineer", ("Warsaw, Poland",), "ciudad"),            # role ok, other city
    ("Data Engineer", ("Madrid",), None),                        # already notified by the pipeline
    ("Sales Manager", ("Madrid",), None),                        # not data work
    ("Data Intern", ("Madrid",), None),                          # excluded on purpose
    ("Quantitative Analyst", ("Warsaw",), None),                 # neither filter
])
def test_classify(title, locations, expected):
    assert near_misses.classify(title, locations, FLT) == expected
