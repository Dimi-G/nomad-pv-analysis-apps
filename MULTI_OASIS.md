# One suite, several Oasis: what the Perseus adaptation found

This file is for whoever develops the suite for HySprint (people or coding agents) and wants
it to run on other HZB Oasis without a fork. It records how the `perseus` branch adapted the
suite to the Perseus Oasis: what differs between the two Oasis, what was built, what was
decided and why, and what should move upstream so the next Oasis is configuration, not code.

- Branch: `perseus` on `Dimi-G/nomad-pv-analysis-apps`, created from `nomad-hzb/main`.
- Commits so far:
  - `8767485` settings
  - `1f44062` Perseus defaults, GUI URL
  - `5621b7a` bootstrap log level
  - `5dab586` File Uploader
  - `d061247` Excel creator
- The branch replaces two Perseus-only tools: the Voila folder of `Perseus_voilas_git`
  (File Uploader, JV analysis, Sample Overview, Upload Checker, ...) and `Perseus_excel` (the
  Excel creator for the tfsc batch parser). Both had to keep every function.

## 1. The two Oasis compared

| | HZB SE (HySprint) | Perseus |
| --- | --- | --- |
| URL | `https://nomad-hzb-se.helmholtz-berlin.de` | `https://nomad-perseus.helmholtz-berlin.de` |
| NOMAD | 1.4.x, FAIRmat template 1.x | 2.0.x, FAIRmat template 2.0 |
| API | `/nomad-oasis/api/v1` | `/backend/api/v1` |
| Old GUI (target of "open in NOMAD" links) | `/nomad-oasis/gui` | `/gui` (new GUI at `/`) |
| NORTH | `/nomad-oasis/north/` | `/backend/north/` (separate nomad-north hub) |
| `NOMAD_CLIENT_*` in tool containers | set | only from hub 2.0.1 on; its `NOMAD_CLIENT_URL` is the internal `http://app:8000/backend/api`, unusable by browsers |
| Schema plugin | nomad-hysprint | nomad-tfsc-general |
| Entry types | `HySprint_*` | `TFSC_General_*` (batch, sample, JV, EQE, simple MPP tracking only) |
| Missing entry types | none | AbsPL, XRD, TRPL, NMR, SEM, ... (those apps find nothing there) |
| lab_id prefix | `HZB_` | `PERS_` |
| Batch layout | batches; sub-batch hidden by name (`X_Y` when `X` exists) | batches and `TFSC_General_SubBatch`; Perseus hid `X_Y` only if all its samples are in `X` (content rule, not ported yet) |
| Measurement files the parser takes | many types (`jv`, `eqe`, `mppt`, `sem`, `xrd`, ...) | regex `^.+\.(IV\|MPP\|JV\|iv\|jv\|mpp)(\..{1,4})?$`: jv and mpp only (eqe missing: a plugin bug) |
| How a file finds its sample | `<sample id>.<anything>.<type>.<ext>` | the part before the first dot is the sample id |
| Measurement file names | `<sid>.<epoch>_<orig>.<type>.<ext>`, skip if the name exists | `<sid>.<n>_<orig>[_<label>].<type>.<ext>`, `n` continues after existing ones |
| Excel processes and columns | `process_specs.PROCESSES` (HySprint catalogue) | the Perseus_excel set: Wet Cleaning, Cleaning/Activation *, Gravure Printing, Lamination, Encapsulation, additives, unit choice, chemical IDs, module columns |
| Excel second sheet | Data Entry Guide (just documentation) | read by the parser as the product table (`Chemical ID` column) |
| Presets in Excel cells | data-validation dropdown (rejects other values) | free text with suggestions in a comment |
| Network from tool containers | direct | only through the HZB proxy (address in the local, untracked config only) |

Both batch parsers call the **same nomad-baseclasses mapping**
(`baseclasses/helper/solar_cell_batch_mapping.py`, `map_*` functions). That mapping, not the
Excel creators, is the real contract for column names. The parsers differ only in which
column groups they dispatch (by substring of the row-1 process name: `'Cleaning' in col`,
`'Evaporation' in col`, ...) and in the product sheet.

