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


# Base URL of the NOMAD Oasis instance (no trailing slash)
URL_BASE: str = setting("URL_BASE", "https://nomad-hzb-se.helmholtz-berlin.de")

# API path prefix (no trailing slash)
API_ENDPOINT: str = setting("API_ENDPOINT", "/nomad-oasis/api/v1")

# Prefix of every sample and batch lab_id this Oasis's Excel files create
# ("HZB_<Project>_<Batch>_<Subbatch>_C-<Sample>" on HZB SE, "PERS_..." on Perseus).
ID_PREFIX: str = setting("ID_PREFIX", "HZB_")

# ---------------------------------------------------------------------------
# NOMAD schema entry-type names
# These are the only place in the entire codebase where schema names appear.
# Choose the set that matches the Oasis's schema plugin with the SCHEMA setting
# ("hysprint", the default, or "tfsc_general"), and override single names with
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

SCHEMA: str = setting("SCHEMA", "hysprint").strip().lower()
if SCHEMA not in ENTRY_TYPE_SETS:
    raise ValueError(
        f"Unknown SCHEMA setting {SCHEMA!r} (PERSEUS_SCHEMA or HYSPRINT_SCHEMA); "
        f"expected one of {sorted(ENTRY_TYPE_SETS)}"
    )

ENTRY_TYPES: dict[str, str] = {
    key: setting(f"ENTRY_TYPE_{key.upper()}", value)
    for key, value in ENTRY_TYPE_SETS[SCHEMA].items()
}
