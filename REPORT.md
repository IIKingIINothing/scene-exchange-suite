# What glTF and USD conversion loses without saying so

December 31, 2026, release candidate 0.4. Blender 5.2.6 LTS and 5.3.1 for Linux, OpenUSD 26.11, Khronos glTF validator 2.0.0-dev.3.10, Adobe USD-Fileformat-plugins 2026.12 (commit 58ef483) on OpenUSD 25.11. The counted run and its summary ran in Claude Science in the cloud. Scene writing, single fault checks and the short reproductions ran in the same container's shell, outside Claude Science.

## What changed in release candidate 0.4

GPT reviewed the paper and code. Each criticism was checked against the files, and the errors that held up are corrected here. The main ones:

* **The cause of the missing Adobe pictures was explained too narrowly.** Release candidate 0.3 put all 36 files down to a MaterialX Standard Surface. The files show two causes: 19 use a surface that the plugins do not support, and 17 use OpenPBR, which they do support, with the colour behind a conversion node that they do not follow.
* **The two faults said to be hidden by Blender's return trips were our own measuring errors.** One compared glass with opacity, the other missed custom properties that sat on another part. Both are withdrawn.
* **Runs in which an application stops are kept apart from losses**, and a verdict now needs at least half of the sampled corners. A lost picture is counted once.
* **Glass is judged by how much light passes**, whichever input holds it. This clears Blender's USD export of one fault and adds 15 files in which the plugins leave glass opaque in the common USD material.
* **One new fault:** the plugins write left-handed USD meshes inside out.

## Result

On Blender 5.2.6 with every preserving option on, 285 expected values were checked and 243 came through. Of the 42 that did not, 39 gave no warning at all. The validators passed every wrong file that Blender wrote with these options. That is expected, since a validator sees only the file and has nothing to compare it with, and it shows why "it validates" is weak evidence.

| Route | Checked | Kept | Announced | Silent, in the manual | Silent, format or app limit | Silent, undocumented |
|---|---:|---:|---:|---:|---:|---:|
| Blender to glTF | 98 | 86 | 1 | 5 | 3 | 3 |
| Hand written glTF into Blender | 46 | 44 | 0 | 1 | 0 | 1 |
| Blender to USD | 89 | 70 | 2 | 7 | 1 | 9 |
| Hand written USD into Blender | 52 | 43 | 0 | 2 | 1 | 6 |

Blender 5.3.1 gives the same results with one difference: glTF export stops with an error for the curve scene and the scattered instances when every preserving option is on. 5.2.6 exports the same scenes.

These counts describe scenes chosen to probe single features. The section on public files below gives rates.

## The second application

Adobe's open source USD plugins read glTF as USD and write USD as glTF. They are free under Apache 2.0. The same 47 hand written files went through them at default settings, and the same readers judged the output.

| Route | Checked | Kept | Announced | Silent, in the README | Silent, format limit | Silent, undocumented |
|---|---:|---:|---:|---:|---:|---:|
| Hand written glTF to USD | 46 | 31 | 6 | 0 | 0 | 9 |
| Hand written USD to glTF | 52 | 38 | 0 | 2 | 1 | 11 |

Of 98 expected values, 69 came through and 29 did not. Six losses were announced and 23 were silent. Reading glTF, the plugins usually name an extension they cannot use. Writing USD to glTF, no loss was announced.

**A round trip through one application can hide a fault.** Two faults here cancel on the way back:

* glTF stores half the width of an orthographic view and USD stores the full width. The plugins copy the number across in both directions. A 6 m view becomes 12 m in glTF, then 6 m again in USD.
* USD to glTF writes object animation times as frame numbers where glTF wants seconds, so a 2 second clip at 24 frames a second lasts 48 seconds. The file reads back at one frame a second, so a check that compares keys sees the same numbers. The exporter's source converts the times for skeletons and does not for objects.

`repro/adobe_self_round_trip.py` shows both starts and the camera returning to its first value. `return_trips.py` counts how often this happens. Across both applications, 58 values were wrong in the middle file and three of them looked right at the end, all of them orthographic width. The other 55 showed up at the end, with nothing to say which half was wrong.

**Other silent faults in the plugins:** left-handed meshes arrive inside out, scattered copies gain an extra one and a switched off point is still written, a child that resets its transform still follows its parent, stepped motion becomes a slide, sparse edits are ignored, every scene in a file is imported together, basic shapes such as Cube vanish, proxy stand ins become visible, and custom properties are dropped.

**Where both applications fail.** Of the 47 files, 21 pass in both. Six fail in both: a child that resets its parent transform, frame rate, orthographic width, animated visibility, hidden glTF nodes and cubic curves. Those six are the best places for clearer rules or shared sample files. Four fail only in Blender and 16 only in the plugins.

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

The scripts in `real/` took 287 public files through both applications: 40 Poly Haven models drawn at random, each as Blender, glTF and USD; 147 Khronos glTF samples; and 20 USD Working Group files. All have licences that allow testing (`results/real_files.csv` lists each licence, credit and source). 254 could be judged. The rest had over 150,000 faces (27), no mesh faces of their own (4), a clip that breaks the rules of glTF (1) or nothing left to judge (1). There are no known answers here, so the source as read by the separate reader is compared with the result.

