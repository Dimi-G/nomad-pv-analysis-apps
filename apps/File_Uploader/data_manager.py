"""
Data management, state, and file-processing utilities for File_Uploader.

Covers: application state, JSON conversion, file categorisation, and
the chunked-read protocol for ipyvuetify FileInput widgets.
No widget imports in this module.
"""

import json
import logging
import os
import re
import time
from collections import defaultdict
from io import BytesIO
from zipfile import ZipFile

try:
    from hysprint_utils.config import API_ENDPOINT, SCHEMA, URL_BASE, setting
except ImportError:
    URL_BASE = "https://nomad-hzb-se.helmholtz-berlin.de"
    API_ENDPOINT = "/nomad-oasis/api/v1"
    SCHEMA = "hysprint"

    def setting(name, default):
        return default


URL_API = URL_BASE + API_ENDPOINT

try:
    from hysprint_utils.access_token import get_token as _get_token

    TOKEN = _get_token(URL_API)
except Exception:
    TOKEN = os.environ.get("NOMAD_CLIENT_ACCESS_TOKEN", "")

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
MEASUREMENT_TYPES = ["hy"] + sorted(
    [
        "jv",
        "eqe",
        "mppt",
        "sem",
        "xrd",
        "xps",
        "nups",
        "he-ups",
        "cfsys",
        "abspl",
        "pes",
        "nmr",
        "trpl",
        "trspv",
        "pli",
    ]
)
PES_ALIASES = ["nups", "he-ups", "cfsys", "xps"]


def upload_profile(schema, types_setting=""):
    """(types offered, fallback type, numbered names) for the Oasis's schema plugin.

    hysprint: every HySprint type, "hy" for files of no known type, and the names
    <sample>.<original>.<type>.<ext> (JV files get the file's time in front).
    tfsc_general (Perseus): only the types its measurement parser reads from a file name,
    "jv" and "mpp" (UPLOAD_TYPES, e.g. "jv,mpp,eqe", once the parser reads more), jv as the
    fallback, and numbered names <sample>.<n>_<original>[_<label>].<type>.<ext> (see
    build_numbered_name).
    """
    if schema == "tfsc_general":
        types = [t.strip().lower() for t in types_setting.split(",") if t.strip()]
        types = types or ["jv", "mpp"]
        return types, ("jv" if "jv" in types else types[0]), True
    return list(MEASUREMENT_TYPES), "hy", False


UPLOAD_TYPES, DEFAULT_TYPE, NUMBERED_NAMES = upload_profile(SCHEMA, setting("UPLOAD_TYPES", ""))

# How the files reach the upload: "auto" writes into the upload's folder when NORTH has
# mounted it writable here and uses the API (PUT) otherwise; "folder" or "api" force one.
UPLOAD_WRITE = setting("UPLOAD_WRITE", "auto").strip().lower()

# Stop waiting for NOMAD's processing after this; the processing itself carries on.
PROCESS_TIMEOUT_S = 1800
PROCESS_POLL_S = 3

# Marker sets used to identify a measurement type from file content when the
# filename gives no hint. A type matches if ALL markers in any one of its
# sets are found (case-insensitive) in the sniffed text. Covers different
# instrument/software export formats for the same measurement type (e.g. a
# Keithley IV-tester export and a SoSim PVcomB export both count as "jv").
CONTENT_TYPE_SIGNATURES = {
    "jv": (
        {"v_oc", "fill factor"},
        {"v_oc", "efficiency"},
    ),
}


