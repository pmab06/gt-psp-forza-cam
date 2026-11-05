"""Compare every _L line of a CWCheat file with live memory (via memory.disasm, which shows the
real instruction even where PPSSPP's JIT has replaced it with a marker). Read-only."""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppdbg import Dbg
d = Dbg(int(os.environ.get('PPSSPP_PORT', 52779)))
bad = n = 0
for l in open(sys.argv[1]):
    m = re.match(r'_L 0x2([0-9A-F]{7}) 0x([0-9A-F]{8})', l)
    if not m: continue
    a, w = 0x08800000 + int(m.group(1), 16), int(m.group(2), 16); n += 1
    live = d.call('memory.disasm', address=a, count=1)['lines'][0]['encoding']
    if live != w: bad += 1
print(f'{n} lines, {bad} differ from live memory')
