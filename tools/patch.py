"""Forza-style chase camera patch for GT PSP (UCUS-98632 v2.00).

patch.py live      -> write the patch into the running game via the PPSSPP debugger
patch.py unpatch   -> restore the original instructions (caves are left as-is)
patch.py cwcheat   -> print the CWCheat block
"""
import sys, os, struct, base64, math

f2u = lambda f: struct.unpack('<I', struct.pack('<f', f))[0]
hi = lambda v: v >> 16
lo = lambda v: v & 0xFFFF

HEIGHT, DIST, PITCH_DEG, FOV = 1.55, 4.0, 5.0, 50.0
CHASE = 1                       # CameraType CHASE = camera-table entry 1
# Caves live inside two debug-print methods the retail game never calls (only referenced from a vtable):
#   A 0x08872f28-0x088730b0 (camera Position/LookAt/FOVY dump, 98 words): CAVE2, CAVE3, DATA
#   B 0x08871614-0x088716c4 (lighting GainOffset/SunScale dump, 44 words): CAVE, CAVE4
# The empty RAM below the module (0x08800000-0x08804000) works in PPSSPP but is in use on a real PSP (crash).
AREA_A, AREA_A_END = 0x08872f28, 0x088730b0
AREA_B, AREA_B_END = 0x08871614, 0x088716c4
CAVE = AREA_B
HOOK = 0x088a47e4               # "move v0,s1" at the end of the car camera-table loader 0x088a4710
BACK = 0x088a47ec
FOV_SITES = (0x08924e74, 0x089254e0)   # "lui at,0x4204" (33.0) in both camera-manager constructors

# --- Speed-based FOV -------------------------------------------------------
# Hooked at the per-frame FOV copy in the camera manager: 0x08922038 loads mgr+0x1F8 and the delay slot of
# "jal 0x088d7f54" at 0x0892203c stores it to mgr+0x80. We redirect that jal to CAVE2, which eases mgr+0x80
# (and mgr+0x1F8, which the game reloads into +0x80 each frame) toward a target FOV and then tail-jumps to
# 0x088d7f54 (ra still points back into the caller).
# mgr+0x70 is the car velocity (|v| ~ km/h / 2.2). Chase view is detected by our distance in mgr+0x208.
FOV_PER_UNIT = 0.25             # deg per velocity unit (~0.11 deg per km/h); low 16 bits must be zero
FOV_MAX = 70.0
FOV_EASE = 0.0625               # fraction of the gap closed per frame
CAVE2 = AREA_A
FOV_HOOK = 0x0892203c
FOV_CALL = 0x088d7f54

# --- Corner swing ------------------------------------------------------------
# The chase cam ignores the mount record's side offset and yaw, so the swing is a yaw rotation instead.
# CAVE3 is hooked at the end of 0x08921dac (s0 = mgr), once per frame: the turn rate from the change in
# velocity direction, cross(v_prev, v) / |v| (~ lateral g), drives an eased swing angle; in chase view it is
# stored to DATA+0xC, otherwise 0.
# CAVE4 is hooked where car-camera handler 3 (0x0892085c) composes its block matrices C0 (car frame),
# +0x100 (identity, unused by chase) and +0x140 (mount offset): it writes a yaw rotation by that angle into
# +0x100, which orbits the camera around the car. Angle 0 gives exactly the identity.
SWING_GAIN = 0.625              # radians per unit of cross/|v| (positive = camera to the inside, Forza-style lag); low 16 bits must be zero
SWING_MAX = 0.125               # radians (~7 deg)
SWING_EASE = 0.015625          # fraction of the gap closed per frame (~1 s to settle)
SWING_FULL_SPEED = 51.0         # target = gain * cross / max(|v|, this): builds with speed, full from ~113 km/h
SWING_HOOK = 0x08921e10         # "swc1 f6,0x18(v0)"; its delay slot reloads ra
DATA = AREA_A_END - 0x10        # +0 prev vx, +4 prev vz, +8 eased angle, +C angle for chase (not in the cheat)
COMPOSE_HOOK = 0x08920884       # "jal 0x08b4e9d4" applying block+0x100 (a1 set in its delay slot)
COMPOSE = 0x08b4e9d4

