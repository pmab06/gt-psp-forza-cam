# GT PSP (UCUS-98632 v2.00) camera hack notes

Main module `PDIAPP` loads at `0x08804000` (decrypted ELF: `D:\Documentos\PPSSPP\PSP\SYSTEM\DUMP\UCUS98632_EBOOT.BIN`, segment 0 file offset 0xC0 -> vaddr 0).
Code addresses below are fixed. Heap addresses (marked *heap*) were valid for one race and will move.

## Camera pipeline (per frame)

1. Camera manager object (*heap* `0x09d2f300` in the test race; call it `mgr`).
   - `mgr+0x1FC` active camera mode (3 = chase in race), `mgr+0x284` handler index
   - `mgr+0x200..0x21C` current mount record (copied from car, see 2)
   - `mgr+0x1F8` FOV-Y in degrees (33.0 for chase). Free-running state: writing it AND `mgr+0x80` sticks.
   - `mgr+0x244` pointer to player car object; `mgr+0x250..` 13 per-mode handler objects
2. `0x08921dac(mgr, mode)` -> `0x08921af0` builds the mount record via car vtable `+0xC8` = `0x088a4710`.
   - `0x088a4710(out, car, mode)`: model data = `0x088aa6d8(car+0x270)`; table = `*(model+0x44)`, entry = table + mode*0x20
   - Entry layout (floats): `[0..8]` mount offset, stored negated (x, -height, -distance)
     `[0xC..0x14]` angles in degrees (pitch, yaw, roll) -> converted to rad and negated
     `[0x18]` lens factor (~1/tan(halfFOV); bigger = narrower) ; `[0x1C]` flags
   - Special case in `0x08921af0`: mode 6 (bonnet) adds +3.4 dist, +0.8 height, pitch -0.1.
3. `0x0892213c..` copies `mgr+0x10..0x1E0` to the stack, runs all 13 handlers (vtable +8), then `0x08b4a798` writes the result back.

## Per-car camera table (14 entries x 0x20)

Chase entry (index 0 of the printed table) is identical for all 4 cars seen:
`pos=(0, -1.7, -6.0)  angles=(8, 0, 0)  lens=2.699  flags=2`

## Live tests (via tools/poke.py)

| Change | Result |
|---|---|
| `mgr+0x1F8` and `mgr+0x80` = 50 | Wider FOV, sticks |
| chase entry -> height 1.25, dist 4.6, pitch 5 | Lower/closer chase, works; user: car blocks road ahead |
| chase entry -> height 1.55, dist 4.6, pitch 5 | Current pick (pending user test) |

## Chosen chase values (target for the permanent patch)

FOV 50-70 with speed, height 1.55, distance 4.0 (was 4.6, brought closer for the PSP screen), pitch 5° (written by the cave into the mount record; lens and flags unchanged).

## Permanent patch (`tools/patch.py`, `UCUS98632.ini`)

- Chase camera = camera-table entry 1 (`CameraType CHASE = 1`); in loader `0x088a4710`, `s0 = mode*0x20`.
- Hook `0x088a47e4` (`move v0,s1`) -> `j 0x08800400`. The cave overrides the record for chase only (+4 height, +8 distance, +0xC pitch rad), then `j 0x088a47ec`.
- Caves live in empty RAM `0x08800000-0x08804000` below the module (cave 1 `0x400`, cave 2 `0x440`, cave 3 `0x500`, data `0x700`, cave 4 `0x740`).
- Starting FOV: both camera-manager constructors do `lui at,0x4204` (33.0) -> `mgr+0x1F8` at `0x08924e74` and `0x089254e0`; patched to `0x4248` (50.0). Only takes effect when a race starts.
- Speed-based FOV (cave 2 at `0x08800440`): hook `0x0892203c` `jal 0x088d7f54` -> `jal cave2`. Target = 50 + 0.25*|v| (clamped 70; was 0.15625/66, user found it too subtle) in chase, 50 otherwise; eases 1/16 per frame from `mgr+0x1F8` and writes `mgr+0x1F8` and `mgr+0x80`. Writing only `+0x80` does nothing (reloaded from `+0x1F8` every frame).
  - `mgr+0x70` = car velocity vector; |v| ~ km/h / 2.2 (20.9 at 46 km/h on the speedometer).
  - Chase detected by `mgr+0x208 == 4.6f` (our injected distance).
  - Verified live: FOV followed target 50.0 -> 51.4 at ~20 km/h. High-speed range not yet seen.
