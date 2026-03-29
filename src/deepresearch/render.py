from __future__ import annotations

from .schemas import ResearchReport


def render_report_markdown(report: ResearchReport) -> str:
    lines = [
        "# Deep Research Report",
        "",
        "## Question",
        report.question,
        "",
        "## Executive Summary",
        report.synthesis.executive_summary,
        "",
        "## Answer",
        report.synthesis.answer_markdown,
        "",
        "## Key Findings",
    ]
    for finding in report.synthesis.key_findings:
        citations = " ".join(f"[{value}]" for value in finding.citations)
        lines.append(f"- {finding.statement} {citations}".rstrip())

    lines.append("")
    lines.append("## Conflicts And Reconciliation")
    if report.synthesis.conflicts:
        for conflict in report.synthesis.conflicts:
            citations = " ".join(f"[{value}]" for value in conflict.citations)
            lines.append(f"- {conflict.topic}: {conflict.description} {citations}".rstrip())
            lines.append(f"  Likely explanation: {conflict.likely_explanation}")
    else:
        lines.append("- No material conflicts were identified across the selected sources.")

    lines.append("")
    lines.append("## Uncertainty")
    if report.synthesis.uncertainty:
        for item in report.synthesis.uncertainty:
            citations = " ".join(f"[{value}]" for value in item.citations)
            lines.append(f"- {item.issue}: {item.impact} {citations}".rstrip())
    else:
        lines.append("- No major unresolved uncertainties were flagged.")

    lines.append("")
    lines.append("## Sources")
    for source in report.sources:
        lines.append(f"- [{source.source_id}] {source.title} ({source.domain}) - {source.url}")
    return "\n".join(lines)

