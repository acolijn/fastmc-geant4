import json, subprocess, sys
from pathlib import Path
P = Path("/data/xenon/acolijn/fastmc/production")
state = json.loads((P / "state.json").read_text()) if (P / "state.json").exists() else {"submitted": {}, "refused": {}}
names = {v: k for k, v in state["submitted"].items()}
names.update({"000010": "C0 kernel neutrons 10 MeV cryostat", "000017": "A1 plain", "000018": "A3 plain", "000019": "B1 plain"})
rows = json.loads(subprocess.run([sys.executable, "bin/fmc", "--runs", "/data/xenon/acolijn/fastmc/runs", "--store", "stbc", "list"], capture_output=True, text=True).stdout)
want = sys.argv[1:]
done = True
for row in sorted(rows, key=lambda r: r["number"]):
    if row["number"] in names:
        print(row["number"], row["state"], "%s/%s jobs" % (row.get("jobs_done"), row.get("jobs")), names[row["number"]], row.get("rate"))
for w in want:
    number = w if w.isdigit() else state["submitted"].get(w)
    row = [r for r in rows if r["number"] == number]
    if not row or row[0]["state"] in ("queued", "starting", "running", "merging"):
        done = False
print("refused", state.get("refused"))
print("READY" if done else "WAIT")
print(open(P / "feeder.log").read()[-600:])
