"""
All ipywidgets code for File_Uploader: widget factories, callbacks,
upload orchestration, and the user guide.
"""

import html
import json
import logging
import threading
from collections import defaultdict

import ipywidgets as widgets
from data_manager import (
    DEFAULT_TYPE,
    NUMBERED_NAMES,
    TOKEN,
    UPLOAD_TYPES,
    URL_API,
    ZIP_MIME_TYPE,
    categorize_files,
    count_label,
    default_type,
    extract_filenames_from_vuetify,
    match_files_to_samples,
    natural_sort_key,
    nomad_file_name,
    original_name_for,
    plan_uploads,
    read_file_from_widget,
    resolve_targets,
    split_files,
    split_json_by_sample,
    state,
    unavailable_files,
    wait_for_processing,
    write_planned_files,
)
from IPython.display import display

from hysprint_utils.api_calls import (
    entries_not_ok,
    get_upload_ids_by_sample,
    list_upload_raw_files,
    put_raw_file,
    request_processing,
    upload_progress,
)
from hysprint_utils.north import find_mounted_upload

try:
    from ipyvuetify.extra import FileInput as _FileInput
except ImportError:
    _FileInput = None

logger = logging.getLogger(__name__)

# Cap on simultaneous chunked file reads in flight. Firing every file's read
# at once (the old behaviour) could overwhelm the comm channel on large
# batches and make the whole upload look frozen with no visible cause.
MAX_CONCURRENT_READS = 6
# A read that hasn't settled within this many seconds is treated as stuck so
# it surfaces as a visible error instead of hanging the queue forever.
READ_TIMEOUT_S = 30


# ---------------------------------------------------------------------------
# File input widget
# ---------------------------------------------------------------------------
def create_file_input():
    if _FileInput is None:
        raise ImportError("ipyvuetify is required for FileInput")
    return _FileInput(
        multiple=True,
        label="Click to add files",
        v_model=[],
        v_slots=[{"name": "selection", "children": ""}],
    )


def get_file_input_css_style():
    return """
<style>
    .v-chip { display: none !important; }
    .v-file-input__text { display: none !important; }
</style>
"""


# ---------------------------------------------------------------------------
# Widget factories
# ---------------------------------------------------------------------------
def create_load_button():
    return widgets.Button(description="Load Data")


def create_upload_button():
    return widgets.Button(
        description="Preview upload",
        icon="eye",
        layout=widgets.Layout(width="300px", height="50px"),
    )


def create_confirm_button():
    return widgets.Button(
        description="Confirm: write files and process (not reversible)",
        button_style="danger",
        layout=widgets.Layout(width="500px", height="50px"),
    )


def create_cancel_button():
    return widgets.Button(description="Cancel", layout=widgets.Layout(width="120px", height="50px"))


def create_label_field():
    return widgets.Text(
        value="",
        placeholder="optional, e.g. t500h or 20261103_143000",
        description="Label:",
        layout=widgets.Layout(width="500px"),
    )


def label_help_text():
    """What the label does and how files are named, under the label field."""
    if NUMBERED_NAMES:
        naming = (
            "Files are named <code>sampleid.N_originalname_label.type.ext</code>, where N "
            "continues after the sample's existing measurements, so nothing is overwritten. "
            "For outdoor JV files a date written as YYYYMMDD_HHMMSS is read as the measurement "
            "time, unless the original file name already contains one."
        )
    else:
        naming = (
            "Files are named <code>sampleid.originalname.type.ext</code>. A file whose name is "
            "already in the upload is not uploaded again."
        )
    label = "Added to every file name in this upload. " if NUMBERED_NAMES else ""
    return f"<small>{label}{naming}</small>"


def create_split_checkbox():
    return widgets.Checkbox(
        value=False, description="Selected JV files contain multiple samples", indent=False
    )


def create_split_button():
    return widgets.Button(
        description="Split selected JV files",
        button_style="warning",
        tooltip=(
            "Splits each selected JV text file into one file per sample (sample name in "
            "metadata column 15, keys like 12_1). The parts replace it in the file list."
        ),
        layout=widgets.Layout(width="220px"),
    )


def create_output_widgets():
    return widgets.Output(), widgets.Output()


def create_upload_button_container():
    return widgets.Output()


def create_file_count_display():
    return widgets.HTML(value="<i>No files selected</i>")


def create_file_status_display():
    """Live status line for in-progress/failed chunked file reads."""
    return widgets.HTML(value="")


def create_file_selector():
    return widgets.SelectMultiple(
        options=[],
        description="Files:",
        disabled=False,
        layout=widgets.Layout(width="450px", height="500px"),
    )


