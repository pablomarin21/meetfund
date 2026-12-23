"""Recaps of a whole month: "The October 2026 US Venture Capital Funding Report", out on 4 November.

Their rounds were announced weeks before, and most are already in the data from another report. build.py matches them by month instead of by
the date the recap came out; a round nobody else reported is dated the last day of that month.
"""
import datetime, re

MONTHS = 'January February March April May June July August September October November December'.split()
_MO = '(' + '|'.join(MONTHS) + r') (20\d\d)'
RECAP = re.compile(rf'\b{_MO}\b.*\bfunding report|\bfunding rounds of {_MO}\b', re.I)


def month(title):
    """(first day, last day) of the month a recap covers, or None for any other article (a daily or weekly list has no month and year)."""
    m = RECAP.search(title)
    if not m:
        return None
    mo, y = MONTHS.index((m.group(1) or m.group(3)).capitalize()) + 1, int(m.group(2) or m.group(4))
    first = datetime.date(y, mo, 1)
    return first, (first + datetime.timedelta(days=32)).replace(day=1) - datetime.timedelta(days=1)
