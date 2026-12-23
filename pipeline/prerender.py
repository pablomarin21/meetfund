"""Writes the page's own translated strings into the static HTML of each language, so that crawlers and readers without
JavaScript see real text in the right language. It does at build time what applyStatic() in src/index.html does at load:
  [data-t]   the element's text      = t(key)   (I18N.T[key][lang] ?? I18N.T[key][0], no {placeholders} filled, as at load)
  [data-tp]  its placeholder         = t(key)
  [data-ta]  its aria-label          = t(key)
  #flangs    the links to the six languages, #method-body the method text (I18N.METHOD, I18N.METHOD_COV)
  #lang, #gate-lang   the menus of languages, with the page's own one chosen
The script still sets all of them again when it runs, so nothing changes for readers with JavaScript.
src/i18n.js is read with a small parser for JavaScript literals (strings in any quotes, escapes, comments, trailing commas).
Anything it cannot read, or a key it cannot find, leaves that element as it was and adds a warning: it never stops the build.
"""
import html
import re
from html.parser import HTMLParser

VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}


class JSError(ValueError):
    pass


class JSLiteral:
    """Reads JavaScript object, array, string, number and keyword literals; anything else raises JSError."""
    ESC = {'n': '\n', 't': '\t', 'r': '\r', 'b': '\b', 'f': '\f', 'v': '\v'}

    def __init__(self, src, pos=0):
        self.s, self.i = src, pos

    def ws(self):
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c in ' \t\r\n﻿   ':
                self.i += 1
            elif s.startswith('//', self.i):
                j = s.find('\n', self.i)
                self.i = len(s) if j < 0 else j + 1
            elif s.startswith('/*', self.i):
                j = s.find('*/', self.i + 2)
                if j < 0:
                    raise JSError('unclosed comment')
                self.i = j + 2
            else:
                break

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ''

    def value(self):
        c = self.peek()
        if c == '{':
            return self.obj()
        if c == '[':
            return self.arr()
        if c in '\'"`':
            return self.string()
        m = re.compile(r'-?(?:0[xX][0-9a-fA-F]+|(?:\d[\d_]*\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)').match(self.s, self.i)
        if m and m.group(0) not in ('', '-'):
            self.i = m.end()
            t = m.group(0).replace('_', '')
            return int(t, 16) if t.lower().startswith(('0x', '-0x')) else (float(t) if re.search(r'[.eE]', t) else int(t))
        m = re.compile(r'(true|false|null|undefined)\b').match(self.s, self.i)
        if m:
            self.i = m.end()
            return {'true': True, 'false': False}.get(m.group(1))
        raise JSError(f'not a literal at {self.i}: {self.s[self.i:self.i + 30]!r}')

    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        s = self.s
        while True:
            if self.i >= len(s):
                raise JSError('unclosed string')
            c = s[self.i]
            if c == q:
                self.i += 1
                break
            if q == '`' and s.startswith('${', self.i):
                raise JSError('template with ${}')
            if c in '\r\n' and q != '`':
                raise JSError('line break inside a string')
            if c != '\\':
                out.append(c)
                self.i += 1
                continue
            e = s[self.i + 1:self.i + 2]
            self.i += 2
            if e in self.ESC:
                out.append(self.ESC[e])
            elif e == '0' and not s[self.i:self.i + 1].isdigit():
                out.append('\0')
            elif e == 'x':
                h = s[self.i:self.i + 2]
                if not re.fullmatch(r'[0-9a-fA-F]{2}', h):
                    raise JSError('bad \\x escape')
                out.append(chr(int(h, 16)))
                self.i += 2
            elif e == 'u':
                if s.startswith('{', self.i):
                    j = s.find('}', self.i)
                    h = s[self.i + 1:j] if j > 0 else ''
                    if not re.fullmatch(r'[0-9a-fA-F]{1,6}', h) or int(h, 16) > 0x10FFFF:
                        raise JSError('bad \\u{} escape')
                    out.append(chr(int(h, 16)))
                    self.i = j + 1
                else:
                    h = s[self.i:self.i + 4]
                    if not re.fullmatch(r'[0-9a-fA-F]{4}', h):
                        raise JSError('bad \\u escape')
                    out.append(chr(int(h, 16)))
                    self.i += 4
            elif e == '\r':  # line continuation
                if s.startswith('\n', self.i):
                    self.i += 1
            elif e in ('\n', ' ', ' '):
                pass
            elif e == '':
                raise JSError('unclosed string')
            elif e.isdigit():
                raise JSError('octal escape')
            else:
                out.append(e)
        txt = ''.join(out)
        # surrogate pairs written as two \\u escapes become one character
        return txt.encode('utf-16', 'surrogatepass').decode('utf-16') if re.search('[\ud800-\udfff]', txt) else txt

    def end_of_item(self, close):
        c = self.peek()
        if c == ',':
            self.i += 1
            return False
        if c == close:
            self.i += 1
            return True
        raise JSError(f'expected , or {close} at {self.i}: {self.s[self.i:self.i + 30]!r}')

    def arr(self):
        self.i += 1
        out = []
        while True:
            c = self.peek()
            if c == ']':
                self.i += 1
                return out
            if c == ',':  # a hole reads as undefined
                self.i += 1
                out.append(None)
                continue
            if self.s.startswith('...', self.i):
                raise JSError('spread')
            out.append(self.value())
            if self.end_of_item(']'):
                return out

    def key(self):
        c = self.peek()
        if c in '\'"':
            return self.string()
        if c == '[' or self.s.startswith('...', self.i):
            raise JSError('computed key or spread')
        m = re.compile(r'[A-Za-z_$][\w$]*|\d+').match(self.s, self.i)
        if not m:
            raise JSError(f'bad key at {self.i}')
        self.i = m.end()
        return m.group(0)

    def skip_string(self):
        """moves past a string or template literal (with any ${…} inside) without reading it"""
        s, q = self.s, self.s[self.i]
        self.i += 1
        while self.i < len(s):
            c = s[self.i]
            if c == '\\':
                self.i += 2
            elif c == q:
                self.i += 1
                return
            elif q == '`' and s.startswith('${', self.i):
                self.i += 2
                depth = 1
                while self.i < len(s) and depth:
                    c = s[self.i]
                    if c in '\'"`':
                        self.skip_string()
                        continue
                    depth += (c == '{') - (c == '}')
                    self.i += 1
            else:
                self.i += 1
        raise JSError('unclosed string')

    def skip_item(self, close):
        """after an entry it cannot read: move to the next comma (or the closing bracket) at this level"""
        depth = 0
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c in '\'"`':
                self.skip_string()
                continue
            if s.startswith('//', self.i) or s.startswith('/*', self.i):
                self.ws()
                continue
            if c in '([{':
                depth += 1
            elif c in ')]}':
                if depth == 0:
                    if c != close:
                        raise JSError('unbalanced brackets')
                    return
                depth -= 1
            elif c == ',' and depth == 0:
                return
            self.i += 1
        raise JSError('unclosed object')

    def obj(self, bad=None):
        """bad: a list that collects the keys whose value could not be read (they are left out, the rest is kept)"""
        self.i += 1
        out = {}
        while True:
            if self.peek() == '}':
                self.i += 1
                return out
            k = self.key()
            if self.peek() != ':':
                raise JSError(f'expected : after {k!r}')
            self.i += 1
            start = self.i
            try:
                v = self.value()
                c = self.peek()
                if c not in (',', '}'):
                    raise JSError(f'expression after the value of {k!r}')
                out[k] = v  # a later duplicate wins, as in JavaScript
            except JSError as ex:
                if bad is None:
                    raise
                bad.append((k, str(ex)))
                out.pop(k, None)
                self.i = start
                self.skip_item('}')
            if self.end_of_item('}'):
                return out


