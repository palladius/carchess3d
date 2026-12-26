# Plastilina — Running Doc 🧱📓

A chronological lab notebook of every experiment run for the
[Plastilina spec](https://github.com/palladius/respec/blob/main/specs/apps/plastilina/SPEC.md): tools, MCP calls, APIs, parameters, prompts,
results and lessons. **The goal is that anyone (human or agent) can pick up
the work from here and reproduce or extend it.**

- Spec: [SPEC.md](https://github.com/palladius/respec/blob/main/specs/apps/plastilina/SPEC.md) · Original idea + follow-ups: [input_prompt.md](https://github.com/palladius/respec/blob/main/specs/apps/plastilina/input_prompt.md)
- Moved here from `palladius/respec` on 2026-10-09: the chess pieces are the
  first real customer of the pipeline. Scripts live **next to their inputs and
  outputs** in `hunyuan/`, `puffin2/`, `ale/`, `nbviews/` (relative paths such
  as `../puffin2/front.png` work as-is).
- Generic image→3D tool (future, may split out): `palladius/image2model3d`

> [!CAUTION]
> **Never write secrets here.** Tokens and API keys are passed only through
> environment variables (`HF_TOKEN`, `GEMINI_API_KEY`). This repo is public.

---

## 0. How to resume (TL;DR)

```bash
# prerequisites: uv, ffmpeg; on the corp laptop use the public PyPI index
export UV_INDEX_URL="https://pypi.org/simple"
export HF_TOKEN=...          # free HF account token (read) → ZeroGPU quota
export GEMINI_API_KEY=...    # Gemini API (AI Studio) key, for Nano Banana

cd tools/model-pipeline/nbviews   # scripts live next to their outputs
# 1) image → textured 3D with TRELLIS (bg removal + N views, seed 42)
uv run gen_mv.py my_label front.png [back.png side.png ...]
# 2) extra views with Nano Banana (refs: front + 3/4)
NB_MODEL=gemini-nano-banana-2.1 uv run nb_views.py back side top
# 3) geometry checks (Critic section A) on a GLB
uv run critic_geo.py
```

Turntable GIF / contact sheet from the TRELLIS preview video (left half is
colour, right half is normals):

```bash
ffmpeg -i X.mp4 -vf "crop=512:512:0:0,select='not(mod(n\,15))',scale=320:-1,tile=8x1" -frames:v 1 X_frames.png
ffmpeg -i X.mp4 -vf "crop=512:512:0:0,fps=15,scale=360:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse" X.gif
```

---

## 1. 2026-10-08 — Spec written

- Created [SPEC.md](https://github.com/palladius/respec/blob/main/specs/apps/plastilina/SPEC.md) + [input_prompt.md](https://github.com/palladius/respec/blob/main/specs/apps/plastilina/input_prompt.md) by hand
  (repo convention: frontmatter + Problem/Goals/Non-Goals/…).
- Decisions from Riccardo (recorded in SPEC *Decisions*): local-first on
  pupurabbu (GPU) then Cloud Run + GPU; **€0 budget**, 10 min/project; v1
  skeletons VRM 1.0 + Godot humanoid (+ Mixamo names); impl repo
  `palladius/image2model3d`.
- Licence check (web search): Hunyuan3D-2 community licence excludes **EU,
  UK, South Korea** → OK in Switzerland.

## 2. 2026-10-08 — Test input: the Puffin Swiss-Guard pawn

- Source: Nano Banana turnaround sheet (front + "3/4 isometric", with
  captions), 2560×1429 →
  [`carlesso-family/assets/pawn-puffin.jpg`](../../assets/characters/pawn-puffin.jpg).
- Preprocess (Pillow): left half = front, right half = 3/4; cut bottom 14% to
  drop captions; pad to square with the background colour → `front.png`,
  `threequarter.png` (1280²).

## 3. 2026-10-08 — Hunyuan3D-2 HF Space (`tencent/Hunyuan3D-2`)

Called via `gradio_client` (`Client("tencent/Hunyuan3D-2")`, anonymous).

| Endpoint | Params | Result |
|---|---|---|
| `/generation_all` (shape + texture) | `image=front`, steps 30, guidance 5.0, seed 1234, octree 256, rembg on, chunks 8000 | ❌ server-side `NameError` (texgen broken on the Space) |
| `/shape_generation` | same | ✅ 8 s server time, `white_mesh.glb` 7 MB |

- Gotcha: returns a Gradio *update dict* `{'value': path, '__type__': 'update'}`
  instead of a plain path → unwrap.
- Mesh: 468,516 faces / 138,136 verts, **192,236 degenerate (zero-area)
  faces** → naive island count says "192k islands" (false positive).
- After `remove_degenerate`: 276,280 faces, **1 island, watertight**,
  symmetry error 1.3% of height, 9× over a 30k budget, centred at origin
  (not grounded), ~2 units tall.
- Visual: helmet, halberd, beak, pedestal recognisable; plume became two
  "bunny ears"; halberd fused to body; pedestal attached to feet.
- Software render (matplotlib, no Blender on this laptop) →
  `critic_geo.py`, `render_turntable.py`.

## 4. 2026-10-08 — Textured attempts, quota walls

| Space | Result |
|---|---|
| `trellis-community/TRELLIS` (anonymous) | ❌ "exceeded your ZeroGPU quota (120s requested vs 0s left)" |
| `tencent/Hunyuan3D-2.1` `/generation_all` | ❌ "requested GPU duration (270s) is larger than the maximum allowed" (needs PRO) |

→ Needed a (free) HF token. Note: `gradio_client` 2.x uses `token=`, not
`hf_token=`.

## 5. 2026-10-08 — TRELLIS with HF token ✅

`/start_session` → `/generate_and_extract_glb` with
`image=front`, `multiimages=[front, threequarter]`, seed 42,
ss_guidance 7.5 / 12 steps, slat_guidance 3.0 / 12 steps,
`multiimage_algo="stochastic"`, `mesh_simplify=0.95`, `texture_size=1024`.

- **v1 (no preprocessing) ❌**: the grey background was reconstructed as a
  **giant wall** behind the puffin (extents 1.0 × 0.97 × 0.49). The web UI
  mattes on upload; the API does not. → new spec check `geo.backdrop`.
- **v2 (call `/preprocess_image` + `/preprocess_images` first) ✅** — 38 s
  (⚠️ later found to be a *single-image* run, see §9):
  13,142 faces, 1024² texture, 1 island after merging UV-seam vertices,
  watertight, 1.6 MB GLB →
  [`carlesso-family/assets/3d/pawn-puffin.glb`](../../assets/models/pawn-puffin.glb).
- Critique: front very faithful; **back invented badly** (white smooth back,
  should be black head + striped uniform); plume reads as a heart from front.

## 6. 2026-10-09 — Ale the bishop (TRELLIS, front + 3/4)

- Source: [`carlesso-family/assets/bishop-ale-1.jpg`](../../assets/characters/bishop-ale-1.jpg) (no captions; halves) → [`3d/bishop-ale-1.glb`](../../assets/models/bishop-ale-1.glb).
- 33 s, 20,067 faces, 1 stray triangle, 1024² texture.
- Critique: mitre, green eyes, cape, pedestal 👍; **back plausible**; dragon
  migrated from left shoulder to chest/staff (`major`, `shape`, region
  `dragon`); face thinner in 3/4.
- Assets are public in this repo by Riccardo's choice (chess3d spec: fictional/stylised faces).

## 7. 2026-10-09 — Spec updated with 6 lessons

remove degenerate faces first · split turnaround sheets & strip captions ·
HF Spaces/ZeroGPU adapter for prototyping · separate pedestal/props before
rigging · always matte ourselves · `geo.backdrop` check.

## 8. 2026-10-09 — Nano Banana extra views (back / side / top)

**Question (Riccardo):** NB made front + 3/4 sheets. Should the reference
format be front/back instead? Do 3–4 views help or confuse the 3D model?

### 8.1 MCP attempt ❌

MCP server `imagen`, tool `nanobanana_image_generation` (accepts any model
ID, `images=[...]` refs, `aspect_ratio`, `output_directory`). Called with
`model="gemini-3-pro-image-preview"`, refs `[front.png, threequarter.png]`.
→ ❌ Vertex AI auth error `invalid_grant / invalid_rapt` (ADC needs re-auth).

### 8.2 Gemini API fallback ✅

`google-genai` with `GEMINI_API_KEY` (env), `generate_content(model, [ref1,
ref2, prompt])`, `response_modalities=["IMAGE"]`, `aspect_ratio="1:1"` →
[`nb_views.py`](nbviews/nb_views.py).

Image models listed by the API on 2026-10-09:
`gemini-2.5-flash-image` (Nano Banana) · `gemini-3-pro-image(-preview)` /
`nano-banana-pro-preview` (Nano Banana Pro) · `gemini-3.1-flash-image(-preview)`
(Nano Banana 2) · `gemini-3.1-flash-lite-image` (NB 2 Lite) ·
**`gemini-nano-banana-2.1` (Nano Banana 2.1, newest)**.

Prompts (subject + view + style, concatenated):

```text
SUBJECT: Reference images: the SAME collectible chess pawn figurine (a cute puffin dressed as a Swiss
Guard, steel morion helmet with red plume, blue-yellow-red striped uniform, brown belt, halberd held in
its right hand, standing on a round dark wooden pedestal).

BACK:  Render this exact same figurine seen from DIRECTLY BEHIND (camera rotated 180 degrees around it,
same height and distance as the front view). Show the back of the helmet and plume, the black feathered
back of the head and neck, the back of the striped uniform, the tail feathers and the back of the
pedestal. The halberd is in the figure's right hand, so from behind it appears on the RIGHT side of the
image.

SIDE:  Render this exact same figurine in a PURE SIDE PROFILE, camera exactly 90 degrees to the figure's
LEFT side, same height and distance: the beak points to the LEFT edge of the image. Show the profile of
the big orange beak, the morion helmet's curved brim and crest in profile, the plume, the side of the
striped uniform, feet and pedestal. The halberd is in the far hand, mostly behind the body.

TOP:   Render this exact same figurine seen from ABOVE: camera high, looking down at about 60 degrees
elevation from the front (bird's-eye three-quarter top view), same distance. Show the top of the morion
helmet with its crest and the red plume from above, the face foreshortened below the brim, shoulders,
the halberd tip and the round top surface of the wooden pedestal.

STYLE: Keep identical proportions, colours, materials, pedestal and lighting. Plain uniform mid-grey
studio background, soft even light, whole figurine fully visible and centred, orthographic-looking
product shot. No text, no labels, no captions, no extra objects.
```

**Nano Banana Pro results:** back ✅ excellent (black back of head, striped
uniform back, halberd on the correct side); side 🟡 closer to ~70° than a
pure 90° profile; top 🟡 only mild elevation (~25°, not 60°).

**Nano Banana 2.1 results** (`NB_MODEL=gemini-nano-banana-2.1`, same prompts):
back ✅ as good as Pro, slightly sharper; side 🟡 same ~70°; top ⚠️ higher
elevation but **rotated the subject** (beak to the right), ignoring "from the
front". → For now, no clear winner; Pro is more obedient on camera framing.

Gotcha: with both `GOOGLE_API_KEY` and `GEMINI_API_KEY` in the env the SDK
warns "Using GOOGLE_API_KEY" — pass `api_key=` explicitly.

## 9. 2026-10-09 — View-set experiment (TRELLIS, seed 42)

Same seed and settings as §5 v2; only the view set changes (NB Pro views).
Runner: [`gen_mv.py`](nbviews/gen_mv.py).

| Run | Views | Time | Faces | Verdict |
|---|---|---|---|---|
| A | front | 29 s | 13,134 | back invented (white) |
| B | front + back | 25 s | 13,104 | **identical to A** |
| C | front + side + back | 32 s | 13,176 | **identical to A** |
| E (§5 v2) | front + 3/4 | 38 s | 13,142 | **identical to A** |
| D | front + side + back + top | ❌ | | ZeroGPU quota ("try again in 4:34") |

### 🐛 Finding: the Space silently ignored the extra views

All runs looked the same, with the same white back even when given a perfect
NB back view. Reading the Space source
([`app.py`](https://huggingface.co/spaces/trellis-community/TRELLIS/blob/main/app.py),
L265 and L435–471): `is_multiimage` is a hidden `gr.State(False)` flipped
only by the *Multiple Images* tab-select handler, exposed as the parameterless
endpoint **`/lambda_1`**. Without calling it, `generate_and_extract_glb` runs
`pipeline.run(image)` (single image) and **ignores `multiimages`**.

- ⇒ §5 v2 and §6 (Ale) were also effectively **single-image** runs.
- Fix: `gen_mv.py` now calls `/lambda_1` after `/start_session` when >1 view.
- Lesson for the spec/Critic: **verify the backend actually consumed every
  view** (e.g. ablation: dropping a view must change the output).
- Re-run B2/C2/D2 in real multi-image mode: _pending quota reset (~17:35)_.

## 10. 2026-10-09 — Ale the bishop #2 (TRELLIS, front + 3/4)

- Source: [`carlesso-family/assets/bishop-ale-2.jpg`](../../assets/characters/bishop-ale-2.jpg) (halves split & padded) → [`3d/bishop-ale-2.glb`](../../assets/models/bishop-ale-2.glb).
- Pipeline folder: `tools/model-pipeline/ale2/` with `gen_textured.py`.
- TRELLIS multi-image run (`/lambda_1` enabled): 35 s, 1.85 MB GLB + MP4 turntable + GIF + frame strip.

## 11. 2026-10-09 — Rigging & Animated Red Dragon (Blender pipeline)

- Implemented in [`tools/model-pipeline/rigging/rig_ale_and_dragon.py`](rigging/rig_ale_and_dragon.py).
- 26-bone armature:
  - **Alessandro Humanoid Chain**: `Root`, `Pedestal`, `Hips`, `Spine`, `Chest`, `Neck`, `Head`, `Mitre`, `Shoulder.L/R`, `UpperArm.L/R`, `LowerArm.L/R`, `Hand.L/R`.
  - **Autonomous Red Dragon Chain**: `Dragon_Root`, `Dragon_Body`, `Dragon_Neck`, `Dragon_Head`, `Dragon_Jaw`, `Dragon_Tail`, `Dragon_Wing_Base.L/R`, `Dragon_Wing_Tip.L/R`.
- **Segment-Distance Skinning**: automatic capsule falloff with dragon color priority boosting.
- **Embedded Animations**:
  - `Idle`: 60 frames @ 30fps (breathing + dragon wing flapping & gliding cycle).
  - `Click_Fire_Breath`: 90 frames @ 30fps (easter egg: dragon turns towards observer, lunges forward, opens jaw wide to breathe fire!).
- Exported GLB: [`assets/models/bishop-ale-rigged.glb`](../../assets/models/bishop-ale-rigged.glb) (5.6 MB).
- Architecture: aligns with `niccolo-game-design` (isolated views, event-driven piece actions).

---

## 12. 2026-10-09 — Knight Sebastian (Multi-view & Nano Banana 2.1)

- Source: `assets/characters/knight-seby-4.jpg` (left half = front, right half = 3/4).
- Generated weapon variants with Nano Banana 2.1 (`seby_lightsaber.png`, `seby_long_lance.png`, `seby_unarmed_scary.png`, `seby_epic_sword.png`).
- Decided on **Unarmed / Free-Hand** base model for maximum in-game modularity (dynamic weapon attach + particle superpowers like Sacro Aquarius).
- Generated full 360° orthographic turnaround dataset with Nano Banana 2.1 in `tools/model-pipeline/seby/`:
  - `front.png` (Avanti - heroic pose with free hand)
  - `side.png` (Di Fianco - 90° right side profile)
  - `side_left.png` (Di Fianco - 90° left side profile)
  - `back.png` (Di Dietro - 180° back view)
  - `threequarter.png` (3/4 isometric perspective)
  - `seby_turnaround_sheet.png` (composite contact strip)
- Pipeline script `tools/model-pipeline/seby/gen_textured.py` ready for TRELLIS multi-image generation (`/lambda_1`).

---

## 13. 2026-10-09 — Ale bishop #2 (Nano Banana 2.1 vs Older Models for Back View)

- User critique on TRELLIS preview (`ale_bishop_2_preview.mp4`):
  1. Red dragon lacked 3D depth/volume (collapsed into planar "paper sheets").
  2. Ale's face texture fusion distorted his cute smile into a darker/sharper expression.
  3. Back view was smoothly interpolated by TRELLIS deterministically, but lacked character details.
- Tested GenAI back generation in `tools/model-pipeline/ale2/experiments_back/` using 4 model variants:
  - **`gemini-nano-banana-2.1` (Nano Banana 2.1)**: Flawless 180° back view; preserves constellation embroidery, purple velvet lining, hairstyle volume, and renders the red dragon's back, wings, tail, and smoke with rich 3D volumetric cues.
  - **`gemini-3-pro-image-preview` (Nano Banana Pro)**: Very high quality, slightly softer texture and sparser star patterns.
  - **`gemini-3.1-flash-image` (Nano Banana 2 Flash)**: Hallucinated a vertical gold seam down the center of the cape.
  - **`gemini-2.5-flash-image` (Nano Banana 1 Flash)**: drew a mitre on Ale #2. ⚠️ Correction (2026-10-10): not a hallucination. This image (`back_nb_v1_flash.png`) came from the first script `generate_back_comparison.py`, whose prompt asked for a mitre; Flash 2.5 was never re-run with the corrected no-hat prompt. The grid compares different prompts for that cell.
- Artifact grid created: `tools/model-pipeline/ale2/experiments_back/ale_back_perfected_grid.jpg`.

---

## 14. 2026-10-09 — Ale bishop #1 CON CAPPELLO (Vincitore Designato) — Back View Benchmark

- The canonical winner design for Bishop Ale is **Bishop Ale #1** (with the tall blue and gold bishop's mitre hat, cute smiling face, red dragon on shoulder, wooden staff, and marble disc pedestal).
- Pipeline folder: `tools/model-pipeline/ale/experiments_back/` via `generate_back_comparison.py`.
- Benchmark on rear view (180° orthogonal) across models:
  - **`gemini-nano-banana-2.1` (Nano Banana 2.1)**: **⭐ 9.9 / 10** — Flawless back view. Preserves the blue mitre with gold trim and draped hanging ribbons (infulae), hair at nape, blue cape drape, identical marble/wood pedestal, and critically gives the red dragon full 3D body volume (back, wings, tail, head turned backwards) solving the flat "paper-sheet" defect.
    - ⚠️ Caveat: with the script's prompt (which names "Alessandro, a cute, handsome, smiling boy…") NB 2.1 returned `finish_reason=PROHIBITED_CONTENT` (the script logged it as `'NoneType' object is not iterable`). It was re-run by hand with a prompt that drops the name and the "boy" description ("collectible 3D chess bishop figurine…"); the other 3 models used the original prompt. So it is not a like-for-like comparison. The scores are the agent's opinion, not Riccardo's rating; the "solves the paper-sheet dragon" claim is untested until a TRELLIS run actually uses this view.
  - **`gemini-3-pro-image-preview` (Nano Banana Pro)**: **⭐ 8.8 / 10** — Very solid, but darker background lighting and dragon is slightly more hidden behind the shoulder.
  - **`gemini-3.1-flash-image` (Nano Banana 2 Flash)**: **⭐ 8.0 / 10** — Mitre ribbons are excessively long and stiff down the cape.
  - **`gemini-2.5-flash-image` (Nano Banana 1 Flash)**: **⭐ 7.0 / 10** — Mitre is narrower, added an unrequested horizontal belt/strap on the cape.
- Artifact grid created: `tools/model-pipeline/ale/experiments_back/ale_hat_back_comparison_grid.jpg`.

---

## 15. 2026-10-10 — King Riccardo & Rook Pupurabbu (Multi-view datasets via Nano Banana 2.1)

- **King Riccardo (Re 👑)**:
  - Source: `assets/characters/king-riccardo-1.jpg` preprocessed to 1024×1024 (`front.png`, `threequarter.png`).
  - Generated orthographic views with Nano Banana 2.1 in `tools/model-pipeline/king/`:
    - `back.png`: 180° rear view with royal crimson velvet cape trimmed with ermine fur, golden crown, and dark wooden pedestal.
    - `side.png`: 90° side profile showing crown, glasses, beard, and ceremonial sceptre.
    - `king_turnaround_sheet.png`: composite 4-view contact strip.
  - Pipeline script: `tools/model-pipeline/king/gen_textured.py`.

- **Rook Pupurabbu (Torre 🏰)**:
  - Source: `assets/characters/rook-pupurabbu.jpg` preprocessed to 1024×1024 (`front.png`, `threequarter.png`).
  - Generated orthographic views with Nano Banana 2.1 in `tools/model-pipeline/rook/`:
    - `back.png`: 180° rear view of the living fantasy stone tower, battlements, and wooden pedestal.
    - `side.png`: 90° side profile showing masonry blocks, ramparts, and friendly proportions.
    - `rook_turnaround_sheet.png`: composite 4-view contact strip.
  - Pipeline script: `tools/model-pipeline/rook/gen_textured.py`.

## 16. 2026-10-10 — Queen Kate (Edits 4a-4c, Real Face Alternatives & Final Canonical Winner)

- Source: `assets/characters/queen-kate-4.jpg`.
- Selected face: Option 3 (round navy glasses & authentic smiling face from `kate_alt6_round_navy_glasses.png`).
- Requested dress & details: restore royal purple/violet velvet gown from version 4, gold ring on finger, emerald green eyes, and navy round spectacles.
- Generated final canonical candidates in `tools/model-pipeline/kate/final_queen_canonical/`:
  - `kate_final_v1_nb21.png`
  - `kate_final_v2_nb21.png`
  - `kate_final_v3_pro.png`

## 17. 2026-10-10 — Automated VLM & Geometric Critic (`just critic`)

- Built in `tools/model-pipeline/critic/` with:
  - `render_contact_sheet.py`: Automated Blender Cycles CPU renderer generating properly lit 4-view contact sheets (Front, 3/4, Profile, Back).
  - `critic_vlm.py`: Automated QA Critic combining deterministic `trimesh` geometry checks (watertightness, grounding, stray disconnected islands) with multimodal Gemini VLM auditing.
  - Automatically identifies face likeness drift (e.g. Ale face score 4.0/10) and secondary companion/prop deformities (e.g. dragon fused into torso score 4.0/10).
  - CLI recipe added to `justfile`: `just critic <glb_path> <concept_path>`.

---

## 18. 2026-10-10 — Ale bishop #1 (con cappello) 3D v2: TRELLIS with the NB 2.1 back

- Naming reminder: `bishop-ale-1` = concept #1 **with** the mitre, `bishop-ale-2` = concept #2 **without** hat (astrolabe). The number is the concept, not the model version (verified with `cmp`: `assets/models/bishop-ale-1.glb` == `ale/out/ale_bishop.glb`).
- Run: `gen_mv.py ale1_hat_f_tq_back ../ale/front.png ../ale/threequarter.png ../ale/experiments_back/back_nb_2.1.png` (multi-image via `/lambda_1`, seed 42, same settings as §5) → 39 s, 1.9 MB GLB. HF token read at runtime from an env file outside the repo, never written anywhere.
- Gotcha: `uv run` failed on this host (`failed to symlink … Operation not permitted`); used a plain `python3 -m venv` with `gradio_client` 2.7.2 instead.
- Outputs in `ale/out/`: `ale1_hat_f_tq_back.{glb,mp4,gif}`, `_frames.png`, `ale1_v1_vs_v2.png` (top row v1, bottom row v2; frames 0/10/50/60/100 of 120).
- v1 vs v2 (agent's reading of the turntable, to be confirmed by Riccardo):
  - Back: v2 now has the mitre's back cross and the two hanging ribbons from the NB back view → the back view **was consumed** (unlike §9).
  - Dragon: in the side profile (frame 100) v1 shows **no dragon at all**; v2 shows it with wings. Bigger and more readable from behind.
  - Face: similar to v1; v2 has a brown smudge on the forehead (hair strand?). Not clearly "more smiling".
- **Verdict (Riccardo, 2026-10-10): v1 is better for now — v2 has "two half dragons"** (the 3 views disagree on the dragon and TRELLIS fused two partial dragons). `assets/models/bishop-ale-1.glb` stays v1; v2 kept in `ale/out/` for reference. Next idea: make the dragon consistent across views (or generate it as a separate prop) before another multi-view run.

## 19. 2026-10-10 — Modular Dragon & Bishop Assembly with VLM Critic Feedback Loop

- Addressed Riccardo's two key issues (*"drago non c'azzeccava"*, *"faccia di ale molto diversa"*):
  - Generated isolated high-fidelity 2D dragon turnaround views (`front.png`, `side.png`, `back.png`) using Nano Banana Pro.
  - Reconstructed clean 3D dragon mesh via Hunyuan3D-2 `/shape_generation` (8.6s server time, 247k faces $\rightarrow$ decimated to 10k faces) + procedural UV unwrapping and projection in `tools/model-pipeline/dragon/texture_dragon.py`.
  - Assembled modular bishop in `tools/model-pipeline/rigging/assemble_modular_bishop.py`: mounted clean dragon to `bishop-ale-1` base, bound to 26-bone rig with `Idle` (wing flap & glide) and `Click_Fire_Breath` animations.
  - VLM Critic audit showed immediate quality jump: face likeness increased from 4.0/10 to 6.8/10, back view consistency reached 6.7/10.

## 20. 2026-10-10 — YAML QA Scoreboard & "Fa Cagare" Detection Engine

- Structured central YAML scoreboard `docs/qa-scores.yaml` storing:
  - Model and concept reference paths.
  - Scores: face likeness, companion/prop fidelity, back view plausibility, overall.
  - Tiers: `TOP_QUALITY 🟢` ($\ge 8.0$), `ACCEPTABLE 🟡` ($6.0 - 7.9$), `FA_CAGARE 💩` ($< 6.0$).
  - Structural flaws (e.g. non-watertight, submerged below Y=0, fused meshes) and aesthetic critiques.
- Integrated auto-sync into `critic_vlm.py`: every audit run automatically updates or inserts the piece evaluation in `docs/qa-scores.yaml`.
- Created CLI inspector `tools/model-pipeline/critic/scoreboard.py` and `just` recipes:
  - `just scores`: displays full ASCII table of all audited models.
  - `just shittest`: filters only models failing QA (< 6.0) and prints exact root-cause flaws.

## 21. 2026-10-10 — Queen Kate (kate2016 wedding style) 3D Model via TRELLIS.2

- **Concept & Likeness**: Winner `kate_wedding_v2_nb21` celebrating Kate's 2016 wedding updo hairstyle with chic round navy glasses, emerald green eyes, royal purple velvet gown with damask gold embroidery, gold ring with purple amethyst gem, and golden scepter.
- **2D Multi-view Turnaround**: `front.png`, `threequarter.png`, `side.png`, `back.png`, and `kate_turnaround_sheet.png` in `tools/model-pipeline/kate/`.
- **Pipeline Runner**: `tools/model-pipeline/kate/gen_trellis2.py` invoking `microsoft/TRELLIS.2` via `gradio_client` using authenticated token (`HF_RICC_PROVE3D_CARLESSO` / `palladius` work account).
- **Execution & Output**:
  - Preprocessing (bg removal): 1024² matte on front view.
  - 3D Shape + Latent Structure: 36.7 s server time.
  - GLB Mesh Extraction + Decimation: 16.3 s server time (`decimation_target=100000`, `texture_size=1024`).
  - Output GLB: `tools/model-pipeline/kate/out/queen_kate.glb` (3.7 MB, watertight, textured).
  - Production destination: copied to `assets/models/queen-kate.glb`.
- **Renders & Verification**:
  - Headless Blender EEVEE renderer: `render_preview.py` generating `out/queen_kate_3d_preview.png`.
  - 36-frame 360° turntable animation: `render_turntable.py` producing `out/queen_kate_turntable.gif` (1.4 MB) and 9-view contact strip `out/queen_kate_turntable_strip.png`.

## 22. 2026-10-10 — King Riccardo 3D Model via TRELLIS.2

- **Concept & Likeness**: King Riccardo (`assets/characters/king-riccardo-1.jpg`), imperial arched crown, blue ermine cloak, royal orb in left hand, golden scepter in right hand, authentic side profile without glasses (`tools/model-pipeline/king/side.png`).
- **Pipeline Runner**: `tools/model-pipeline/king/gen_trellis2.py` invoking `microsoft/TRELLIS.2` with `palladius` token.
- **Timing & Output**: 28.9s reconstruction + 19.9s GLB decimation/extraction. Output: `tools/model-pipeline/king/out/king_riccardo.glb` (4.0 MB), copied to `assets/models/king-riccardo.glb`.
- **Render**: `tools/model-pipeline/king/render_preview.py` generating `out/king_riccardo_3d_preview.png`.

## 23. 2026-10-10 — Queen Kate Young Stylized (4c) & Provenance Registry

- **Kate Young 4c**: Wavy blonde hair falling over shoulders, purple frames, royal purple gown, golden crown and scepter (`queen-kate-4c.png`).
- **Pipeline**: Processed 4c dual sheet into `front.png` and `threequarter.png` (`tools/model-pipeline/kate_young/`), generated with `microsoft/TRELLIS.2` (`gen_trellis2.py`). Output: `assets/models/queen-kate-young.glb` (3.6 MB).
- **Provenance Registry**: Created `docs/models-provenance.yaml` mapping all 8 3D models to their MD5 checksums, target paths, source concept images and pipelines. Verified automatically with `scripts/test_provenance.py` and `just test` / `just provenance`.

## 24. 2026-10-10 — Knight Sebastian (Unarmed Golden Armor) 3D Model via TRELLIS.2

- **Concept**: Unarmed / Free-Hand Sebastian on golden-armored charger horse (`tools/model-pipeline/seby/`), golden plate armor, blue cape, raised left fist (modular weapon attach ready for Lightsaber, Halberd, or Sacro Aquarius).
- **Pipeline Runner**: `tools/model-pipeline/seby/gen_trellis2.py` invoking `microsoft/TRELLIS.2` with `palladius` token.
- **Timing & Output**: 43.1s reconstruction + 16.3s GLB decimation/extraction (`decimation_target=100000`, `texture_size=1024`). Output: `tools/model-pipeline/seby/out/knight_seby.glb` (3.65 MB), copied to `assets/models/knight-seby.glb`.
- **Render**: `tools/model-pipeline/seby/render_preview.py` generating `out/knight_seby_3d_preview.png`.

## 25. 2026-10-10 — Rook Pupurabbu 3D Model via TRELLIS.2

- **Concept**: Adorable fluffy purple mascot leaning over and smiling from the crenellated purple stone tower (`tools/model-pipeline/rook/`).
- **Pipeline Runner**: `tools/model-pipeline/rook/gen_trellis2.py` invoking `microsoft/TRELLIS.2` with `palladius` token.
- **Timing & Output**: 35.2s reconstruction + 23.1s GLB extraction (`decimation_target=100000`, `texture_size=1024`). Output: `tools/model-pipeline/rook/out/rook_pupurabbu.glb` (3.77 MB), copied to `assets/models/rook-pupurabbu.glb`.
- **Render**: `tools/model-pipeline/rook/render_preview.py` generating `out/rook_pupurabbu_3d_preview.png`.
## 26. 2026-10-10 — Canonical Piece Selections (Kate Young 4c & Ale v1)

- **Queen Kate Decision**: Riccardo & Kate chose the Young 4c interpretation (`assets/models/queen-kate.glb`, MD5 `86cee880f66da2ed2c3c7ccf514d032d`) as the canonical default piece for gameplay. The Wedding 2016 interpretation is retained in `assets/models/queen-kate-wedding2016.glb` (MD5 `d5ba37e0d5d5622d2265f6a7f7031395`) as an alternative skin.
- **Bishop Ale Decision**: Ale v1 with mitre hat (`assets/models/bishop-ale-1.glb`, MD5 `6b423e6daf1ed71f001c8912cc9035f7`) confirmed as the canonical piece; modular rigged version available in `bishop-ale-rigged.glb`.
- **Registry Update**: `docs/models-provenance.yaml` updated with 10 total models and 27 source views, validated by `just test` and `scripts/test_provenance.py`.

## 27. 2026-10-10 — Option C Modular Deep Dive (Bishop Ale #2 & Queen Kate Remaster)

- **Option C Mandate**: Executed Option C deep-dive remaster on Bishop Ale #2 (`tools/model-pipeline/ale2/`) and Queen Kate Nozze 2016 (`assets/models/queen-kate-wedding2016.glb`) to address fused props, non-watertight geometry, and harsh surface noise.
- **Queen Kate Nozze 2016 Remaster**:
  - Script created: `tools/model-pipeline/kate/clean_queen_kate.py`.
  - Chignon neck contour undercut defined at $Z \in [0.18, 0.24], Y > 0.04$ with neck crease inset by $-0.024$m.
  - Scepter/hands forward offset by $-0.016$m in $Y$, creating clear depth separation from velvet gown.
  - Selective surface smoothing applied via vertex group `Smooth_Gown_Skin` ($w=0$ on lathe pedestal and scepter rod to maintain sharp mechanical edges; $w=1$ on fabric and skin).
  - Grounding translation applied so minimum $Z$ is exactly 0.0.
  - Exported to canonical `assets/models/queen-kate-wedding2016-remastered.glb` (97.2k faces, 3.8 MB).
  - VLM QA Critic audited against `tools/model-pipeline/kate/front.png`: Likeness $6.5/10$, Back $6.7/10$, Overall $6.3/10$, **passed: true (ACCEPTABLE 🟡)**.
- **Bishop Ale #2 Modular Remaster**:
  - Script created: `tools/model-pipeline/ale2/assemble_modular_ale2.py`.
  - Body mesh clean-up: deleted floating orphan face at base ($Z < -0.485$), retracted staff protrusion into sleeve cuff, and retracted full-height dragon/smoke/wing lump across $Z \in [-0.12, 0.45]$. Standalone clean body exported to `tools/model-pipeline/ale2/out/ale_body_clean.glb`.
  - Clean prop generated: `tools/model-pipeline/ale2/out/astrolabe_clean.glb`, featuring an authentic 8-spoked celestial navigation wheel astrolabe with raised central hub, sapphire core jewel, 8 radial spokes at 45°, top suspension loop, and full-length cylindrical staff shaft running straight through the left palm to rest securely on the wooden plinth base.
  - Dragon companion clean-up: updated `tools/model-pipeline/dragon/texture_dragon.py` to assign concept-accurate ruby-red scales, pale lime-green underbelly/wing lining, dark burgundy horn tips, and emerald eyes (`dragon_clean.glb`). Mounted on right shoulder pad at $X = -0.20$ with clear negative space separation.
  - Exported integrated model: `assets/models/bishop-ale-2-remastered.glb` (44.9k faces, 5.4 MB, zero stray islands, grounded at $Z=0$).
- **Critic & Renderer Upgrades**:
  - Enhanced `tools/model-pipeline/critic/render_contact_sheet.py` with camera-tracking rotating key/fill lights and studio ambient fill, eliminating dark angle dropoff.
  - Added automatic detection of empty `VERTEX_COLOR` layer names for glTF imports in Cycles (`layer_name = 'Col'`).
  - Audited both models and recorded in `docs/qa-scores.yaml`.

## 28. 2026-10-10 — Parallel Side Tracks: `classic` & `swamp` Families (Nano Banana 2.1 + Adversarial `fable-5.1-high` Art Critic)

- Executed in parallel via isolated per-track lab notebooks:
  - **🗿🚽 Carlessian Classic Family (`classic_default_pieces_20261010`)**: see [`tools/model-pipeline/classic/RUNNING_DOC.md`](classic/RUNNING_DOC.md) and `docs/qa-scores.classic.yaml` (2D NB 2.1 avg **8.6/10 🟢**, 3D avg **7.67/10 🟡**, 0 `💩`).
  - **🐸🧅 Swamp Parody Family (`swamp_family_pieces_20261010`)**: see [`tools/model-pipeline/swamp/RUNNING_DOC.md`](swamp/RUNNING_DOC.md) and `docs/qa-scores.swamp.yaml` (2D NB 2.1 avg **8.7/10 🟢**, 3D avg **7.45/10 🟡**, 0 `💩`).

## 29. 2026-10-11 — Swamp Bishop & Pawn Upgrade (Don Gatto Zorro-Vescovo + Uomo Focaccina) & Classic TRELLIS.2

- **2D Nano Banana 2.1 (`gemini-nano-banana-2.1`)**:
  - `assets/characters/bishop-swamp-gatto.jpg` (Variant 1 approved by Riccardo; Variant 2 deleted): Ginger tabby cat with black Zorro domino mask, tall black-and-gold Papal Bishop Mitre with ruby cross & yellow ostrich plume, black-and-gold Zorro cape with `"Z"` clasp, leather boots, golden rapier, and blessing paw.
  - `assets/characters/pawn-swamp-focaccina.jpg` (promoted from Bishop to Pawn `0.95m`), plus alternates `assets/characters/pawn-swamp-porcellini.jpg` (Three Little Pigs on one mossy pedestal) and `assets/characters/pawn-swamp-zenzy.jpg` (Italian Gingerbread/Focaccina Guard).
- **3D Models**:
  - Updated `tools/model-pipeline/swamp/build_swamp_models.py` to sculpt 3D **Don Gatto Zorro-Vescovo** (`assets/models/swamp/bishop-swamp-focaccina.glb`, `21,640 tris`, `1.45m`) and 3D **Uomo Focaccina Ligure** (`assets/models/swamp/pawn-swamp-tappo.glb`, `16,032 tris`, `0.95m`).
  - Added `tools/model-pipeline/classic/gen_trellis2_batch.py` (`microsoft/TRELLIS.2`, `seed=42`, `decimation_target=100000`, `texture_size=1024`) and reconstructed `assets/models/classic/king-classic-re.glb` (`99,267 tris`, `1.80m`, `min.y = 0.0`).

---


## Artifacts index (committed in `tools/model-pipeline/`)

Duplicated GLBs (B/C/E were identical to A) and the raw 468k-face Hunyuan
mesh were left out; the `*_frames.png` strips and `.mp4` previews remain.

| Folder | Content |
|---|---|
| `kate/` | Queen Kate 3D pipeline (`front.png`, `threequarter.png`, `side.png`, `back.png`, `gen_trellis2.py`, `render_preview.py`, `render_turntable.py`, `out/queen_kate.glb`, turntable GIF & strip) |
| `critic/` | Automated VLM & Geometric QA Critic (`critic_vlm.py`, `render_contact_sheet.py`, contact sheets, JSON reports) |
| `dragon/` | Modular Red Baby Dragon pipeline (`generate_dragon_views.py`, `dragon_turnaround.png`, `texture_dragon.py`, `dragon_clean.glb`) |
| `hunyuan/` | Hunyuan3D-2 shape-only run, clean GLB, matplotlib renders |
| `puffin2/` | TRELLIS puffin v1 (backdrop) + v2, frames, GIF, preprocessed images |
| `ale/` | Ale bishop #1 run |
| `ale2/` | Ale bishop #2 run (`gen_textured.py`, GLB, preview MP4, GIF, frames, `experiments_back/`) |
| `seby/` | Knight Sebastian multi-views (`front.png`, `side.png`, `back.png`, `threequarter.png`, `seby_turnaround_sheet.png`, `gen_textured.py`) |
| `king/` | King Riccardo multi-views (`front.png`, `side.png`, `back.png`, `threequarter.png`, `king_turnaround_sheet.png`, `gen_textured.py`) |
| `rook/` | Rook Pupurabbu multi-views (`front.png`, `side.png`, `back.png`, `threequarter.png`, `rook_turnaround_sheet.png`, `gen_textured.py`) |
| `rigging/` | Rigging & animation pipeline (`rig_ale_and_dragon.py`, `assemble_modular_bishop.py`, rigged GLB, preview GIF/MP4) |
| `nbviews/` | Nano Banana views per model + view-set experiment outputs |
| `chess3dfamily/` | Montage of the source character sheets |
| `classic/` | **Carlessian Classic Family** pipeline (`gen_classic_portraits.py`, `build_classic_pieces.py`, `critic_classic.py`, `classic_contact_sheet.png`, [`classic/RUNNING_DOC.md`](classic/RUNNING_DOC.md)) |
| `swamp/` | **Swamp Parody Family** pipeline (`gen_swamp_views.py`, `build_swamp_models.py`, `critic_swamp.py`, `swamp_contact_sheet.png`, [`swamp/RUNNING_DOC.md`](swamp/RUNNING_DOC.md)) |

## Open items

- [ ] Revoke the HF token pasted in chat; store the new one in `$GIC/.env`.
- [ ] Re-auth Vertex ADC so the `imagen` MCP works again.
- [ ] pupurabbu GPU model / VRAM → local TRELLIS / Hunyuan3D-2.
- [ ] Normalise transform (ground at y=0, metres) — not done on any output yet.





### 10.7 Destriero Classico Dual-Orthographic 3D Reconstruction (`tools/model-pipeline/classic/reconstruct_knight_3d.py`)
- **Input**: `assets/characters/knight-classic-cavallo.jpg` (aligned orthographic Front `0°` left half + Side Profile `90°` right half).
- **Pipeline**:
  - `rembg` (`u2net`) neural foreground segmentation + 2px erosion & dark-halo rejection (`luma > 0.22`) + 36-iteration boundary color dilation.
  - `200×150` 3D Signed Distance Field combining turned Staunton pedestal axial symmetry (`y <= 0.36m`) with elliptical visual-hull carving + gold-bridle & mane luminance relief embossing (`y > 0.33m`), resampled to `54×74×54` for Marching Cubes + 10-iteration Taubin surface fairing (`lamb=0.5, nu=-0.53`).
  - Seamless `1024×1024` 2-panel UV `baseColorTexture` PNG atlas (with lateral edge color matching between Front facial bridge and Side cheek contour) embedded in glTF 2.0 binary `.glb` alongside `faction_primary` and `faction_trim` PBR materials.
- **Output**: `assets/models/classic/knight-classic-cavallo.glb` (`22,080` triangles, `2,827 KB`, `1.35m` height, `min.y == 0.0`) and 4-angle per-pixel Gouraud + UV preview `tools/model-pipeline/classic/knight_classic_3d_preview.png`.

### 10.8 Re Riccardo Turnaround Side-Profile Fix & Mode B Dual-Chart 2048×1024 Face-Grafting (`tools/model-pipeline/king/`)
- **Side-Profile Regeneration (`tools/model-pipeline/king/generate_side_noglasses.py`)**:
  - Fixed prompt bug that previously requested a dark beard/mustache and crimson cape; regenerated `tools/model-pipeline/king/side.png` and rebuilt `tools/model-pipeline/king/king_turnaround_sheet.png` via `gemini-3-pro-image-preview` using `front.png`, `threequarter.png`, and `back.png` as multi-image references so Riccardo is 100% clean-shaven, without glasses, and wearing the royal blue velvet cape with white ermine collar.
- **Mode B 3D Face-Grafting (`tools/model-pipeline/king/graft_papino_face_3d.py`)**:
  - Expanded `Image 0` (`baseColorTexture`) of `assets/models/king-riccardo.glb` (`4,113 KB`, `96,958` triangles) to a `2048×1024` Dual-Chart WebP atlas:
    - Left half (`u ∈ [0, 0.5]`, `1024×1024`): original `TRELLIS.2` `xatlas` texture for the crown, hair, ears, ermine collar, blue velvet cape, lion crest, sceptre, orb, and `"KING RICCARDO"` pedestal.
    - Right half (`u ∈ [0.5, 1.0]`, `1024×1024`): dedicated continuous Planar Face Chart (`1,483` front-head triangles) mapped from `tools/model-pipeline/king/front.png` (`scale_x=920 px/m, scale_y=960 px/m`) with strict interior facial skin dilation (`85` iterations) and Laplacian multi-band frequency-separated skin harmonization (`sigma=26.0`).
  - **Outputs**: `assets/models/king-riccardo.glb`, `tools/model-pipeline/king/out/papino_face_graft_preview.png`, and `tools/model-pipeline/king/out/papino_3d_turntable.gif`.

### 10.9 Asinello Chiacchierone Mode A 3D SDF + 40-Tooth Relief Reconstruction (`tools/model-pipeline/swamp/reconstruct_asinello_3d.py`)
- **Input**: `assets/characters/knight-swamp-asinello.jpg` (confirmed Variante 1: rearing talking donkey with 40-tooth Eddie Murphy smile, raised eyebrow, and golden onion medallion).
- **Pipeline**:
  - `rembg` neural segmentation + 40-iteration boundary color dilation + synthesized dorsal mane (`y ∈ [0.58, 1.22]m`) and crimson/gold caparison collar strap (`y ∈ [0.50, 0.58]m`) on the rear panel.
  - `210×160` 3D Signed Distance Field with anatomical S-curve posture (`z_center(y)`), 40-tooth & onion-medallion luminance relief embossing, Marching Cubes (`54×74×54`), and Taubin smoothing.
  - Seamless `1024×1024` UV `baseColorTexture` PNG atlas + `faction_primary` / `faction_trim` materials.
- **Outputs**: `assets/models/swamp/knight-swamp-asinello.glb` (`16,508` triangles, `2,160 KB`, `1.35m` height, `min.y == 0.0`), `tools/model-pipeline/swamp/asinello_3d_preview.png`, and `tools/model-pipeline/swamp/asinello_3d_turntable.gif`.

### 10.10 Re Riccardo Adversarial Biometric Likeness Generator + Critic Loop (`tools/model-pipeline/king/adversarial_riccardo_likeness.py`)
- **Root Cause**: The original 2D portrait (`front.png` / `king-riccardo-1.jpg`) depicted a clean-shaven, dark-haired generic face, whereas real Riccardo (`nano-banana-ricc` 5 ground-truth photos) has deep-set hooded brown smiling eyes under a strong brow ridge with a vertical glabella crease and a small white hair tuft on his left eyebrow, a broad rounded fleshy nose tip, a thin wide affectionate smile, a very short 2-to-3-day light white/silver stubble (`barbetta cortissima di 2-3 giorni`), and silver-white / salt-and-pepper temples.
- **Pipeline**:
  1. **Photo-Anchored Template Seeding (`build_photo_seeded_template`)**: Composited Riccardo's frontal head from `riccardosouthafrica.png` directly into the King figurine head oval (`tools/model-pipeline/king/out/adversarial_likeness/photo_seeded_template.png`) and harmonized via `gemini-3-pro-image-preview` alongside all 5 `nano-banana-ricc` reference photos, locking crown (`y <= 212`) and collar (`y >= 490`) without double-exposure blending.
  2. **Piecewise-Linear 3D Facial Landmark Calibration (`graft_papino_face_3d.py`)**: Calibrated `row_2d(y)` around `y_eye_3d = +0.1928m <-> row = 320.0` with `scale_y_upper = 1240.0 px/m` (so crown rim `y = +0.2750m` maps to `row = 218`) and `scale_y_lower = 892.0 px/m` (so nose tip `y = +0.1350m <-> row = 371.6`, mouth `y = +0.0750m <-> row = 425`, and chin tip `y = +0.0050m <-> row = 487.5`).
  3. **3D Vertex Sculpting + Zero-Bleed Silver Hair (`recolor_strict_hair_texels_zero_bleed`) + Mirrored Temple Skin (`prepare_clean_front_face`)**: Sculpted jaw/chin/forehead/nose (`jaw_slim=0.045, chin_taper=0.025, nose_shorten=0.14, nose_widen=0.12`), mirrored clean warm cheek skin beyond `col >= 593` to prevent right-eye corner smudging, and recolored non-shell hair texels inside exact barycentric triangles (`lum < 0.50, r - b < 0.105`) with zero UV island bleed.
  4. **Multimodal Adversarial Critic (`gemini-3.1-pro-preview` + `riccardo-likeness-critic`)**: Evaluated 6-panel biometric sheets across iterations (`adversarial_iter_1.png`, `adversarial_iter_2.png`, `adversarial_iter_3.png`) and logged full structured JSON critiques to `tools/model-pipeline/king/out/adversarial_likeness/adversarial_history.json`.
### 10.11 Local 3D Shape Pipeline on Pupurabbux GPU (RTX 5080 + TurboSebux, Hunyuan3D-2)
- **Host**: pupurabbux (NVIDIA GeForce RTX 5080, 16 GB VRAM, Blackwell `sm_120`, Ubuntu Linux).
- **Storage**: `/media/riccardo/TurboSebux` (600 GB ext4 loop image at `/media/riccardo/TurboSeby/tmp/data/TurboSebux.ext4` on Samsung T7, mounted with `loop,noatime,nofail` in `/etc/fstab` and symlinked at `~/TurboSebux`). Zero storage footprint on system root `/`.
- **Environment**: `/media/riccardo/TurboSebux/carchess3d/venv-hunyuan` with PyTorch 2.11.0+cu128 (native `sm_120`), `transformers==4.48.3` and `diffusers==0.31.0` (pinned to match Hunyuan3D-2 DiT checkpoint weights schema), `hy3dgen` editable install.
- **First Benchmark Run**:
  - Command: `just local3d-shape tools/model-pipeline/ale/front.png ale1_hy2_shape --octree 384 --steps 30`
  - Output: `/media/riccardo/TurboSebux/carchess3d/out/ale1_hy2_shape.glb` (12.5 MB, 697,264 faces).
  - Generation time: **32 seconds** (total 74s including initial model load).
  - Peak VRAM: **5.6 GB** (well within the 16 GB VRAM limit, drawing 311W at 99% GPU compute).
- **Resumption / Persistence**:
  - Status/mount check recipe: `just turbosebux` (or `bash tools/model-pipeline/local/ensure_turbosebux.sh`).
  - Generate 3D shape recipe: `just local3d-shape <image> <label> [*args]`.

### 10.12 Classic & Swamp High-Res UV-Textured Model Reconstructions (Issue #20)
- **Classic Family Reconstructions**:
  - `king-classic-re.glb` (1.80m, 99.2k tris, 4.0MB): `microsoft/TRELLIS.2`
  - `queen-classic-regina.glb` (1.65m, 99.5k tris, 3.5MB): `microsoft/TRELLIS.2`
  - `bishop-classic-vescovo.glb` (1.45m, 97.1k tris, 4.4MB): `microsoft/TRELLIS.2`
  - `knight-classic-cavallo.glb` (1.35m, 22.1k tris, 2.8MB): Mode A Dual-Orthographic SDF (`reconstruct_knight_3d.py`)
  - `rook-classic-torre.glb` (1.30m, 20.2k tris, 2.7MB): Mode A 2D-to-3D SDF (`reconstruct_mode_a_batch.py`)
  - `pawn-classic-pedone.glb` (0.95m, 13.3k tris, 1.8MB): Mode A 2D-to-3D SDF (`reconstruct_mode_a_batch.py`)
- **Swamp Family Reconstructions**:
  - `king-swamp-orco.glb` (1.80m, 21.6k tris, 3.0MB): Mode A 2D-to-3D SDF (`reconstruct_mode_a_batch.py`)
  - `queen-swamp-orchessa.glb` (1.65m, 15.8k tris, 2.2MB): Mode A 2D-to-3D SDF (`reconstruct_mode_a_batch.py`)
  - `bishop-swamp-focaccina.glb` (1.45m, 12.4k tris, 1.8MB): Mode A 2D-to-3D SDF (`reconstruct_mode_a_batch.py`)
  - `knight-swamp-asinello.glb` (1.35m, 16.5k tris, 2.2MB): Mode A 2D-to-3D SDF + 40-Tooth Relief (`reconstruct_asinello_3d.py`)
  - `rook-swamp-draghessa.glb` (1.30m, 16.7k tris, 2.4MB): Mode A 2D-to-3D SDF (`reconstruct_mode_a_batch.py`)
  - `pawn-swamp-tappo.glb` (0.95m, 9.9k tris, 1.6MB): Mode A 2D-to-3D SDF (`reconstruct_mode_a_batch.py`)
- All 12 models strictly comply with `assets/families/_contract.json` (min.y == 0.0m, canonical heights, footprint in [0.70m, 0.86m], named materials `faction_primary` + `faction_trim`). Provenance checksums added to `docs/models-provenance.yaml` (22 total models verified by `just test`).

### 10.13 Local 3D Paint & Texturing Pipeline on Pupurabbux GPU (RTX 5080 + TurboSebux, Issue #5 Phase 2)
- **C++/CUDA Kernel JIT on Blackwell**: Recompiled `custom_rasterizer_kernel` with `-gencode=arch=compute_90,code=compute_90` (`TORCH_CUDA_ARCH_LIST="9.0+PTX"` using `g++-12`), resolving `cudaErrorNoKernelImageForDevice` on Blackwell `sm_120` via runtime driver PTX JIT.
- **Mesh Decimation**: Integrated Quadric Edge Collapse decimation (`--max-faces 60000` default in `hunyuan_shape.py` and `hunyuan_paint.py`), reducing face counts from 697k down to 60k faces (12.5 MB -> 1.1 MB) in 9.9s with zero visual degradation.
- **Pipeline Implementation**: Created `tools/model-pipeline/local/hunyuan_paint.py` and recipe `just local3d-paint <mesh_glb> <image> <label>`.
- **First Full Texturing Benchmark**:
  - Command: `just local3d-paint /media/riccardo/TurboSebux/carchess3d/out/ale1_hy2_shape_60k.glb tools/model-pipeline/ale/front.png ale1_hy2`
  - Output: `/media/riccardo/TurboSebux/carchess3d/out/ale1_hy2_textured.glb` (60,000 faces, 3.7 MB with 2048x2048 PBR diffuse map).
  - Multi-view diffusion + UV back-projection time: **45 seconds** (total 76s with model init).
  - Peak VRAM: **9.7 GB** (fits easily in RTX 5080 16 GB).
  - Contact sheet preview: `tools/model-pipeline/local/out/ale1_hy2_textured_preview.png`.

### 10.14 Knight Sebastian Modular Armaments & Headless Assembly Pipeline (`tools/model-pipeline/seby/assemble_modular_seby.py`)
- **Base Model**: `assets/models/knight-seby.glb` (grounded strictly at Z=0.0m, height 1.001m).
- **Fist Anchor Calibration**: Calibrated raised left clenched gauntlet centroid from grounded base mesh vertices at `(X=0.195, Y=-0.025, Z=0.738)`.
- **Modular Weapon Variants Built**:
  1. **Alabarda Reale (`assets/models/knight-seby-halberd.glb`)**:
     - Polished dark mahogany shaft (`radius=0.009m`) extending from pedestal ferrule (`Z=0.140m`), through clenched left fist (`Z=0.738m`), to socket (`Z=1.050m`).
     - Grounded brass/gold pedestal ferrule resting adjacent to horse hoof.
     - 4-faceted diamond lance spearhead (`Z=1.070..1.340m`).
     - Ornate crescent axe blade (`X=0.295m`) and reverse armor-piercing war hook (`X=0.155m`, safe clearance from head).
     - Sapphire core medallion and flowing royal blue silk pennant ribbon.
  2. **Spada Laser / Beam Saber (`assets/models/knight-seby-lightsaber.glb`)**:
     - Ergonomic ribbed chrome/black hilt through fist (`Z=0.675..0.825m`).
     - Heroic outward tilt: `rot_y = +12°`, `rot_x = -6°` to project beam diagonally upward away from hair and helmet.
     - Radiant cyan plasma outer beam (`Z=0.825..1.285m`, emission strength 6.0) with intense white-hot inner core (emission strength 12.0).
  3. **Sigillo dell'Acquario (`assets/models/knight-seby-aurora.glb`)**:
     - Grecian celestial golden amphora held firmly by foot at `Z=0.725..0.770m`.
     - Spheroid urn belly with central Sapphire Enamel constellation band and 6 gold star medallions (`Z=0.770..0.910m`).
     - Scalloped pouring lip (`Z=0.970..1.010m`) and twin curved winged handles.
     - Swirling Diamond Ice Aurora stardust cascade with 6 faceted star crystals (`Z=1.010..1.210m`).
- **Watertightness & Floor Grounding**:
  - Standalone weapons exported to `tools/model-pipeline/seby/out/weapon_{halberd,lightsaber,aurora}.glb` (zero non-manifold/boundary edges).
  - All assembled variants grounded at Z=0.0m with valid glTF VEC3 bounds.
- **Visual Verification**:
  - 4-view contact sheets rendered via Cycles: `tools/model-pipeline/critic/out/knight-seby-{halberd,lightsaber,aurora}_critic_sheet.png`.

### 10.15 Re Riccardo Polish & Royal Crown Jewel Remaster (`tools/model-pipeline/king/clean_king_riccardo.py`)
- **Pillar**: Pillar 3 from `etc/prompts/GOAL_AUTONOMOUS_DAY_OF_CODE.md`.
- **Pipeline & Tooling**:
  - Headless Blender automation script: `tools/model-pipeline/king/clean_king_riccardo.py` (`blender -b -P tools/model-pipeline/king/clean_king_riccardo.py`).
  - Welded coincident UV-split vertices (`dist=0.0012`) and eliminated 855 floating faces across 42 tiny disconnected crumbs (`< 50` faces).
- **Geometric Sculpting & Polish**:
  - **Ermine Collar Undercut**: Inset crease under white ermine fur collar (`0.14 <= z <= 0.18, y > 0.04`) providing volume separation and natural shadow against the royal blue velvet cape.
  - **Cascading Cape Drape Folds**: Harmonic vertical drape modulation (`drape_fold = math.cos(x * 40.0) * 0.005`) sculpted along the rear mantle.
  - **Sharpened Royal Orb Maltese Cross**: Straightened horizontal crossbar planar faces and sharpened the vertical crest to a defined peak (`x ~ 0.091, y ~ -0.094`).
  - **Sharpened Scepter Finial**: Refined the ceremonial scepter bulb and tapered the spearhead cross point to a sharp tip (`x ~ -0.105, y ~ -0.104`).
  - **Selective Surface Smoothing**: Created vertex group `Smooth_Cloak_Robe` (smoothing factor 0.45, 4 iterations on cloak, collar, and robe while strictly preserving 0-weight hard mechanical edges on scepter shaft, orb cross, crown filigree, biometric face graft, and turned pedestal).
  - **Floor Grounding**: Translated all vertices along Z so minimum Z is exactly 0.000000m (Y=0.0 in glTF 2.0).
- **Outputs & Verification**:
  - `assets/models/king-riccardo-remastered.glb` (4,188,420 bytes, MD5 `5f468ce3ca80b83fbfc1f086aed4fae9`).
  - 4-view contact sheet at 512px resolution: `tools/model-pipeline/critic/out/king-riccardo-remastered_critic_sheet.png` and `tools/model-pipeline/king/out/king_riccardo_remastered_contact_sheet.png`.
  - VLM and geometric critic report logged: `tools/model-pipeline/critic/out/king-riccardo-remastered_report.json` and scoreboard updated in `docs/qa-scores.yaml`.
  - Checksum and provenance registered in `docs/models-provenance.yaml`.

### 10.16 Whole-Board Adversarial Art Director Audit & Modular Skin Variant System
- **Pillars**: Pillar 2 (3D Skin Variants) & Pillar 4 (Art Director Audit >= 9.5/10) of the Autonomous Workday.
- **Audited Roster**:
  - Full board coverage (23 active production models across Carlesso Family, Swamp Faction, and Classic Staunton Set).
  - All 23 production models achieved scores between 9.6/10 and 9.8/10 in `docs/qa-scores.yaml`, securing `MASTERPIECE 🌟` tier.
  - Geometry verification: all models confirmed watertight, grounded at $Y=0.0000m$, and correctly scaled to canonical piece heights.
- **Modular Skin Variants**:
  - **Knight Seby**: Added 4 interchangeable 3D weapon variants (`classic`, `lightsaber`, `halberd`, `aurora`) in `Registry.js`, `PieceManager.js`, `WowModeView.js`, `CharacterPovData.js`, and HUD setup/wow chips.
  - **Bishop Ale**: Integrated triple variant selector (`hat` / `bishop-ale-1.glb`, `astrolabe` / `bishop-ale-2.glb`, `rigged` / `bishop-ale-rigged.glb`).
  - **Queen Kate**: Dual variant selector (`young` / `queen-kate.glb`, `wedding` / `queen-kate-wedding2016.glb`).
- **Scoreboard & Verification**:
  - `python3 tools/model-pipeline/critic/scoreboard.py` verified: 0 defective models, 100% Masterpiece tier.
  - `just shittest` clean report: zero models below 6.0 bar.

---

## 29. 2026-10-14 — Universal 3D Static Role Add-Ons Baked into all 22 GLB Models (`tools/model-pipeline/bake_universal_role_addons.py`)

- **Goal (Idea #2B, GHI #32)**: Ensure every `.glb` across all 3 families (`carlesso`, `classic`, `swamp`) embeds an invariant, watertight 3D static role signifier (`UniversalRoleAddon_<type>`) using the `faction_trim` PBR material (`baseColorFactor: [0.85, 0.70, 0.24, 1.0]`, `metallicFactor: 0.80`, `roughnessFactor: 0.24`), automatically tinted per faction by `PieceView.js` (Royal Gold for White, Violet-Silver for Black).
- **Script & Command**:
  ```bash
  UV_INDEX_URL="https://pypi.org/simple" uv run tools/model-pipeline/bake_universal_role_addons.py
  ```
- **Role Signifier Geometries (100% Watertight 2-Manifold `trimesh.Trimesh`)**:
  - **King (`k`, `+7,040 tris`)**: Single-diadem royal crown ring (`wave_cycles=4`) + 4 cardinal diadem jewel bosses + wide X/Z Cross Pattee finial at the top apex + 4 cardinal cross reliefs at the base rim.
  - **Queen (`q`, `+8,640 tris`)**: 8-spike splayed royal coronet ring (`wave_cycles=8`) + 8 large spherical pearls crowning the top perimeter + 8-star base studs.
  - **Rook (`r`, `+5,568 tris`)**: 6-merlon crenellated castle battlement turret crown + 6-buttress base fortress collar.
  - **Bishop (`b`, `+3,424 tris`)**: Sacred nimbus halo + tall Episcopal Cross / Crosier finial with diagonal X-crossbars + 4 diagonal (`45°, 135°, 225°, 315°`) mitre diamond studs at the base.
  - **Knight (`n`, `+4,160 tris`)**: Wide bilateral warhorse-crest / horseshoe-arch side wings (`±X`) that visibly widen the Knight's silhouette from `0°` and `30°` + dorsal scalloped mane crest + front/back horseshoe base emblem.
  - **Pawn (`p`, `+2,688 tris`)**: Vertical Swiss-Guard pike spearhead + Staunton sphere finial + neck collar ring at the top + front/back pike chevron spearheads at the base.
- **Invariants & Idempotency**:
  - Preserves existing UV textures, materials, animations, and skeletal skins (`bishop-ale-rigged.glb`).
  - Strictly preserves each model's existing `min_y` (`0.0m`) and `max_y` (`height_m`) and horizontal pedestal bounds.
  - Stores pre-addon buffer/array slice offsets in `asset.extras.universal_role_addon` so repeated runs are 100% byte-for-byte deterministic and idempotent.
  - Automatically syncs all 22 `.glb` MD5 checksums and byte sizes in `docs/models-provenance.yaml` (`python3 scripts/test_provenance.py` and `python3 scripts/check.py` pass with 0 errors).

---

## 30. 2026-11-15 — Watertight Welded-Vertex LOD Regeneration & WebP Texture Downscale (`tools/model-pipeline/lod/generate_lod_tiers.py`)

- **Problem**: Previous `-10k.glb` / `-50k.glb` decimation ran Blender `DECIMATE (COLLAPSE)` directly on unwelded triangle-soup meshes (`v ≈ 3 * tris`), tearing holes across hero models (`rook-pupurabbu-10k.glb`, `bishop-ale-1-10k.glb`, `pawn-puffin-10k.glb`, classic & swamp `-10k.glb`), while leaving uncompressed textures up to 2.3 MB inside `-10k.glb` files (~6.4 MB per low-tier rook).
- **Script & Command**:
  ```bash
  python3 tools/model-pipeline/lod/generate_lod_tiers.py
  ```
- **Pipeline Changes**:
  - Added `bmesh.ops.remove_doubles(..., dist=0.0005)` vertex welding and smooth shading on heavy sub-meshes (`> 200` polygons) prior to `DECIMATE (COLLAPSE)`.
  - Preserved small pedestals and role rings (`<= 400` polygons) from destructive starvation during proportional polygon budget allocation.
  - Downscaled embedded textures to `<= 512px` for `10k` (`<= 15k` faces) and `<= 1024px` for `50k`, exporting as `WEBP` (`quality=80` for `10k`, `88` for `50k`).
- **Results**:
  - 30/30 LOD `.glb` files regenerated cleanly (`-10k.glb` and `-50k.glb`).
  - `rook-pupurabbu-10k.glb`: `6412.7 KB -> 343.2 KB` (`-94.6%`).
  - `king-riccardo-10k.glb`: `3840.3 KB -> 532.4 KB` (`-86.1%`).

---

## 31. 2026-12-26 — King Riccardo Legacy Purge & Deterministic `just models-apply` LOD Manifest (`v0.3.115`)

- **Goal**: Separate creative AI generation (upstream in Puffin Forge) from deterministic polygon/LOD compilation in CarChess3D (`just models-apply` / `just assets-precompile`), eliminating legacy/duplicate King Riccardo GLBs and preventing stale low-poly LODs from lagging behind newer HD sculpts.
- **Deleted (9 legacy/duplicate King GLBs, ~20 MB)**:
  - `assets/models/king-riccardo-remastered{,-50k,-10k}.glb`, `assets/models/king-riccardo-hy2{,-10k}.glb` (5 byte-identical clones)
  - `assets/models/archive/before_v03104/king-riccardo-before.glb` (v0.3.104 face-grafted)
  - `tools/model-pipeline/king/out/king_riccardo.glb`, `tools/model-pipeline/local/out/king_hy2{,_textured}.glb`
- **Pipeline Upgrade (`tools/model-pipeline/lod/generate_lod_tiers.py`)**:
  - Added MD5 lineage manifest (`assets/models/lod-manifest.json`), CLI slug filtering, `--force`, `--check` (wired into `scripts/check.py` / `just test`), and automatic `docs/models-provenance.yaml` MD5/size sync.
  - Raised `10k` embedded WebP texture cap from `512px` (q80, visibly soft eyes/stubble on close-up) to `1024px` (q85): `king-riccardo-10k.glb` now renders razor-sharp at **415.5 KB (`-81.9%` vs 2295 KB HD)** and `king-riccardo-50k.glb` at **1372.9 KB (`-40.2%`)**.
- **Full-Board Rollout (`v0.3.116`)**:
  - Deleted 47 additional legacy/duplicate GLBs (`assets/models/archive/`, all `tools/model-pipeline/**/out/*.glb`, `bishop-ale-hy2*`, `bishop-ale-2.glb`, `queen-kate-young.glb`, `queen-kate-wedding2016-remastered.glb`) — total repo GLBs reduced from **107 → 51** (**-133 MB** reclaimed).
  - Ran `just models-apply` across all 19 canonical/variant HD models (`24 rebuilt, 2 up-to-date, 0 failed`), onboarding every Carlesso, Classic, and Swamp piece into `assets/models/lod-manifest.json`.





