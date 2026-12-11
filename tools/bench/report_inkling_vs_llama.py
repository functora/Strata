#!/usr/bin/env python3
"""The benchmark report: the run's numbers as a page in docs/bench-results/.

    python tools/bench/report_inkling_vs_llama.py --run RUN_DIR --out docs/bench-results
                                                    [--date YYYY-MM-DD] [--card "AMD Radeon RX 570 Series"]

The page has the shape of the other reports in docs/bench-results/: the hardware and the software, the model
and the configuration, the method, the numbers and the limits.  Nothing that names the machine goes into it:
the paths, the login, the host name and the private addresses are replaced (the redactor of
terminal/strata_cli/bench_facts.py), and the rows keep the fields a reader needs and nothing else.

The run's own files (the server logs, the raw rows with their paths) stay in the run's folder: only the
report is published.
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tools" / "bench"))
sys.path.insert(0, str(REPO / "terminal"))

import bench_inkling_vs_llama as harness  # noqa: E402
from strata_cli import bench_facts  # noqa: E402

ARM_NAMES = ("strata", "llama-cpu", "llama-vulkan")
ARM_TITLES = {
    "strata": "Strata",
    "llama-cpu": "llama.cpp (CPU)",
    "llama-vulkan": "llama.cpp (Vulkan)",
}
# The llama.cpp backends as the report names them.
VARIANT_TITLES = {"cpu": "CPU", "vulkan": "Vulkan"}
CARD_PATTERNS = (
    r"Vulkan\d+:\s*([^(\n]+?)\s*\(",
    r"Device \d+:\s*([^(\n]+?)\s*\(",
    r"ggml_vulkan:\s*Device \d+:\s*([^(\n]+)",
)
KV_PATTERNS = (
    r"Auto-selected (\S+) KV cache",
    r"kv cache[= ](?:format )?(\S+)",
)
FIT_PATTERNS = (
    r"fit:\s*(\d+)\s*/\s*(\d+)\s+layers",
    r"loaded (\d+)/(\d+) layers",
)


# ---- what the run's folder holds ----------------------------------------------------------------------------------

def read_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def log_text(run_dir: Path, arm: str) -> str:
    """The text of the newest server log of one arm ("" when there is none)."""
    logs = sorted(run_dir.glob(f"server-{arm}-*.txt"), key=lambda path: path.stat().st_mtime)
    return logs[-1].read_text(encoding="utf-8", errors="replace") if logs else ""


def first_match(text: str, pattern: str) -> str:
    match = re.search(pattern, text)
    return match.group(1).strip() if match else ""


def last_match(text: str, pattern: str) -> str:
    """The last match of a pattern: the fit log's lines come in tries, and the last one is the decision."""
    matches = re.findall(pattern, text)
    return matches[-1].strip() if matches else ""


def first_pair(text: str, pattern: str) -> tuple[str, str]:
    match = re.search(pattern, text)
    return (match.group(1).strip(), match.group(2).strip()) if match else ("", "")


def card_name(run_dir: Path, machine: dict = None) -> str:
    """The card's name: as the engine that ran on it printed it, else as the machine file says it."""
    for arm in arm_names(machine):
        text = log_text(run_dir, arm)
        for pattern in CARD_PATTERNS:
            name = first_match(text, pattern)
            if name:
                return name
    return str((machine or {}).get("card") or "")


def vram_total_mib() -> int | None:
    """The card's memory in MiB, from the amdgpu driver's own counter."""
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        try:
            return int((card / "device" / "mem_info_vram_total").read_text().strip()) // (1024 * 1024)
        except (OSError, ValueError):
            continue
    return None


def cpu_name() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or ""


def ram_gib() -> float | None:
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return round(int(line.split()[1]) * 1024 / 2 ** 30, 1)
    except OSError:
        pass
    return None


def os_name() -> str:
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return "NixOS" if Path("/etc/NIXOS").exists() else platform.system()


def commit_of(folder: Path) -> str:
    commit = bench_facts.git_commit(folder)
    return commit[:12] if commit else ""


def pinned_model(name: str, size) -> tuple[int | None, str | None]:
    """The size and the SHA-256 the repository pins for this model file ("" when it pins none)."""
    try:
        from strata_control import inkling_family
    except ImportError:
        return size, None
    for file_name, pin in inkling_family.ALL_FILES.items():
        if file_name == name and pin:
            return pin[0], pin[1]
    return size, None


