"""File_Uploader features merged from the Perseus uploader: types per schema, numbered names
that never overwrite, where files go (mounted folder or API), the processing wait and the
multi-sample JV split. Everything here is widget-free and never hits the network."""

import io
import os
import zipfile

import pytest
from data_manager import (
    build_numbered_name,
    clean_part,
    count_label,
    default_type,
    existing_measurements,
    named_type,
    next_index,
    normalize_split_result,
    original_name_for,
    plan_uploads,
    raw_file_names,
    register_jv_multi_sample_splitter,
    resolve_targets,
    split_files,
    split_multi_sample_jv_content,
    unique_name,
    upload_profile,
    wait_for_processing,
    write_planned_files,
)

PERSEUS_TYPES = ["jv", "mpp"]


# ---------------------------------------------------------------------------
# Types per schema
# ---------------------------------------------------------------------------
def test_perseus_offers_only_the_types_its_parser_reads():
    assert upload_profile("tfsc_general") == (["jv", "mpp"], "jv", True)
    assert upload_profile("tfsc_general", "jv, MPP ,eqe") == (["jv", "mpp", "eqe"], "jv", True)
    types, fallback, numbered = upload_profile("hysprint")
    assert "hy" in types and "mppt" in types and fallback == "hy" and not numbered


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("S1_MPPT.csv", "mpp"),
        ("S1_mpp-tracking.csv", "mpp"),
        ("MPPtracking_S3.txt", "mpp"),
        ("S1_jv.txt", "jv"),
        ("S1_scan.txt", None),
    ],
)
def test_perseus_type_from_the_name(name, expected):
    assert named_type(name, PERSEUS_TYPES) == expected


def test_perseus_files_of_unknown_type_start_as_jv():
    assert default_type("S1_scan.txt", None, PERSEUS_TYPES, "jv") == "jv"
    assert default_type("S1_scan.txt", b"V_oc\tFill Factor", PERSEUS_TYPES, "jv") == "jv"
    assert default_type("S1_scan_mpp.txt", b"V_oc\tFill Factor", PERSEUS_TYPES, "jv") == "mpp"


# ---------------------------------------------------------------------------
# Numbered names
# ---------------------------------------------------------------------------
def test_clean_part_removes_dots_and_separators():
    assert clean_part("run 1.final (b)") == "run_1_final_b"
    assert clean_part("..x..") == "x"


def test_existing_measurements_follow_the_parser_rule():
    files = [
        "PERS_1_1_C-1.1_a.jv.txt",
        "PERS_1_1_C-1.2_b.JV.txt",
        "PERS_1_1_C-1.1_m.mpp.csv",
        "PERS_1_1_C-1.x.jv",
        "PERS_1_1_C-10.1_a.jv.txt",
        "PERS_1_1_C-1.xlsx",
    ]
    assert existing_measurements(files, "PERS_1_1_C-1", "jv") == [
        "PERS_1_1_C-1.1_a.jv.txt",
        "PERS_1_1_C-1.2_b.JV.txt",
        "PERS_1_1_C-1.x.jv",
    ]
    assert existing_measurements(files, "PERS_1_1_C-1", "mpp") == ["PERS_1_1_C-1.1_m.mpp.csv"]


def test_next_index_is_above_every_number_and_the_count():
    assert next_index([], "S") == 1
    assert next_index(["S.1_a.jv.txt", "S.7_b.jv.txt"], "S") == 8
    # unnumbered files (uploaded before numbering) still count
    assert next_index(["S.a.jv.txt", "S.b.jv.txt", "S.c.jv.txt"], "S") == 4


def test_build_numbered_name():
    assert build_numbered_name("S", 3, "cell 1.final.txt", "jv") == "S.3_cell_1_final.jv.txt"
    assert build_numbered_name("S", 1, "x.jv.txt", "jv", "t500h") == "S.1_x_t500h.jv.txt"
    assert build_numbered_name("S", 2, "track.csv", "mpp", "") == "S.2_track.mpp.csv"


def test_a_part_of_a_multi_sample_json_is_named_without_its_sample_prefix():
    data = {"is_json": True, "name": "S1.S1-scan.jv.json"}
    assert original_name_for("S1", data, "S1") == "S1-scan.jv.json"
    assert original_name_for("a.txt", {"is_json": False}, "S1") == "a.txt"


