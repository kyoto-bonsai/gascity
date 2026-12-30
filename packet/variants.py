#!/usr/bin/env python3
"""variants.py plant|print TREE : changes a COPY of head, for the controls only.
  plant: the new matcher forgets two beginnings, the ones numbered here by their four letters (one per table of patterns).
  print: a line when a matcher is built, and a line for each text that goes through the new search."""
import os, sys
what, tree = sys.argv[1:3]; src = os.path.join(tree, 'crates', 'atuin-common', 'src')
def change(name, pairs):
    p = os.path.join(src, name); s = open(p, 'rb').read()
    for old, new in pairs:
        assert s.count(old) == 1, (name, old, s.count(old)); s = s.replace(old, new)
    open(p, 'wb').write(s)
line = b'    let minimal = minimize_exact_needles(exact_entries);\n'
if what == 'plant':
    change('secrets/prefilter.rs', [(line, b'    let mut minimal = minimize_exact_needles(exact_entries);\n    minimal.retain(|(needle, _)| !matches!(*needle, "ghp_" | "gsk_"));\n')])
elif what == 'print':
    change('secrets/prefilter.rs', [
        (line, line + b'    let beginnings = minimal.len();\n'),
        (b'        return ExactMatcher::Packed(buckets);\n', b'        eprintln!("MATCHER BUILT Packed, buckets {}, beginnings {beginnings}", buckets.len());\n        return ExactMatcher::Packed(buckets);\n'),
        (b'    ExactMatcher::AhoCorasick { searcher, targets }\n', b'    eprintln!("MATCHER BUILT AhoCorasick, beginnings {beginnings}, packed allowed {allow_packed}");\n    ExactMatcher::AhoCorasick { searcher, targets }\n')])
    head = b'fn contains_secret_with_prefilter(prefilter: &LiteralPrefilter, s: &str) -> bool {\n'
    change('secrets.rs', [(head, head + b'    eprintln!("NEW SEARCH {} bytes", s.len());\n')])
else: sys.exit('plant or print')
print('changed for the control "%s"' % what)