def create_measurement_type_dropdown():
    return widgets.Dropdown(
        options=[""] + UPLOAD_TYPES,
        value="",
        description="Override all types:",
        layout=widgets.Layout(width="400px", height="50px"),
        style={"description_width": "initial"},
    )


def create_auto_match_button():
    return widgets.Button(
        description="Auto-match files to samples by number",
        style=widgets.ButtonStyle(button_color="#5DADE2", text_color="black"),
        tooltip=(
            "Matches unassigned files to sample IDs by number (e.g. S8.txt, "
            "S8_1.txt -> a sample ID ending in 8). File naming varies a lot, so "
            "this won't catch every case -- ambiguous or numberless files are "
            "left for manual assignment, and Reset undoes it if it guesses wrong."
        ),
        layout=widgets.Layout(width="320px", height="36px"),
    )


def create_reset_assignments_button():
    return widgets.Button(
        description="Reset all assignments",
        style=widgets.ButtonStyle(button_color="#D6EAF8", text_color="black"),
        tooltip=(
            "Unassigns every file from every sample (including manual "
            "assignments) and returns them to the file list. Does not affect "
            "anything already uploaded to NOMAD."
        ),
        layout=widgets.Layout(width="320px", height="36px"),
    )


# A sample button whose panel is open is a darker gray than one that was never opened.
OPEN_SAMPLE_BUTTON_COLOR = "#b4b4b4"


def sample_button_text(sample_id, description):
    return f"{sample_id} [{description}]"


def create_sample_button(sample_id, description):
    return widgets.Button(
        description=sample_button_text(sample_id, description),
        tooltip=sample_button_text(sample_id, description),
        layout=widgets.Layout(width="520px", height="40px"),
    )


def create_sample_output_area():
    return widgets.Output(layout=widgets.Layout(height="auto", min_height="0px"))


def create_add_files_button():
    return widgets.Button(
        description="Add Files",
        layout=widgets.Layout(width="80px", padding="0px", margin="2px", overflow="hidden"),
    )


def create_remove_button():
    return widgets.Button(
        description="Remove",
        layout=widgets.Layout(width="80px", padding="0px", margin="2px", overflow="hidden"),
    )


def create_file_type_dropdown_for_file(measurement_types, file_type=DEFAULT_TYPE):
    return widgets.Dropdown(
        options=measurement_types,
        value=file_type if file_type in measurement_types else DEFAULT_TYPE,
        description="",
        layout=widgets.Layout(width="90px", height="26px"),
    )


def create_sample_file_selector(files_list):
    return widgets.SelectMultiple(
        options=files_list,
        description="",
        disabled=False,
        layout=widgets.Layout(width="230px", height="100px"),
    )


# ---------------------------------------------------------------------------
# Bounded, visible chunked-read orchestration
# ---------------------------------------------------------------------------
def _run_read_queue(jobs, max_concurrent=MAX_CONCURRENT_READS):
    """Run chunked-read jobs with bounded concurrency.

    Each job is a callable taking `on_done`; it must call `on_done()` exactly
    once when its read settles (success, error, or timeout). Previously every
    file in a batch started reading at once, which could overwhelm the comm
    channel on large selections and make the upload look frozen with no
    visible cause.
    """
    pending = list(jobs)
    in_flight = [0]

    def start_next():
        while pending and in_flight[0] < max_concurrent:
            job = pending.pop(0)
            in_flight[0] += 1
            job(on_job_done)

    def on_job_done():
        in_flight[0] -= 1
        start_next()

    start_next()


def _render_file_status_html(status_dict):
    """Stay blank in the normal case; only surface files that failed or hung.

    Kept deliberately silent while reads are in progress or succeeding --
    it exists purely so a stuck/failed chunked read (the original cause of
    uploads silently freezing) is still visible instead of invisible.
    """
    problems = {f: s for f, s in status_dict.items() if s not in ("reading", "done")}
    if not problems:
        return ""
    items = "".join(f"<li>{fname}: {status}</li>" for fname, status in problems.items())
    return (
        "<div style='color:#d9534f;'><b>File read problems (re-select them to retry):</b>"
        f"<ul style='max-height:120px;overflow-y:auto;'>{items}</ul></div>"
    )


def _set_file_status(fname, status_text, status_display):
    state.file_read_status[fname] = status_text
    if status_display is None:
        return
    try:
        status_display.value = _render_file_status_html(state.file_read_status)
    except Exception:
        logger.exception("Failed to update file status display for %s", fname)


