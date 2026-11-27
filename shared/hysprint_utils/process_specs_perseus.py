"""The Perseus process catalogue: the Excel columns of the Perseus Oasis (nomad-tfsc-general).

process_specs.PROCESSES is this catalogue when SCHEMA is "tfsc_general" (process_specs.py,
bottom). It has the same shape as the HySprint catalogue, so smart_databaser's lookups keep
working, plus what the Perseus sheet needs:

- "layout": the columns of the process in sheet order. An entry is a field name from "fields",
  or a tuple: ("optional", key) for an optional block shown when config[key] is on,
  ("indexed", group) for a repeated group, ("spinsteps",) for Spin Coating's rotation
  columns and ("annealing",) for the annealing block (see perseus_columns).
- per field: "description" and "suggest" (preset values), written into the sheet as a cell
  comment; any value can still be typed.
- per indexed entry: "only_if" (shown only when that config flag is on) and "unit_config" (the
  config key whose value fills "{unit}" in the column name, e.g. Solute concentration units).
- meta "choice_config": [(config_key, label, options, default)], dropdowns in the GUI.

The columns are those of the former Perseus_excel tool (excel_sequence_creator.py), in its
order, plus the columns of the HySprint catalogue that the tfsc parser also reads (Datetime and
Operator first in every process, Spin Delay, Laser Scribing's cell geometry, Thickness of
Evaporation/Sputtering/ALD, the extra Inkjet columns, GAVD, Experiment Info's Sample area).
nomad-baseclasses' solar_cell_batch_mapping reads every column (Experiment Info's Project_Name,
Batch, Subbatch and Sample make the Nomad ID). Optional blocks are offered only where the
mapping of that process reads them; Perseus_excel also offered some it ignores.

Fields the HySprint catalogue also has keep its archive "path" (copied from it); Perseus-only
fields have none yet, so smart_databaser does not autofill them.
"""

import copy

CONCENTRATION_UNITS = ["[mM]", "[mg/ml]", "[wt%]", "[ul/ml]"]

MATERIAL_SUGGESTIONS = ["PTAA", "Spiro-OMeTAD", "PEAI", "PCMB", "BCP", "P3HT"]
SOLVENT_SUGGESTIONS = ["IPA", "CB", "DMSO", "DMF", "ACN", "EtOH"]
SOLUTE_SUGGESTIONS = ["MAI", "FAI"]
ADDITIVE_SUGGESTIONS = ["tBP", "Li-TFSI"]
LAYER_TYPE_SUGGESTIONS = [
    "Hole Transport Layer",
    "Electron Transport Layer",
    "Absorber Layer",
    "Buffer Layer",
    "A.R.C.",
    "Back reflection",
    "Down conversion",
    "Encapsulation",
    "Light management",
    "Upconversion",
    "Back Contact",
    "Passivation",
    "Carbon Paste Layer",
    "Substrate Conductive Layer",
]

DATETIME_FIELD = {"test": "09.01.2026 10:19:00", "description": "Format: DD.MM.YYYY HH:MM:SS"}
OPERATOR_FIELD = {"test": "MaxMustermann"}

COATING_PROCESSES = (
    "Spin Coating",
    "Slot Die Coating",
    "Inkjet Printing",
    "Blade Coating",
    "Gravure Printing",
    "Screen Printing",
)
DEPOSITION_PROCESSES = ("Evaporation", "Sputtering", "ALD")


def _field(base_fields, label, test, **extra):
    """The field `label`: its archive path(s) from the HySprint catalogue when it has the
    field, the Perseus test value, and `extra` (description, suggest, ...)."""
    spec = {
        key: copy.deepcopy(value)
        for key, value in base_fields.get(label, {}).items()
        if key not in ("test", "dropdown")
    }
    spec["test"] = test
    spec.update(extra)
    return spec


def _fields(base_fields, rows):
    """{label: field} from rows of (label, test) or (label, test, extra dict)."""
    out = {}
    for row in rows:
        label, test, extra = row[0], row[1], (row[2] if len(row) > 2 else {})
        out[label] = _field(base_fields, label, test, **extra)
    return out


def _indexed_entry(base_entries, excel_key, test, **extra):
    entry = next(
        (copy.deepcopy(e) for e in base_entries if e["excel_key"] == excel_key),
        {"excel_key": excel_key},
    )
    entry["test"] = test
    entry.update(extra)
    if "{unit}" in excel_key:
        # A column named by its unit maps to a different archive quantity per unit.
        entry.pop("path", None)
    return entry


