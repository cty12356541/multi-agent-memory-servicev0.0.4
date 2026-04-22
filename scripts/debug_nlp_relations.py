"""Debug: directly test NLP relation extraction."""
import sys
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r"D:\公司项目\multi-agent-memory-servicev0.0.4\src")

from nlp.hanlp_engine import HanLPEngine

engine = HanLPEngine()
engine.load()

text = "张三是王五的经理，他们在上海浦东新区的科技公司工作"

# Test extract_relations
relations = engine.extract_relations(text)
print(f"extract_relations result ({len(relations)}):")
for r in relations:
    print(f"  {r}")

# Test batch path
results = engine.batch_extract_parallel([text], extract_relations=True)
print(f"\nbatch_extract_parallel relations ({len(results[0]['relations'])}):")
for r in results[0]["relations"]:
    print(f"  {r}")

# Test entities
entities = engine.extract_entities(text)
print(f"\nentities ({len(entities)}):")
for e in entities:
    print(f"  {e}")

# Test structured_memory_generator
from nlp.structured_memory_generator import StructuredMemoryGenerator
gen = StructuredMemoryGenerator()
mc = gen.generate_single(text)
if mc:
    print(f"\nMemCube entities: {mc.content.entities}")
    print(f"MemCube entity_types: {mc.content.entity_types}")
    print(f"MemCube relations: {mc.content.relations}")
