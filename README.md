# Scene Exchange Suite (release candidate 0.2)

Small 3D scenes with answers known in advance, used to find out what a glTF or OpenUSD conversion loses, changes or keeps.

Most existing tests compare a new export with an older export. This suite compares it with values written by hand or worked out from plain maths, so a long standing fault shows up too.

## What it does

1. Builds 54 tiny scenes in Blender and checks that Blender itself shows the expected values (the control).
2. Exports each one and reads the file with a separate reader (NumPy for glTF, OpenUSD for USD). A wrong value here is an exporter fault.
3. Imports 47 files written by hand, with no exporter involved. A wrong value here is an importer fault.
4. Converts the same 47 files with a second application, Adobe's USD-Fileformat-plugins, glTF to USD and USD to glTF.
5. Records any warning, runs the Khronos and OpenUSD validators, and sorts each failure: announced, documented, a limit of the format or app, or undocumented.

## Run it

    pip install usd-core numpy pytest
    npm install --prefix validator gltf-validator
    pytest test_suite.py                                   # no Blender needed, about a second
    GLTF_VALIDATOR_DIR=validator python run.py out --blender /path/to/blender
    python summarize.py out                                # fails if a loss has no entry in findings.csv

Two Blender versions take about 50 seconds on four cores. `--only name` runs part of it. `repro/` holds four short scripts for single faults.

### Second application

    bash build_adobe.sh adobe /path/to/micromamba          # Linux, about 3 GB
    python run.py out --blender /path/to/blender --adobe adobe

The plugins are free under the Apache 2.0 licence and are not part of this package. The script fetches and builds a fixed version. Only their glTF part is built. The FBX part needs Autodesk's own kit and is left off.

## Files

`cases_export.py` Blender scenes and expected values. `refs.py` hand written glTF and USD files. `read_gltf.py`, `read_usd.py`, `dump_blender.py` the three readers. `common.py` the comparison. `convert_adobe.py`, `build_adobe.sh` the second application. `findings.csv` every known loss, with its cause, public report and tested workaround. `results/` the run behind REPORT.md.

## Limits

Two applications so far, both on Linux. Scenes are chosen to probe single features, so the counts say nothing about how often a loss happens in real work. Light strength in the file itself is not judged, only after a full round trip.

## Licence

The code is under the [MIT licence](LICENSE). The scenes are in the public domain under [CC0 1.0](LICENSE-SCENES): that covers `cases_export.py`, `refs.py` and every file they write. Take the scenes into your own tests freely.

Blender (GPL) and Adobe's plugins (Apache 2.0) are separate programs and are not part of this package.

## How this was made

Designed, written and run by Claude (Anthropic) for Christian Lunsford's independent lab, December 30, 2026. The findings have not yet been reviewed by a person who maintains these tools.
