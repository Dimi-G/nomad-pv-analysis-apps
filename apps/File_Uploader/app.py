"""Main application orchestrator for File_Uploader."""

import html
import logging
import time

import ipywidgets as widgets
from data_manager import TOKEN, URL_API, natural_sort_key, state
from gui_components import (
    cancel_upload,
    confirm_upload,
    create_auto_match_button,
    create_cancel_button,
    create_confirm_button,
    create_file_count_display,
    create_file_input,
    create_file_selector,
    create_file_status_display,
    create_label_field,
    create_load_button,
    create_measurement_type_dropdown,
    create_output_widgets,
    create_reset_assignments_button,
    create_sample_button,
    create_sample_output_area,
    create_split_button,
    create_split_checkbox,
    create_upload_button,
    create_upload_button_container,
    label_help_text,
    on_auto_match_click,
    on_file_input_change,
    on_reset_assignments_click,
    on_sample_button_first_click,
    on_search_field_change,
    on_selection_change,
    on_split_click,
    preview_upload,
    refresh_sample_counts,
    resolve_sample_targets,
    sample_button_text,
)
from IPython.display import HTML, display

from hysprint_utils.batch_selection import create_batch_selection
from hysprint_utils.manual import manual_panel
from hysprint_utils.widget_cleanup import UiRebuild

logger = logging.getLogger(__name__)

# A re-run of the cell first closes the widgets of the previous run (see UiRebuild); widgets
# that existed before, such as ipyvuetify templates, are left alone.
_ui = UiRebuild()


def initialize_ui(
    batch_ids_list, get_batch_ids, get_ids_in_batch, get_sample_description, get_nomad_ids_of_entry
):
    """Initialise and display the entire file-uploader user interface."""
    with _ui.build():
        _build_ui(batch_ids_list, get_ids_in_batch, get_sample_description)