h, d, p = f2u(HEIGHT), f2u(DIST), f2u(-PITCH_DEG * math.pi / 180)
upper = lambda f: hi(f2u(f)) if lo(f2u(f)) == 0 else sys.exit(f'{f} needs ori')

# --- Tiny MIPS assembler ----------------------------------------------------
T0, T1, T2, T3, S0, S1, S5, ZERO = 8, 9, 10, 11, 16, 17, 21, 0
j = lambda target: 0x08000000 | ((target >> 2) & 0x3FFFFFF)
jal = lambda target: 0x0C000000 | ((target >> 2) & 0x3FFFFFF)
lui = lambda rt, imm: 0x3C000000 | rt << 16 | imm
ori = lambda rt, rs, imm: 0x34000000 | rs << 21 | rt << 16 | imm
addiu = lambda rt, rs, imm: 0x24000000 | rs << 21 | rt << 16 | (imm & 0xFFFF)
lw = lambda rt, off, base: 0x8C000000 | base << 21 | rt << 16 | off
sw = lambda rt, off, base: 0xAC000000 | base << 21 | rt << 16 | off
move = lambda rd, rs: rs << 21 | rd << 11 | 0x21
mtc1 = lambda rt, fs: 0x44800000 | rt << 16 | fs << 11
lwc1 = lambda ft, off, base: 0xC4000000 | base << 21 | ft << 16 | off
swc1 = lambda ft, off, base: 0xE4000000 | base << 21 | ft << 16 | off
fop = lambda funct, fd, fs, ft=0: 0x46000000 | ft << 16 | fs << 11 | fd << 6 | funct
add_s = lambda fd, fs, ft: fop(0, fd, fs, ft)
sub_s = lambda fd, fs, ft: fop(1, fd, fs, ft)
mul_s = lambda fd, fs, ft: fop(2, fd, fs, ft)
div_s = lambda fd, fs, ft: fop(3, fd, fs, ft)
sqrt_s = lambda fd, fs: fop(4, fd, fs)
mov_s = lambda fd, fs: fop(6, fd, fs)
abs_s = lambda fd, fs: fop(5, fd, fs)
neg_s = lambda fd, fs: fop(7, fd, fs)
c_lt_s = lambda fs, ft: 0x46000000 | ft << 16 | fs << 11 | 0x3C
c_le_s = lambda fs, ft: 0x46000000 | ft << 16 | fs << 11 | 0x3E
NOP = 0
_rel = lambda pc, L, label: ((L[label] - (pc + 4)) >> 2) & 0xFFFF
bne = lambda rs, rt, label: lambda pc, L: 0x14000000 | rs << 21 | rt << 16 | _rel(pc, L, label)
bc1f = lambda label: lambda pc, L: 0x45000000 | _rel(pc, L, label)
bc1t = lambda label: lambda pc, L: 0x45010000 | _rel(pc, L, label)


def asm(base, items):
    """items: ints, 'label:' strings, or callables(pc, labels) for branches."""
    labels, pc = {}, base
    for it in items:
        if isinstance(it, str): labels[it.rstrip(':')] = pc
        else: pc += 4
    out, pc = [], base
    for it in items:
        if isinstance(it, str): continue
        out.append((pc, it(pc, labels) if callable(it) else it)); pc += 4
    return out


def fconst(freg, value):
    """Load an 'upper-only' float constant into an FPU register via t0."""
    return [lui(T0, upper(value)), mtc1(T0, freg)]


def sanitize(freg, limit, label):
    """freg = 0 unless |freg| <= limit. NaN fails every ordered compare, so it is zeroed too.
    Uses t0, f5, f6. Guards the swing against memory that does not start zeroed (real hardware)."""
    return [abs_s(5, freg), *fconst(6, limit), c_le_s(5, 6), NOP, bc1t(label), NOP, mtc1(ZERO, freg), label + ':']


