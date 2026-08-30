"""Shared helpers for load_olist and seed_demo."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django.utils import timezone

SAO_PAULO = ZoneInfo("America/Sao_Paulo")
_TS_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d")


def parse_ts(value):
    """Parse an Olist naive timestamp string, localized to America/Sao_Paulo.

    Returns None for blank / unparseable values.
    """
    if not value:
        return None
    value = value.strip()
    if not value or value.lower() in {"na", "nan", "null"}:
        return None
    for fmt in _TS_FORMATS:
        try:
            return timezone.make_aware(datetime.strptime(value, fmt), SAO_PAULO)
        except ValueError:
            continue
    return None


def hexid(rng):
    """A 32-char hex id from a seeded RNG (deterministic, Olist-shaped)."""
    return "%032x" % rng.getrandbits(128)


class Progress:
    """Minimal in-place counter — no external progress-bar dependency."""

    def __init__(self, command, label, every=5000):
        self.command = command
        self.label = label
        self.every = every
        self.n = 0

    def tick(self, k=1):
        self.n += k
        if self.n % self.every == 0:
            self.command.stdout.write(f"\r  {self.label}: {self.n:,}", ending="")

    def done(self):
        self.command.stdout.write(f"\r  {self.label}: {self.n:,}")


class Summary:
    """Accumulates and renders the per-file load report."""

    COLS = ("File", "Read", "Loaded", "Skipped", "Reason")

    def __init__(self):
        self.rows = []

    def add(self, file, read, loaded, skipped, reason="-"):
        self.rows.append(
            (str(file), str(read), str(loaded), str(skipped), str(reason))
        )

    def render(self):
        rows = [self.COLS, *self.rows]
        widths = [max(len(r[i]) for r in rows) for i in range(5)]

        def fmt(r):
            return "  ".join(
                r[i].ljust(widths[i]) if i in (0, 4) else r[i].rjust(widths[i])
                for i in range(5)
            )

        sep = "  ".join("-" * w for w in widths)
        return "\n".join([fmt(self.COLS), sep, *(fmt(r) for r in self.rows)])
