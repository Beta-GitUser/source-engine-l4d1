# Where a menu pixel comes from

The menu is up — the exit dialog answers taps — and nothing is visible. That
splits the question in two, and they have opposite fixes:

* does **vgui** fail to ask for pixels, or fail to have anything to draw them with?
* or does the frame never **reach the screen** at all, vgui's work included?

This page is the map between those questions and the code, plus the two probes
that answer them from a log instead of a guess. It follows one menu frame from
the host loop to `SDL_GL_SwapWindow`.

## The frame, in order

A menu frame is the "no world" case: `host_state.worldmodel == NULL` or the
client is not active.

| # | Where | What happens | Fails silently? |
| --- | --- | --- | --- |
| 1 | `_Host_RunFrame_Render` (`engine/host.cpp:2762`) → `Host_UpdateScreen` → `SCR_UpdateScreen` (`engine/gl_screen.cpp:216`) | begins the material frame, simulates vgui, calls `V_RenderView` | — |
| 2 | `V_RenderView` (`engine/view.cpp:224`) | `bCanRenderWorld = worldmodel && cl.IsActive()`; false in the menu → `V_RenderVGuiOnly_NoSwap` (`engine/view.cpp:133`) | — |
| 3 | `V_RenderVGuiOnly_NoSwap` | `ClearBuffers(true, true)` then `EngineVGui()->Paint(PAINT_UIPANELS \| PAINT_CURSOR)` | — |
| 4 | `CEngineVGui::Paint` (`engine/vgui_baseui_interface.cpp:1686`) | returns early if `!r_drawvgui` or `-noshaderapi`; sizes the root panel from `GetViewport`; `PaintTraverseEx(embedded panel)` | **yes** — two early-outs, no message |
| 5 | `CMatSystemSurface::PaintTraverseEx` (`vguimatsurface/MatSystemSurface.cpp:3350`) | first call in a frame: `StartDrawing()`, clears depth+stencil, sets stencil state | — |
| 6 | `StartDrawing` (`:762`) | `GetViewport()` → `m_pSurfaceExtents`; projection = `Scale(1,-1,1)` · `Ortho(0,0,w,h,-1,1)`; identity model/view; scissor on | **when w/h are 0** the ortho is degenerate and every quad lands off-screen |
| 7 | `Panel::PaintTraverse` (`vgui2/vgui_controls/Panel.cpp:1150`) | clip-rect test, cumulative `DrawSetAlphaMultiplier`, background, children, `SwapBuffers` (a no-op here), restore alpha | **yes** — `repaint = false` on an empty clip rect |
| 8 | `DrawFilledRect` (`MatSystemSurface.cpp:1264`) | `++attempts`, then `m_DrawColor[3] != 0`, then `InternalSetMaterial()` + `DrawQuad()` | **yes** — alpha 0 skips the quad entirely |
| 9 | `InternalSetMaterial` (`:974`) | `GetDynamicMesh(true, NULL, NULL, pMaterial)` with `m_pWhite` | **yes** — no validation |
| 10 | `DrawQuad` (`:1135`) | four vertices into the mesh builder, `m_pMesh->Draw()` | **yes** — `if (!m_pMesh) return;` |
| 11 | `DrawPrintText` (`:2552`) | returns if `!m_hCurrentFont`; otherwise glyphs from `CFontTextureCache` | **yes** — that return is the whole "text vanished" case |
| 12 | `m_pWhite` = `"VGUI_White"` (`:401-441`) | runtime VMT: `UnlitGeneric` + `$vertexcolor` `$vertexalpha` `$ignorez` `$nocull` | **yes** — if the shader is missing the material comes back as the *error* material |
| 13 | material system → `shaderapidx9` → ToGLES (`togles/linuxwin/dxabstract.cpp`, `dx9asmtogl2.cpp`: DX9 → GLSL ES) → GLES3 | the DX9 calls vgui emits are translated to GLES | partly — translation failures surface as GL errors in the ToGL log, not via vgui |
| 14 | `CMaterialSystem::SwapBuffers` → `SDL_GL_SwapWindow` (`appframework/sdlmgr.cpp:923`) | the frame reaches the window | — |

Three things follow from reading it end to end:

1. **The vgui code itself is platform-neutral.** `vguimatsurface/` has no
   `ANDROID` blocks; the `LINUX` guards it does have (font file loading at
   `:302`, `:563`, `:2072-2245`) are compiled on Android too, because the waf
   config defines `LINUX=1` for `DEST_OS == 'android'` (`wscript:230`). So the UI
   drawing code is the same code that works on the desktop build, and a bug that
   only appears on the phone is more likely *below* it than inside it.
2. **Every stage from 4 to 12 fails without a word.** There is not a single
   assert, warning or error on the "nothing was drawn" path. That is why this is
   hard to see from a log: a frame that draws nothing looks exactly like a frame
   that had nothing to draw.
3. **Only two stages are UI-specific** — the viewport/ortho at 6 and the alpha
   multiplier at 8. Everything else (material, mesh, shader translation, swap)
   is shared with the world renderer. So the question "UI or general rendering?"
   is answerable, and answering it narrows the search a lot.

## The two probes

### 1. `-clear_probe` — does any frame reach the screen?

Add `-clear_probe` to the launcher's `extra_args` (or `port.cfg`). In the
UI-only frame the engine now clears to **magenta** before vgui draws over it
(`engine/view.cpp`, `V_RenderVGuiOnly_NoSwap`), and says so once on the log.

