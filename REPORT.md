# What glTF and USD conversion loses without saying so

December 30, 2026. Blender 5.2.6 LTS and 5.3.1 for Linux, OpenUSD 26.11, Khronos glTF validator 2.0.0-dev.3.10, Adobe USD-Fileformat-plugins 2026.12 (commit 58ef483) on OpenUSD 25.11. The counted run and its summary ran in Claude Science in the cloud. Scene writing, single fault checks and the short reproductions ran in the same container's shell, outside Claude Science.

## Result

On Blender 5.2.6 with every preserving option on, 285 expected values were checked and 241 came through. Of the 44 that did not, 41 gave no warning at all. The validators passed every wrong file that Blender wrote. That is expected, since a validator sees only the file and has nothing to compare it with, and it shows why "it validates" is weak evidence.

| Route | Checked | Kept | Announced | Silent, in the manual | Silent, format or app limit | Silent, undocumented |
|---|---:|---:|---:|---:|---:|---:|
| Blender to glTF | 98 | 86 | 1 | 5 | 3 | 3 |
| Hand written glTF into Blender | 46 | 44 | 0 | 1 | 0 | 1 |
| Blender to USD | 89 | 69 | 2 | 7 | 2 | 9 |
| Hand written USD into Blender | 52 | 42 | 0 | 2 | 1 | 7 |

Blender 5.3.1 gives the same results with one difference: glTF export stops with an error for curves, text and scattered instances when custom properties, geometry nodes instances and animation pointers are all switched on. 5.2.6 exports the same scenes.

These counts describe scenes chosen to probe single features. The section on public files below gives rates.

## The second application

Adobe's open source USD plugins read glTF as USD and write USD as glTF. They are free under Apache 2.0. The same 47 hand written files went through them at default settings, and the same readers judged the output.

| Route | Checked | Kept | Announced | Silent, in the README | Silent, format limit | Silent, undocumented |
|---|---:|---:|---:|---:|---:|---:|
| Hand written glTF to USD | 46 | 31 | 6 | 0 | 0 | 9 |
| Hand written USD to glTF | 52 | 39 | 0 | 2 | 1 | 10 |

Of 98 expected values, 70 came through and 28 did not. Six losses were announced and 22 were silent. Reading glTF, the plugins usually name an extension they cannot use. Writing USD to glTF, no loss was announced.

**A round trip through one application can hide a fault.** Two faults here cancel on the way back:

* glTF stores half the width of an orthographic view and USD stores the full width. The plugins copy the number across in both directions. A 6 m view becomes 12 m in glTF, then 6 m again in USD.
* USD to glTF writes object animation times as frame numbers where glTF wants seconds, so a 2 second clip at 24 frames a second lasts 48 seconds. The file reads back at one frame a second, so a check that compares keys sees the same numbers. The exporter's source converts the times for skeletons and does not for objects.

`repro/adobe_self_round_trip.py` shows both starts and the camera returning to its first value. `return_trips.py` counts how often this happens. Across both applications, 58 values were wrong in the middle file and four of them looked right at the end: three cases of orthographic width and one of transmission. The other 54 showed up at the end, with nothing to say which half was wrong.

**Other silent faults in the plugins:** scattered copies gain an extra one and a switched off point is still written, a child that resets its transform still follows its parent, stepped motion becomes a slide, sparse edits are ignored, every scene in a file is imported together, basic shapes such as Cube vanish, proxy stand ins become visible, and custom properties are dropped.

**Where both applications fail.** Of the 47 files, 22 pass in both. Six fail in both: a child that resets its parent transform, frame rate, orthographic width, animated visibility, hidden glTF nodes and cubic curves. Those six are the best places for clearer rules or shared sample files. Four fail only in Blender and 15 only in the plugins.

A search of the titles of the project's 46 issues found one related report: [issue 1](https://github.com/adobe/USD-Fileformat-plugins/issues/1), about scattered copies giving an invalid glTF. The issues themselves were not opened. Nothing has been sent to Adobe.

## Blender faults with no public report found

Found on both versions. Brief web searches only, so a report may exist. Three have scripts in `repro/`.

