# Nix: the reproducible build

This repository has a Nix flake. It builds Strata (the Terminal, the engine and the model) from pinned sources,
so the same inputs give the same program on every machine. It also has the development environment the engine's
source build needs, and the commands that run the checks and the benchmark.

## What you need

Nix with flakes enabled. Nothing else: the compiler, the Python packages, ROCm and the tools the engine's build
needs all come from the flake.

```sh
nix --extra-experimental-features 'nix-command flakes' build .#strata
```

## The package

| What | Command |
| --- | --- |
| The whole thing (Terminal, engine, model) | `nix build .#strata` |
| The server, ready to run | `nix run .` |
| Just the engine (the AMD card, from source) | `nix build .#strata-engine` |
| The Terminal's code and its Python packages | `nix build .#strata-terminal` |
| The model's tokenizer | `nix build .#strata-tokenizer` |
| The model file (a link to the fixed-output derivation in the store) | `nix build .#strata-model` |
| The same, with the OBLITERATED checkpoint | `nix build .#strata-obliterated` |
| The server with the OBLITERATED checkpoint | `nix run .#obliterated` |
| The OBLITERATED model file (a link to the fixed-output derivation in the store) | `nix build .#strata-model-obliterated` |

`nix run .` starts the server on 127.0.0.1:8080 with the pinned model (the Inkling-2-Mini GSQ-RCO IQ3_S GGUF)
and the engine compiled from source for the AMD card (gfx803: the RX 570 / 580 / 590) against ROCm 5.7. The
package's `strata` command takes any other command of the Terminal as well:

```sh
nix run . -- serve --port 8090
```

The run config the package carries is copied into the state folder (`$XDG_STATE_HOME/strata/nix`, by default
`~/.local/state/strata/nix`) with the placement this machine gets, and the server runs there: the engine's log
and its working folder have to be writable, and the store is not. A run config of your own is read as it is:

```sh
nix run . -- serve --config /path/to/run.json
```

The first build takes a while: the engine is compiled (10-20 minutes) and the model (11.4 GB) is downloaded.

## The model

The model is a fixed-output derivation made with `pkgs.fetchurl`. Its address and flat SHA-256 hash are in
[`nix/artifacts.nix`](../nix/artifacts.nix), so the same bytes are used everywhere. The download happens in a
builder, which writes the file to disk and keeps it in the Nix store. Nix does not build a large NAR in memory
while it evaluates the flake. The completed model stays in the store when a later build fails, so it is not
downloaded again. For this reason, the model is not a flake input and the old `--override-input model` command is
not supported.

The picture reader (the Vision shard) and the chat template are fixed-output derivations in the same way.

The run config in the store names the model and the Vision shard by their own names. The Terminal reads a model
by its header, so the placement plan is right whatever the file is called.

### Another model

Use the flake's `lib.makeStrata` function to make a package with another model derivation. This keeps the
engine, Vision shard, Terminal and tokenizer setup in one place:

```nix
let
  system = "x86_64-linux";
  strata = inputs.strata;
  nixpkgs = inputs.nixpkgs;
  model = nixpkgs.legacyPackages.${system}.fetchurl {
    name = "Inkling-2-Mini-Other.gguf";
    url = "https://example.com/Inkling-2-Mini-Other.gguf";
    hash = "sha256-REPLACE_WITH_THE_FLAT_SHA256_HASH";
  };
in
(strata.lib.makeStrata { inherit system model; }).strata
```

The model must be a derivation whose output is the GGUF file. `nix hash file --sri /path/to/model.gguf` gives
the flat SHA-256 hash for the example above. The function also accepts `vision` and `chatTemplate` derivations
when a checkpoint needs different ones, and `modelName` when the file's name in the run config has to be set
explicitly.

The packaged server's `modelId` attribute is the model id in its run config. A downstream service can use it
directly instead of reading the artifact name out of the flake lock.

## The pinned artifacts

