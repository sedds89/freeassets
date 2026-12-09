# Chibi "4MY" Character (AAA Rig + Cozy Meadow Painterly Textures)

Fully rigged 3D chibi toddler character authored from scratch with the **StitchPro 6.1 SDK** (`6.1.0-lab-exp`), upgraded to **Option A AAA Sculpted Layered Hair**, a **`38`-joint acting skeleton** with **prop attach sockets**, **`4` animations**, and a world-mapped cozy sunlit-meadow painterly PBR texture pass (`baseColor`, `metallicRoughness`, softened `normal`, lifted `occlusion`, and `emissive` eye catchlights).

![4-View Turntable](turntable_4view.png)

## Acting, Grip & Environment Previews

| Face & Bib Closeup | Happy Wave (Warm PBR) | Cozy Meadow Cel Preview |
| :---: | :---: | :---: |
| ![Face Closeup](face_closeup.png) | ![Posed Wave](posed_wave.png) | ![Meadow Cel Preview](meadow_cel_preview.png) |

| Hand Grip Closeup (`prop_hand_R`) |
| :---: |
| ![Hand Grip Closeup](hand_grip_closeup.png) |

![Happy Wave 4-Frame Acting Strip](acting_wave_sheet.png)

![Draw Sketch 4-Frame Acting Strip](acting_draw_sheet.png)

## Files

- [`Chibi_4MY_Character.glb`](Chibi_4MY_Character.glb) — Promoted Option A rigged glTF 2.0 binary (`22,695,732` bytes, `80,318` triangles, `39` mesh nodes, `79` total nodes, `1` shared `38`-joint skin, `4` animation clips, prop sockets `SOCKET_Hand_R_DrawTool` & `SOCKET_Hand_L_Prop`)
- [`author_chibi_4my_aaa.py`](author_chibi_4my_aaa.py) — AAA Option A/B/C rig, 38-joint hierarchy, facial/pigtail/finger bindings, socket attachment, and acting pipeline
- [`author_chibi_4my.py`](author_chibi_4my.py) — Base SDF geometry + StitchPro 6.1 MCP builder and cozy sunlit-meadow painterly texture pipeline
- [`rig_and_weights_report.json`](rig_and_weights_report.json) — Joint weight verification and animation evaluation report for `Chibi_4MY_Character.glb`
- [`aaa_rig_report.json`](aaa_rig_report.json) — Comparison technical report across Option A, Option B, Option C, and DrawPreview
- [`turntable_4view.png`](turntable_4view.png) — 4-view model sheet render (front, left, back, right)
- [`face_closeup.png`](face_closeup.png) — Close-up face, eye catchlights, sweater knit, and antique-brass bib buckles
- [`posed_wave.png`](posed_wave.png) — Promoted Option A `happy_wave` pose (`t = 0.55 s`)
- [`meadow_cel_preview.png`](meadow_cel_preview.png) — Golden-hour cel-shaded preview (`happy_wave` at `t = 0.55 s`)
- [`acting_wave_sheet.png`](acting_wave_sheet.png) — 4-frame `happy_wave` acting contact strip
- [`acting_draw_sheet.png`](acting_draw_sheet.png) — 4-frame `draw_sketch` acting contact strip (shown with preview brush)
- [`hand_grip_closeup.png`](hand_grip_closeup.png) — Close-up of `hand_R` tripod grip (`thumb_R`, `index_R`, `fingers_R`)
- [`bare_clay.png`](bare_clay.png) — Unshaded 4-view geometry clay render

## Rig, Sockets & Animation Summary

- **Skeleton**: `1` shared skin with **`38` joints**:
  - Core (`5`): `pelvis`, `spine`, `chest`, `neck`, `head`
  - Facial acting (`5`): `eye_L`, `eye_R`, `brow_L`, `brow_R`, `mouth_ctrl`
  - 2-bone secondary-motion pigtails (`4`): `pigtail_L_0`, `pigtail_L_1`, `pigtail_R_0`, `pigtail_R_1`
  - Arms, 3-chain hand grip & prop bones (`16`): `clavicle_L/R`, `upperarm_L/R`, `forearm_L/R`, `hand_L/R`, `thumb_L/R`, `index_L/R`, `fingers_L/R`, `prop_hand_L/R`
  - Legs & feet (`8`): `thigh_L/R`, `calf_L/R`, `foot_L/R`, `toe_L/R`
- **Attachable Prop Sockets**: `SOCKET_Hand_R_DrawTool` (child of `prop_hand_R`) and `SOCKET_Hand_L_Prop` (child of `prop_hand_L`) — clean & prop-free in `Chibi_4MY_Character.glb` for attaching your in-game drawing object.
- **Animations (`4`)**:
  - `happy_wave` (`2.0 s`)
  - `draw_sketch` (`2.8 s`)
  - `hold_tool_idle` (`2.0 s`)
  - `idle_breathe` (`2.4 s`)
- **Verification**: `bad_weight_sums: 0` across all verified mesh nodes and `asset_evaluate_animation_v1` `ok: true` for all `4` clips.

## Free use

The original assets are free for personal and commercial use, modification and redistribution. No royalties or attribution are required. See the [asset license](../LICENSE.md) for full terms and third-party notices. No generation-tool license is needed to use these assets.
