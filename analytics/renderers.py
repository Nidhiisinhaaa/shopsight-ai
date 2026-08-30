"""A generic CSV renderer: `?format=csv` on any API endpoint exports the
tabular data behind it as an attachment."""

import csv
import io

from rest_framework.renderers import BaseRenderer

# Which list inside `data` to export, when several are present.
_PREFERRED_KEYS = (
    "forecast", "daily", "results", "buckets", "days", "scores",
    "clusters", "cohorts", "states", "categories", "segments",
)


def _flatten(row):
    flat = {}
    for key, value in row.items():
        if isinstance(value, dict):
            for sub, subval in value.items():
                flat[f"{key}.{sub}"] = subval
        elif isinstance(value, (list, tuple)):
            flat[key] = ";".join(str(v) for v in value)
        else:
            flat[key] = value
    return flat


def _pick_rows(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return [{"value": payload}]
    for key in _PREFERRED_KEYS:
        value = payload.get(key)
        if isinstance(value, list) and value:
            return value
    for value in payload.values():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            return value
    return [payload]  # dict of scalars -> a single row


class FlatCSVRenderer(BaseRenderer):
    media_type = "text/csv"
    format = "csv"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        renderer_context = renderer_context or {}
        payload = data.get("data", data) if isinstance(data, dict) else data
        rows = [_flatten(r if isinstance(r, dict) else {"value": r}) for r in _pick_rows(payload)]

        columns = []
        for row in rows:
            for col in row:
                if col not in columns:
                    columns.append(col)

        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

        response = renderer_context.get("response")
        request = renderer_context.get("request")
        if response is not None:
            name = "export"
            if request is not None:
                name = request.path.strip("/").replace("/", "_") or name
            response["Content-Disposition"] = f'attachment; filename="{name}.csv"'
        return out.getvalue().encode(self.charset)