# Loader state at the hook: s0 = mode*0x20, s1 = output record (+4 height, +8 distance, +0xC pitch rad)
cave = asm(CAVE, [
    addiu(T0, ZERO, CHASE << 5),
    bne(S0, T0, 'back'),
    move(2, S1),                             # move v0, s1 (replaced instruction, delay slot)
    lui(T0, hi(h)), ori(T0, T0, lo(h)), sw(T0, 0x4, S1),
    lui(T0, hi(d)), ori(T0, T0, lo(d)), sw(T0, 0x8, S1),
    lui(T0, hi(p)), ori(T0, T0, lo(p)), sw(T0, 0xC, S1),
    'back:',
    j(BACK),
    NOP,
])

cave2 = asm(CAVE2, [
    *fconst(0, FOV),                             # f0 = base FOV (target)
    lw(T1, 0x208, S5),                           # current chase distance
    lui(T2, hi(d)), ori(T2, T2, lo(d)),
    bne(T1, T2, 'fov_ease'),                     # not chase -> ease to base
    lwc1(1, 0x70, S5),                           # (delay slot, harmless on the ease path)
    lwc1(2, 0x78, S5),
    mul_s(1, 1, 1), mul_s(2, 2, 2), add_s(1, 1, 2), sqrt_s(1, 1),   # f1 = |v|
    *fconst(2, FOV_PER_UNIT), mul_s(1, 1, 2), add_s(0, 0, 1),         # target = base + k*|v|
    *fconst(2, FOV_MAX),
    c_lt_s(2, 0), NOP, bc1f('fov_ease'), NOP, mov_s(0, 2),
    'fov_ease:',
    lwc1(1, 0x1F8, S5), sub_s(0, 0, 1),          # f1 = current FOV (persistent copy)
    *fconst(2, FOV_EASE), mul_s(0, 0, 2), add_s(1, 1, 0),
    swc1(1, 0x1F8, S5),                          # reloaded into +0x80 next frame
    j(FOV_CALL),
    swc1(1, 0x80, S5),                           # (delay slot) mgr+0x80 = f1
])

D = lo(DATA)
cave3 = asm(CAVE2 + 4 * len(cave2), [
    swc1(6, 0x18, 2),                            # swc1 f6,0x18(v0) (replaced instruction)
    # target = clamp(gain * cross(v_prev, v) / max(|v|, full)), eased into DATA+8 (radians).
    # Same as gain * cross/|v| * min(1, |v|/full), but never divides by zero.
    lui(T3, hi(DATA)),
    lwc1(1, 0x70, S0), lwc1(2, 0x78, S0),        # f1 = vx, f2 = vz
    lwc1(3, D + 0, T3), lwc1(4, D + 4, T3),      # f3 = prev vx, f4 = prev vz
    swc1(1, D + 0, T3), swc1(2, D + 4, T3),
    mul_s(3, 3, 2), mul_s(4, 4, 1), sub_s(3, 3, 4),   # f3 = pvx*vz - pvz*vx
    mul_s(1, 1, 1), mul_s(2, 2, 2), add_s(1, 1, 2), sqrt_s(1, 1),   # f1 = |v|
    *fconst(2, SWING_FULL_SPEED),
    c_lt_s(1, 2), NOP, bc1f('full'), NOP, mov_s(1, 2),   # f1 = max(|v|, full)
    'full:',
    div_s(3, 3, 1),
    *fconst(2, SWING_GAIN), mul_s(0, 3, 2),
    *fconst(2, SWING_MAX),
    c_lt_s(2, 0), NOP, bc1f('neg'), NOP, mov_s(0, 2),
    'neg:',
    neg_s(2, 2),                                 # f2 = -max from here on
    c_lt_s(0, 2), NOP, bc1f('ease'), NOP, mov_s(0, 2),
    'ease:',
    lwc1(1, D + 8, T3),
    # garbage stored angle (memory not zeroed, NaN) -> restart from 0: keep only if -max <= -|f1|
    abs_s(5, 1), neg_s(5, 5), c_le_s(2, 5), NOP, bc1t('eased_ok'), NOP, mtc1(ZERO, 1),
    'eased_ok:',
    sub_s(0, 0, 1),
    *fconst(2, SWING_EASE), mul_s(0, 0, 2), add_s(1, 1, 0),
    swc1(1, D + 8, T3),
    lw(T1, 0x208, S0),                           # chase only: our distance is in the record
    lui(T2, hi(d)), ori(T2, T2, lo(d)),
    bne(T1, T2, 'out'),
    sw(ZERO, D + 0xC, T3),                       # (delay slot) angle for CAVE4 = 0
    swc1(1, D + 0xC, T3),                        # chase: angle for CAVE4 = eased swing
    'out:',
    lw(S0, 0x20, 29),                            # rest of the original epilogue (ra loaded in the hook's delay slot)
    0x03E00008,                                  # jr ra
    addiu(29, 29, 0x30),
])

