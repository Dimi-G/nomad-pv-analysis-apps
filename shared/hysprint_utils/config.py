"""
Shared configuration constants for HySPRINT NOMAD Oasis apps.

Place this file at:  shared/hysprint_utils/config.py

All apps import from here:
    from hysprint_utils.config import URL_BASE, API_ENDPOINT, ENTRY_TYPES

Deploying this suite against a different Oasis: override the settings below with
environment variables instead of editing the defaults, so a fork can stay in sync
with upstream. Every setting NAME is read from PERSEUS_<NAME> first, then from
HYSPRINT_<NAME> (see setting()), e.g. PERSEUS_URL_BASE or HYSPRINT_URL_BASE.
"""

import os

# A setting is looked up under these prefixes, first match wins. bootstrap.py also copies
# every PERSEUS_<NAME> variable to HYSPRINT_<NAME>, so code that reads a HYSPRINT_ variable
# directly sees the Perseus value too.
SETTING_PREFIXES: tuple[str, ...] = ("PERSEUS_", "HYSPRINT_")


def setting(name: str, default: str) -> str:
    """Value of the setting NAME: PERSEUS_<NAME>, else HYSPRINT_<NAME>, else default.

    A variable set to the empty string counts as set and returns "", as before for
    HYSPRINT_ variables (App_dashboard uses that to switch a card off).
    """
    for prefix in SETTING_PREFIXES:
        value = os.environ.get(prefix + name)
        if value is not None:
            return value
    return default


# This branch (perseus) defaults to the Perseus Oasis: NOMAD 2.0 from FAIRmat's template,
# API under /backend, old GUI at /gui, schema nomad-tfsc-general. The HZB SE values, for
# running it there: URL_BASE "https://nomad-hzb-se.helmholtz-berlin.de", API_ENDPOINT
# "/nomad-oasis/api/v1", ID_PREFIX "HZB_", SCHEMA "hysprint".

# Base URL of the NOMAD Oasis instance (no trailing slash)
URL_BASE: str = setting("URL_BASE", "https://nomad-perseus.helmholtz-berlin.de")

# API path prefix (no trailing slash)
API_ENDPOINT: str = setting("API_ENDPOINT", "/backend/api/v1")

# Prefix of every sample and batch lab_id this Oasis's Excel files create
# ("HZB_<Project>_<Batch>_<Subbatch>_C-<Sample>" on HZB SE, "PERS_..." on Perseus).
ID_PREFIX: str = setting("ID_PREFIX", "PERS_")


def derive_gui_url(api_url: str) -> str:
    """Where the old NOMAD GUI is, from the full API URL (no trailing slash).

    The GUI sits next to the API (".../nomad-oasis/api/v1" -> ".../nomad-oasis/gui",
    ".../api/v1" -> ".../gui"), except on a NOMAD 2.0 Oasis from FAIRmat's template: its API
    is under "/backend" and the old GUI is at "/gui" on the root (".../backend/api/v1" ->
    ".../gui").
    """
    root = api_url.rstrip("/").split("/api/")[0].removesuffix("/api")
    return f"{root.removesuffix('/backend')}/gui"


# Absolute URL of the old NOMAD GUI, which every "open in NOMAD" link points into
# (no trailing slash). Set GUI_URL when the derived default does not fit the Oasis.
GUI_URL: str = setting("GUI_URL", derive_gui_url(URL_BASE + API_ENDPOINT)).rstrip("/")


def gui_url_for(api_url: str) -> str:
    """The old-GUI URL for the Oasis behind api_url: GUI_URL for the configured Oasis (so a
    GUI_URL setting applies everywhere), derive_gui_url() for any other."""
    if api_url.rstrip("/") == (URL_BASE + API_ENDPOINT).rstrip("/"):
        return GUI_URL
    return derive_gui_url(api_url)


# ---------------------------------------------------------------------------
# NOMAD schema entry-type names
# These are the only place in the entire codebase where schema names appear.
# Choose the set that matches the Oasis's schema plugin with the SCHEMA setting
# ("tfsc_general", the default on this branch, or "hysprint"), and override single names with
# ENTRY_TYPE_<KEY> (e.g. PERSEUS_ENTRY_TYPE_JV) if needed.
# ---------------------------------------------------------------------------
_HYSPRINT_ENTRY_TYPES: dict[str, str] = {
    # ELN entry types
    "batch": "HySprint_Batch",
    "sample": "HySprint_Sample",
    "jv": "HySprint_JVmeasurement",
    "eqe": "HySprint_EQEmeasurement",
    "mppt": "HySprint_SimpleMPPTracking",
    "abspl": "HySprint_AbsPLMeasurement",
    "xrd": "HySprint_XRD_XY",
    "trpl": "HySprint_TimeResolvedPhotoluminescence",
    "nmr": "HySprint_Simple_NMR",
    "sem": "HySprint_SEM",
    # NOMAD baseclass qualified names
    "base_measurement": "baseclasses.BaseMeasurement",
    "base_process": "baseclasses.BaseProcess",
}

