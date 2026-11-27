import re

from hysprint_utils import process_specs
from hysprint_utils.config import GUI_URL
from hysprint_utils.process_specs import ATMOSPHERIC_FIELDS
from hysprint_utils.process_specs_perseus import perseus_columns

_UNIT_IN_LABEL = re.compile(r"\[([^\]]+)\]\s*$")


def _guide_row(label, test):
    """[Field Name, Description, Data Format, Units, Example] for one catalogue column."""
    unit = _UNIT_IN_LABEL.search(label)
    name = _UNIT_IN_LABEL.sub("", label).strip()
    if label == "Datetime":
        data_format, unit_text = "DD.MM.YYYY HH:MM:SS", "DD.MM.YYYY HH:MM:SS"
    else:
        unit_text = unit.group(1) if unit else ""
        if isinstance(test, bool):
            data_format = "Boolean"
        elif isinstance(test, (int, float)):
            data_format = "Number"
        else:
            data_format = "Text"
    return [label, name, data_format, unit_text, "" if test is None else str(test)]


def _test_value(spec_entry, n=1):
    test = spec_entry.get("test")
    return test(n) if callable(test) else test


def _guide_rows(process_name, atmospheric=False):
    """Guide table rows for one process type (or the atmospheric block), in catalogue order.

    Indexed groups (solvents, solutes, spin steps, ...) contribute their first item only."""
    if atmospheric:
        return [_guide_row(label, _test_value(spec)) for label, spec in ATMOSPHERIC_FIELDS.items()]
    if process_specs.SHEET_PROFILE == "perseus":
        return _perseus_guide_rows(process_name)
    spec = process_specs.PROCESSES[process_name]
    rows = [
        _guide_row(label, _test_value(field)) for label, field in spec.get("fields", {}).items()
    ]
    for group in spec.get("indexed", {}).values():
        for entry in group:
            rows.append(_guide_row(entry["excel_key"].format(n=1), _test_value(entry)))
    return rows


def _perseus_guide_rows(process_name):
    """Every column the process can have (all options on, one of each repeated group), with
    the column's description where it has one."""
    spec = process_specs.PROCESSES[process_name]
    meta = spec["meta"]
    config = {key: True for key, _label in meta.get("boolean_config", [])}
    config.update({key: 1 for key, *_ in meta.get("numeric_config", [])})
    rows = []
    for column in perseus_columns(process_specs.PROCESSES, process_name, config):
        row = _guide_row(column["label"], column["test"])
        if column["description"]:
            row[1] = f"{row[1]}: {column['description']}"
        rows.append(row)
    return rows


# What the guide says per lab: its title and introduction, the processes it documents, and how
# measurement files are named.
_GUIDE_TEXT = {
    "hysprint": {
        "title": "Perovskite Solar Cell Fabrication Sequence (version Jan 2026)",
        "subject": "perovskite solar cells",
        "coverage": "Most Hysprint and IRIS lab processes are included.",
        "example": [
            "• Cleaning: 4 steps, UV-Ozone (ITO substrates)",
            "• Spin Coating: 1 solvent, 1 solute, 1 step (SAM)",
            "• Spin Coating: 2 solvents, 5 solutes, 2 steps, with antisolvent (Perovskite)",
            "• Evaporation: C60, BCP, Copper",
        ],
        "tables": (
            ("Step 1: Cleaning (UV-Ozone)", "Cleaning UV-Ozone"),
            ("Step 2: Spin Coating", "Spin Coating"),
            ("Step 3: Evaporation", "Evaporation"),
            ("Step 4: ALD (Atomic Layer Deposition)", "ALD"),
            ("Step 5: Sputtering", "Sputtering"),
        ),
        "atmospheric_table": True,
        "file_example": "  Example: DG_MMB_24_0_C-19.jv.txt",
        "file_format": "Nomad_id.comment.measurement_type.file_format",
        "howto_url": (
            "https://scribehow.com/viewer/How_to_Work_on_the_HZB_Nomad_Oasis__bRbhHOaCR2S3dBIeQLYw8A"
        ),
    },
    "perseus": {
        "title": "PERSEUS Thin-Film Solar Cell Fabrication Sequence (version Nov 2026)",
        "subject": "thin-film solar cells and modules",
        "coverage": "The PERSEUS processes are included.",
        "example": [
            "• Laser Scribing: P1",
            "• Wet Cleaning: 2 solvents, then Cleaning/Activation O2-Plasma",
            "• Slot Die Coating: 3 solvents, 1 solute, with chemical IDs (HTL)",
            "• Gravure Printing: 2 solvents, 2 solutes, 1 additive, annealing (Perovskite)",
            "• Evaporation: C60; Screen Printing: carbon electrode",
            "• Lamination, Encapsulation",
        ],
        "tables": (
            ("Step 1: Wet Cleaning", "Wet Cleaning"),
            ("Step 2: Slot Die Coating (all options on)", "Slot Die Coating"),
            ("Step 3: Gravure Printing (all options on)", "Gravure Printing"),
            ("Step 4: Evaporation (all options on)", "Evaporation"),
            ("Step 5: Encapsulation", "Encapsulation"),
        ),
        "atmospheric_table": False,
        "file_example": "  Example: PERS_Project_1_1_C-1.1_run_1.jv.txt",
        "file_format": "Nomad_id.number_original name.measurement_type.file_format",
        "howto_url": None,
    },
}


