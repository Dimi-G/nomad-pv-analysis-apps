"""Excel_creator with the Perseus catalogue (SCHEMA "tfsc_general").

The suite runs with the HZB SE settings (tests/conftest.py), so these tests switch
hysprint_utils.process_specs to the Perseus catalogue themselves (the `perseus` fixture)."""

import importlib.util
import json
from pathlib import Path

import pytest
from experiment_excel_builder import ExperimentExcelBuilder

from hysprint_utils import process_specs
from hysprint_utils.process_specs_perseus import build_perseus_processes, perseus_columns

APP_DIR = Path(__file__).parents[2] / "apps" / "Excel_creator"

# The processes of the former Perseus_excel tool (voila_perseus_excel_app.py).
PERSEUS_EXCEL_PROCESSES = {
    "Experiment Info",
    "Laser Scribing",
    "Wet Cleaning",
    "Cleaning/Activation O2-Plasma",
    "Cleaning/Activation UV-Ozone",
    "Cleaning/Activation Corona",
    "Spin Coating",
    "Slot Die Coating",
    "Inkjet Printing",
    "Blade Coating",
    "Gravure Printing",
    "Screen Printing",
    "Evaporation",
    "Lamination",
    "Encapsulation",
    "Sputtering",
    "ALD",
    "Generic Process",
}

PERSEUS = build_perseus_processes(process_specs.HYSPRINT_PROCESSES)


@pytest.fixture
def perseus(monkeypatch):
    monkeypatch.setattr(process_specs, "SHEET_PROFILE", "perseus")
    monkeypatch.setattr(process_specs, "PROCESSES", PERSEUS)
    monkeypatch.setattr(process_specs, "ATMOSPHERIC_OPTION", False)
    monkeypatch.setattr(
        process_specs,
        "AVAILABLE_PROCESSES",
        ["Experiment Info"] + sorted(k for k in PERSEUS if k != "Experiment Info"),
    )
    return PERSEUS


def labels(process, config=None):
    return [c["label"] for c in perseus_columns(PERSEUS, process, config or {})]


# --- the catalogue ---------------------------------------------------------------------------


def test_the_perseus_catalogue_has_the_processes_of_perseus_excel():
    assert set(PERSEUS) == PERSEUS_EXCEL_PROCESSES


def test_coating_columns_follow_the_perseus_order_with_datetime_and_operator_first():
    columns = labels("Slot Die Coating", {"solvents": 1, "solutes": 1})
    assert columns[:4] == ["Datetime", "Operator", "Material name", "Layer type"]
    assert columns[4:9] == [
        "Layer thickness [nm]",
        "Morphology",
        "Notes",
        "Tool/GB name",
        "Viscosity [mPa*s]",
    ]
    assert columns.index("Filter Pore Size [um]") < columns.index("Solvent 1 name")
    assert columns[-4:] == [
        "Flow rate [ul/min]",
        "Head gap [mm]",
        "Speed [mm/s]",
        "Chuck heating temperature [°C]",
    ]


def test_chemical_id_columns_only_when_tracking_is_on():
    config = {"solvents": 2, "solutes": 1, "additives": 1}
    assert not any("chemical ID" in c for c in labels("Spin Coating", config))
    tracked = labels(
        "Spin Coating",
        {
            **config,
            "solvent_tracking": True,
            "solute_tracking": True,
            "additive_tracking": True,
            "layer_tracking": True,
        },
    )
    assert [c for c in tracked if "chemical ID" in c] == [
        "Layer chemical ID",
        "Solvent 1 chemical ID",
        "Solvent 2 chemical ID",
        "Solute 1 chemical ID",
        "Additive 1 chemical ID",
    ]
    # The layer ID right after the layer type, as in Perseus_excel.
    assert tracked[tracked.index("Layer type") + 1] == "Layer chemical ID"


@pytest.mark.parametrize("unit", ["[mM]", "[mg/ml]", "[wt%]", "[ul/ml]"])
def test_the_concentration_unit_is_part_of_the_column_name(unit):
    columns = labels(
        "Gravure Printing",
        {"solutes": 1, "additives": 1, "solute_conc_unit": unit, "additive_conc_unit": unit},
    )
    assert f"Solute 1 Concentration {unit}" in columns
    assert f"Additive 1 Concentration {unit}" in columns


def test_default_concentration_units_are_mM_for_solutes_and_mg_per_ml_for_additives():
    columns = labels("Spin Coating", {"solutes": 1, "additives": 1})
    assert "Solute 1 Concentration [mM]" in columns
    assert "Additive 1 Concentration [mg/ml]" in columns