def _coating_common(base):
    spin = base["Spin Coating"]
    fields = spin["fields"]
    common = _fields(
        fields,
        [
            ("Datetime", DATETIME_FIELD["test"], {"description": DATETIME_FIELD["description"]}),
            ("Operator", OPERATOR_FIELD["test"]),
            (
                "Material name",
                "Cs0.05(MA0.17FA0.83)0.95Pb(I0.83Br0.17)3",
                {
                    "description": "Chemical formula or material name",
                    "suggest": MATERIAL_SUGGESTIONS,
                },
            ),
            (
                "Layer type",
                "Absorber Layer",
                {"description": "Layer function", "suggest": LAYER_TYPE_SUGGESTIONS},
            ),
            ("Layer thickness [nm]", 15),
            ("Morphology", "Uniform"),
            ("Notes", "Batch supplier-ID-Opened at-remaining shelf life"),
            ("Tool/GB name", "Loc Box"),
            ("Viscosity [mPa*s]", 0.5),
            ("Contact angle [°]", 30),
            ("Density [g/cm^3]", 10),
            ("Surface tension [mN/m]", 15),
            ("Room temperature [°C]", 23),
            ("Room/GB humidity [%]", 45),
            ("GB oxygen level [ppm]", 10),
            ("Solution volume [uL]", 100),
            ("Filter Material", "PTFE", {"description": "Filter material"}),
            ("Filter Pore Size [um]", 0.25),
        ],
    )
    solvents = spin["indexed"]["solvents"]
    solutes = spin["indexed"]["solutes"]
    indexed = {
        "solvents": [
            _indexed_entry(
                solvents, "Solvent {n} name", lambda n: "DMF", suggest=SOLVENT_SUGGESTIONS
            ),
            _indexed_entry(solvents, "Solvent {n} volume [uL]", lambda n: 10 * n),
            _indexed_entry(solvents, "Solvent {n} relative amount", lambda n: 1.5),
            _indexed_entry(
                solvents,
                "Solvent {n} chemical ID",
                lambda n: "Od5",
                only_if="solvent_tracking",
                description="Chemical ID of the Products sheet (product tracking)",
            ),
        ],
        "solutes": [
            _indexed_entry(
                solutes, "Solute {n} name", lambda n: "PbI2", suggest=SOLUTE_SUGGESTIONS
            ),
            _indexed_entry(
                solutes,
                "Solute {n} Concentration {unit}",
                lambda n: 1.42,
                unit_config="solute_conc_unit",
            ),
            _indexed_entry(
                solutes,
                "Solute {n} chemical ID",
                lambda n: "Sol1",
                only_if="solute_tracking",
                description="Chemical ID of the Products sheet (product tracking)",
            ),
        ],
        "additives": [
            {
                "excel_key": "Additive {n} name",
                "test": lambda n: "starch",
                "config_key": "additives",
                "suggest": ADDITIVE_SUGGESTIONS,
            },
            {
                "excel_key": "Additive {n} Concentration {unit}",
                "test": lambda n: 1.5,
                "unit_config": "additive_conc_unit",
            },
            {
                "excel_key": "Additive {n} chemical ID",
                "test": lambda n: "Ava2",
                "only_if": "additive_tracking",
                "description": "Chemical ID of the Products sheet (product tracking)",
            },
        ],
    }
    optional = {
        "layer_tracking": {
            "Layer chemical ID": {
                "test": "LayerID",
                "description": "Chemical ID of the Products sheet (product tracking)",
            }
        },
        "annealing": _fields(
            base["Spin Coating"]["fields"],
            [
                ("Annealing time [min]", 30),
                ("Annealing temperature [°C]", 120),
                ("Annealing atmosphere", "N2"),
            ],
        ),
        "IRannealing": {
            "IR annealing power [W]": {"test": 100},
            "IR annealing distance [mm]": {"test": 50},
        },
        "antisolvent": _fields(
            spin["optional"]["antisolvent"],
            [
                ("Anti solvent name", "Toluene"),
                ("Anti solvent volume [ml]", 0.3),
                ("Anti solvent dropping time [s]", 25),
                ("Anti solvent dropping speed [ul/s]", 50),
                ("Anti solvent dropping heigt [mm]", 30),
            ],
        ),
        "gasquenching": copy.deepcopy(spin["optional"]["gasquenching"]),
        "vacuumquenching": _fields(
            spin["optional"]["vacuumquenching"],
            [
                ("Vacuum quenching duration [s]", 20),
                ("Vacuum quenching start time [s]", 8),
                ("Vacuum quenching pressure [bar]", 0.01),
            ],
        ),
        "airknifegasquenching": _fields(
            base["Screen Printing"]["optional"]["airknifequenching"],
            [
                ("Air knife angle [°]", 45),
                ("Air knife gap [cm]", 0.5),
                ("Bead volume [mm/s]", 2),
                ("Drying speed [cm/min]", 30),
                ("Drying gas temperature [°C]", 60),
                ("Heat transfer coefficient [W m^-2 K^-1]", 3),
            ],
        ),
        "gavd": copy.deepcopy(base["Inkjet Printing"]["optional"]["gavd"]),
    }
    return common, indexed, optional


