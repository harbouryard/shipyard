"""Export the JSON Schema of every registered contract, or check for drift.

    python -m shipyard_contracts.export --write   # regenerate contracts/schema/
    python -m shipyard_contracts.export --check   # fail if committed output drifted

Each model is exported in both modes, because a field can accept a different
shape than it serializes to (ADR 0004 follow-ups).
"""

import argparse
import json
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from shipyard_contracts.registry import MODELS

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "schema"
MODES: tuple[Literal["validation", "serialization"], ...] = (
    "validation",
    "serialization",
)
KEEP = ".gitkeep"


def render(models: Iterable[type[BaseModel]]) -> dict[str, str]:
    """Return {file name: file text} for every model in every mode."""
    files: dict[str, str] = {}
    for model in models:
        for mode in MODES:
            name = f"{model.__name__}.{mode}.json"
            if name in files:
                raise ValueError(f"two registered models are named {model.__name__}")
            schema = model.model_json_schema(mode=mode)
            files[name] = json.dumps(schema, indent=2, sort_keys=True) + "\n"
    return files


def find_drift(expected: dict[str, str], directory: Path) -> list[str]:
    """Describe every difference between expected files and those in directory."""
    actual = {
        p.name: p.read_text(encoding="utf-8")
        for p in directory.glob("*.json")
        if p.is_file()
    }
    problems = [f"missing: {n}" for n in sorted(expected.keys() - actual.keys())]
    problems += [f"stale:   {n}" for n in sorted(actual.keys() - expected.keys())]
    problems += [
        f"changed: {n}"
        for n in sorted(expected.keys() & actual.keys())
        if expected[n] != actual[n]
    ]
    return problems


def write(expected: dict[str, str], directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for path in directory.glob("*.json"):
        if path.name not in expected:
            path.unlink()
    for name, text in expected.items():
        (directory / name).write_text(text, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shipyard_contracts.export")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--write", action="store_true", help="regenerate the schema")
    action.add_argument("--check", action="store_true", help="fail on drift")
    args = parser.parse_args(argv)

    expected = render(MODELS)
    if args.write:
        write(expected, SCHEMA_DIR)
        print(f"wrote {len(expected)} schema file(s) to {SCHEMA_DIR}")
        return 0

    problems = find_drift(expected, SCHEMA_DIR)
    if problems:
        print("contracts drift: contracts/schema/ does not match the Pydantic models")
        for problem in problems:
            print(f"  {problem}")
        print("run `make contracts` and commit the result")
        return 1
    print(f"contracts in sync: {len(MODELS)} model(s), {len(expected)} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