def test_one_spin_step_has_unnumbered_rotation_columns_several_are_numbered():
    one = labels("Spin Coating", {"spinsteps": 1})
    assert ["Rotation speed [rpm]", "Rotation time [s]", "Acceleration [rpm/s]"] == [
        c for c in one if c.startswith(("Rotation", "Acceleration"))
    ]
    two = labels("Spin Coating", {"spinsteps": 2})
    assert "Rotation speed 2 [rpm]" in two and "Rotation speed [rpm]" not in two
    assert one.index("Spin Delay [s]") < one.index("Rotation speed [rpm]")


def test_annealing_and_ir_annealing_give_one_annealing_block():
    """Perseus_excel wrote the annealing columns twice when both were ticked."""
    both = labels("Gravure Printing", {"annealing": True, "IRannealing": True})
    assert both.count("Annealing time [min]") == 1
    i = both.index("Annealing time [min]")
    assert both[i : i + 5] == [
        "Annealing time [min]",
        "Annealing temperature [°C]",
        "Annealing atmosphere",
        "IR annealing power [W]",
        "IR annealing distance [mm]",
    ]
    assert "IR annealing power [W]" not in labels("Gravure Printing", {"annealing": True})
    assert "Annealing time [min]" in labels("Gravure Printing", {"IRannealing": True})
    assert "Annealing time [min]" not in labels("Gravure Printing", {})


def test_each_coating_offers_only_the_quenching_its_mapping_reads():
    offered = {
        name: {
            key
            for key, _label in PERSEUS[name]["meta"]["boolean_config"]
            if key in ("antisolvent", "gasquenching", "vacuumquenching", "airknifegasquenching")
            or key == "gavd"
        }
        for name in (
            "Spin Coating",
            "Slot Die Coating",
            "Inkjet Printing",
            "Blade Coating",
            "Gravure Printing",
            "Screen Printing",
        )
    }
    assert offered == {
        "Spin Coating": {"antisolvent", "gasquenching", "vacuumquenching"},
        "Slot Die Coating": {"airknifegasquenching"},
        "Inkjet Printing": {"gavd"},
        "Blade Coating": {"gasquenching", "vacuumquenching", "airknifegasquenching"},
        "Gravure Printing": {"antisolvent", "airknifegasquenching"},
        "Screen Printing": {"gasquenching", "airknifegasquenching"},
    }


def test_air_knife_has_the_six_perseus_columns():
    columns = labels("Slot Die Coating", {"airknifegasquenching": True})
    assert columns[-6:] == [
        "Air knife angle [°]",
        "Air knife gap [cm]",
        "Bead volume [mm/s]",
        "Drying speed [cm/min]",
        "Drying gas temperature [°C]",
        "Heat transfer coefficient [W m^-2 K^-1]",
    ]


def test_carbon_paste_adds_the_drying_time_and_its_example_values():
    columns = perseus_columns(PERSEUS, "Evaporation", {"carbon_paste": True})
    by_label = {c["label"]: c["test"] for c in columns}
    assert by_label["Drying Time [s]"] == 90
    assert by_label["Material name"] == "C"
    assert by_label["Layer type"] == "Carbon Paste Layer"
    assert "Drying Time [s]" not in labels("Evaporation")


def test_experiment_info_has_the_perseus_module_columns_and_the_nomad_id_in_column_f():
    columns = labels("Experiment Info")
    assert columns[5] == "Nomad ID"
    for column in (
        "Architecture",
        "Module Active Area [cm^2]",
        "Module Dead Area [cm^2]",
        "Module Geometrical Fill Factor",
        "Is module",
        "Pixel connection",
        "Module dimension after encapsulation",
        "TCO thickness [nm]",
        "Sample area [cm^2]",
    ):
        assert column in columns


def test_no_process_has_a_column_twice_with_every_option_on():
    for name, spec in PERSEUS.items():
        meta = spec["meta"]
        config = {key: True for key, _label in meta.get("boolean_config", [])}
        config.update({key: 2 for key, *_ in meta.get("numeric_config", [])})
        columns = labels(name, config)
        assert len(columns) == len(set(columns)), name