# Optional blocks of the coating processes, in sheet order (annealing comes first, through the
# ("annealing",) layout entry). Each process offers only the quenching its mapping reads.
_QUENCHING_ORDER = (
    ("antisolvent", "Antisolvent"),
    ("gasquenching", "Gas Quenching"),
    ("vacuumquenching", "Vacuum Quenching"),
    ("airknifegasquenching", "Air Knife Quenching"),
    ("gavd", "GAVD"),
)
_COATING_QUENCHING = {
    "Spin Coating": ("antisolvent", "gasquenching", "vacuumquenching"),
    "Slot Die Coating": ("airknifegasquenching",),
    "Inkjet Printing": ("gavd",),
    "Blade Coating": ("gasquenching", "vacuumquenching", "airknifegasquenching"),
    "Gravure Printing": ("antisolvent", "airknifegasquenching"),
    "Screen Printing": ("gasquenching", "airknifegasquenching"),
}

_COATING_LAYOUT_HEAD = [
    "Datetime",
    "Operator",
    "Material name",
    "Layer type",
    ("optional", "layer_tracking"),
    "Layer thickness [nm]",
    "Morphology",
    "Notes",
    "Tool/GB name",
    "Viscosity [mPa*s]",
    "Contact angle [°]",
    "Density [g/cm^3]",
    "Surface tension [mN/m]",
    "Room temperature [°C]",
    "Room/GB humidity [%]",
    "GB oxygen level [ppm]",
    "Solution volume [uL]",
    "Filter Material",
    "Filter Pore Size [um]",
    ("indexed", "solvents"),
    ("indexed", "solutes"),
    ("indexed", "additives"),
]


