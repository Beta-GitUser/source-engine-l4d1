"""The client module interface scan must ask for more than one version.

A client module built against older headers still speaks the *prefix* of the
vtable: every method it does not know about simply is not there yet. The engine
used to ask for exactly ``VClient017`` and abort otherwise, which is why a
2008-era module could not be loaded at all even though the first N entries of
its vtable are ours. The server side has always walked down from the newest
``ServerGameDLL`` for the same reason.

These tests check the three things that can rot silently:

  public/cdll_int.h            the string and the integer agree
  engine/cdll_engine_int.cpp   the loop uses the integer, not a literal
  both                         the floor stays at 13 (the last pre-v14 layout)
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CDLL_INT_H = ROOT / "public" / "cdll_int.h"
CDLL_ENGINE = ROOT / "engine" / "cdll_engine_int.cpp"

VERSION_RE = re.compile(r'#define\s+CLIENT_DLL_INTERFACE_VERSION\s+"VClient(\d{3})"')
NUMBER_RE = re.compile(r"#define\s+CLIENT_DLL_INTERFACE_VERSION_NUMBER\s+(\d+)")
OLDEST_RE = re.compile(r"#define\s+CLIENT_DLL_INTERFACE_VERSION_OLDEST\s+(\d+)")


class HeaderTests(unittest.TestCase):
    def setUp(self):
        self.text = CDLL_INT_H.read_text(encoding="utf-8")

    def test_string_and_number_agree(self):
        version = VERSION_RE.search(self.text)
        number = NUMBER_RE.search(self.text)
        self.assertIsNotNone(version, "CLIENT_DLL_INTERFACE_VERSION lost its VClientNNN form")
        self.assertIsNotNone(number, "CLIENT_DLL_INTERFACE_VERSION_NUMBER is gone")
        self.assertEqual(int(version.group(1)), int(number.group(1)))

    def test_floor_is_the_last_pre_v14_layout(self):
        oldest = OLDEST_RE.search(self.text)
        self.assertIsNotNone(oldest, "CLIENT_DLL_INTERFACE_VERSION_OLDEST is gone")
        self.assertEqual(int(oldest.group(1)), 13)
        newest = NUMBER_RE.search(self.text)
        self.assertGreaterEqual(int(newest.group(1)), int(oldest.group(1)))


class EngineScanTests(unittest.TestCase):
    def setUp(self):
        self.text = CDLL_ENGINE.read_text(encoding="utf-8", errors="replace")

    def test_scan_walks_down_from_the_newest_version(self):
        self.assertIn('V_sprintf_safe( szInterface, "VClient%03d", iInterface )', self.text)
        self.assertIn("iInterface >= CLIENT_DLL_INTERFACE_VERSION_OLDEST", self.text)
        self.assertIn("iInterface = CLIENT_DLL_INTERFACE_VERSION_NUMBER", self.text)

    def test_the_exact_version_is_still_tried_first(self):
        loop = self.text.index('"VClient%03d"')
        single = self.text.index("g_ClientFactory( CLIENT_DLL_INTERFACE_VERSION, NULL )", 0) \
            if "g_ClientFactory( CLIENT_DLL_INTERFACE_VERSION, NULL )" in self.text else -1
        self.assertEqual(single, -1, "a second, single-version lookup came back")
        self.assertLess(
            self.text.index("for ( int iInterface = CLIENT_DLL_INTERFACE_VERSION_NUMBER"),
            loop,
        )

    def test_falls_back_only_after_the_newest_fails(self):
        # g_ClientDLL must be cleared before the loop, otherwise the loop's
        # "&& !g_ClientDLL" guard would skip it when a stale pointer is present.
        loop = self.text.index("for ( int iInterface = CLIENT_DLL_INTERFACE_VERSION_NUMBER")
        window = self.text[max(0, loop - 400):loop]
        self.assertIn("g_ClientDLL = NULL;", window)

    def test_string_table_flag_follows_the_version_found(self):
        self.assertIn("g_bClientGameDLLGreaterThanV13 = ( iInterface > CLIENT_DLL_INTERFACE_VERSION_OLDEST )",
                      self.text)

    def test_still_aborts_when_nothing_answers(self):
        self.assertIn('Sys_Error( "Could not get client.dll interface from library client" )',
                      self.text)


class ServerSideTests(unittest.TestCase):
    """The server path is the precedent; keep it from being simplified away."""

    def test_server_still_scans_downwards(self):
        text = (ROOT / "engine" / "sys_dll.cpp").read_text(encoding="utf-8", errors="replace")
        self.assertIn('V_sprintf_safe( archVersion, "ServerGameDLL%03d"', text)
        self.assertIn("--g_iServerGameDLLVersion", text)


if __name__ == "__main__":
    unittest.main()
