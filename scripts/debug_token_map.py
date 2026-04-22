"""Debug: check token_entity_map."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r"D:\公司项目\multi-agent-memory-servicev0.0.4\src")

from nlp.hanlp_engine import HanLPEngine, DEPREL_MAP, TYPE_MAP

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

entity_list = []
for item in ner_output:
    if isinstance(item, tuple) and len(item) >= 2:
        entity_list.append(item[0])

print("Entities:", entity_list)
print("\nToken-entity mapping:")
for i, w in enumerate(words):
    mapped = None
    for ent in entity_list:
        if w == ent or (w in ent and ent.startswith(w)):
            mapped = ent
            break
        if ent in w:
            mapped = ent
            break
    print(f"  [{i:2d}] '{w}' -> {mapped}")

print("\nParent map:")
parent_map = {}
for idx, (head_idx, _deprel) in enumerate(deps):
    if head_idx > 0:
        parent_map[idx] = head_idx - 1
        
for idx in range(len(words)):
    parent = parent_map.get(idx, None)
    parent_word = words[parent] if parent is not None else "ROOT"
    print(f"  [{idx:2d}] {words[idx]} -> parent [{parent}] {parent_word}")
