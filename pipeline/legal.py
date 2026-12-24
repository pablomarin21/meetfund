"""The privacy policy and the legal notice: legal/<page>.<lang>.md, filled with data/legal.json and written as plain pages.

They are always written when every text is there. While data/legal.json does not name the owner (owner, id, address,
email), each missing value shows as a clear [RELLENAR: ...] gap and the pages ask search engines not to index them:
a draft, published so the forms link to the policy from the start. build_legal() returns 'final', 'draft' or False.
mailer in data/legal.json names the provider that sends the emails (resend or gmail), written into the policy.
The Markdown is a small subset: # and ## headings, paragraphs, "- " lists, **bold**, [text](https:// or mailto: link),
and the line _..._ under the title for the date. A paragraph that is only {{registry}} goes when the registry is empty."""
import html as H
import json, os, re

PAGES = ('privacy', 'legal')
MONTHS = {
    'en': 'January February March April May June July August September October November December',
    'es': 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre',
    'fr': 'janvier février mars avril mai juin juillet août septembre octobre novembre décembre',
    'de': 'Januar Februar März April Mai Juni Juli August September Oktober November Dezember',
    'it': 'gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre',
    'pt': 'janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro',
}
BACK = {'en': 'Back to MeetFund', 'es': 'Volver a MeetFund', 'fr': 'Retour à MeetFund', 'de': 'Zurück zu MeetFund',
        'it': 'Torna a MeetFund', 'pt': 'Voltar à MeetFund'}
NAMES = {'en': 'English', 'es': 'Español', 'fr': 'Français', 'de': 'Deutsch', 'it': 'Italiano', 'pt': 'Português'}
# what shows in a draft where the owner's details go: for whoever fills them in, so in Spanish in every language
GAP = {'owner': '[RELLENAR: titular]', 'id': '[RELLENAR: NIF/CIF]', 'address': '[RELLENAR: domicilio]', 'email': '[RELLENAR: email de contacto]',
       'mailer': '[RELLENAR: proveedor de email (Resend o Gmail)]'}
# the provider that sends the emails, as the privacy policy names it
MAILER = {
    'resend': {'en': 'Resend, Inc. (USA) sends our emails. [Privacy policy](https://resend.com/legal/privacy-policy).',
               'es': 'Resend, Inc. (EE. UU.) envía nuestros correos. [Política de privacidad](https://resend.com/legal/privacy-policy).',
               'fr': 'Resend, Inc. (États-Unis) envoie nos e-mails. [Politique de confidentialité](https://resend.com/legal/privacy-policy).',
               'de': 'Resend, Inc. (USA) versendet unsere E-Mails. [Datenschutzerklärung](https://resend.com/legal/privacy-policy).',
               'it': 'Resend, Inc. (USA) invia le nostre email. [Informativa sulla privacy](https://resend.com/legal/privacy-policy).',
               'pt': 'A Resend, Inc. (EUA) envia os nossos emails. [Política de privacidade](https://resend.com/legal/privacy-policy).'},
    'gmail': {'en': 'Google LLC (USA) sends our emails through Gmail. [Privacy policy](https://policies.google.com/privacy).',
              'es': 'Google LLC (EE. UU.) envía nuestros correos a través de Gmail. [Política de privacidad](https://policies.google.com/privacy).',
              'fr': 'Google LLC (États-Unis) envoie nos e-mails via Gmail. [Règles de confidentialité](https://policies.google.com/privacy).',
              'de': 'Google LLC (USA) versendet unsere E-Mails über Gmail. [Datenschutzerklärung](https://policies.google.com/privacy).',
              'it': 'Google LLC (USA) invia le nostre email tramite Gmail. [Norme sulla privacy](https://policies.google.com/privacy).',
              'pt': 'A Google LLC (EUA) envia os nossos emails através do Gmail. [Política de privacidade](https://policies.google.com/privacy).'},
}


def date_of(iso, lg):
    y, m, d = (int(x) for x in iso.split('-'))
    mon = MONTHS[lg].split()[m - 1]
    return {'en': f'{d} {mon} {y}', 'es': f'{d} de {mon} de {y}', 'fr': f'{d} {mon} {y}', 'de': f'{d}. {mon} {y}',
            'it': f'{d} {mon} {y}', 'pt': f'{d} de {mon} de {y}'}[lg]


def inline(t):
    t = H.escape(t, quote=False)
    t = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', t)
    def link(m):
        url = m.group(2)
        ext = '' if url.startswith('mailto:') else ' rel="noopener"'
        return f'<a href="{H.escape(url)}"{ext}>{m.group(1)}</a>'
    return re.sub(r'\[([^\]]+)\]\(((?:https://|mailto:)[^)\s"<>]+)\)', link, t)


