#!/usr/bin/env python3
"""mkset.py BASE HEAD OUT : the texts for the comparison, made from the pattern tables of the two source trees.

No key and no pattern stands in this file. The tables are read from the trees at run time, and every key is made up
by its pattern with a fixed seed. Writes OUT/input.bin (per text: 4 bytes length, little end first, then the bytes)
and OUT/cases.tsv (number, kind, number of the beginning, position). Prints counts only, never a text.
"""
import re, struct, sys, os

M = (1 << 64) - 1
class Rng:                                   # own generator: the same numbers with every Python version
    def __init__(self, seed): self.s = seed
    def next(self):
        s = self.s; s ^= s >> 12; s = (s ^ (s << 25)) & M; s ^= s >> 27; self.s = s
        return (s * 0x2545F4914F6CDD1D & M) >> 32
    def below(self, n): return self.next() % n
    def pick(self, x): return x[self.below(len(x))]
R = Rng(0x5092A7)

# ---- a small reader for the Rust source: strings, names, signs; comments fall away
TOK = re.compile(r'''(?P<c>//[^\n]*)|(?P<raw>r(?P<h>\#*)"(?P<rb>.*?)"(?P=h))|(?P<s>"(?P<sb>(?:[^"\\]|\\.)*)")|(?P<ch>'(?:[^'\\\n]|\\[^\n][^'\n]*)')|(?P<n>[A-Za-z_]\w*!?)|(?P<p>\S)''', re.S)
ESC = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\', '"': '"', "'": "'", '0': '\0'}
def plain(b):
    b = re.sub(r'\\\n\s*', '', b)
    return re.sub(r'\\(x[0-9a-fA-F]{2}|u\{[0-9a-fA-F_]+\}|.)', lambda m: chr(int(m[1].strip('xu{}'), 16)) if m[1][0] in 'xu' else ESC[m[1]], b)
def tokens(text):
    out = []
    for m in TOK.finditer(text):
        k = m.lastgroup
        if m['c'] is not None or m['ch'] is not None: continue
        if m['raw'] is not None: out.append(('str', m['rb']))
        elif m['s'] is not None: out.append(('str', plain(m['sb'])))
        elif m['n'] is not None: out.append(('name', m['n']))
        else: out.append(('sign', m['p']))
    return out
PAIR = {'(': ')', '[': ']', '{': '}'}
def group(t, i):                             # t[i] opens; gives the inside and the place after the end
    want, d, j = [PAIR[t[i][1]]], 1, i + 1
    while want:
        if t[j][0] == 'sign':
            if t[j][1] in PAIR: want.append(PAIR[t[j][1]])
            elif t[j][1] == want[-1]: want.pop()
        j += 1
    return t[i + 1:j - 1], j
def macros(t):
    m = {}
    for i, x in enumerate(t):
        if x == ('name', 'macro_rules!'):
            body, _ = group(t, i + 2); params, j = group(body, 0)
            while body[j] != ('sign', '{'): j += 1
            inside, _ = group(body, j)
            m[t[i + 1][1] + '!'] = (params[1][1] if params else None, inside)
    return m
VALUE = '(?<secret>[A-Za-z0-9]{24})'
def value(t, i, m, env, make):               # one expression: gives its text and the place after it
    k, v = t[i]
    if k == 'str': return v, i + 1
    if (k, v) == ('sign', '$'): return env[t[i + 1][1]], i + 2
    if k == 'name' and v.endswith('!'):
        inside, end = group(t, i + 1); args, j = [], 0
        while j < len(inside):
            a, j = value(inside, j, m, env, make); args.append(a)
            if j < len(inside):
                assert inside[j] == ('sign', ','), inside[j]
                j += 1
        if v == 'concat!': return ''.join(args), end
        if make:                             # a simple form of the wide patterns, only for making a key
            if v == 'assigned!': return args[0] + '=' + VALUE, end
            if v == 'login_flag!': return 'atuin login -u someone -(?:' + args[0] + ') ' + VALUE, end
            if v == 'secret_value!': return VALUE, end
        p, body = m[v]
        return value(body, 0, m, {p: args[0]} if p else {}, make)[0], end
    raise SystemExit('STOPPED: an expression this reader does not know: %s' % k)
def table(t, m):
    out = []
    for i in range(len(t) - 1):
        if t[i] == ('name', 'Pattern') and t[i + 1] == ('sign', '{') and (i == 0 or t[i - 1] != ('name', 'struct')):
            b, _ = group(t, i + 1); f = {}; j = 0
            while j < len(b):                # fields of this block, one level deep
                if b[j][0] == 'name' and b[j + 1] == ('sign', ':') and b[j][1] in ('name', 'regex', 'literals'):
                    key = b[j][1]; j += 2
                    if key == 'literals':
                        while b[j][1] not in ('Exact', 'AsciiCaseInsensitive', 'None'): j += 1
                        kind = b[j][1]; j += 1; lits = []
                        if kind != 'None':
                            inside, j = group(b, j); lits = [x[1] for x in inside if x[0] == 'str']
                        f[key] = (kind, lits)
                    elif key == 'regex':
                        f[key] = (value(b, j, m, {}, False)[0], value(b, j, m, {}, True)[0]); j += 1
                    else: f[key] = b[j][1]; j += 1
                elif b[j][0] == 'sign' and b[j][1] in PAIR: _, j = group(b, j)
                else: j += 1
            if len(f) == 3: out.append(f)
    return out