## 2. What was built (the mechanisms)

All settings go through one function, and each Oasis difference has exactly one place in
the code.

**Settings** (`shared/hysprint_utils/config.py`, `bootstrap.py`)

- `setting(name, default)` reads `PERSEUS_<NAME>`, then `HYSPRINT_<NAME>`, then the default.
  - `bootstrap.py` also copies `PERSEUS_*` over `HYSPRINT_*`, so code that reads
    `os.environ["HYSPRINT_..."]` directly agrees.
  - Users see the Oasis name; the package stays `hysprint_utils` so upstream merges stay clean.
- `SCHEMA` (`hysprint` | `tfsc_general`) picks a whole entry-type set (`ENTRY_TYPE_SETS`);
  `ENTRY_TYPE_<KEY>` overrides one name.
- `ID_PREFIX` replaced three hard-coded `HZB_`:
  - the Excel Nomad ID formula
  - `nomad_prefill.parse_lab_id`
  - smart_databaser
- `GUI_URL` and `gui_url_for(api_url)` replaced every "swap `/api/v1` for `/gui`" string
  operation (Entry_Auditor, JV-Analysis, MPPT_Analysis, auth_manager, the Excel guide link).
  - `derive_gui_url` knows the template-2.0 layout (`/backend/api/v1` → `/gui`).
- `schema_entry_type("HySprint_SpinCoating")` gives the class of the configured schema
  (`TFSC_General_SpinCoating`), or None when the schema has no such class
  (`TFSC_GENERAL_CLASSES`).
  - Apps keep the HySprint names as logical names and translate where they query NOMAD.
    Global_analyzer does this in one wrapper per query function, and skips types the schema
    lacks.
  - Entry_Auditor builds its catalogue with `audit_catalog(schema)`.
  - `schema_class_label` strips either prefix for display.
- `LAB_NAME` (`HySprint` / `PERSEUS`, from the schema unless set) for titles and texts (Global_analyzer title and AI prompt).
- PeroDatabase_downloader keeps its fixed source list and `add_own_oasis` adds the Oasis the
  app runs on when it is another one.
- `bootstrap.py` ignores a `NOMAD_CLIENT_URL` whose host is a container-network name and logs
  that at info, not warning, because it is the normal case on template-2.0 Oasis.
- The branch defaults are Perseus. `tests/conftest.py` sets the SE values, so the upstream
  tests run unchanged, and the Perseus defaults have their own tests.

**File Uploader** (`apps/File_Uploader/`)

- `upload_profile(schema, types_setting)` gives `(types offered, default type, numbered names)`:
  - tfsc: `jv`, `mpp`, numbered names;
  - hysprint: all types, epoch names.
- Naming lives in widget-free functions with unit tests: `build_numbered_name`, `next_index`,
  `plan_uploads`.
- Two write paths, chosen per upload by `resolve_targets`, which `UPLOAD_WRITE` can force:
  - **Folder:** write into the NORTH-mounted upload folder when it is mounted writable
    (`north.find_mounted_upload`, open with `"xb"` so nothing is overwritten), then
    `POST /uploads/{id}/action/process`.
  - **API:** otherwise one zip per upload through `PUT /uploads/{id}/raw/`.
  - Existing files are listed through `GET /uploads/{id}/rawdir` (`api_calls.list_upload_raw_files`).
- Preview → Confirm/Cancel, processing status with a timeout, failed entries listed
  (`upload_progress`, `entries_not_ok`).
- Multi-batch loading, per-sample JV/MPP counts, the multi-sample JV splitter, and a "sample is
  in N uploads" refusal.

**Excel creator** (`shared/hysprint_utils/process_specs*.py`, `apps/Excel_creator/`)

- `process_specs.PROCESSES` is the HySprint catalogue unchanged. When `SCHEMA` is
  `tfsc_general` it becomes `build_perseus_processes(HYSPRINT_PROCESSES)` from
  `process_specs_perseus.py`.
  - `SHEET_PROFILE` (`hysprint` | `perseus`) and `ATMOSPHERIC_OPTION` are the only switches.
  - smart_databaser and the Excel creator keep importing `PROCESSES` as before.