def render(md):
    """-> (title, html of the body)"""
    title, out, para, items = '', [], [], []
    def flush():
        if para:
            out.append('<p>' + inline(' '.join(para)) + '</p>'); para.clear()
        if items:
            out.append('<ul>' + ''.join('<li>' + inline(x) + '</li>' for x in items) + '</ul>'); items.clear()
    for raw in md.splitlines():
        line = raw.strip()
        if not line:
            flush(); continue
        if line.startswith('# ') and not title:
            flush(); title = line[2:].strip(); continue
        if line.startswith('## '):
            flush(); out.append('<h2>' + inline(line[3:].strip()) + '</h2>'); continue
        if line.startswith('- '):
            if para:
                flush()
            items.append(line[2:].strip()); continue
        if line.startswith('_') and line.endswith('_') and len(line) > 2 and not out and not para:
            out.append('<p class="upd">' + inline(line[1:-1]) + '</p>'); continue
        if items:
            flush()
        para.append(line)
    flush()
    return title, '\n'.join(out)


def fonts(root):
    return ''.join(
        f"@font-face{{font-family:'{fam}';font-style:normal;font-weight:{w};font-display:swap;"
        f"src:url({root}vendor/fonts/{f}-normal-{sub}.woff2) format('woff2');unicode-range:{rng}}}"
        for fam, f, w in (('Fraunces', 'fraunces', '400 700'), ('Schibsted Grotesk', 'schibsted-grotesk', '400 500'))
        for sub, rng in (('latin-ext', 'U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF'),
                         ('latin', 'U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD')))


CSS = """:root{color-scheme:light dark;--bg:#f6f2e9;--card:#fffdf9;--line:#dcd3c0;--ink:#1b2930;--mut:#586870;--sea:#1f5b78;--dot:#d9603f}
@media (prefers-color-scheme:dark){:root{--bg:#0f161b;--card:#172128;--line:#2a3944;--ink:#ece7dc;--mut:#9dabb0;--sea:#86c1dd}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.65 "Schibsted Grotesk",system-ui,-apple-system,"Segoe UI",sans-serif;-webkit-text-size-adjust:100%}
.wrap{max-width:760px;margin:0 auto;padding:0 22px}
header{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;padding:22px 0;border-bottom:1px solid var(--line)}
.mark{font-family:"Fraunces",Georgia,serif;font-weight:650;font-size:25px;text-decoration:none;display:flex;align-items:center;gap:9px;color:var(--ink);letter-spacing:-.02em}
.mark i{position:relative;width:22px;height:22px;border-radius:50%;background:radial-gradient(circle at 32% 28%,#bfe0ee,#3f86a8 46%,#17465d);display:inline-block}
.mark i::after{content:"";position:absolute;right:1px;top:2px;width:8px;height:8px;border-radius:50%;background:var(--dot);box-shadow:0 0 0 2px var(--bg)}
nav{display:flex;flex-wrap:wrap;gap:4px}
nav a{font-size:14px;text-decoration:none;color:var(--mut);padding:8px 9px;border-radius:8px;min-height:40px;display:inline-flex;align-items:center}
nav a[aria-current]{color:var(--ink);background:var(--card);border:1px solid var(--line)}
main{padding:34px 0 20px}
h1{font-family:"Fraunces",Georgia,serif;font-weight:560;font-size:clamp(32px,5vw,46px);line-height:1.08;letter-spacing:-.02em;margin:0 0 8px}
h2{font-family:"Fraunces",Georgia,serif;font-weight:600;font-size:23px;line-height:1.25;margin:36px 0 8px}
p,ul{margin:0 0 14px}ul{padding-left:22px}li{margin:4px 0}
.upd{color:var(--mut);font-size:14px;margin-bottom:26px}
a{color:var(--sea);text-underline-offset:3px}
footer{border-top:1px solid var(--line);padding:22px 0 40px;display:flex;gap:18px;flex-wrap:wrap;font-size:15px}
footer a{min-height:40px;display:inline-flex;align-items:center}
@media print{nav,footer{display:none}body{background:#fff;color:#000}}"""