def test_archive_paths_come_from_the_hysprint_catalogue_or_the_verified_tables():
    assert PERSEUS["Spin Coating"]["fields"]["Material name"]["path"] == [
        "layer",
        0,
        "layer_material_name",
    ]
    assert PERSEUS["Gravure Printing"]["fields"]["Coating Speed [m/min]"]["path"] == [
        "properties",
        "gp_coating_speed",
    ]
    # Corrected where the HySprint catalogue is wrong (found by the parse round trip).
    solutes = {e["excel_key"]: e for e in PERSEUS["Spin Coating"]["indexed"]["solutes"]}
    assert solutes["Solute {n} name"]["path"][-2:] == ["chemical_2", "name"]
    wet = {e["excel_key"]: e for e in PERSEUS["Wet Cleaning"]["indexed"]["solvents"]}
    assert wet["Solvent {n}"]["path"] == ["cleaning", "{i}", "solvent_2", "name"]
    # Unit conversions the archive needs.
    assert PERSEUS["Spin Coating"]["fields"]["Viscosity [mPa*s]"]["multiply"] == 1e3
    # Columns named by their unit have one path per unit.
    concentration = solutes["Solute {n} Concentration {unit}"]
    assert "path" not in concentration
    assert set(concentration["unit_paths"]) == {"[mM]", "[mg/ml]", "[wt%]", "[ul/ml]"}


def test_every_perseus_path_is_marked_verified():
    for name, spec in PERSEUS.items():
        for block in [spec.get("fields", {}), *spec.get("optional", {}).values()]:
            for label, field in block.items():
                if "path" in field or "paths" in field:
                    assert field.get("unit_verified") is True, (name, label)


def test_the_path_tables_name_only_columns_the_catalogue_has():
    """A typo in a table label would silently leave the column without a path."""
    from hysprint_utils import process_specs_perseus as psp

    for name, spec in PERSEUS.items():
        plain, indexed = psp._path_tables(name, spec)
        labels = set(spec.get("fields", {}))
        for block in spec.get("optional", {}).values():
            labels |= set(block)
        keys = {e["excel_key"] for entries in spec.get("indexed", {}).values() for e in entries}
        process_specific = psp._PROCESS_PATHS.get(name, {})
        assert set(process_specific) <= labels, (name, set(process_specific) - labels)
        assert set(psp._INDEXED_PATHS.get(name, {})) <= keys, name


def test_unit_columns_get_their_paths_and_factors():
    paths = process_specs.build_field_paths(PERSEUS)["Spin Coating"]
    factors = process_specs.build_field_value_multipliers(PERSEUS)["Spin Coating"]
    assert paths["Solute 2 Concentration [mM]"][0] == [
        ["solution", 0, "solution_details", "solute", 1, "concentration_mol"]
    ]
    assert factors["Solute 2 Concentration [mM]"] == 1e6
    assert factors["Additive 1 Concentration [wt%]"] == 0.1
    assert "Additive 1 Concentration [mg/ml]" not in factors
    assert process_specs.build_unit_config_keys(PERSEUS)["Spin Coating"] == {
        "solute_conc_unit": "Solute {n} Concentration {unit}",
        "additive_conc_unit": "Additive {n} Concentration {unit}",
    }


def test_smart_databaser_lookups_build_from_the_perseus_catalogue():
    paths = process_specs.build_field_paths(PERSEUS)
    assert "Solvent 3 name" in paths["Spin Coating"]
    assert process_specs.build_indexed_config_keys(PERSEUS)["Spin Coating"]["solvents"]
    process_specs.build_field_value_multipliers(PERSEUS)
    process_specs.build_boolean_config_probes(PERSEUS)


# --- the workbook ----------------------------------------------------------------------------


def _build(sequence, is_testing=True):
    builder = ExperimentExcelBuilder(sequence, is_testing=is_testing)
    builder.build_excel()
    return builder.workbook


def test_the_products_sheet_is_second(perseus):
    workbook = _build([{"process": "Experiment Info"}])
    assert workbook.sheetnames == ["Experiment Data", "Products", "Data Entry Guide", "How to Cite"]
    header = [c.value for c in workbook["Products"][1]]
    assert header[0] == "Chemical ID"
    assert "Lot Number" in header and "Supplier" in header


def test_the_products_example_row_only_with_example_values(perseus):
    assert _build([{"process": "Experiment Info"}])["Products"]["A2"].value == "Od5"
    assert (
        _build([{"process": "Experiment Info"}], is_testing=False)["Products"]["A2"].value is None
    )


def test_the_sheet_has_the_perseus_columns_and_examples(perseus):
    sequence = [
        {"process": "Experiment Info"},
        {"process": "Wet Cleaning", "config": {"solvents": 1}},
    ]
    ws = _build(sequence)["Experiment Data"]
    headers = [c.value for c in ws[2]]
    assert headers[: len(labels("Experiment Info"))] == labels("Experiment Info")
    assert ws.cell(row=1, column=len(labels("Experiment Info")) + 1).value == "1: Wet Cleaning"
    assert "Solvent 1" in headers
    assert ws["A3"].value == "21-05-2025"
    assert str(ws["F3"].value).startswith('=IF(B3="","",CONCATENATE(')


