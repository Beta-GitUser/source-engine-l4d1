# How much of L4D1 does this tree actually declare?

[INTERFACES.md](INTERFACES.md) answers the interface question. This page answers
the other one: of the *names* the retail modules carry — data tables, entity
classnames, console variables — how many does this tree already know?

```sh
python3 -m l4d1ctl contract --dll server.dll --dll client.dll --root .
```

The command indexes every source file in the tree, then checks each name the
modules declare against that index. It reports the interface split too, so one
run is the whole "where do we stand" picture.

## What "declared" means — and does not

A name counted as present was found as a literal in a source file this tree
builds (`*.h`, `*.cpp`, `*.c`, `*.inl`, `*.inc`), skipping `thirdparty/`,
`external/`, `ivsdk`-style vendored trees and the `l4d1ctl` package itself. That
is all. It does **not** mean:

- the datatable has the same *fields* (a `DT_BasePlayer` here is HL2's, with
  HL2's network properties — same name, different layout);
- the entity class behaves the same (HL2's `func_button` is not L4D1's);
- the convar has the same default, flags or effect.

So treat the percentages below as a *ceiling* on readiness and a *floor* on the
work: everything in the missing column is definitely not there, and the present
column still needs a field-by-field check before a map will network correctly.

## Headline

| | server | client | union | declared here |
| --- | ---: | ---: | ---: | ---: |
| data tables (`DT_*`) | 245 | 209 | 258 | **180 (69.8%)** |
| entity classnames | 516 | 142 | 549 | **283 (51.5%)** |
| convars / commands | 1101 | 1058 | 1867 | **467 (25.0%)** |

The union is smaller than the sum because the two modules share the interface
and gameplay names they must agree on.

## Data tables: the 78 that are missing

The present 180 are the Source/HL2 furniture (players, doors, triggers, physics
props, the effect tables) which L4D1 inherited. The missing ones are, almost
without exception, L4D1 itself:

```
DT_AbilityBase            DT_AbilityThrow          DT_AbilityTongue
DT_AbilityVomit           DT_AssaultRifle          DT_AutoShotgun
DT_BaseButton             DT_BaseShotgun           DT_BaseToggle
DT_BaseTrigger            DT_BeamSpotlight         DT_Boomer
DT_Breakable              DT_ClientPath            DT_CountdownTimer
DT_EnvDOFController       DT_EnvWeaponfire         DT_FinaleTrigger
DT_FuncBrush              DT_FuncElevator          DT_FuncMoveLinear
DT_FuncPlayerInfectedClip DT_FuncRagdollFader      DT_FuncSimpleLadder
DT_GasCan                 DT_Hunter                DT_I
DT_Infected               DT_InfectedAnimationLayer DT_Inferno
DT_IntervalTimer          DT_LocalActiveL4DWeaponData DT_LocalActiveShotgunData
DT_Lunge                  DT_Molotov               DT_MolotovProjectile
DT_Music                  DT_OxygenTank            DT_PipeBomb
DT_PipeBombProjectile     DT_Pistol                DT_PostProcessController
DT_PrecipitationBlocker   DT_PropDoorRotatingCheckpoint DT_PropGlowingObject
DT_PropHealthCabinet      DT_PropMinigun           DT_PropaneTank
DT_Smoker                 DT_SniperRifle           DT_SubMachinegun
DT_SurvivorBot            DT_SurvivorPosition      DT_SurvivorRescue
DT_TEBullets              DT_TEFoundryHelpers      DT_TETutorLesson
DT_Tank                   DT_TerrorGameRules       DT_TerrorGameRulesProxy
DT_TerrorGun              DT_TerrorLocalPlayerExclusive DT_TerrorPlayer
DT_TerrorPlayerResource   DT_TerrorViewModel       DT_TerrorWeapon
DT_TransitioningPlayer    DT_TriggerPlayerMovement DT_WeaponAmmoSpawn
DT_WeaponBoomerClaw       DT_WeaponClaw            DT_WeaponFirstAidKit
DT_WeaponHunterClaw       DT_WeaponPainPills       DT_WeaponSmokerClaw
DT_WeaponSpawn            DT_WeaponTankClaw        DT_Witch
```

Read as a plan, that is four clusters:

1. **`DT_Terror*`** — the player, game rules, view model, weapon base, player
   resources. Everything else depends on these.
2. **Special infected + abilities** — `Boomer`, `Hunter`, `Smoker`, `Tank`,
   `Witch`, `DT_Infected`, `DT_Ability*` (tongue, vomit, lunge, throw).
3. **Weapons** — `Pistol`, `SubMachinegun`, `AssaultRifle`, `AutoShotgun`,
   `SniperRifle`, the claw tables, `DT_LocalActive*`.
4. **Map furniture that came with L4D1** — `DT_FuncBrush`, `DT_Breakable`,
   `DT_PropDoorRotatingCheckpoint`, the survivor spawn/rescue chain.

## Entity classnames: missing by family

Of the 549 classnames the modules carry, 266 have no `LINK_ENTITY_TO_CLASS`
here. By prefix:

| prefix | missing | comment |
| --- | ---: | --- |
| `weapon_` | 71 | the L4D1 arsenal; HL2's set does not overlap |
| `player_` / `survivor_` / spawn | 50 | `player_holdout_*`, spawn points, `survivor_bot_*` |
| `func_` | 20 | L4D1-only brushes (`func_player_infected_clip`, `func_elevator`, …) |
| `info_` | 20 | `info_survivor_position`, `info_target_instructor_hint`, … |
| `prop_` | 18 | `prop_health_cabinet`, `prop_minigun`, `prop_car_alarm`, … |
| `ammo_` | 17 | the per-weapon `ammo_*_max` counters |
| `env_` | 15 | `env_weaponfire`, `env_outtro_stats`, … |
| special infected (bare) | 7 | `boomer`, `hunter`, `smoker`, `tank`, `witch`, `infected`, `survivor` |
| rest | 48 | commentary nodes, filters, triggers, ladders, water, breakables |

The pattern is the same as the data tables: what is missing is L4D1's own
content, not the framework.

## Convars: 1400 missing, and what that says

The convar list is the most honest of the three, because L4D1's tuning lives in
it. The 1400 missing names split by subsystem:

| prefix | missing | what it is |
| --- | ---: | --- |
| `z_*` | 541 | infected AI: spawn budgets, mob sizes, per-class throttle, the Director's zombie knobs |
| `cl_*` | 242 | client-side HUD, prediction, view model, tutorial |
| `survivor_*` | 121 | survivor behaviour, revive/ledge rules, friendly fire |
| `director_*` | 89 | the AI Director |
| `sb_*` | 81 | survivor bots |
| `r_*` / `mat_*` / `phys_*` | 96 | rendering, materials, physics — mostly engine, mostly present already |
| `sv_*` / `mp_*` | 92 | server rules, versus/coop modes |
| rest | 138 | `spec_`, `versus_`, `hud_`, `demo_`, `joy_`, … |

Two conclusions worth writing down:

- the **engine-level** cvars (`r_`, `mat_`, `phys_`, `net_`, `host_`) are largely
  already here — that is the 467 in the present column;
- almost everything missing is **gameplay tuning**, which is exactly what a
  working game module brings with it. A convar that nothing reads is not worth
  declaring early: declare the ones the port's code actually queries, and let the
  rest arrive with the systems that own them.

## The binaries behind these numbers

`l4d1ctl mine` now reports the linker version, because it is the one piece of
provenance a repack cannot quietly change:

```
server.dll  i386  32-bit  6.5 MB  Visual Studio 2005
client.dll  i386  32-bit  5.8 MB  Visual Studio 2005
```

Linker 8.0 is Visual Studio 2005 — the toolchain L4D1 shipped with. (The PE
timestamps say 2026, which only means the files were written recently; whoever
packaged them did not recompile them.) A rebuilt-from-source module would show
14.x, and [MINING.md](MINING.md) explains why that distinction matters.

## What to do next

In order of leverage, given the numbers above:

1. `DT_TerrorPlayer` + `DT_TerrorGameRules` — without these the map loads and
   nothing can be a survivor.
2. The four special infected and `DT_Infected` — the infected side of the map.
3. The weapon tables, starting with `DT_TerrorWeapon`, `DT_Pistol`,
   `DT_SubMachinegun`.
4. The map furniture (`func_player_infected_clip`, `DT_Breakable`,
   `prop_health_cabinet`, `prop_car_alarm`) — these are what make
   `l4d_hospital01_apartment` walkable rather than empty.

Each is a data table with fields; the fields are in the modules, and reading them
is the permitted use described in [MINING.md](MINING.md).
