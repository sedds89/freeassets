# Living Planet — Stylized Fantasy Characters, Civilizations & Worlds

A large free collection of **428 self-contained glTF 2.0 binary (`.glb`) 3D models**, **204 studio preview renders**, and **19 original `.wav` audio effects** spanning five stylized animal civilizations, rigged playable heroes, civilian NPCs, wildlife, bosses, weapons, armor, architecture, furnished interiors, dungeons, props, flora, geology, and eight complete world region scenes.

All models are in metres (Y-up) with embedded PBR materials and textures, free for personal and commercial use under the [FreeAssets license](../LICENSE.md).

![Living Planet Canopy Heartbough region preview](preview.jpg)

## Download a collection

All model archives and checksums are hosted on the **[living-planet-v1 release](https://github.com/sedds89/freeassets/releases/tag/living-planet-v1)**:

- **[Living-Planet-Heroes-and-Mobile-LODs.zip](https://github.com/sedds89/freeassets/releases/download/living-planet-v1/Living-Planet-Heroes-and-Mobile-LODs.zip)** (1141.52 MB · 69 GLBs) — 32 hero archetypes across five fantasy species (avian, capybara, turtle, chameleon, winged fae) with 6 classes each, 6 expanded combat-clip hero rigs (34–38 animation clips), and 31 lighter mobile hero variants
- **[Living-Planet-NPCs-Wildlife-Enemies-and-Bosses.zip](https://github.com/sedds89/freeassets/releases/download/living-planet-v1/Living-Planet-NPCs-Wildlife-Enemies-and-Bosses.zip)** (474.84 MB · 68 GLBs) — 18 civilian NPCs, 16 wildlife creatures and mounts, and 34 stylized enemies and grand bosses (including horned bramble sapling variant)
- **[Living-Planet-Weapons-Armor-and-Props.zip](https://github.com/sedds89/freeassets/releases/download/living-planet-v1/Living-Planet-Weapons-Armor-and-Props.zip)** (239.10 MB · 179 GLBs) — 20 weapons & tools, 10 equipment packs, 38 standalone armor/equipment pieces, and 111 props, furniture, loot pickups, fracture shards, and puzzle mechanisms
- **[Living-Planet-Architecture-Homes-and-Interiors.zip](https://github.com/sedds89/freeassets/releases/download/living-planet-v1/Living-Planet-Architecture-Homes-and-Interiors.zip)** (830.77 MB · 68 GLBs) — 32 civilization landmark buildings, 12 adaptive residential homes (with upgrade variants), and 24 furnished enterable building interiors
- **[Living-Planet-Dungeons-Botanical-and-Geology.zip](https://github.com/sedds89/freeassets/releases/download/living-planet-v1/Living-Planet-Dungeons-Botanical-and-Geology.zip)** (368.83 MB · 36 GLBs) — 5 full dungeon assemblies, 9 modular dungeon chamber pieces, 9 botanical trees/flora/crystals, and 13 geological formations and border chunks
- **[Living-Planet-World-Regions-01-to-04.zip](https://github.com/sedds89/freeassets/releases/download/living-planet-v1/Living-Planet-World-Regions-01-to-04.zip)** (351.08 MB · 4 GLBs) — 4 large world region scenes (Canopy Heartbough, Riverfolk Deltareach, Stonehold Ironspire, Sunscar Miragewell)
- **[Living-Planet-World-Regions-05-to-08.zip](https://github.com/sedds89/freeassets/releases/download/living-planet-v1/Living-Planet-World-Regions-05-to-08.zip)** (363.28 MB · 4 GLBs) — 4 large world region scenes (Tidebound Stormbreak, Mireborn Gloomfen, Starroot Aetherheart, Seamless Border Chunks)
- **[SHA256SUMS.txt](https://github.com/sedds89/freeassets/releases/download/living-planet-v1/SHA256SUMS.txt)** — SHA-256 checksums for every download archive

## Model breakdown

| Category | Count |
| --- | ---: |
| `adaptive-homes` | 12 |
| `architecture` | 32 |
| `botanical` | 9 |
| `dungeons` | 5 |
| `dungeons-modular` | 9 |
| `enemies-and-bosses` | 34 |
| `equipment-packs` | 10 |
| `equipment-standalone` | 38 |
| `geology-and-terrain` | 13 |
| `heroes` | 38 |
| `heroes-mobile-lod` | 31 |
| `interiors` | 24 |
| `npcs` | 18 |
| `props` | 111 |
| `regions` | 8 |
| `weapons-and-tools` | 20 |
| `wildlife` | 16 |
| **Total** | **428** |

## Repository contents

- **[`Asset index.json`](Asset%20index.json)** — Complete machine-readable catalog with file paths, sizes, SHA-256 digests, mesh/material counts, animation clips, and glTF extensions
- **[`previews/`](previews)** — 204 studio reference renders organized by species, civilizations, showcase sheets, architecture, adaptive homes, botanical, dungeons, geology, props, and world regions
- **[`audio/`](audio)** — 19 original uncompressed PCM `.wav` sound effects

## Using the assets

- Every `.glb` file is self-contained (embedded geometry, animations, and textures) in glTF 2.0 format, ready to import into Blender, Godot, Unity, Unreal Engine, or Three.js.
- Character models include skeletal rigs and animation clips; the `heroes/*_combat_clips.glb` variants expand the avian hero classes with additional combat and weapon animations (34–38 clips).
- Material definitions use standard glTF 2.0 PBR plus optional Khronos PBR extensions (`KHR_materials_ior`, `KHR_materials_clearcoat`, `KHR_materials_anisotropy`, `KHR_materials_sheen`, `KHR_materials_transmission`, `KHR_materials_emissive_strength`, `KHR_materials_iridescence`, `KHR_materials_volume`).
- Note that the eight full world region scenes are high-detail assemblies (65–160 MB each); extract only the archives you need rather than cloning the whole collection.