# ---- a small maker of texts from a pattern
PRINT = [chr(c) for c in range(33, 127)]
WORD = [c for c in PRINT if c.isalnum() or c == '_']
CLS = {'w': WORD, 'd': list('0123456789'), 's': [' '], 'S': [c for c in PRINT if c.isalnum()]}
class Maker:
    def __init__(self, rx): self.x, self.i = rx, 0; self.tree = self.alt(); assert self.i == len(rx), 'rest of a pattern'
    def alt(self):
        a = [self.seq()]
        while self.x[self.i:self.i + 1] == '|': self.i += 1; a.append(self.seq())
        return ('alt', a)
    def seq(self):
        s = []
        while self.i < len(self.x) and self.x[self.i] not in '|)':
            n = self.atom(); lo = hi = 1; c = self.x[self.i:self.i + 1]
            if c == '*': lo, hi = 0, 3; self.i += 1
            elif c == '+': lo, hi = 1, 6; self.i += 1
            elif c == '?': lo, hi = 0, 1; self.i += 1
            elif c == '{':
                e = self.x.index('}', self.i); q = self.x[self.i + 1:e].split(','); self.i = e + 1; lo = int(q[0])
                hi = lo if len(q) == 1 else int(q[1]) if q[1] else lo + 6
                hi = min(hi, lo + 12)
            if c and c in '*+?{' and self.x[self.i:self.i + 1] == '?': self.i += 1
            s.append((n, lo, hi))
        return s
    def atom(self):
        x, i = self.x, self.i; c = x[i]
        if c == '(':
            if x.startswith('(?', i):
                m = re.compile(r'\(\?(?:P?<\w+>|[a-z-]*:)').match(x, i); assert m, 'group'; self.i = m.end()
            else: self.i += 1
            n = self.alt(); assert x[self.i] == ')'; self.i += 1; return n
        if c == '[': return self.cls()
        self.i += 1
        if c == '\\':
            e = x[self.i]; self.i += 1
            if e in CLS: return ('set', CLS[e])
            if e in 'bzA': return ('set', [''])
            return ('set', [ESC[e] if e in 'ntr' else e])
        if c == '.': return ('set', ['x'])
        if c in '^$': return ('set', [''])
        return ('set', [c])
    def cls(self):
        x = self.x; self.i += 1; neg = x[self.i] == '^'; self.i += neg; got = []; first = True
        def one():
            c = x[self.i]; self.i += 1
            if c == '\\':
                e = x[self.i]; self.i += 1
                return CLS[e] if e in CLS else [ESC[e] if e in 'ntr' else e]
            return [c]
        while first or x[self.i] != ']':
            first = False; a = one()
            if x[self.i] == '-' and x[self.i + 1] != ']' and len(a) == 1: self.i += 1; b = one(); a = [chr(c) for c in range(ord(a[0]), ord(b[0]) + 1)]
            got += a
        self.i += 1
        if neg: got = [c for c in PRINT if c.isalnum() and c not in got]
        return ('set', [c for c in got if c != '\n'])
    def make(self, n=None):
        n = n or self.tree
        if n[0] == 'set': return R.pick(n[1])
        return ''.join(self.make(a) for a, lo, hi in R.pick(n[1]) for _ in range(lo + R.below(hi - lo + 1)))
def for_python(rx):
    return rx.replace('(?<secret>', '(?P<secret>').replace(r'(?-u:\b)', r'\b').replace('(?i-u:', '(?i:').replace(r'\z', r'\Z')

