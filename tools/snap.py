import sys, base64
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppdbg import Dbg
d = Dbg(52779)
out = sys.argv[1]
base, end, step = 0x08800000, 0x0A000000, 0x100000
with open(out, 'wb') as f:
    for a in range(base, end, step):
        r = d.call('memory.read', address=a, size=step)
        f.write(base64.b64decode(r['base64']))
print('saved', out)
