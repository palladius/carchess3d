#!/usr/bin/env python3
"""Deterministic Multi-Tier GLB LOD Compiler (10k / 50k) via Headless Blender.

100% deterministic (zero LLM, zero network):
- Tracks canonical HD source MD5 -> generated LOD tier MD5s in `assets/models/lod-manifest.json`.
- Only rebuilds tiers that are missing, tampered, or derived from an older HD source (unless `--force`).
- Preserves PBR textures, UV loops, materials, normals, and y=0 grounding.
- Syncs `size_bytes` and `md5` in `docs/models-provenance.yaml` for updated canonical HD models.
- Supports `--check` (stdlib-only, no Blender required) for `just test` staleness gating.

Usage:
  python3 tools/model-pipeline/lod/generate_lod_tiers.py                    # sync all stale/missing LODs
  python3 tools/model-pipeline/lod/generate_lod_tiers.py king-riccardo      # sync only matching model(s)
  python3 tools/model-pipeline/lod/generate_lod_tiers.py king-riccardo --force
  python3 tools/model-pipeline/lod/generate_lod_tiers.py --check            # fail if any tracked LOD is stale
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys

REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
MANIFEST_PATH = REPO_ROOT / "assets/models/lod-manifest.json"
PROVENANCE_PATH = REPO_ROOT / "docs/models-provenance.yaml"

MODELS_TO_LOD = [
    # Carlesso Family
    ("assets/models/king-riccardo.glb", [("10k", 10000), ("50k", 50000)]),
    ("assets/models/queen-kate.glb", [("10k", 10000), ("50k", 50000)]),
    ("assets/models/bishop-ale-1.glb", [("10k", 10000)]),
    ("assets/models/bishop-ale-2-remastered.glb", [("10k", 10000)]),
    ("assets/models/bishop-ale-hy2.glb", [("10k", 10000)]),
    ("assets/models/knight-seby.glb", [("10k", 10000), ("50k", 50000)]),
    ("assets/models/rook-pupurabbu.glb", [("10k", 10000), ("50k", 50000)]),
    ("assets/models/pawn-puffin.glb", [("10k", 10000)]),

    # Classic Family
    ("assets/models/classic/king-classic-re.glb", [("10k", 10000), ("50k", 50000)]),
    ("assets/models/classic/queen-classic-regina.glb", [("10k", 10000), ("50k", 50000)]),
    ("assets/models/classic/bishop-classic-vescovo.glb", [("10k", 10000), ("50k", 50000)]),
    ("assets/models/classic/knight-classic-cavallo.glb", [("10k", 10000)]),
    ("assets/models/classic/rook-classic-torre.glb", [("10k", 10000)]),
    ("assets/models/classic/pawn-classic-pedone.glb", [("10k", 10000)]),

    # Swamp Family
    ("assets/models/swamp/queen-swamp-orchessa.glb", [("10k", 10000)]),
    ("assets/models/swamp/king-swamp-orco.glb", [("10k", 10000)]),
    ("assets/models/swamp/bishop-swamp-focaccina.glb", [("10k", 10000)]),
    ("assets/models/swamp/knight-swamp-asinello.glb", [("10k", 10000)]),
    ("assets/models/swamp/rook-swamp-draghessa.glb", [("10k", 10000)]),
    ("assets/models/swamp/pawn-swamp-tappo.glb", [("10k", 10000)]),
]


BLENDER_SCRIPT = """
import bpy
import bmesh
import sys

in_path = sys.argv[-2]
out_path = sys.argv[-1]
target_faces = int(sys.argv[-3])

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=in_path)

mesh_objs = [o for o in bpy.data.objects if o.type == 'MESH']
for o in mesh_objs:
    # Weld split/unwelded triangle-soup vertices cleanly while preserving UV loops
    # so Collapse Decimate simplifies continuous geometry with zero missing-triangle holes.
    if len(o.data.polygons) > 200:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
        bm.to_mesh(o.data)
        bm.free()
        for poly in o.data.polygons:
            poly.use_smooth = True
        o.data.update()

heavy_objs = [o for o in mesh_objs if len(o.data.polygons) > 400]
light_faces = sum(len(o.data.polygons) for o in mesh_objs if o not in heavy_objs)
heavy_faces = sum(len(o.data.polygons) for o in heavy_objs)
budget_heavy = max(500, target_faces - light_faces)