def test_presets_are_comments_not_dropdowns(perseus):
    ws = _build([{"process": "Experiment Info"}, {"process": "Spin Coating"}])["Experiment Data"]
    headers = {c.value: c for c in ws[2]}
    comment = headers["Material name"].comment.text
    assert "Chemical formula or material name" in comment
    assert "Suggested: PTAA" in comment
    assert "Any other value can be typed." in comment
    assert headers["Substrate material"].comment is not None
    assert not ws.data_validations.dataValidation
    assert headers["Layer thickness [nm]"].comment is None


def test_the_atmospheric_option_adds_nothing_on_perseus(perseus):
    plain = _build([{"process": "Spin Coating"}])["Experiment Data"]
    flagged = _build([{"process": "Spin Coating", "config": {"add_atmospheric": True}}])[
        "Experiment Data"
    ]
    assert [c.value for c in plain[2]] == [c.value for c in flagged[2]]


def test_an_unknown_process_gets_the_placeholder_column(perseus):
    ws = _build([{"process": "Dip Coating"}])["Experiment Data"]
    assert ws["A2"].value == "Undefined Process"


def test_the_guide_and_citation_are_the_perseus_ones(perseus):
    workbook = _build([{"process": "Experiment Info"}])
    guide = [c.value for c in workbook["Data Entry Guide"]["A"] if c.value]
    assert guide[0].startswith("PERSEUS")
    assert "Step 1: Wet Cleaning" in guide
    assert "Step 6: Atmospheric" not in guide
    assert any("Products" in line for line in guide)
    cite = workbook["How to Cite"]
    assert cite["A3"].hyperlink.target == "https://github.com/nomad-hzb/nomad-tfsc-general"


# --- the app -----------------------------------------------------------------------------------


def _app(monkeypatch):
    path = APP_DIR / "voila_experiment_app.py"
    spec = importlib.util.spec_from_file_location("voila_experiment_app_perseus", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _status_text(app):
    return "".join(o.get("text", "") for o in app.status_output.outputs)


def test_the_app_loads_the_perseus_templates_without_dropping_settings(perseus, monkeypatch):
    module = _app(monkeypatch)
    assert module.DEFAULT_TEMPLATES_FILE.name == "perseus_process_templates.json"
    app = module.MinimalistExperimentBuilder()
    names = {t["name"] for t in app.templates.values()}
    assert {"Empty Template", "Test All Processes"} <= names
    assert any(name.startswith("Printed Module") for name in names)
    for template in app.templates.values():
        app.template_dropdown.value = template["name"]
        app._on_apply_template(None)
        assert "Ignored settings" not in _status_text(app), template["name"]


def test_every_perseus_template_builds(perseus):
    path = APP_DIR / "templates" / "perseus_process_templates.json"
    for key, template in json.loads(path.read_text(encoding="utf-8"))["templates"].items():
        workbook = _build(template["process_sequence"])
        headers = [c.value for c in workbook["Experiment Data"][2]]
        assert "Undefined Process" not in headers, key


def test_the_test_all_template_covers_every_perseus_process(perseus):
    path = APP_DIR / "templates" / "perseus_process_templates.json"
    template = json.loads(path.read_text(encoding="utf-8"))["templates"]["test_all_processes"]
    assert {step["process"] for step in template["process_sequence"]} == set(PERSEUS)


def test_the_app_offers_unit_choices_and_no_atmospheric_checkbox(perseus, monkeypatch):
    module = _app(monkeypatch)
    app = module.MinimalistExperimentBuilder()
    step = {"process": "Spin Coating", "config": {"solutes": 1}}
    numeric, checkboxes = app._create_inline_config_controls(1, "Spin Coating", step["config"])
    units = [w for w in numeric if getattr(w, "description", "") == "Solute unit:"]
    assert units and units[0].options == ("[mM]", "[mg/ml]", "[wt%]", "[ul/ml]")
    descriptions = [w.description for w in checkboxes]
    assert "Add Atmospheric Values" not in descriptions
    assert {"Solvent IDs", "Layer ID", "Annealing", "IR Annealing"} <= set(descriptions)


def test_a_unit_choice_changes_the_column_name(perseus, monkeypatch):
    module = _app(monkeypatch)
    app = module.MinimalistExperimentBuilder()
    app.current_sequence = [{"process": "Experiment Info"}, {"process": "Spin Coating"}]
    app._update_process_type(1, "Spin Coating")
    assert app.current_sequence[1]["config"]["solute_conc_unit"] == "[mM]"
    app._update_config(1, "solute_conc_unit", "[wt%]")
    ws = _build(app.current_sequence)["Experiment Data"]
    assert "Solute 1 Concentration [wt%]" in [c.value for c in ws[2]]