def _coating_specific_fields(base):
    """(layout entries, fields) of the columns each coating process adds after the
    solution."""
    inkjet = base["Inkjet Printing"]["fields"]
    blade = base["Blade Coating"]["fields"]
    screen = base["Screen Printing"]["fields"]
    sdc = base["Slot Die Coating"]["fields"]
    spin = base["Spin Coating"]["fields"]
    rows = {
        "Spin Coating": _fields(
            spin,
            [
                ("Spin Delay [s]", 0.5),
                ("Rotation speed [rpm]", 1500),
                ("Rotation time [s]", 30),
                ("Acceleration [rpm/s]", 500),
            ],
        ),
        "Slot Die Coating": _fields(
            sdc,
            [
                ("Flow rate [ul/min]", 25),
                ("Head gap [mm]", 0.3),
                ("Speed [mm/s]", 15),
                ("Chuck heating temperature [°C]", 60),
            ],
        ),
        "Inkjet Printing": _fields(
            inkjet,
            [
                ("Printhead name", "Spectra 0.8uL"),
                ("Number of active nozzles", 128),
                ("Active nozzles", "all"),
                ("Droplet density [dpi]", 400, {"description": "Droplet density in X"}),
                ("Droplet density Y [dpi]", 300),
                ("Quality factor", 3),
                ("Step size", 10),
                ("Printing direction", 10),
                ("Number of swaths", 10),
                ("Printed area [mm²]", 100),
                ("Droplet per second [1/s]", 5000),
                ("Droplet volume [pl]", 10),
                ("Ink reservoir pressure [bar]", 0.3),
                ("Table temperature [°C]", 40),
                ("Dropping Height [mm]", 12),
                ("Substrate thickness [mm]", 20),
                ("Printing speed [mm/s]", 10),
                ("Print head angle [deg]", 13),
                ("Nozzle temperature [°C]", 35),
                ("Nozzle voltage config file", "testfile.txt"),
                ("Image used", "Square inch 300 dpi"),
            ],
        ),
        "Blade Coating": _fields(
            blade,
            [
                ("Blade Speed [mm/s]", 1),
                ("Dispensed Ink Volume [uL]", 4),
                ("Blade Gap [um]", 100),
                ("Blade Size", "free text"),
                ("Coating Width [mm]", 100),
                ("Coating Length [mm]", 200),
                ("Dead Length [mm]", 50),
                ("Bed Temperature [°C]", 60),
                ("Ink Temperature [°C]", 40),
            ],
        ),
        "Gravure Printing": _fields(
            {},
            [
                ("Coating Speed [m/min]", 1),
                ("Screen Ruling [lines/cm]", 150),
                ("R2R or S2S", "R2R", {"suggest": ["R2R", "S2S"]}),
                ("Forward or Reverse", "Forward", {"suggest": ["Forward", "Reverse"]}),
                ("Cell Type", "Diamond"),
                ("Ink Temperature [°C]", 60),
            ],
        ),
        "Screen Printing": _fields(
            screen,
            [
                ("Mesh material", "Polyester", {"description": "Screen mesh material type"}),
                (
                    "Mesh count [meshes/cm]",
                    120,
                    {"description": "Number of mesh openings per centimeter"},
                ),
                ("Mesh thickness [um]", 50, {"description": "Thickness of the mesh fabric"}),
                (
                    "Thread diameter [um]",
                    34,
                    {"description": "Diameter of individual mesh threads"},
                ),
                ("Mesh opening [um]", 49, {"description": "Size of individual mesh openings"}),
                (
                    "Mesh tension [N/cm]",
                    20,
                    {"description": "Applied tension on the mesh during printing"},
                ),
                (
                    "Mesh angle [°]",
                    22.5,
                    {"description": "Angle of mesh relative to printing direction"},
                ),
                (
                    "Emulsion material",
                    "Photopolymer",
                    {"description": "Type of emulsion used for stencil"},
                ),
                (
                    "Emulsion thickness [um]",
                    15,
                    {"description": "Thickness of the emulsion layer"},
                ),
                (
                    "Squeegee material",
                    "Polyurethane",
                    {"description": "Material of the squeegee blade"},
                ),
                (
                    "Squeegee shape",
                    "Rectangle",
                    {
                        "description": "Cross-sectional shape of squeegee",
                        "suggest": ["Rectangle", "Diamond", "Round"],
                    },
                ),
                (
                    "Squeegee angle [°]",
                    75,
                    {"description": "Angle of squeegee relative to screen surface"},
                ),
                (
                    "Printing speed [mm/s]",
                    50,
                    {"description": "Speed of squeegee movement during printing"},
                ),
                (
                    "Printing direction",
                    "Forward",
                    {"description": "Forward or Backward", "suggest": ["Forward", "Backward"]},
                ),
                (
                    "Printing pressure [bar]",
                    2.5,
                    {"description": "Applied pressure during printing stroke"},
                ),
                (
                    "Snap-off distance [mm]",
                    1.5,
                    {"description": "Gap between screen and substrate during printing"},
                ),
                (
                    "Printing method",
                    "R2R",
                    {"description": "R2R or S2S", "suggest": ["R2R", "S2S"]},
                ),
            ],
        ),
    }
    layouts = {name: list(fields) for name, fields in rows.items()}
    # Spin Coating's rotation columns depend on the number of steps (perseus_columns).
    layouts["Spin Coating"] = ["Spin Delay [s]", ("spinsteps",)]
    return layouts, rows


_COATING_DEFAULTS = {
    "solvents": 1,
    "solutes": 1,
    "additives": 0,
    "solute_conc_unit": "[mM]",
    "additive_conc_unit": "[mg/ml]",
}

_TRACKING_CONFIG = [
    ("solvent_tracking", "Solvent IDs"),
    ("solute_tracking", "Solute IDs"),
    ("additive_tracking", "Additive IDs"),
    ("layer_tracking", "Layer ID"),
]