if heavy_faces > budget_heavy:
    ratio = max(0.01, min(1.0, budget_heavy / heavy_faces))
    for o in heavy_objs:
        mod = o.modifiers.new(name='Decimate', type='DECIMATE')
        mod.decimate_type = 'COLLAPSE'
        mod.ratio = ratio
        mod.use_collapse_triangulate = True

max_tex = 1024
webp_quality = 85 if target_faces <= 15000 else 88
for img in bpy.data.images:
    w, h = img.size[0], img.size[1]
    if max(w, h) > max_tex:
        scale = float(max_tex) / float(max(w, h))
        img.scale(max(1, int(w * scale)), max(1, int(h * scale)))

bpy.ops.export_scene.gltf(
    filepath=out_path,
    export_format='GLB',
    export_apply=True,
    export_image_format='WEBP',
    export_image_quality=webp_quality,
)
"""


def file_md5(path: pathlib.Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(path: pathlib.Path = MANIFEST_PATH) -> dict:
    if not path.exists():
        return {
            "schema_version": 1,
            "generator": "tools/model-pipeline/lod/generate_lod_tiers.py",
            "models": {},
        }
    return json.loads(path.read_text(encoding="utf-8"))


def save_manifest(data: dict, path: pathlib.Path = MANIFEST_PATH) -> None:
    ordered = {
        "schema_version": data.get("schema_version", 1),
        "generator": "tools/model-pipeline/lod/generate_lod_tiers.py",
        "models": dict(sorted(data.get("models", {}).items())),
    }
    tmp = path.parent / f".tmp_{path.name}"
    tmp.write_text(json.dumps(ordered, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def sync_provenance_entry(rel_path: str, size_bytes: int, md5_hex: str, prov_path: pathlib.Path = PROVENANCE_PATH) -> bool:
    """Update size_bytes and md5 for `rel_path` in docs/models-provenance.yaml without reformatting YAML."""
    if not prov_path.exists():
        return False
    lines = prov_path.read_text(encoding="utf-8").splitlines(keepends=True)
    changed = False
    in_target = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("- id:") or stripped.startswith("concept_sources:"):
            in_target = False
        if stripped == f"target_path: {rel_path}":
            in_target = True
            continue
        if in_target:
            if m := re.match(r"^(\s*size_bytes:\s*)\d+(\r?\n?)$", line):
                new_line = f"{m.group(1)}{size_bytes}{m.group(2)}"
                if new_line != line:
                    lines[idx] = new_line
                    changed = True
            elif m := re.match(r"^(\s*md5:\s*)[a-f0-9]+(\r?\n?)$", line):
                new_line = f"{m.group(1)}{md5_hex}{m.group(2)}"
                if new_line != line:
                    lines[idx] = new_line
                    changed = True
    if changed:
        prov_path.write_text("".join(lines), encoding="utf-8")
    return changed


def check_manifest_freshness(repo_root: pathlib.Path = REPO_ROOT, manifest_path: pathlib.Path = MANIFEST_PATH) -> list[str]:
    """Return list of staleness/integrity errors for all models tracked in lod-manifest.json."""
    if not manifest_path.exists():
        return []
    manifest = load_manifest(manifest_path)
    errors: list[str] = []
    for rel_src, entry in sorted(manifest.get("models", {}).items()):
        src_path = repo_root / rel_src
        stem = src_path.stem
        if not src_path.exists():
            errors.append(f"LOD manifest source missing: {rel_src}")
            continue
        actual_src_md5 = file_md5(src_path)
        if actual_src_md5 != entry.get("source_md5"):
            errors.append(
                f"Stale LODs for {rel_src} (HD source MD5 changed: {entry.get('source_md5')} -> {actual_src_md5}); "
                f"run `just models-apply {stem}`"
            )
            continue
        for tier_name, tier_meta in sorted(entry.get("tiers", {}).items()):
            rel_tier = tier_meta.get("path", "")
            tier_path = repo_root / rel_tier
            if not tier_path.exists():
                errors.append(f"Missing LOD tier {rel_tier}; run `just models-apply {stem}`")
                continue
            actual_tier_md5 = file_md5(tier_path)
            if actual_tier_md5 != tier_meta.get("md5"):
                errors.append(
                    f"LOD tier MD5 mismatch for {rel_tier} (expected {tier_meta.get('md5')}, got {actual_tier_md5}); "
                    f"run `just models-apply {stem}`"
                )
    return errors


def decimate_one(in_path: pathlib.Path, out_path: pathlib.Path, target_faces: int) -> bool:
    part_path = out_path.parent / f".tmp_{out_path.name}"
    cmd = [
        "blender",
        "--background",
        "--python-expr",
        BLENDER_SCRIPT,
        "--",
        str(target_faces),
        str(in_path),
        str(part_path),
    ]
    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0 or not part_path.exists():
        print(f"❌ Blender decimation failed for {in_path}:\n{res.stderr}", file=sys.stderr)
        return False

    os.replace(part_path, out_path)
    in_size = in_path.stat().st_size / 1024
    out_size = out_path.stat().st_size / 1024
    print(f"✅ {out_path.name} (~{target_faces // 1000}k): {in_size:.1f} KB -> {out_size:.1f} KB (-{(1 - out_size / in_size) * 100:.1f}%)")
    return True


def matches_filters(rel_in: str, filters: list[str]) -> bool:
    if not filters:
        return True
    stem = pathlib.Path(rel_in).stem
    return any(f == rel_in or f == stem or f in rel_in for f in filters)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Deterministic Multi-Tier GLB LOD Compiler (10k / 50k)")
    parser.add_argument("filters", nargs="*", help="Optional model slug(s) or paths to process (default: all)")
    parser.add_argument("--force", action="store_true", help="Rebuild matching LODs even if already up-to-date")
    parser.add_argument("--check", action="store_true", help="Read-only check: fail if any tracked LOD is stale")
    parser.add_argument("--no-provenance", action="store_true", help="Do not update docs/models-provenance.yaml")
    args = parser.parse_args(argv)

    if args.check:
        errors = check_manifest_freshness()
        if errors:
            for e in errors:
                print(f"❌ {e}", file=sys.stderr)
            return 1
        manifest = load_manifest()
        print(f"✅ LOD manifest fresh ({len(manifest.get('models', {}))} canonical HD model(s) verified)")
        return 0

    selected = [(rel, tiers) for rel, tiers in MODELS_TO_LOD if matches_filters(rel, args.filters)]
    if not selected:
        print(f"❌ No models matched filters: {args.filters}", file=sys.stderr)
        return 1

    print(f"🧱 Deterministic LOD sync ({len(selected)} model(s), force={args.force})...")
    manifest = load_manifest()
    models_map = manifest.setdefault("models", {})

    rebuilt = 0
    skipped = 0
    failed = 0
    prov_updated = 0

    for rel_in, targets in selected:
        in_path = REPO_ROOT / rel_in
        if not in_path.exists():
            print(f"⚠️ Skipped {rel_in} (not found)")
            continue

        src_md5 = file_md5(in_path)
        src_bytes = in_path.stat().st_size
        existing = models_map.get(rel_in, {})
        existing_tiers = existing.get("tiers", {})
        source_matches = existing.get("source_md5") == src_md5

        new_tiers: dict[str, dict] = {}
        model_ok = True

        for tier_suffix, target_faces in targets:
            out_path = in_path.parent / f"{in_path.stem}-{tier_suffix}.glb"
            rel_out = out_path.relative_to(REPO_ROOT).as_posix()
            prev_tier = existing_tiers.get(tier_suffix, {})

            tier_fresh = (
                not args.force
                and source_matches
                and out_path.exists()
                and prev_tier.get("path") == rel_out
                and prev_tier.get("target_faces") == target_faces
                and file_md5(out_path) == prev_tier.get("md5")
            )
            if tier_fresh:
                print(f"⏭️  {out_path.name}: up-to-date (source MD5 {src_md5[:10]})")
                new_tiers[tier_suffix] = prev_tier
                skipped += 1
            else:
                if decimate_one(in_path, out_path, target_faces):
                    new_tiers[tier_suffix] = {
                        "path": rel_out,
                        "target_faces": target_faces,
                        "md5": file_md5(out_path),
                        "bytes": out_path.stat().st_size,
                    }
                    rebuilt += 1
                else:
                    failed += 1
                    model_ok = False

        if model_ok:
            models_map[rel_in] = {
                "source_md5": src_md5,
                "source_bytes": src_bytes,
                "tiers": new_tiers,
            }
            if not args.no_provenance and sync_provenance_entry(rel_in, src_bytes, src_md5):
                prov_updated += 1
                print(f"📝 Updated docs/models-provenance.yaml for {rel_in}")

    save_manifest(manifest)
    print(f"\n✨ LOD sync done: {rebuilt} rebuilt, {skipped} up-to-date, {failed} failed, {prov_updated} provenance updated.")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