| Route | Files with a loss | 95% interval |
|---|---:|---:|
| Blender to glTF, default settings, Poly Haven | 18 of 37 | 33 to 64% |
| Blender to glTF, preserving options on | 5 of 37 | 6 to 28% |
| Blender to USD, default settings | 2 of 37 | 1 to 18% |
| Blender to USD, preserving options on | 1 of 37 | 0 to 14% |
| glTF into Blender, ordinary objects | 0 of 78 | 0 to 5% |
| glTF into Blender, feature tests | 5 of 88 | 2 to 13% |
| USD into Blender | 1 of 49 | 0 to 11% |
| glTF to USD, Adobe, Poly Haven | 1 of 36 | 0 to 14% |
| glTF to USD, Adobe, Khronos objects | 11 of 42 | 15 to 41% |
| glTF to USD, Adobe, feature tests | 27 of 90 | 22 to 40% |
| USD to glTF, Adobe, Poly Haven | 36 of 37 | 86 to 100% |
| USD to glTF, Adobe, Working Group | 3 of 12 | 9 to 53% |

Blender also refused two feature tests that require an extension for hidden nodes, with a clear message. Those are not counted as losses.

A few causes explain most of it. `real/causes.py` shows all but the last in files of a few triangles, each with a control. `real/options.py` exported every Blender file again with each option alone and combined (`results/options.csv`). `real/causes_public.py` converted the Poly Haven USD files again without MaterialX (`results/causes_public.csv`).

* **Pictures dropped by the Adobe plugins, 36 files, two causes.** The Poly Haven USD files hold a MaterialX material beside a preview surface, and the plugins read the MaterialX one. In 19 files it is a kind they do not support (Standard Surface or a plain MaterialX surface), and the picture is lost with no message. In 17 it is OpenPBR, which they do support, with the base colour behind an `ND_convert_color4_color3` node that they do not follow; the picture is lost with a warning and the colour comes out black. They do not fall back to the preview surface in either case. With MaterialX removed, 31 of the 36 came through with pictures and placement. The other five raise an error over a roughness picture that is missing from the published package, and the file left behind holds the base colour pictures. A separate check of all 40 models, without the size limit, found 22 with an unsupported surface, 17 with OpenPBR and one with no preview surface.
* **Glass left opaque, 15 files.** From glTF to USD, the plugins keep transmission in OpenPBR and write an opacity of 1 in the preview surface, which has no input made for glass. Without these files the rates are 5 of 42 objects and 18 of 90 feature tests.
* **Modifiers left out, 13 files.** Blender's glTF export leaves them out by default. Apply Modifiers brings all 13 back.
* **Parts switched off, singly or with their collection, are exported as visible, 3 files.** Visible Objects fixes all three.
* **A pose held without animation is reset, 2 files.** Turning Rest Position Armature off fixes both, one of them together with Apply Modifiers.
* **A light with no colour in glTF becomes black in the plugins' USD, 2 files.** glTF says the default is white.
* **A shape key held without animation is dropped from USD, 1 file.** Turning Animation on fixes it.
* **Simple subdivision is not supported by Blender's USD exporter, 1 file.** Blender says so. USD itself has a bilinear scheme.

Turned on alone in all 37 models, Apply Modifiers leaves 5 affected, Visible Objects 15 and Rest Position Armature off 17. All three together leave none, and none of them harmed a model that was sound before.

On return trips, 124 values were wrong in the Adobe middle files and 19 looked right at the end. All 19 started as glTF, where 42 were wrong: 15 are the glass above. In Blender it was none of 6.

## How far to trust it

* Public files are judged against our own reader. Of 127 values that the plugins changed, Blender's importer agreed with the reader in 121.
* The public collections are no sample of all work. Poly Haven's glTF and USD files were written by Blender, which may favour Blender's importer.
* Tangents, clearcoat, sheen, points, lines, picture contents and renders are not compared in public files. Custom properties of Blender files, and motion in files with several clips, are left out.
* The readers use none of the exporters or importers under test. They do rest on the OpenUSD library and on Blender's own evaluation of a scene, so a fault inside those would not show.
* The suite holds 101 scenes: 54 built in Blender and 47 files written by hand. Every control passes, so each expected value matches Blender's own scene or the hand written file as read by a separate reader.
* The controls caught mistakes of mine in four scenes and several in the readers. All were fixed before the counted run.
* The scenes, the readers and the classification have one author, an AI. The undocumented label means the manual pages did not mention it as far as a page reading tool showed. The USD page read was the development version.
* Adding the second application exposed three unfair spots in my readers: flat normals when a glTF file stores none, spot lights written as disk lights, and transmission stored in an OpenPBR material. They were fixed, and every Blender result stayed exactly as in release candidate 0.1.
* The plugins were run at default settings on one build. Their losses were checked in the output files or against the plugins' own messages, and the main ones in the source.
* One right result still breaks a rule: a skewed matrix keeps its shape in the plugins' glTF, and the Khronos validator calls that file invalid. One USD file from the plugins got an OpenUSD error about an unknown shader, which is unrelated to its loss.
* A small converter, usd2gltf 0.3.5, was tried and left out. It laid every Z up scene on its side, which hid everything else.