# ---------------------------------------------------------------------------
# Application state
# ---------------------------------------------------------------------------
class AppState:
    """Centralised application state; all mutable data lives here."""

    def __init__(self):
        self.upload_files = []
        self.sample_id_buttons = []
        self.sample_buttons = {}
        self.output_areas = {}
        self.sample_files_dict = {}
        self.file_type_dict = {}
        self.selected_sample_id = None
        self.raw_upload_data = None
        self.uploaded_files_data = {}
        self.file_input_widget = None
        self.file_read_status = {}
        # sample_id -> button text without the measurement counts
        self.sample_base_descriptions = {}
        # sample_id -> callable that redraws the sample's open panel after a change
        self.sample_refreshers = {}
        # rows shown in the upload preview, written only on Confirm, and where they go
        self.pending_plan = []
        self.pending_targets = {}

    def reset_upload(self):
        self.sample_id_buttons = []
        self.sample_buttons = {}
        self.output_areas = {}
        self.sample_files_dict = {}
        self.file_type_dict = {}
        self.selected_sample_id = None
        self.uploaded_files_data = {}
        self.file_read_status = {}
        self.sample_base_descriptions = {}
        self.sample_refreshers = {}
        self.pending_plan = []
        self.pending_targets = {}

    def set_sample_files(self, sample_id, files):
        self.sample_files_dict[sample_id] = files

    def add_files_to_sample(self, sample_id, files):
        if sample_id not in self.sample_files_dict:
            self.sample_files_dict[sample_id] = []
        self.sample_files_dict[sample_id].extend(files)

    def remove_files_from_sample(self, sample_id, files):
        if sample_id in self.sample_files_dict:
            self.sample_files_dict[sample_id] = [
                f for f in self.sample_files_dict[sample_id] if f not in files
            ]

    def set_file_type(self, sample_id, file_name, file_type):
        if sample_id not in self.file_type_dict:
            self.file_type_dict[sample_id] = {}
        self.file_type_dict[sample_id][file_name] = file_type

    def get_file_type(self, sample_id, file_name, default="hy"):
        if sample_id in self.file_type_dict and file_name in self.file_type_dict[sample_id]:
            return self.file_type_dict[sample_id][file_name]
        return default


state = AppState()


# ---------------------------------------------------------------------------
# File utility functions
# ---------------------------------------------------------------------------
_TYPE_TOKEN_SPLIT = re.compile(r"[._\s-]+")


def type_from_filename(file_name, measurement_types=None):
    """The measurement type a file name names, or None.

    The base name is split into tokens at ".", "_", "-" and spaces and a type must be a whole
    token (trailing digits allowed: "JV3"), so "HySprint_S1_jv.txt" is a jv file, "S2_hysteresis"
    and "anhydrous" name no type, and "xrd_assembly" is not "sem". The first token that names
    a type wins. The generic "hy" is the fallback, never matched."""
    types = [t for t in (measurement_types or MEASUREMENT_TYPES) if t != "hy"]
    base = os.path.splitext(file_name)[0].lower()
    tokens = [t for t in _TYPE_TOKEN_SPLIT.split(base) if t]
    for index, token in enumerate(tokens):
        candidates = {token, re.sub(r"\d+$", "", token)}
        if token == "he" and index + 1 < len(tokens):
            candidates.add(f"he-{re.sub(chr(92) + 'd+$', '', tokens[index + 1])}")
        for mtype in types:
            if mtype in candidates:
                return "pes" if mtype in PES_ALIASES else mtype
    return None


def get_normalized_type(file_name, file_content=None):
    """Determine measurement type from filename, falling back to content sniffing.

    Filename tokens take priority (see type_from_filename); when none names a type and
    `file_content` is available, the first bytes are checked against CONTENT_TYPE_SIGNATURES
    (handles files like Keithley JV exports that carry no type hint in the filename at all).
    """
    named = type_from_filename(file_name)
    if named:
        return named
    sniffed = detect_type_from_content(file_content)
    if sniffed:
        return sniffed
    return "hy"


def named_type(file_name, types=None):
    """The type among `types` that the file name names, or None.

    When "mpp" is offered (Perseus), a name containing "mpp" anywhere is an MPP file
    ("MPPT", "S1_mpp-tracking"), as in the Perseus uploader; otherwise whole name tokens
    count (type_from_filename)."""
    types = list(types or UPLOAD_TYPES)
    if "mpp" in types and "mpp" in os.path.basename(file_name).lower():
        return "mpp"
    named = type_from_filename(file_name, types)
    return named if named in types else None


def default_type(file_name, file_content=None, types=None, fallback=None):
    """The type a file starts with in its dropdown: named by the file name, else found in
    its content (CONTENT_TYPE_SIGNATURES), else the fallback ("hy" on HySprint, "jv" on
    Perseus)."""
    types = list(types or UPLOAD_TYPES)
    named = named_type(file_name, types)
    if named:
        return named
    sniffed = detect_type_from_content(file_content)
    if sniffed in types:
        return sniffed
    return fallback or DEFAULT_TYPE


