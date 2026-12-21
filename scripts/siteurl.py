"""The site's address as build.py sets it (DOMAIN, else the GitHub Pages address), for the scripts that need it.
build.py is not imported (that would build the site): its two settings are read from the file."""
import os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def site():
    src = open(os.path.join(ROOT, 'build.py')).read()
    dom = re.search(r"^DOMAIN = '([^']*)'", src, re.M).group(1).strip().strip('/')
    return f'https://{dom}/' if dom else re.search(r"^PAGES = '([^']+)'", src, re.M).group(1)