def _build_ui(batch_ids_list, get_ids_in_batch, get_sample_description):
    load_button = create_load_button()
    upload_and_process = create_upload_button()
    out, out2 = create_output_widgets()
    upload_button_container = create_upload_button_container()

    # The shared panel filters (and sorts) the batch list as you type; only the fallback
    # below needs a search handler of its own. Two handlers made the app's unsorted one win.
    own_search = False
    try:
        # Several batches at once (Ctrl/Shift-click); selected batches stay listed while
        # searching.
        batch_selection_container = create_batch_selection(
            URL_API, TOKEN, lambda selector: on_load_button_clicked(None), multiple=True
        )
        # Remove the internal "Load Data" button from the container — we
        # display a separate load_button below to keep the layout consistent
        # with the fallback path.
        batch_selection_container.children = batch_selection_container.children[:2]
    except Exception as _e:
        print(
            f"Warning: batch selector API call failed"
            f" ({type(_e).__name__}: {_e}); using pre-fetched list"
        )
        logger.warning("create_batch_selection failed: %s", _e)
        _search_fb = widgets.Text(
            placeholder="Search batch IDs",
            layout=widgets.Layout(width="400px"),
        )
        own_search = True
        _bids_fb = widgets.SelectMultiple(
            options=sorted(batch_ids_list, key=natural_sort_key),
            layout=widgets.Layout(width="400px", height="200px"),
        )
        batch_selection_container = widgets.VBox([_search_fb, _bids_fb])
    # Keep Python references to children for callbacks — do NOT add them to a
    # separate VBox, as placing a widget in two VBox parents confuses ipywidgets.
    search_field = batch_selection_container.children[0]
    batch_ids = batch_selection_container.children[1]
    batch_hint = widgets.HTML(
        "<small>Ctrl/Shift-click to select several batches. Selected batches stay in the list "
        "while you search. Select all batches before Load Data: loading again clears the file "
        "assignments.</small>"
    )
    label_field = create_label_field()
    label_help = widgets.HTML(label_help_text())
    confirm_button = create_confirm_button()
    cancel_button = create_cancel_button()
    confirm_row = widgets.HBox([confirm_button, cancel_button])
    upload_controls = widgets.VBox([label_field, label_help, upload_and_process])
    split_checkbox = create_split_checkbox()
    split_button = create_split_button()
    split_controls = widgets.VBox(
        [
            widgets.HTML(
                "<div style='margin-top:10px'><b>Optional: multi-sample JV split</b>"
                "<br><small>Select JV files in the list, tick the box, then split. The parts "
                "replace them in the list. Expects the sample name in metadata column 15, keys "
                "like 12_1, 12_2.</small></div>"
            ),
            split_checkbox,
            split_button,
        ]
    )

    file_count_display = create_file_count_display()
    file_status_display = create_file_status_display()
    file_selector = create_file_selector()
    dropdown_all_files = create_measurement_type_dropdown()
    auto_match_button = create_auto_match_button()
    reset_assignments_button = create_reset_assignments_button()
    file_input = create_file_input()
    state.file_input_widget = file_input

    def on_load_button_clicked(b):
        logger.debug("on_load_button_clicked fired (load_button id=%s)", id(load_button))
        _on_load_button_clicked(
            b,
            batch_ids,
            file_selector,
            file_count_display,
            file_status_display,
            out,
            out2,
            get_ids_in_batch,
            get_sample_description,
            dropdown_all_files,
            auto_match_button,
            reset_assignments_button,
            on_sample_button_first_click,
            upload_button_container,
            upload_controls,
            split_controls,
        )

    def on_upload_file(b):
        logger.debug("on_upload_file fired (upload_button id=%s)", id(upload_and_process))
        preview_upload(label_field.value, out2, confirm_row)

    def on_file_change(change):
        on_file_input_change(
            change, file_input, file_selector, file_count_display, out2, file_status_display
        )

    def on_selection_change_wrapper(change):
        on_selection_change(change, out2)

    def on_search_change(change):
        on_search_field_change(change, batch_ids_list, batch_ids)

    load_button.on_click(on_load_button_clicked)
    upload_and_process.on_click(on_upload_file)
    confirm_button.on_click(lambda b: confirm_upload(out2))
    cancel_button.on_click(lambda b: cancel_upload(out2))
    split_button.on_click(on_split_click(split_checkbox, file_selector, out2))
    auto_match_button.on_click(on_auto_match_click(file_selector, out2))
    reset_assignments_button.on_click(on_reset_assignments_click(file_selector, out2))
    file_input.observe(on_file_change, names="file_info")
    file_selector.observe(on_selection_change_wrapper, names="value")
    if own_search:
        search_field.observe(on_search_change, names="value")

    display(
        widgets.VBox(
            [
                manual_panel(__file__),
                batch_selection_container,
                batch_hint,
                load_button,
                out,
                upload_button_container,
                out2,
            ]
        )
    )


