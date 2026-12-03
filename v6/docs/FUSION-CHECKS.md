# V6 designs checked in Autodesk Fusion 360

Each design on the page was made again from its sentence (`python -m t2s_v6.design "<sentence>"`, default settings) and its layout checked in Fusion 360 2705.1.30 through Fusion's MCP server (`python -m t2s_v6.fusion check <name>`). Fusion turns every placed part into a solid, measures it, and runs its own interference analysis and minimum distances; the app compares those with its own values (volume 0.2 %, centre of mass 0.05 mm, inertia 1 %, overlap 0.01 mm^3, clearance 0.05 mm).

**16 of 16 layouts pass.**

What a pass shows: the app's volumes, centres of mass, inertias and part positions agree with Fusion, no parts overlap, and the clearances are real. What it does not: the mass itself (Fusion is given the app's mass per part), that the meshes match the real hardware, or structure and heat (Fusion's simulations cannot be set up from a script). Concept level, never flight-qualified.

"On the page": *added* means the rerun packed exactly the layout the page shows (every part box the same to 0.1 mm), so the page now carries the check. *Rerun layout differs* means the packer, which works to a time limit, found another arrangement of the same parts on the machine that ran the check; that arrangement passed in Fusion, but the published one was not checked and its page is left as it was.

| Design | Fusion | Parts agree | Worst volume off | Worst centre of mass off | Worst inertia off | Overlapping part pairs | Closest parts (Fusion / app) | On the page |
|---|---|---|---|---|---|---|---|---|
| n1-iot | **PASS** | 8 of 8 | 0.00006 % | 0.000005 mm | 0.00007 % | 0 | 2.202 / 2.202 mm | rerun layout differs, not added |
| n2-weather | **PASS** | 12 of 12 | 0.00004 % | 0.000009 mm | 0.00005 % | 0 | 2.202 / 2.202 mm | rerun layout differs, not added |
| n3-laser | **PASS** | 7 of 7 | 0.00006 % | 0.000004 mm | 0.00005 % | 0 | 2.202 / 2.202 mm | added |
| n4-techdemo | **PASS** | 12 of 12 | 0.00015 % | 0.000007 mm | 0.00016 % | 0 | 2.202 / 2.202 mm | rerun layout differs, not added |
| n5-hyperspectral | **PASS** | 8 of 8 | 0.00007 % | 0.000008 mm | 0.00008 % | 0 | 2.202 / 2.202 mm | added |
| n6-rover-box | **PASS** | 3 of 3 | 0.00002 % | 0.000004 mm | 0.00002 % | 0 | 2.202 / 2.202 mm | added |
| n7-pointing-box | **PASS** | 5 of 5 | 0.00002 % | 0.000002 mm | 0.00001 % | 0 | 2.202 / 2.201 mm | added |
| n8-drone-housing | **PASS** | 3 of 3 | 0.00001 % | 0.000010 mm | 0.00002 % | 0 | 2.202 / 2.202 mm | added |
| n9-moon | **PASS** | 8 of 8 | 0.00012 % | 0.000010 mm | 0.00009 % | 0 | 2.202 / 2.202 mm | added |
| t1-earth-imager | **PASS** | 8 of 8 | 0.00012 % | 0.000010 mm | 0.00009 % | 0 | 2.202 / 2.202 mm | added |
| t2-amateur-relay | **PASS** | 8 of 8 | 0.00006 % | 0.000007 mm | 0.00006 % | 0 | 2.201 / 2.201 mm | rerun layout differs, not added |
| t3-wildfire | **PASS** | 8 of 8 | 0.00003 % | 0.000006 mm | 0.00005 % | 0 | 2.202 / 2.202 mm | rerun layout differs, not added |
| t4-fine-pointing | **PASS** | 7 of 7 | 0.00007 % | 0.000008 mm | 0.00004 % | 0 | 2.202 / 2.202 mm | added |
| t5-radar-eclipse | **PASS** | 11 of 11 | 0.00005 % | 0.000009 mm | 0.00006 % | 0 | 2.202 / 2.202 mm | rerun layout differs, not added |
| t6-impossible-1u | — | | | | | | | no layout (the request was refused) |
| t7-drone-bay | **PASS** | 4 of 4 | 0.00002 % | 0.000005 mm | 0.00002 % | 0 | 2.202 / 2.202 mm | added |
| t8-lab-case | **PASS** | 4 of 4 | 0.00003 % | 0.000009 mm | 0.00003 % | 0 | 5.002 / 5.002 mm | added |

Checked 2026-12-03. The Fusion files (.f3d, STEP, pictures) stay on the machine that ran the check, in `v6/data/designs/<name>/fusion/package/`.