def js_const(src, name, bad=None):
    """the literal assigned by `const <name> = …` in src; None if there is none or it cannot be read"""
    m = re.search(r'\bconst\s+' + re.escape(name) + r'\s*=\s*', src)
    if not m:
        return None
    p = JSLiteral(src, m.end())
    try:
        return p.obj(bad) if p.peek() == '{' else p.value()
    except JSError:
        return None


def read_i18n(src):
    """{'T': …, 'LANGS': …, 'LNAME': …, 'METHOD': …, 'METHOD_COV': …} from src/i18n.js, and the warnings"""
    warn, bad = [], []
    I = {'T': js_const(src, 'T', bad)}
    if not isinstance(I['T'], dict):
        warn.append('i18n.js: the T table could not be read; nothing is prerendered')
        I['T'] = {}
    for k, why in bad:
        warn.append(f'i18n.js: T[{k!r}] could not be read ({why}); its elements stay empty')
    for name in ('LANGS', 'LNAME', 'METHOD', 'METHOD_COV'):
        I[name] = js_const(src, name)
        if I[name] is None:
            warn.append(f'i18n.js: {name} could not be read')
    return I, warn


def t(I, key, lang):
    """the string the page's t(key) gives at load, or None when there is none to give"""
    e = I['T'].get(key)
    langs = I.get('LANGS') if isinstance(I.get('LANGS'), list) else ['en', 'es', 'fr', 'de', 'it', 'pt']
    if not isinstance(e, list) or not e or lang not in langs:
        return None
    i = langs.index(lang)
    s = e[i] if i < len(e) and e[i] is not None else e[0]
    return s if isinstance(s, str) else None


class _Tags(HTMLParser):
    """start tags with the attributes we fill, with their place in the source"""
    WANT = ('data-t', 'data-tp', 'data-ta')

    def __init__(self, lines):
        super().__init__(convert_charrefs=True)
        self.lines, self.found = lines, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if any(k in a for k in self.WANT) or a.get('id') in ('flangs', 'method-body', 'lang', 'gate-lang'):
            ln, col = self.getpos()
            self.found.append((self.lines[ln - 1] + col, self.get_starttag_text(), tag, a))

    handle_startendtag = handle_starttag