def slug_of(text: str) -> str:
    """A name for the folder: the card's name in lower case, without the vendor and the punctuation."""
    words = [word for word in re.split(r"[^A-Za-z0-9]+", text) if word]
    while words and words[0].lower() in ("amd", "radeon", "nvidia", "geforce", "intel", "arc"):
        words.pop(0)
    return "-".join(word.lower() for word in words) or "card"


def store_paths_out(text: str) -> str:
    """The store paths of a log as their own file names: a store path says nothing a reader needs."""
    return re.sub(r"/nix/store/[^\s\"']+", lambda match: Path(match.group(0)).name, text)


# ---- the report ---------------------------------------------------------------------------------------------------

def arm_names(machine: dict = None) -> list[str]:
    """The arms of the run: the machine file's own arms (the old names are the fallback)."""
    names = [str(arm.get("name")) for arm in (machine or {}).get("arms") or [] if arm.get("name")]
    return names or list(ARM_NAMES)


def arms_of_model(machine: dict, key: str) -> dict:
    """The arms of one model, by their role: "strata", "llama-cpu", "llama-vulkan"."""
    out = {}
    for arm in (machine or {}).get("arms") or []:
        if arm.get("model") != key:
            continue
        role = "strata" if arm.get("kind") == "strata" else f"llama-{arm.get('variant', 'cpu')}"
        out[role] = str(arm.get("name"))
    return out


def arm_titles(machine: dict) -> dict:
    """The name each arm is shown under: its kind and its model's label."""
    titles = {}
    for arm in (machine or {}).get("arms") or []:
        name = str(arm.get("name") or "")
        if not name:
            continue
        label = str(((machine or {}).get("models") or {}).get(arm.get("model"), {}).get("label") or "")
        if arm.get("kind") == "strata":
            titles[name] = f"Strata ({label})" if label else "Strata"
        else:
            variant = VARIANT_TITLES.get(str(arm.get("variant", "cpu")), str(arm.get("variant", "cpu")).upper())
            titles[name] = f"llama.cpp ({variant}, {label})" if label else f"llama.cpp ({variant})"
    return titles


def arm_label(arm: str, titles: dict = None) -> str:
    return (titles or {}).get(arm) or ARM_TITLES.get(arm, arm)


def short_cell(results: dict) -> str:
    for summary in results.get("summaries") or []:
        if summary.get("cell") == "short" and str(summary.get("arm", "")).startswith("strata"):
            return "short"
    return "short"


def decode_median(results: dict, arm: str, cell: str) -> float | None:
    for summary in results.get("summaries") or []:
        if summary.get("arm") == arm and summary.get("cell") == cell:
            return (summary.get("decode_tps") or {}).get("median")
    return None


def headline(results: dict) -> str:
    """The first line of the report: the decode rates of the short cell, next to each other, for every model."""
    machine = results.get("machine") or {}
    titles = arm_titles(machine)
    cell = short_cell(results)
    sentences = []
    for key, model in (machine.get("models") or {}).items():
        arms = arms_of_model(machine, key)
        rates = {role: decode_median(results, arm, cell) for role, arm in arms.items()}
        if not rates.get("strata"):
            continue
        label = str(model.get("label") or "")
        text = "**%s decodes at %s tok/s**" % (arm_label(arms["strata"], titles), f"{rates['strata']:.2f}")
        for role in ("llama-cpu", "llama-vulkan"):
            if rates.get(role):
                text += ", %s at %s tok/s (%.1fx slower)" % (
                    arm_label(arms[role], titles), f"{rates[role]:.2f}", rates["strata"] / rates[role])
        sentences.append(text + ".")
    return " ".join(sentences)


def cell_of(value) -> str:
    return f"{value:.2f}" if isinstance(value, (int, float)) else "-"


