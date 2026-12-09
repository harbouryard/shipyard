"""Generate contracts/generated/ from the registered models, or check for drift.

    python -m shipyard_contracts.export --write   # regenerate contracts/generated/
    python -m shipyard_contracts.export --check   # fail if committed output drifted

Output (ADR 0007), every file generated, none edited by hand:

    schema/<Model>.<mode>.json  JSON Schema of each model in each mode
    ts/output.ts                TypeScript for what the API sends (serialization)
    ts/input.ts                 TypeScript for what the API accepts (validation)

Each model is exported in both modes, because a field can accept a different
shape than it serializes to (ADR 0004 follow-ups).
"""

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel
from pydantic.json_schema import models_json_schema

from shipyard_contracts.registry import MODELS

CONTRACTS_DIR = Path(__file__).resolve().parents[2]
GENERATED_DIR = CONTRACTS_DIR / "generated"
TS_PACKAGE_DIR = CONTRACTS_DIR / "ts"

type Mode = Literal["validation", "serialization"]
MODES: tuple[Mode, ...] = ("validation", "serialization")
TS_FILES: dict[Mode, str] = {
    "serialization": "ts/output.ts",
    "validation": "ts/input.ts",
}

# Takes a bundled JSON Schema and returns TypeScript source.
type ToTypeScript = Callable[[dict[str, Any]], str]


def json2ts(bundle: dict[str, Any]) -> str:
    """Convert a schema bundle with json-schema-to-typescript (contracts/ts)."""
    result = subprocess.run(
        # Same flag as scripts/verify.py: never let pnpm install during a check.
        ["pnpm", "--config.verify-deps-before-run=error", "exec", "node"]
        + ["scripts/json2ts.ts"],
        cwd=TS_PACKAGE_DIR,
        input=json.dumps(bundle),
        capture_output=True,
        text=True,
        encoding="utf-8",
        # pnpm is a .cmd shim on Windows, which CreateProcess cannot start directly.
        shell=os.name == "nt",
    )
    if result.returncode != 0:
        raise RuntimeError(f"json2ts failed:\n{result.stderr}")
    return result.stdout


def _strip_property_titles(node: object) -> None:
    """Drop the per-field titles Pydantic adds, so the TypeScript generator
    inlines field types instead of declaring an alias for every field."""
    if isinstance(node, dict):
        for prop in node.get("properties", {}).values():
            prop.pop("title", None)
        for value in node.values():
            _strip_property_titles(value)
    elif isinstance(node, list):
        for value in node:
            _strip_property_titles(value)


def bundle(models: Iterable[type[BaseModel]], mode: Mode) -> dict[str, Any]:
    """One schema holding every model once in $defs, rooted at their union."""
    models = list(models)
    refs, schema = models_json_schema([(m, mode) for m in models], title="Contract")
    _strip_property_titles(schema)
    schema["anyOf"] = [refs[(m, mode)] for m in models]
    return schema


def render(
    models: Iterable[type[BaseModel]], to_ts: ToTypeScript = json2ts
) -> dict[str, str]:
    """Return {path relative to generated/: file text} for every output file."""
    models = list(models)
    files: dict[str, str] = {}
    for model in models:
        for mode in MODES:
            name = f"schema/{model.__name__}.{mode}.json"
            if name in files:
                raise ValueError(f"two registered models are named {model.__name__}")
            schema = model.model_json_schema(mode=mode)
            files[name] = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    for mode in MODES:
        files[TS_FILES[mode]] = to_ts(bundle(models, mode))
    return files


def _existing(directory: Path) -> dict[str, str]:
    return {
        p.relative_to(directory).as_posix(): p.read_text(encoding="utf-8")
        for p in directory.rglob("*")
        if p.is_file()
    }


def find_drift(expected: dict[str, str], directory: Path) -> list[str]:
    """Describe every difference between expected files and those in directory."""
    actual = _existing(directory) if directory.is_dir() else {}
    problems = [f"missing: {n}" for n in sorted(expected.keys() - actual.keys())]
    problems += [f"stale:   {n}" for n in sorted(actual.keys() - expected.keys())]
    problems += [
        f"changed: {n}"
        for n in sorted(expected.keys() & actual.keys())
        if expected[n] != actual[n]
    ]
    return problems


def write(expected: dict[str, str], directory: Path) -> None:
    """Make directory hold exactly the expected files."""
    if directory.is_dir():
        for name in _existing(directory).keys() - expected.keys():
            (directory / name).unlink()
    for name, text in expected.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shipyard_contracts.export")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true", help="regenerate the output")
    action.add_argument("--check", action="store_true", help="fail on drift")
    args = parser.parse_args(argv)

    expected = render(MODELS)
    if args.write:
        write(expected, GENERATED_DIR)
        print(f"wrote {len(expected)} file(s) to {GENERATED_DIR}")
        return 0

    problems = find_drift(expected, GENERATED_DIR)
    if problems:
        print(
            "contracts drift: contracts/generated/ does not match the Pydantic models"
        )
        for problem in problems:
            print(f"  {problem}")
        print("run `make contracts` and commit the result; never edit generated/")
        return 1
    print(f"contracts in sync: {len(MODELS)} model(s), {len(expected)} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
