"""tools/test_nix_plan_placement.py: nix/plan_placement.py (the plan the packaged Strata starts with)."""
import importlib.util
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLAN = ROOT / "nix" / "plan_placement.py"
WRAPPER = ROOT / "nix" / "strata-wrapper.sh"
TERMINAL = ROOT / "terminal"

# The Python of a fake package: it writes the run config the plan makes and it records the
# command the wrapper ends up running.
STUB_PYTHON = """#!/bin/sh
set -eu
case "${1:-}" in
  */plan_placement.py)
    printf 'planned\\n' > "$STRATA_TEST_PLANNED"
    printf '{}\\n' > "$3"
    exit 0
    ;;
esac
shift
printf '%s\\n' "$@" > "$STRATA_TEST_ARGV"
"""

# The model file the plan reads.  It is 11 GB and it is not in the repository: the tests that need it are
# skipped when it is not here (STRATA_MODEL_FILE says where it is).
MODEL_CANDIDATES = [
    os.environ.get("STRATA_MODEL_FILE", ""),
    "/home/x/Strata-data/models/inkling-2-mini/Inkling-2-Mini-GSQ-RCO-IQ3_S.gguf",
]
MODEL = next((pathlib.Path(one) for one in MODEL_CANDIDATES if one and pathlib.Path(one).is_file()),
             pathlib.Path(""))
needs_model = unittest.skipUnless(MODEL.is_file(), "the model file is not here")


