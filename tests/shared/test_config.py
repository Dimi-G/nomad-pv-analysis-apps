import importlib

import pytest

import hysprint_utils.config as config_module
from hysprint_utils.config import API_ENDPOINT, ENTRY_TYPES, URL_BASE


def test_url_base_no_trailing_slash():
    assert not URL_BASE.endswith("/"), "URL_BASE must not end with '/'"


def test_api_endpoint_no_trailing_slash():
    assert not API_ENDPOINT.endswith("/"), "API_ENDPOINT must not end with '/'"


def test_url_base_is_https():
    assert URL_BASE.startswith("https://"), "URL_BASE should use https"


def test_entry_types_all_present_and_non_empty():
    required_keys = {"batch", "jv", "eqe", "mppt", "abspl", "xrd", "trpl", "nmr"}
    missing = required_keys - set(ENTRY_TYPES.keys())
    assert not missing, "Missing ENTRY_TYPES keys: %s" % missing
    for key, value in ENTRY_TYPES.items():
        assert value, "ENTRY_TYPES[%r] must not be empty" % key


def test_entry_types_values_are_strings():
    for key, value in ENTRY_TYPES.items():
        assert isinstance(value, str), "ENTRY_TYPES[%r] must be a string" % key


def test_combined_url_valid():
    combined = URL_BASE + API_ENDPOINT
    assert "://" in combined
    assert not combined.endswith("/")


# =============================================================================
# Settings from the environment: PERSEUS_ before HYSPRINT_, SCHEMA, ID_PREFIX
# =============================================================================


_SETTING_NAMES = (
    "URL_BASE",
    "API_ENDPOINT",
    "GUI_URL",
    "ID_PREFIX",
    "SCHEMA",
    "ENTRY_TYPE_JV",
    "ENTRY_TYPE_BATCH",
)


@pytest.fixture
def load_config(monkeypatch):
    """Re-import hysprint_utils.config under a given environment; restore it afterwards."""
    for name in _SETTING_NAMES:
        for prefix in config_module.SETTING_PREFIXES:
            monkeypatch.delenv(prefix + name, raising=False)

    def load(**env):
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        return importlib.reload(config_module)

    yield load
    monkeypatch.undo()
    importlib.reload(config_module)


def test_defaults_are_the_perseus_oasis(load_config):
    config = load_config()
    assert config.URL_BASE == "https://nomad-perseus.helmholtz-berlin.de"
    assert config.API_ENDPOINT == "/backend/api/v1"
    assert config.GUI_URL == "https://nomad-perseus.helmholtz-berlin.de/gui"
    assert config.ID_PREFIX == "PERS_"
    assert config.SCHEMA == "tfsc_general"
    assert config.ENTRY_TYPES["jv"] == "TFSC_General_JVmeasurement"


def test_hzb_se_settings_give_the_hzb_se_oasis(load_config):
    config = load_config(
        HYSPRINT_URL_BASE="https://nomad-hzb-se.helmholtz-berlin.de",
        HYSPRINT_API_ENDPOINT="/nomad-oasis/api/v1",
        HYSPRINT_SCHEMA="hysprint",
        HYSPRINT_ID_PREFIX="HZB_",
    )
    assert config.GUI_URL == "https://nomad-hzb-se.helmholtz-berlin.de/nomad-oasis/gui"
    assert config.ENTRY_TYPES["jv"] == "HySprint_JVmeasurement"
    assert config.ID_PREFIX == "HZB_"


@pytest.mark.parametrize(
    "api_url, gui_url",
    [
        ("https://a.example.org/nomad-oasis/api/v1", "https://a.example.org/nomad-oasis/gui"),
        ("https://a.example.org/api/v1", "https://a.example.org/gui"),
        ("https://a.example.org/backend/api/v1", "https://a.example.org/gui"),
        ("https://a.example.org/backend/api/v1/", "https://a.example.org/gui"),
        ("https://a.example.org/nomad-oasis/api", "https://a.example.org/nomad-oasis/gui"),
    ],
)
def test_derive_gui_url(api_url, gui_url):
    assert config_module.derive_gui_url(api_url) == gui_url


def test_gui_url_setting_applies_to_the_configured_oasis_only(load_config):
    config = load_config(PERSEUS_GUI_URL="https://gui.example.org/old-gui/")
    assert config.GUI_URL == "https://gui.example.org/old-gui"
    assert config.gui_url_for(config.URL_BASE + config.API_ENDPOINT) == config.GUI_URL
    assert config.gui_url_for("https://b.example.org/nomad-oasis/api/v1") == (
        "https://b.example.org/nomad-oasis/gui"
    )