def _item(sample_id, key, mtype="jv", fixed=None):
    return {
        "sample_id": sample_id,
        "file_key": key,
        "original": key,
        "type": mtype,
        "fixed_name": fixed or f"{sample_id}.{key}",
    }


def test_numbered_plan_continues_after_existing_measurements():
    existing = {"S1": ["S1.1_old.jv.txt", "S1.2_old.jv.txt", "S1.1_m.mpp.csv"], "S2": []}
    rows = plan_uploads(
        [
            _item("S1", "a.txt"),
            _item("S1", "b.txt"),
            _item("S1", "t.csv", "mpp"),
            _item("S2", "a.txt"),
        ],
        existing,
        label="t0",
        numbered=True,
    )
    assert [r["new_name"] for r in rows] == [
        "S1.3_a_t0.jv.txt",
        "S1.4_b_t0.jv.txt",
        "S1.2_t_t0.mpp.csv",
        "S2.1_a_t0.jv.txt",
    ]
    assert [r["existing_before"] for r in rows] == [2, 2, 1, 0]
    assert not any(r["skip"] for r in rows)


def test_numbered_plan_never_reuses_a_name_that_is_taken():
    # a file of another type that happens to carry the next name
    existing = {"S1": ["S1.1_a.jv.txt.bak", "S1.1_a.jv.txt"]}
    rows = plan_uploads([_item("S1", "a.txt")], existing, numbered=True)
    assert rows[0]["new_name"] not in existing["S1"]


def test_a_fixed_name_that_is_taken_is_not_uploaded():
    existing = {"S1": ["S1.a.jv.txt"]}
    rows = plan_uploads(
        [
            _item("S1", "a", fixed="S1.a.jv.txt"),
            _item("S1", "b", fixed="S1.b.jv.txt"),
            _item("S1", "b2", fixed="S1.b.jv.txt"),
        ],
        existing,
        numbered=False,
    )
    assert [bool(r["skip"]) for r in rows] == [True, False, True]


# ---------------------------------------------------------------------------
# Where the files go
# ---------------------------------------------------------------------------
def test_a_sample_must_be_in_exactly_one_upload():
    targets = resolve_targets(
        ["S0", "S2"],
        {"S0": [], "S2": ["u1", "u2"]},
        lambda u: None,
        lambda u: [],
        "auto",
    )
    assert targets["S0"]["short"] == "not in NOMAD"
    assert "2 uploads" in targets["S2"]["error"] and "files" not in targets["S2"]


def test_a_writable_mounted_upload_is_written_directly(tmp_path):
    folder = tmp_path / "batch-u1"
    (folder / "sub").mkdir(parents=True)
    (folder / "S1.1_a.jv.txt").write_text("x")
    (folder / "sub" / "S1.2_b.jv.txt").write_text("x")
    (folder / "S1.1_a.jv.txt.archive.json").write_text("{}")
    api_calls = []
    targets = resolve_targets(
        ["S1", "S2"],
        {"S1": ["u1"], "S2": ["u1"]},
        lambda u: str(folder),
        lambda u: api_calls.append(u) or [],
        "auto",
    )
    assert targets["S1"]["mode"] == "folder" and targets["S1"]["folder"] == str(folder)
    assert sorted(targets["S1"]["files"]) == ["S1.1_a.jv.txt", "S1.2_b.jv.txt"]
    assert targets["S2"]["files"] == targets["S1"]["files"]
    assert api_calls == []


def test_without_a_mounted_upload_the_api_is_used_and_listed_once():
    listed = []

    def list_api(upload_id):
        listed.append(upload_id)
        return ["S1.1_a.jv.txt", "data/S1.1_a.jv.txt.archive.json"]

    targets = resolve_targets(
        ["S1", "S2"], {"S1": ["u1"], "S2": ["u1"]}, lambda u: None, list_api, "auto"
    )
    assert targets["S1"]["mode"] == "api" and targets["S1"]["files"] == ["S1.1_a.jv.txt"]
    assert listed == ["u1"]


def test_write_mode_can_force_the_api_or_the_folder(tmp_path):
    forced_api = resolve_targets(["S1"], {"S1": ["u1"]}, lambda u: str(tmp_path), list, "api")
    assert forced_api["S1"]["mode"] == "api"
    no_folder = resolve_targets(["S1"], {"S1": ["u1"]}, lambda u: None, list, "folder")
    assert no_folder["S1"]["short"] == "no write access"


