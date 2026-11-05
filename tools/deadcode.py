"""List functions in the decrypted EBOOT with no direct calls and no pointer references (dead-code candidates)."""
import sys, struct
d = open(sys.argv[1], 'rb').read()
BASE, OFF, TEXT = 0x08804000, 0xC0, 4683248
words = struct.unpack_from(f'<{TEXT//4}I', d, OFF)
# function starts: 'addiu sp,sp,-N'
starts = [i for i, w in enumerate(words) if w >> 16 == 0x27BD and w & 0x8000]
called = set()
for w in words:
    if w >> 26 in (2, 3): called.add(w & 0x03FFFFFF)        # j/jal targets (relative, /4)
ptrs = set(struct.unpack_from(f'<{(len(d)-OFF)//4}I', d, OFF))  # any word equal to a relative address
dead = []
for k, s in enumerate(starts):
    e = starts[k + 1] if k + 1 < len(starts) else len(words)
    # function may begin a few instructions before the sp adjust; take a small window
    cand = range(max(0, s - 4), s + 1)
    if any(c in called or c * 4 in ptrs for c in cand): continue
    size = (e - s) * 4
    if size >= int(sys.argv[2]): dead.append((BASE + s * 4, size))
for a, n in sorted(dead, key=lambda x: -x[1])[:25]:
    print(f'{a:08x} {n:5d} bytes')
print(len(dead), 'candidates')
