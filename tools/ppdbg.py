"""Minimal PPSSPP remote-debugger WebSocket client (no deps)."""
import socket, os, base64, json, struct, sys

class Dbg:
    def __init__(self, port, host='127.0.0.1'):
        self.s = socket.create_connection((host, port), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f'GET /debugger HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n'
               f'Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n'
               'Sec-WebSocket-Protocol: debugger.ppsspp.org\r\n\r\n')
        self.s.sendall(req.encode())
        resp = b''
        while b'\r\n\r\n' not in resp:
            resp += self.s.recv(4096)
        head, self.buf = resp.split(b'\r\n\r\n', 1)
        if b' 101 ' not in head.split(b'\r\n')[0]:
            raise RuntimeError(head.decode(errors='replace'))
        self.n = 0

    def _recvn(self, n):
        while len(self.buf) < n:
            c = self.s.recv(65536)
            if not c: raise EOFError
            self.buf += c
        d, self.buf = self.buf[:n], self.buf[n:]
        return d

    def recv(self):
        msg = b''
        while True:
            b0, b1 = self._recvn(2)
            ln = b1 & 0x7f
            if ln == 126: ln = struct.unpack('>H', self._recvn(2))[0]
            elif ln == 127: ln = struct.unpack('>Q', self._recvn(8))[0]
            if b1 & 0x80: mask = self._recvn(4)
            data = self._recvn(ln)
            op = b0 & 0x0f
            if op == 9: self._send(data, 10); continue
            if op in (1, 2, 0): msg += data
            if b0 & 0x80: return json.loads(msg)

    def _send(self, data, op=1):
        mask = os.urandom(4)
        hdr = bytes([0x80 | op])
        ln = len(data)
        if ln < 126: hdr += bytes([0x80 | ln])
        elif ln < 65536: hdr += bytes([0x80 | 126]) + struct.pack('>H', ln)
        else: hdr += bytes([0x80 | 127]) + struct.pack('>Q', ln)
        self.s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def call(self, event, expect=None, **kw):
        self.n += 1
        ticket = str(self.n)
        self._send(json.dumps(dict(event=event, ticket=ticket, **kw)).encode())
        while True:
            r = self.recv()
            if r.get('ticket') == ticket or (r.get('ticket') is None and r.get('event') in (event, 'error', expect)):
                if r.get('event') == 'error': raise RuntimeError(r)
                return r

if __name__ == '__main__':
    d = Dbg(int(sys.argv[1]))
    for ev in sys.argv[2:]:
        print(ev, '->', d.call(ev))
