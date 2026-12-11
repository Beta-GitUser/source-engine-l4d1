"""What the retail L4D1 modules ask for, and how much of it this tree declares.

``mine`` reads one binary and says what is inside it. That answers "what is in
L4D1" but not "how far are we", which is the question that decides what to write
next. This module answers the second one by indexing the source tree once and
checking every name the modules carry against it.

Four kinds of name, four different kinds of gap:

* **interfaces** (``VEngineServer022``, ``VClient016``, …) - a name plus a version
  number. The engine refuses to hand out a version it does not implement, so a
  family present at the wrong number is a one-line alias away, while a family the
  tree has never heard of is new code;
* **datatables** (``DT_TerrorPlayer``) - the client and server must agree on these
  exactly, field by field, or entities mispredict and props read garbage;
* **entity classes** (``prop_physics``, ``infected``) - what a map's entity lumps
  are allowed to name;
* **convars** - what the config files and the game code are allowed to set.

The counts are deliberately blunt. A name found in the tree is not proof the
implementation is complete; a name missing is proof it is not there at all. That
asymmetry is why the report leads with what is missing.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

# A quoted interface name: family letters plus exactly three digits, e.g. "VEngineServer022".
INTERFACE_RE = re.compile(r'"([A-Za-z_][A-Za-z0-9_]*?)(\d{3})"')
DATATABLE_RE = re.compile(r"\bDT_[A-Za-z0-9_]+")
ENTITY_RE = re.compile(r"LINK_ENTITY_TO_CLASS\s*\(\s*([A-Za-z0-9_]+)")
CONVAR_RE = re.compile(r"\b(?:ConVar|ConCommand)\s+([A-Za-z0-9_]+)\s*\(")

SOURCE_SUFFIXES = {".h", ".hpp", ".cpp", ".c", ".cc", ".inl", ".inc"}

# Vendored code and prebuilt SDKs are not ours to count: a hit in thirdparty says
# nothing about what this port implements.
SKIP_DIRS = {
    "thirdparty", "external", "dx9sdk", "ivp", "gcsdk", "unittests", "devtools",
    ".git", "l4d1ctl", "dropbox", "__pycache__",
}

# Interfaces the *game* module provides (the engine asks it for these). Everything
# else in a module's interface list is something the module asks the engine or
# Steam for, which is the side this port has to satisfy.
GAME_PROVIDED_PREFIXES = (
    "ServerGameDLL", "ServerGameClients", "ServerGameEnts", "ServerGameTags",
    "ServerDllSharedAppSystems", "ClientDLL", "VClient", "GameUI",
    "ClientDllSharedAppSystems", "GameClientExports", "VClientEntityList",
    "VClientPrediction", "ClientAlphaPropertyMgr", "ClientLeafSystem",
    "ClientRenderTargets", "VClientTools", "VCLIENTTOOLS",
    "VCLIENTENGINETOOLS", "VSERVERTOOLS", "VSERVERENGINETOOLS",
    "VSERVERFOUNDRY", "VScriptManager", "PlayerInfoManager",
)


def _looks_like_family(family: str) -> bool:
    """Tell a real interface family from a string that merely ends in three digits.

    Real ones: ``VEngineServer``, ``VGUI_Surface``, ``G15_INTERFACE_VERSION``,
    ``IMATCHEXT_L4D_INTERFACE``. Near-misses that a string scan cannot otherwise
    separate: ``ACT_PRIMARYATTACK_XM1014`` (the version would be 14, family ends
    in a digit), ``Y0c021`` (mixed case with a digit buried in it), ``J051``
    (a single letter). Digits are fine inside an all-caps family, which is how
    ``G15_INTERFACE_VERSION001`` survives.
    """
    if len(family) < 3:
        return False
    if not any(ch.isalpha() for ch in family):
        return False
    if family[-1].isdigit():
        return False
    if any(ch.isdigit() for ch in family) and family != family.upper():
        return False
    return True


def split_interface(name: str) -> Tuple[str, Optional[int]]:
    """``VEngineServer022`` -> ``("VEngineServer", 22)``; anything else -> (name, None)."""
    match = INTERFACE_RE.fullmatch('"' + name + '"')
    if not match:
        return name, None
    family = match.group(1).rstrip("_")
    if not _looks_like_family(family):
        return name, None
    return family, int(match.group(2))


def is_game_provided(name: str) -> bool:
    return name.startswith(GAME_PROVIDED_PREFIXES)


@dataclass
class TreeIndex:
    interfaces: Dict[str, Set[str]] = field(default_factory=dict)   # exact name -> families seen
    families: Dict[str, Set[int]] = field(default_factory=dict)     # family -> versions declared
    datatables: Set[str] = field(default_factory=set)
    entities: Set[str] = field(default_factory=set)
    convars: Set[str] = field(default_factory=set)
    files: int = 0

    def has_interface(self, name: str) -> bool:
        return name in self.interfaces

    def versions_of(self, family: str) -> List[int]:
        return sorted(self.families.get(family, set()))


def _iter_sources(root: Path, skip: Set[str] = SKIP_DIRS) -> Iterable[Path]:
    for path in root.rglob("*"):
        if path.suffix.lower() not in SOURCE_SUFFIXES:
            continue
        if any(part in skip for part in path.parts):
            continue
        if not path.is_file():
            continue
        yield path


def index_tree(root: Path) -> TreeIndex:
    """One pass over the tree; every later question is a set lookup."""
    index = TreeIndex()
    for path in _iter_sources(root):
        try:
            text = path.read_text("utf-8", "replace")
        except OSError:
            continue
        index.files += 1
        where = str(path)

        for match in INTERFACE_RE.finditer(text):
            literal = match.group(0)[1:-1]
            family, version = split_interface(literal)
            if version is None:
                continue  # a near-miss, not an interface
            index.interfaces.setdefault(literal, set()).add(where)
            index.families.setdefault(family, set()).add(version)

        index.datatables.update(DATATABLE_RE.findall(text))
        index.entities.update(ENTITY_RE.findall(text))
        index.convars.update(CONVAR_RE.findall(text))

    return index


# Steam interfaces are handed out by libsteam_api at runtime, not by this tree.
# Asking whether we "declare" SteamUser013 is a category error, so they get their
# own bucket instead of padding the missing list.
RUNTIME_PREFIXES = ("Steam", "STEAM")


def is_runtime_provided(name: str) -> bool:
    return name.startswith(RUNTIME_PREFIXES)


@dataclass
class InterfaceVerdict:
    name: str
    family: str
    version: Optional[int]
    game_provided: bool
    exact: bool
    tree_versions: List[int]

    @property
    def status(self) -> str:
        """Where this name stands, seen from this tree.

        ``alias`` and ``gap`` are the interesting split: a module asking for an
        *older* version than we ship only needs the name exported (Valve appends
        methods, so our vtable is a superset), while a module asking for a
        *newer* version needs methods that do not exist here yet.
        """
        if self.version is None:
            return "noise"
        if is_runtime_provided(self.name):
            return "runtime"
        if self.game_provided:
            return "game"
        if self.exact:
            return "exact"
        if not self.tree_versions:
            return "absent"
        highest = max(self.tree_versions)
        if self.version is None:
            return "absent"
        return "alias" if self.version < highest else "gap"


@dataclass
class Coverage:
    kind: str
    asked: List[str]
    present: List[str]

    @property
    def missing(self) -> List[str]:
        return [n for n in self.asked if n not in set(self.present)]

    @property
    def percentage(self) -> float:
        if not self.asked:
            return 0.0
        return 100.0 * len(self.present) / len(self.asked)


@dataclass
class Report:
    modules: Dict[str, dict]
    interfaces: List[InterfaceVerdict]
    coverage: List[Coverage]

    def by_status(self, status: str) -> List[InterfaceVerdict]:
        return [v for v in self.interfaces if v.status == status]


def _coverage(kind: str, asked: Sequence[str], available: Set[str]) -> Coverage:
    present = [n for n in asked if n in available]
    return Coverage(kind=kind, asked=list(asked), present=present)


def analyse(modules: Dict[str, dict], index: TreeIndex) -> Report:
    """``modules`` maps a label to a ``mine`` inventory dict."""
    verdicts: Dict[str, InterfaceVerdict] = {}
    for inventory in modules.values():
        for name in inventory.get("interfaces", []):
            if name in verdicts:
                continue
            family, version = split_interface(name)
            verdicts[name] = InterfaceVerdict(
                name=name,
                family=family,
                version=version,
                game_provided=is_game_provided(name),
                exact=index.has_interface(name),
                tree_versions=index.versions_of(family),
            )

    def union(key: str) -> List[str]:
        seen: Set[str] = set()
        for inventory in modules.values():
            seen.update(inventory.get(key, []))
        return sorted(seen)

    coverage = [
        _coverage("datatables", union("datatables"), index.datatables),
        _coverage("entity classes", union("entities"), index.entities),
        _coverage("convars", union("convars"), index.convars),
    ]

    return Report(
        modules={name: inv.get("counts", {}) for name, inv in modules.items()},
        interfaces=sorted(verdicts.values(), key=lambda v: (v.family, v.version or 0)),
        coverage=coverage,
    )


def _short(names: Sequence[str], limit: int) -> str:
    shown = ", ".join(names[:limit]) if limit else ", ".join(names)
    if limit and len(names) > limit:
        shown += f", … {len(names) - limit} more"
    return shown


def format_report(report: Report, top: int = 12) -> str:
    lines: List[str] = []

    for module, counts in report.modules.items():
        lines.append(
            f"{module}: {counts.get('interfaces', 0)} interfaces, "
            f"{counts.get('datatables', 0)} datatables, {counts.get('entities', 0)} entity names, "
            f"{counts.get('convars', 0)} convars"
        )
    lines.append("")

    exact = report.by_status("exact")
    alias = report.by_status("alias")
    gap = report.by_status("gap")
    absent = report.by_status("absent")
    game = report.by_status("game")
    runtime = report.by_status("runtime")
    asked = [v for v in report.interfaces
             if v.status not in ("game", "runtime", "noise")]
    noise = report.by_status("noise")

    lines.append(
        f"engine-facing interfaces: {len(asked)} asked, {len(exact)} at the exact version, "
        f"{len(alias)} older than what we ship, {len(gap)} newer, {len(absent)} absent"
    )
    if runtime:
        lines.append(
            f"  ({len(runtime)} more come from libsteam_api at runtime, not from this tree)")
    if game:
        lines.append(
            f"  ({len(game)} are provided by the game module itself: "
            f"{_short([v.name for v in game], top)})"
        )

    if gap:
        lines.append("  module wants a NEWER version than we implement - new methods, not an alias:")
        for verdict in gap:
            have = ", ".join(str(v) for v in verdict.tree_versions)
            lines.append(f"    {verdict.name:<34} tree has {verdict.family}@{have}")
    if alias:
        lines.append("  module wants an OLDER version - exporting the name is most of the work:")
        for verdict in alias:
            have = ", ".join(str(v) for v in verdict.tree_versions)
            lines.append(f"    {verdict.name:<34} tree has {verdict.family}@{have}")
    if noise:
        lines.append(f"  {len(noise)} string(s) looked like an interface but are not "
                     f"(not a family plus three digits): {_short([v.name for v in noise], top)}")
    if absent:
        lines.append("  no such family in the tree - genuinely new surface:")
        lines.append(f"    {_short([v.name for v in absent], top)}")
    lines.append("")

    for coverage in report.coverage:
        lines.append(
            f"{coverage.kind}: {len(coverage.present)}/{len(coverage.asked)} declared "
            f"({coverage.percentage:.1f}%)"
        )
        missing = coverage.missing
        if missing:
            lines.append(f"  missing: {_short(missing, top)}")
    return "\n".join(lines)


def to_json(report: Report) -> str:
    return json.dumps(
        {
            "modules": report.modules,
            "interfaces": [
                {
                    "name": v.name,
                    "family": v.family,
                    "version": v.version,
                    "status": v.status,
                    "tree_versions": v.tree_versions,
                }
                for v in report.interfaces
            ],
            "coverage": [
                {
                    "kind": c.kind,
                    "asked": len(c.asked),
                    "present": len(c.present),
                    "percentage": round(c.percentage, 2),
                    "missing": c.missing,
                }
                for c in report.coverage
            ],
        },
        indent=2,
    )