def _make_regular_read_job(fname, file_index, file_input, status_display):
    def job(on_done):
        settled = {"flag": False}

        def finish(status_text):
            if settled["flag"]:
                return
            settled["flag"] = True
            timer.cancel()
            _set_file_status(fname, status_text, status_display)
            on_done()

        def on_complete(content_bytes):
            state.uploaded_files_data[fname]["file_content"] = content_bytes
            logger.info("Loaded regular file: %s (%d bytes)", fname, len(content_bytes))
            finish("done")

        def on_error(msg):
            logger.error("Reading %s: %s", fname, msg)
            finish(f"error: {msg}")

        def on_timeout():
            logger.error("Timed out reading %s after %ds", fname, READ_TIMEOUT_S)
            finish("timed out")

        timer = threading.Timer(READ_TIMEOUT_S, on_timeout)
        timer.daemon = True
        timer.start()
        _set_file_status(fname, "reading", status_display)
        read_file_from_widget(file_input, file_index, on_complete, on_error)

    return job


def _make_json_read_job(fname, file_index, file_input, file_selector, status_display):
    json_base = fname.rsplit(".", 1)[0]

    def job(on_done):
        settled = {"flag": False}

        def finish(status_text):
            if settled["flag"]:
                return
            settled["flag"] = True
            timer.cancel()
            _set_file_status(fname, status_text, status_display)
            on_done()

        def on_complete(content_bytes):
            try:
                json_data = json.loads(content_bytes.decode("utf-8"))
                samples = split_json_by_sample(json_data)
                logger.info("%s: %d samples found: %s", fname, len(samples), list(samples.keys()))
                keys = []
                renamed = []
                for sample_id, sample_data in samples.items():
                    output_filename = f"{sample_id}.{sample_id}-{json_base}.jv.json"
                    key = sample_id
                    earlier = state.uploaded_files_data.get(key)
                    if earlier is not None and earlier.get("source_file") != fname:
                        # the same sample in a second JSON (another scan round): keep both
                        key = f"{sample_id}-{json_base}"
                        renamed.append(sample_id)
                    state.uploaded_files_data[key] = {
                        "name": output_filename,
                        "is_json": True,
                        "file_content": sample_data["json_content"],
                        "source_file": fname,
                    }
                    keys.append(key)
                current = list(file_selector.options)
                if fname in current:
                    current.remove(fname)
                current.extend(k for k in keys if k not in current)
                file_selector.options = sorted(current, key=natural_sort_key)
                note = (
                    f"done ({len(renamed)} sample(s) also in an earlier JSON, both kept)"
                    if renamed
                    else "done"
                )
                finish(note)
            except Exception as exc:
                logger.error("Parsing %s: %s", fname, exc)
                finish(f"error: {exc}")

        def on_error(msg):
            logger.error("Reading JSON %s: %s", fname, msg)
            finish(f"error: {msg}")

        def on_timeout():
            logger.error("Timed out reading %s after %ds", fname, READ_TIMEOUT_S)
            finish("timed out")

        timer = threading.Timer(READ_TIMEOUT_S, on_timeout)
        timer.daemon = True
        timer.start()
        _set_file_status(fname, "reading", status_display)
        read_file_from_widget(file_input, file_index, on_complete, on_error)

    return job


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------
def on_file_input_change(
    change, file_input, file_selector, file_count_display, out_widget, file_status_display=None
):
    """Handle file input change from the FileInput widget."""
    logger.info("on_file_input_change triggered")
    try:
        if not (isinstance(change, dict) and "new" in change):
            logger.debug("No files in change dict")
            return

        file_data_list = change["new"]
        if not file_data_list:
            logger.debug("Empty file list, returning early")
            return

        filenames = extract_filenames_from_vuetify(file_data_list)
        logger.debug("Extracted %d filenames", len(filenames))

        json_files = [f for f in filenames if f.lower().endswith(".json")]
        regular_files = [f for f in filenames if not f.lower().endswith(".json")]
        logger.debug("JSON: %d, regular: %d", len(json_files), len(regular_files))

        # The list shows what was just selected (a new selection replaces the previous list), but
        # the content already read stays in uploaded_files_data: files a previous round assigned
        # to a sample are still uploaded. (Wiping uploaded_files_data/file_read_status wholesale
        # used to discard the content of assigned files.)
        state.file_input_widget = file_input
        already_assigned = {f for files in state.sample_files_dict.values() for f in files}

        recognized_files, unrecognized_files, files_with_dots = categorize_files(
            regular_files, UPLOAD_TYPES
        )

        for file_name in regular_files:
            epoch_s = None
            for fi in file_input.file_info:
                if fi["name"] == file_name:
                    epoch_s = int(fi["lastModified"] / 1000)
                    break
            state.uploaded_files_data[file_name] = {
                "name": file_name,
                "is_json": False,
                "file_content": None,
                "epoch_time": epoch_s,
            }

        # Map each filename to its real position(s) in file_input.file_info so
        # chunked reads always target the right file, even when JSON and
        # regular files are interleaved in the original selection order
        # (recomputing the index by counting within a filtered sublist, as
        # before, silently reads the wrong file or collides two files onto
        # the same index once that assumption breaks).
        name_to_indices = defaultdict(list)
        for idx, fd in enumerate(file_data_list):
            if isinstance(fd, dict) and "name" in fd:
                name_to_indices[fd["name"]].append(idx)

        def next_index_for(name):
            indices = name_to_indices.get(name)
            return indices.pop(0) if indices else None

        read_jobs = []

        for regular_file_name in regular_files:
            file_index = next_index_for(regular_file_name)
            if file_index is None:
                logger.error("No file_info index found for %s", regular_file_name)
                continue
            read_jobs.append(
                _make_regular_read_job(
                    regular_file_name, file_index, file_input, file_status_display
                )
            )

        all_display_files = list(recognized_files) + list(unrecognized_files)

        for json_file_name in json_files:
            all_display_files.append(json_file_name)
            file_index = next_index_for(json_file_name)
            if file_index is None:
                logger.error("No file_info index found for %s", json_file_name)
                continue
            read_jobs.append(
                _make_json_read_job(
                    json_file_name, file_index, file_input, file_selector, file_status_display
                )
            )

        _run_read_queue(read_jobs)

        new_unassigned = [f for f in all_display_files if f not in already_assigned]
        file_selector.options = sorted(set(new_unassigned), key=natural_sort_key)
        file_count = len(file_selector.options)
        file_count_display.value = (
            f"<b>{file_count} files waiting to be assigned</b>"
            if file_count > 0
            else "<i>No files selected</i>"
        )

        with out_widget:
            out_widget.clear_output()
            print(f"Uploaded {len(filenames)} files. Reading in background, see status above.")

            if unrecognized_files:
                unrecognized_html = (
                    "<div style='color:#d9534f;padding:10px;border:1px solid #d9534f;"
                    "border-radius:5px;margin-top:10px;'>"
                    "<p><strong>The following files were not recognised by filename:</strong></p>"
                    "<p>Content-based detection may still identify some of these once they finish "
                    "loading; otherwise select the correct type: "
                    f"{', '.join(t for t in UPLOAD_TYPES if t != 'hy')}</p>"
                    "<ul style='max-height:150px;overflow-y:auto;'>"
                )
                for f in unrecognized_files:
                    unrecognized_html += f"<li>{f}</li>"
                unrecognized_html += "</ul></div>"
                display(widgets.HTML(unrecognized_html))

            if files_with_dots:
                dots_html = (
                    "<div style='color:#f0ad4e;padding:10px;border:1px solid #f0ad4e;"
                    "border-radius:5px;margin-top:10px;'>"
                    "<p><strong>Warning: filenames with periods (.) may cause issues:</strong></p>"
                    "<p>Use underscores (_) instead of periods in filenames.</p>"
                    "<ul style='max-height:150px;overflow-y:auto;'>"
                )
                for f in files_with_dots:
                    dots_html += f"<li>{f}</li>"
                dots_html += "</ul></div>"
                display(widgets.HTML(dots_html))

    except Exception as exc:
        logger.exception("Error in on_file_input_change")
        with out_widget:
            out_widget.clear_output()
            print(f"Error processing file input: {exc}")


