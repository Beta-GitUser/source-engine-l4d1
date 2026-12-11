"""The static-combo fallback must stay behind its escape hatch.

`.vcs` files carry the static combos compiled into them, keyed by ids derived
from the shader's combo definitions. L4D1's 2008 files and this tree's 2013+
stdshader disagree, so the id the C++ shader asks for can simply be absent - and
then *every* combo of that shader fails, which is how a completely blank screen
happens with valid materials and a valid mesh.

The fallback binds a neighbouring variant instead of failing. These tests keep
it: present, opt-out-able, clamped to a safe index, and reported once.
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "materialsystem" / "shaderapidx9" / "vertexshaderdx8.cpp"


class FallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SOURCE.read_text(encoding="utf-8", errors="replace")
        cls.body = cls.text[cls.text.index("const uint32 nRequestedID"):]
        cls.body = cls.body[:cls.body.index("nEndingOffset =")]

    def test_fallback_is_opt_out(self):
        self.assertIn('-strict_shader_combos', self.text)
        self.assertIn("ShaderComboFallbackEnabled()", self.body)

    def test_command_line_is_read_lazily(self):
        # A namespace-scope static that calls CommandLine() runs before the
        # command line exists; the flag is therefore read on first use.
        self.assertNotIn('static bool s_bShaderComboFallback = !CommandLine()', self.text)
        self.assertIn("static int s_nEnabled = -1;", self.text)

    def test_index_is_clamped_for_the_end_of_range_read(self):
        self.assertIn("m_StaticComboRecords.Count() - 2", self.body)
        self.assertIn("m_StaticComboRecords[nStaticComboIdx+1].m_nFileOffset", self.text)

    def test_reports_once(self):
        self.assertIn("s_bShaderComboFallbackReported", self.body)
        self.assertIn("combo fallback is on", self.body)

    def test_strict_failure_still_exists(self):
        self.assertIn("SHADER_FAILED_LOAD", self.body)
        self.assertIn("Couldn't load combo", self.text)


if __name__ == "__main__":
    unittest.main()
