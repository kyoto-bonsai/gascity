#!/usr/bin/env python3
"""cmp.py : compares answer files byte by byte. No code of the project is used here, and no text is ever printed.

  cmp.py diff CASES A B [WANT]     differences in yes/no and in the redacted bytes; the first 20 by number, kind, beginning and
                                   position. WANT is "none" or "some": exit 1 if it came out the other way.
  cmp.py controls CASES INPUT A [--detail]   texts without a key give no; how many beginnings give a yes in at least one text
"""
import struct, sys

def records(path, answers):
    d = open(path, 'rb').read(); at = 0; out = []
    while at < len(d):
        y = None
        if answers: y = d[at]; at += 1
        n, = struct.unpack_from('<I', d, at); at += 4
        assert at + n <= len(d), 'a cut file'
        out.append((y, d[at:at + n])); at += n
    return out

def main():
    a = sys.argv[1:]; detail = '--detail' in a; a = [x for x in a if x != '--detail']
    cases = [l.split('\t') for l in open(a[1], 'rb').read().decode().split('\n') if l]
    if a[0] == 'diff':
        x, y = records(a[2], True), records(a[3], True)
        if not len(x) == len(y) == len(cases): print('TABLE diff: STOPPED, texts %d, answers %d and %d' % (len(cases), len(x), len(y))); sys.exit(2)
        yn = [i for i in range(len(x)) if x[i][0] != y[i][0]]; rd = [i for i in range(len(x)) if x[i][1] != y[i][1]]
        print('TABLE diff: texts %d; other yes/no %d (yes to no %d, no to yes %d); other redacted bytes %d' % (
            len(x), len(yn), sum(x[i][0] == 1 for i in yn), sum(x[i][0] == 0 for i in yn), len(rd)))
        for name, l in (('yes/no', yn), ('redacted', rd)):
            if l: print('  %s, beginnings touched: %s' % (name, ' '.join(map(str, sorted({int(cases[i][2]) for i in l})[:40]))))
            for i in l[:20]: print('  %s differs: text %s kind %s beginning %s position %s' % (name, *cases[i]))
        if len(a) > 4 and (a[4] == 'none') != (not yn and not rd): print('TABLE diff: NOT AS WANTED (%s)' % a[4]); sys.exit(1)
        return
    texts, ans = records(a[2], False), records(a[3], True)
    if not len(texts) == len(ans) == len(cases): print('TABLE controls: STOPPED, counts differ'); sys.exit(2)
    total = max(int(c[2]) for c in cases) + 1; yes = {}; red = {}; whole = {}; none = [0, 0, 0]
    for c, (_, t), (y, r) in zip(cases, texts, ans):
        n = int(c[2])
        if n < 0: none[0] += 1; none[1] += y; none[2] += r != t; continue
        yes[n] = yes.get(n, 0) + y; red[n] = red.get(n, 0) + (r != t)
        if c[1].startswith('whole'): w = whole.setdefault(n, [0, 0]); w[0] += 1; w[1] += y
    print('TABLE controls: texts without a key %d, of them yes %d, changed %d; beginnings %d, with a yes in at least one text %d' % (
        none[0], none[1], none[2], total, sum(v > 0 for v in yes.values())))
    if detail:                                   # only for a look on our own machine
        for n in range(total): print('  beginning %d: yes %d, changed %d, whole %s' % (n, yes[n], red[n], whole[n]))
    if none[1]: sys.exit(1)
main()