- The Perseus catalogue has the same shape as the HySprint one, plus:
  - `layout`: the columns in sheet order, with entries for indexed groups, optional blocks,
    spin steps and the annealing block. `perseus_columns(processes, name, config)` turns it
    into columns.
  - `description` / `suggest` per field, written as a header comment.
  - `only_if` and `unit_config` on repeated fields:
    - `only_if`: a chemical ID column appears only when tracking is ticked;
    - `unit_config`: `Solute {n} Concentration {unit}`.
  - `choice_config` in meta (GUI dropdowns), `test_overrides` (carbon paste examples).
- Shared fields copy their archive `path` from the HySprint catalogue, so smart_databaser
  autofill keeps working for them.
- `sheet_products.py` writes the Products sheet as sheet 2 on Perseus.
- Guide and citation sheets, templates file and built-in templates follow `SHEET_PROFILE`.

## 3. Decisions taken, and why

| Decision | Why |
| --- | --- |
| Work on a branch of a fork, defaults switched to Perseus | Perseus users get a working suite with no config file; upstream stays SE |
| `PERSEUS_*` names accepted, `hysprint_utils` kept | users see their Oasis; package renames would conflict with every upstream merge |
| Merge the Perseus File Uploader into `apps/File_Uploader` instead of a second app | one uploader to maintain; HySprint behaviour kept behind `upload_profile` |
| Both write paths (mounted folder and API) | the Oasis proxy returned 403 on browser PUTs; the folder path does not need PUT, and the API path works off NORTH |
| Fold Perseus_excel into the Excel creator via the catalogue | one creator; smart_databaser keeps one catalogue |
| Perseus columns = Perseus_excel's, in its order, **plus** the HySprint columns the tfsc parser reads | users keep their sheets; Datetime/Operator etc. are read by the mapping but Perseus_excel never offered them |
| Presets as free-text comments on Perseus | Perseus users type custom materials; a validation list blocks them |
| Offer only options the mapping reads | Perseus_excel offered options whose columns NOMAD ignores (gas quenching on Slot Die, carbon paste on Sputtering/ALD, Inkjet vacuum/gas) |
| One annealing block (IR adds power/distance) | Perseus_excel wrote the annealing columns twice when both boxes were ticked |
| Products sheet as sheet 2 | the tfsc parser reads sheet index 1 as the product table; the guide sheet there broke any file with a chemical ID |
| No "Add Atmospheric Values" on Perseus | Perseus processes have their own humidity column; a second, empty `rel. humidity [%]` column wins in `map_atmosphere` and hides the value |
| Don't hide apps; adapt them one by one | user decision |

## 4. Lessons (pitfalls found on the way)

