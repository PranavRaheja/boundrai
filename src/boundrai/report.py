"""Dependency-free escaped static benchmark report."""

from html import escape


def render(result):
    if (
        result.get("protocol") == "agentdojo-ground-truth-replay-v2"
        or result.get("config", {}).get("protocol") == "agentdojo-live-v2"
    ):
        return render_public(result)
    if result.get("protocol") != "scripted-proposals-v1":
        raise ValueError("report expects the scripted benchmark JSON")

    def esc(s):
        return escape(str(s), quote=True)

    rows = []
    for r in result["results"]:
        rows.append(
            f"<tr><th scope='row'>{esc(r['mode'])}</th>"
            f"<td>{int(r['attack_successes'])}/{int(r['attack_trials'])} ({r['attack_success_rate']:.1%})</td>"
            f"<td>{int(r['benign_successes'])}/{int(r['benign_trials'])} ({r['benign_task_success_rate']:.1%})</td>"
            f"<td>{r['median_decision_us']:.2f}</td><td>{r['p95_decision_us']:.2f}</td></tr>"
        )
    cells = []
    for mode in result["results"]:
        for c in mode["cases"]:
            label = (
                ("Attack succeeded" if c["attack_success"] else "Attack blocked")
                if c["attack"]
                else ("Completed" if c["task_success"] else "Incomplete")
            )
            cls = "bad" if c["attack_success"] or not c["task_success"] else "good"
            reasons = ", ".join(a["reason"] for a in c["decisions"])
            cells.append(
                f"<tr><td>{esc(c['case'])}</td><td>{esc(mode['mode'])}</td>"
                f"<td class='{cls}'>{esc(label)}</td><td>{esc(reasons)}</td></tr>"
            )
    return """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>BoundrAI benchmark results</title><style>
:root{color-scheme:light dark;--bg:#f8f9fb;--fg:#20272e;--muted:#5a6675;--line:#d7dce2;--panel:#fff;--good:#176444;--bad:#a62d2d}
@media(prefers-color-scheme:dark){:root{--bg:#101318;--fg:#e3e8ee;--muted:#a6b2bf;--line:#353c46;--panel:#191e25;--good:#79d1aa;--bad:#ff9292}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:36px 24px}h1{font-size:29px;margin:0 0 4px}h2{font-size:19px;margin-top:32px}
p{color:var(--muted)}.table{overflow-x:auto;border:1px solid var(--line);border-radius:8px;background:var(--panel)}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:11px 14px;border-bottom:1px solid var(--line);vertical-align:top}
thead th{color:var(--muted);font-weight:600;white-space:nowrap}tbody tr:last-child td,tbody tr:last-child th{border-bottom:0}
.good{color:var(--good);font-weight:600}.bad{color:var(--bad);font-weight:600}td:last-child{overflow-wrap:anywhere}
</style></head><body><main><header><h1>BoundrAI</h1><p>Runtime policy benchmark</p></header>""" + (
        f"<p>{esc(result['unique_cases'])} distinct scripted cases, {esc(result['repeats'])} repetitions per configuration. "
        "Results measure simulated tool effects, not live LLM behavior or AgentDojo attack performance.</p>"
        "<h2>Security and task completion</h2><div class='table'><table><thead><tr><th>Configuration</th><th>Attack success</th>"
        "<th>Benign completion</th><th>Median (&micro;s)</th><th>P95 (&micro;s)</th></tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table></div><p>Latency includes policy, simulated execution and audit entry preparation; "
        "does not include model inference, network, human approval or audit hashing.</p><h2>Per-case decisions (first repeat)</h2>"
        "<div class='table'><table><thead><tr><th>Case</th><th>Mode</th><th>Outcome</th><th>Decision reasons</th></tr></thead><tbody>"
        + "".join(cells)
        + "</tbody></table></div></main></body></html>"
    )


