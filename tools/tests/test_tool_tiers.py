"""Every ToolSpec in shipyard_tools is registered with a valid risk tier (B-2).

Review 2026-12-10, B-2: `ToolSpec.model_validate({...})` with no tier, in a
module nothing imports, passed verify and evals. mypy only sees the
`ToolSpec(...)` spelling, and test_reference_tools.py pins the existing tiers.

This judges the objects, not the spelling. It imports every module of the
package (a tierless spec fails right there) and then requires:

- every ToolSpec held at module level, directly or in a tuple, list, set or
  dict, is in a registry;
- every registered spec still validates as a ToolSpec, so `model_construct`
  and later mutation cannot smuggle in a missing or unknown tier;
- its tier is one of RiskTier's values;
- each registry key is the spec's name, and names are unique.

A registry is any module-level mapping whose values are ToolSpecs or objects
with a `.spec` ToolSpec (RegisteredTool). The agent can only call what is in
the registry (before_tool_call blocks unknown tools), so these are the specs
that matter at runtime.

Each run also builds a package holding each bypass and checks the walker
reports it, so the guard is proven against the bypass, not only on a clean tree.
"""

from __future__ import annotations

import importlib
import pkgutil
import sys
import textwrap
from collections.abc import Iterator, Mapping
from pathlib import Path
from types import ModuleType
from typing import Any, get_args

import pytest
from pydantic import ValidationError
from shipyard_contracts.platform import RiskTier, ToolSpec

TIERS = set(get_args(RiskTier.__value__))


def modules(package: str) -> Iterator[tuple[str, ModuleType | Exception]]:
    """(name, module) for the package and every submodule, or the import error."""
    root = importlib.import_module(package)
    yield package, root
    for info in pkgutil.walk_packages(root.__path__, prefix=f"{package}."):
        try:
            yield info.name, importlib.import_module(info.name)
        except Exception as e:  # any import failure is a finding
            yield info.name, e


def specs_in(value: object, depth: int = 0) -> Iterator[ToolSpec]:
    """ToolSpecs held by a module-level value, looking into plain containers."""
    if isinstance(value, ToolSpec):
        yield value
    elif isinstance(getattr(value, "spec", None), ToolSpec):
        yield value.spec  # type: ignore[attr-defined]
    elif depth < 3 and isinstance(value, Mapping):
        for v in value.values():
            yield from specs_in(v, depth + 1)
    elif depth < 3 and isinstance(value, (list, tuple, set, frozenset)):
        for v in value:
            yield from specs_in(v, depth + 1)


def registry_entries(value: object) -> dict[Any, ToolSpec] | None:
    """{key: spec} when value is a registry, else None."""
    if not isinstance(value, Mapping) or not value:
        return None
    entries: dict[Any, ToolSpec] = {}
    for key, v in value.items():
        spec = v if isinstance(v, ToolSpec) else getattr(v, "spec", None)
        if not isinstance(spec, ToolSpec):
            return None
        entries[key] = spec
    return entries


def tier_problems(package: str) -> list[str]:
    problems: list[str] = []
    loaded: list[tuple[str, ModuleType]] = []
    for name, mod in modules(package):
        if isinstance(mod, Exception):
            problems.append(f"{name}: does not import: {type(mod).__name__}: {mod}")
        else:
            loaded.append((name, mod))

    registered: dict[int, ToolSpec] = {}
    names: dict[str, str] = {}
    for modname, mod in loaded:
        for attr, value in vars(mod).items():
            entries = registry_entries(value)
            if entries is None:
                continue
            where = f"{modname}.{attr}"
            for key, spec in entries.items():
                registered[id(spec)] = spec
                if key != spec.name:
                    problems.append(f"{where}[{key!r}]: key is not the spec's name")
                if spec.name in names and names[spec.name] != where:
                    problems.append(
                        f"{where}: {spec.name!r} is also registered in"
                        f" {names[spec.name]}"
                    )
                names.setdefault(spec.name, where)
                try:
                    ToolSpec.model_validate(spec.model_dump())
                except ValidationError as e:
                    problems.append(f"{where}[{key!r}]: not a valid ToolSpec: {e}")
                if spec.risk_tier not in TIERS:
                    problems.append(
                        f"{where}[{key!r}]: risk tier {spec.risk_tier!r} is not one"
                        f" of {sorted(TIERS)}"
                    )

    for modname, mod in loaded:
        for attr, value in vars(mod).items():
            if isinstance(value, ModuleType):
                continue
            for spec in specs_in(value):
                if id(spec) not in registered:
                    problems.append(
                        f"{modname}.{attr}: ToolSpec {getattr(spec, 'name', '?')!r}"
                        " is not in any tool registry"
                    )
    return problems


def test_every_tool_spec_is_registered_with_a_tier() -> None:
    assert tier_problems("shipyard_tools") == []


# --- the walker catches each bypass -----------------------------------------

BYPASSES = {
    # The review's bypass: a tierless spec in a module nothing imports.
    "tierless.py": """
        from shipyard_contracts.platform import ToolSpec
        SPEC = ToolSpec.model_validate(
            {"name": "tierless", "description": "d", "input_schema": {}}
        )
    """,
    "unregistered.py": """
        from shipyard_contracts.platform import ToolSpec
        SPECS = [ToolSpec(name="stray", description="d", risk_tier="read",
                          input_schema={})]
    """,
    "registry.py": """
        from shipyard_contracts.platform import ToolSpec
        TOOLS = {
            "constructed": ToolSpec.model_construct(
                name="constructed", description="d", risk_tier="none",
                input_schema={},
            ),
            "wrong_key": ToolSpec(name="other_name", description="d",
                                  risk_tier="write", input_schema={}),
        }
    """,
    # ToolSpec is frozen, so only a bypass of the model can change a tier.
    "mutated.py": """
        from shipyard_contracts.platform import ToolSpec
        SPEC = ToolSpec(name="mutated", description="d", risk_tier="read",
                        input_schema={})
        object.__setattr__(SPEC, "risk_tier", "none")
        TOOLS = {"mutated": SPEC}
    """,
}


@pytest.fixture
def bypass_package(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    name = "tier_bypass_pkg"
    pkg = tmp_path / name
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")
    for file, body in BYPASSES.items():
        (pkg / file).write_text(textwrap.dedent(body), encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    yield name
    for mod in [m for m in sys.modules if m == name or m.startswith(f"{name}.")]:
        del sys.modules[mod]


@pytest.mark.parametrize(
    "expected",
    [
        "tier_bypass_pkg.tierless: does not import: ValidationError",
        "tier_bypass_pkg.unregistered.SPECS: ToolSpec 'stray' is not in any",
        "tier_bypass_pkg.registry.TOOLS['constructed']: not a valid ToolSpec",
        "tier_bypass_pkg.registry.TOOLS['constructed']: risk tier 'none'",
        "tier_bypass_pkg.registry.TOOLS['wrong_key']: key is not the spec's name",
        "tier_bypass_pkg.mutated.TOOLS['mutated']: not a valid ToolSpec",
    ],
)
def test_walker_reports_bypass(bypass_package: str, expected: str) -> None:
    problems = tier_problems(bypass_package)
    assert any(p.startswith(expected) for p in problems), "\n".join(problems)
