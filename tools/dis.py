import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppdbg import Dbg
d = Dbg(52779)
a = int(sys.argv[1], 16); n = int(sys.argv[2])
r = d.call('memory.disasm', address=a, count=n)
for l in r['lines']:
    print(f"{l['address']:08x}  {l['encoding']:08x}  {l['name']:8s} {l['params']}")