def on_selection_change(change, out_widget):
    if change["type"] == "change" and change["name"] == "value":
        selected = change["new"]
        with out_widget:
            out_widget.clear_output()
            if selected:
                print(f"Selected files: {', '.join(selected)}")
            else:
                print("No files selected")


def on_remove_button_click(sample_id, sample_select, file_selector, update_callback, out_widget):
    def handle_click(b):
        selected_files = list(sample_select.value)
        if selected_files:
            state.remove_files_from_sample(sample_id, selected_files)
            file_selector.options = sorted(
                list(file_selector.options) + selected_files, key=natural_sort_key
            )
            update_callback()
            with out_widget:
                out_widget.clear_output()
                remaining = state.sample_files_dict[sample_id]
                print(f"Removed files from {sample_id}. Remaining: {remaining}")

    return handle_click


def on_sample_button_click(sample_id, sample_select, file_selector, update_callback, out_widget):
    def handle_click(b):
        logger.debug(
            "on_sample_button_click fired for %s (add_button id=%s)",
            sample_id,
            id(b.owner) if hasattr(b, "owner") else "?",
        )
        selected_files = list(file_selector.value)
        if selected_files:
            state.add_files_to_sample(sample_id, selected_files)
            file_selector.options = [f for f in file_selector.options if f not in selected_files]
            update_callback()
            with out_widget:
                out_widget.clear_output()
                print(f"Updated files for {sample_id}: {state.sample_files_dict[sample_id]}")

    return handle_click