def load():
    spec = importlib.util.spec_from_file_location("plan_placement", PLAN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Config(unittest.TestCase):
    def setUp(self):
        self.plan = load()
        self.config = {"exe": "/nix/store/aaa-strata-inkling",
                       "args": ["--native", "/nix/store/bbb-source", "--max-context", "32768"],
                       "cwd": ".", "log": "strata.log", "port": 8080}

    def test_the_caps_go_into_the_arguments(self):
        planned = self.plan.with_plan(self.config, ["--vram-experts-gb", "0.00", "--ram-experts-gb", "12.69"],
                                      pathlib.Path("/state"))
        self.assertIn("--vram-experts-gb", planned["args"])
        self.assertEqual(planned["args"][planned["args"].index("--ram-experts-gb") + 1], "12.69")

    def test_the_state_folder_is_filled_in(self):
        planned = self.plan.with_plan(self.config, [], pathlib.Path("/state"))
        self.assertEqual(planned["cwd"], "/state")
        self.assertEqual(planned["log"], "/state/strata.log")

    def test_an_absolute_path_is_left_alone(self):
        config = dict(self.config, cwd="/somewhere/else", log="/somewhere/else/strata.log")
        planned = self.plan.with_plan(config, [], pathlib.Path("/state"))
        self.assertEqual(planned["cwd"], "/somewhere/else")
        self.assertEqual(planned["log"], "/somewhere/else/strata.log")

    def test_the_rest_of_the_config_is_kept(self):
        planned = self.plan.with_plan(self.config, [], pathlib.Path("/state"))
        self.assertEqual(planned["exe"], self.config["exe"])
        self.assertEqual(planned["port"], 8080)

    def test_the_model_of_the_config_is_found(self):
        self.assertEqual(self.plan.model_path(self.config), pathlib.Path("/nix/store/bbb-source"))

    def test_a_config_without_a_model_has_none(self):
        self.assertEqual(self.plan.model_path({"args": []}), pathlib.Path())


class Build(unittest.TestCase):
    def setUp(self):
        self.plan = load()

    @needs_model
    def test_a_known_file_names_its_build(self):
        self.assertEqual(self.plan.model_build(TERMINAL, MODEL), "GSQ-RCO-IQ3_S")

    def test_a_file_that_is_not_there_has_no_build(self):
        self.assertEqual(self.plan.model_build(TERMINAL, pathlib.Path("/models/does-not-exist.gguf")), "")

    @needs_model
    def test_a_renamed_file_is_still_recognized(self):
        with tempfile.TemporaryDirectory(prefix="plan-placement-") as folder:
            renamed = pathlib.Path(folder) / "some-other-name.gguf"
            renamed.symlink_to(MODEL)
            self.assertTrue(self.plan.model_build(TERMINAL, renamed))


class Flags(unittest.TestCase):
    def setUp(self):
        self.plan = load()

    @needs_model
    def test_the_plan_of_this_machine(self):
        flags = self.plan.plan_flags(TERMINAL, MODEL, 32768)
        self.assertEqual(flags[:2], ["--vram-experts-gb", "0.00"])
        self.assertEqual(flags[2], "--ram-experts-gb")

    def test_a_model_that_is_not_there_has_no_caps(self):
        self.assertEqual(self.plan.plan_flags(TERMINAL, pathlib.Path("/models/does-not-exist.gguf"), 32768), [])


class File(unittest.TestCase):
    def test_the_config_is_written(self):
        plan = load()
        with tempfile.TemporaryDirectory(prefix="plan-placement-") as folder:
            root = pathlib.Path(folder)
            template = root / "strata.json"
            template.write_text(json.dumps({"exe": "/nix/store/aaa", "args": ["--native", "/models/x.gguf"],
                                             "cwd": ".", "log": "strata.log"}), encoding="utf-8")
            out = root / "state" / "strata.json"
            self.assertEqual(plan.main([str(TERMINAL), str(template), str(out), str(root / "state")]), 0)
            written = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(written["cwd"], str(root / "state"))
            self.assertEqual(written["log"], str(root / "state" / "strata.log"))


class Wrapper(unittest.TestCase):
    """The wrapper (nix/strata-wrapper.sh): the command it ends up running.

    The wrapper has to give the server a run config whose paths are real: the store's own copy
    names them relative, and the server runs in the state folder.
    """
    def setUp(self):
        self.bash = shutil.which("bash")
        if not self.bash:
            self.skipTest("bash is not here")
        self.folder = pathlib.Path(tempfile.mkdtemp(prefix="strata-wrapper-"))
        self.addCleanup(shutil.rmtree, self.folder, True)
        package = self.folder / "package"
        (package / "bin").mkdir(parents=True)
        (package / "share" / "strata" / "terminal").mkdir(parents=True)
        for name, text in (("bin/strata", WRAPPER.read_text(encoding="utf-8")),
                           ("bin/python", STUB_PYTHON),
                           ("share/strata/strata.json", json.dumps({"exe": "/nix/store/aaa", "args": [],
                                                                    "cwd": ".", "log": "strata.log"})),
                           ("share/strata/plan_placement.py", ""),
                           ("share/strata/terminal/strata.py", "")):
            path = package / name
            path.write_text(text, encoding="utf-8")
            path.chmod(0o755)
        self.package = package
        self.state = self.folder / "state"
        self.argv = self.folder / "argv"
        self.planned = self.folder / "planned"

    def run_wrapper(self, *arguments):
        env = dict(os.environ, XDG_STATE_HOME=str(self.state), STRATA_TEST_ARGV=str(self.argv),
                   STRATA_TEST_PLANNED=str(self.planned))
        result = subprocess.run([self.bash, str(self.package / "bin" / "strata"), *arguments],
                                env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        recorded = self.argv.read_text(encoding="utf-8").splitlines() if self.argv.exists() else []
        return recorded

    def state_config(self):
        return str(self.state / "strata" / "nix" / "strata.json")

    def test_the_server_starts_with_the_planned_config(self):
        self.assertEqual(self.run_wrapper(), ["serve", "--config", self.state_config()])
        self.assertTrue(self.planned.exists())

    def test_a_port_is_kept(self):
        self.assertEqual(self.run_wrapper("serve", "--port", "8090"),
                         ["serve", "--config", self.state_config(), "--port", "8090"])
        self.assertTrue(self.planned.exists())

    def test_a_named_config_is_the_one_the_server_reads(self):
        self.assertEqual(self.run_wrapper("serve", "--config", "/tmp/mine.json"),
                         ["serve", "--config", "/tmp/mine.json"])
        self.assertFalse(self.planned.exists())

    def test_another_command_is_left_alone(self):
        self.assertEqual(self.run_wrapper("--version"), ["--version"])
        self.assertFalse(self.planned.exists())


if __name__ == "__main__":
    unittest.main()
