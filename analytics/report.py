"""Server-side PDF report for the overview page: KPI block, revenue chart
(matplotlib, Freight Manifest palette) and the delay-vs-score finding.
reportlab only — no browser dependency."""

from io import BytesIO

from analytics import services

MIST = "#F2F4F3"
INK = "#16232B"
TEAL = "#0E7C7B"
SIGNAL = "#FF6B2C"
DOCK = "#C9D2D0"
PAPER = "#FFFFFF"


def _fmt_delta(value):
    if value is None:
        return "—"
    return f"{'+' if value >= 0 else '−'}{abs(value):.1f}%"


def _revenue_png(timeseries):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    daily = timeseries["daily"]
    revenue = [d["revenue"] for d in daily]
    ma = [d["revenue_ma7"] for d in daily]
    dates = [d["date"] for d in daily]

    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    fig.patch.set_facecolor(PAPER)
    ax.set_facecolor(PAPER)
    ax.plot(range(len(revenue)), revenue, color=INK, linewidth=0.8, label="Daily revenue")
    ax.plot(range(len(ma)), ma, color=TEAL, linewidth=2.0, label="7-day moving average")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color(DOCK)
    ax.tick_params(colors=INK, labelsize=7)
    ax.grid(color=DOCK, linewidth=0.5, alpha=0.6)
    ax.legend(frameon=False, fontsize=7)

    step = max(1, len(dates) // 8)
    ticks = list(range(0, len(dates), step))
    ax.set_xticks(ticks)
    ax.set_xticklabels([dates[i] for i in ticks], rotation=45, ha="right")
    fig.tight_layout()

    out = BytesIO()
    fig.savefig(out, format="png")
    plt.close(fig)
    return out.getvalue()


def build_overview_pdf(filters):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        Image,
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    styles = getSampleStyleSheet()
    kpi = services.kpi_summary(**filters)
    timeseries = services.revenue_timeseries(**filters)
    finding = services.delay_vs_score(**filters)["finding"]

    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, title="ShopSight AI — Overview report",
        leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
    )
    story = [
        Paragraph("ShopSight AI — Overview report", styles["Title"]),
        Paragraph(
            f"Range {filters['start']} to {filters['end']}"
            f"{'  ·  state ' + filters['state'] if filters['state'] else ''}"
            f"{'  ·  category ' + filters['category'] if filters['category'] else ''}",
            styles["Normal"],
        ),
        Spacer(1, 0.5 * cm),
    ]

    rows = [
        ["Metric", "Value", "vs previous period"],
        ["Revenue", f"R$ {kpi['revenue']['value']:,.0f}", _fmt_delta(kpi["revenue"]["delta_pct"])],
        ["Orders", f"{kpi['orders']['value']:,}", _fmt_delta(kpi["orders"]["delta_pct"])],
        ["AOV", f"R$ {kpi['aov']['value']:,.2f}", _fmt_delta(kpi["aov"]["delta_pct"])],
        [
            "Unique customers",
            f"{kpi['unique_customers']['value']:,}",
            _fmt_delta(kpi["unique_customers"]["delta_pct"]),
        ],
    ]
    table = Table(rows, colWidths=[6 * cm, 5 * cm, 5 * cm])
    table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor(TEAL)),
                ("LINEBELOW", (0, 0), (-1, 0), 0.75, colors.HexColor(DOCK)),
                ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor(DOCK)),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 0.6 * cm))
    story.append(Image(BytesIO(_revenue_png(timeseries)), width=16 * cm, height=7.2 * cm))
    story.append(Spacer(1, 0.6 * cm))
    story.append(Paragraph("Headline insight", styles["Heading3"]))
    story.append(Paragraph(finding, styles["Normal"]))

    doc.build(story)
    return buf.getvalue()