def test_an_unreadable_upload_is_reported_per_sample():
    def fail(upload_id):
        raise RuntimeError("403")

    targets = resolve_targets(["S1"], {"S1": ["u1"]}, lambda u: None, fail, "auto")
    assert "403" in targets["S1"]["error"]
    assert count_label("S1", targets["S1"]) == " · ? (upload not readable)"


def test_count_label_counts_each_type():
    target = {"files": ["S1.1_a.jv.txt", "S1.2_b.jv.txt", "S1.1_m.mpp.csv"]}
    assert count_label("S1", target, PERSEUS_TYPES) == " · 2 JV, 1 MPP"


def test_raw_file_names_drop_parser_archives_and_folders():
    assert raw_file_names(["a/b.jv.txt", "c.archive.json", "d.xlsx"]) == ["b.jv.txt", "d.xlsx"]


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------
def _row(sample_id, key, name, skip=None):
    return {"sample_id": sample_id, "file_key": key, "new_name": name, "skip": skip}


def test_files_are_written_into_the_folder_and_never_replace_one(tmp_path):
    (tmp_path / "S1.2_b.jv.txt").write_bytes(b"old")
    targets = {"S1": {"upload_id": "u1", "mode": "folder", "folder": str(tmp_path)}}
    plan = [
        _row("S1", "a", "S1.1_a.jv.txt"),
        _row("S1", "b", "S1.2_b.jv.txt"),
        _row("S1", "c", "S1.3_c.jv.txt", skip="taken"),
        _row("S1", "d", "S1.4_d.jv.txt"),
    ]
    written, failed, touched = write_planned_files(
        plan, {"a": b"A", "b": b"B", "c": b"C"}, targets, put_archive=None
    )
    assert [r["file_key"] for r in written] == ["a"]
    assert (tmp_path / "S1.1_a.jv.txt").read_bytes() == b"A"
    assert (tmp_path / "S1.2_b.jv.txt").read_bytes() == b"old"
    assert not (tmp_path / "S1.3_c.jv.txt").exists()
    assert [(r["file_key"], "meanwhile" in why or "not loaded" in why) for r, why in failed] == [
        ("b", True),
        ("d", True),
    ]
    assert touched == {"u1": "folder"}


def test_api_files_go_as_one_zip_per_upload():
    targets = {
        "S1": {"upload_id": "u1", "mode": "api"},
        "S2": {"upload_id": "u1", "mode": "api"},
        "S3": {"upload_id": "u2", "mode": "api"},
    }
    sent = {}

    def put_archive(upload_id, data):
        if upload_id == "u2":
            raise RuntimeError("403 Forbidden")
        sent[upload_id] = data

    plan = [_row("S1", "a", "S1.1_a.jv.txt"), _row("S2", "b", "S2.1_b.jv.txt")]
    plan.append(_row("S3", "c", "S3.1_c.jv.txt"))
    written, failed, touched = write_planned_files(
        plan, {"a": b"A", "b": b"B", "c": b"C"}, targets, put_archive
    )
    with zipfile.ZipFile(io.BytesIO(sent["u1"])) as archive:
        assert sorted(archive.namelist()) == ["S1.1_a.jv.txt", "S2.1_b.jv.txt"]
        assert archive.read("S2.1_b.jv.txt") == b"B"
    assert [r["file_key"] for r in written] == ["a", "b"]
    assert [(r["file_key"], "403" in why) for r, why in failed] == [("c", True)]
    assert touched == {"u1": "api"}


# ---------------------------------------------------------------------------
# Waiting for processing
# ---------------------------------------------------------------------------
class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


def test_wait_reports_each_poll_and_retries_a_failed_one():
    clock = _Clock()
    answers = [RuntimeError("502"), {"running": True}, {"running": False, "status": "SUCCESS"}]

    def progress():
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    seen = []
    result = wait_for_processing(
        progress,
        timeout=60,
        poll=3,
        on_status=lambda t, p, e: seen.append((t, bool(p), bool(e))),
        sleep=clock.sleep,
        clock=clock,
    )
    assert result == {"running": False, "status": "SUCCESS"}
    assert seen == [(3, False, True), (6, True, False), (9, True, False)]


def test_wait_gives_up_after_the_timeout():
    clock = _Clock()
    result = wait_for_processing(
        lambda: {"running": True}, timeout=10, poll=3, sleep=clock.sleep, clock=clock
    )
    assert result is None and clock.now >= 10


