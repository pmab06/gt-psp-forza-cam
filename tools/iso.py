import sys, struct, os
SECTOR=2048
def walk(f, lba, size, path, out):
    f.seek(lba*SECTOR); data=f.read(size); i=0
    while i < len(data):
        l=data[i]
        if l==0:
            i=(i//SECTOR+1)*SECTOR; continue
        rec=data[i:i+l]
        elba=struct.unpack_from('<I',rec,2)[0]; esz=struct.unpack_from('<I',rec,10)[0]
        flags=rec[25]; nl=rec[32]; name=rec[33:33+nl]
        i+=l
        if name in (b'\x00',b'\x01'): continue
        name=name.decode('latin1').split(';')[0]
        p=path+'/'+name
        if flags&2: walk(f,elba,esz,p,out)
        else: out.append((p,elba,esz))
iso=sys.argv[1]
with open(iso,'rb') as f:
    f.seek(16*SECTOR); pvd=f.read(SECTOR)
    root=pvd[156:190]
    out=[]; walk(f,struct.unpack_from('<I',root,2)[0],struct.unpack_from('<I',root,10)[0],'',out)
    if len(sys.argv)>2 and sys.argv[2]=='x':
        dest=sys.argv[3]; pats=sys.argv[4:]
        for p,lba,sz in out:
            if pats and not any(x in p for x in pats): continue
            d=os.path.join(dest,p.lstrip('/')); os.makedirs(os.path.dirname(d),exist_ok=True)
            f.seek(lba*SECTOR)
            with open(d,'wb') as o:
                rem=sz
                while rem: c=f.read(min(rem,1<<24)); o.write(c); rem-=len(c)
            print('extracted',p,sz)
    else:
        for p,lba,sz in out: print(f'{lba:8d} {sz:12d} {p}')
