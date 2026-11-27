# File Uploader: user manual

## What the app is for

Add measurement files to the samples of one or more batches in NOMAD. You pick the batches,
choose the files from your computer, assign them to samples, check the measurement type of each
file, preview the new names and upload. The app renames every file to the NOMAD convention, so
you do not have to rename them by hand, and it never overwrites a measurement that is already
there.

## Before you start

You need write access to the uploads of the samples. The upload is **not reversible**: files that
have been uploaded and processed can only be removed in NOMAD itself.

## Step by step

1. **Select the batches.** Type in *Search Batch* to narrow the list. Ctrl- or Shift-click to
   select several batches; selected batches stay in the list while you search, so you can pick
   them across several searches. Click *Load Data*. Select all batches before loading: loading
   again clears the file assignments.
   - Each batch gets a header with its number of samples. A sample that is in several selected
     batches (a batch and its sub-batch) is listed once, under the first; the header says how
     many were already listed above.
   - Each sample is one button, `sample id [description] · 2 JV, 1 MPP`: the counts are the
     measurements already attached to the sample. `?` and a reason instead of counts means files
     cannot go to this sample (for example "sample not unique in NOMAD").
2. **Choose the files.** Click *Click to add files* and select your measurement files (several
   at once). They are read in the background; a status line shows files that are still being
   read, or that failed or timed out. A new selection replaces the file list; files you have
   already assigned to a sample stay assigned.
   - A `.json` file in the JV-scan format is split by sample: each sample in it becomes one file.
   - **A JV text file holding several samples** can be split as well: select it in the *Files*
     list, tick *Selected JV files contain multiple samples* and click *Split selected JV
     files*. Each sample becomes one file `<file>__<key>.jv.txt` in the list; assign them as
     usual. The split expects the sample name in metadata column 15 and keys such as `12_1`,
     `12_2`. A file with only one sample is left as it is.
3. **Assign files to samples.**
   - Select one or more files in the *Files* list and click a sample button: the sample's panel
     opens and the files are added to it. Or open the panel first and use *Add Files* for the
     files selected in the list. *Remove* takes selected files out of the sample again.
   - A sample button turns darker gray once its panel has been opened.
   - *Auto-match files to samples by number* assigns every unassigned file to the sample whose ID
     ends with the number in the file name (`S8.txt` and `S8_1.txt` go to a sample ending in 8;
     a number after a leading `S` is preferred, otherwise the last number in the name is used).
     Files without a number, with no matching sample, or matching several samples, are left for
     you and the reason is printed. *Reset all assignments* returns all files to the list; it
     does not change anything already uploaded.
4. **Check the file types.** Each assigned file has a dropdown with its measurement type, which
   decides how NOMAD reads the file. *Override all types* sets one type for all files at once.
   Change single files with their dropdown.
   - **Perseus:** the types are `jv` and `mpp`, the ones Perseus reads. A file with `mpp` anywhere
     in its name (`MPPT`, `mpp-tracking`) starts as `mpp`, every other file as `jv`.
   - **HySprint:** the app proposes the type from the file name (a whole word of the name such as
     `jv`, `eqe`, `mppt`, `sem`, `xrd`, `abspl`, `nmr`, `trpl`, `trspv`, `pli`, or the
     photoelectron types `xps`, `nups`, `he-ups`, `cfsys`, which are all stored as `pes`) and, if
     the name gives no hint, from the first lines of the file for some formats. If nothing is
     recognised the type is `hy` (generic).
5. **Label (optional).** Text in *Label* is added to every file name of this upload, for example
   `t500h` for a measurement after 500 hours (Perseus).
6. **Preview.** Click *Preview upload*. Nothing is written yet.
   - The app checks that every assigned file has been read completely; if not, it lists the
     files (wait and preview again, or unassign them).
   - A table shows every file with its new name, its number and how many measurements of that
     type the sample already has, and whether it goes into the mounted upload folder or through
     the API.
   - Files that cannot be uploaded are shown in red with the reason: the sample has no NOMAD
     entry, it is in several uploads, the upload is not readable, or (HySprint) a file with the
     same name is already there.
7. **Confirm or cancel.** *Confirm: write files and process (not reversible)* writes the files
   and asks NOMAD to process them; *Cancel* writes nothing.
   - A status line per upload shows how many entries are done. At the end the app reports, per
     upload, the entries that succeeded and failed, and lists the files of failed entries.
   - The app stops waiting after 30 minutes; NOMAD carries on, and the message lists the entries
     not finished yet. If NOMAD refuses to process because the upload is still busy, the files are
     saved: reprocess the upload from its NOMAD page later.
   - Written files are taken off their samples, so clicking again cannot upload them twice. Files
     that were not written stay assigned. The counts on the sample buttons are updated.

## How files are named

- **Perseus:** `<sample id>.<n>_<original name>[_<label>].<type>.<extension>`, for example
  `PERS_7_1_C-3.4_run_1_t500h.jv.txt`. `<n>` continues after the sample's existing measurements
  of that type, so a new file never replaces an earlier one. Dots and spaces in the original name
  become `_` (NOMAD links the file to the sample by the part before the first dot). For outdoor JV
  files a date written as YYYYMMDD_HHMMSS in the original name or the label is read as the
  measurement time; the original name wins if both have one.
- **HySprint:** `<sample id>.<original name>.<type>.<extension>`, for example
  `DG_MMB_24_0_C-19.my_scan.jv.txt`. For JV files the time the file was last modified (as seconds
  since 1970) is put in front of the original name, so that two files with the same name stay
  apart. A file whose name is already in the upload is not uploaded again.

## How files reach NOMAD

Inside a NOMAD tool (NORTH) the app writes the files directly into the sample's upload folder
when that upload is mounted and you may edit it. Otherwise, for example when you run the app on
your own computer, it sends them through the NOMAD API, one zip per upload. The preview says which
way each file goes.

## Known limits

- The batch list, the file chooser and the upload depend on your browser; the file chooser
  starts in the folder the browser chooses.
- Large files take a while to read; a file that does not settle within 30 seconds is marked as
  failed.
- An upload created or shared with you after the tool was started is not mounted yet; such files
  go through the API, or restart the tool.

## Contact

Questions and problems: open an issue on
[nomad-pv-analysis-apps](https://github.com/nomad-hzb/nomad-pv-analysis-apps/issues), or ask a
Data Steward.
