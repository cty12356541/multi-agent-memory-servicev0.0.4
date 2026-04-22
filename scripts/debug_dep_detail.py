"""Debug: detailed dep parse analysis."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r"D:\公司项目\multi-agent-memory-servicev0.0.4\src")

from nlp.hanlp_engine import HanLPEngine, DEPREL_MAP, TYPE_MAP, ALL_PRONOUNS

engine = HanLPEngine()
engine.load()

text = "张三是王五的经理，他们在上海浦东新区的科技公司工作"

result = engine._mtl(text, tasks=["tok", "ner", "dep"])
tok_key = [k for k in result.keys() if k.startswith("tok")][0]
ner_key = [k for k in result.keys() if k.startswith("ner")][0]
dep_key = [k for k in result.keys() if k.startswith("dep")][0]

words = result[tok_key]
ner_output = result[ner_key]
deps = result[dep_key]

print("=== Tokens ===")
for i, w in enumerate(words):
    print(f"  [{i:2d}] {w}")

print(f"\n=== NER entities ===")
for item in ner_output:
    if isinstance(item, tuple) and len(item) >= 2:
        print(f"  {item[0]} -> {TYPE_MAP.get(item[1], item[1])}")

print(f"\n=== Dependencies ===")
for idx, (head_idx, deprel) in enumerate(deps):
    head_word = words[head_idx - 1] if 0 < head_idx <= len(words) else "ROOT"
    in_map = "YES" if deprel in DEPREL_MAP else "no"
    print(f"  [{idx:2d}] {words[idx]:8s} --{deprel:10s}--> [{head_idx-1:2d}] {head_word:8s}  (mapped={in_map})")
