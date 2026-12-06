import json, sys
sys.path.insert(0, ".")
import anthropic
from mac import report
sh = json.load(open("samples/sheets.json"))[0]
r = anthropic.Anthropic().messages.create(model="claude-haiku-5-5", max_tokens=4000, system=report.STYLE,
        output_config={"effort": "medium"},
        messages=[{"role": "user", "content": "Fact sheet:\n" + json.dumps(sh, indent=1, ensure_ascii=False)}])
print("STOP", r.stop_reason, r.usage, [b.type for b in r.content])
print("".join(getattr(b, "text", "") for b in r.content)[:3000])
