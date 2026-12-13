import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class NixArtifactTests(unittest.TestCase):
    def test_artifact_files_are_not_evaluated_as_flake_inputs(self):
        lock = json.loads((ROOT / "flake.lock").read_text(encoding="utf-8"))
        file_inputs = sorted(
            name
            for name, node in lock["nodes"].items()
            if "file"
            in {
                node.get("locked", {}).get("type"),
                node.get("original", {}).get("type"),
            }
        )

        self.assertEqual(
            [],
            file_inputs,
            "large files must use fixed-output derivations, not evaluator-time flake inputs",
        )

    def test_artifact_downloads_do_not_run_in_the_flake_evaluator(self):
        flake = (ROOT / "flake.nix").read_text(encoding="utf-8")
        artifacts = (ROOT / "nix" / "artifacts.nix").read_text(encoding="utf-8")

        for source in (flake, artifacts):
            self.assertNotIn("builtins.fetchurl", source)
            self.assertNotIn("builtins.fetchTree", source)

        self.assertIn("pkgs.fetchurl", artifacts)


if __name__ == "__main__":
    unittest.main()