def _on_load_button_clicked(
    b,
    batch_ids,
    file_selector,
    file_count_display,
    file_status_display,
    out,
    out2,
    get_ids_in_batch,
    get_sample_description,
    dropdown_all_files,
    auto_match_button,
    reset_assignments_button,
    on_sample_button_first_click_func,
    upload_button_container,
    upload_controls,
    split_controls,
):
    """Handle load button click: fetch the samples of every selected batch and build the
    sample panel, one header per batch."""
    try:
        out.clear_output()
        state.reset_upload()

        selected = batch_ids.value
        selected_batches = list(selected) if isinstance(selected, tuple) else [selected]
        selected_batches = [batch for batch in selected_batches if batch]
        if not selected_batches:
            with out:
                print("Select at least one batch first.")
            return

        with out:
            print(f"Loading {', '.join(selected_batches)}…")

        samples_by_batch, failed_batches = {}, []
        for batch in selected_batches:
            try:
                samples_by_batch[batch] = get_ids_in_batch(URL_API, TOKEN, [batch])
            except AssertionError as exc:
                logger.warning("Batch loading assertion failed for %s: %s", batch, exc)
                failed_batches.append(batch)
            except Exception as exc:
                logger.exception("Unexpected error in get_ids_in_batch")
                with out:
                    out.clear_output()
                    print(f"Error loading batch {batch}: {exc}")
                return
        if failed_batches:
            with out:
                out.clear_output()
                print(f"Batch loading failed for: {', '.join(failed_batches)}")
                print(
                    "This usually means duplicate batch entries exist. "
                    "Remove duplicates and reload, or contact a data steward."
                )
            return

        # A sample can be in several selected batches (a batch and its sub-batch): list it once.
        sample_ids = list(
            dict.fromkeys(s for samples in samples_by_batch.values() for s in samples)
        )
        logger.info("Loaded %d sample IDs for %s", len(sample_ids), selected_batches)
        sample_descriptions = get_sample_description(URL_API, TOKEN, sample_ids)
        time.sleep(0.2)
        try:
            targets = resolve_sample_targets(sample_ids)
        except Exception as exc:
            logger.warning("Could not count the existing measurements: %s", exc)
            targets = {}

        for sample_id in sample_ids:
            state.set_sample_files(sample_id, [])

        listed = set()
        for batch, samples in samples_by_batch.items():
            unique = list(dict.fromkeys(samples))
            new_samples = [s for s in unique if s not in listed]
            listed.update(new_samples)
            note = f"{len(new_samples)} sample(s)"
            if len(new_samples) < len(unique):
                note += f", {len(unique) - len(new_samples)} already listed above"
            state.sample_id_buttons.append(
                widgets.HTML(
                    f"<b>{html.escape(batch)}</b> <small>({note})</small>",
                    layout=widgets.Layout(flex="0 0 auto", margin="8px 0 2px 0"),
                )
            )
            for sample_id in new_samples:
                description = sample_descriptions.get(sample_id, "")
                sample_button = create_sample_button(sample_id, description)
                state.sample_base_descriptions[sample_id] = sample_button_text(
                    sample_id, description
                )
                output_area = create_sample_output_area()
                state.output_areas[sample_id] = output_area
                state.sample_buttons[sample_id] = sample_button

                sample_button.on_click(
                    on_sample_button_first_click_func(
                        sample_id, output_area, file_selector, dropdown_all_files, out2
                    )
                )

                state.sample_id_buttons.append(
                    widgets.VBox(
                        [sample_button, output_area],
                        layout=widgets.Layout(flex="0 0 auto", margin="2px 0"),
                    )
                )
        if targets:
            refresh_sample_counts(targets)

        left_panel = widgets.VBox(
            [
                widgets.HBox([file_count_display]),
                file_status_display,
                auto_match_button,
                reset_assignments_button,
                state.file_input_widget,
                widgets.HTML(
                    "<div style='margin-bottom:5px;margin-top:10px;font-style:italic;color:#555;'>"
                    "Select files from the list below, then click a sample ID to assign them."
                    "</div>"
                ),
                file_selector,
                split_controls,
            ],
            layout=widgets.Layout(
                width="530px",
                min_height="800px",
                padding="10px",
                border="1px solid #ddd",
                margin="5px",
            ),
        )

        right_panel = widgets.VBox(
            [dropdown_all_files] + state.sample_id_buttons,
            layout=widgets.Layout(
                width="600px",
                height="800px",
                overflow="scroll",
                padding="10px",
                border="1px solid #ddd",
                margin="5px",
            ),
        )

        with out:
            out.clear_output()
            display(HTML("<h3>Select a Sample ID and Upload Files</h3>"))
            display(
                widgets.HBox(
                    [left_panel, right_panel],
                    layout=widgets.Layout(width="100%", align_items="flex-start"),
                )
            )

        with upload_button_container:
            upload_button_container.clear_output()
            display(upload_controls)

    except Exception as exc:
        logger.exception("Unhandled exception in _on_load_button_clicked")
        with out:
            out.clear_output()
            print(f"Unexpected error: {exc}")
