"""Colours for browsers without CSS light-dark(): Safari before 17.5 (iOS 16 and early iOS 17), Chrome before 123, Firefox before 120.

src/index.html writes its theme as light-dark(light, dark). A browser that does not know the function drops every colour built
on it, and the page loses its backgrounds, lines and text colours. ld_fallback(html) gives the page the same colours both ways:
  - the variables of the :root block get their light value, and the dark one under (prefers-color-scheme: dark) and
    :root[data-theme=dark], which is what light-dark() picks there anyway, so new browsers see no change;
  - a rule outside :root keeps its light-dark() and gets the light value before it, which an old browser keeps when it drops
    the declaration it cannot read, plus the dark value under (prefers-color-scheme: dark) right after the rule.
Returns (html, warnings). It changes nothing it cannot read."""
import re

FN = 'light-dark('


def _pick(v, which):
    """v with every light-dark(a, b) replaced by a (which=0) or b (which=1); None if it cannot be read."""
    out, k = '', 0
    while True:
        m = v.find(FN, k)
        if m < 0:
            return out + v[k:]
        out += v[k:m]
        p = m + len(FN)
        depth, comma, end = 0, None, None
        for q in range(p, len(v)):
            c = v[q]
            if c == '(':
                depth += 1
            elif c == ')':
                if depth == 0:
                    end = q
                    break
                depth -= 1
            elif c == ',' and depth == 0 and comma is None:
                comma = q
        if comma is None or end is None:
            return None
        a, b = v[p:comma].strip(), v[comma + 1:end].strip()
        if FN in a or FN in b:
            return None
        out += a if which == 0 else b
        k = end + 1


def ld_fallback(html):
    warn = []
    s0, s1 = html.find('<style>'), html.find('</style>')
    if s0 < 0 or s1 < 0 or FN not in html[s0:s1]:
        return html, warn
    css = html[s0:s1]
    # 1. the variables of the theme
    r0 = css.find(':root{color-scheme:light dark;')
    if r0 >= 0:
        r1 = css.index('}', r0)
        block = css[r0:r1]
        dark = []
        def var(m):
            name, val = m.group(1), m.group(2)
            if FN not in val:
                return m.group(0)
            lv, dv = _pick(val, 0), _pick(val, 1)
            if lv is None or dv is None:
                warn.append('css fallback: cannot read ' + name)
                return m.group(0)
            dark.append(f'{name}:{dv}')
            return f'{name}:{lv}'
        block2 = re.sub(r'(--[\w-]+)\s*:\s*([^;}]*)', var, block)
        if dark:
            d = ';'.join(dark)
            extra = ('}@media (prefers-color-scheme:dark){:root:not([data-theme=light]){' + d + '}}'
                     ':root[data-theme=dark]{' + d)
            css = css[:r0] + block2 + extra + css[r1:]
    # 2. the rules elsewhere: a light value before, a dark one after
    out, k = '', 0
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}', css):
        sel, body = m.group(1), m.group(2)
        if FN not in body or sel.strip().startswith(':root'):
            continue
        decls, dark, changed = [], [], False
        for dcl in body.split(';'):
            if FN in dcl and ':' in dcl and not dcl.strip().startswith('--'):
                prop, val = dcl.split(':', 1)
                lv, dv = _pick(val, 0), _pick(val, 1)
                if lv is None or dv is None:
                    warn.append('css fallback: cannot read ' + sel.strip()[-60:])
                    decls.append(dcl)
                    continue
                decls += [f'{prop}:{lv.strip()}', dcl]
                dark.append(f'{prop.strip()}:{dv.strip()}')
                changed = True
            else:
                decls.append(dcl)
        if not changed:
            continue
        lead = re.match(r'\s*(?:/\*.*?\*/\s*)*', sel, re.S).end()   # comments before the selector stay outside the media rule
        out += css[k:m.start()] + sel + '{' + ';'.join(decls) + '}'
        out += '@media (prefers-color-scheme:dark){' + sel[lead:].strip() + '{' + ';'.join(dark) + '}}'
        k = m.end()
    css = out + css[k:]
    return html[:s0] + css + html[s1:], warn
