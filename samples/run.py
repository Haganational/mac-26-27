"""Draft reports for the saved sheets with the current STYLE; write samples/out.md. Sample branch only."""
import json, sys
sys.path.insert(0, ".")
from mac import report

out = []
notes = []
_ns = report.note_status
report.note_status = lambda label, msg: (notes.append(msg), _ns(label, msg))
import os
for w in ("haiku", "sonnet"):
  os.environ["REPORT_WRITER"] = w
  for sh in json.load(open("samples/sheets.json")):
    r = report.draft(sh)
    out.append(f"## [{w}] {sh['away']['name']} at {sh['home']['name']}\n")
    out.append(("# " + r["headline"] + "\n\n" + "\n\n".join(r["paragraphs"])) if r else "REJECTED: " + (notes[-1] if notes else "?"))
    out.append("\n\n---\n")
open("samples/out.md", "w").write("\n".join(out))
print(open("samples/out.md").read())
