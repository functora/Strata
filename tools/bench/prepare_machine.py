#!/usr/bin/env python3
"""The machine file the benchmark run reads, with the store's binaries in place of the machine file's own.

    python tools/bench/prepare_machine.py --machine MACHINE.json --out RUN_MACHINE.json
                                         --engine /nix/store/.../strata-inkling
                                         --serve /nix/store/.../share/strata/terminal/serve
                                         --python /nix/store/.../bin/python3
                                         --llama-cpu /nix/store/.../llama-server
                                         --llama-vulkan /nix/store/.../llama-server
                                         [--package strata=/path/to/run-config.json ...]

The machine file of the repository names the models, their run configs and this machine's settings.  The flake
runs the benchmark with everything from the store: the engine the package serves, the package's run configs (with
the placement this machine gets) and the two llama.cpp servers the flake builds.  A model that names a package
("package": "strata") is read from that package's run config and from that package's model file; a model without
one keeps the run config of the repository and only the engine is replaced.

The settings of the machine file (the context, the threads, the llama.cpp flags, the notes) stay as they are.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def read_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def model_of(config: dict) -> str:
    """The model file a run config names (`--native`, the way the Strata engine reads a GGUF)."""
    args = [str(arg) for arg in (config.get("args") or [])]
    if "--native" in args:
        index = args.index("--native") + 1
        if index < len(args):
            return args[index]
    return ""


def prepare(machine: dict, packages: dict, engine: str, serve: str, python: str,
            llama_cpu: str, llama_vulkan: str) -> dict:
    """The machine file the run reads."""
    out = dict(machine)
    out["serve"] = serve
    out["python"] = python
    out["llama_server"] = {"cpu": llama_cpu, "vulkan": llama_vulkan}
    override = dict(out.get("config_override") or {})
    override["exe"] = engine
    out["config_override"] = override
    models = dict(out.get("models") or {})
    if not models:
        models = {"model": {"label": out.get("model_label", ""), "strata_cfg": out.get("strata_cfg"),
                            "gguf": out.get("gguf")}}
    for model in models.values():
        name = str(model.get("package") or "")
        config = packages.get(name)
        if config:
            model["strata_cfg"] = str(config)
            model["gguf"] = model_of(read_json(config))
    out["models"] = models
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--machine", required=True, help="the machine file of the repository")
    parser.add_argument("--out", required=True, help="where the run's machine file is written")
    parser.add_argument("--engine", required=True, help="the engine every Strata arm runs")
    parser.add_argument("--serve", required=True, help="the Terminal's serve folder")
    parser.add_argument("--python", required=True, help="the interpreter the servers run")
    parser.add_argument("--llama-cpu", required=True, help="llama.cpp's CPU server")
    parser.add_argument("--llama-vulkan", required=True, help="llama.cpp's Vulkan server")
    parser.add_argument("--package", action="append", default=[], metavar="NAME=RUN_CONFIG",
                        help="a flake package's run config (the model it carries comes with it)")
    args = parser.parse_args(argv)

    packages = {}
    for entry in args.package:
        name, _, path = entry.partition("=")
        packages[name] = path
    machine = prepare(read_json(args.machine), packages, args.engine, args.serve, args.python,
                      args.llama_cpu, args.llama_vulkan)
    Path(args.out).write_text(json.dumps(machine, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
