"""Analyze massive_recall_timing test output: count layer diversity per query."""
import re
from collections import Counter
from pathlib import Path

# Read the test output
output = Path(r"C:\Users\LENOVO\.cursor\projects\d-multi-agent-memory-servicev0-0-4\agent-tools\eb731c2a-7367-46d4-a6d5-278e7248d4e3.txt").read_text(encoding="utf-8")

# Parse each query block: extract Q number, layer tags for each result
query_pattern = re.compile(r"Q#(\d+)/\d+ \[(.+?)\].*?查询: \"(.*?)\"", re.DOTALL)
layer_pattern = re.compile(r"#\d+ \[(.+?)\] via=(\S+)")

blocks = output.split("┌─ Q#")
queries = []

for block in blocks[1:]:  # skip first empty
    # Extract Q number and category
    header_match = re.match(r"(\d+)/\d+ \[(.+?)\]", block)
    if not header_match:
        continue
    q_num = int(header_match.group(1))
    category = header_match.group(2)
    
    # Extract query text
    q_match = re.search(r'查询: "(.*?)"', block)
    query_text = q_match.group(1) if q_match else ""
    
    # Extract all layer/via pairs from results
    layers_found = layer_pattern.findall(block)
    
    if layers_found:
        unique_layers = set(l[0] for l in layers_found)
        unique_vias = set(l[1] for l in layers_found)
        queries.append({
            "num": q_num,
            "category": category,
            "query": query_text[:50],
            "layers": unique_layers,
            "vias": unique_vias,
            "total_results": len(layers_found),
            "layer_count": len(unique_layers),
        })

# Statistics
layer_counter = Counter()
via_counter = Counter()
multi_layer_count = 0
single_layer_count = 0

# Category grouping
cat_stats = {}

for q in queries:
    for l in q["layers"]:
        layer_counter[l] += 1
    for v in q["vias"]:
        via_counter[v] += 1
    if q["layer_count"] >= 2:
        multi_layer_count += 1
    else:
        single_layer_count += 1
    
    cat = q["category"]
    if cat not in cat_stats:
        cat_stats[cat] = {"total": 0, "multi": 0, "layers": Counter()}
    cat_stats[cat]["total"] += 1
    if q["layer_count"] >= 2:
        cat_stats[cat]["multi"] += 1
    for l in q["layers"]:
        cat_stats[cat]["layers"][l] += 1

print("=" * 70)
print("  55 条查询的维度来源分析")
print("=" * 70)

print(f"\n  有结果的查询: {len(queries)}")
print(f"  单维度结果: {single_layer_count} ({single_layer_count/len(queries)*100:.0f}%)")
print(f"  多维度结果: {multi_layer_count} ({multi_layer_count/len(queries)*100:.0f}%)")

print(f"\n  各层贡献（出现在多少条查询的结果中）:")
for layer, count in layer_counter.most_common():
    print(f"    {layer:26s}  {count:3d} / {len(queries)}")

print(f"\n  各召回路径（via）贡献:")
for via, count in via_counter.most_common():
    print(f"    {via:30s}  {count:3d}")

print(f"\n  按查询类型的维度丰富度:")
for cat in ["数控系统", "PLC与控制", "伺服驱动", "工业机器人", "自动化产线", "工业通信", "MES与SCADA", "电气设计", "质量与检测", "公司内部信息", "跨域", "边界"]:
    if cat in cat_stats:
        s = cat_stats[cat]
        rate = s["multi"] / s["total"] * 100 if s["total"] else 0
        layer_str = ", ".join(f"{l}:{c}" for l, c in s["layers"].most_common())
        print(f"    {cat:10s}: {s['total']:2d}条, 多维{rate:.0f}%  [{layer_str}]")

# List single-layer-only queries
print(f"\n  仅单维度命中的查询:")
for q in queries:
    if q["layer_count"] == 1:
        layer = list(q["layers"])[0]
        print(f"    Q#{q['num']:02d} [{q['category']:6s}] 1层={layer}  \"{q['query']}\"")

# List richest multi-layer queries
print(f"\n  维度最丰富的查询（>=3层）:")
for q in sorted(queries, key=lambda x: -x["layer_count"]):
    if q["layer_count"] >= 3:
        layers_str = ", ".join(sorted(q["layers"]))
        print(f"    Q#{q['num']:02d} [{q['category']:6s}] {q['layer_count']}层: {layers_str}")
        print(f"       \"{q['query']}\"")
