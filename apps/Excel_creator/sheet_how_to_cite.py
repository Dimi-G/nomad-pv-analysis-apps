from hysprint_utils import process_specs

# The schema plugin to cite, per lab (process_specs.SHEET_PROFILE).
_CITED = {
    "hysprint": {
        "oasis": "nomad-hzb-se OASIS",
        "title": "NOMAD Hysprint: NOMAD's schema for HZB perovskite research",
        "url": "https://github.com/nomad-hzb/nomad-hysprint",
    },
    "perseus": {
        "oasis": "PERSEUS OASIS",
        "title": "NOMAD TFSC General: NOMAD's schema for HZB thin-film solar cell research "
        "(PERSEUS)",
        "url": "https://github.com/nomad-hzb/nomad-tfsc-general",
    },
}


# Method to add extra sheet for the how to cite info
def add_citation_sheet(workbook):
    cited = _CITED[process_specs.SHEET_PROFILE]
    ws = workbook.create_sheet(title="How to Cite")
    lines = [
        "5. How to Cite",
        "• NOMAD: How to cite NOMAD (link to https://nomad-lab.eu/nomad-lab/cite.html)",
        f"• Code/Voila Notebooks: How to cite code from {cited['oasis']} (link to {cited['url']})",
        "",
        "If you use code or Voila notebooks for scientific analysis from the nomad-hzb repository, please cite as follows (unless the journal that you wish to publish requires a different format):",  # noqa: E501
        "",
        "Citation Fields:",
        f"Title: {cited['title']}",
        "Author(s): NOMAD-HZB contributors",
        "Date of Publication: [Year of use or latest commit]",
        "Publisher: GitHub",
        f"DOI or URL: {cited['url']}",
        "Version or Date Downloaded: [Version, release tag, or date you accessed/downloaded the code]",  # noqa: E501
        "• (Optional) Commit Hash: [Specific commit hash, for reproducibility]",
        "• License: Code: Apache-2.0; Voila Notebooks: CC BY 4.0",
        "",
        "Example Citation:",
        f"{cited['title']}. NOMAD-HZB contributors. 2025. GitHub. {cited['url']}. Accessed: 2025-04-25. Version: main branch, commit [commit-hash]. Code licensed under Apache-2.0; Voila notebooks licensed under CC BY 4.0.",  # noqa: E501
    ]
    for i, line in enumerate(lines, 1):
        ws.cell(row=i, column=1, value=line)
    # Add hyperlinks for NOMAD and GitHub
    ws.cell(row=2, column=1).hyperlink = "https://nomad-lab.eu/nomad-lab/cite.html"
    ws.cell(row=3, column=1).hyperlink = cited["url"]
    ws.column_dimensions["A"].width = 120
