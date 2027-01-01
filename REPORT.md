# What glTF and USD conversion loses without saying so

January 1, 2027, release candidate 0.7. Blender 5.2.6 LTS and 5.3.1 for Linux, OpenUSD 26.11, Khronos glTF validator 2.0.0-dev.3.10, Adobe USD-Fileformat-plugins 2026.12 (commit 58ef483) on OpenUSD 25.11. The counted run and its summary ran in Claude Science in the cloud. Scene writing, single fault checks and the short reproductions ran in the same container's shell, outside Claude Science.

## What changed in release candidate 0.7: a correction

**Releases up to 0.6 said that three export options leave none of the 37 Blender models with a loss in glTF. That was wrong.** Five still lose something with all three options on, and a sixth looks different in a picture. All six build a material from several shaders. Every one is a plant, grass or glass.

The mistake was ours. We found it by rendering each model beside its copy, which the earlier releases never did.

* **Mixed shaders were not read.** The Blender reader took the main shader of a material and ignored what is mixed into it, such as a transparent shader that cuts out a blade of grass or a translucent one that lets light through a leaf. It follows both now, and goes into node groups.
* **Corners that the reader could not follow were left out before the coverage rule.** A verdict needs at least half of the sampled corners. Materials that we could not read were missing from that count, so the grass passed on 10 of 1,500 corners. They count as not judged now.
* **A USD material with no surface at all** was marked as unreadable. It counts as lost now.
* **Of a Blender file's two readings**, as shown on screen and as rendered, the one with the right shape is used. The older rule could pick a reading that says little.

| Blender models with a loss, of 37 | Release 0.6 | Release 0.7 |
|---|---:|---:|
| glTF, default settings | 18 | 19 |
| glTF, preserving options on | 5 | 9 |
| glTF, Apply Modifiers, Visible Objects and Rest Position Armature off | 0 | 5, and a sixth by its picture |
| USD, default settings | 2 | 7 |
| USD, preserving options on | 1 | 6 |

All 1,468 verdicts on known answers are the same, and so is every other rate in the public files. Each correction has a test that fails on the old code. New scripts: `repro/mixed_shaders.py` checks the Blender reader on one square wired in six ways and shows both faults on 5.2.6 and 5.3.1, and `real/render_check.py` makes the pictures (`results/renders_public.csv`).

## What changed in release candidate 0.6

The measured losses and every verdict are the same as in 0.5. A fresh Claude session attacked the paper and the code, and these points held up:

* **`results/return_trips.csv` was out of date** in ten Blender rows. It is made again from the released `facts.csv` and now matches the table in the paper.
* **`summarize.py` did not notice a repaired fault or an unknown converter.** It now stops for both, with tests.
* **Any command line converter can be tested** with `--converter`, with no change to the code.
* **Silence is checked against all console output** (`--every-line`, `results/losses_every_line.csv`).
* **Two remedies had not been run:** a Cube turned into a mesh, and times moved to seconds. Both work (`repro/advice_adobe.py`). A mesh needs a transform above it to keep its name.
* **Shape keys and Apply Modifiers:** the earlier text was too broad. Keys survive on a part with no modifier or with an Armature. They are lost with a modifier that builds geometry, such as Array, and Blender then cannot import its own file (`repro/shape_key_modifier.py`).
* **Both runs were repeated** from a fresh copy of 0.5. All 1,468 suite verdicts and all 11,627 public verdicts are the same. The largest Blender file, which is over the size limit, ran out of memory this time and is left out either way.
* **Unlit colours in the plugins' USD:** the OpenPBR material holds them as a colour of emission with no strength, whose default is zero, so a strict reader sees black there too.
* **Added results:** the glow material by material (`results/glow.csv`), the rotation comparison (`results/causes_rotation.txt`) and the script that recomputes the paper's counts.

## What changed in release candidate 0.5

Gemini reviewed the paper and code after release candidate 0.4 and found 15 points. Each was checked against the files, and what held up is corrected here. The main ones:

* **Every kind of picture is checked now.** Release candidate 0.4 looked at base colour alone. Roughness, metallic, emission, opacity and normal pictures are now followed as well, and the picture file must exist.
* **Glass has one rule.** It counts as kept when the file holds it in any material. What a program sees that reads the common USD material alone is reported apart. This removes 15 files from the losses of the Adobe plugins and lists 20 where the common material alone is opaque.
* **The Blender total no longer mixes settings.** The main table uses one set of options for every scene. The older total had options chosen scene by scene, which is now reported next to it.
* **A new fault:** the Adobe plugins turn on a white glow in 16 Poly Haven files.
* **The cause of three small rotation differences is proved** (`real/causes_rotation.py`).
* **Reader faults fixed**, each with a test: percent signs in file names, properties on every part, cut out materials, chained texture transforms, more kinds of texture coordinates, one normal for a whole mesh, normals of bent outlines, lamp size and colour temperature, and times that fall just before a frame.

## What changed in release candidate 0.4

GPT reviewed release candidate 0.3. The errors that held up: the cause of the missing Adobe pictures was explained too narrowly (there are two), two faults said to be hidden by Blender's return trips were our own measuring errors, runs in which an application stops are kept apart from losses, a verdict needs at least half of the sampled corners, and the plugins write left-handed USD meshes inside out.

## Result

On Blender 5.2.6 with one set of preserving options for every scene, 287 expected values were checked and 241 came through. Of the 46 that did not, 42 gave no warning at all. The validators raised no error on any wrong file that Blender wrote with these options. That is expected, since a validator sees only the file and has nothing to compare it with, and it shows why "it validates" is weak evidence.

| Route | Checked | Kept | Announced | Silent, in the manual | Silent, format or app limit | Silent, undocumented |
|---|---:|---:|---:|---:|---:|---:|
| Blender to glTF | 99 | 84 | 2 | 6 | 3 | 4 |
| Hand written glTF into Blender | 46 | 44 | 0 | 1 | 0 | 1 |
| Blender to USD | 90 | 70 | 2 | 7 | 1 | 10 |
| Hand written USD into Blender | 52 | 43 | 0 | 2 | 1 | 6 |

Of the 189 exported values, Blender keeps 107 at default settings, 154 with the one set and 158 with options chosen for each scene. No single set keeps everything that some setting can keep.

Blender 5.3.1 with the one set stops with an error on glTF export for the curve scene and the scattered instances, which 5.2.6 exports, and keeps an animated colour and an animated lens that 5.2.6 needs another animation mode for.

These counts describe scenes chosen to probe single features. The section on public files below gives rates.

## The second application

Adobe's open source USD plugins read glTF as USD and write USD as glTF. They are free under Apache 2.0. The same 47 hand written files went through them at default settings, and the same readers judged the output.

| Route | Checked | Kept | Announced | Silent, in the README | Silent, format limit | Silent, undocumented |
|---|---:|---:|---:|---:|---:|---:|
| Hand written glTF to USD | 46 | 30 | 7 | 0 | 0 | 9 |
| Hand written USD to glTF | 52 | 38 | 0 | 2 | 1 | 11 |

Of 98 expected values, 68 came through and 30 did not. Seven losses were announced and 23 were silent. Reading glTF, the plugins usually name an extension they cannot use. Writing USD to glTF, no loss was announced.

**A round trip through one application can hide a fault.** Two faults here cancel on the way back:

* glTF stores half the width of an orthographic view and USD stores the full width. The plugins copy the number across in both directions. A 6 m view becomes 12 m in glTF, then 6 m again in USD.
* USD to glTF writes object animation times as frame numbers where glTF wants seconds, so a 2 second clip at 24 frames a second lasts 48 seconds. The file reads back at one frame a second, so a check that compares keys sees the same numbers. The exporter's source converts the times for skeletons and does not for objects.

`repro/adobe_self_round_trip.py` shows both starts and the camera returning to its first value. `return_trips.py` counts how often this happens. Across both applications, 59 values were wrong in the middle file and three of them looked right at the end, all from the one fault with orthographic width. The other 56 showed up at the end, with nothing to say which half was wrong.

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

