# Writes 01_plan/claude_heartbeat.json every 5 min: shows whether Claude's overnight workflow is still progressing.
# Pure file inspection, no network. Runs up to 10 hours.
import json, os, time, datetime
WF = r"C:\Users\chris\.claude\projects\C--Users-chris-Desktop-hackathon\431373ce-b38f-45fa-9d3b-97828ed7b1a9\subagents\workflows\wf_1d7379b2-688"
OUT = r"C:\Users\chris\Desktop\hackathon\01_plan\claude_heartbeat.json"
LABELS = ["A:soundkey","A:backend","A:sim","A:bridge","A:web-design-demo","B:firmware","B:esp32-velxio","integrate","review:contract","review:security","fix","ship"]
end = time.time() + 10*3600
while time.time() < end:
    newest = 0.0
    try:
        for f in os.listdir(WF):
            p = os.path.join(WF, f)
            if os.path.isfile(p): newest = max(newest, os.path.getmtime(p))
    except Exception:
        pass
    started, finished = [], []
    order = []
    try:
        for line in open(os.path.join(WF, "journal.jsonl"), encoding="utf-8"):
            d = json.loads(line)
            if d.get("type") == "started": order.append(d.get("label",""))
            if d.get("type") == "result": finished.append(d.get("label") or "?")
        started = order
    except Exception:
        pass
    done = os.path.exists(r"C:\Users\chris\Desktop\hackathon\MORNING_REPORT.md")
    age_min = round((time.time() - newest) / 60, 1) if newest else None
    hb = {
        "written_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "workflow_last_activity": datetime.datetime.fromtimestamp(newest).strftime("%Y-%m-%d %H:%M:%S") if newest else None,
        "minutes_since_workflow_activity": age_min,
        "agents_started_in_order": started,
        "result_events": len(finished),
        "all_task_labels_in_order": LABELS,
        "morning_report_exists": done,
        "verdict": ("DONE" if done else ("STALLED_TAKE_OVER" if (age_min is not None and age_min >= 30) else "CLAUDE_WORKING")),
    }
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(hb, f, indent=1)
    os.replace(tmp, OUT)
    time.sleep(300)
