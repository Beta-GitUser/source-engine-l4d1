# Note to the launcher side - 2026-11-10

Short version: nothing to fix on the launcher right now. One thing to send back,
and one question to answer.

## What the engine is testing

The UI on this port is built and fed to the graphics system (thousands of boxes,
~1,800 text calls per frame, nothing dropped for a missing font), but no pixel of it
ever reaches the screen. The single exception is the startup "Loading" image, which
draws its own screen size and normalises its own coordinates, so it does not depend
on any inherited state.

That points at one thing: the UI is painted against a screen size that does not
match the buffer it is actually drawn into. Leftover size, zero, or a size from a
resolution other than the one being rendered.

Engine build `f84e8ad` (Android run 48761091443) forces the UI viewport to the real
backbuffer size before painting, and prints one line saying what it found first.

## What we need back

The log line, verbatim, from the current build:

    vgui viewport: was X,Y WxH, backbuffer is AxB (forcing)
    vgui viewport: was X,Y WxH, backbuffer is AxB (already right)

Either spelling is a result. "forcing" with different numbers means the screen size
was wrong and the UI should now be visible. "already right" means we cross that off
and look downstream.

Also useful while you are in there: `startup video:` lines, and whether the frame
rate is sane (the engine still runs a normal frame loop; a static screen is not a
hung process).

## The question

Does anything on the launcher side, including the Java/activity side, set a width,
a height, or a resolution scale - or resize the surface after the window exists?

If yes: what exactly does it pass, and does the number differ from the physical
screen size? That is the one launcher-side thing that can produce this exact
symptom, and if it exists we should look there before anywhere else.

If no: say so plainly and we stop considering it.

## Please do not change, for this build

- No new command line arguments.
- Keep the duplicated `-game left4dead` in argv. Known, harmless.
- Keep `-novid` / `-dev` as they are. Changing them mid-test muddies what we learn.
- Keep the current resolution and the current surface handling, even if you think
  it is wrong. One variable at a time.
- Storage and paths stay as they are: `targetSdk 24` plus
  `requestLegacyExternalStorage`, the write path depends on it.

## Known, already ruled out - do not chase

- Menu buttons `GameMenuButton` / `GameMenuButton2` are 8x98 instead of 232x45.
  Real, secondary, does not cause the black screen.
- `scenes.image` v3 read by a v2-era reader; `particles/*.pcf` parse errors. Known.
- The app has never crashed. There is no tombstone to find, and looking for one
  wastes a cycle.

## If you cut an APK

Put the engine commit in the filename or the version string (`f84e8ad`), so nobody
tests the wrong binary. The earlier "no changes" build was cancelled by the newer
one, so there is exactly one APK in play right now.
