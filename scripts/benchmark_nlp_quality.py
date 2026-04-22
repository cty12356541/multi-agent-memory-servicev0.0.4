"""Benchmark NLP quality before/after improvements.

This script runs comprehensive test cases through the NLP pipeline and measures
entity recognition accuracy and relation extraction quality.

Usage:
    python scripts/benchmark_nlp_quality.py --help
    python scripts/benchmark_nlp_quality.py --check              # Quick sanity check
    python scripts/benchmark_nlp_quality.py --full-report         # Detailed markdown report
    python scripts/benchmark_nlp_quality.py --output results.json # JSON output
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple, Any
from dataclasses import dataclass, asdict
from datetime import datetime

# Configure UTF-8 output for Windows
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8")

# Add src to Python path for imports
project_root = Path(__file__).parent.parent
src_path = str(project_root / "src")
if src_path not in sys.path:
    sys.path.insert(0, src_path)

try:
    from nlp.hanlp_engine import HanLPEngine
    from nlp.structured_memory_generator import StructuredMemoryGenerator
except ImportError as e:
    print(f"Error importing NLP modules: {e}")
    print(f"Ensure the project root is: {project_root}")
    print(f"src_path: {src_path}")
    sys.exit(1)


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class TestCase:
    """Test case definition for NLP quality benchmarking."""
    id: str
    text: str
    expected_entities: List[Tuple[str, str]]  # (text, type) pairs
    expected_relations: List[Tuple[str, str, str]]  # (subject, predicate, object) triples
    forbidden_patterns: List[str]  # Substrings that should NOT appear in output
    description: str = ""


@dataclass
class BenchmarkResult:
    """Result of running a single test case."""
    test_case_id: str
    passed: bool
    entity_accuracy: float  # 0.0 to 1.0
    relation_precision: float  # 0.0 to 1.0
    relation_recall: float  # 0.0 to 1.0
    spo_quality_avg: float  # 0.0 to 1.0
    forbidden_violations: List[str]
    details: Dict[str, Any]


@dataclass
class BenchmarkSummary:
    """Overall benchmark summary."""
    total_cases: int
    passed_cases: int
    failed_cases: int
    avg_entity_accuracy: float
    avg_relation_precision: float
    avg_relation_recall: float
    avg_spo_quality: float
    results: List[BenchmarkResult]
    timestamp: str


# ---------------------------------------------------------------------------
# Test Cases - Industrial Domain (15+ cases)
# ---------------------------------------------------------------------------

INDUSTRIAL_TEST_CASES: List[TestCase] = [
    # UR10e Robot Specifications (Q25 user case)
    TestCase(
        id="IND-001",
        text="UR10e机器人具有10kg负载能力和1300mm工作半径，重复定位精度为±0.03mm",
        description="UR10e robot specifications",
        expected_entities=[
            ("UR10e", "PRODUCT"),
            ("10kg", "PARAMETER"),
            ("1300mm", "PARAMETER"),
            ("±0.03mm", "PARAMETER"),
        ],
        expected_relations=[
            ("UR10e", "负载能力", "10kg"),
            ("UR10e", "工作半径", "1300mm"),
            ("UR10e", "重复定位精度", "±0.03mm"),
        ],
        forbidden_patterns=[
            "UR10e机器人",  # Should not be a single entity
            "10kg负载能力",  # Should be split
        ],
    ),
    TestCase(
        id="IND-002",
        text="UR10e机械臂的自由度为6轴，最高速度为2.5m/s，防护等级达到IP54",
        description="UR10e additional specs",
        expected_entities=[
            ("UR10e", "PRODUCT"),
            ("6轴", "PARAMETER"),
            ("2.5m/s", "PARAMETER"),
            ("IP54", "PARAMETER"),
        ],
        expected_relations=[
            ("UR10e", "自由度", "6轴"),
            ("UR10e", "最高速度", "2.5m/s"),
            ("UR10e", "防护等级", "IP54"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="IND-003",
        text="UR10e支持多种通讯协议包括Profinet、EtherNet/IP和Modbus TCP",
        description="UR10e communication protocols",
        expected_entities=[
            ("UR10e", "PRODUCT"),
            ("Profinet", "TECHNOLOGY"),
            ("EtherNet/IP", "TECHNOLOGY"),
            ("Modbus TCP", "TECHNOLOGY"),
        ],
        expected_relations=[
            ("UR10e", "支持", "Profinet"),
            ("UR10e", "支持", "EtherNet/IP"),
            ("UR10e", "支持", "Modbus TCP"),
        ],
        forbidden_patterns=["Profinet、EtherNet/IP"],
    ),

    # S7-1500 PLC Configuration (Q04 user case)
    TestCase(
        id="IND-004",
        text="S7-1500 PLC配备CPU 1516-3 PN/DP处理器，工作内存为1MB",
        description="S7-1500 PLC basic config",
        expected_entities=[
            ("S7-1500", "PRODUCT"),
            ("CPU 1516-3 PN/DP", "PRODUCT"),
            ("1MB", "PARAMETER"),
        ],
        expected_relations=[
            ("S7-1500", "配备", "CPU 1516-3 PN/DP"),
            ("S7-1500", "工作内存", "1MB"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="IND-005",
        text="西门子S7-1500支持PROFINET IO和PROFIBUS DP总线，传输速率最高12Mbit/s",
        description="S7-1500 communication buses",
        expected_entities=[
            ("西门子", "ORGANIZATION"),
            ("S7-1500", "PRODUCT"),
            ("PROFINET IO", "TECHNOLOGY"),
            ("PROFIBUS DP", "TECHNOLOGY"),
            ("12Mbit/s", "PARAMETER"),
        ],
        expected_relations=[
            ("S7-1500", "支持", "PROFINET IO"),
            ("S7-1500", "支持", "PROFIBUS DP"),
            ("PROFINET IO", "传输速率", "12Mbit/s"),
        ],
        forbidden_patterns=["PROFINET IO和PROFIBUS DP总线"],
    ),
    TestCase(
        id="IND-006",
        text="CPU 1516-3的位操作时间为1ns，浮点运算时间为1.6ns",
        description="CPU processing times",
        expected_entities=[
            ("CPU 1516-3", "PRODUCT"),
            ("1ns", "PARAMETER"),
            ("1.6ns", "PARAMETER"),
        ],
        expected_relations=[
            ("CPU 1516-3", "位操作时间", "1ns"),
            ("CPU 1516-3", "浮点运算时间", "1.6ns"),
        ],
        forbidden_patterns=[],
    ),

    # PROFINET Network Configuration
    TestCase(
        id="IND-007",
        text="PROFINET网络采用环形拓扑结构，冗余恢复时间小于200ms",
        description="PROFINET topology",
        expected_entities=[
            ("PROFINET", "TECHNOLOGY"),
            ("200ms", "PARAMETER"),
        ],
        expected_relations=[
            ("PROFINET", "拓扑结构", "环形"),
            ("PROFINET", "冗余恢复时间", "200ms"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="IND-008",
        text="PROFINET RT通信周期可配置为1ms到10ms",
        description="PROFINET RT cycle time",
        expected_entities=[
            ("PROFINET RT", "TECHNOLOGY"),
            ("1ms", "PARAMETER"),
            ("10ms", "PARAMETER"),
        ],
        expected_relations=[
            ("PROFINET RT", "通信周期", "1ms"),
            ("PROFINET RT", "通信周期", "10ms"),
        ],
        forbidden_patterns=[],
    ),

    # Sensor Parameters
    TestCase(
        id="IND-009",
        text="光电传感器的工作电压为24V DC，检测距离为0到200mm",
        description="Photoelectric sensor specs",
        expected_entities=[
            ("光电传感器", "PRODUCT"),
            ("24V DC", "PARAMETER"),
            ("0", "PARAMETER"),
            ("200mm", "PARAMETER"),
        ],
        expected_relations=[
            ("光电传感器", "工作电压", "24V DC"),
            ("光电传感器", "检测距离", "0到200mm"),
        ],
        forbidden_patterns=["0到200mm"],  # Should split to 0 and 200mm
    ),
    TestCase(
        id="IND-010",
        text="温度传感器范围-40°C到80°C，精度为±0.5°C",
        description="Temperature sensor specs",
        expected_entities=[
            ("温度传感器", "PRODUCT"),
            ("-40°C", "PARAMETER"),
            ("80°C", "PARAMETER"),
            ("±0.5°C", "PARAMETER"),
        ],
        expected_relations=[
            ("温度传感器", "测量范围", "-40°C到80°C"),
            ("温度传感器", "精度", "±0.5°C"),
        ],
        forbidden_patterns=[],
    ),

    # Servo Motor Specifications
    TestCase(
        id="IND-011",
        text="西门子1FK7043伺服电机额定扭矩为4Nm，最高转速6000rpm",
        description="Servo motor torque and speed",
        expected_entities=[
            ("西门子", "ORGANIZATION"),
            ("1FK7043", "PRODUCT"),
            ("4Nm", "PARAMETER"),
            ("6000rpm", "PARAMETER"),
        ],
        expected_relations=[
            ("1FK7043", "额定扭矩", "4Nm"),
            ("1FK7043", "最高转速", "6000rpm"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="IND-012",
        text="该伺服电机编码器分辨率为20位，反馈接口为EnDat",
        description="Servo motor encoder specs",
        expected_entities=[
            ("伺服电机", "PRODUCT"),
            ("20位", "PARAMETER"),
            ("EnDat", "TECHNOLOGY"),
        ],
        expected_relations=[
            ("伺服电机", "编码器分辨率", "20位"),
            ("伺服电机", "反馈接口", "EnDat"),
        ],
        forbidden_patterns=[],
    ),

    # Mixed Chinese/English Technical Text
    TestCase(
        id="IND-013",
        text="Robot Controller使用Industrial PC作为主控单元，OS为Windows 10 IoT Enterprise",
        description="Mixed language robot controller",
        expected_entities=[
            ("Robot Controller", "PRODUCT"),
            ("Industrial PC", "PRODUCT"),
            ("Windows 10 IoT Enterprise", "TECHNOLOGY"),
        ],
        expected_relations=[
            ("Robot Controller", "使用", "Industrial PC"),
            ("Industrial PC", "OS", "Windows 10 IoT Enterprise"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="IND-014",
        text="HMI界面支持多语言，包括中文、English、日本語和Deutsch",
        description="HMI multi-language support",
        expected_entities=[
            ("HMI", "PRODUCT"),
            ("中文", "TECHNOLOGY"),
            ("English", "TECHNOLOGY"),
            ("日本語", "TECHNOLOGY"),
            ("Deutsch", "TECHNOLOGY"),
        ],
        expected_relations=[
            ("HMI", "支持", "中文"),
            ("HMI", "支持", "English"),
        ],
        forbidden_patterns=["中文、English、日本語和Deutsch"],
    ),
    TestCase(
        id="IND-015",
        text="Safety PLC符合IEC 61508标准，SIL等级为3",
        description="Safety PLC standards",
        expected_entities=[
            ("Safety PLC", "PRODUCT"),
            ("IEC 61508", "TECHNOLOGY"),
            ("3", "PARAMETER"),
        ],
        expected_relations=[
            ("Safety PLC", "符合", "IEC 61508"),
            ("Safety PLC", "SIL等级", "3"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="IND-016",
        text="变频器功率范围为0.75kW到250kW，支持V/f控制和矢量控制",
        description="Inverter drive specs",
        expected_entities=[
            ("变频器", "PRODUCT"),
            ("0.75kW", "PARAMETER"),
            ("250kW", "PARAMETER"),
            ("V/f控制", "TECHNOLOGY"),
            ("矢量控制", "TECHNOLOGY"),
        ],
        expected_relations=[
            ("变频器", "功率范围", "0.75kW到250kW"),
            ("变频器", "支持", "V/f控制"),
            ("变频器", "支持", "矢量控制"),
        ],
        forbidden_patterns=[],
    ),
]


# ---------------------------------------------------------------------------
# Test Cases - General Chinese NER (10+ cases)
# ---------------------------------------------------------------------------

GENERAL_TEST_CASES: List[TestCase] = [
    TestCase(
        id="GEN-001",
        text="张三在北京的科技公司工作",
        description="Person + Location + Organization",
        expected_entities=[
            ("张三", "PERSON"),
            ("北京", "LOCATION"),
            ("科技公司", "ORGANIZATION"),
        ],
        expected_relations=[
            ("张三", "位于", "北京"),
            ("张三", "工作于", "科技公司"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-002",
        text="苹果公司昨天发布了新产品iPhone 16",
        description="Organization + Date + Product",
        expected_entities=[
            ("苹果公司", "ORGANIZATION"),
            ("昨天", "DATE"),
            ("iPhone 16", "PRODUCT"),
        ],
        expected_relations=[
            ("苹果公司", "发布", "iPhone 16"),
        ],
        forbidden_patterns=["苹果公司昨天"],
    ),
    TestCase(
        id="GEN-003",
        text="昨天下午三点开会讨论项目进度",
        description="Date + Time + Event",
        expected_entities=[
            ("昨天", "DATE"),
            ("下午三点", "DATE"),
            ("开会", "EVENT"),
        ],
        expected_relations=[
            ("开会", "讨论", "项目进度"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-004",
        text="李四和王五是同事，他们都在上海工作",
        description="Two persons + location",
        expected_entities=[
            ("李四", "PERSON"),
            ("王五", "PERSON"),
            ("上海", "LOCATION"),
        ],
        expected_relations=[
            ("李四", "同事", "王五"),
            ("李四", "位于", "上海"),
            ("王五", "位于", "上海"),
        ],
        forbidden_patterns=["李四和王五是同事"],
    ),
    TestCase(
        id="GEN-005",
        text="清华大学位于北京市海淀区",
        description="Organization + detailed location",
        expected_entities=[
            ("清华大学", "ORGANIZATION"),
            ("北京市", "LOCATION"),
            ("海淀区", "LOCATION"),
        ],
        expected_relations=[
            ("清华大学", "位于", "北京市海淀区"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-006",
        text="2024年10月将在杭州举办亚运会",
        description="Full date + Location + Event",
        expected_entities=[
            ("2024年10月", "DATE"),
            ("杭州", "LOCATION"),
            ("亚运会", "EVENT"),
        ],
        expected_relations=[
            ("亚运会", "举办于", "杭州"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-007",
        text="王教授研究人工智能和机器学习",
        description="Person with title + research areas",
        expected_entities=[
            ("王教授", "PERSON"),
            ("人工智能", "TECHNOLOGY"),
            ("机器学习", "TECHNOLOGY"),
        ],
        expected_relations=[
            ("王教授", "研究", "人工智能"),
            ("王教授", "研究", "机器学习"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-008",
        text="公司计划明年在深圳设立研发中心",
        description="Organization + time + location + facility",
        expected_entities=[
            ("公司", "ORGANIZATION"),
            ("明年", "DATE"),
            ("深圳", "LOCATION"),
            ("研发中心", "ORGANIZATION"),
        ],
        expected_relations=[
            ("公司", "计划", "设立研发中心"),
            ("研发中心", "位于", "深圳"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-009",
        text="张经理是销售部的负责人",
        description="Person with role + department",
        expected_entities=[
            ("张经理", "PERSON"),
            ("销售部", "ORGANIZATION"),
        ],
        expected_relations=[
            ("张经理", "负责人", "销售部"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-010",
        text="会议定于本周五下午2点在会议室举行",
        description="Event with time and location",
        expected_entities=[
            ("会议", "EVENT"),
            ("本周五下午2点", "DATE"),
            ("会议室", "LOCATION"),
        ],
        expected_relations=[
            ("会议", "举行于", "会议室"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-011",
        text="华为技术有限公司成立于1987年，总部位于深圳",
        description="Company full name + date + location",
        expected_entities=[
            ("华为技术有限公司", "ORGANIZATION"),
            ("1987年", "DATE"),
            ("深圳", "LOCATION"),
        ],
        expected_relations=[
            ("华为技术有限公司", "成立", "1987年"),
            ("华为技术有限公司", "总部位于", "深圳"),
        ],
        forbidden_patterns=[],
    ),
    TestCase(
        id="GEN-012",
        text="产品价格为999元，原价1299元，折扣约23%",
        description="Prices and discount",
        expected_entities=[
            ("999元", "PARAMETER"),
            ("1299元", "PARAMETER"),
            ("23%", "PARAMETER"),
        ],
        expected_relations=[
            ("产品", "价格", "999元"),
            ("产品", "原价", "1299元"),
            ("产品", "折扣", "23%"),
        ],
        forbidden_patterns=[],
    ),
]


# Combine all test cases
TEST_CASES = INDUSTRIAL_TEST_CASES + GENERAL_TEST_CASES


# ---------------------------------------------------------------------------
# Benchmark Execution
# ---------------------------------------------------------------------------

def run_nlp_pipeline(text: str, engine: HanLPEngine) -> Dict[str, Any]:
    """Run NLP pipeline on text and return extracted entities and relations."""
    # Extract entities
    entities = engine.extract_entities(text)

    # Extract relations
    relations = engine.extract_relations(text)

    # Run through structured memory generator for full pipeline
    gen = StructuredMemoryGenerator()
    memcube = gen.generate_single(text)

    return {
        "entities": entities,  # List of (text, type, confidence)
        "relations": relations,  # List of (subject, predicate, object)
        "memcube_entities": memcube.content.entities if memcube else [],
        "memcube_relations": memcube.content.relations if memcube else [],
    }


def calculate_entity_accuracy(
    expected: List[Tuple[str, str]],
    actual: List[Tuple[str, str, float]]
) -> float:
    """Calculate entity recognition accuracy (F1-like score)."""
    if not expected:
        return 1.0

    expected_set = {(text, etype) for text, etype in expected}
    actual_set = {(text, etype) for text, etype, _ in actual}

    # True positives: entities that match in both
    true_positives = expected_set & actual_set

    # Precision: TP / (TP + FP)
    precision = len(true_positives) / len(actual_set) if actual_set else 0.0

    # Recall: TP / (TP + FN)
    recall = len(true_positives) / len(expected_set) if expected_set else 0.0

    # F1 score
    if precision + recall == 0:
        return 0.0
    return 2 * (precision * recall) / (precision + recall)


def calculate_relation_metrics(
    expected: List[Tuple[str, str, str]],
    actual: List[Tuple[str, str, str, float]]
) -> Tuple[float, float, float]:
    """Calculate relation precision, recall, and average quality score."""
    if not expected:
        return 1.0, 1.0, 0.0

    expected_set = set(expected)
    actual_set = {(s, p, o) for s, p, o, *_ in actual}

    # True positives
    true_positives = expected_set & actual_set

    # Precision: TP / (TP + FP)
    precision = len(true_positives) / len(actual_set) if actual_set else 0.0

    # Recall: TP / (TP + FN)
    recall = len(true_positives) / len(expected_set) if expected_set else 0.0

    # Average quality score — only use numeric 4th element (skip string deprel)
    quality_scores = [r[3] for r in actual if len(r) >= 4 and isinstance(r[3], (int, float))]
    avg_quality = sum(quality_scores) / len(quality_scores) if quality_scores else 0.0

    return precision, recall, avg_quality


def check_forbidden_patterns(
    text: str,
    forbidden: List[str],
    entities: List[Tuple[str, str, float]]
) -> List[str]:
    """Check if any forbidden patterns appear in entities."""
    violations = []
    entity_texts = [e[0] for e in entities]

    for pattern in forbidden:
        for entity_text in entity_texts:
            if pattern in entity_text or entity_text in pattern:
                violations.append(f"Forbidden pattern '{pattern}' found in entity '{entity_text}'")

    return violations


def run_test_case(
    test_case: TestCase,
    engine: HanLPEngine
) -> BenchmarkResult:
    """Run a single test case and return benchmark results."""
    print(f"  Running {test_case.id}: {test_case.description}")

    # Run NLP pipeline
    nlp_output = run_nlp_pipeline(test_case.text, engine)

    # Calculate metrics
    entity_accuracy = calculate_entity_accuracy(
        test_case.expected_entities,
        nlp_output["entities"]
    )

    relation_precision, relation_recall, spo_quality_avg = calculate_relation_metrics(
        test_case.expected_relations,
        nlp_output["relations"]
    )

    # Check forbidden patterns
    forbidden_violations = check_forbidden_patterns(
        test_case.text,
        test_case.forbidden_patterns,
        nlp_output["entities"]
    )

    # Determine pass/fail (all metrics > 0.6 and no violations)
    passed = (
        entity_accuracy >= 0.6
        and relation_precision >= 0.6
        and relation_recall >= 0.6
        and len(forbidden_violations) == 0
    )

    return BenchmarkResult(
        test_case_id=test_case.id,
        passed=passed,
        entity_accuracy=entity_accuracy,
        relation_precision=relation_precision,
        relation_recall=relation_recall,
        spo_quality_avg=spo_quality_avg,
        forbidden_violations=forbidden_violations,
        details={
            "text": test_case.text,
            "expected_entities": test_case.expected_entities,
            "actual_entities": nlp_output["entities"],
            "expected_relations": test_case.expected_relations,
            "actual_relations": nlp_output["relations"],
        },
    )


def run_benchmark(
    test_cases: List[TestCase],
    quick_check: bool = False
) -> BenchmarkSummary:
    """Run all test cases and return summary."""
    print("Initializing NLP engine...")
    engine = HanLPEngine()
    engine.load()
    print("NLP engine loaded successfully.\n")

    # Quick check: only run first 3 test cases
    if quick_check:
        test_cases = test_cases[:3]
        print(f"Quick check mode: running {len(test_cases)} test cases\n")

    results = []
    print(f"Running {len(test_cases)} test cases:\n")

    for i, test_case in enumerate(test_cases, 1):
        print(f"[{i}/{len(test_cases)}]", end=" ")
        result = run_test_case(test_case, engine)
        results.append(result)

        # Print brief result
        status = "✓ PASS" if result.passed else "✗ FAIL"
        print(f"  {status} | Ent: {result.entity_accuracy:.2f} | Rel-P: {result.relation_precision:.2f} | Rel-R: {result.relation_recall:.2f}")

        if result.forbidden_violations:
            print(f"    Violations: {result.forbidden_violations}")

    # Calculate overall summary
    passed_count = sum(1 for r in results if r.passed)
    failed_count = len(results) - passed_count

    avg_entity_accuracy = sum(r.entity_accuracy for r in results) / len(results) if results else 0.0
    avg_relation_precision = sum(r.relation_precision for r in results) / len(results) if results else 0.0
    avg_relation_recall = sum(r.relation_recall for r in results) / len(results) if results else 0.0
    avg_spo_quality = sum(r.spo_quality_avg for r in results) / len(results) if results else 0.0

    return BenchmarkSummary(
        total_cases=len(results),
        passed_cases=passed_count,
        failed_cases=failed_count,
        avg_entity_accuracy=avg_entity_accuracy,
        avg_relation_precision=avg_relation_precision,
        avg_relation_recall=avg_relation_recall,
        avg_spo_quality=avg_spo_quality,
        results=results,
        timestamp=datetime.now().isoformat(),
    )


# ---------------------------------------------------------------------------
# Output Formatting
# ---------------------------------------------------------------------------

def print_summary(summary: BenchmarkSummary) -> None:
    """Print benchmark summary to console."""
    print("\n" + "=" * 80)
    print("BENCHMARK SUMMARY")
    print("=" * 80)

    print(f"\nTotal Test Cases: {summary.total_cases}")
    print(f"Passed: {summary.passed_cases} ({summary.passed_cases / summary.total_cases * 100:.1f}%)")
    print(f"Failed: {summary.failed_cases} ({summary.failed_cases / summary.total_cases * 100:.1f}%)")

    print("\nOverall Metrics:")
    print(f"  Entity Accuracy:   {summary.avg_entity_accuracy:.3f}")
    print(f"  Relation Precision:{summary.avg_relation_precision:.3f}")
    print(f"  Relation Recall:   {summary.avg_relation_recall:.3f}")
    print(f"  SPO Quality Avg:   {summary.avg_spo_quality:.3f}")

    print(f"\nTimestamp: {summary.timestamp}")
    print("=" * 80 + "\n")


def generate_markdown_report(summary: BenchmarkSummary) -> str:
    """Generate detailed markdown report."""
    md_lines = [
        "# NLP Quality Benchmark Report",
        "",
        f"**Generated:** {summary.timestamp}",
        "",
        "## Executive Summary",
        "",
        f"- **Total Test Cases:** {summary.total_cases}",
        f"- **Passed:** {summary.passed_cases} ({summary.passed_cases / summary.total_cases * 100:.1f}%)",
        f"- **Failed:** {summary.failed_cases} ({summary.failed_cases / summary.total_cases * 100:.1f}%)",
        "",
        "## Overall Metrics",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Entity Accuracy | {summary.avg_entity_accuracy:.3f} |",
        f"| Relation Precision | {summary.avg_relation_precision:.3f} |",
        f"| Relation Recall | {summary.avg_relation_recall:.3f} |",
        f"| SPO Quality Average | {summary.avg_spo_quality:.3f} |",
        "",
        "## Test Case Details",
        "",
    ]

    for result in summary.results:
        status_icon = "✅" if result.passed else "❌"
        md_lines.extend([
            f"### {result.test_case_id} {status_icon}",
            "",
            f"**Text:** {result.details['text']}",
            "",
            f"- **Entity Accuracy:** {result.entity_accuracy:.3f}",
            f"- **Relation Precision:** {result.relation_precision:.3f}",
            f"- **Relation Recall:** {result.relation_recall:.3f}",
            f"- **SPO Quality Avg:** {result.spo_quality_avg:.3f}",
            "",
        ])

        if result.forbidden_violations:
            md_lines.extend([
                "**Forbidden Pattern Violations:**",
            ])
            for violation in result.forbidden_violations:
                md_lines.append(f"- {violation}")
            md_lines.append("")

        md_lines.extend([
            "**Expected Entities:**",
        ])
        for ent in result.details['expected_entities']:
            md_lines.append(f"- `{ent[0]}` ({ent[1]})")
        md_lines.append("")

        md_lines.extend([
            "**Actual Entities:**",
        ])
        for ent in result.details['actual_entities']:
            md_lines.append(f"- `{ent[0]}` ({ent[1]}) - confidence: {ent[2]:.2f}")
        md_lines.append("")

        md_lines.extend([
            "**Expected Relations:**",
        ])
        for rel in result.details['expected_relations']:
            md_lines.append(f"- ({rel[0]}, {rel[1]}, {rel[2]})")
        md_lines.append("")

        md_lines.extend([
            "**Actual Relations:**",
        ])
        for rel in result.details['actual_relations']:
            md_lines.append(f"- ({rel[0]}, {rel[1]}, {rel[2]}) - quality: {rel[3]:.2f}")
        md_lines.extend(["", "---", ""])

    return "\n".join(md_lines)


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def main():
    """Main entry point for benchmark script."""
    parser = argparse.ArgumentParser(
        description="Benchmark NLP quality with comprehensive test cases",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --help                    Show this help message
  %(prog)s --check                   Run quick sanity check (3 test cases)
  %(prog)s --full-report             Generate detailed markdown report
  %(prog)s --output results.json     Save results to JSON file
  %(prog)s --output results.json --full-report  Both JSON and markdown

Test cases can be imported from other scripts:
  from scripts.benchmark_nlp_quality import TEST_CASES
        """
    )

    parser.add_argument(
        "--check",
        action="store_true",
        help="Run quick sanity check with first 3 test cases only"
    )

    parser.add_argument(
        "--full-report",
        action="store_true",
        help="Generate detailed markdown report to stdout"
    )

    parser.add_argument(
        "--output",
        metavar="FILE",
        type=str,
        help="Save benchmark results to JSON file"
    )

    parser.add_argument(
        "--no-summary",
        action="store_true",
        help="Suppress console summary (useful with --full-report)"
    )

    args = parser.parse_args()

    # Run benchmark
    summary = run_benchmark(TEST_CASES, quick_check=args.check)

    # Print console summary (unless suppressed)
    if not args.no_summary:
        print_summary(summary)

    # Generate full report
    if args.full_report:
        report = generate_markdown_report(summary)
        print(report)

    # Save to JSON if requested
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with open(output_path, 'w', encoding='utf-8') as f:
            # Convert dataclasses to dicts for JSON serialization
            summary_dict = {
                "summary": {
                    "total_cases": summary.total_cases,
                    "passed_cases": summary.passed_cases,
                    "failed_cases": summary.failed_cases,
                    "avg_entity_accuracy": summary.avg_entity_accuracy,
                    "avg_relation_precision": summary.avg_relation_precision,
                    "avg_relation_recall": summary.avg_relation_recall,
                    "avg_spo_quality": summary.avg_spo_quality,
                    "timestamp": summary.timestamp,
                },
                "results": [asdict(r) for r in summary.results],
            }
            json.dump(summary_dict, f, indent=2, ensure_ascii=False)

        print(f"Results saved to: {output_path.absolute()}")

    # Exit with appropriate code
    sys.exit(0 if summary.failed_cases == 0 else 1)


if __name__ == "__main__":
    main()