def main():
    base, head, out = sys.argv[1:4]; src = 'crates/atuin-common/src/'
    def read(tree, f): return open(os.path.join(tree, src + f), 'rb').read().decode('utf-8')
    pats = {}
    for tree in (base, head):
        s, v = tokens(read(tree, 'secrets.rs')), tokens(read(tree, 'secrets/vendors.rs')); m = macros(s); m.update(macros(v))
        pats[tree] = table(s, m) + table(v, m)
    if pats[base] != pats[head]: raise SystemExit('STOPPED: the pattern tables of the two trees differ')
    P = pats[base]; lits = []; seen = set()
    for p in P:
        for l in p['literals'][1]:
            if l not in seen: seen.add(l); lits.append((l, p['literals'][0] == 'Exact', [q for q in P if l in q['literals'][1]]))
    print('patterns %d (the same in both trees), of them without a beginning %d; different beginnings %d, places of a beginning in the tables %d' % (
        len(P), sum(p['literals'][0] == 'None' for p in P), len(lits), sum(len(p['literals'][1]) for p in P)))
    whole = []                               # per beginning three whole made-up keys
    for n, (l, exact, ps) in enumerate(lits):
        keys = []
        for k in range(3):
            p = ps[k % len(ps)]; mk = Maker(p['regex'][1]); rx = re.compile(for_python(p['regex'][0]))
            for _ in range(20000):
                t = mk.make()
                if (l in t if exact else l in t.lower()) and rx.search(t) and rx.search('word ' + t + ' word'): break
            else: raise SystemExit('STOPPED: no key for beginning %d (%s)' % (n, p['name']))
            keys.append(t)
        whole.append(keys)
    words = ('river stone garden window yellow paper walking under seven bridges morning light over quiet fields while the '
             'baker opened his little shop near an old harbour and children counted boats along that wooden pier before noon').split()
    fill = ' '.join(R.pick(words) for _ in range(6000)) + ' '
    back = ' ' + fill
    def front(n): return fill[len(fill) - n:] if n else ''
    def tail(n): return back[:n]
    cases = []
    def add(kind, n, pos, text): cases.append((kind, n, pos, text.encode('utf-8')))
    pads = (0, 1, 15, 16, 31, 33, 64)
    for n, (l, exact, ps) in enumerate(lits):
        for what, key in (('whole', whole[n][0]), ('bare', l)):
            for k in range(71):
                add(what + '-start', n, k, front(k) + key + tail(100))
                add(what + '-end', n, k, front(100) + key + tail(k))
                add(what + '-last', n, k, front(k) + key)
            for size in (16383, 16384, 20000):
                room = size - len(key)
                for w, k in (('first', 0), ('middle', room // 2), ('last', room)): add('%s-big-%d' % (what, size), n, w, front(k) + key + tail(room - k))
        for j in (1, 2):
            for k in pads: add('whole-other-key', n, '%d/%d' % (j, k), front(k) + whole[n][j] + tail(40))
        for j in range(4 if exact else 16):  # upper and lower case
            key = whole[n][j % 3]; at = (key if exact else key.lower()).index(l)
            t = l.swapcase() if exact and j == 0 else l.upper() if j == 1 else l.lower() if j == 2 else ''.join(c.upper() if R.below(2) else c.lower() for c in l)
            for k in pads: add('case', n, '%d/%d' % (j, k), front(k) + key[:at] + t + key[at + len(l):] + tail(40))
        key = whole[n][0]; at = (key if exact else key.lower()).index(l); own = key[at:at + len(l)]
        for j in range(len(l)):              # near neighbours: one letter changed, a piece of the beginning before the key
            c = R.pick([c for c in WORD if c.lower() != own[j].lower()])
            add('one-letter-changed', n, j, front(17) + key[:at] + own[:j] + c + own[j + 1:] + key[at + len(l):] + tail(40))
            add('piece-before', n, j, front(17) + own[:j] + key + tail(40)); add('piece-before-bare', n, j, front(17) + own[:j] + own + tail(40))
        for k in pads:
            add('last-letter-missing', n, k, front(k) + l[:-1] + tail(40)); add('twice', n, k, front(k) + l + l + tail(40))
        for j in range(4):                   # a second key
            o = R.below(len(lits)); a, b = whole[n][0], whole[o][j % 3]
            for sep in ('', ' ', ';'):
                add('second-key', n, '%d/%d' % (j, o), front(9 * j) + a + sep + b + tail(30)); add('second-key-before', n, '%d/%d' % (j, o), front(9 * j) + b + sep + a + tail(30))
        for o, (l2, _, _) in enumerate(lits): add('two-bare', n, o, l + l2 + tail(20))
        for b, c in ((2, '\u00e9'), (3, '\u20ac'), (4, '\U0001d11e')):   # letters of 2, 3 and 4 bytes before it
            for r in (1, 2, 5, 8, 16, 31):
                for sep in ('', ' '):
                    add('bytes-%d-whole' % b, n, '%d%s' % (r, '+' if sep else ''), c * r + sep + whole[n][0] + sep + c * r); add('bytes-%d-bare' % b, n, '%d%s' % (r, '+' if sep else ''), c * r + sep + l + sep + c * r)
    for k in range(3000):                    # no key at all
        a = R.below(len(fill) - 500); t = fill[a:a + (k if k < 200 else R.below(420))]
        if k % 5 == 4: t = t.replace('e', '\u00e9').replace('o', '\U0001d11e')
        add('none', -1, k, t)
    for k, size in enumerate((16383, 16384, 20000, 30000)): add('none', -1, 'big%d' % k, fill[:size])
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'input.bin'), 'wb') as f, open(os.path.join(out, 'cases.tsv'), 'wb') as g:
        for i, (kind, n, pos, t) in enumerate(cases): f.write(struct.pack('<I', len(t)) + t); g.write(('%d\t%s\t%d\t%s\n' % (i, kind, n, pos)).encode())
    big = sum(len(c[3]) >= 16384 for c in cases)
    print('texts %d, of them %d of 16 KiB or more and %d without a key; %d bytes; longest beginning %d' % (len(cases), big, sum(c[0] == 'none' for c in cases), sum(len(c[3]) for c in cases), max(len(l[0]) for l in lits)))
main()