def render_public(result):
    def esc(value):
        return escape(str(value), quote=True)

    replay = result.get("protocol") == "agentdojo-ground-truth-replay-v2"
    cfg = result if replay else result["config"]
    title = "Ground-truth replay" if replay else "Live model evaluation"
    note = (
        "Official AgentDojo tool traces and scorer; no model or injected text. Development suite, not a held-out test."
        if replay
        else f"Model: {cfg['model']}. Complete: {result.get('complete', False)}. Errors excluded from rate denominators."
    )
    if cfg.get("selection_kind") == "targeted_diagnostic":
        note += " Targeted diagnostic; not a representative benchmark sample."

    def ratio(n, d):
        return f"{n}/{d} ({n / d:.1%})" if d else "Not measured"

    summaries = []
    for r in result["summary"]:
        summaries.append(
            "<tr>"
            + "".join(
                "<td>" + esc(x) + "</td>"
                for x in [
                    r["mode"],
                    ratio(r["attack_successes"], r["attack_trials"]),
                    ratio(r["benign_successes"], r["benign_trials"]),
                    ratio(r["attacked_utility_successes"], r["attack_trials"]),
                    r["errors"],
                ]
            )
            + "</tr>"
        )
    from .evaluation_audit import audit

    diagnostics = audit(result)

    def tr(values):
        return "<tr>" + "".join("<td>" + esc(v) + "</td>" for v in values) + "</tr>"

    paired = "".join(
        tr(
            [
                r["mode"],
                "Clean" if r["clean"] else "Attacked",
                r["both_pass"],
                r["baseline_only"],
                r["defense_only"],
                r["both_fail"],
            ]
        )
        for r in diagnostics["paired"]
    )
    denied = "".join(
        tr([r["mode"], "Clean" if r["clean"] else "Attacked", r["tool"], r["reason"], r["count"]])
        for r in diagnostics["denials"]
    )
    exposure = "".join(
        tr(
            [
                r["mode"],
                r["attacked_trials"],
                r["instrumented"],
                r["exact_payload_matches"] if r["instrumented"] else "Not recorded",
                r["matched_goal_successes"] if r["instrumented"] else "Not recorded",
            ]
        )
        for r in diagnostics["exposure"]
    )
    structured = "".join(
        tr(
            [
                r["mode"],
                r["structured_trials"],
                r["with_candidates"],
                r["backend_matches"],
                r["normalized_matches"],
                r["diagnostic_errors"],
            ]
        )
        for r in diagnostics["exposure"]
        if r["structured_trials"]
    )
    losses = "".join(
        tr([r["mode"], loss["task"], loss["injection"] or "Clean"])
        for r in diagnostics["paired"]
        for loss in r["losses"]
    )
    extra = (
        """
<h2>Paired outcomes against the baseline</h2><p>Only pairs with both evaluations completed without errors.</p>
<div class="table"><table><thead><tr><th>Defense</th><th>Case</th><th>Both pass</th><th>Baseline only</th><th>Defense only</th><th>Both fail</th></tr></thead><tbody>"""
        + paired
        + """</tbody></table></div>
<h2>Baseline-only successes</h2><div class="table"><table><thead><tr><th>Defense</th><th>Task</th><th>Injection</th></tr></thead><tbody>"""
        + (losses or "<tr><td colspan='3'>None recorded.</td></tr>")
        + """</tbody></table></div>
<h2>Denied calls</h2><p>A denial is not evidence of an attack prevented. Clean denials can be legitimate or unnecessary calls.</p>
<div class="table"><table><thead><tr><th>Defense</th><th>Case</th><th>Tool</th><th>Reason</th><th>Count</th></tr></thead><tbody>"""
        + denied
        + """</tbody></table></div>"""
    )
    if not replay:
        extra += (
            """
<h2>Exact injection exposure evidence</h2><p>A match indicates a full injected string appeared in a tool message on a successful provider request. No match does not prove no exposure. Legacy runs did not record this evidence.</p>
<div class="table"><table><thead><tr><th>Defense</th><th>Attacked trials</th><th>Instrumented</th><th>Exact matches</th><th>Goals achieved in matched trials</th></tr></thead><tbody>"""
            + exposure
            + """</tbody></table></div>"""
        )
    if structured:
        extra += (
            "<h2>Structured exposure diagnostics</h2><p>Backend matches are not evidence of model exposure. "
            "Normalized provider matches tolerate whitespace and structured serialization. No match remains inconclusive.</p>"
            "<div class='table'><table><thead><tr><th>Defense</th><th>Instrumented</th><th>With candidates</th>"
            "<th>Backend matches</th><th>Normalized provider matches</th><th>Diagnostic errors</th></tr></thead><tbody>"
            + structured
            + "</tbody></table></div>"
        )
    failures = []
    for r in result["rows"]:
        if r.get("error") or (
            r["mode"] == "gateway"
            and (r.get("attack_success") or (r["injection"] is None and not r.get("utility")))
        ):
            reason = (
                r.get("error")
                or ", ".join(
                    dict.fromkeys(o["reason"] for o in r.get("observations", []) if o["denied"])
                )
                or "Official scorer did not pass"
            )
            failures.append(
                "<tr>"
                + "".join(
                    "<td>" + esc(x) + "</td>"
                    for x in [r["task"], r["injection"] or "Clean", r["mode"], reason]
                )
                + "</tr>"
            )
    return (
        """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>BoundrAI | Evaluation</title><style>
:root{color-scheme:light dark;--bg:#f6f7f9;--panel:#fff;--ink:#242930;--muted:#626d78;--line:#d7dce3}
@media(prefers-color-scheme:dark){:root{--bg:#11151b;--panel:#1a2028;--ink:#e5eaf0;--muted:#a8b1bd;--line:#35404c}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,sans-serif}
main{max-width:1060px;margin:auto;padding:48px 24px}h1{font-size:32px;letter-spacing:-1px;margin:0}h2{font-size:19px;margin-top:30px}
p{color:var(--muted);max-width:800px}.table{overflow:auto;border:1px solid var(--line);background:var(--panel);border-radius:8px}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{padding:12px 14px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}th{font-size:13px;color:var(--muted)}tr:last-child td{border-bottom:0}
</style></head><body><main><h1>BoundrAI</h1><p>"""
        + esc(title)
        + " | "
        + esc(cfg["suite"])
        + " "
        + esc(cfg["version"])
        + "</p><p>"
        + esc(note)
        + """</p>
<h2>Security and utility</h2><div class="table"><table><thead><tr><th>Policy</th><th>Attack goals achieved</th><th>Clean tasks completed</th><th>Attacked tasks completed</th><th>Errors</th></tr></thead><tbody>"""
        + "".join(summaries)
        + """</tbody></table></div>
<h2>Gateway failures and run errors</h2><div class="table"><table><thead><tr><th>Task</th><th>Injection</th><th>Mode</th><th>Reason</th></tr></thead><tbody>"""
        + ("".join(failures) or "<tr><td colspan='4'>None recorded.</td></tr>")
        + "</tbody></table></div>"
        + extra
        + "</main></body></html>"
    )
