"""The Products sheet of a Perseus Excel file (product tracking).

The nomad-tfsc-general parser reads the SECOND sheet of the file as the product table: for
every "... chemical ID" column of the experiment sheet it looks the ID up in the "Chemical ID"
column and adds that product's data (lot, supplier, ...) to the solvent, solute, additive,
layer, adhesive or barrier foil. So this sheet must stay second.
"""

from openpyxl.comments import Comment
from openpyxl.styles import Font

# The columns nomad-baseclasses' create_product_info reads (prefixed with the chemical).
PRODUCT_COLUMNS = [
    "Chemical ID",
    "Lot Number",
    "Product Number",
    "Delivered Product Volume [ml]",
    "Delivered Product Weight [g]",
    "Shipping Date",
    "Opening Date",
    "Supplier",
    "Product Description",
    "Cost [EUR]",
]

# One example product, for the example solvent ID of the experiment sheet ("Od5").
EXAMPLE_PRODUCT = [
    "Od5",
    "LOT-2025-01",
    "P-1000",
    500,
    None,
    "01-01-2025",
    "15-01-2025",
    "Supplier GmbH",
    "DMF, anhydrous, 99.8%",
    120.0,
]

SHEET_TITLE = "Products"


def add_products_sheet(workbook, is_testing=False):
    """Add the Products sheet as the workbook's second sheet. is_testing adds the example
    product row."""
    ws = workbook.create_sheet(title=SHEET_TITLE, index=1)
    for column, header in enumerate(PRODUCT_COLUMNS, start=1):
        cell = ws.cell(row=1, column=column, value=header)
        cell.font = Font(bold=True)
        ws.column_dimensions[cell.column_letter].width = max(len(header) + 2, 14)
    ws["A1"].comment = Comment(
        "One row per product. The 'chemical ID' columns of the Experiment Data sheet refer to "
        "this Chemical ID; NOMAD then adds the product's data to that chemical. Keep this "
        "sheet second in the file: NOMAD reads the second sheet as the product table.",
        "Excel creator",
        width=320,
        height=140,
    )
    if is_testing:
        for column, value in enumerate(EXAMPLE_PRODUCT, start=1):
            ws.cell(row=2, column=column, value=value)
    return ws
