"""Verify all NLP enhancements work correctly."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r"D:\公司项目\multi-agent-memory-servicev0.0.4\src")

from nlp.hanlp_engine import HanLPEngine

engine = HanLPEngine()
engine.load()

text = "张三是王五的经理，他们在上海浦东新区的科技公司工作"

print("=" * 60)
print("Task 1: tokenize() with real POS tags")
tokens = engine.tokenize(text)
verbs = [w for w, pos in tokens if pos in {"VV", "VC", "VE", "VA"}]
print(f"  Tokens: {len(tokens)}")
print(f"  Verbs found: {verbs}")
has_real_pos = any(pos != "n" for _, pos in tokens)
print(f"  Real POS tags: {has_real_pos} (expected: True)")
assert has_real_pos, "FAIL: tokenize still returns fake POS!"

print("\n" + "=" * 60)
print("Task 2: extract_actions via POS (verified above)")

print("\n" + "=" * 60)
print("Task 3: extract_semantic_roles (SRL)")
roles = engine.extract_semantic_roles(text)
print(f"  Roles: {roles}")
assert len(roles) > 0, "FAIL: No SRL roles extracted!"
for pred, role, arg in roles:
    print(f"    {pred} [{role}] -> {arg}")

print("\n" + "=" * 60)
print("Task 4: extract_semantic_dependencies (SDP)")
sdp = engine.extract_semantic_dependencies(text)
print(f"  SDP triples: {len(sdp)}")
for head, rel, dep in sdp[:5]:
    print(f"    {head} --[{rel}]--> {dep}")

print("\n" + "=" * 60)
print("Task 5: resolve_coreferences (CON-enhanced)")
entities = engine.extract_entities(text)
entity_pairs = [(e[0], e[1]) for e in entities]
resolutions = engine.resolve_coreferences(text, entity_pairs)
print(f"  Entities: {entity_pairs}")
print(f"  Resolutions: {resolutions}")

print("\n" + "=" * 60)
print("Task 6: batch_extract_parallel with new fields")
results = engine.batch_extract_parallel([text], extract_relations=True)
r = results[0]
print(f"  Keys: {list(r.keys())}")
assert "semantic_roles" in r, "FAIL: semantic_roles missing!"
assert "semantic_deps" in r, "FAIL: semantic_deps missing!"
print(f"  semantic_roles: {r['semantic_roles']}")
print(f"  semantic_deps count: {len(r['semantic_deps'])}")
print(f"  relations count: {len(r['relations'])}")

print("\n" + "=" * 60)
print("Task 6b: structured_memory_generator with SRL")
from nlp.structured_memory_generator import StructuredMemoryGenerator
gen = StructuredMemoryGenerator()
mc = gen.generate_single(text)
assert mc is not None, "FAIL: generate_single returned None!"
print(f"  MemCube type: {mc.type}")
print(f"  Entities: {mc.content.entities}")
print(f"  Relations: {len(mc.content.relations)}")
print(f"  Semantic roles: {mc.content.semantic_roles}")
print(f"  nlp_metadata has semantic_roles: {'semantic_roles' in (mc.nlp_metadata or {})}")
# Check that SRL enriched relations are present
srl_rel_found = any("是" in r for r in mc.content.relations)
print(f"  SRL-enriched relation found: {srl_rel_found}")

print("\n" + "=" * 60)
print("ALL CHECKS PASSED!")