def on_sample_button_first_click(
    sample_id, output_area, file_selector, dropdown_all_files, out_widget
):
    """Return a click handler that expands the sample panel on first click."""
    _registered_observer = [None]

    def handle_first_click(b):
        try:
            logger.debug(
                "handle_first_click fired for %s (button id=%s, override_observers=%d)",
                sample_id,
                id(b.owner) if hasattr(b, "owner") else "?",
                len(dropdown_all_files._trait_notifiers.get("value", {}).get("change", [])),
            )

            sample_select = create_sample_file_selector(state.sample_files_dict[sample_id])
            add_button = create_add_files_button()
            remove_button = create_remove_button()
            file_type_container = widgets.VBox([], layout=widgets.Layout(margin="0", padding="0"))

            def update_file_types():
                if sample_id not in state.file_type_dict:
                    state.file_type_dict[sample_id] = {}
                rows = []
                override_type = dropdown_all_files.value if dropdown_all_files.value else None
                for file_name in state.sample_files_dict.get(sample_id, []):
                    if override_type:
                        start_type = override_type
                    else:
                        file_info = state.uploaded_files_data.get(file_name, {})
                        if file_info.get("is_json"):
                            # JSON mode is exclusively the JV-scan format (output
                            # always ends in ".jv.json") -- the file_name here is the
                            # sample ID, not the real filename, so it carries no "jv"
                            # hint for default_type to find.
                            start_type = "jv"
                        else:
                            start_type = default_type(file_name, file_info.get("file_content"))
                    if file_name not in state.file_type_dict[sample_id]:
                        state.set_file_type(sample_id, file_name, start_type)
                    if override_type:
                        state.set_file_type(sample_id, file_name, override_type)

                    dropdown = create_file_type_dropdown_for_file(
                        UPLOAD_TYPES, state.file_type_dict[sample_id][file_name]
                    )

                    def make_observer(fname):
                        def observer(change):
                            state.set_file_type(sample_id, fname, change["new"])

                        return observer

                    dropdown.observe(make_observer(file_name), names="value")
                    truncated = file_name[:15] + "..." if len(file_name) > 20 else file_name
                    _style = "width:150px;font-size:0.9em;overflow:hidden"
                    label_html = f"<div style='{_style}'>{truncated}</div>"
                    rows.append(
                        widgets.HBox(
                            [dropdown, widgets.HTML(label_html)],
                            layout=widgets.Layout(margin="0", padding="0", height="30px"),
                        )
                    )
                file_type_container.children = tuple(rows)

            def update_sample_select_and_types():
                sample_select.options = state.sample_files_dict[sample_id]
                update_file_types()

            # so a confirmed upload can take the written files out of this open panel
            state.sample_refreshers[sample_id] = update_sample_select_and_types

            def on_override_change(change):
                if change["type"] == "change" and change["name"] == "value":
                    update_file_types()

            if _registered_observer[0] is not None:
                try:
                    dropdown_all_files.unobserve(_registered_observer[0], names="value")
                except ValueError:
                    pass
            _registered_observer[0] = on_override_change
            dropdown_all_files.observe(on_override_change, names="value")
            add_button.on_click(
                on_sample_button_click(
                    sample_id,
                    sample_select,
                    file_selector,
                    update_sample_select_and_types,
                    out_widget,
                )
            )
            remove_button.on_click(
                on_remove_button_click(
                    sample_id,
                    sample_select,
                    file_selector,
                    update_sample_select_and_types,
                    out_widget,
                )
            )
            update_file_types()

            with output_area:
                output_area.clear_output()
                btn_col = widgets.VBox([add_button, remove_button])
                type_label = widgets.HTML(
                    "<small style='margin-bottom:5px'><b>Recognised Type:</b></small>"
                )
                type_col = widgets.VBox(
                    [type_label, file_type_container],
                    layout=widgets.Layout(margin="0 0 0 15px"),
                )
                display(widgets.HBox([widgets.HBox([btn_col, sample_select]), type_col]))

            selected_files = list(file_selector.value)
            if selected_files:
                state.add_files_to_sample(sample_id, selected_files)
                update_sample_select_and_types()
                file_selector.options = [
                    f for f in file_selector.options if f not in selected_files
                ]
                with out_widget:
                    out_widget.clear_output()
                    print(f"Added files to {sample_id}: {state.sample_files_dict[sample_id]}")

            b.style.button_color = OPEN_SAMPLE_BUTTON_COLOR

        except Exception as exc:
            logger.exception("Exception in on_sample_button_first_click for %s", sample_id)
            with out_widget:
                print(f"Error setting up sample panel for {sample_id}: {exc}")
            raise

    return handle_first_click


