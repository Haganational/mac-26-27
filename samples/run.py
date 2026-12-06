"""Draft reports for the saved sheets with the current STYLE; write samples/out.md. Sample branch only."""
import json, sys
sys.path.insert(0, ".")
from mac import report

out = []
for sh in json.load(open("samples/sheets.json")):
    r = report.draft(sh)
    out.append(f"## {sh['away']['name']} at {sh['home']['name']}\n")
    out.append(("# " + r["headline"] + "\n\n" + "\n\n".join(r["paragraphs"])) if r else "REJECTED (see log)")
    out.append("\n\n---\n")
open("samples/out.md", "w").write("\n".join(out))
print(open("samples/out.md").read())