def detect_type_from_content(file_content, sniff_bytes=4096):
    """Return a measurement type inferred from the start of `file_content`, or None."""
    if not file_content:
        return None
    try:
        text = file_content[:sniff_bytes].decode("utf-8", errors="ignore").lower()
    except Exception as exc:
        logger.debug("detect_type_from_content: decode failed: %s", exc)
        return None
    for mtype, marker_sets in CONTENT_TYPE_SIGNATURES.items():
        for markers in marker_sets:
            if all(marker in text for marker in markers):
                return mtype
    return None


def extract_filenames_from_vuetify(file_data_list):
    """Extract filenames from ipyvuetify FileInput data list."""
    return [fd["name"] for fd in file_data_list if isinstance(fd, dict) and "name" in fd]


def categorize_files(filenames, measurement_types):
    """Split filenames into recognised, unrecognised, and dot-containing groups."""
    recognized, unrecognized, files_with_dots = [], [], []
    for filename in filenames:
        base_name = os.path.splitext(filename)[0]
        if "." in base_name:
            files_with_dots.append(filename)
        if named_type(filename, measurement_types):
            recognized.append(filename)
        else:
            unrecognized.append(filename)
    return recognized, unrecognized, files_with_dots


def natural_sort_key(text):
    """Sort key for human/natural ordering: 'S2' before 'S10', not after."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def extract_trailing_number(text):
    """Return the last run of digits found in `text` as an int, or None."""
    matches = re.findall(r"\d+", text)
    return int(matches[-1]) if matches else None


def extract_file_sample_number(filename):
    """Return the sample number embedded in a filename.

    Prefers the number directly after a leading 'S'/'s' token (the common
    "S1", "S2", ... convention), since a trailing number elsewhere in the
    name -- an exposure time, a cell/pixel index, e.g. "S3_1min", "S1_2"
    -- is not the sample number. Falls back to the last run of digits in
    the name when no such token exists.
    """
    match = re.search(r"(?:^|[_\-\s])[Ss](\d+)", filename)
    if match:
        return int(match.group(1))
    return extract_trailing_number(filename)


def match_files_to_samples(filenames, sample_ids):
    """Match files to samples by number (e.g. S8.txt / S8_1.txt -> sample ID ending in 8).

    Returns (matches, unmatched):
        matches: {filename: sample_id} for unambiguous matches
        unmatched: {filename: reason} for files left for manual assignment
    """
    sample_numbers = defaultdict(list)
    for sample_id in sample_ids:
        number = extract_trailing_number(sample_id)
        if number is not None:
            sample_numbers[number].append(sample_id)

    matches = {}
    unmatched = {}
    for filename in filenames:
        number = extract_file_sample_number(filename)
        if number is None:
            unmatched[filename] = "no number found in filename"
            continue
        candidates = sample_numbers.get(number, [])
        if not candidates:
            unmatched[filename] = f"no sample ID ends with {number}"
        elif len(candidates) > 1:
            unmatched[filename] = f"ambiguous: {len(candidates)} sample IDs end with {number}"
        else:
            matches[filename] = candidates[0]
    return matches, unmatched


def create_nomad_filename(sample_id, original_filename, measurement_type, file_extension):
    """Return NOMAD-compliant filename: <sample>.<base>.<type>.<ext>"""
    return f"{sample_id}.{original_filename}.{measurement_type}.{file_extension}"


def get_file_extension(filename):
    return filename.split(".")[-1]


# ---------------------------------------------------------------------------
# Chunked file reader (ipyvuetify FileInput protocol -- no widget import needed)
# ---------------------------------------------------------------------------
def read_file_from_widget(
    file_input_widget,
    file_index,
    on_complete,
    on_error=None,
    chunk_size=512 * 1024,
    out_widget=None,
):
    """
    Non-blocking chunked read from an ipyvuetify FileInput widget.
    Calls on_complete(bytes) on success, on_error(str) on failure.
    """
    try:
        file_size = file_input_widget.file_info[file_index]["size"]
        file_name = file_input_widget.file_info[file_index]["name"]
        all_data = bytearray(file_size)
        offset = 0

        logger.debug("Starting read: %s (%d bytes)", file_name, file_size)

        def request_next_chunk():
            nonlocal offset
            if offset >= file_size:
                logger.debug("Read complete: %s", file_name)
                on_complete(bytes(all_data))
                return

            length = min(chunk_size, file_size - offset)

            class ChunkListener:
                def __init__(self):
                    self.version = file_input_widget.version

                def handle_chunk(self, content, buffer):
                    nonlocal offset
                    chunk_bytes = bytes(buffer)
                    chunk_offset = content["offset"]
                    all_data[chunk_offset : chunk_offset + len(chunk_bytes)] = chunk_bytes
                    offset += len(chunk_bytes)
                    logger.debug("%s: %d%%", file_name, int(offset / file_size * 100))
                    request_next_chunk()

            file_input_widget.chunk_listeners[file_index] = ChunkListener()
            file_input_widget.send(
                {
                    "method": "read",
                    "args": [
                        {
                            "file_index": file_index,
                            "offset": offset,
                            "length": length,
                            "id": file_index,
                        }
                    ],
                }
            )

        request_next_chunk()

    except Exception as exc:
        logger.error("read_file_from_widget failed: %s", exc)
        if on_error:
            on_error(str(exc))


# ---------------------------------------------------------------------------
# JSON processing
# ---------------------------------------------------------------------------
def prepare_json_file_content(file_content, file_name):
    """Parse raw bytes or str as JSON; returns (json_data, is_valid)."""
    try:
        text = file_content.decode("utf-8") if isinstance(file_content, bytes) else file_content
        return json.loads(text), True
    except Exception as exc:
        logger.error("Error parsing JSON %s: %s", file_name, exc)
        return None, False


def extract_measurements_from_json(json_data):
    """Return {sample_cell_direction: entry} dict from a JSON data block."""
    measurements = {}
    if not json_data or "data" not in json_data:
        return measurements
    for entry in json_data["data"]:
        if all(k in entry for k in ("sample", "cell", "direction")):
            mid = f"{entry['sample']}_{entry['cell']}_{entry['direction']}"
            measurements[mid] = entry
    return measurements


def get_samples_from_json(json_data):
    """Return sorted list of unique sample IDs from a JSON data block."""
    if not json_data or "data" not in json_data:
        return []
    return sorted({e["sample"] for e in json_data["data"] if "sample" in e})


def create_nomad_json_content(sample_name, measurement_entries, parameters):
    """Serialise per-sample measurements to UTF-8 JSON bytes."""
    payload = {"parameters": parameters, "data": measurement_entries}
    return json.dumps(payload, indent=2).encode("utf-8")


def split_json_by_sample(json_data):
    """Split a multi-sample JV JSON into one content blob per sample.

    Returns:
        {sample_id: {"json_content": bytes, "measurements": [str], "entries": [dict]}}
    """
    result = {}
    if not json_data or "data" not in json_data:
        return result
    parameters = json_data.get("parameters", {})
    for sample_id in get_samples_from_json(json_data):
        entries = [e for e in json_data["data"] if e.get("sample") == sample_id]
        meas_ids = sorted(
            f"{e['sample']}_{e['cell']}_{e['direction']}"
            for e in entries
            if all(k in e for k in ("sample", "cell", "direction"))
        )
        result[sample_id] = {
            "json_content": create_nomad_json_content(sample_id, entries, parameters),
            "measurements": meas_ids,
            "entries": entries,
        }
    return result


# ---------------------------------------------------------------------------
# Upload: look up the target uploads, build one ZIP per upload, PUT it and wait
# ---------------------------------------------------------------------------
ZIP_MIME_TYPE = "application/zip"


def unavailable_files(sample_files_dict, uploaded_files_data, file_read_status=None):
    """[(sample_id, file_name, reason)] for every assigned file whose content is not available
    (still reading, failed, timed out or never loaded). Uploading without them would silently
    leave them out."""
    file_read_status = file_read_status or {}
    missing = []
    for sample_id, file_names in sample_files_dict.items():
        for file_name in file_names:
            data = uploaded_files_data.get(file_name)
            if data is not None and data.get("file_content"):
                continue
            status = file_read_status.get(file_name)
            if data is None:
                reason = "not loaded"
            elif status and status != "done":
                reason = status
            else:
                reason = "no content"
            missing.append((sample_id, file_name, reason))
    return missing


def nomad_file_name(sample_id, file_name, file_data, measurement_type):
    """The name a file gets inside the upload archive."""
    if file_data.get("is_json"):
        return f"{sample_id}.{file_data['name']}"
    base_name = ".".join(file_name.split(".")[:-1])
    if measurement_type == "jv" and file_data.get("epoch_time"):
        base_name = f"{file_data['epoch_time']}_{base_name}"
    return create_nomad_filename(
        sample_id, base_name, measurement_type, get_file_extension(file_name)
    )


def build_archives(sample_files_dict, file_type_dict, uploaded_files_data, upload_id_by_sample):
    """({upload_id: zip bytes}, [sample_id without an upload]) for the assigned files.

    Every assigned file must have its content (check unavailable_files first); a sample whose
    upload could not be found is returned in the second list instead of being dropped."""
    buffers: dict[str, BytesIO] = {}
    no_upload = []
    for sample_id, file_names in sample_files_dict.items():
        if not file_names:
            continue
        upload_id = upload_id_by_sample.get(sample_id)
        if upload_id is None:
            no_upload.append(sample_id)
            continue
        buffer = buffers.setdefault(upload_id, BytesIO())
        for file_name in file_names:
            file_data = uploaded_files_data[file_name]
            measurement_type = file_type_dict.get(sample_id, {}).get(file_name, "hy")
            name = nomad_file_name(sample_id, file_name, file_data, measurement_type)
            with ZipFile(buffer, "a") as archive:
                archive.writestr(name, file_data["file_content"])
    return {upload_id: buffer.getvalue() for upload_id, buffer in buffers.items()}, no_upload


# ---------------------------------------------------------------------------
# Multi-sample JV text files: one file per sample (from the Perseus uploader)
# ---------------------------------------------------------------------------
# The default layout: tab-separated metadata rows (one per curve) with the sample name in
# column 15 ("12_1 ...", key "12_1"), then a curve block whose header row starts with
# "U [V]/Exposure [h]": column 0 is the voltage, column i the curve of metadata row i.
JV_SAMPLE_NAME_COL_1BASED = 15
JV_SAMPLE_KEY_PATTERN = r"^(\d+_\d+)"
JV_CURVE_HEADER = "U [V]/Exposure [h]"

_jv_multi_sample_splitter = None


def register_jv_multi_sample_splitter(splitter_fn):
    """Use splitter_fn(file_name, file_bytes) for "Split selected JV files" instead of
    split_multi_sample_jv_content (None restores the default). It may return
    {name: bytes|str}, [(name, bytes|str)] or [bytes|str] (see normalize_split_result)."""
    global _jv_multi_sample_splitter
    _jv_multi_sample_splitter = splitter_fn


def current_jv_splitter():
    return _jv_multi_sample_splitter or split_multi_sample_jv_content


def split_multi_sample_jv_content(
    file_name,
    file_bytes,
    sample_name_col_1based=JV_SAMPLE_NAME_COL_1BASED,
    sample_key_pattern=JV_SAMPLE_KEY_PATTERN,
):
    """Split a JV text file holding several samples: {"<base>__<key>.jv.txt": bytes}, one
    file per sample key, each with the metadata header, that sample's metadata rows and its
    curve columns. Raises ValueError when the file does not have this layout."""
    lines = file_bytes.decode("utf-8", errors="ignore").splitlines()
    if not lines:
        raise ValueError(f"File is empty: {file_name}")
    curve_start = next(
        (i for i, line in enumerate(lines) if line.startswith(JV_CURVE_HEADER)), None
    )
    if curve_start is None:
        raise ValueError(f"Could not find the curve header row starting with {JV_CURVE_HEADER!r}.")

    metadata_header = lines[0]
    metadata_rows = [line for line in lines[1:curve_start] if line.strip()]
    curve_rows = [line for line in lines[curve_start:] if line.strip()]

    sample_col = sample_name_col_1based - 1
    key_re = re.compile(sample_key_pattern)
    rows_by_sample = defaultdict(list)  # sample key -> 1-based metadata row numbers
    for row_number, row in enumerate(metadata_rows, start=1):
        cols = row.split("\t")
        if sample_col >= len(cols):
            continue
        match = key_re.match(cols[sample_col].strip())
        if match:
            rows_by_sample[match.group(1)].append(row_number)
    if not rows_by_sample:
        raise ValueError(
            f"No sample keys found in metadata column {sample_name_col_1based} "
            f"(pattern {sample_key_pattern!r})."
        )

    base_name = file_name[:-7] if file_name.endswith(".jv.txt") else os.path.splitext(file_name)[0]
    parts = {}
    for sample_key, row_numbers in rows_by_sample.items():
        columns = [0] + row_numbers
        selected_curves = []
        for row in curve_rows:
            cols = row.split("\t")
            if max(columns) >= len(cols):
                raise ValueError(
                    f"Curve row has too few columns for sample {sample_key!r}: needs column "
                    f"{max(columns)}, has {len(cols) - 1}."
                )
            selected_curves.append("\t".join(cols[i] for i in columns))
        out_lines = (
            [metadata_header] + [metadata_rows[i - 1] for i in row_numbers] + [""] + selected_curves
        )
        parts[f"{base_name}__{sample_key}.jv.txt"] = ("\n".join(out_lines) + "\n").encode("utf-8")
    return parts


def _ensure_bytes(content):
    if isinstance(content, (bytes, bytearray)):
        return bytes(content)
    if isinstance(content, str):
        return content.encode("utf-8")
    raise TypeError(f"Unsupported split payload type: {type(content)}")


def normalize_split_result(split_result, original_file_name):
    """[(name, bytes)] from a splitter's result: {name: content}, [(name, content)] or
    [content] (named <base>__split<i><ext>)."""
    if isinstance(split_result, dict):
        return [(str(name), _ensure_bytes(payload)) for name, payload in split_result.items()]
    if isinstance(split_result, (list, tuple)):
        base, ext = os.path.splitext(original_file_name)
        normalized = []
        for index, item in enumerate(split_result, start=1):
            if isinstance(item, (list, tuple)) and len(item) == 2:
                name, payload = item
                normalized.append(
                    (str(name) or f"{base}__split{index}{ext}", _ensure_bytes(payload))
                )
            else:
                normalized.append((f"{base}__split{index}{ext}", _ensure_bytes(item)))
        return normalized
    raise TypeError("A splitter must return a dict, list or tuple.")


def unique_name(name, existing_names):
    """name, or name with __1, __2, ... before its first dot if it is already taken, so a
    type tag such as ".jv.txt" stays whole."""
    if name not in existing_names:
        return name
    base, dot, rest = name.partition(".")
    ext = dot + rest
    index = 1
    while f"{base}__{index}{ext}" in existing_names:
        index += 1
    return f"{base}__{index}{ext}"


def split_files(file_names, uploaded_files_data, splitter=None):
    """Split each named file with the JV splitter.

    Returns (parts, messages): parts maps each split file to [(new key, data dict)] for
    uploaded_files_data, only for files that split into two or more; messages explains each
    file that was not split. Nothing is changed in uploaded_files_data."""
    splitter = splitter or current_jv_splitter()
    taken = set(uploaded_files_data)
    parts, messages = {}, []
    for file_name in file_names:
        data = uploaded_files_data.get(file_name) or {}
        content = data.get("file_content")
        if not content:
            messages.append(f"{file_name}: not loaded yet, try again in a moment.")
            continue
        try:
            pieces = normalize_split_result(splitter(file_name, content), file_name)
        except Exception as exc:  # noqa: BLE001 - a custom splitter may raise anything
            messages.append(f"{file_name}: split failed: {exc}")
            continue
        if len(pieces) <= 1:
            messages.append(f"{file_name}: holds only one sample, not split.")
            continue
        new = []
        for name, payload in pieces:
            key = unique_name(name, taken)
            taken.add(key)
            new.append(
                (
                    key,
                    {
                        "name": key,
                        "is_json": False,
                        "file_content": payload,
                        "epoch_time": data.get("epoch_time"),
                        "source_file": file_name,
                        "is_split_file": True,
                    },
                )
            )
        parts[file_name] = new
    return parts, messages


# ---------------------------------------------------------------------------
# Numbered names that never overwrite (from the Perseus uploader)
# ---------------------------------------------------------------------------
def clean_part(text):
    """text made safe as one name part: no dots, spaces or other separators."""
    return re.sub(r"[^A-Za-z0-9_\-]+", "_", text).strip("_")


def existing_measurements(file_names, sample_id, measurement_type):
    """The file names already attached to sample_id as measurement_type, by the rule of the
    tfsc parser: "<sample>." in front and ".<type>." (or ".<type>" at the end) inside."""
    prefix = f"{sample_id}."
    tag = f".{measurement_type}"
    return [
        name
        for name in file_names
        if name.startswith(prefix) and (f"{tag}." in name.lower() or name.lower().endswith(tag))
    ]


def next_index(existing, sample_id):
    """The next measurement number: above every numbered file and above the file count."""
    numbers = []
    for name in existing:
        middle = name[len(sample_id) + 1 :].split(".")[0]
        match = re.match(r"(\d+)(?:_|$)", middle)
        if match:
            numbers.append(int(match.group(1)))
    return max([len(existing)] + numbers) + 1


def build_numbered_name(sample_id, index, original_name, measurement_type, label=""):
    """<sample>.<n>_<original>[_<label>].<type><ext>.

    The tfsc parser links the file to the sample through the part before the first dot, so
    the rest carries no dots. The label goes last, so a YYYYMMDD_HHMMSS already in the
    original name is still the first date the JV parser finds."""
    base, ext = os.path.splitext(original_name)
    if base.lower().endswith(f".{measurement_type}"):  # "x.jv.txt": the type is added below
        base = base[: -len(measurement_type) - 1]
    middle = "_".join(part for part in (str(index), clean_part(base), clean_part(label)) if part)
    return f"{sample_id}.{middle}.{measurement_type}{ext}"


def original_name_for(file_key, file_data, sample_id):
    """The name to build the new name from: the file's own name, or for a sample's part of
    a multi-sample JSON the part name without the "<sample>." in front."""
    if file_data.get("is_json"):
        name = file_data.get("name", file_key)
        return name[len(sample_id) + 1 :] if name.startswith(f"{sample_id}.") else name
    return file_key


def plan_uploads(assignments, existing_files, label="", numbered=None):
    """The new name of every assigned file, checked against the files already there.

    assignments: [{"sample_id", "file_key", "original", "type", "fixed_name"}]; fixed_name
    is the HySprint name, used when numbered is False.
    existing_files: {sample_id: file names already in that sample's upload}.

    Numbered names continue after the sample's existing measurements of that type and skip
    a name that is taken. A fixed name that is taken is not uploaded: the row gets "skip"
    with the reason, because the upload would replace the earlier file."""
    numbered = NUMBERED_NAMES if numbered is None else numbered
    taken, before, rows = {}, {}, []
    for item in assignments:
        sample_id, mtype = item["sample_id"], item["type"]
        files = existing_files[sample_id]
        key = (sample_id, mtype)
        if key not in taken:
            taken[key] = existing_measurements(files, sample_id, mtype)
            before[key] = len(taken[key])
        row = {**item, "existing_before": before[key], "index": None, "skip": None}
        if numbered:
            index = next_index(taken[key], sample_id)
            name = build_numbered_name(sample_id, index, item["original"], mtype, label)
            while name in files or name in taken[key]:
                index += 1
                name = build_numbered_name(sample_id, index, item["original"], mtype, label)
            row["index"] = index
        else:
            name = item["fixed_name"]
            if name in files or any(r["new_name"] == name for r in rows):
                row["skip"] = "a file with this name is already in the upload"
        row["new_name"] = name
        if not row["skip"]:
            taken[key].append(name)
        rows.append(row)
    return rows


def raw_file_names(paths):
    """Base names of an upload's raw files, without the .archive.json files NOMAD parsers
    write next to them."""
    return [os.path.basename(p) for p in paths if not p.endswith(".archive.json")]


def resolve_targets(sample_ids, upload_ids_by_sample, find_folder, list_api_files, write_mode=None):
    """Where each sample's files go: {sample_id: target}.

    A target is {"upload_id", "mode": "folder"|"api", "folder", "files"} or, when the files
    cannot go anywhere, {"error", "short"} (plus "upload_id" when known):
    - the sample must be in exactly one upload (upload_ids_by_sample: {sample_id: [ids]});
    - mode "folder" when find_folder(upload_id) gives a folder this user can write to, else
      "api" (write_mode "folder" or "api" forces one; "folder" without a writable folder is
      an error);
    - "files" are the names already in the upload (folder listing or list_api_files).
    Each upload is listed once."""
    write_mode = (write_mode or UPLOAD_WRITE).strip().lower()
    by_upload, targets = {}, {}
    for sample_id in sample_ids:
        upload_ids = upload_ids_by_sample.get(sample_id) or []
        if len(upload_ids) != 1:
            if not upload_ids:
                targets[sample_id] = {"error": "no NOMAD entry found", "short": "not in NOMAD"}
            else:
                targets[sample_id] = {
                    "error": (
                        f"sample found in {len(upload_ids)} uploads ({', '.join(upload_ids)}),"
                        " expected 1 - ask a data steward to remove the duplicate"
                    ),
                    "short": "sample not unique in NOMAD",
                }
            continue
        upload_id = upload_ids[0]
        if upload_id not in by_upload:
            by_upload[upload_id] = _upload_target(
                upload_id, find_folder, list_api_files, write_mode
            )
        targets[sample_id] = dict(by_upload[upload_id])
    return targets


def _upload_target(upload_id, find_folder, list_api_files, write_mode):
    folder = None if write_mode == "api" else find_folder(upload_id)
    if folder and not os.access(folder, os.W_OK):
        folder = None
    if folder:
        files = []
        for _root, _dirs, names in os.walk(folder):
            files.extend(names)
        return {
            "upload_id": upload_id,
            "mode": "folder",
            "folder": folder,
            "files": raw_file_names(files),
        }
    if write_mode == "folder":
        return {
            "upload_id": upload_id,
            "error": (
                f"upload {upload_id} is not mounted with write access here - check that you "
                "may edit it, then restart the tool"
            ),
            "short": "no write access",
        }
    try:
        files = raw_file_names(list_api_files(upload_id))
    except Exception as exc:  # noqa: BLE001 - shown to the user per sample
        return {
            "upload_id": upload_id,
            "error": f"could not list the files of upload {upload_id}: {exc}",
            "short": "upload not readable",
        }
    return {"upload_id": upload_id, "mode": "api", "folder": None, "files": files}


def count_label(sample_id, target, types=None):
    """ " · 2 JV, 1 MPP" for a sample button, or " · ? (<reason>)"."""
    if "files" not in target:
        return f" · ? ({target.get('short', 'unknown')})"
    types = list(types or UPLOAD_TYPES)
    return " · " + ", ".join(
        f"{len(existing_measurements(target['files'], sample_id, t))} {t.upper()}" for t in types
    )


def write_planned_files(plan, contents, targets, put_archive):
    """Write the planned files into their uploads.

    plan: rows from plan_uploads (rows with "skip" are left out); contents: {file_key:
    bytes}; targets: from resolve_targets; put_archive(upload_id, zip_bytes) sends one zip to
    an upload through the API.

    A file goes into a mounted folder with mode "xb", which never replaces a file; all API
    files of one upload go as one zip. Returns (written rows, [(row, reason)] not written,
    {upload_id: mode} of the uploads that received files)."""
    written, failed, touched = [], [], {}
    api_rows = defaultdict(list)
    for row in plan:
        if row.get("skip"):
            continue
        target = targets[row["sample_id"]]
        content = contents.get(row["file_key"])
        if not content:
            failed.append((row, "file content not loaded"))
            continue
        if target["mode"] == "api":
            api_rows[target["upload_id"]].append((row, content))
            continue
        try:
            with open(os.path.join(target["folder"], row["new_name"]), "xb") as handle:
                handle.write(content)
        except FileExistsError:
            failed.append((row, "a file with this name appeared meanwhile, preview again"))
            continue
        except OSError as exc:
            failed.append((row, f"could not write: {exc}"))
            continue
        written.append(row)
        touched[target["upload_id"]] = "folder"
    for upload_id, items in api_rows.items():
        buffer = BytesIO()
        with ZipFile(buffer, "w") as archive:
            for row, content in items:
                archive.writestr(row["new_name"], content)
        try:
            put_archive(upload_id, buffer.getvalue())
        except Exception as exc:  # noqa: BLE001 - reported per file
            failed.extend((row, f"upload {upload_id} refused the files: {exc}") for row, _ in items)
            continue
        written.extend(row for row, _ in items)
        touched[upload_id] = "api"
    return written, failed, touched


def wait_for_processing(
    get_progress,
    timeout=PROCESS_TIMEOUT_S,
    poll=PROCESS_POLL_S,
    on_status=None,
    sleep=time.sleep,
    clock=time.monotonic,
):
    """Poll get_progress() (api_calls.upload_progress) until the upload stops processing.

    on_status(elapsed_s, progress, error) is called after each poll; a failed poll passes
    the error and is retried. Returns the last progress, or None after `timeout` seconds."""
    start = clock()
    while clock() - start < timeout:
        sleep(poll)
        elapsed = int(clock() - start)
        try:
            progress = get_progress()
        except Exception as exc:  # noqa: BLE001 - a network hiccup is retried
            if on_status:
                on_status(elapsed, None, exc)
            continue
        if on_status:
            on_status(elapsed, progress, None)
        if not progress["running"]:
            return progress
    return None