def results_table(results: dict, titles: dict = None) -> list[str]:
    lines = ["| arm | cell | n | failed | prompt tok/s | decode tok/s (median) | TTFT s | first answer s | total s | output tokens |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for summary in results.get("summaries") or []:
        decode = summary.get("decode_tps") or {}
        lines.append("| {arm} | {cell} | {n} | {failed} | {prompt} | {decode} | {ttft} | {answer} | {total} | {output} |".format(
            arm=arm_label(summary.get("arm", ""), titles), cell=summary.get("cell", ""), n=decode.get("n", 0),
            failed=summary.get("failed", 0),
            prompt=cell_of((summary.get("prompt_tps") or {}).get("median")),
            decode=cell_of(decode.get("median")),
            ttft=cell_of((summary.get("ttft_s") or {}).get("median")),
            answer=cell_of((summary.get("first_answer_s") or {}).get("median")),
            total=cell_of((summary.get("total_s") or {}).get("median")),
            output=cell_of((summary.get("output_n") or {}).get("median"))))
    return lines


def sessions_table(results: dict, baseline_gib: float, titles: dict = None) -> list[str]:
    lines = ["| arm | requests | model load s | peak VRAM MiB | peak RSS GiB | system used GiB |",
             "|---|---:|---:|---:|---:|---:|"]
    for session in results.get("sessions") or []:
        lines.append("| {arm} | {requests} | {load} | {vram} | {rss} | {sys} |".format(
            arm=arm_label(session.get("arm", ""), titles), requests=session.get("requests", 0), load=session.get("load_s", 0),
            vram=session.get("vram_peak_mib", 0), rss=session.get("rss_peak_gib", 0), sys=session.get("sys_used_gib", 0)))
    if baseline_gib:
        lines += ["", "The system had %.2f GiB in use before the first engine started." % baseline_gib]
    return lines


def readme(result: dict) -> str:
    """The report page."""
    results = result["results"]
    machine = results.get("machine") or {}
    models = result["models"]
    card = result["card"] or "the card"
    archs = result["archs"]
    titles = result["arm_titles"]

    lines = ["# Community benchmark: %s%s, Inkling-2-Mini against llama.cpp" % (card, (" (" + archs + ")") if archs else ""), ""]
    if result.get("headline"):
        lines += [result["headline"], ""]
    lines += ["The same model file, the same settings and the same prompt on every engine: Strata's own HIP "
              "engine, llama.cpp's CPU backend and llama.cpp's Vulkan backend.", ""]
    if len(models) > 1:
        lines += ["Each model file ran through its own group of three engines; the groups are named in the "
                  "tables below.", ""]

    lines += ["## Hardware and software", ""]
    lines += ["- GPU: %s%s." % (card, ("; %d MiB VRAM" % result["vram_mib"]) if result.get("vram_mib") else "")]
    lines += ["- CPU: %s; %s threads." % (result["cpu"] or "not read", machine.get("threads", "?"))]
    lines += ["- RAM: %s GiB." % (result["ram_gib"] if result.get("ram_gib") else "not read")]
    lines += ["- OS: %s; kernel %s." % (result["os"], platform.release())]
    lines += ["- Driver: the amdgpu kernel driver (the card's own); the Vulkan backend of llama.cpp used Mesa's RADV."]
    lines += ["- Strata: the source tree this report was made from (commit %s); engine %s, compiled from source for %s%s." % (
        result["commit"] or "not read", result["engine_version"] or "not read", archs or "this card",
        (" (ROCm %s)" % result["rocm"]) if result.get("rocm") else "")]
    lines += ["- llama.cpp: %s (the pinned upstream build), the CPU backend and the Vulkan backend." % (
        result["llama_version"] or "the pinned build")]
    if any(model.get("from_store") for model in models):
        lines += ["- The Strata arm ran from the Nix package: the engine, the model file and the tokenizer came "
                  "from the store, so the same inputs give the same bytes on every machine."]
    lines += ["- The model files:"]
    for model in models:
        lines += ["  - `%s` (%s): %s bytes%s." % (
            model["name"], model["label"] or "the model", model["size"] if model.get("size") else "?",
            (", sha256 `%s`" % model["sha256"]) if model.get("sha256") else "")]
    lines += [""]

    lines += ["## Model and configuration", ""]
    lines += ["- Context %s tokens, one request at a time, %s threads, greedy (temperature 0), thinking off." % (
        machine.get("context", "?"), machine.get("threads", "?"))]
    lines += ["- The same prompt text for every engine: the Strata server's own renderer wrote it, and the two "
              "llama.cpp arms read that text as a raw completion (llama.cpp's Inkling chat parser drops the answer "
              "when the prompt already opened the text turn)."]
    for model in models:
        arm = arms_of_model(machine, model["key"]).get("strata", "")
        details = []
        if model.get("placement"):
            details.append("placement: %s (the Terminal's own plan for this card and this machine's RAM)" % model["placement"])
        if model.get("kv_cache"):
            details.append("KV cache: %s (the engine chose it after the model was loaded)" % model["kv_cache"])
        if details:
            lines += ["- The Strata arm of %s: %s." % (model["label"] or model["name"], "; ".join(details))]
    lines += ["- The llama.cpp arms: the same file, `-ngl 0` on the CPU and no `-ngl` on Vulkan, so llama.cpp's own "
              "`--fit` decided what fits on the card."]
    lines += [""]

    lines += ["## Method", ""]
    lines += ["- Every round starts every engine fresh (the model is too big to keep two loaded), the arm order "
              "rotates, and the next arm waits until the card's memory is back to what it was."]
    lines += ["- The rates are the engines' own timings (prompt and decode tok/s); the latencies are the client's clock."]
    lines += ["- The cells: the short questions (%s tokens of prompt), a %s-token prompt and a %s-token prompt." % (
        result.get("short_prompt_n", "?"), result.get("prompt_4k_n", "?"), result.get("prompt_16k_n", "?"))]
    lines += ["- The long prompts are the benchmark's own word list, repeated to the length asked for: they measure "
              "the prompt path, not the model's reading."]
    lines += ["- The answer cap: %s tokens for the long cells, %s for the short ones." % (
        result.get("max_tokens", 256), harness.SHORT_MAX_TOKENS)]
    lines += [""]

    lines += ["## Results", ""]
    lines += results_table(results, titles)
    lines += ["", "### The card and the host, per arm", ""]
    lines += sessions_table(results, result.get("baseline_sys_gib") or 0.0, titles)
    lines += [""]

    lines += ["## Correctness and limitations", ""]
    for note in result["limits"]:
        lines.append("- %s" % note)
    lines += ["- Every row is in [runs.json](runs.json); the exact prompts are in [prompts](prompts/)."]
    lines += []
    return "\n".join(lines)


def limits_of(result: dict) -> list[str]:
    """What a reader has to know before the numbers are used."""
    notes = []
    if result.get("drafter_note"):
        notes.append(result["drafter_note"])
    models = result.get("models") or []
    for model in models:
        if not model.get("fit_note"):
            continue
        text = model["fit_note"]
        if model.get("fit_log"):
            text += " The load's own lines are in [%s](%s)." % (model["fit_log"], model["fit_log"])
        notes.append("%s: %s" % (model["label"] or model["name"], text) if len(models) > 1 else text)
    if not models and result.get("fit_note"):
        notes.append(result["fit_note"] + (" The load's own lines are in [fit.log](fit.log)."
                                          if result.get("fit_log") else ""))
    count = len(models) or 1
    notes.append("One card, one machine and %s: the numbers are this card's, not a class of cards." % (
        "one model file" if count == 1 else "%d model files" % count))
    notes.append("The machine was not isolated: other programs on it may have added small noise.")
    notes.append("Speed is not answer quality: the same two questions were asked on every engine "
                 "(the answers are in [answers](answers/), one file per engine).")
    notes.append("The Strata arm ran with Strata's own HIP engine; the two llama.cpp arms ran "
                 "with the pinned upstream build.")
    return notes


def engine_version_of(engine) -> str:
    """The engine's version as the report says it: a source build has no release number.

    The engine's own report is a dict; llama.cpp's is the version line itself.
    """
    version = str(engine.get("version") or "") if isinstance(engine, dict) else str(engine or "")
    if version in ("", "local"):
        return "a source build"
    return version


def llama_version_of(llama) -> str:
    """llama.cpp's version: the run's own report is the version line itself, not a dict."""
    if isinstance(llama, dict):
        return str(llama.get("version") or "")
    return str(llama or "")


def fit_note_of_notes(notes: list[str]) -> str:
    """What the machine file says about llama.cpp's placement, when the run's own log does not say it.

    The sentence is the machine file's own: it names a separate load with llama.cpp's verbose output, and the
    report says so, because that is where the number came from.
    """
    for note in notes:
        for sentence in re.split(r"(?<=[.!?])\s+", note):
            if "offload" in sentence.lower() and "layer" in sentence.lower():
                return "llama.cpp's own placement: %s" % sentence.strip()
    return ""


def run_config_of(machine: dict, key: str = "") -> dict:
    """The Strata run config the run used."""
    model = (machine.get("models") or {}).get(key) or {}
    path = model.get("strata_cfg") or machine.get("strata_cfg")
    if not path:
        return {}
    try:
        return read_json(path)
    except (OSError, TypeError, ValueError, KeyError, json.JSONDecodeError):
        return {}


def model_name_of(config: dict, model_path: Path) -> str:
    """The model's own file name: the run config's --native argument (the name the package gave it).

    The path the run resolved points into the store, where a file keeps the name the store gave it.
    """
    args = [str(arg) for arg in (config.get("args") or [])]
    if "--native" in args:
        index = args.index("--native") + 1
        if index < len(args):
            return Path(args[index]).name
    return model_path.name


def placement_of(config: dict) -> str:
    """The placement the engine was given: how much of the experts goes to the card, how much to the RAM."""
    args = [str(a) for a in (config.get("args") or [])]
    caps = {}
    for flag, name in (("--vram-experts-gb", "the card"), ("--ram-experts-gb", "the RAM")):
        if flag in args and args.index(flag) + 1 < len(args):
            caps[name] = args[args.index(flag) + 1]
    return ", ".join("%s GiB of the experts in %s" % (amount, where) for where, amount in caps.items())


def fit_note_of(text: str) -> str:
    """What llama.cpp's own log says about where it put the model.

    The fit tries the layers from the top down, so the last line is the decision: the model stays in the
    machine's memory and the card keeps the compute buffers.
    """
    for pattern in (r"offloaded (\d+)/(\d+) layers", r"fit:\s*(\d+)\s*/\s*(\d+)\s+layers",
                    r"loaded (\d+)/(\d+) layers"):
        matches = re.findall(pattern, text)
        if matches:
            loaded, total = matches[-1]
            break
    else:
        return ""
    mapped = last_match(text, r"CPU_Mapped model buffer size =\s*([\d.]+) MiB")
    compute = last_match(text, r"Vulkan0 compute buffer size =\s*([\d.]+) MiB")
    note = "llama.cpp's `--fit` put %s of %s layers on the card" % (loaded, total)
    if mapped:
        note += ": the model stays in the machine's memory (%s MiB)" % mapped
    if compute:
        note += " and the card holds the compute buffers (%s MiB)" % compute
    return note + ", so the Vulkan arm ran on the CPU's memory with the GPU's compute."


def drafting_note(text: str, notes: list[str]) -> str:
    """Why drafting was off (or on): the engine's own command line, and the setup's probe."""
    if "--draft off" not in text:
        return ""
    sentences = []
    for note in notes:
        sentences += [sentence.strip() for sentence in re.split(r"(?<=[.!?])\s+", note)]
    probe = next((sentence for sentence in sentences
                  if "drafting probe" in sentence.lower() and "no gain" in sentence.lower()), "")
    reason = next((sentence for sentence in sentences
                   if "wave32" in sentence.lower() and "drafter" in sentence.lower()), "")
    out = "Drafting was off on this card: the setup's probe found no gain from the DFlash 2 drafter, " \
          "so every arm decoded one token at a time."
    return " ".join([out, reason or probe]).strip()


def models_of(machine: dict, run_dir: Path) -> list[dict]:
    """Every model of the run: its label, its file, its size and its hash, and what the Strata arm did with it."""
    out = []
    for key, model in (machine.get("models") or {}).items():
        config = run_config_of(machine, key)
        info = model.get("model_file") or {}
        path = Path(str(info.get("path") or model.get("gguf") or ""))
        name = model_name_of(config, path)
        size, sha256 = pinned_model(name, info.get("size"))
        arms = arms_of_model(machine, key)
        arm = arms.get("strata", "")
        strata_log = log_text(run_dir, arm)
        kv_cache = ""
        for pattern in KV_PATTERNS:
            kv_cache = first_match(strata_log, pattern)
            if kv_cache:
                break
        fit_log = "fit-%s.log" % key
        fit_file = run_dir / fit_log
        fit_text = fit_file.read_text(encoding="utf-8", errors="replace") if fit_file.is_file() \
            else log_text(run_dir, arms.get("llama-vulkan", ""))
        out.append({"key": key, "label": str(model.get("label") or ""), "name": name, "size": size, "sha256": sha256,
                    "path": str(path), "from_store": str(path).startswith("/nix/store/"),
                    "placement": placement_of(config), "kv_cache": kv_cache,
                    "fit_note": fit_note_of(fit_text),
                    "fit_log": fit_log if fit_file.is_file() else "",
                    "engine_log": engine_log_text(run_dir, arm)})
    return out


def engine_log_text(run_dir: Path, arm: str) -> str:
    """The engine's own log of one Strata arm (the run writes it beside the server's output)."""
    logs = sorted(run_dir.glob(f"engine-{arm}.txt"), key=lambda path: path.stat().st_mtime)
    return logs[-1].read_text(encoding="utf-8", errors="replace") if logs else ""


def build(run_dir: Path, card_override: str = "") -> dict:
    """Everything the report says, read from the run's folder and from this machine."""
    saved = read_json(run_dir / "results.json") if (run_dir / "results.json").is_file() else {}
    machine_file = read_json(run_dir / "machine.json") if (run_dir / "machine.json").is_file() else {}
    extra = {key: value for key, value in saved.items() if key not in ("machine", "rows", "summaries", "sessions")}
    results = harness.summarize(run_dir, harness.normalise_machine(saved.get("machine") or machine_file), extra)
    machine = results.get("machine") or {}

    versions = results.get("versions") or {}
    if not versions and (run_dir / "versions.json").is_file():
        versions = read_json(run_dir / "versions.json")
    clean = bench_facts.redactor()

    models = models_of(machine, run_dir)
    model_info = machine.get("model_file") or {}
    model_path = Path(str(model_info.get("path") or machine.get("gguf") or ""))
    config = run_config_of(machine)
    model_name = model_name_of(config, model_path)
    size, sha256 = pinned_model(model_name, model_info.get("size"))

    engine = next((versions.get(arm) for arm in versions if str(arm).startswith("strata")), {}) or {}
    llama = next((versions.get(arm) for arm in versions if str(arm).startswith("llama")), {}) or {}

    strata_log = log_text(run_dir, next((arm for arm in arm_names(machine) if str(arm).startswith("strata")), "strata"))
    vulkan_log = log_text(run_dir, next((arm for arm in arm_names(machine) if str(arm).startswith("llama-vulkan")),
                                        "llama-vulkan"))

    kv_cache = ""
    for pattern in KV_PATTERNS:
        kv_cache = first_match(strata_log, pattern)
        if kv_cache:
            break

    drafter_note = ""
    engine_logs = [model.get("engine_log") or "" for model in models]
    if engine_logs:
        drafter_note = drafting_note(engine_logs[0], machine.get("notes") or [])
    if not drafter_note and "no drafter" in strata_log.lower():
        drafter_note = "Drafting was off on this card: the engine's DFlash 2 drafter needs a wave32 GPU (RDNA) " \
                       "and this card is wave64, so every arm decoded one token at a time."

    fit_note = ""
    loaded, total = first_pair(vulkan_log, FIT_PATTERNS[0])
    if not loaded:
        loaded, total = first_pair(vulkan_log, FIT_PATTERNS[1])
    if loaded and total:
        fit_note = ("llama.cpp's `--fit` put %s of %s layers on the card: the model does not fit in this card's "
                    "memory with a margin, so the Vulkan arm ran on the CPU's memory with the GPU's compute." %
                    (loaded, total))
    else:
        fit_note = fit_note_of_notes(machine.get("notes") or [])
    if models and models[0].get("fit_note"):
        fit_note = models[0]["fit_note"]

    placement = placement_of(config)

    prompt_counts = {}
    for row in results.get("rows") or []:
        cell = row.get("cell")
        if cell and row.get("prompt_n") and cell not in prompt_counts:
            prompt_counts[cell] = row["prompt_n"]

    baseline = (results.get("baseline_sys_used_bytes") or 0) / 2 ** 30
    result = {
        "results": results,
        "clean": clean,
        "card": card_override or card_name(run_dir, machine),
        "vram_mib": vram_total_mib(),
        "cpu": cpu_name(),
        "ram_gib": ram_gib(),
        "os": os_name(),
        "commit": commit_of(REPO),
        "engine_version": engine_version_of(engine),
        "archs": ", ".join(engine.get("archs") or []),
        "rocm": engine.get("rocm") or "",
        "llama_version": llama_version_of(llama),
        "model": {"name": model_name, "size": size, "sha256": sha256},
        "models": models,
        "arm_titles": arm_titles(machine),
        "from_store": str(model_path).startswith("/nix/store/"),
        "placement": placement,
        "kv_cache": kv_cache,
        "drafter_note": drafter_note,
        "fit_note": fit_note,
        "fit_log": (models[0].get("fit_log") if models else "") or ((run_dir / "fit.log").is_file() and "fit.log"),
        "baseline_sys_gib": round(baseline, 2),
        "short_prompt_n": prompt_counts.get("short", "?"),
        "prompt_4k_n": prompt_counts.get("4k", "?"),
        "prompt_16k_n": prompt_counts.get("16k", "?"),
        "max_tokens": 256,
    }
    result["headline"] = headline(results)
    result["limits"] = limits_of(result)
    return result


def published_rows(results: dict, clean) -> list[dict]:
    """The rows as they are published: the fields a reader needs, the free text redacted."""
    fields = ("arm", "round", "cell", "temp", "question", "status", "prompt_n", "output_n", "prompt_tps",
              "decode_tps", "ttft_s", "first_answer_s", "total_s", "load_s", "vram_peak_mib", "vram_source",
              "rss_peak_bytes", "sys_used_bytes", "error")
    machine = results.get("machine") or {}
    names = [str(arm.get("name")) for arm in machine.get("arms") or [] if arm.get("name")] or list(ARM_NAMES)
    order = {arm: index for index, arm in enumerate(names)}
    rows = sorted(results.get("rows") or [],
                  key=lambda row: (order.get(row.get("arm"), len(order)), row.get("round") or 0, row.get("cell") or ""))
    return [{field: (clean(row.get(field)) if isinstance(row.get(field), str) else row.get(field))
             for field in fields if field in row} for row in rows]


def write_report(run_dir: Path, out: Path, day: str, card_override: str = "") -> Path:
    """The report folder: the page, the rows, the prompts and the answers."""
    result = build(run_dir, card_override)
    clean = result["clean"]
    slug = "%s-community-%s%s-inkling-vs-llamacpp" % (        day, slug_of(result["card"]), ("-" + slug_of(result["archs"])) if result["archs"] else "")
    folder = out / slug
    folder.mkdir(parents=True, exist_ok=True)

    (folder / "README.md").write_text(readme(result), encoding="utf-8")
    (folder / "runs.json").write_text(json.dumps({
        "date": day,
        "model": result["model"],
        "models": [{"label": model["label"], "name": model["name"], "size": model["size"], "sha256": model["sha256"]}
                   for model in result["models"]],
        "hardware": {"card": result["card"], "vram_mib": result["vram_mib"], "cpu": result["cpu"],
                     "ram_gib": result["ram_gib"], "os": result["os"], "kernel": platform.release()},
        "software": {"strata_commit": result["commit"], "engine_version": result["engine_version"],
                     "archs": result["archs"], "rocm": result["rocm"], "llama_cpp": result["llama_version"]},
        "rows": published_rows(result["results"], clean),
    }, indent=1, ensure_ascii=False), encoding="utf-8")

    prompts = run_dir / "prompts"
    if prompts.is_dir():
        target = folder / "prompts"
        target.mkdir(exist_ok=True)
        for path in sorted(prompts.glob("*.txt")):
            shutil.copyfile(path, target / path.name)

    # The answers of the two quality questions: what each engine said, so a reader can look at them.
    quality = run_dir / "quality"
    if quality.is_dir():
        target = folder / "answers"
        target.mkdir(exist_ok=True)
        for path in sorted(quality.glob("*.txt")):
            (target / path.name).write_text(clean(path.read_text(encoding="utf-8", errors="replace")),
                                           encoding="utf-8")

    # llama.cpp's own lines about where it put the model: the load's log, without the store paths.
    for fit in sorted(run_dir.glob("fit*.log")):
        (folder / fit.name).write_text(store_paths_out(clean(fit.read_text(encoding="utf-8", errors="replace"))),
                                       encoding="utf-8")

    return folder


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="the run's folder (what `bench_inkling_vs_llama.py run` wrote)")
    parser.add_argument("--out", required=True, help="where the report folder goes (docs/bench-results)")
    parser.add_argument("--date", default=date.today().isoformat(), help="the day of the run (the folder's name)")
    parser.add_argument("--card", default="", help="the card's name, when the run's logs do not say it")
    args = parser.parse_args(argv)

    run_dir = Path(args.run).resolve()
    if not (run_dir / "raw").is_dir():
        print("no run in %s (no raw rows)" % run_dir, file=sys.stderr)
        return 1
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    folder = write_report(run_dir, out, args.date, args.card)
    print("wrote %s" % folder)
    index = REPO / "tools" / "bench_results_index.py"
    if index.is_file():
        subprocess.run([sys.executable, str(index)], cwd=str(REPO), check=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