def on_auto_match_click(file_selector, out_widget):
    """Return a click handler that assigns unassigned files to samples by trailing number."""

    def handle_click(b):
        filenames = list(file_selector.options)
        sample_ids = list(state.sample_files_dict.keys())
        matches, unmatched = match_files_to_samples(filenames, sample_ids)

        for filename, sample_id in matches.items():
            state.add_files_to_sample(sample_id, [filename])

        if matches:
            file_selector.options = [f for f in file_selector.options if f not in matches]

        affected_samples = sorted({sample_id for sample_id in matches.values()})
        for sample_id in affected_samples:
            button = state.sample_buttons.get(sample_id)
            if button is not None:
                button.click()

        with out_widget:
            out_widget.clear_output()
            print(
                f"Auto-matched {len(matches)} file(s) to "
                f"{len(affected_samples)} sample(s) by number."
            )
            if unmatched:
                print(f"Left {len(unmatched)} file(s) for manual assignment:")
                for filename, reason in unmatched.items():
                    print(f"  {filename}: {reason}")

    return handle_click


def on_reset_assignments_click(file_selector, out_widget):
    """Return a click handler that unassigns every file from every sample."""

    def handle_click(b):
        reclaimed = []
        affected_samples = []
        for sample_id, files in state.sample_files_dict.items():
            if files:
                reclaimed.extend(files)
                affected_samples.append(sample_id)

        for sample_id in affected_samples:
            state.sample_files_dict[sample_id] = []
            state.file_type_dict.pop(sample_id, None)

        if reclaimed:
            file_selector.options = sorted(
                set(file_selector.options) | set(reclaimed), key=natural_sort_key
            )

        for sample_id in affected_samples:
            button = state.sample_buttons.get(sample_id)
            if button is not None:
                button.click()

        with out_widget:
            out_widget.clear_output()
            print(
                f"Reset {len(reclaimed)} file assignment(s) across "
                f"{len(affected_samples)} sample(s)."
            )

    return handle_click


def on_search_field_change(change, batch_ids_list, batch_ids):
    """Filter the batch selector based on the search field value."""
    if change["type"] == "change" and change["name"] == "value":
        term = change["new"].lower()
        value = getattr(batch_ids, "value", ())
        selected = tuple(value) if isinstance(value, tuple) else ()
        matches = [d for d in batch_ids_list if not term or term in d.lower() or d in selected]
        batch_ids.options = sorted(matches, key=natural_sort_key)
        if selected:
            batch_ids.value = tuple(d for d in selected if d in batch_ids.options)


# ---------------------------------------------------------------------------
# Multi-sample JV split
# ---------------------------------------------------------------------------
def on_split_click(checkbox, file_selector, out_widget):
    """Return a click handler that splits the selected multi-sample JV files into one file
    per sample; the parts replace them in the file list."""

    def handle_click(b):
        if not checkbox.value:
            with out_widget:
                out_widget.clear_output()
                print("Tick the multi-sample checkbox first, then click split.")
            return
        selected = list(file_selector.value)
        if not selected:
            with out_widget:
                out_widget.clear_output()
                print("Select one or more JV files in the file list first.")
            return
        parts, messages = split_files(selected, state.uploaded_files_data)
        for source, new in parts.items():
            state.uploaded_files_data.pop(source, None)
            state.file_read_status.pop(source, None)
            for key, data in new:
                state.uploaded_files_data[key] = data
                state.file_read_status[key] = "done"
        if parts:
            generated = [key for new in parts.values() for key, _ in new]
            remaining = [f for f in file_selector.options if f not in parts]
            file_selector.options = sorted(set(remaining + generated), key=natural_sort_key)
            file_selector.value = ()
        with out_widget:
            out_widget.clear_output()
            if parts:
                print(f"Split {len(parts)} file(s) into {sum(map(len, parts.values()))} file(s):")
                for source, new in parts.items():
                    print(f"  {source} -> {', '.join(key for key, _ in new)}")
                print("Assign the parts to their samples as usual.")
            for message in messages:
                print(message)
            if not parts and not messages:
                print("No files were split.")

    return handle_click


# ---------------------------------------------------------------------------
# Upload: preview, confirm, process
# ---------------------------------------------------------------------------
def resolve_sample_targets(sample_ids):
    """resolve_targets() for these samples against the configured Oasis."""
    sample_ids = list(sample_ids)
    return resolve_targets(
        sample_ids,
        get_upload_ids_by_sample(URL_API, TOKEN, sample_ids),
        find_mounted_upload,
        lambda upload_id: list_upload_raw_files(URL_API, TOKEN, upload_id),
    )


