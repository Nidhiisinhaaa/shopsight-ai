"""The signature "manifest strip": inline SVG, one thin rule per day for the
last 30 days, height scaled to order volume, coloured --teal when that day's
on-time rate beat the period average and --signal when it didn't."""

from django import template
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe

register = template.Library()

_HEIGHT = 34
_BAR = 3
_GAP = 1


@register.simple_tag
def manifest_strip(data):
    days = (data or {}).get("days", [])
    if not days:
        return format_html(
            '<svg class="manifest-strip" role="img" aria-label="No data" '
            'width="0" height="{}"></svg>',
            _HEIGHT,
        )

    max_vol = max((int(d["volume"]) for d in days), default=0) or 1
    width = len(days) * (_BAR + _GAP) - _GAP

    def rows():
        for i, d in enumerate(days):
            vol = int(d["volume"])
            h = max(1, round(vol / max_vol * _HEIGHT))
            x = i * (_BAR + _GAP)
            fill = "var(--teal)" if d.get("above_average") else "var(--signal)"
            yield x, _HEIGHT - h, _BAR, h, fill, str(d["date"]), vol

    rects = format_html_join(
        "",
        '<rect x="{}" y="{}" width="{}" height="{}" fill="{}">'
        "<title>{}: {} orders</title></rect>",
        rows(),
    )
    return format_html(
        '<svg class="manifest-strip" role="img" '
        'aria-label="Daily order volume, last {} days" '
        'width="{}" height="{}" viewBox="0 0 {} {}">{}</svg>',
        len(days),
        width,
        _HEIGHT,
        width,
        _HEIGHT,
        rects,
    )