def _coating_processes(base):
    common, indexed, optional = _coating_common(base)
    layouts, specific = _coating_specific_fields(base)
    base_steps = base["Spin Coating"]["indexed"]["spinsteps"]
    spin_steps = [
        _indexed_entry(base_steps, "Rotation speed {n} [rpm]", lambda n: 3000 + n),
        _indexed_entry(base_steps, "Rotation time {n} [s]", lambda n: 30 + n),
        _indexed_entry(base_steps, "Acceleration {n} [rpm/s]", lambda n: 1000 + n),
    ]
    processes = {}
    for name in COATING_PROCESSES:
        quenching = _COATING_QUENCHING[name]
        numeric = [
            ("solvents", "Solvents", 0, 20),
            ("solutes", "Solutes", 0, 20),
            ("additives", "Additives", 0, 20),
        ]
        defaults = dict(_COATING_DEFAULTS)
        if name == "Spin Coating":
            # The mapping reads at most four numbered rotation steps.
            numeric.append(("spinsteps", "Steps", 1, 4))
            defaults["spinsteps"] = 1
        boolean = [(key, label) for key, label in _QUENCHING_ORDER if key in quenching]
        boolean += _TRACKING_CONFIG + [("annealing", "Annealing"), ("IRannealing", "IR Annealing")]
        defaults.update({key: False for key, _label in boolean})
        process_indexed = copy.deepcopy(indexed)
        if name == "Spin Coating":
            process_indexed["spinsteps"] = spin_steps
        processes[name] = {
            "meta": {
                "family": "coating",
                "material_gated": True,
                "numeric_config": numeric,
                "boolean_config": boolean,
                "choice_config": [
                    ("solute_conc_unit", "Solute unit", CONCENTRATION_UNITS, "[mM]"),
                    ("additive_conc_unit", "Additive unit", CONCENTRATION_UNITS, "[mg/ml]"),
                ],
                "config_defaults": defaults,
            },
            "fields": {**copy.deepcopy(common), **copy.deepcopy(specific[name])},
            "indexed": process_indexed,
            "optional": {
                key: copy.deepcopy(block)
                for key, block in optional.items()
                if key in quenching or key in ("layer_tracking", "annealing", "IRannealing")
            },
            "layout": _COATING_LAYOUT_HEAD
            + layouts[name]
            + [("annealing",)]
            + [("optional", key) for key, _label in _QUENCHING_ORDER if key in quenching],
        }
    return processes


def _deposition_processes(base):
    processes = {}
    for name in DEPOSITION_PROCESSES:
        base_fields = base[name]["fields"]
        head = _fields(
            base_fields,
            [
                (
                    "Datetime",
                    DATETIME_FIELD["test"],
                    {"description": DATETIME_FIELD["description"]},
                ),
                ("Operator", OPERATOR_FIELD["test"]),
                (
                    "Material name",
                    "Cs0.05(MA0.17FA0.83)0.95Pb(I0.83Br0.17)3",
                    {"suggest": MATERIAL_SUGGESTIONS},
                ),
                ("Layer type", "Absorber", {"suggest": LAYER_TYPE_SUGGESTIONS}),
                ("Layer thickness [nm]", 25),
                ("Transmission [%]", 95),
                ("Morphology", "Uniform"),
                ("Tool/GB name", "Loc1 Box"),
                ("Room temperature [°C]", 23),
                ("Room/GB humidity [%]", 45),
                ("GB oxygen level [ppm]", 10),
            ],
        )
        if name == "Evaporation":
            rows = [
                ("Organic", True),
                ("Sample holder width [mm]", "25"),
                ("Base pressure [bar]", 1e-6),
                ("Pressure start [bar]", 5e-6),
                ("Pressure end [bar]", 3e-6),
                ("Source temperature start[°C]", 150),
                ("Source temperature end[°C]", 160),
                ("Substrate temperature [°C]", 25),
                ("Thickness [nm]", 100),
                ("Rate start [angstrom/s]", 0.5),
                ("Rate target [angstrom/s]", 1.0),
                ("Tooling factor", 1.5),
                ("Notes", "Evaporation Test"),
            ]
        elif name == "Sputtering":
            rows = [
                ("Gas", "Argon"),
                ("Temperature [°C]", 200),
                ("Pressure [mbar]", 0.01),
                ("Deposition time [s]", 300),
                ("Burn in time [s]", 60),
                ("Power [W]", 150),
                ("Rotation rate [rpm]", 30),
                ("Thickness [nm]", 50),
                ("Gas flow rate [cm^3/min]", 20),
                ("Notes", "Test Sputtering"),
            ]
        else:
            rows = [
                ("Source", "TMA"),
                ("Thickness [nm]", 25),
                ("Temperature [°C]", 150),
                ("Rate [A/s]", 0.1),
                ("Time [s]", 1800),
                ("Number of cycles", 250),
                ("Precursor 1", "TMA"),
                ("Pulse duration 1 [s]", 0.2),
                ("Manifold temperature 1 [°C]", 80),
                ("Bottle temperature 1 [°C]", 25),
                ("Precursor 2 (Oxidizer/Reducer)", "H2O"),
                ("Pulse duration 2 [s]", 0.1),
                ("Manifold temperature 2 [°C]", 70),
                ("Notes", "ALD Note"),
            ]
        own = _fields(base_fields, rows)
        boolean = [("layer_tracking", "Layer ID")]
        optional = {
            "layer_tracking": {
                "Layer chemical ID": {
                    "test": "LayerID",
                    "description": "Chemical ID of the Products sheet (product tracking)",
                }
            }
        }
        carbon = []
        if name == "Evaporation":
            boolean.append(("carbon_paste", "Carbon Paste"))
            optional["carbon_paste"] = {"Drying Time [s]": {"test": 90}}
            carbon = [("optional", "carbon_paste")]
        processes[name] = {
            "meta": {
                "material_gated": True,
                "numeric_config": [],
                "boolean_config": boolean,
                "config_defaults": {key: False for key, _label in boolean},
            },
            "fields": {**head, **own},
            "optional": optional,
            # A carbon paste layer: its example material and layer type (the mapping makes
            # it a CarbonPasteLayer from the layer type).
            "test_overrides": {
                "carbon_paste": {"Material name": "C", "Layer type": "Carbon Paste Layer"}
            },
            "layout": [
                "Datetime",
                "Operator",
                "Material name",
                "Layer type",
                ("optional", "layer_tracking"),
                "Layer thickness [nm]",
                "Transmission [%]",
                "Morphology",
                "Tool/GB name",
                "Room temperature [°C]",
                "Room/GB humidity [%]",
                "GB oxygen level [ppm]",
                *carbon,
                *[label for label, *_ in rows],
            ],
        }
    return processes