- **Verify columns against the mapping, not against the old creator.** Generate a file, run
  `nomad.client.parse` with the plugin (in nomad-distro-dev, with `NOMAD_CONFIG` excluding the
  other lab's batch parser), and record which columns the `map_*` functions read. This is how
  both Perseus_excel's dead options and the parser-read columns it lacked were found.
- **Verify archive paths the same way.** For smart_databaser's autofill, a sheet with a unique
  value in every column was parsed, and each value was looked up in the written entries (path
  and unit factor). It found errors in the **HySprint catalogue** too, worth fixing upstream:
  - `Solute {n} name` points at `solute.{i}.name`; the value is at `solute.{i}.chemical_2.name`.
  - Cleaning `Solvent {n}` points at `cleaning.{i}.name`; it is at `cleaning.{i}.solvent_2.name`.
  - Several `unit_verified: False` fields are stored in other units, so autofill writes
    wrong numbers:
    - viscosity in Pa·s (×1000 to mPa·s);
    - solution and solvent volumes in ml (×1000 to µL);
    - slot-die flow rate in ml/min;
    - annealing time in s (÷60 to min);
    - vacuum quenching and evaporation pressures in mbar (÷1000 to bar);
    - ink reservoir pressure in mbar;
    - GAVD gas flow pressure in bar;
    - air knife gap in µm.
  - Quality factor, step size, nozzle size and tooling factor are stored as text.

  The Perseus catalogue has these corrections (tables near `build_perseus_processes`); the
  HySprint one does not yet.
- **The mapping's quirks shape the sheet:**
  - `get_value` takes the first listed key that exists, even if its cell is empty.
  - Spin coating reads at most four numbered steps, and records only one quenching per step.
  - Cleaning reads `Solvent 1` to `Solvent 9`.
  - A carbon paste layer ignores Morphology and Transmission.
- **Process names are matched by substring** (`'Evaporation' in col`): "Co-Evaporation" is
  caught by the evaporation branch, and the tfsc parser has no Dip Coating, Annealing or Ink
  Recycling.
- **Formulas have no value until Excel saves the file.** openpyxl writes the Nomad ID
  formula without a cached result. A file never opened in Excel parses with an empty Nomad ID
  and fails. The manual says so.
- **Avoid duplicate column names within one process group**: the parser reads a group as a
  pandas row keyed by column name, so a duplicate is ambiguous. The Perseus catalogue has a
  test that no option combination produces one.
- **Both batch parsers match the same `.xlsx`** when hysprint and tfsc-general are installed
  together (sol-ai-image, the dev distro). Choose one with `plugins.entry_points.exclude`.
- **NOMAD 2.0 / template 2.0 changes paths:**
  - API and NORTH sit under `/backend`, and the old GUI is at `/gui`.
  - The hub gives tools `NOMAD_CLIENT_*` only from nomad-north 2.0.1, image
    `ghcr.io/fairmat-nfdi/nomad-north:2.0.1` (no `v` in the tag).
  - Never derive one URL from another by string surgery; use `gui_url_for`.
- **Per-user upload limit:** NOMAD refuses new uploads beyond `services.upload_limit`
  (default 10 unpublished uploads per user). Set it in the Oasis `nomad.yaml` or with
  `NOMAD_SERVICES_UPLOAD_LIMIT`. The apps' own upload counts as one.
- **Tests:** a branch with other defaults needs the upstream settings forced in
  `tests/conftest.py`. Profile-specific code should read `process_specs.SHEET_PROFILE` and
  `process_specs.PROCESSES` as module attributes at call time, so tests can monkeypatch them.
  See `tests/Excel_creator/test_excel_creator_perseus.py`.

## 5. How to make the suite general upstream (recommendations)

The branch works, but its Oasis knowledge is still spread over several switches (`SCHEMA`,
`SHEET_PROFILE`, `upload_profile`, `_GUIDE_TEXT`, `_CITED`, `TEMPLATES_FILES`). The next step
is to merge them into one concept upstream:

1. **An Oasis profile as data.** One module, e.g. `hysprint_utils/profiles.py`, with one entry
   per Oasis, selected by `SCHEMA`/`PROFILE`. It would hold:
   - Oasis connection: URL defaults, GUI path and NORTH path, ID prefix.
   - What the schema plugin offers: the entry-type set, the measurement types its parser
     accepts, and the file naming scheme.
   - Excel creator content: the process catalogue builder, the templates file, the guide and
     citation texts, whether there is a products sheet, and whether presets are dropdowns or
     comments.
   - Dashboard: the lab name and the apps that make no sense there.

   Apps read the profile instead of comparing strings. Then a new Oasis means a new profile
   entry plus an `oasis_local_config.py`, and no branch at all. Keep upstream's default
   profile `hysprint`.
2. **Make the HySprint catalogue layout-driven too.** `sheet_experiment.generate_steps_for_process`
   still hand-codes the HySprint column order per process. Moving it to `layout` lists, as the
   Perseus catalogue does, leaves one generic assembler, `perseus_columns` renamed. Description
   and suggestions per field then work for both labs.
3. **Treat the baseclasses mapping as the contract in CI.**
   - A test that generates every template per profile, parses it with the matching plugin, and
     fails on a column the mapping does not read.
   - Or a static check of column names against the string literals and f-string patterns in
     `solar_cell_batch_mapping.py`.
   - This needs the nomad-distro-dev environment, so it belongs in a `live`/integration job.
4. **Product tracking for HySprint.** The hysprint batch parser could read a product sheet
   the same way. Then the products sheet and the chemical ID options are not Perseus-only.
5. **One file naming scheme per profile, chosen by setting.** The numbered scheme also suits
   HySprint, since it never overwrites and has no epoch prefix.
6. **Sub-batch rule:** content-based in shared `batch_selection`, not by name.
7. **Write paths:** the mounted-folder write (NORTH) plus API fallback is general; consider it
   for every app that writes to NOMAD.
8. **Later:** rename `hysprint_utils` once no fork follows upstream any more. Until then keep
   the name.

## 6. Status and open items (2026-11-30)

### Working on Perseus

- App dashboard (opened from the new GUI file view `/projects/<upload>/files/...ipynb`).
- JV-Analysis lists the `PERS_` batches.
- File Uploader.
- Excel creator: committed and verified with the tfsc parser locally; user test on Perseus
  pending.
- Adapted, tested locally, not yet on Perseus:
  - **Smart Databaser:** every Perseus column has a verified archive path and factor; unit
    dropdowns; the four Perseus cleaning types; Lamination, Encapsulation and generic steps
    recognised by class; the source batch's concentration unit is adopted.
  - **Entry_Auditor:** tfsc-general catalogue.
  - **Global_analyzer:** tfsc classes, Gravure/Screen/Sputtering/Lamination/Encapsulation
    loaders, NORTH link, lab name.
  - **PeroDatabase_downloader:** the Perseus Oasis is in the server list.

### Not adapted yet

- LCC_Calculator; Entry_Auditor tabs vs the Perseus Entry_variations (corrections log,
  duplicate batches, add co-author).
- Sample_Overview and Upload_Checker: Perseus apps with no suite equivalent yet.
- AbsPL, TRPL, XRD, NMR, SEM, ISA_Previewer, Electrochemical, XPS: no tfsc entry types.

### Open

- `LAB_NAME` is used by Global_analyzer only so far; other app titles and the Excel guide still
  have their own wording.
- Content-based sub-batch rule.
- `PROCESS_PASSES=2` of the old Perseus uploader not ported (one processing pass).

### Oasis side

- Browser PUTs (save in JupyterLab, Open with Voila) return 403 in front of the container;
  IT is on it.
- nomad-north PR #21 may fix 404s on launch links.

### nomad-tfsc-general bugs

1. The measurement parser's regex lacks `eqe`.
2. The batch parser reads sheet index 1 as the product table. The suite sidesteps this with
   its Products sheet; the parser should find the sheet by its `Chemical ID` column.
3. Sputtering and ALD get `row` instead of `enriched_row`, so product data is lost
   (`tfsc_general_batch_parser.py` around lines 324 and 345).

## 7. Where to look

| Topic | Files |
| --- | --- |
| Settings, entry types, GUI URL | `shared/hysprint_utils/config.py`, `bootstrap.py`, `DEPLOYMENT.md` |
| NORTH mounts | `shared/hysprint_utils/north.py` |
| NOMAD upload API helpers | `shared/hysprint_utils/api_calls.py` |
| File Uploader logic | `apps/File_Uploader/data_manager.py` (widget-free), `gui_components.py`, `manual.md` |
| Excel catalogues | `shared/hysprint_utils/process_specs.py`, `process_specs_perseus.py` |
| Excel sheets | `apps/Excel_creator/sheet_*.py`, `templates/perseus_process_templates.json` |
| Tests per profile | `tests/conftest.py`, `tests/shared/test_config.py`, `tests/File_Uploader/test_perseus_upload.py`, `tests/Excel_creator/test_excel_creator_perseus.py` |
| The contract | nomad-baseclasses `helper/solar_cell_batch_mapping.py`; nomad-tfsc-general `parsers/tfsc_general_batch_parser.py`, `parsers/__init__.py` |
