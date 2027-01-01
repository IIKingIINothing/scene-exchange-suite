# Scene Exchange Suite (release candidate 0.7)

Small 3D scenes with answers known in advance, used to find out what a glTF or OpenUSD conversion loses, changes or keeps.

**Correction in 0.7:** earlier releases said that three export options repair all 37 Blender models that we tested. Five still lose something, and a sixth looks different. Materials that mix several shaders, such as leaves, grass and glass, need a look after every export. REPORT.md says how the mistake happened.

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
    python summarize.py out                                # fails if a loss has no entry in findings.csv, or an entry no longer fails
    python check_numbers.py results                        # recomputes the paper's counts from the stored results

Two Blender versions take about 50 seconds on four cores. `--only name` runs part of it. `--every-line` stores all that the console says, where the normal run keeps lines with a word such as warning or error. `repro/` holds short scripts for single faults and for the remedies.

### Your own converter

Any converter that runs from a command line can be tested without new code. Give a name, the format it reads, the ending of the file it writes, and the command:

    python run.py out --converter "mytool:usd:glb=mytool {in} -o {out}"
    python summarize.py out

The 47 hand written files go through it and the same readers judge the result. Repeat the option for a second direction. `summarize.py` lists every loss that `findings.csv` does not explain yet. To record one, add a line whose `side` is the converter's name in small letters.

### Second application

    bash build_adobe.sh adobe /path/to/micromamba          # Linux, about 3 GB
    python run.py out --blender /path/to/blender --adobe adobe

The plugins are free under the Apache 2.0 licence and are not part of this package. The script fetches and builds a fixed version. Only their glTF part is built. The FBX part needs Autodesk's own kit and is left off.

### Public files

    python real/fetch_polyhaven.py ph 40                   # CC0 models, picked at random with a fixed seed
    python real/make_list.py ph KHRONOS_CLONE USDWG_CLONE list.csv
    python real/run_real.py list.csv out_real --blender /path/to/blender --adobe adobe
    python real/analyse.py out_real/real_facts.csv out_real
    python real/causes.py out_causes --blender /path/to/blender --adobe adobe
    python real/causes_public.py list.csv out_mtlx --adobe adobe        # the Poly Haven USD files again, with MaterialX taken out
    python real/validate_public.py list.csv out_val [--converted out_real]   # the Khronos validator on every glTF file
    python real/causes_rotation.py list.csv --blender /path/to/blender   # why three rotations differ between keys
    python real/glow.py list.csv out_real out_glow          # which files gain a glow, material by material
    python real/options.py list.csv out_options --blender /path/to/blender   # each export option alone and combined
    python real/render_check.py list.csv out_renders --blender /path/to/blender   # source and glTF copy as pictures, needs Pillow

Clone [glTF-Sample-Assets](https://github.com/KhronosGroup/glTF-Sample-Assets) at `6927e3f7` and the [USD Working Group assets](https://github.com/usd-wg/assets) at `091bb5c6` for the same files. The main run takes 19 to 24 minutes on four cores. `make_list.py` now lists one file more than the 287 in the results, Khronos' test of non-English file names, which was left out of the counted run and passes in both applications. The files themselves are not in this package. Each keeps its own licence, listed with its credit in `results/real_files.csv`.

## Files

`cases_export.py` Blender scenes and expected values. `refs.py` hand written glTF and USD files. `read_gltf.py`, `read_usd.py`, `dump_blender.py` the three readers. `common.py` the comparison. `convert_adobe.py`, `build_adobe.sh` the second application. `findings.csv` every known loss, with its cause, public report and tested workaround. `return_trips.py` faults that a return trip hides. `check_numbers.py` the paper's counts. `real/` the public files. `results/` the runs behind REPORT.md.

## Limits

Two applications so far, both on Linux. Scenes are chosen to probe single features, so their counts say nothing about how often a loss happens in real work. The public files give rates for three collections only. Light strength in the file itself is not judged with known answers, only after a full round trip. The comparison reads values, so a look at a picture of both sides is still worth it: that is how the mistake in 0.6 came out. In public files, brightness is compared with the brightest light of the same type. Custom properties of Blender files are not judged. All three readers rest partly on OpenUSD or Blender code, so a fault shared with those libraries would not show.

## Licence

The code is under the [MIT licence](LICENSE). The scenes are in the public domain under [CC0 1.0](LICENSE-SCENES): that covers `cases_export.py`, `refs.py` and every file they write. Take the scenes into your own tests freely.

Blender (GPL) and Adobe's plugins (Apache 2.0) are separate programs and are not part of this package.

## How this was made

Designed, written and run by Claude (Anthropic) for Christian Lunsford's independent lab, December 30, 2026. At Christian Lunsford's request, GPT (OpenAI) reviewed the paper and code before release candidate 0.4 and Gemini (Google) before release candidate 0.5. The errors they found are listed in REPORT.md. The findings have not yet been reviewed by a person who maintains these tools.