def refresh_sample_counts(targets=None):
    """Show each sample's measurement counts on its button (" · 2 JV, 1 MPP")."""
    if not state.sample_buttons:
        return
    if targets is None:
        try:
            targets = resolve_sample_targets(state.sample_buttons)
        except Exception as exc:  # noqa: BLE001 - the counts are a convenience
            logger.warning("Could not count the existing measurements: %s", exc)
            return
    for sample_id, button in state.sample_buttons.items():
        base = state.sample_base_descriptions.get(sample_id, button.description)
        target = targets.get(sample_id, {"short": "unknown"})
        button.description = base + count_label(sample_id, target)


def _cell(text, colspan=1):
    span = f" colspan='{colspan}'" if colspan > 1 else ""
    return f"<td style='padding:2px 8px'{span}>{text}</td>"


def _preview_table(rows, errors):
    head = "".join(
        f"<th style='text-align:left;padding:2px 8px'>{title}</th>"
        for title in ("Sample", "File", "New name", "Note")
    )
    lines = ["<table style='border-collapse:collapse;font-size:0.9em'>", f"<tr>{head}</tr>"]
    for row in rows:
        via = "into the mounted folder" if row["target_mode"] == "folder" else "through the API"
        if row["skip"]:
            note = f"NOT uploaded: {html.escape(row['skip'])}"
            style = " style='color:#d9534f'"
        else:
            number = f" #{row['index']}" if row["index"] else ""
            note = (
                f"{row['type'].upper()}{number} ({row['existing_before']} already attached), {via}"
            )
            style = ""
        lines.append(
            f"<tr{style}>{_cell(html.escape(row['sample_id']))}"
            f"{_cell(html.escape(row['file_key']))}"
            f"{_cell('<code>' + html.escape(row['new_name']) + '</code>')}{_cell(note)}</tr>"
        )
    for sample_id, file_key, reason in errors:
        lines.append(
            f"<tr style='color:#d9534f'>{_cell(html.escape(sample_id))}"
            f"{_cell(html.escape(file_key))}"
            f"{_cell('NOT uploaded: ' + html.escape(reason), colspan=2)}</tr>"
        )
    lines.append("</table>")
    return "".join(lines)


def preview_upload(label, out_widget, confirm_row):
    """Work out the new file names, show them, and offer Confirm/Cancel. Nothing is written."""
    state.pending_plan = []
    state.pending_targets = {}
    assigned = [(sid, key) for sid, keys in state.sample_files_dict.items() for key in keys]
    with out_widget:
        out_widget.clear_output()
        if not assigned:
            print("No files assigned to any sample yet.")
            return
        missing = unavailable_files(
            state.sample_files_dict, state.uploaded_files_data, state.file_read_status
        )
        if missing:
            print(
                f"{len(missing)} assigned file(s) are not loaded yet. Wait for them to finish "
                "reading (or unassign them) and preview again:"
            )
            for sample_id, file_name, reason in missing:
                print(f"  {file_name} ({sample_id}): {reason}")
            return
        print("Checking the existing measurements...")

    sample_ids = sorted({sid for sid, _ in assigned}, key=natural_sort_key)
    try:
        targets = resolve_sample_targets(sample_ids)
    except Exception as exc:  # noqa: BLE001 - shown to the user
        logger.exception("Looking up the uploads failed")
        with out_widget:
            out_widget.clear_output()
            print(f"Could not look up the samples' uploads: {exc}")
        return

    assignments, errors = [], []
    for sample_id, key in assigned:
        target = targets[sample_id]
        if "files" not in target:
            errors.append((sample_id, key, target["error"]))
            continue
        data = state.uploaded_files_data[key]
        mtype = state.file_type_dict.get(sample_id, {}).get(key) or default_type(
            key, data.get("file_content")
        )
        assignments.append(
            {
                "sample_id": sample_id,
                "file_key": key,
                "original": original_name_for(key, data, sample_id),
                "type": mtype,
                "fixed_name": nomad_file_name(sample_id, key, data, mtype),
                "target_mode": target["mode"],
            }
        )
    existing = {sid: t["files"] for sid, t in targets.items() if "files" in t}
    rows = plan_uploads(assignments, existing, label.strip())
    state.pending_plan = [row for row in rows if not row["skip"]]
    state.pending_targets = targets

    with out_widget:
        out_widget.clear_output()
        display(
            widgets.HTML(
                "<h4>Preview - nothing has been written yet</h4>" + _preview_table(rows, errors)
            )
        )
        if state.pending_plan:
            display(confirm_row)
        else:
            print("Nothing can be uploaded, see the reasons above.")