1. **USD export breaks texture placement when a Mapping node is used.** The mesh carries its UV map as `st` and the texture asks for `UVMap`, which is not in the file. The cause is visible in Blender's current source, `usd_writer_material.cc`, where the name is swapped to `st` before the comparison that should catch it. Turning Rename UV Maps off gives an exact result. The same broken link appears when a different UV map happens to be selected in the interface. An older report, [112407](https://projects.blender.org/blender/blender/issues/112407), describes the same symptom.
2. **USD export with animation and instancing both on writes scattered parts twice**, in the same place. A console message appears and names another cause.
3. **An orthographic USD camera imports ten times too wide.** The USD schema gives the aperture in tenths of a unit.
4. **USD import keeps the scene at 24 frames a second.** A 60 fps clip plays 2.5 times too slowly.
5. Also in USD import: animated light strength and animated visibility are ignored, `doubleSided = false` is ignored, and meshes with no normals look smooth where USD asks for faceted.
6. Also in USD export: animated colour is frozen, animated visibility is dropped, and a mesh shared by two objects with different materials is copied.

## Blender faults already reported by others

The suite found these on its own, which is some evidence that it works: alpha written as 1 in USD ([157832](https://projects.blender.org/blender/blender/issues/157832)), parent transform applied despite a reset ([165615](https://projects.blender.org/blender/blender/issues/165615), fixed in the current source, still in 5.3.1), scene unit scale ignored ([365](https://github.com/KhronosGroup/glTF-Blender-IO/issues/365), [100448](https://projects.blender.org/blender/blender/issues/100448)), glTF cubic curves replaced ([2830](https://github.com/KhronosGroup/glTF-Blender-IO/pull/2830)), and constrained parts standing still in multi clip glTF ([2588](https://github.com/KhronosGroup/glTF-Blender-IO/issues/2588)).

All 63 entries, with workarounds, are in [findings.csv](findings.csv).

## What already exists

* Blender's glTF exporter has a large feature test suite, with round trips for materials, morphs, skins and instancing. Blender has about 85 USD import and export tests. Its newer glTF and USD import tests compare against stored earlier output.
* One gap is concrete. Blender's own test for the Mapping node checks the move, turn and scale, and does not check that the texture's UV name exists on the mesh. Fault 1 passes it.
* Khronos Sample Assets test viewers and converters by eye, with no numeric answers found.
* The Metaverse Standards Forum has a glTF and USD interoperability project that plans round trip tests with assets for corner cases. Its [2025 slides](https://metaverse-standards.org/wp-content/uploads/glTF-USD-BOF-SIGGRAPH-Vancouver-Aug25-FINAL.pdf) report no results.
* A public fork, [sohan-demo-org/blender](https://github.com/sohan-demo-org/blender/pull/7), holds five USD round trip audits of November 2026, written by an AI coding agent for its owner: lights, point instancers, materials, curves and cameras. The test files were read here. They build scenes in Blender with known values, read parts of the USD file directly, import it back into Blender, and record each loss as a known gap. This is the closest work found, it is deeper than this suite on curves, lights and materials, and it should be cited. It covers USD and Blender only. It has no hand written files, so an importer is only tested on what Blender's exporter writes. Its texture test uses a named second UV map, so fault 1, which concerns the default map, does not show. It records that orthographic cameras are not exported, so fault 3 cannot show.
* [RoundTrip](https://www.getly.store/product/roundtrip-prove-your-export-did-not-lie-mtim1dgv), a paid Blender add-on (version 1.0, September 2026, GPL 3.0), exports a selection, imports it back through Blender and lists what changed, for FBX, glTF, OBJ and USD. Its product page was read through a page reading tool and the add-on was not bought or run. As described, it helps an artist check their own scene. It reads files with Blender's importer, so it cannot say which side is at fault.

A literature review since release candidate 0.2 changes what can be claimed. Testing the writer and the reader apart is old in computer aided design ([IGES conformance testing](https://nvlpubs.nist.gov/nistpubs/Legacy/IR/nistir5541.pdf), 1994). That a return trip can mislead is known in machine translation ([Somers 2005](https://aclanthology.org/www.mt-archive.info/05/ALTW-2005-Somers.pdf)) and electronics ([Lampasi and others 2008](https://doi.org/10.1109/imtc.2008.4547206)). The closest study of loss across 3D formats, [McHenry and others 2009](https://doi.org/10.1109/e-science.2009.28), compares geometry and leaves import and export faults combined. No published study was found that measures loss in glTF and OpenUSD with the two sides judged apart.

## Public files

The scripts in `real/` took 287 public files through both applications: 40 Poly Haven models drawn at random, each as Blender, glTF and USD; 147 Khronos glTF samples; and 20 USD Working Group files. All have licences that allow testing (`results/real_files.csv` lists each licence, credit and source). 256 could be judged. The rest had over 150,000 faces (26), no mesh faces of their own (4), or ran out of memory (1). There are no known answers here, so the source as read by the separate reader is compared with the result.

| Route | Files with a loss | 95% interval |
|---|---:|---:|
| Blender to glTF, default settings, Poly Haven | 17 of 37 | 31 to 62% |
| Blender to glTF, preserving options on | 4 of 37 | 4 to 25% |
| Blender to USD, default settings | 2 of 37 | 1 to 18% |
| Blender to USD, preserving options on | 1 of 37 | 0 to 14% |
| glTF into Blender, ordinary objects | 0 of 78 | 0 to 5% |
| glTF into Blender, feature tests | 8 of 91 | 5 to 16% |
| USD into Blender | 3 of 49 | 2 to 17% |
| glTF to USD, Adobe, Poly Haven | 1 of 36 | 0 to 14% |
| glTF to USD, Adobe, Khronos objects | 8 of 42 | 10 to 33% |
| glTF to USD, Adobe, feature tests | 17 of 91 | 12 to 28% |
| USD to glTF, Adobe, Poly Haven | 36 of 37 | 86 to 100% |
| USD to glTF, Adobe, Working Group | 4 of 12 | 14 to 61% |

A few causes explain most of it. `real/causes.py` shows the first six in files of a few triangles, each with a control. `real/options.py` exported the 17 Blender files again and confirmed what brings each one back (`results/options.csv`).

* **Pictures dropped, 36 files.** When a USD material holds a MaterialX Standard Surface beside a preview surface, the Adobe plugins pick MaterialX, cannot use it, and do not go back. In 19 files nothing was said.
* **Modifiers left out, 13 files.** Blender's glTF export leaves them out by default. Apply Modifiers brings all 13 back.
* **Collections switched off in the view layer are exported as visible, 2 files.** Visible Objects fixes both.
* **A pose held without animation is reset, 2 files.** Turning Rest Position Armature off fixes both.
* **A light with no colour in glTF becomes black in the plugins' USD, 2 files.** glTF says the default is white.
* **A shape key held without animation is dropped from USD, 1 file.** Turning Animation on fixes it.
* **Simple subdivision has no USD form, 1 file.** Blender says so.

On return trips, 155 values were wrong in the Adobe middle files and eight looked right at the end. All eight started as glTF, where 29 were wrong. In Blender it was 2 of 15.

## How far to trust it

* Public files are judged against our own reader. Of 157 values that the plugins changed, Blender's importer agreed with the reader in 144.
* The public collections are no sample of all work. Poly Haven's glTF and USD files were written by Blender, which may favour Blender's importer.
* Tangents, clearcoat, sheen, points, lines, picture contents and renders are not compared in public files.

* The suite holds 101 scenes: 54 built in Blender and 47 files written by hand. Every control passes, so each expected value matches Blender's own scene or the hand written file as read by a separate reader.
* The controls caught mistakes of mine in four scenes and several in the readers. All were fixed before the counted run.
* The scenes, the readers and the classification have one author, an AI. The undocumented label means the manual pages did not mention it as far as a page reading tool showed. The USD page read was the development version.
* Adding the second application exposed three unfair spots in my readers: flat normals when a glTF file stores none, spot lights written as disk lights, and transmission stored in an OpenPBR material. They were fixed, and every Blender result stayed exactly as in release candidate 0.1.
* The plugins were run at default settings on one build. Their losses were checked in the output files or against the plugins' own messages, and the main ones in the source.
* One right result still breaks a rule: a skewed matrix keeps its shape in the plugins' glTF, and the Khronos validator calls that file invalid. One USD file from the plugins got an OpenUSD error about an unknown shader, which is unrelated to its loss.
* A small converter, usd2gltf 0.3.5, was tried and left out. It laid every Z up scene on its side, which hid everything else.