# a1 = block+0x100 (identity). Yaw rotation, small-angle: s = a, c = 1 - a^2/2.
cave4 = asm(CAVE + 4 * len(cave), [
    lui(T0, hi(DATA)),
    lwc1(0, D + 0xC, T0),                        # f0 = a
    *sanitize(0, SWING_MAX, 'angle_ok'),         # cave 3 may not have run yet
    mul_s(1, 0, 0),
    *fconst(2, 0.5), mul_s(1, 1, 2),
    *fconst(2, 1.0), sub_s(1, 2, 1),             # f1 = c
    neg_s(2, 0),                                 # f2 = -s
    swc1(1, 0x00, 5), swc1(2, 0x08, 5),          # row0 = ( c, 0, -s)
    swc1(0, 0x20, 5), swc1(1, 0x28, 5),          # row2 = ( s, 0,  c)
    j(COMPOSE),
    NOP,
])

CAVE3, CAVE4 = cave3[0][0], cave4[0][0]
assert cave3[-1][0] < DATA and cave4[-1][0] < AREA_B_END, 'caves do not fit in the debug methods'

writes = cave + cave2
writes.append((HOOK, j(CAVE)))
writes.append((FOV_HOOK, jal(CAVE2)))
writes += [(a, 0x3C010000 | hi(f2u(FOV))) for a in FOV_SITES]
writes += cave3 + cave4
writes.append((SWING_HOOK, j(CAVE3)))
writes.append((COMPOSE_HOOK, jal(CAVE4)))

original = [(HOOK, move(2, S1)), (FOV_HOOK, jal(FOV_CALL)), (SWING_HOOK, swc1(6, 0x18, 2)),
            (COMPOSE_HOOK, jal(COMPOSE))] + [(a, 0x3C014204) for a in FOV_SITES]


def apply(pairs):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from ppdbg import Dbg
    dbg = Dbg(int(os.environ.get('PPSSPP_PORT', 52779)))
    dbg.call('cpu.stepping')                     # no half-written caves while the game runs
    try:
        for a, w in pairs:
            dbg.call('memory.write', address=a, base64=base64.b64encode(struct.pack('<I', w)).decode())
        for a, _ in pairs:                       # force PPSSPP's JIT to recompile patched code
            dbg.call('cpu.breakpoint.add', address=a, enabled=False)
            dbg.call('cpu.breakpoint.remove', address=a)
    finally:
        dbg.call('cpu.resume', expect='cpu.resume')
    print(f'wrote {len(pairs)} words')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'cwcheat'
    if cmd == 'live':
        apply(writes)
    elif cmd == 'unpatch':
        apply(original)
    else:
        print('_S UCUS-98632')
        print('_G Gran Turismo')
        print(f'_C1 Forza-style chase cam (height {HEIGHT}m, distance {DIST}m, pitch {PITCH_DEG:g} deg, '
              f'FOV {FOV:g}-{FOV_MAX:g} with speed, corner swing)')
        for a, w in writes:
            print(f'_L 0x2{a - 0x08800000:07X} 0x{w:08X}')