# Method for adding a sheet with information on how to fill up the columns
def add_guide_sheet(workbook):
    guide_ws = workbook.create_sheet(title="Data Entry Guide")
    text = _GUIDE_TEXT[process_specs.SHEET_PROFILE]
    row = 1

    # 1. Introduction (multi-line text)
    intro_lines = [
        text["title"],
        "Data Entry Guide",
        "",
        "1. Introduction",
        "This guide provides instructions for filling out the spreadsheet that tracks the "
        f"fabrication sequence of {text['subject']}, supporting automated data upload to NOMAD.",
        "• Note: This guide is a reference. For specific questions or custom spreadsheet requests, please contact a Data Steward.",  # noqa: E501
        "• Customization: Each scientist may follow different fabrication steps. Data Stewards can provide a tailored spreadsheet for your workflow.",  # noqa: E501
        f"• Coverage: {text['coverage']} If you need to track additional information, contact "
        "a Data Steward.",
        "• Important: Do not add columns to the spreadsheet, as they will not be parsed.",
        "",
        "Example Fabrication Sequence:",
        *text["example"],
        "",
        "2. Detailed Field Descriptions",
        "Upload Name: Choose a descriptive upload name (e.g., project name + batch).",
        "",
    ]
    for line in intro_lines:
        guide_ws.cell(row=row, column=1, value=line)
        row += 1

    # Helper to write a table
    def write_table(ws, start_row, title, table_data):
        ws.cell(row=start_row, column=1, value=title)
        start_row += 1
        headers = ["Field Name", "Description", "Data Format", "Units", "Example"]
        for col, header in enumerate(headers, 1):
            ws.cell(row=start_row, column=col, value=header)
        for r, entry in enumerate(table_data, start_row + 1):
            for c, val in enumerate(entry, 1):
                ws.cell(row=r, column=c, value=val)
        return start_row + len(table_data) + 2  # leave a blank row after table

    # Every table below is generated from hysprint_utils.process_specs, the same catalogue
    # that builds the sheet's real columns, so the guide cannot drift from them. Examples are
    # the catalogue's test values; the first solvent/solute/step stands for the repeated ones.
    row = write_table(guide_ws, row, "Experiment Info", _guide_rows("Experiment Info"))
    for title, process_name in text["tables"]:
        row = write_table(guide_ws, row, title, _guide_rows(process_name))
    if text["atmospheric_table"]:
        row = write_table(guide_ws, row, "Step 6: Atmospheric", _guide_rows(None, atmospheric=True))
    if process_specs.SHEET_PROFILE == "perseus":
        for line in (
            "Products sheet (product tracking)",
            "• The second sheet, Products, lists the products used: one row per product, with "
            "its Chemical ID, lot, supplier and so on.",
            "• Tick Solvent/Solute/Additive IDs or Layer ID for a process to get its "
            "'chemical ID' columns; enter there the Chemical ID of the Products row.",
            "• NOMAD reads the second sheet as the product table: keep Products second.",
            "",
        ):
            guide_ws.cell(row=row, column=1, value=line)
            row += 1

    # 3. Data Entry Best Practices
    best_practices = [
        "",
        "3. Data Entry Best Practices",
        "• Decimal Points: Use a dot or comma as appropriate for your Excel/language settings.",
        "• Consistency: Use consistent names for materials, processes, and equipment.",
        "• Completeness: Record as many parameters as possible for each step.",
        "",
        "4. File Naming Conventions",
        f"• Standard Format: Each measurement file should be saved as {text['file_format']}",
        text["file_example"],
    ]
    for line in best_practices:
        guide_ws.cell(row=row, column=1, value=line)
        row += 1

    # Add hyperlinks for Voila Dashboard and How-to-guide
    voila_row = row  # current row for Voila Dashboard
    guide_row = row + 1  # next row for How-to-guide

    guide_ws.cell(row=voila_row, column=1, value="• File Uploader Voila Dashboard")
    guide_ws.cell(row=voila_row, column=1).hyperlink = f"{GUI_URL}/search/voila"
    guide_ws.cell(row=voila_row, column=1).style = "Hyperlink"

    uploader_text = (
        "The Voila notebook automatically formats measurement files, so manual renaming is not "
        "required. We recommend using this method from now on."
    )
    if text["howto_url"]:
        guide_ws.cell(
            row=guide_row, column=1, value=f"{uploader_text} For how-to-guide, click here"
        )
        guide_ws.cell(row=guide_row, column=1).hyperlink = text["howto_url"]
        guide_ws.cell(row=guide_row, column=1).style = "Hyperlink"
    else:
        guide_ws.cell(row=guide_row, column=1, value=uploader_text)

    # Set column widths for readability
    for col in "ABCDE":
        guide_ws.column_dimensions[col].width = 28