All 68 entries, with workarounds, are in [findings.csv](findings.csv).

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
| Blender to glTF, default settings, Poly Haven | 19 of 37 | 36 to 67% |
| Blender to glTF, preserving options on | 9 of 37 | 13 to 40% |
| Blender to USD, default settings | 7 of 37 | 9 to 34% |
| Blender to USD, preserving options on | 6 of 37 | 8 to 31% |
| glTF into Blender, ordinary objects | 0 of 78 | 0 to 5% |
| glTF into Blender, feature tests | 5 of 88 | 2 to 13% |
| USD into Blender | 1 of 49 | 0 to 11% |
| glTF to USD, Adobe, Poly Haven | 1 of 36 | 0 to 14% |
| glTF to USD, Adobe, Khronos objects | 5 of 42 | 5 to 25% |
| glTF to USD, Adobe, feature tests | 18 of 90 | 13 to 29% |
| USD to glTF, Adobe, Poly Haven | 36 of 37 | 86 to 100% |
| USD to glTF, Adobe, Working Group | 3 of 12 | 9 to 53% |

The intervals treat files as independent. Many are related, so the true uncertainty is wider. Blender also refused two feature tests that require an extension for hidden nodes, with a clear message. Those are not counted as losses.

A few causes explain most of it. `real/causes.py` and, for the shaders, `repro/mixed_shaders.py` show all but simple subdivision in files of a few triangles, each with a control. `real/options.py` exported every Blender file again with each option alone and combined (`results/options.csv`). `real/causes_public.py` converted the Poly Haven USD files again without MaterialX (`results/causes_public.csv`).

* **Pictures dropped by the Adobe plugins, 36 files, two causes.** Base colour and normal pictures go in all 36, roughness in 31, metallic in 23 and opacity in four. The Poly Haven USD files hold a MaterialX material beside a preview surface, and the plugins read the MaterialX one. In 19 files it is a kind they do not support (Standard Surface or a plain MaterialX surface), and the picture is lost with no message. In 17 it is OpenPBR, which they do support, with the base colour behind an `ND_convert_color4_color3` node that they do not follow; the picture is lost with a warning and the colour comes out black. They do not fall back to the preview surface in either case. With MaterialX removed, 31 of the 36 came through with pictures and placement. The other five raise an error over a roughness picture that is missing from the published package, and the file left behind holds the base colour pictures. A separate check of all 40 models, without the size limit, found 22 with an unsupported surface, 17 with OpenPBR and one with no preview surface.
* **White glow, 16 files.** One is a laptop screen with too few corners for the sampled comparison, which counts 15. OpenPBR holds a colour of emission and a strength. These files set the strength to zero. The plugins write the colour to glTF and leave the strength out, so the material glows at full strength. No message mentions it.
* **Modifiers left out, 14 files.** Blender's glTF export leaves them out by default. Apply Modifiers brings back 13, and the last also needs Rest Position Armature off.
* **Parts switched off, singly or with their collection, are exported as visible, 3 files.** Visible Objects fixes all three.
* **A pose held without animation is reset, 2 files.** Turning Rest Position Armature off fixes both, one of them together with Apply Modifiers.
* **A light with no colour in glTF becomes black in the plugins' USD, 2 files.** glTF says the default is white.
* **A shape key held without animation is dropped from USD, 1 file.** Turning Animation on fixes it.
* **Simple subdivision is not supported by Blender's USD exporter, 1 file.** Blender says so. USD itself has a bilinear scheme.

