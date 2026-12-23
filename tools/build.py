#!/usr/bin/env python3
"""Write a copy of the site with its comments removed, ready to be published.

The comments in these files are most of what the files are for, and more than
half of what room-3d.html weighs on the wire. So the source keeps them and this
copy does not. Nothing else is touched: no renaming and no
reflowing, so an error reported from the live site still reads like the source.

demos/lib/ is copied as it is, vendored code with its notices intact.

Every script is parsed again after stripping, and a failure makes this exit 1.

    python3 tools/build.py [out]      # default: _site
"""
import gzip, os, re, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from jscheck import BLOCK, MODULE, SRC, parse
from portfolio import ROOT

SHIP = ['index.html', 'room-3d.html', 'manifest.webmanifest', '.nojekyll',
        'LICENSE', 'demos', 'images']
# Words a regex literal can follow. After any other word a slash divides.
BEFORE_REGEX = {'return', 'typeof', 'case', 'in', 'of', 'delete', 'void', 'throw',
                'new', 'else', 'do', 'instanceof', 'yield', 'await'}
STRING = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', re.S)
REGEX = re.compile(r'/(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\[\n])+/[a-z]*')
WORD = re.compile(r'[\w$]+')
CSS = re.compile(r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|/\*.*?\*/', re.S)


def tidy(code):
    """Drop the blank lines a removed comment leaves. Code only: a blank line
    inside a template literal is part of the string."""
    return re.sub(r'[ \t]*\n(?:[ \t]*\n)+', '\n', re.sub(r'[ \t]+\n', '\n', code))


def strip_js(s):
    out, code = [], []
    depth = []          # brace depth of each template expression being read
    prev = ''           # last significant token, which decides what `/` means
    i, n = 0, len(s)

    def literal(text):
        out.append(tidy(''.join(code)))
        code.clear()
        out.append(text)

    def template(i):
        """Copy template text from i up to its closing backtick or next ${."""
        j = i
        for _ in range(n):
            if s[j] == '\\':
                j += 2
            elif s[j] == '`':
                literal(s[i:j + 1])
                return j + 1, '`'
            elif s.startswith('${', j):
                literal(s[i:j + 2])
                depth.append(0)
                return j + 2, '{'
            else:
                j += 1
        raise ValueError('unterminated template literal')

    for _ in range(n + 1):      # every pass consumes at least one character
        if i >= n:
            break
        c = s[i]
        if s.startswith('//', i):
            j = s.find('\n', i)
            i = n if j < 0 else j
        elif s.startswith('/*', i):
            j = s.index('*/', i) + 2
            # a comment holding a newline counts as one to semicolon insertion
            code.append('\n' if '\n' in s[i:j] else ' ')
            i = j
        elif c in '"\'':
            m = STRING.match(s, i)
            literal(m.group())
            prev, i = '"', m.end()
        elif c == '`':
            literal('`')
            i, prev = template(i + 1)
        elif c == '}' and depth and depth[-1] == 0:
            depth.pop()
            code.append('}')
            i, prev = template(i + 1)
        elif c == '/' and (prev in BEFORE_REGEX or not (WORD.fullmatch(prev) or prev in (')', ']', '}', '"', '`'))):
            m = REGEX.match(s, i)
            literal(m.group())
            prev, i = '"', m.end()
        elif WORD.match(c):
            m = WORD.match(s, i)
            code.append(m.group())
            prev, i = m.group(), m.end()
        else:
            if depth and c in '{}':
                depth[-1] += 1 if c == '{' else -1
            code.append(c)
            if not c.isspace():
                prev = c
            i += 1
    out.append(tidy(''.join(code)))
    return ''.join(out)


def strip_css(s):
    return tidy(CSS.sub(lambda m: m.group(1) or ' ', s))


def strip_html(s):
    """Markup, style and script each have their own comment syntax, so split
    on the blocks first and give every part to the right one."""
    parts = re.split(r'(<!--.*?-->|<script[^>]*>.*?</script>|<style[^>]*>.*?</style>)', s,
                     flags=re.S | re.I)
    out = []
    for p in parts:
        if p.startswith('<!--'):
            continue
        m = re.match(r'(<(script|style)[^>]*>)(.*)(</\2>)$', p, re.S | re.I)
        if m:
            p = m.group(1) + (strip_css if m.group(2).lower() == 'style' else strip_js)(m.group(3)) + m.group(4)
        else:
            p = tidy(p)
        out.append(p)
    return ''.join(out)


def main():
    dest = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, '_site'))
    if os.path.exists(dest):
        # only ever clear a folder this tool made
        if not os.path.exists(os.path.join(dest, 'room-3d.html')) or os.path.samefile(dest, ROOT):
            print('%s exists and is not a previous build' % dest, file=sys.stderr)
            return 1
        shutil.rmtree(dest)
    os.makedirs(dest)
    for name in SHIP:
        src = os.path.join(ROOT, name)
        (shutil.copytree if os.path.isdir(src) else shutil.copy)(src, os.path.join(dest, name))

    ok = True
    for folder, dirs, files in os.walk(dest):
        if os.path.relpath(folder, dest).replace(os.sep, '/') == 'demos':
            dirs.remove('lib')
        for f in sorted(files):
            if not f.endswith(('.html', '.js')):
                continue
            path = os.path.join(folder, f)
            rel = os.path.relpath(path, dest).replace(os.sep, '/')
            src = open(path, encoding='utf-8').read()
            if f.endswith('.js'):
                new = strip_js(src)
                ok = parse(rel, new, rel.startswith('demos/room/')) and ok
            else:
                new = strip_html(src)
                for attrs, body in BLOCK.findall(new):
                    if not SRC.search(attrs):
                        ok = parse(rel, body, bool(MODULE.search(attrs))) and ok
            open(path, 'w', encoding='utf-8', newline='\n').write(new)
            z = [len(gzip.compress(t.encode('utf-8'), 6)) / 1024 for t in (src, new)]
            print('%-28s %4.0f -> %3.0f kB gzipped' % (rel, *z))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