# nomad-tfsc-general (Perseus). It has no AbsPL, XRD, TRPL, NMR or SEM entry types: those
# keys keep their HySprint names, which find nothing there, and the apps that use them are
# hidden on such an Oasis (DEPLOYMENT.md).
_TFSC_GENERAL_ENTRY_TYPES: dict[str, str] = {
    **_HYSPRINT_ENTRY_TYPES,
    "batch": "TFSC_General_Batch",
    "sample": "TFSC_General_Sample",
    "jv": "TFSC_General_JVmeasurement",
    "eqe": "TFSC_General_EQEmeasurement",
    "mppt": "TFSC_General_SimpleMPPTracking",
}

ENTRY_TYPE_SETS: dict[str, dict[str, str]] = {
    "hysprint": _HYSPRINT_ENTRY_TYPES,
    "tfsc_general": _TFSC_GENERAL_ENTRY_TYPES,
}

SCHEMA: str = setting("SCHEMA", "tfsc_general").strip().lower()
if SCHEMA not in ENTRY_TYPE_SETS:
    raise ValueError(
        f"Unknown SCHEMA setting {SCHEMA!r} (PERSEUS_SCHEMA or HYSPRINT_SCHEMA); "
        f"expected one of {sorted(ENTRY_TYPE_SETS)}"
    )

ENTRY_TYPES: dict[str, str] = {
    key: setting(f"ENTRY_TYPE_{key.upper()}", value)
    for key, value in ENTRY_TYPE_SETS[SCHEMA].items()
}

# The lab name users see in app titles and texts ("HySprint" on HZB SE, "PERSEUS" on Perseus):
# from the schema unless LAB_NAME is set.
LAB_NAME: str = setting("LAB_NAME", {"hysprint": "HySprint", "tfsc_general": "PERSEUS"}[SCHEMA])


# The entry classes of nomad-tfsc-general (tfsc_general_package.py), without their
# "TFSC_General_" prefix. Apps that name schema classes directly ("HySprint_SpinCoating") pass
# the HySprint name to schema_entry_type(), which gives the class of this Oasis's schema.
# Update when nomad-tfsc-general gains a class.
TFSC_GENERAL_CLASSES: frozenset[str] = frozenset(
    {
        "AtomicLayerDeposition",
        "Batch",
        "BladeCoating",
        "Cleaning",
        "Deposition",
        "Encapsulation",
        "EQEmeasurement",
        "Evaporation",
        "GravurePrinting",
        "Inkjet_Printing",
        "JVmeasurement",
        "Lamination",
        "LaserScribing",
        "Measurement",
        "Process",
        "Sample",
        "ScreenPrinting",
        "SimpleMPPTracking",
        "SlotDieCoating",
        "SpinCoating",
        "Sputtering",
        "SubBatch",
        "Substrate",
        "VoilaNotebook",
        "WetChemicalDepoistion",  # sic, the class name in nomad-tfsc-general
    }
)

SCHEMA_CLASS_PREFIXES: dict[str, str] = {"hysprint": "HySprint_", "tfsc_general": "TFSC_General_"}


def schema_entry_type(hysprint_name: str, schema: str | None = None) -> str | None:
    """The entry class of this Oasis's schema for a HySprint class name, or None when the
    schema has no such class (the caller then skips it: nothing to query).

    "HySprint_SpinCoating" stays as it is on HySprint and becomes "TFSC_General_SpinCoating"
    on tfsc-general; "HySprint_SEM" is None there. Names without the "HySprint_" prefix
    (e.g. "baseclasses.BaseProcess") are returned unchanged."""
    schema = schema or SCHEMA
    if schema == "hysprint" or not hysprint_name.startswith("HySprint_"):
        return hysprint_name
    suffix = hysprint_name.removeprefix("HySprint_")
    if schema == "tfsc_general":
        return f"TFSC_General_{suffix}" if suffix in TFSC_GENERAL_CLASSES else None
    raise ValueError(f"Unknown schema {schema!r}")


def schema_class_label(class_name: str) -> str:
    """A class name without this or any known schema prefix ("TFSC_General_SpinCoating" ->
    "SpinCoating"), for display."""
    for prefix in SCHEMA_CLASS_PREFIXES.values():
        if class_name.startswith(prefix):
            return class_name.removeprefix(prefix)
    return class_name
