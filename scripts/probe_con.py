"""Probe CON output more deeply."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r"D:\公司项目\multi-agent-memory-servicev0.0.4\src")

import hanlp
import hanlp.pretrained

model = hanlp.load(hanlp.pretrained.mtl.CLOSE_TOK_POS_NER_SRL_DEP_SDP_CON_ELECTRA_SMALL_ZH)

text = "张三是王五的经理，他在上海的公司工作。王五昨天告诉张三他要加班。"

result = model(text, tasks=["tok", "con"])
con_key = [k for k in result.keys() if k.startswith("con")][0]
con = result[con_key]

print(f"CON type: {type(con).__name__}")
print(f"CON repr: {repr(con)[:3000]}")

# Check if it's a coreference chain or constituency tree
if hasattr(con, 'label'):
    print(f"\nLabel: {con.label()}")
    print(f"Leaves: {list(con.leaves())[:20]}")

# Try explicit coref task
try:
    result2 = model(text, tasks="con")
    con2_key = [k for k in result2.keys() if k.startswith("con")][0]
    con2 = result2[con2_key]
    print(f"\nCON standalone type: {type(con2).__name__}")
    print(f"CON standalone: {repr(con2)[:2000]}")
except Exception as e:
    print(f"CON standalone failed: {e}")