| Artifact | What it is | Size |
| --- | --- | ---: |
| model | the Inkling-2-Mini GSQ-RCO IQ3_S GGUF (the default) | 11.4 GB |
| model-obliterated | the OBLITERATED checkpoint (below) | 15.30 GB |
| vision | the Vision shard (the picture reader) | 0.64 GB |
| chat-template | the chat template, for a checkpoint that has none | 6,868 B |

## The OBLITERATED checkpoint

[OBLITERATUS/Inkling-2-Mini-OBLITERATED](https://huggingface.co/OBLITERATUS/Inkling-2-Mini-OBLITERATED) is a
community fine-tune of Inkling-2-Mini with the model's refusal directions removed. It is Apache-2.0, it is not
gated, and it has its own fixed-output derivation, pinned like the GSQ model:

| What | Value |
| --- | --- |
| Repository | `OBLITERATUS/Inkling-2-Mini-OBLITERATED` |
| Commit | `c36a0ec6815b53feb95be185bdab6fac0241bcc0` |
| File | `Inkling-2-Mini-OBLITERATED-v2e-IQ4_NL.gguf` (15,304,954,240 bytes) |
| sha256 | `94bc6170c525c67a679c49b01c596b3474ed2ebb1f5779ae1b70c0d74cf7ae84` |

```sh
nix build .#strata-obliterated
nix run .#obliterated
```

Two things this checkpoint has and the GSQ file does not:

- It has no chat template in the GGUF. The template has its own fixed-output derivation (the same 6,868-byte file
  the setup downloads beside a model). The tokenizer build uses the model's own template when the file has one
  and the pinned one when it does not.
- Its routed experts are a mix: IQ4_NL in the upper layers and Q5_1 in the lower six. The AMD engine reads the
  Q5_1 experts as they are (a native kernel): no conversion and no change in size. The other backends convert
  those experts to their own types, so their copies are a little smaller (13.76 GB of experts on CUDA, 14.03 GB on
  Metal and on SYCL, 14.14 GB on the AMD card).

The Terminal knows the build as a community source: it is never offered in the menu and never downloaded, but a
file of that build on disk runs, and the app's import list has the address. On a card with 4 GB of VRAM the plan
puts the experts (14.14 GB) in the RAM.

## The development environment

```sh
nix develop
```

It has: the ROCm 5.7 the AMD engine is compiled against (`ROCM_PATH`), cmake and ninja, the Python packages the
Terminal needs and the ones the checks need (pytest, textual), Node 24 for the app's checks, and the Vulkan tools.
The Python and the Node are on the PATH, so the checks and the app's own tests find them as they are. The Python
carries its packages with it (they are in the interpreter's own environment, not in `PYTHONPATH`), so a program that
starts Python in isolated mode still finds them.

A compiler runtime in an inherited `LD_LIBRARY_PATH` is dropped from the shell. The engine's CPU build (this
shell's compiler) would then load a newer libstdc++ than it was built with, and its tests would stop with a glibc
error. Every program in the shell finds its own runtime through its RPATH.

## The commands

| What | Command |
| --- | --- |
| The repository's checks | `nix run .#test` |
| One step of them | `nix run .#test -- --only py-tools` |
| The setup (the engine from source, the model, the run config) | `nix run .#setup --backend hip --family inkling-2-mini --model GSQ-RCO-IQ3_S --yes --no-start` |
| The benchmark (Strata against llama.cpp CPU and Vulkan) | `nix run .#bench` |
| The report of that benchmark | `nix run .#bench-report` |
| llama.cpp's server (CPU) | `nix run .#llama-cpu -- -m model.gguf -ngl 0` |
| llama.cpp's server (Vulkan) | `nix run .#llama-vulkan -- -m model.gguf` |

## The benchmark and its report

`nix run .#bench` measures the engine the flake built (the same one `nix run .` serves) against the two llama.cpp
servers the flake builds. Every engine reads the same model file, with the same context, the same prompt text and
the same sampler, one request at a time. The run's files go to `bench-results/inkling-vs-llamacpp` (outside `docs/`),
because they hold paths and logs that are the machine's own.

The run covers both model files the flake carries: the GSQ-RCO IQ3_S file and the OBLITERATED IQ4_NL file. Each
file has its own group of three engines, and the three engines of a group read that group's file and nothing
else: the harness reads the file from the Strata run config (`--native`) and refuses the run when the machine
file names another one. The two files have their own prompt sets, because each file has its own chat template
(the OBLITERATED one has none in it, so it gets the pinned template).

The run's settings (the context, the threads, the llama.cpp flags and the notes about this machine) are in
`tools/bench/machine-rx570.json`. `STRATA_BENCH_SHORT_ROUNDS` (3), `STRATA_BENCH_LONG_ROUNDS` (1),
`STRATA_BENCH_OUT` and `STRATA_MACHINE` change what is run and where it goes. The cells run in phases: the
short questions three times (the decode comparison), then the 4k prompt once and the 16k prompt once (a long
prompt takes llama.cpp's CPU backend over two hours on a small card). `STRATA_BENCH_TIMEOUT` (3600 s) is how
long a server may stay silent during a request; the 16k cell gets its own limit, `STRATA_BENCH_LONG_TIMEOUT`
(10800 s), because the server says nothing while it reads the prompt.

`nix run .#bench-report` turns that run into a page in `docs/bench-results/`, with the shape of the other reports
there, and rebuilds the index of that folder. The page names no machine, no user and no address: the paths, the
login, the host name and the private addresses are replaced before the page is written.

The run this flake made on an RX 570 is published:
[2026-12-10-community-rx-570-gfx803-inkling-vs-llamacpp](bench-results/2026-12-10-community-rx-570-gfx803-inkling-vs-llamacpp/).
On the GSQ-RCO IQ3_S file Strata decoded at 7.10 tok/s, llama.cpp's CPU backend at 1.89 tok/s and its Vulkan
backend at 1.80 tok/s; on the OBLITERATED IQ4_NL file Strata decoded at 8.80 tok/s, llama.cpp's CPU backend at
1.82 tok/s and its Vulkan backend at 1.69 tok/s. Every engine of a group read that group's file, with the same
settings and the same prompt. The earlier run, with the GSQ file only, is published too:
[2026-12-05-community-rx-570-gfx803-inkling-vs-llamacpp](bench-results/2026-12-05-community-rx-570-gfx803-inkling-vs-llamacpp/).

The run takes hours on a small card (the 16k prompt alone is about three hours on an RX 570), because every arm
starts fresh and reads the whole prompt.

## What is pinned, and where

- nixpkgs 24.11: the ROCm 5.7 packages the AMD engine is compiled against. It is the last nixpkgs with them.
- A newer nixpkgs: the llama.cpp builds (the machine's own Vulkan driver needs a newer glibc) and the Python
  packages (the ones `terminal/requirements.txt` pins).
- llama.cpp b12939: the comparison's other two engines.
- The model: the fixed-output derivation in `nix/artifacts.nix` (the Inkling-2-Mini GSQ-RCO IQ3_S GGUF at a
  pinned Hugging Face commit).
- The OBLITERATED checkpoint: its own fixed-output derivation (the same, at its own pinned commit).
- The Vision shard: its own fixed-output derivation.
- The chat template: its own fixed-output derivation (the template of the GSQ file).

## Notes

- The Nix engine is built with the release engine's baseline, so an AVX2 CPU of any kind runs it. The setup's
  engine is built for the machine it is built on.
- The package serves the model from the store and never writes there. The engine's log and its working folder are
  in `$XDG_STATE_HOME/strata`.
- The package reads the card and the RAM and adds the Terminal's own placement plan to the engine's arguments
  (how much of the model goes to the card, how much to the RAM). Without it the engine plans for itself and keeps
  a tiny expert arena in the card's memory: 0.9 tok/s against 7.5 tok/s with the plan's caps on an RX 570.
- The package is for Linux on the AMD card (x86_64). The llama.cpp builds and the development environment are
  there for every system the flake lists.
- The setup still works the way it always did (`./setup.sh --backend hip`). The flake only adds a second way to
  get the same engine, with every input pinned.