def _simple(fields, layout=None, **meta):
    full_meta = {"material_gated": False, "numeric_config": [], "boolean_config": []}
    full_meta.update(meta)
    return {"meta": full_meta, "fields": fields, "layout": layout or list(fields)}


def _cleaning_processes(base):
    plasma = base["Cleaning O2-Plasma"]
    uv = base["Cleaning UV-Ozone"]["fields"]
    head = [
        ("Datetime", DATETIME_FIELD["test"], {"description": DATETIME_FIELD["description"]}),
        ("Operator", OPERATOR_FIELD["test"]),
    ]
    solvents = plasma["indexed"]["solvents"]
    wet = _simple(
        _fields(
            {},
            [*head, ("Notes", "Can be disclosed:Yes/No, Recipe"), ("Tool/GB name", "Glovebox1")],
        ),
        family="cleaning",
        # The same control as the coating processes' (smart_databaser groups them by key); the
        # mapping reads Solvent 1 to Solvent 9 only.
        numeric_config=[("solvents", "Solvents", 0, 20)],
        config_defaults={"solvents": 2},
    )
    wet["indexed"] = {
        "solvents": [
            _indexed_entry(solvents, "Solvent {n}", lambda n: "Hellmanex"),
            _indexed_entry(solvents, "Time {n} [s]", lambda n: 30 + n),
            _indexed_entry(solvents, "Temperature {n} [°C]", lambda n: 60 + n),
        ]
    }
    wet["layout"] = list(wet["fields"]) + [("indexed", "solvents")]
    return {
        "Wet Cleaning": wet,
        "Cleaning/Activation O2-Plasma": _simple(
            _fields(
                plasma["fields"],
                [
                    *head,
                    ("Notes", "Plasma cleaning notes"),
                    ("Gas-Plasma Gas", "Oxygen"),
                    ("Gas-Plasma Time [s]", 180),
                    ("Gas-Plasma Power [W]", 50),
                    ("Tool/GB name", "Loc1 Box"),
                ],
            ),
            family="cleaning",
        ),
        "Cleaning/Activation UV-Ozone": _simple(
            _fields(
                uv,
                [
                    *head,
                    ("Notes", "Ozone cleaning notes"),
                    ("UV-Ozone Time [s]", 900),
                    ("Tool/GB name", "Loc1 Box"),
                ],
            ),
            family="cleaning",
        ),
        "Cleaning/Activation Corona": _simple(
            _fields(
                {},
                [
                    *head,
                    ("Corona Time [s]", 5),
                    ("Corona Power [W]", 50),
                    ("Tool/GB name", "Corona tool"),
                    ("Notes", "Corona cleaning notes"),
                ],
            ),
            family="cleaning",
        ),
    }