# ---------------------------------------------------------------------------
# Multi-sample JV split
# ---------------------------------------------------------------------------
def _multi_sample_jv():
    def meta(name, value):
        cols = [f"m{i}" for i in range(14)] + [name, value]
        return "\t".join(cols)

    lines = [
        "\t".join(f"h{i}" for i in range(16)),
        meta("12_1 front", "a"),
        meta("12_2 front", "b"),
        meta("12_1 back", "c"),
        meta("no key", "d"),
        "",
        "U [V]/Exposure [h]\tc1\tc2\tc3\tc4",
        "0.0\t1\t2\t3\t4",
        "0.1\t5\t6\t7\t8",
    ]
    return ("\n".join(lines) + "\n").encode()


def test_a_multi_sample_jv_file_splits_into_one_file_per_sample():
    parts = split_multi_sample_jv_content("run.jv.txt", _multi_sample_jv())
    assert sorted(parts) == ["run__12_1.jv.txt", "run__12_2.jv.txt"]
    lines = parts["run__12_1.jv.txt"].decode().splitlines()
    assert lines[0].startswith("h0\t")
    assert [line.split("\t")[14] for line in lines[1:3]] == ["12_1 front", "12_1 back"]
    assert lines[3] == ""
    assert lines[4:] == ["U [V]/Exposure [h]\tc1\tc3", "0.0\t1\t3", "0.1\t5\t7"]
    assert parts["run__12_2.jv.txt"].decode().splitlines()[-1] == "0.1\t6"


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"", "empty"),
        (b"a\tb\n1\t2\n", "curve header"),
        (b"h\nx\nU [V]/Exposure [h]\t1\n", "No sample keys"),
    ],
)
def test_a_file_without_the_layout_is_refused(content, message):
    with pytest.raises(ValueError, match=message):
        split_multi_sample_jv_content("x.txt", content)


def test_split_results_of_custom_splitters_are_normalized():
    assert normalize_split_result({"a.txt": "x"}, "f.txt") == [("a.txt", b"x")]
    assert normalize_split_result([("a.txt", b"x"), b"y"], "f.txt") == [
        ("a.txt", b"x"),
        ("f__split2.txt", b"y"),
    ]
    with pytest.raises(TypeError):
        normalize_split_result("nope", "f.txt")


def test_unique_name():
    assert unique_name("a.txt", set()) == "a.txt"
    assert unique_name("a.txt", {"a.txt", "a__1.txt"}) == "a__2.txt"


def test_split_files_replaces_only_files_that_split():
    data = {
        "run.jv.txt": {"file_content": _multi_sample_jv(), "epoch_time": 5},
        "single.txt": {"file_content": b"x"},
        "loading.txt": {"file_content": None},
        "run__12_1.jv.txt": {"file_content": b"taken"},
    }
    parts, messages = split_files(
        ["run.jv.txt", "single.txt", "loading.txt"],
        data,
        splitter=lambda name, content: (
            split_multi_sample_jv_content(name, content)
            if name == "run.jv.txt"
            else {name: content}
        ),
    )
    assert list(parts) == ["run.jv.txt"]
    keys = [key for key, _ in parts["run.jv.txt"]]
    assert keys == ["run__12_1__1.jv.txt", "run__12_2.jv.txt"]
    new = dict(parts["run.jv.txt"])["run__12_2.jv.txt"]
    assert new["is_split_file"] and new["source_file"] == "run.jv.txt" and new["epoch_time"] == 5
    assert any("single.txt" in m and "one sample" in m for m in messages)
    assert any("loading.txt" in m and "not loaded" in m for m in messages)


def test_a_registered_splitter_replaces_the_default():
    register_jv_multi_sample_splitter(lambda name, content: [b"1", b"2"])
    try:
        parts, _ = split_files(["f.txt"], {"f.txt": {"file_content": b"x"}})
    finally:
        register_jv_multi_sample_splitter(None)
    assert [key for key, _ in parts["f.txt"]] == ["f__split1.txt", "f__split2.txt"]


def test_mounted_folder_check_needs_write_access(tmp_path):
    folder = tmp_path / "u1"
    folder.mkdir()
    os.chmod(folder, 0o555)
    try:
        if os.access(folder, os.W_OK):  # running as root
            pytest.skip("root can write everywhere")
        targets = resolve_targets(["S1"], {"S1": ["u1"]}, lambda u: str(folder), list, "auto")
        assert targets["S1"]["mode"] == "api"
    finally:
        os.chmod(folder, 0o755)