| What the screen shows | What it means |
| --- | --- |
| magenta | clear, present and swap all work. A blank menu is vgui's draw path: go to probe 2 |
| still black | the frame is not reaching the window. The problem is *below* vgui — material system, ToGLES translation or the swap — and no panel, font or layout work can fix it |

Magenta *with* the menu drawn on top is the best possible result: it means the
pipeline is fine and the remaining bug is in what vgui chooses to paint.

### 2. the vgui audit — what did the surface have to work with?

`CMatSystemSurface::DrawAuditOnce` prints by itself 200 painted frames in; no tap
needed. It reports the four states that silently swallow every draw, then names
the stage that failed:

```
vgui: audit after 200 frame(s): viewport 0,0 1080x2400, surface 1080x2400, alpha x1.00
vgui:   white material VGUI_White shader 'UnlitGeneric' error=no, mesh=yes, in-drawing=yes
vgui:   4210 fill attempts / 4210 emitted, 12 textured, 380 text call(s) in 3120 char(s), 12 font bind(s), 0 text call(s) dropped (no font)
vgui:   -> vgui is emitting geometry and text; if the screen is still blank, the pipeline below vgui is what fails (see -clear_probe)
```

The verdict line is chosen in this order, because the causes nest:

| Verdict line | Cause | Fix lives in |
| --- | --- | --- |
| `the viewport is empty` | vgui is drawing into a 0-sized screen | window/video mode setup, `GetViewport` |
| `VGUI_White is the error material` | `UnlitGeneric` (or its `$vertexcolor` permutation) did not compile | shader/content for `shaders/`, ToGLES translation |
| `no dynamic mesh` | `GetDynamicMesh` returned null | material system / render context |
| `panels are not asking the surface to draw anything` | paint runs, nothing paints | panel tree, visibility, GameUI |
| `every filled rect is fully transparent` | `m_flAlphaMultiplier` is 0 | panel alpha, fade-out left behind |
| `text is being dropped because no font is bound` | labels paint into a null font | fonts (see [FONTS.md](FONTS.md)) |
| `vgui is emitting geometry and text` | the UI half is healthy | below vgui: probe 1 |

The tap-driven report in [MENU.md](MENU.md) still exists and prints on the first
few taps; the audit is the same counters plus the state of the things they are
drawn with, on a timer instead of a finger.

## What to expect from the numbers

Fill attempts *without* emitted rects is the alpha case; attempts in the
thousands with a blank screen points below vgui; zero attempts means the panels
are not painting at all (which, with a tap-responsive exit dialog, would be odd —
that dialog is painted by the same traversal).

`textured` staying at 0 while fills are non-zero is normal for a GameUI menu: the
background movie is a `.bik` this port does not decode (see [VIDEO.md](VIDEO.md)),
and the buttons are drawn with fills and text.

## When the shaders themselves are from another era

The audit can come back healthy — thousands of fills emitted, text emitted, a
valid `VGUI_White`, a real viewport — and the screen still be blank, because the
failure is one step further down:

```
Shader 'shaders/vsh/unlitgeneric_vs20.vcs' - Couldn't load combo 0 of shader (dyn=4)
```

`UnlitGeneric` is the shader every filled rect and every glyph quad uses. A
`.vcs` carries the static combos that were compiled into it, keyed by ids derived
from that shader's combo definitions (`CShaderManager`, `FindCombo` →
`FindShaderStaticCombo` in `materialsystem/shaderapidx9/vertexshaderdx8.cpp`).
L4D1's shaders were compiled in 2008 against the L4D1 branch's `stdshader_dx9`;
this tree links a 2013+ `stdshader_dx9` with different combo definitions. The id
this build asks for therefore does not exist in the file, `FindCombo` returns -1,
the shader is marked `SHADER_FAILED_LOAD`, and the draw is dropped. Note that it
is not one bad combo: *every* combo of that shader fails the same way, which is
why the log shows several indices and why the failure is total rather than
localised.

The engine now falls back to the nearest static combo id the file does contain
and says so once:

```
shader: combo fallback is on. The mounted .vcs files do not contain the static
combos this build asks for (first: 'shaders/vsh/unlitgeneric_vs20.vcs' wanted
123456789, using 987654321). Shaders will draw with a neighbouring variant,
which may look wrong. -strict_shader_combos disables this.
```

That is a diagnostic wedge, not a fix: a neighbouring variant means the wrong
`$vertexcolor`/`$translucent`/`$model` flags, so expect wrong-looking (but
present) UI. `-strict_shader_combos` restores the old behaviour for A/B runs.
The actual fix is to mount a `shaders/` set produced by this engine's own
`stdshader_dx9`, which is a content problem — see [CONTENT.md](CONTENT.md).

## Status: reverted (2026-11-10)

The probes described above are **not in the tree right now**. All six render-path
files were put back to the fork base (`engine/view.cpp`,
`materialsystem/shaderapidx9/vertexshaderdx8.cpp`, `vguimatsurface/*`,
`vgui2/vgui_surfacelib/linuxfont.cpp`) so that a build can be compared against a
known-clean draw path. Everything else - asset mounting, the launcher config,
this documentation - is untouched, because without it the game does not boot far
enough to have a menu to draw.

`git revert <the revert commit>` brings the probes and the font-loader fix back
in one step; the two test files (`test_draw_probe.py`,
`test_shader_combo_fallback.py`) came out with them and return with it.

What that comparison has to settle: if the menu draws on this build, one of those
six files was the problem and the diff is small enough to bisect by hand. If it
does not, then the renderer was never what we touched - the draw path's code is
identical to the fork's - and the remaining difference is L4D1's 2008 `resource/`
being driven by this tree's 2018 GameUI.