def _experiment_info(base):
    info = base["Experiment Info"]["fields"]
    return _simple(
        _fields(
            info,
            [
                ("Date", "21-05-2025", {"description": "Format: DD-MM-YYYY"}),
                ("Project_Name", "Project"),
                ("Batch", "1"),
                ("Subbatch", "1"),
                ("Sample", "1"),
                ("Nomad ID", ""),
                (
                    "Variation",
                    "1000 rpm",
                    {"description": "Describe the main variation parameter for this sample"},
                ),
                ("Architecture", "nip"),
                ("Sample dimension", "1 cm x 1 cm"),
                ("Sample area [cm^2]", 1.0),
                ("Pixel area [cm^2]", 0.16, {"description": "Active area of each pixel"}),
                ("Module Active Area [cm^2]", 0.16),
                ("Module Dead Area [cm^2]", 0.10, {"description": "Interconnects etc dead area"}),
                ("Module Geometrical Fill Factor", 0.8),
                (
                    "Number of pixels",
                    6,
                    {"description": "Number of individual solar cell pixels on the substrate"},
                ),
                ("Is module", "FALSE"),
                ("Pixel connection", "Parallel"),
                ("Module dimension after encapsulation", "16 x 16"),
                ("Substrate material", "Soda Lime Glass", {"suggest": ["SLG", "PET"]}),
                ("Substrate conductive layer", "ITO"),
                ("Transmission [%]", 90),
                ("Sheet Resistance [Ohms/square]", 10),
                ("TCO thickness [nm]", 150),
                ("Number of junctions", 1),
                ("Notes", "Experiment Notes"),
            ],
        )
    )


def _other_processes(base):
    laser = base["Laser Scribing"]["fields"]
    head = [
        ("Datetime", DATETIME_FIELD["test"], {"description": DATETIME_FIELD["description"]}),
        ("Operator", OPERATOR_FIELD["test"]),
    ]
    return {
        "Laser Scribing": _simple(
            _fields(
                laser,
                [
                    *head,
                    ("Patterning Step", "P1,P2,P3, commercially etched"),
                    ("Laser wavelength [nm]", 532),
                    ("Laser pulse time [ps]", 8),
                    ("Laser pulse frequency [kHz]", 80),
                    ("Speed [mm/s]", 100),
                    ("Fluence [J/cm2]", 0.5),
                    ("Power [%]", 75),
                    ("Layout", "BBBB, minimodule"),
                    ("Notes", "Platform:EP3"),
                    ("Recipe file", "test_scribing_recipe.xml"),
                    ("Dead area [cm2]", 2),
                    ("Width of cell [mm]", 5),
                    ("Number of cells", 6),
                ],
            )
        ),
        "Lamination": _simple(
            _fields(
                {},
                [
                    head[0],
                    ("Tool/GB name", "Laminator1"),
                    ("Operator", "Operator Name"),
                    ("Notes", "Lamination notes"),
                    ("Temperature [°C]", 150),
                    ("Pressure [MPa]", 0.5),
                    ("Force [N]", 500),
                    ("Area [mm²]", 100),
                    ("Time [s]", 300),
                    ("Heat up time [s]", 60),
                    ("Cool down time [s]", 120),
                    ("Stamp Material", "EVA"),
                    ("Stamp Thickness [mm]", 0.5),
                    ("Stamp Area [mm²]", 100),
                ],
            )
        ),
        "Encapsulation": _simple(
            _fields(
                {},
                [
                    *head,
                    ("Notes", "Encapsulation notes"),
                    (
                        "Encapsulation Method",
                        "Roll-to-Roll (R2R)",
                        {"suggest": ["Sheet-to-Sheet (S2S)", "Roll-to-Roll (R2R)"]},
                    ),
                    (
                        "Sides Encapsulated",
                        "Both Sides",
                        {"suggest": ["Single Side", "Both Sides"]},
                    ),
                    (
                        "Adhesive Application Method",
                        "Dispensing",
                        {
                            "suggest": [
                                "Spiral Bar Coating",
                                "Slot Die Coating",
                                "Blade Coating",
                                "Dispensing",
                                "Pressure Sensitive Adhesive Film",
                                "Other",
                            ]
                        },
                    ),
                    ("Adhesive Name", "EVA"),
                    ("Adhesive Thickness [um]", 450),
                    (
                        "Adhesive chemical ID",
                        "Adh-1",
                        {"description": "Chemical ID of the Products sheet (product tracking)"},
                    ),
                    ("Barrier Foil", "PET/AlOx"),
                    (
                        "Barrier Foil chemical ID",
                        "Bar-1",
                        {"description": "Chemical ID of the Products sheet (product tracking)"},
                    ),
                    ("Lamination Area [mm²]", 100),
                    ("Lamination Pressure [MPa]", 50),
                    ("Lamination Temperature [°C]", 100),
                    ("Curing Lamp Details", "UV LED array"),
                    ("Curing Wavelength [nm]", 365),
                    ("Curing Intensity [mW/cm²]", 100),
                    ("Curing Exposure Time [s]", 30),
                    ("Curing Distance [mm]", 50),
                    ("Curing Atmosphere", "N2"),
                ],
            )
        ),
        "Generic Process": _simple(
            _fields(
                base["Generic Process"]["fields"],
                [
                    *head,
                    ("Name", "Test Generic Process"),
                    ("Notes", "This is a test generic process"),
                ],
            )
        ),
    }