- Corner swing (Forza-style lag; user-approved):
  - The chase cam IGNORES the mount record's side offset (+0x0) and yaw (+0x10): ±1.5 m / ±15° changed nothing on screen.
  - Car-camera handler 3 (`0x0892085c`) builds its block as identity * `+0xC0` (car frame) * `+0x100` (identity, unused in chase) * `+0x140` (mount offset) via `0x08b4e9d4`. A yaw rotation in `+0x100` orbits the camera around the car.
  - Cave 3 at `0x08800500`, hooked at `0x08921e10` (end of `0x08921dac`, s0 = mgr, once per frame): target angle = 0.625 * cross(v_prev, v)/|v| * min(1, |v|/51.2), clamped ±0.125 rad (~7°), eased 1/64 per frame (toned down from 0.875 / 11° / 1/32 after it felt harsh in a fast car). Stored to DATA+0xC in chase only (else 0).
  - Cave 4 at `0x08800740`, hooked at `0x08920884` (`jal 0x08b4e9d4` with `a1 = block+0x100`): writes yaw rotation (small-angle: s = a, c = 1 - a²/2), then `j 0x08b4e9d4`.
  - DATA `0x08800700`: prev vx, prev vz, eased angle, chase angle. Not in the cheat (runtime state).
  - Hardened for real hardware (memory may not start zeroed): the target, the stored angle (cave 3) and the angle read by cave 4 are zeroed unless |x| <= SWING_MAX (NaN fails the compare too). Tested 2026-11-04 after a reset, with only the cheat loaded: NaN and 1e30 written to DATA were cleared within 0.4 s and the camera stayed normal.
  - Positive gain = camera moves to the inside of the turn (you see the car's inside flank). Measured with forced angles; user confirmed in a paused corner.
- Gotchas found the hard way:
  - Reading code with `memory.read` can return PPSSPP JIT markers (`0x68xxxxxx`) instead of the instruction. Never "restore" from a read; use known encodings (`memory.disasm` shows the real one).
  - Polling memory from the debugger while the user drives (10 Hz) makes the game lag badly.
  - The installed cheat rewrites its words every ~77 ms; a live layout change that moves its words would fight it. Keep existing cheat words unchanged and add new caves.
- Verified 2026-11-04 on Amalfi (live) and after a game reset with only the cheat file (new race): record 1.55/4.6/-0.0873, FOV 50, car table still stock.
- Cheat file installed at `D:\Documentos\PPSSPP\PSP\Cheats\UCUS98632.ini`; PPSSPP needs "Enable cheats" turned on.

## Tools (`tools/`)

- `patch.py live|unpatch|cwcheat` apply/remove the patch live or print the CWCheat block. Don't use `live` for code the loaded cheat also writes: change the cheat file and reset instead.
- `check_cheat.py FILE` read-only check that every cheat line matches live memory (PPSSPP doesn't reload a changed cheat file mid-game)

## Real hardware (untested)

CFW (e.g. ARK-4) + CWCheat plugin; append `UCUS98632.ini` to `ms0:/seplugins/cwcheat/cheat.db`. Same game build only (UCUS-98632 v2.00). Risk: a plugin or the system may use `0x08800000-0x08804000`.

- `ppdbg.py` PPSSPP remote-debugger WebSocket client (port changes per PPSSPP launch)
- `poke.py ADDR float V ...` / `poke.py ADDR read N`
- `dis.py ADDR N` disassemble via PPSSPP
- `wbp.py ADDR [size] [hits]` memory-write breakpoint -> writer PC/regs
- `bp.py ADDR [hits]` CPU breakpoint
- `snap.py OUT` dump user RAM 0x08800000-0x0A000000
- `iso.py ISO [x DEST filters...]` list/extract ISO9660
- `winshot.ps1 PATH` capture the PPSSPP window (works when covered)
