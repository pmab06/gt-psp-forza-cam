"""Hit a breakpoint N times, print a0/a1/ra each hit, then clean up and resume."""
import sys, os, time, socket
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppdbg import Dbg
d = Dbg(52779)
addr = int(sys.argv[1], 16); hits = int(sys.argv[2]) if len(sys.argv) > 2 else 6
press = sys.argv[3] if len(sys.argv) > 3 else None
d.call('cpu.breakpoint.add', address=addr, enabled=True)
seen = []
try:
    if press: d.call('input.buttons.press', button=press)
    d.s.settimeout(5)
    for i in range(hits):
        while True:
            r = d.recv()
            if r.get('event') == 'cpu.stepping': break
        regs = d.call('cpu.getAllRegs')['categories'][0]
        R = {n: v for n, v in zip(regs['registerNames'], regs['uintValues'])}
        print(f"hit pc={R['pc']:08x} a0={R['a0']:08x} a1={R['a1']:08x} ra={R['ra']:08x} sp={R['sp']:08x}")
        d.call('cpu.resume', expect='cpu.resume')
except socket.timeout:
    print('timeout waiting for hit')
finally:
    d.s.settimeout(10)
    d.call('cpu.breakpoint.remove', address=addr)
    st = d.call('cpu.status')
    if st['stepping']: d.call('cpu.resume', expect='cpu.resume')
    print('cleaned up, stepping was', st['stepping'])
