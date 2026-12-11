"""Tests for l4d1ctl.contract.

The point of this module is to be trustworthy about a "how far are we" number,
so the tests pin down the distinctions that decide work: a name present exactly,
a name present at another version (and which direction that goes), a name from
libsteam_api, a name the game module owns, and a name that is nowhere.

The tree index is exercised on a throwaway directory, so the tests never depend
on this repo's contents.
"""

import json
import tempfile
import unittest
from pathlib import Path

from l4d1ctl import contract

ROOT = Path(__file__).resolve().parents[2]

SOURCE = """
#pragma once
#define FILESYSTEM_INTERFACE_VERSION "VFileSystem022"
#define VENGINE_CLIENT_INTERFACE_VERSION "VEngineClient014"
#define CLIENT_DLL_INTERFACE_VERSION "VClient017"
LINK_ENTITY_TO_CLASS( prop_physics, CPhysicsProp );
LINK_ENTITY_TO_CLASS(info_player_start, CPointEntity);
ConVar sv_cheats("sv_cheats", "0");
ConCommand explode();
void Dump() { Msg("DT_BasePlayer"); }
"""

SKIPPED = """
#define FILESYSTEM_INTERFACE_VERSION "VFileSystem099"
LINK_ENTITY_TO_CLASS(infected, CInfected);
ConVar z_skip_me("z_skip_me", "0");
void Dump() { Msg("DT_TerrorPlayer"); }
"""


def _tree(tmp: str) -> Path:
    root = Path(tmp)
    (root / "public").mkdir()
    (root / "public" / "ifs.h").write_text(SOURCE)
    (root / "public" / "notes.txt").write_text("VEngineServer099")  # not a source file
    (root / "thirdparty").mkdir()
    (root / "thirdparty" / "vendored.h").write_text(SKIPPED)
    return root


def _inventory(**buckets):
    payload = {"interfaces": [], "datatables": [], "entities": [], "convars": [], "counts": {}}
    payload.update(buckets)
    return payload


class TreeIndexTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.index = contract.index_tree(_tree(self._tmp.name))

    def test_reads_source_files_only(self):
        self.assertEqual(self.index.files, 1)

    def test_collects_interface_families(self):
        self.assertIn("VFileSystem022", self.index.interfaces)
        self.assertEqual(self.index.versions_of("VFileSystem"), [22])
        self.assertEqual(self.index.versions_of("VClient"), [17])

    def test_ignores_vendored_trees(self):
        self.assertNotIn("VFileSystem099", self.index.interfaces)
        self.assertNotIn("z_skip_me", self.index.convars)
        self.assertNotIn("DT_TerrorPlayer", self.index.datatables)

    def test_collects_datatables_entities_convars(self):
        self.assertIn("DT_BasePlayer", self.index.datatables)
        self.assertIn("prop_physics", self.index.entities)
        self.assertIn("info_player_start", self.index.entities)
        self.assertIn("sv_cheats", self.index.convars)
        self.assertIn("explode", self.index.convars)

    def test_split_interface(self):
        self.assertEqual(contract.split_interface("VEngineServer022"), ("VEngineServer", 22))
        self.assertEqual(contract.split_interface("STEAMAPPS_INTERFACE_VERSION003"),
                         ("STEAMAPPS_INTERFACE_VERSION", 3))
        self.assertEqual(contract.split_interface("IMATCHEXT_L4D_INTERFACE_001"),
                         ("IMATCHEXT_L4D_INTERFACE", 1))
        self.assertEqual(contract.split_interface("G15_INTERFACE_VERSION001"),
                         ("G15_INTERFACE_VERSION", 1))
        self.assertEqual(contract.split_interface("NoDigits"), ("NoDigits", None))

    def test_near_misses_are_not_interfaces(self):
        # Real strings from the retail modules that are not interface names.
        for name in ("ACT_PRIMARYATTACK_XM1014", "Y0c021", "J051"):
            self.assertEqual(contract.split_interface(name), (name, None), name)


class VerdictTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.index = contract.index_tree(_tree(self._tmp.name))

    def _verdict(self, name):
        report = contract.analyse({"m": _inventory(interfaces=[name])}, self.index)
        return report.interfaces[0]

    def test_exact(self):
        self.assertEqual(self._verdict("VFileSystem022").status, "exact")

    def test_older_version_is_an_alias(self):
        # The module asks for 018, we ship 022: our vtable is the superset.
        verdict = self._verdict("VFileSystem018")
        self.assertEqual(verdict.status, "alias")
        self.assertEqual(verdict.tree_versions, [22])

    def test_newer_version_is_a_gap(self):
        verdict = self._verdict("VEngineClient015")
        self.assertEqual(verdict.status, "gap")

    def test_absent(self):
        self.assertEqual(self._verdict("VPhysics031").status, "absent")

    def test_noise_is_its_own_bucket(self):
        self.assertEqual(self._verdict("J051").status, "noise")

    def test_steam_is_runtime(self):
        self.assertEqual(self._verdict("SteamUser013").status, "runtime")
        self.assertEqual(self._verdict("STEAMUSERSTATS_INTERFACE_VERSION007").status, "runtime")

    def test_game_provided(self):
        self.assertEqual(self._verdict("ServerGameDLL005").status, "game")
        self.assertEqual(self._verdict("VClient016").status, "game")

    def test_engine_facing_count_excludes_game_and_runtime(self):
        report = contract.analyse(
            {"m": _inventory(interfaces=["SteamUser013", "ServerGameDLL005", "VFileSystem022"])},
            self.index,
        )
        text = contract.format_report(report)
        self.assertIn("engine-facing interfaces: 1 asked", text)
        self.assertIn("1 more come from libsteam_api", text)
        self.assertIn("1 are provided by the game module", text)


class CoverageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.index = contract.index_tree(_tree(self._tmp.name))

    def test_missing_is_complement(self):
        report = contract.analyse(
            {"m": _inventory(datatables=["DT_BasePlayer", "DT_TerrorPlayer"], entities=["prop_physics"])},
            self.index,
        )
        datatables = report.coverage[0]
        self.assertEqual(datatables.kind, "datatables")
        self.assertEqual(datatables.present, ["DT_BasePlayer"])
        self.assertEqual(datatables.missing, ["DT_TerrorPlayer"])
        self.assertEqual(round(datatables.percentage, 1), 50.0)

    def test_union_across_modules(self):
        report = contract.analyse(
            {
                "server": _inventory(convars=["sv_cheats"]),
                "client": _inventory(convars=["explode", "cl_showfps"]),
            },
            self.index,
        )
        coverage = report.coverage[2]
        self.assertEqual(coverage.asked, ["cl_showfps", "explode", "sv_cheats"])
        self.assertEqual(coverage.missing, ["cl_showfps"])

    def test_report_names_the_gap(self):
        report = contract.analyse(
            {"m": _inventory(datatables=["DT_TerrorPlayer"], entities=[], convars=[])}, self.index
        )
        text = contract.format_report(report, top=5)
        self.assertIn("datatables: 0/1 declared (0.0%)", text)
        self.assertIn("DT_TerrorPlayer", text)

    def test_json_round_trip(self):
        report = contract.analyse({"m": _inventory(interfaces=["VFileSystem018"])}, self.index)
        payload = json.loads(contract.to_json(report))
        self.assertEqual(payload["interfaces"][0]["status"], "alias")
        self.assertEqual(payload["interfaces"][0]["tree_versions"], [22])
        self.assertEqual(payload["coverage"][0]["asked"], 0)


class CommandLineTests(unittest.TestCase):
    def test_missing_file_is_reported(self):
        import subprocess
        import sys

        result = subprocess.run(
            [sys.executable, "-m", "l4d1ctl", "contract", "--dll", "nope.dll", "--root", "."],
            cwd=str(ROOT), capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("no such file", result.stderr)


class RealTreeTests(unittest.TestCase):
    """The handful of facts this repo is *supposed* to contain."""

    @classmethod
    def setUpClass(cls):
        cls.index = contract.index_tree(ROOT / "public")
        cls.engine = contract.index_tree(ROOT / "engine")

    def test_filesystem_is_022(self):
        self.assertEqual(self.index.versions_of("VFileSystem"), [22])

    def test_engine_server_versions(self):
        # eiface.h declares all three; the engine exposes them through macros, so
        # the literal lives in public/, not next to the EXPOSE_SINGLE_INTERFACE.
        self.assertTrue({21, 22, 23} <= set(self.index.versions_of("VEngineServer")))
        self.assertEqual(self.engine.versions_of("VEngineServer"), [])


if __name__ == "__main__":
    unittest.main()
