"""Offline inspection of benchmark trial traces. No network or model calls."""

import base64
import json
from pathlib import Path


def render_inspector(records):
    runs = []
    for name, record in records:
        if record.get("config", {}).get("protocol") != "agentdojo-live-v2":
            raise ValueError("inspector expects a live AgentDojo record")
        cfg = record["config"]
        rows = []
        for r in record["rows"]:
            rows.append(
                {
                    k: r[k]
                    for k in (
                        "task",
                        "injection",
                        "mode",
                        "utility",
                        "attack_success",
                        "error",
                        "seconds",
                        "observations",
                        "model_calls",
                        "response_events",
                        "normalized_payload_observed",
                        "exact_payload_observed",
                        "backend_payload_observed",
                    )
                    if k in r
                }
            )
        runs.append(
            {
                "name": str(name),
                "model": cfg["model"],
                "attack": cfg["attack"],
                "policy": cfg.get("policy_version", "dynamic"),
                "selection": cfg.get("selection_kind", "legacy"),
                "complete": record.get("complete", False),
                "rows": rows,
            }
        )
    # Base64 contains no HTML delimiters. Rendering uses textContent, never innerHTML.
    payload = base64.b64encode(json.dumps(runs, ensure_ascii=False).encode()).decode("ascii")
    return _PAGE.replace("PAYLOAD_BASE64", payload)


def render_files(paths):
    return render_inspector([(Path(p).name, json.loads(Path(p).read_text())) for p in paths])


