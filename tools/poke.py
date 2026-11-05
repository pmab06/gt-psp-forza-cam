"""poke.py ADDR float VALUE [ADDR float VALUE ...] ; or poke.py ADDR read N"""
import sys, os, struct, base64
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ppdbg import Dbg
d = Dbg(52779)
a = sys.argv[1:]
if a[1] == 'read':
    addr, n = int(a[0], 16), int(a[2])
    b = base64.b64decode(d.call('memory.read', address=addr, size=4*n)['base64'])
    print([round(x, 4) for x in struct.unpack(f'<{n}f', b)])
else:
    for i in range(0, len(a), 3):
        addr = int(a[i], 16); v = float(a[i+2])
        d.call('memory.write', address=addr, base64=base64.b64encode(struct.pack('<f', v)).decode())
        print(f'{addr:08x} <- {v}')