def build_perseus_processes(base):
    """The Perseus catalogue, built on `base`, the HySprint catalogue (process_specs's
    PROCESSES), whose archive paths the shared fields reuse."""
    processes = {"Experiment Info": _experiment_info(base)}
    processes.update(_cleaning_processes(base))
    processes.update(_coating_processes(base))
    processes.update(_deposition_processes(base))
    processes.update(_other_processes(base))
    return processes


# ---------------------------------------------------------------------------
# Sheet columns
# ---------------------------------------------------------------------------


def _test(spec, n=None):
    test = spec.get("test")
    return test(n) if callable(test) else test


def _column(label, spec, test):
    return {
        "label": label,
        "test": test,
        "description": spec.get("description"),
        "suggest": spec.get("suggest"),
    }


def perseus_columns(processes, process_name, config=None):
    """The columns of one process of a Perseus sheet, in order, for the given config: a list
    of {"label", "test", "description", "suggest"}."""
    config = config or {}
    spec = processes[process_name]
    fields = spec.get("fields", {})
    overrides = {}
    for flag, values in spec.get("test_overrides", {}).items():
        if config.get(flag):
            overrides.update(values)
    columns = []

    def add_field(label, field):
        columns.append(_column(label, field, overrides.get(label, _test(field))))

    def add_indexed(group, count):
        for n in range(1, count + 1):
            for entry in spec["indexed"][group]:
                if entry.get("only_if") and not config.get(entry["only_if"]):
                    continue
                unit = ""
                if entry.get("unit_config"):
                    unit = config.get(entry["unit_config"]) or _choice_default(
                        spec, entry["unit_config"]
                    )
                label = entry["excel_key"].format(n=n, unit=unit)
                columns.append(_column(label, entry, _test(entry, n)))

    for item in spec["layout"]:
        if isinstance(item, str):
            add_field(item, fields[item])
        elif item[0] == "optional":
            if config.get(item[1]):
                for label, field in spec["optional"][item[1]].items():
                    add_field(label, field)
        elif item[0] == "indexed":
            add_indexed(item[1], int(config.get(item[1], 0) or 0))
        elif item[0] == "spinsteps":
            steps = int(config.get("spinsteps", 1) or 0)
            if steps == 1:
                for label in ("Rotation speed [rpm]", "Rotation time [s]", "Acceleration [rpm/s]"):
                    add_field(label, fields[label])
            else:
                add_indexed("spinsteps", steps)
        elif item[0] == "annealing":
            # One annealing block: IR annealing adds its power and distance to it.
            if config.get("annealing") or config.get("IRannealing"):
                for label, field in spec["optional"]["annealing"].items():
                    add_field(label, field)
            if config.get("IRannealing"):
                for label, field in spec["optional"]["IRannealing"].items():
                    add_field(label, field)
        else:
            raise ValueError(f"unknown layout entry {item!r} in {process_name}")
    return columns


def _choice_default(spec, key):
    for choice_key, _label, _options, default in spec["meta"].get("choice_config", []):
        if choice_key == key:
            return default
    return ""