def build_legal(out_dir, langs, site, cfg_path, src_dir):
    """Write or remove the legal pages; -> 'final', 'draft' (gaps for the owner's details) or False (a text is missing)."""
    try:
        cfg = json.load(open(cfg_path))
    except Exception:
        cfg = {}
    need = ('owner', 'id', 'address', 'email')
    files = {(p, lg): os.path.join(src_dir, f'{p}.{lg}.md') for p in PAGES for lg in langs}
    on = all(os.path.exists(f) for f in files.values())
    final = on and all(str(cfg.get(k) or '').strip() for k in need)
    mailer = str(cfg.get('mailer') or '').strip().lower()
    for p in PAGES:
        for lg in langs:
            path = os.path.join(out_dir, '' if lg == 'en' else lg, p + '.html')
            if not on and os.path.exists(path):
                os.remove(path)
    if not on:
        return False
    import datetime
    upd = str(cfg.get('updated') or datetime.date.today().isoformat())
    titles, bodies = {}, {}
    for (p, lg), f in files.items():
        md = open(f).read()
        vals = {k: str(cfg.get(k) or '').strip() or GAP[k] for k in need}
        vals.update(registry=str(cfg.get('registry') or ''), updated=date_of(upd, lg), site=site,
                    mailer=MAILER[mailer][lg] if mailer in MAILER else GAP['mailer'])
        if vals['email'] == GAP['email']:  # no address yet: the gap as plain text, not as a link
            md = md.replace('[{{email}}](mailto:{{email}})', '{{email}}')
        if not vals['registry']:
            md = re.sub(r'(?m)^[ \t]*\{\{registry\}\}[ \t]*\n?', '', md)
        md = re.sub(r'\{\{(\w+)\}\}', lambda m: str(vals.get(m.group(1), m.group(0))), md)
        if '{{' in md:
            raise ValueError(f'{f}: a placeholder is left')
        titles[p, lg], bodies[p, lg] = render(md)
    for (p, lg), body in bodies.items():
        root = '' if lg == 'en' else '../'
        here = site + ('' if lg == 'en' else lg + '/') + p + '.html'
        alt = ''.join(f'<link rel="alternate" hreflang="{x}" href="{site}{"" if x == "en" else x + "/"}{p}.html">' for x in langs)
        nav = ''.join(f'<a href="{root}{"" if x == "en" else x + "/"}{p}.html" hreflang="{x}" lang="{x}"'
                      + (' aria-current="page"' if x == lg else '') + f'>{x.upper()}</a>' for x in langs)
        other = 'legal' if p == 'privacy' else 'privacy'
        page = f"""<!DOCTYPE html>
<html lang="{lg}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">{'' if final else chr(10) + '<meta name="robots" content="noindex">'}
<title>{H.escape(titles[p, lg])} · MeetFund</title>
<link rel="canonical" href="{here}">{alt}
<link rel="icon" href="{root}favicon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="{root}apple-touch-icon.png">
<meta name="theme-color" content="#f6f2e9" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f161b" media="(prefers-color-scheme: dark)">
<style>{fonts(root)}
{CSS}</style>
</head>
<body>
<div class="wrap">
<header><a class="mark" href="./"><i></i>MeetFund</a><nav aria-label="{H.escape(NAMES[lg])}">{nav}</nav></header>
<main><h1>{H.escape(titles[p, lg])}</h1>
{body}
</main>
<footer><a href="./">{H.escape(BACK[lg])}</a><a href="{other}.html">{H.escape(titles[other, lg])}</a></footer>
</div>
</body>
</html>
"""
        d = os.path.join(out_dir, '' if lg == 'en' else lg)
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, p + '.html'), 'w').write(page)
    return 'final' if final else 'draft'


NF = {'en': ('Page not found', 'This address does not exist on MeetFund.', 'Go to MeetFund'),
      'es': ('Página no encontrada', 'Esta dirección no existe en MeetFund.', 'Ir a MeetFund'),
      'fr': ('Page introuvable', 'Cette adresse n’existe pas sur MeetFund.', 'Aller sur MeetFund'),
      'de': ('Seite nicht gefunden', 'Diese Adresse gibt es auf MeetFund nicht.', 'Zu MeetFund'),
      'it': ('Pagina non trovata', 'Questo indirizzo non esiste su MeetFund.', 'Vai a MeetFund'),
      'pt': ('Página não encontrada', 'Este endereço não existe na MeetFund.', 'Ir para a MeetFund')}


def build_404(out_dir, langs, site):
    """GitHub Pages shows docs/404.html for any address of the site that does not exist: one page, every language,
    with absolute links because it is served at the address that was asked for."""
    rows = ''.join(f'<p lang="{lg}"><strong>{H.escape(NF[lg][0])}.</strong> {H.escape(NF[lg][1])} '
                   f'<a href="{site}{"" if lg == "en" else lg + "/"}">{H.escape(NF[lg][2])}</a></p>' for lg in langs)
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>{H.escape(NF['en'][0])} · MeetFund</title>
<link rel="icon" href="{site}favicon.svg" type="image/svg+xml">
<style>{fonts(site)}
{CSS}
main p{{margin:0 0 18px}}</style>
</head>
<body>
<div class="wrap">
<header><a class="mark" href="{site}"><i></i>MeetFund</a></header>
<main><h1>404</h1>
{rows}
</main>
</div>
</body>
</html>
"""
    open(os.path.join(out_dir, '404.html'), 'w').write(page)
