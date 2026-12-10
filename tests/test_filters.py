import pytest

from src.filters import FilterSet, JobFilter, normalize
from src.models import JobPosting
from src.pipeline import load_yaml
from tests.conftest import ROOT


@pytest.fixture(scope="module")
def flt() -> JobFilter:
    return FilterSet.load(ROOT / "config" / "filters.yaml").default


def posting(title, *locations):
    return JobPosting(company_key="c", company="C", job_id="1", title=title, locations=locations, url="u")


def test_normalize_strips_case_accents_and_spaces():
    assert normalize("  Científico   de DATOS ") == "cientifico de datos"


@pytest.mark.parametrize("title", [
    "Data Scientist", "Senior DATA SCIENTIST AI", "Machine Learning Engineer (MLOps & AI Integration)",
    "Lead mlops platform", "Business Intelligence Developer", "Senior AI Engineer",
    "Head of Artificial Intelligence", "Analytics Engineer II", "Data Governance Manager",
])
def test_role_matches(flt, title):
    assert flt.title_matches(title)


@pytest.mark.parametrize("title", [
    "Software Engineer", "Payroll Administrator", "HTML Developer", "XML Integration Specialist",
    "Database Administrator",  # 'data' alone is not a role
    "Data Center Technician", "Process Analytical Technology Scientist",
])
def test_role_does_not_match(flt, title):
    assert not flt.title_matches(title)


@pytest.mark.parametrize("title", [
    "Werkstudent Data Engineer (d/m/w)", "Working Student - Data Analyst",
    "Data Scientist Internship", "Data Analyst Intern", "Data Protection Data Analyst",
    "STAGE 2027 - Data Scientist", "Discover Programme - Data Engineer", "XPLORER Data Analyst",
    "Praktikant Data Governance, Privacy & AI Regulation (w/m/d)", "Praktikum Data Science (m/w/d)",
    "Prácticas Data Analyst", "BECA Data Engineer", "Becario/a Data Scientist", "Graduate Trainee - Data Analyst",
])
def test_exclusions(flt, title):
    assert not flt.title_matches(title)


def test_exclusion_is_whole_word(flt):
    assert flt.title_matches("Data Analyst - Internal Audit")
    assert flt.title_matches("Data Scientist - Becas y Ayudas")  # "Becas" is not "Beca"
    assert flt.title_matches("Data Engineer, International Markets")


@pytest.mark.parametrize("location", [
    "28050, MADRID, Madrid", "Campus Repsol-Madrid", "Getafe Area", "Lisbon (Airbus Portugal)",
    "Hamburg - Finkenwerder", "United Kingdom - London", "Basel", "München", "Delegacion Barcelona-Barcelona",
    "Palau-solità i Plegamans, Catalonia, Spain", "Sant Cugat del Vallès", "SANT FELIU DE LLOBREGAT",
    "SANT ANDREU DE LA BARCA",
])
def test_location_aliases(flt, location):
    assert flt.location_matches((location,))


@pytest.mark.parametrize("location", [
    "Toulouse Area", "Bangalore Area", "6 Locations", "Immenstaad am Bodensee", "Rotterdam",
    "Porto, Porto District, Portugal", "United Kingdom - Sunbury", "Saint-Ouen, FR",
])
def test_location_rejected(flt, location):
    assert not flt.location_matches((location,))


def test_any_location_is_enough(flt):
    assert flt.is_relevant(posting("Data Scientist", "Toulouse Area", "Getafe"))
    assert not flt.is_relevant(posting("Data Scientist", "Toulouse Area"))


def test_company_override_replaces_only_given_keys():
    cfg = load_yaml(ROOT / "config" / "filters.yaml")
    cfg["company_overrides"] = {"airbus": {"locations": {"Toulouse": ["Toulouse"]}}}
    filters = FilterSet(cfg)
    airbus, other = filters.for_company("airbus"), filters.for_company("bbva")
    assert airbus.is_relevant(posting("Data Scientist", "Toulouse Area"))
    assert not airbus.is_relevant(posting("Data Scientist", "Madrid"))
    assert other.is_relevant(posting("Data Scientist", "Madrid"))
    assert not airbus.title_matches("Data Scientist Intern")  # exclusions inherited


@pytest.mark.parametrize("title", [
    "Data Analytics & AI Solutions Specialist - Manager II",   # BBVA, missed on 2026-12-10
    "Head of Data Analytics",
    "Data & Analytics Manager",
    "Advanced Analytics Lead",
    "AI Product Owner",
    "Lead AI Consultant",
    "AI/ML Engineer",
    "Especialista IA Generativa",
    "Responsable de IA y Datos",
    "GenAI Evangelist",
    "Senior Agentic Systems Developer",
    "MLOps Platform Lead",
])
def test_broader_roles_added_2026_12_10(title):
    shipped = FilterSet.load(ROOT / "config" / "filters.yaml").default
    assert shipped.title_matches(title)


@pytest.mark.parametrize("title", [
    "Maintenance Technician",      # "ai" inside a word
    "Sales Manager Asia",          # "ia" inside a word
    "AI Intern",                   # role matches, but the exclusion wins
])
def test_ai_ia_are_whole_words_and_exclusions_still_apply(title):
    shipped = FilterSet.load(ROOT / "config" / "filters.yaml").default
    assert not shipped.title_matches(title)


@pytest.mark.parametrize("title", [
    "Senior ML Engineer, Biologics Discovery - ES", "Data Engineering Lead", "Data Management & Governance Senior Specialist",
    "Associate Director, Real World Data Science", "Data Quality Developer", "Senior Data Integration Engineer",
    "Director, Data Product Centre of Excellence", "Full Stack Developer (Data Products)", "Semantics Data Developer",
    "ARQUITECTO/A BIG DATA ON PREMISE", "Data Ops Engineer (d/f/m)", "DataOps Engineer", "People Analytics Manager",
    "AI/ML Platform Lead",
])
def test_roles_added_2026_12_11(title):
    shipped = FilterSet.load(ROOT / "config" / "filters.yaml").default
    assert shipped.title_matches(title)


@pytest.mark.parametrize("location", [
    "Boadilla del Monte", "MAJADAHONDA, M, ES", "MD, ES", "Canary Wharf, 1 Churchill Place", "Amstelveen, NL",
    "Taufkirchen / Ottobrunn", "Unterschleißheim", "Oeiras, Lisboa", "Kaiseraugst", "Viladecans",
    "L'Hospitalet de Llobregat", "Diegem", "Eschborn", "Sandyford, Dublin 18", "Rivas-Vaciamadrid",
])
def test_nearby_towns_count_as_the_city(flt, location):
    assert flt.location_matches((location,))