def _set_attr(tag_text, name, value):
    """the start tag with attribute `name` set to value (replaced where it is, else added at the end)"""
    v = html.escape(value, quote=True)
    for m in re.finditer(r'(\s)([^\s"\'>/=]+)(\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s"\'=<>`]+))?', tag_text):
        if m.group(2).lower() == name:
            return tag_text[:m.start()] + f'{m.group(1)}{name}="{v}"' + tag_text[m.end():]
    end = len(tag_text) - (2 if tag_text.endswith('/>') else 1)
    return tag_text[:end].rstrip() + f' {name}="{v}"' + tag_text[end:]


def prerender(page, lang, I, site):
    """returns (page with the strings in place, warnings)"""
    warn = []
    lines, n = [0], 0
    for ln in page.split('\n'):
        n += len(ln) + 1
        lines.append(n)
    p = _Tags(lines)
    try:
        p.feed(page)
        p.close()
    except Exception as ex:  # an HTML parser problem: leave the page as it is
        return page, [f'prerender {lang}: the page could not be parsed ({ex}), left as it was']
    edits = []  # (start, end, replacement)
    for pos, text, tag, a in p.found:
        if page[pos:pos + len(text)] != text:
            warn.append(f'prerender {lang}: lost track of <{tag}> at {pos}, left as it was')
            continue
        new = text
        for attr, target in (('data-tp', 'placeholder'), ('data-ta', 'aria-label')):
            if attr in a:
                s = t(I, a[attr], lang)
                if s is None:
                    warn.append(f'prerender {lang}: no string for {attr}="{a[attr]}"')
                else:
                    new = _set_attr(new, target, s)
        inner = None
        if 'data-t' in a:
            s = t(I, a['data-t'], lang)
            if s is None:
                warn.append(f'prerender {lang}: no string for data-t="{a["data-t"]}"')
            else:
                inner = html.escape(s, quote=False)
        elif a.get('id') == 'flangs':
            langs, names = I.get('LANGS'), I.get('LNAME')
            if isinstance(langs, list) and isinstance(names, dict) and all(isinstance(names.get(l), str) for l in langs):
                inner = ''.join(f'<a href="{html.escape(site)}{"" if l == "en" else l + "/"}" hreflang="{l}" lang="{l}">{html.escape(names[l])}</a>'
                                for l in langs)
            else:
                warn.append(f'prerender {lang}: no language names for #flangs')
        elif a.get('id') in ('lang', 'gate-lang'):
            langs, names = I.get('LANGS'), I.get('LNAME')
            if isinstance(langs, list) and isinstance(names, dict) and all(isinstance(names.get(l), str) for l in langs):
                inner = ''.join(f'<option value="{l}"{" selected" if l == lang else ""}>{html.escape(names[l])}</option>' for l in langs)
            else:
                warn.append(f'prerender {lang}: no language names for #{a["id"]}')
        elif a.get('id') == 'method-body':
            M, cov = (I.get('METHOD') or {}).get(lang) if isinstance(I.get('METHOD'), dict) else None, I.get('METHOD_COV')
            langs = I.get('LANGS') if isinstance(I.get('LANGS'), list) else []
            ok = (isinstance(M, list) and all(isinstance(x, list) and len(x) >= 2 and isinstance(x[0], str) and isinstance(x[1], str) for x in M)
                  and isinstance(cov, list) and lang in langs and langs.index(lang) < len(cov) and isinstance(cov[langs.index(lang)], str))
            if ok:
                inner = ''.join(f'<h3>{html.escape(h)}</h3><p>{html.escape(q)}</p>' for h, q, *_ in M) + \
                        f'<h3>{html.escape(cov[langs.index(lang)])}</h3><p id="m-cov"></p>'
            else:
                warn.append(f'prerender {lang}: the method text could not be read')
        end = pos + len(text)
        if inner is not None:
            if tag in VOID or text.endswith('/>'):
                warn.append(f'prerender {lang}: <{tag}> cannot hold text, left as it was')
                inner = None
            else:
                # only an element whose content is empty or plain text: the next tag must be its own end tag
                nxt = page.find('<', end)
                close = re.compile(r'</' + re.escape(tag) + r'\s*>', re.I).match(page, nxt) if nxt >= 0 else None
                if close is None:
                    warn.append(f'prerender {lang}: <{tag} {"data-t" if "data-t" in a else "id"}="{a.get("data-t") or a.get("id")}"> '
                                'is not a simple element, left as it was')
                    inner = None
        if inner is not None:
            edits.append((pos, close.start(), new + inner))
        elif new != text:
            edits.append((pos, end, new))
    for start, stop, rep in sorted(edits, reverse=True):
        page = page[:start] + rep + page[stop:]
    return page, warn