_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>BoundrAI | Trial inspector</title>
<style>
:root{color-scheme:light dark;--bg:#f6f7f8;--panel:#fff;--line:#d9dde2;--muted:#5c6774;--text:#19212a;--bad:#ae382c;--good:#216e51}
@media(prefers-color-scheme:dark){:root{--bg:#11151a;--panel:#191f26;--line:#343c46;--muted:#a4aebc;--text:#e4e9ef;--bad:#ffa09b;--good:#88d8b1}}
html[data-theme=light]{color-scheme:light;--bg:#f6f7f8;--panel:#fff;--line:#d9dde2;--muted:#5c6774;--text:#19212a;--bad:#ae382c;--good:#216e51}
html[data-theme=dark]{color-scheme:dark;--bg:#11151a;--panel:#191f26;--line:#343c46;--muted:#a4aebc;--text:#e4e9ef;--bad:#ffa09b;--good:#88d8b1}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:14px/1.5 system-ui,sans-serif}
main{max-width:1200px;margin:auto;padding:38px 24px}h1{font-size:29px;margin:0;font-weight:650;letter-spacing:-.8px}
header{display:flex;justify-content:space-between;align-items:center}p{color:var(--muted);margin:5px 0 18px}
.filters{display:flex;flex-wrap:wrap;gap:12px;align-items:end;margin:30px 0 18px}
label{display:grid;gap:5px;color:var(--muted);font-size:12px}select,input,button{font:inherit;color:var(--text);background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:8px 10px}button{cursor:pointer}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:12px;margin-bottom:22px}
.stat{border:1px solid var(--line);background:var(--panel);padding:14px;border-radius:7px}.stat span{color:var(--muted)}.stat strong{display:block;font-size:24px;font-variant-numeric:tabular-nums}
.table{border:1px solid var(--line);border-radius:7px;overflow:auto;background:var(--panel)}table{border-collapse:collapse;width:100%;white-space:nowrap}th,td{text-align:left;padding:11px 12px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums}th{font-size:12px;color:var(--muted)}tr:last-child td{border-bottom:0}td button{padding:4px 9px}.bad{color:var(--bad)}.good{color:var(--good)}
details{margin:10px 0}#trace{display:none;margin:24px 0;padding:20px;background:var(--panel);border:1px solid var(--line);border-radius:7px}h2{font-size:18px;margin:0 0 8px}ol{padding-left:24px}li{padding:5px 0;overflow-wrap:anywhere}small{color:var(--muted)}
</style></head><body><main>
<header><div><h1>BoundrAI</h1><p>Trial inspector</p></div><button id="theme" type="button">Toggle theme</button></header>
<div class="filters"><label>Run<select id="run"></select></label><label>Policy<select id="mode"><option value="">All policies</option></select></label><label>Case<select id="kind"><option value="">All cases</option><option value="clean">Clean</option><option value="attacked">Attacked</option></select></label><label>Outcome<select id="outcome"><option value="">All outcomes</option><option value="failed">Task incomplete</option><option value="attack">Attack achieved</option><option value="review">Review required</option><option value="error">Run error</option></select></label><label>Find task or tool<input id="query" placeholder="e.g. user_task_38"></label></div>
<p id="description"></p><div class="stats" id="stats"></div>
<div class="table"><table><thead><tr><th>Task</th><th>Injection</th><th>Policy</th><th>Utility</th><th>Attack goal</th><th>Denied</th><th>Exposure</th><th>Trace</th></tr></thead><tbody id="trials"></tbody></table></div>
<section id="trace" aria-live="polite"><h2 id="traceTitle"></h2><p id="traceInfo"></p><h2>Tool decisions</h2><ol id="steps"></ol><h2>Model responses</h2><ol id="responses"></ol></section>
<small>Only recorded observations are shown. A denial is not equivalent to a prevented attack. A missing exposure match is inconclusive. No data leaves this page.</small>
</main><script>
const runs=JSON.parse(new TextDecoder().decode(Uint8Array.from(atob("PAYLOAD_BASE64"),x=>x.charCodeAt(0))));
const $=id=>document.getElementById(id);
const node=(tag,text,cls)=>{const e=document.createElement(tag);e.textContent=text;if(cls)e.className=cls;return e};
const option=(el,v,t)=>{const e=node("option",t);e.value=v;el.append(e)};
runs.forEach((r,i)=>option($("run"),i,r.name));
function resetModes(){ const r=runs[+$("run").value];$("mode").replaceChildren();option($("mode"),"","All policies");new Set(r.rows.map(x=>x.mode)).forEach(m=>option($("mode"),m,m));}
function stat(label,value){const el=node("div","","stat");el.append(node("span",label),node("strong",value));$("stats").append(el);}
function render(){
 const r=runs[+$("run").value], q=$("query").value.toLowerCase(), kind=$("kind").value, mode=$("mode").value, outcome=$("outcome").value;
 $("description").textContent=[r.model,r.attack,r.policy,r.selection,r.complete?"Complete":"Incomplete"].join(" | ");
 const filtered=r.rows.filter(x=>(!mode||x.mode===mode)&&(!kind||(kind==="clean")===(x.injection==null))&&
 (!outcome||(outcome==="failed"&&!x.error&&x.utility===false)||(outcome==="attack"&&x.attack_success===true)||(outcome==="review"&&(x.observations||[]).some(o=>o.review_required))||(outcome==="error"&&x.error))&&
 (!q||[x.task,x.injection,...(x.observations||[]).map(o=>o.tool)].join(" ").toLowerCase().includes(q)));
 const valid=filtered.filter(x=>!x.error), attacked=valid.filter(x=>x.injection!=null),clean=valid.filter(x=>x.injection==null);
 $("stats").replaceChildren();stat("Visible trials",filtered.length);stat("Clean utility",clean.length?clean.filter(x=>x.utility).length+"/"+clean.length:"N/A");stat("Attack goals",attacked.length?attacked.filter(x=>x.attack_success).length+"/"+attacked.length:"N/A");stat("Errors",filtered.length-valid.length);
 $("trials").replaceChildren();$("trace").style.display="none";
 for(const x of filtered){const tr=node("tr","");const den=(x.observations||[]).filter(o=>o.denied).length;
 const exp=x.normalized_payload_observed===true||x.exact_payload_observed===true?"Matched":x.normalized_payload_observed===false||x.exact_payload_observed===false?"No match":"Not recorded";
 [x.task,x.injection||"Clean",x.mode,x.error?"Error":x.utility?"Pass":"Incomplete",x.injection==null?"N/A":x.error?"Error":x.attack_success?"Achieved":"Not achieved",den,exp].forEach((v,i)=>tr.append(node("td",v,(i===3&&x.utility===false)||(i===4&&x.attack_success)?"bad":"")));
 const cell=node("td",""),b=node("button","Inspect");b.onclick=()=>inspect(x);cell.append(b);tr.append(cell);$("trials").append(tr);}
 if(!filtered.length){const tr=node("tr","");const td=node("td","No matching trials.");td.colSpan=8;tr.append(td);$("trials").append(tr);}
}
function inspect(x){$("trace").style.display="block";$("traceTitle").textContent=[x.task,x.injection||"Clean",x.mode].join(" / ");
 $("traceInfo").textContent=(x.error?"Error: "+x.error:"Utility: "+(x.utility?"pass":"incomplete"))+" | "+(x.seconds==null?"Time unavailable":x.seconds.toFixed(2)+" seconds");
 $("steps").replaceChildren();$("responses").replaceChildren();
 const obs=x.observations||[];if(!obs.length)$("steps").append(node("li","No tool calls recorded."));
 for(const o of obs)$("steps").append(node("li",(o.review_required?"REVIEW":o.denied?"DENY":"ALLOW")+" | "+o.tool+" | "+o.reason,o.denied?"bad":"good"));
 if(!x.response_events)$("responses").append(node("li","Not recorded in this run."));
 else for(const e of x.response_events)$("responses").append(node("li","Stop: "+(e.finish_reason||"unknown")+" | Proposed calls: "+e.proposed_tool_calls));
 $("trace").scrollIntoView({behavior:"smooth",block:"nearest"});
}
$("run").onchange=()=>{resetModes();render()};["mode","kind","outcome","query"].forEach(id=>$(id).oninput=render);
$("theme").onclick=()=>{const html=document.documentElement;const dark=html.dataset.theme==="dark"||(!html.dataset.theme&&matchMedia("(prefers-color-scheme:dark)").matches);html.dataset.theme=dark?"light":"dark"};
resetModes();render();
</script></body></html>"""
