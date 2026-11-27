# File_Uploader: widget-lifecycle constraints

- Display `batch_selection_container` intact: splitting its children across two VBox parents breaks rendering. `load_batch_button` (children[2]) is dropped with `children = children[:2]`.
- On a re-run close only the widgets the previous build created (`_ui = UiRebuild()` in `app.py`, from `hysprint_utils.widget_cleanup`), never every open widget: ipyvuetify keeps shared template singletons alive.
- Observers on `dropdown_all_files` use the `_registered_observer = [None]` pattern so they do not pile up.
- Widget duplication after several re-runs in the VS Code notebook view is a VS Code quirk; it does not happen under Voila.
- Widgets that a Load rebuilds into (`upload_controls`, `split_controls`, `confirm_row`) are created once in `_build_ui`, not in the Load callback, so `UiRebuild` closes them on a re-run.
- Upload flow: `preview_upload` plans the names (`plan_uploads`) and stores `state.pending_plan` / `state.pending_targets`; only `confirm_upload` writes (`write_planned_files`). Keep the write path widget-free in `data_manager.py`.
- Two ways to write: into the NORTH-mounted upload folder (`open(..., "xb")`, never replaces a file, then POST action/process) or one zip PUT per upload through the API (the PUT starts processing). `resolve_targets` picks per upload; `UPLOAD_WRITE` forces one.
- Types and naming depend on `SCHEMA` (`upload_profile`): tfsc_general offers only what the tfsc parser reads (jv, mpp) and uses numbered names; hysprint keeps its types and names.