* **Shaders mixed into the main one are dropped by both of Blender's exporters, 6 files.** Many plants are built this way. A Transparent shader mixed in cuts out the leaf or the blade, and a Translucent one lets light shine through. The exporter keeps the main shader alone. The cut out shape is lost in four files and the light in five. glTF has a place for the first, its alpha channel, and the exporter leaves it empty. For the second there is an optional extension, `KHR_materials_diffuse_transmission`, which Blender does not write. The sixth file is the glass of a lantern, which our comparison leaves unresolved and the picture shows. No message names the loss in any of them. What helps: put the opacity picture into the Alpha input of the Principled shader.
* **A main shader inside a node group leaves the USD file with no surface, 2 files.** The grass and the shrub arrive with no material, and Blender says nothing. Take the shader out of the group first. glTF export follows the group.

Turned on alone in all 37 models, Apply Modifiers leaves 9 affected, Visible Objects 17 and Rest Position Armature off 18, of 19 at the defaults. All three together leave 5: anthurium_botany_01, grass_bermuda_01, potted_plant_01, potted_plant_02 and shrub_04, all from mixed shaders. None of the options harmed a model that was sound before. These are still objects. With animated characters, Apply Modifiers drops the shape keys of a part that also has a modifier that builds geometry.

**Glass in the common material alone, 20 files.** From glTF to USD, the plugins keep glass in OpenPBR and write an opacity of 1 in the preview surface, which has no input made for it. The table counts these as kept. A program that reads the preview surface alone shows solid objects.

On return trips, 199 values were wrong in the Adobe middle files and four looked right at the end, all of which started as glTF. In Blender it was none of six.

## How far to trust it

* Public files are judged against our own reader. Blender's importer serves as a second opinion on 205 values that the plugins changed. It agreed on all 173 from Poly Haven, whose files Blender wrote, and on 27 of the 32 others.
* The public collections are no sample of all work. Poly Haven's glTF and USD files were written by Blender, which may favour Blender's importer.
* The counted public table is one pass of the 0.7 readers over all 287 files, with the largest, which is over the size limit, run alone for lack of memory. Outside the corrected materials it agrees with release 0.6 in every verdict. Eight verdicts on two USD files, a lantern and StandardShaderBall, became unresolved because too few of their corners can be read.
* Tangents, clearcoat, sheen, points, lines, occlusion, colour spaces and picture contents are not compared in public files. Light shining through a surface is judged for Blender files only. Renders are compared for the 37 Blender models and their glTF files, in Blender alone. They show that something differs and cannot say what. A number that an application moves into a new picture is left unresolved. The brightness of a scene's only light of its type always passes. Custom properties of Blender files, and motion in files with several clips, are left out.
* **Pictures as a second opinion.** With the three options on, 33 of the 37 models look the same after export: fewer than 0.5% of the pixels differ by more than a tenth of full brightness. potted_plant_02, grass_bermuda_01, potted_plant_01 and lantern_chandelier_01 differ in 1.9 to 3.7%. The anthurium and the shrub lose values and look nearly the same from this camera. Blender reads the glTF back for the picture, so a fault of its importer could show too.
* The readers use none of the exporters or importers under test. They do rest on the OpenUSD library and on Blender's own evaluation of a scene, so a fault inside those would not show.
* The suite holds 101 scenes: 54 built in Blender and 47 files written by hand. Every control passes, so each expected value matches Blender's own scene or the hand written file as read by a separate reader.
* The controls caught mistakes of mine in four scenes and several in the readers. All were fixed before the counted run.
* The scenes, the readers and the classification have one author, an AI. The undocumented label means the manual pages did not mention it as far as a page reading tool showed. The USD page read was the development version.
* Adding the second application exposed three unfair spots in my readers: flat normals when a glTF file stores none, spot lights written as disk lights, and transmission stored in an OpenPBR material. They were fixed, and every Blender result stayed exactly as in release candidate 0.1.
* The plugins were run at default settings on one build. Their losses were checked in the output files or against the plugins' own messages, and the main ones in the source.
* One right result still breaks a rule: a skewed matrix keeps its shape in the plugins' glTF, and the Khronos validator calls that file invalid. One USD file from the plugins got an OpenUSD error about an unknown shader, which is unrelated to its loss.
* A small converter, usd2gltf 0.3.5, was tried and left out. It laid every Z up scene on its side, which hid everything else.

