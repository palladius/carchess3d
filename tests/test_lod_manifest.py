#!/usr/bin/env python3
"""Unit tests for deterministic LOD manifest freshness & provenance sync."""
import hashlib
import json
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools/model-pipeline/lod"))

import generate_lod_tiers as lod


class TestLodManifest(unittest.TestCase):
    def test_repo_manifest_is_fresh(self):
        errors = lod.check_manifest_freshness(ROOT, ROOT / "assets/models/lod-manifest.json")
        self.assertEqual(errors, [], f"Repo LOD manifest has stale entries: {errors}")

    def test_detects_stale_hd_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            models_dir = root / "assets/models"
            models_dir.mkdir(parents=True)

            hd = models_dir / "king-riccardo.glb"
            low = models_dir / "king-riccardo-10k.glb"
            hd.write_bytes(b"glTF-hd-v1")
            low.write_bytes(b"glTF-10k-v1")

            manifest_p = models_dir / "lod-manifest.json"
            lod.save_manifest(
                {
                    "schema_version": 1,
                    "models": {
                        "assets/models/king-riccardo.glb": {
                            "source_md5": hashlib.md5(b"glTF-hd-v1").hexdigest(),
                            "source_bytes": len(b"glTF-hd-v1"),
                            "tiers": {
                                "10k": {
                                    "path": "assets/models/king-riccardo-10k.glb",
                                    "target_faces": 10000,
                                    "md5": hashlib.md5(b"glTF-10k-v1").hexdigest(),
                                    "bytes": len(b"glTF-10k-v1"),
                                }
                            },
                        }
                    },
                },
                manifest_p,
            )

            self.assertEqual(lod.check_manifest_freshness(root, manifest_p), [])

            # Simulate dropping a new HD model from Puffin Forge without running `just models-apply`
            hd.write_bytes(b"glTF-hd-v2-better-face")
            errors = lod.check_manifest_freshness(root, manifest_p)
            self.assertEqual(len(errors), 1)
            self.assertIn("just models-apply king-riccardo", errors[0])

    def test_sync_provenance_entry_preserves_yaml(self):
        with tempfile.TemporaryDirectory() as tmp:
            prov = pathlib.Path(tmp) / "models-provenance.yaml"
            prov.write_text(
                "models:\n"
                "- id: king-riccardo\n"
                "  target_path: assets/models/king-riccardo.glb\n"
                "  size_bytes: 100\n"
                "  md5: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"
                "  concept_sources:\n"
                "  - path: assets/characters/king-riccardo-1.jpg\n"
                "    size_bytes: 50\n"
                "    md5: bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\n",
                encoding="utf-8",
            )
            changed = lod.sync_provenance_entry(
                "assets/models/king-riccardo.glb",
                2350060,
                "d48de05cc82ee8b2c783ffb64471c95d",
                prov,
            )
            self.assertTrue(changed)
            text = prov.read_text(encoding="utf-8")
            self.assertIn("  size_bytes: 2350060\n", text)
            self.assertIn("  md5: d48de05cc82ee8b2c783ffb64471c95d\n", text)
            # Concept source untouched
            self.assertIn("    size_bytes: 50\n", text)
            self.assertIn("    md5: bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb\n", text)


if __name__ == "__main__":
    unittest.main()