def test_hysprint_names_still_work(load_config):
    config = load_config(
        HYSPRINT_URL_BASE="https://other.example.org", HYSPRINT_API_ENDPOINT="/x/api/v1"
    )
    assert config.URL_BASE == "https://other.example.org"
    assert config.API_ENDPOINT == "/x/api/v1"


def test_perseus_name_wins_over_hysprint_name(load_config):
    config = load_config(
        HYSPRINT_URL_BASE="https://other.example.org",
        PERSEUS_URL_BASE="https://perseus.example.org",
    )
    assert config.URL_BASE == "https://perseus.example.org"


def test_empty_string_counts_as_set(load_config, monkeypatch):
    load_config()
    monkeypatch.setenv("PERSEUS_ID_PREFIX", "")
    monkeypatch.setenv("HYSPRINT_ID_PREFIX", "HZB_")
    assert config_module.setting("ID_PREFIX", "default") == ""


def test_tfsc_general_schema_selects_tfsc_entry_types(load_config):
    config = load_config(PERSEUS_SCHEMA="TFSC_General", PERSEUS_ID_PREFIX="PERS_")
    assert config.SCHEMA == "tfsc_general"
    assert config.ID_PREFIX == "PERS_"
    assert config.ENTRY_TYPES["batch"] == "TFSC_General_Batch"
    assert config.ENTRY_TYPES["sample"] == "TFSC_General_Sample"
    assert config.ENTRY_TYPES["jv"] == "TFSC_General_JVmeasurement"
    assert config.ENTRY_TYPES["eqe"] == "TFSC_General_EQEmeasurement"
    assert config.ENTRY_TYPES["mppt"] == "TFSC_General_SimpleMPPTracking"
    assert set(config.ENTRY_TYPES) == set(config.ENTRY_TYPE_SETS["hysprint"])


def test_single_entry_type_can_be_overridden(load_config):
    config = load_config(PERSEUS_SCHEMA="tfsc_general", PERSEUS_ENTRY_TYPE_JV="Custom_JV")
    assert config.ENTRY_TYPES["jv"] == "Custom_JV"
    assert config.ENTRY_TYPES["batch"] == "TFSC_General_Batch"


def test_unknown_schema_is_an_error(load_config):
    with pytest.raises(ValueError, match="Unknown SCHEMA"):
        load_config(PERSEUS_SCHEMA="tfsc")


# --- schema_entry_type: HySprint class names on another schema ------------------------------


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("HySprint_SpinCoating", "TFSC_General_SpinCoating"),
        ("HySprint_Inkjet_Printing", "TFSC_General_Inkjet_Printing"),
        ("HySprint_JVmeasurement", "TFSC_General_JVmeasurement"),
        ("HySprint_Process", "TFSC_General_Process"),
        ("HySprint_SEM", None),
        ("HySprint_DipCoating", None),
        ("HySprint_Annealing", None),
        ("baseclasses.BaseProcess", "baseclasses.BaseProcess"),
    ],
)
def test_schema_entry_type_on_tfsc_general(name, expected):
    assert config_module.schema_entry_type(name, "tfsc_general") == expected


def test_schema_entry_type_keeps_hysprint_names_on_hysprint():
    assert config_module.schema_entry_type("HySprint_SEM", "hysprint") == "HySprint_SEM"
    assert config_module.schema_entry_type("HySprint_GravurePrinting", "hysprint") == (
        "HySprint_GravurePrinting"
    )


def test_schema_entry_type_follows_the_schema_setting(load_config):
    config = load_config(PERSEUS_SCHEMA="tfsc_general")
    assert config.schema_entry_type("HySprint_Cleaning") == "TFSC_General_Cleaning"
    config = load_config(PERSEUS_SCHEMA="hysprint")
    assert config.schema_entry_type("HySprint_Cleaning") == "HySprint_Cleaning"


def test_the_tfsc_entry_types_are_tfsc_classes():
    """ENTRY_TYPES of tfsc_general name classes the schema has."""
    prefix = "TFSC_General_"
    for name in config_module.ENTRY_TYPE_SETS["tfsc_general"].values():
        if name.startswith(prefix):
            assert name.removeprefix(prefix) in config_module.TFSC_GENERAL_CLASSES


def test_schema_class_label_strips_either_prefix():
    assert config_module.schema_class_label("TFSC_General_SpinCoating") == "SpinCoating"
    assert config_module.schema_class_label("HySprint_SpinCoating") == "SpinCoating"
    assert config_module.schema_class_label("Other") == "Other"
