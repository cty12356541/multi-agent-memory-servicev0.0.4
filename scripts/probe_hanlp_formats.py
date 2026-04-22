"""Probe HanLP SRL/SDP/CON output formats."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r"D:\公司项目\multi-agent-memory-servicev0.0.4\src")

import hanlp
import hanlp.pretrained

model = hanlp.load(hanlp.pretrained.mtl.CLOSE_TOK_POS_NER_SRL_DEP_SDP_CON_ELECTRA_SMALL_ZH)

text = "张三是王五的经理，他们在上海浦东新区的科技公司工作"

# Full multitask
result = model(text, tasks=["tok", "pos", "ner", "srl", "dep", "sdp", "con"])

print("=== Keys ===")
for k in result.keys():
    print(f"  {k}: type={type(result[k]).__name__}")

print("\n=== SRL output ===")
srl_key = [k for k in result.keys() if k.startswith("srl")][0]
srl = result[srl_key]
print(f"  type: {type(srl).__name__}")
print(f"  repr: {repr(srl)[:2000]}")

print("\n=== SDP output ===")
sdp_key = [k for k in result.keys() if k.startswith("sdp")][0]
sdp = result[sdp_key]
print(f"  type: {type(sdp).__name__}")
print(f"  repr: {repr(sdp)[:2000]}")

print("\n=== CON output ===")
con_key = [k for k in result.keys() if k.startswith("con")][0]
con = result[con_key]
print(f"  type: {type(con).__name__}")
print(f"  repr: {repr(con)[:2000]}")
