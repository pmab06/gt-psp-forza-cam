"""Memory write-breakpoint: report the PC/regs of the code that writes ADDR."""
import sys, os, socket
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppdbg import Dbg
d = Dbg(52779)
addr = int(sys.argv[1], 16); size = int(sys.argv[2]) if len(sys.argv) > 2 else 4
hits = int(sys.argv[3]) if len(sys.argv) > 3 else 3
d.call('memory.breakpoint.add', address=addr, size=size, read=False, write=True, change=False, enabled=True, log=False)
try:
    d.s.settimeout(5)
    for i in range(hits):
        while True:
            r = d.recv()
            if r.get('event') == 'cpu.stepping': break
        c = d.call('cpu.getAllRegs')['categories']
        R = dict(zip(c[0]['registerNames'], c[0]['uintValues']))
        print(f"hit pc={R['pc']:08x} ra={R['ra']:08x} " + ' '.join(f"{k}={R[k]:08x}" for k in ('a0','a1','a2','v0','v1','s0','s1','s2','s3','sp')))
        d.call('cpu.resume', expect='cpu.resume')
except socket.timeout:
    print('timeout')
finally:
    d.s.settimeout(10)
    d.call('memory.breakpoint.remove', address=addr, size=size)
    if d.call('cpu.status')['stepping']: d.call('cpu.resume', expect='cpu.resume')
    print('cleaned up')