def cancel_upload(out_widget):
    state.pending_plan = []
    state.pending_targets = {}
    with out_widget:
        out_widget.clear_output()
        print("Upload cancelled - nothing was written.")


def _report_entries_not_ok(upload_id, out_widget, limit=20):
    try:
        entries = entries_not_ok(URL_API, TOKEN, upload_id)
    except Exception as exc:  # noqa: BLE001
        with out_widget:
            print(f"  Could not list the unfinished entries: {exc}")
        return
    with out_widget:
        for mainfile, status in entries[:limit]:
            print(f"  {status}: {mainfile}")
        if len(entries) > limit:
            print(f"  ... and {len(entries) - limit} more")


def _process_upload(upload_id, mode, out_widget):
    """Start processing (for files written into the folder; a PUT starts it itself) and wait
    for it. True when it finished within the time limit."""
    if mode == "folder":
        response = request_processing(URL_API, TOKEN, upload_id)
        if not response.ok:
            with out_widget:
                print(
                    f"NOMAD refused to process upload {upload_id} ({response.status_code}): "
                    f"{response.text[:300]}"
                )
                try:
                    p = upload_progress(URL_API, TOKEN, upload_id)
                    print(
                        f"  Upload is {p['status']}: {p['message']} "
                        f"({p['ok'] + p['failed']}/{p['total']} entries done)"
                    )
                except Exception:  # noqa: BLE001
                    pass
                print(
                    "  The new files are saved but not processed yet. Reprocess the upload from "
                    "its NOMAD page once it is no longer running."
                )
            return False

    status_line = widgets.HTML()
    with out_widget:
        display(status_line)

    def on_status(elapsed, progress, error):
        if error is not None:
            status_line.value = (
                f"<code>{upload_id}</code>: {elapsed} s, could not read the status, retrying "
                f"({html.escape(str(error))[:150]})"
            )
            return
        done = progress["ok"] + progress["failed"]
        status_line.value = (
            f"<code>{upload_id}</code>: {elapsed} s, {done}/{progress['total']} entries done, "
            f"{progress['failed']} failed - {progress['status']}: "
            f"{html.escape(str(progress['message']))}"
        )

    progress = wait_for_processing(
        lambda: upload_progress(URL_API, TOKEN, upload_id), on_status=on_status
    )
    if progress is None:
        with out_widget:
            print(
                f"Stopped waiting for upload {upload_id}. It may still be processing in NOMAD. "
                "Entries not finished:"
            )
        _report_entries_not_ok(upload_id, out_widget)
        return False
    with out_widget:
        print(
            f"Upload {upload_id}: {progress['status']}, {progress['ok']} entries ok, "
            f"{progress['failed']} failed"
        )
        for error in progress["errors"]:
            print(f"  {error}")
    if progress["failed"]:
        _report_entries_not_ok(upload_id, out_widget)
    return True


def confirm_upload(out_widget):
    """Write the previewed files, take them off their samples, process the uploads and update
    the counts on the sample buttons."""
    plan, targets = state.pending_plan, state.pending_targets
    state.pending_plan, state.pending_targets = [], {}
    with out_widget:
        out_widget.clear_output()
        if not plan:
            print("Nothing to upload - click Preview upload first.")
            return

    contents = {
        row["file_key"]: (state.uploaded_files_data.get(row["file_key"]) or {}).get("file_content")
        for row in plan
    }
    written, failed, touched = write_planned_files(
        plan,
        contents,
        targets,
        lambda upload_id, data: put_raw_file(
            URL_API, TOKEN, upload_id, "data.zip", data, ZIP_MIME_TYPE
        ),
    )

    # Done with these assignments, so a second click cannot upload them again.
    for row in written:
        files = state.sample_files_dict.get(row["sample_id"], [])
        if row["file_key"] in files:
            files.remove(row["file_key"])
        state.file_type_dict.get(row["sample_id"], {}).pop(row["file_key"], None)
    for sample_id in {row["sample_id"] for row in written}:
        refresher = state.sample_refreshers.get(sample_id)
        if refresher is not None:
            refresher()

    with out_widget:
        for row in written:
            print(f"Written: {row['new_name']}")
        for row, reason in failed:
            print(f"Skipped {row['file_key']} ({row['sample_id']}): {reason}")

    all_finished = True
    for upload_id, mode in touched.items():
        if not _process_upload(upload_id, mode, out_widget):
            all_finished = False

    with out_widget:
        print(
            "Upload processed."
            if all_finished
            else "Not all uploads finished processing - see the messages above."
        )
        print(f"Wrote {len(written)} file(s) into {len(touched)} upload(s).")
    refresh_sample_counts()
