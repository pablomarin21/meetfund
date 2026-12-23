"""The site's own cut of Fraunces (docs/vendor/fonts), a fifth of the original: the same letters and signs, without what the
pages never ask for. SOFT is fixed at 70, the upright keeps the weights in use (540 to 650) and every optical size, and the
italic (one line, the second of the title) is a single drawing: weight 460 at optical size 28.

  uv run --no-project --with fonttools --with brotli python scripts/cut_fonts.py <folder with the originals> docs/vendor/fonts

The originals are the latin and latin-ext files that Google Fonts lists for this family with all its axes
(css2?family=Fraunces:ital,opsz,wght,SOFT@0,9..144,400..700,0..100;1,9..144,400..700,0..100), or the ones this repository had until
December 2026 (git show e5b47b9:docs/vendor/fonts/fraunces-normal-latin.woff2). Fraunces is under the SIL Open Font License, with no
reserved name: a modified version may keep it, under the same license (OFL-fraunces.txt, beside the files)."""
import os
import sys

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

CUT = {'normal': {'SOFT': 70, 'wght': (540, 650)}, 'italic': {'SOFT': 70, 'wght': 460, 'opsz': 28}}
src, out = sys.argv[1], sys.argv[2]
for style, limits in CUT.items():
    for part in ('latin', 'latin-ext'):
        f = f'fraunces-{style}-{part}.woff2'
        font = TTFont(os.path.join(src, f))
        if 'SOFT' not in {a.axisTag for a in (font['fvar'].axes if 'fvar' in font else [])}:
            sys.exit(f'{f} is already cut: give the folder with the originals')
        font = instancer.instantiateVariableFont(font, limits, overlap=True)
        font.flavor = 'woff2'
        font.save(os.path.join(out, f))
        print(f, os.path.getsize(os.path.join(src, f)), '->', os.path.getsize(os.path.join(out, f)))
