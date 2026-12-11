"""The UI draw probe must stay wired.

"Nothing is drawn" has several causes with opposite fixes, and the code is
silent at most of them: a null mesh drops every quad without a word, a missing
white material draws through the error shader, and an empty viewport collapses
the ortho matrix. These tests keep the instrument that tells them apart from
being edited away, and keep its ordering right - the attempt counter has to be
incremented *before* the alpha test, or "panels asked for nothing" and "every
rect was transparent" look identical again.

They are structural on purpose: there is no way to run a GL context here, and a
grep that fails loudly beats a comment nobody reads.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATSURFACE = ROOT / "vguimatsurface" / "MatSystemSurface.cpp"
MATSURFACE_H = ROOT / "vguimatsurface" / "MatSystemSurface.h"
VIEW = ROOT / "engine" / "view.cpp"


class AuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = MATSURFACE.read_text(encoding="utf-8", errors="replace")

    def test_audit_runs_without_a_tap(self):
        self.assertIn("void CMatSystemSurface::DrawAuditOnce( void )", self.text)
        paint = self.text.index("void CMatSystemSurface::PaintTraverseEx")
        self.assertIn("DrawAuditOnce();", self.text[paint:paint + 2000])
        self.assertIn("void DrawAuditOnce( void );", MATSURFACE_H.read_text(encoding="utf-8"))

    def test_audit_reports_the_three_silent_killers(self):
        body = self.text[self.text.index("void CMatSystemSurface::DrawAuditOnce( void )"):]
        body = body[:body.index("CMatSystemSurface g_MatSystemSurface;")]
        self.assertIn("GetViewport", body)
        self.assertIn("IsErrorMaterial", body)
        self.assertIn("m_pMesh", body)
        self.assertIn("m_flAlphaMultiplier", body)

    def test_audit_names_the_failing_stage(self):
        body = self.text[self.text.index("void CMatSystemSurface::DrawAuditOnce( void )"):]
        body = body[:body.index("CMatSystemSurface g_MatSystemSurface;")]
        for line in ("the viewport is empty", "VGUI_White is the error material",
                     "no dynamic mesh", "not asking the surface to draw anything",
                     "fully transparent"):
            self.assertIn(line, body, line)


class CounterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = MATSURFACE.read_text(encoding="utf-8", errors="replace")

    def test_attempts_are_counted_before_the_alpha_test(self):
        body = self.text[self.text.index("void CMatSystemSurface::DrawFilledRect("):]
        attempts = body.index("++s_nVGuiFillAttempts;")
        alpha = body.index("if( m_DrawColor[3]!=0 )")
        survivors = body.index("++s_nVGuiFilledRects;")
        self.assertLess(attempts, alpha)
        self.assertLess(alpha, survivors)

    def test_fontless_text_is_counted(self):
        body = self.text[self.text.index("void CMatSystemSurface::DrawPrintText("):]
        no_font = body.index("if (!m_hCurrentFont)")
        self.assertIn("++s_nVGuiTextNoFont;", body[no_font:no_font + 120])

    def test_counters_are_declared_once(self):
        for name in ("s_nVGuiFillAttempts", "s_nVGuiTextNoFont", "s_bVGuiAudited"):
            self.assertEqual(len(re.findall(r"^static[^;]*\b%s\b" % name, self.text, re.M)), 1, name)


class ClearProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = VIEW.read_text(encoding="utf-8", errors="replace")

    def test_probe_is_opt_in(self):
        self.assertIn('CommandLine()->FindParm( "-clear_probe" )', self.text)
        # Only ever clears colour when asked: a build without the flag behaves
        # exactly as before.
        body = self.text[self.text.index("s_nClearProbe = CommandLine()"):]
        self.assertIn("if ( s_nClearProbe )", body)

    def test_probe_sets_colour_before_clearing(self):
        body = self.text[self.text.index("void V_RenderVGuiOnly_NoSwap"):]
        colour = body.index("ClearColor4ub( 255, 0, 255, 255 )")
        clear = body.index("ClearBuffers( true, true )")
        self.assertLess(colour, clear)

    def test_probe_is_in_the_ui_only_path(self):
        # The magenta frame has to be the menu frame, not the world frame.
        body = self.text[self.text.index("void V_RenderVGuiOnly_NoSwap"):]
        body = body[:body.index("void V_RenderVGuiOnly( void )")]
        self.assertIn("EngineVGui()->Paint", body)


if __name__ == "__main__":
    unittest.main()
