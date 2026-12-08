# Chibi "4MY" Character

Fully rigged 3D chibi toddler character authored from scratch with the **StitchPro 6.1 SDK** (`6.1.0-lab-exp`) and textured with a world-mapped cozy sunlit-meadow painterly PBR pass (`baseColor`, `metallicRoughness`, softened `normal`, lifted `occlusion`, and `emissive` eye catchlights).

![4-View Turntable](turntable_4view.png)

## Previews

| Face & Bib Closeup | Happy Wave (Warm PBR) | Cozy Meadow Cel Preview |
| :---: | :---: | :---: |
| ![Face Closeup](face_closeup.png) | ![Posed Wave](posed_wave.png) | ![Meadow Cel Preview](meadow_cel_preview.png) |

## Files

- [`Chibi_4MY_Character.glb`](Chibi_4MY_Character.glb) — Complete rigged glTF 2.0 binary (`20,648,652` bytes, `73,918` triangles, `39` mesh nodes, `27` materials, `110` embedded PNG textures)
- [`author_chibi_4my.py`](author_chibi_4my.py) — Reproducible StitchPro 6.1 MCP authoring + painterly meadow texture pipeline (`--retexture-only` supported)
- [`rig_and_weights_report.json`](rig_and_weights_report.json) — Joint weight verification, articulation sweeps, and animation evaluation report
- [`turntable_4view.png`](turntable_4view.png) — 4-view model sheet render (front, left, back, right)
- [`face_closeup.png`](face_closeup.png) — Close-up face, eye catchlights, sweater knit, and bib buckle render
- [`posed_wave.png`](posed_wave.png) — `happy_wave` animation pose at `t = 0.6 s` (`linear_blend_skin`)
- [`meadow_cel_preview.png`](meadow_cel_preview.png) — Golden-hour cel-shaded preview (`happy_wave` at `t = 0.6 s`)
- [`bare_clay.png`](bare_clay.png) — Unshaded 4-view geometry clay render

## Rig & Animation Summary

- **Skeleton**: `1` shared skin with `23` joints (`pelvis`, `spine`, `chest`, `neck`, `head`, `pigtail_L`, `pigtail_R`, `clavicle_L/R`, `upperarm_L/R`, `forearm_L/R`, `hand_L/R`, `thigh_L/R`, `calf_L/R`, `foot_L/R`, `toe_L/R`), `62` total nodes.
- **Animations**:
  - `happy_wave` (`1.2 s`)
  - `idle_breathe` (`2.0 s`)
- **Verification**: `bad_weight_sums: 0` across all verified mesh nodes and `asset_evaluate_animation_v1` `ok: true`.
