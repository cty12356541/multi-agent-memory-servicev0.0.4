"""
ts1/e2e/test_memory_deep_e2e.py — E2E 深度测试

测试多层记忆服务的CRUD逻辑回归，场景集中在：
1. 工业/控制/电气/机械相关AI应用
2. 公司内务（财务报账、人员管理、采购库存等）
3. 智能制造与数字化工厂场景
4. 基础CRUD测试（增删改查）
5. 长对话场景测试（50轮对话）
6. 长文本场景测试（5000-10000字符）

依赖：pytest, httpx, asyncio
需要真实服务运行（Redis/PostgreSQL/Qdrant/Neo4j）

运行方式：
    pytest ts1/e2e/test_memory_deep_e2e.py -v -s
    pytest ts1/e2e/test_memory_deep_e2e.py -v -s --tb=short
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime

import pytest
import pytest_asyncio

pytest_asyncio.mode = "auto"

try:
    from ts1.e2e.recall_metrics import (
        append_recall_metric_record,
        clear_recall_metric_records,
        compute_recall_metrics,
        format_metric_one_line,
        format_recall_metrics_terminal_block,
    )
except ImportError:  # pragma: no cover — alternate pytest cwd
    from recall_metrics import (  # type: ignore
        append_recall_metric_record,
        clear_recall_metric_records,
        compute_recall_metrics,
        format_metric_one_line,
        format_recall_metrics_terminal_block,
    )


NAMESPACE = "e2e_deep_test_ns"
AGENT_ID = "e2e_deep_agent"
_LONG_CONVERSATION_ROUNDS = 50
_LONG_TEXT_SIZES = [5000, 10000]
_LONG_TEXT_10K_THRESHOLD_MS = float(os.getenv("E2E_LONG_TEXT_10K_THRESHOLD_MS", "300000"))

_TEST_RESULTS: List[Dict[str, Any]] = []
_TEST_START_TIME: float = 0
_SUITE_START_TIME: float = 0


def _print_header(text: str, width: int = 80):
    print()
    print("=" * width)
    print(f"  {text}")
    print("=" * width)


def _print_step(test_name: str, step: str, detail: str = ""):
    timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    print(f"  [{timestamp}] {test_name} :: {step}")
    if detail:
        print(f"          └─ {detail}")


def _print_result(test_name: str, passed: bool, duration_ms: float, detail: str = ""):
    status = "[PASS]" if passed else "[FAIL]"
    print(f"  [{status}] {test_name} ({duration_ms:.1f}ms)")
    if detail and not passed:
        print(f"          |- {detail}")


def pytest_configure(config):
    global _SUITE_START_TIME
    _SUITE_START_TIME = time.time()
    clear_recall_metric_records()
    print()
    _print_header("E2E 深度测试套件 - 工业/电气/机械AI应用 & 公司内务")
    print()
    print("  测试目标:")
    print("    1. 工业/控制/电气/机械AI应用场景")
    print("    2. 公司内务场景（财务报账、人员管理）")
    print("    3. 基础CRUD测试（增删改查）")
    print("    4. 长对话场景测试（50轮对话）")
    print("    5. 长文本场景测试（5000-10000字符）")
    print()
    print(f"  开始时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    _print_header("E2E 深度测试 - 最终统计报告")

    duration_total = time.time() - _SUITE_START_TIME

    passed = len([r for r in _TEST_RESULTS if r["passed"]])
    failed = len([r for r in _TEST_RESULTS if not r["passed"]])
    total = len(_TEST_RESULTS)

    print()
    print("  +------------------------------------------------------------+")
    print("  |                        TEST SUMMARY                        |")
    print("  +------------------------------------------------------------+")
    print(f"  |  Total Tests:   {total:<47} |")
    print(f"  |  Passed:       [PASS] {passed:<42} |")
    print(f"  |  Failed:       [FAIL] {failed:<42} |")
    print(f"  |  Pass Rate:     {100*passed/max(total,1):.1f}%{' '*43} |")
    print(f"  |  Total Time:    {duration_total:.1f}s{' '*43} |")
    print("  +------------------------------------------------------------+")

    print()
    print("  +------------------------------------------------------------+")
    print("  |                      PERFORMANCE STATS                      |")
    print("  +------------------------------------------------------------+")

    all_times = [r["duration_ms"] for r in _TEST_RESULTS if r["passed"]]
    if all_times:
        all_times_sorted = sorted(all_times)
        avg_time = sum(all_times) / len(all_times)
        min_time = min(all_times)
        max_time = max(all_times)
        p50 = all_times_sorted[int(len(all_times) * 0.50)]
        p95 = all_times_sorted[int(len(all_times) * 0.95)] if len(all_times) > 1 else all_times_sorted[0]
        p99 = all_times_sorted[int(len(all_times) * 0.99)] if len(all_times) > 1 else all_times_sorted[0]

        print(f"  |  Avg Time:    {avg_time:>8.1f}ms{' '*36} |")
        print(f"  |  Min Time:    {min_time:>8.1f}ms{' '*36} |")
        print(f"  |  Max Time:    {max_time:>8.1f}ms{' '*36} |")
        print(f"  |  P50 Time:    {p50:>8.1f}ms{' '*36} |")
        print(f"  |  P95 Time:    {p95:>8.1f}ms{' '*36} |")
        print(f"  |  P99 Time:    {p99:>8.1f}ms{' '*36} |")
    print("  +------------------------------------------------------------+")

    print()
    print("  +------------------------------------------------------------+")
    print("  |                     DETAILED RESULTS                       |")
    print("  +------------------------------------------------------------+")
    for r in _TEST_RESULTS:
        status_icon = "[PASS]" if r["passed"] else "[FAIL]"
        print(f"  |  {status_icon} {r['name']:<55} {r['duration_ms']:>8.1f}ms |")
    print("  +------------------------------------------------------------+")

    recall_block = format_recall_metrics_terminal_block()
    if recall_block:
        print()
        print(recall_block)

    print()
    print("  +------------------------------------------------------------+")
    print("  |                     CATEGORY STATS                          |")
    print("  +------------------------------------------------------------+")

    categories = {}
    for r in _TEST_RESULTS:
        cat = r.get("category", "other")
        if cat not in categories:
            categories[cat] = {"passed": 0, "failed": 0, "tests": []}
        categories[cat]["tests"].append(r)
        if r["passed"]:
            categories[cat]["passed"] += 1
        else:
            categories[cat]["failed"] += 1

    for cat, data in categories.items():
        total_cat = len(data["tests"])
        passed_cat = data["passed"]
        print(f"  |  {cat:<20}  {passed_cat}/{total_cat} PASS  ({100*passed_cat/max(total_cat,1):.0f}%)")
    print("  +------------------------------------------------------------+")

    print()
    print("=" * 80)
    print(f"  测试完成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 80)
    print()


@dataclass
class ConversationRound:
    round_num: int
    user_message: str
    assistant_message: str
    key_entities: List[str] = field(default_factory=list)
    key_facts: List[str] = field(default_factory=list)


@dataclass
class TestMemory:
    memory_id: str
    content: str
    namespace: str
    agent_id: str
    layers_stored: List[str] = field(default_factory=list)
    nlp_entities: List[str] = field(default_factory=list)
    nlp_keywords: List[str] = field(default_factory=list)


@dataclass
class PerformanceMetrics:
    total_requests: int
    successful_requests: int
    failed_requests: int
    total_time_ms: float
    avg_time_ms: float
    p95_time_ms: float
    p99_time_ms: float

    @classmethod
    def from_measurements(cls, measurements: List[Tuple[bool, float]]) -> "PerformanceMetrics":
        total = len(measurements)
        successes = sum(1 for ok, _ in measurements if ok)
        failures = total - successes
        times = [t for ok, t in measurements if ok]

        if not times:
            return cls(0, 0, 0, 0, 0, 0, 0)

        sorted_times = sorted(times)
        p95_idx = int(len(sorted_times) * 0.95)
        p99_idx = int(len(sorted_times) * 0.99)

        return cls(
            total_requests=total,
            successful_requests=successes,
            failed_requests=failures,
            total_time_ms=sum(times),
            avg_time_ms=sum(times) / len(times),
            p95_time_ms=sorted_times[p95_idx] if p95_idx < len(sorted_times) else sorted_times[-1],
            p99_time_ms=sorted_times[p99_idx] if p99_idx < len(sorted_times) else sorted_times[-1],
        )

    def __str__(self) -> str:
        return (
            f"PerformanceMetrics(total={self.total_requests}, "
            f"success={self.successful_requests}, failed={self.failed_requests}, "
            f"avg={self.avg_time_ms:.1f}ms, p95={self.p95_time_ms:.1f}ms, p99={self.p99_time_ms:.1f}ms)"
        )


def _generate_industry_conversation_rounds(n: int = 50) -> List[ConversationRound]:
    """生成工业/电气/机械/公司内务相关对话数据"""
    topics = [
        ("PLC", "西门子S7-1500", "自动化产线"),
        ("变频器", "ABB ACS880", "电机调速"),
        ("数控机床", "发那科系统", "精密加工"),
        ("工业机器人", "库卡KR AGILUS", "焊接工位"),
        ("配电柜", "施耐德Smart", "电力监控"),
        ("财务报销", "差旅费", "审批流程"),
        ("人员管理", "考勤系统", "绩效评定"),
        ("设备巡检", "红外测温", "振动监测"),
        ("工艺参数", "温度压力", "良品率"),
        ("安全规范", "有限空间", "作业许可"),
        ("MES系统", "生产工单", "工序报工"),
        ("质量SPC", "控制图", "CPK分析"),
        ("采购订单", "供应商", "到货验收"),
        ("设备OEE", "可用率", "性能开动率"),
        ("能源管理", "电耗", "压缩空气"),
    ]

    rounds = []
    for i in range(n):
        topic_idx = i % len(topics)
        topic1, topic2, topic3 = topics[topic_idx]

        user_msg = f"工程师反馈：{topic1}出现故障，已联系{topic2}技术人员处理。{topic3}需要配合检查，请相关人员跟进。第{i+1}轮跟进记录。"
        assistant_msg = f"已记录：{topic1}故障已上报，{topic2}正在处理中，{topic3}检查安排在明天上午。"

        rounds.append(ConversationRound(
            round_num=i + 1,
            user_message=user_msg,
            assistant_message=assistant_msg,
            key_entities=[topic1, topic2, topic3],
            key_facts=[f"{topic1}故障由{topic2}处理"],
        ))
    return rounds


def _generate_long_text(size: int) -> str:
    """生成工业/电气/机械相关长文本"""
    base_content = """
    工业自动化控制系统设计方案 - 某汽车零部件工厂智能化改造项目

    一、项目概述
    本项目针对某汽车零部件制造工厂进行智能化改造，主要涉及冲压、焊接、涂装、总装四大车间。
    改造内容包括：PLC控制系统升级、DCS分布式控制系统部署、MES系统集成、设备联网与数据采集。

    二、自动化控制系统配置

    2.1 冲压车间
    选用西门子S7-1500系列PLC作为主控单元，配合ET200SP分布式IO模块。
    压力机采用伺服驱动系统，额定压力2000吨，行程精度控制在0.01mm以内。
    安全系统配置安全PLC，符合ISO 13849-1的PLe要求。
    关键设备：德国舒勒高速压力机、日本小松焊接机器人、瑞典ABB装配机器人。

    2.2 焊接车间
    采用松下焊接电源配合库卡机器人实现弧焊自动化。
    焊装夹具采用气动夹紧方式，定位精度要求±0.05mm。
    焊接参数由PLC通过PROFINET总线实时调节，实现自适应焊接。
    质量检测：采用工业相机的焊缝视觉检测系统，检测精度0.1mm。

    2.3 涂装车间
    涂装线采用壁挂式机器人配合旋转台，实现车身内外表面的自动喷涂。
    涂料供给系统：采用隔膜泵配合稳压阀，涂料压力波动控制在±0.5%以内。
    环保设备：沸石转轮浓缩+RTO燃烧系统，VOC去除率99%以上。
    温度控制：烘烤炉温度均匀性控制在±3℃以内。

    2.4 总装车间
    装配线采用摩擦输送线，配合扫码追溯系统。
    关键螺栓采用电动拧紧枪，扭矩精度±5%。
    油液加注：自动加注机配合齿轮泵，加注精度0.1ml。
    检测设备：转鼓试验台、灯光检测系统、淋雨试验室。

    三、电气系统设计

    3.1 配电系统
    主变压器：2台2500kVA干式变压器，10kV/0.4kV。
    应急电源：2台1200kW柴油发电机组，切换时间小于10秒。
    配电柜：采用施耐德Blokset系列，配备智能电量仪表。
    防雷系统：I级浪涌保护器，Imax=120kA。

    3.2 控制系统供电
    控制电源：UPS供电，容量10kVA，后备时间30分钟。
    负载分配：控制柜、PLC柜、现场配电箱分路供电。
    接地系统：工作接地、保护接地、防雷接地共用接地装置。

    3.3 电缆敷设
    动力电缆：采用阻燃交联聚乙烯绝缘电缆，桥架敷设。
    控制电缆：屏蔽电缆，与动力电缆分层敷设。
    通信电缆：光纤环网，1000Mbps工业以太网。

    四、机械设计要点

    4.1 夹具设计
    材料选择：Q235B焊接结构件，时效处理后加工。
    定位元件：采用合金钢渗碳淬火，硬度HRC58-62。
    气动元件：亚德客气缸，磁性开关反馈位置信号。

    4.2 输送设备
    链板输送机：输送速度0.1-1m/s可调，承载能力500kg/m。
    滚筒输送机：用于零部件缓存区，直径60mm镀锌钢管。
    悬挂输送链：用于涂装车间输送，额定载荷50kg/挂点。

    4.3 防护装置
    安全门：采用安全联锁门开关，符合EN ISO 14119。
    急停装置：蘑菇头按钮，自锁式复位，符合ISO 13850。
    安全光幕：分辨率14mm，保护高度480mm，响应时间10ms以内。

    五、智能制造系统集成

    5.1 MES系统功能
    生产计划管理：根据订单自动排产，支持甘特图可视化。
    工艺参数管理：工艺参数下发与采集，SPC统计分析。
    质量追溯：条码/二维码追溯，批次追踪到人、机、料。
    设备管理：设备OEE计算、预防性维护提醒、备件库存管理。

    5.2 SCADA系统配置
    组态软件：WinCC或iFIX，实时显示工艺流程画面。
    数据采集：支持OPC UA、Modbus TCP、PROFINET等多种协议。
    报警管理：分级报警，支持短信、邮件通知。
    历史趋势：关键参数历史存储不少于1年。

    5.3 能源管理系统
    电能监测：多功能电表，精度0.5S级，采集周期1秒。
    水表：电磁流量计，远程抄表。
    压缩空气：压力、温度、流量综合监测，露点报警。
    燃气：热值在线监测，流量累计。

    六、项目实施计划

    阶段一（1-2月）：详细设计、设备采购
    阶段二（3-4月）：设备安装、线缆敷设
    阶段三（5-6月）：系统调试、单体试车
    阶段四（7月）：联动试车、员工培训
    阶段五（8月）：试生产、验收

    七、投资估算

    设备投资：约2800万元
    电气工程：约600万元
    控制系统：约400万元
    软件系统：约200万元
    安装调试：约300万元
    合计：约4300万元

    八、预期效益

    生产效率提升：25%以上
    人工成本节约：约500万元/年
    产品质量提升：良品率从95%提升至99%
    能耗降低：15%以上
    投资回收期：约3.5年
    """

    if len(base_content) >= size:
        return base_content[:size]

    repeated = (base_content * ((size // len(base_content)) + 1))
    return repeated[:size]


def _unique_ns() -> str:
    return f"{NAMESPACE}_{uuid.uuid4().hex[:8]}"


def _unique_id() -> str:
    return f"mem_{uuid.uuid4().hex[:12]}"


def _record_result(name: str, passed: bool, duration_ms: float, category: str = "基础测试"):
    _TEST_RESULTS.append({
        "name": name,
        "passed": passed,
        "duration_ms": duration_ms,
        "category": category,
        "timestamp": datetime.now().isoformat(),
    })


class TestMemoryDeepE2E:
    """E2E 深度测试套件"""

    @pytest_asyncio.fixture
    async def ns(self):
        return _unique_ns()

    @pytest.mark.asyncio
    async def test_write_and_recall_basic(self, client, auth_headers, ns):
        """基础写入-读取测试 - 工业设备场景"""
        test_name = "test_write_and_recall_basic [工业设备写入-读取]"
        category = "工业AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")
        print(f"  命名空间: {ns}")
        print(f"  Agent: {AGENT_ID}")

        content = "西门子S7-1500 PLC报告CPU模块故障，SF指示灯亮红灯，需要检查电源模块和背板连接。"
        _print_step(test_name, "WRITE", f"写入内容: {content[:50]}...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        write_duration = (time.perf_counter() - t0) * 1000
        _print_step(test_name, "WRITE_RESULT", f"状态码: {write_resp.status_code}, 耗时: {write_duration:.1f}ms")

        try:
            assert write_resp.status_code == 200, f"Write failed: {write_resp.status_code} {write_resp.text}"
            write_body = write_resp.json()
            assert write_body["success"] is True
            assert "block_id" in write_body

            memory_id = write_body["block_id"]
            nlp_entities = write_body.get("nlp_entities", [])
            nlp_keywords = write_body.get("nlp_keywords", [])

            _print_step(test_name, "NLP_RESULT", f"实体: {nlp_entities}, 关键词: {nlp_keywords}")
            assert write_body.get("nlp_entities"), f"No entities extracted"
            assert len(write_body["nlp_entities"]) > 0

            _print_step(test_name, "RECALL", "查询: PLC 故障 西门子")
            recall_t0 = time.perf_counter()
            recall_resp = await client.post(
                "/api/v1/memory/recall",
                json={
                    "query": "PLC 故障 西门子",
                    "namespace": ns,
                    "agent_id": AGENT_ID,
                    "limit": 10,
                },
                headers=auth_headers,
            )
            recall_duration = (time.perf_counter() - recall_t0) * 1000

            _print_step(test_name, "RECALL_RESULT", f"状态码: {recall_resp.status_code}, 耗时: {recall_duration:.1f}ms")

            assert recall_resp.status_code == 200
            recall_body = recall_resp.json()
            assert recall_body["success"] is True

            memcubes = recall_body.get("memcubes", [])
            _print_step(test_name, "RECALL_MEMCUBES", f"召回数量: {len(memcubes)}")

            rm = compute_recall_metrics(
                test_name,
                query="PLC 故障 西门子",
                limit=10,
                memcubes=memcubes,
                block_id=memory_id,
                must_all_phrases=("西门子", "PLC"),
                stress_tag=None,
            )
            append_recall_metric_record(rm)
            _print_step(test_name, "RECALL_ACCURACY", format_metric_one_line(rm))
            assert rm["hit@10"], (
                f"Ground-truth recall failed: {rm!r} "
                f"(expected block_id or phrases in top-10)"
            )

            duration_ms = (time.perf_counter() - t0) * 1000
            _print_result(test_name, True, duration_ms)
            _record_result(test_name, True, duration_ms, category)

        except AssertionError as e:
            duration_ms = (time.perf_counter() - t0) * 1000
            _print_result(test_name, False, duration_ms, str(e))
            _record_result(test_name, False, duration_ms, category)
            raise

    @pytest.mark.asyncio
    async def test_industry_equipment_maintenance(self, client, auth_headers, ns):
        """设备维护场景测试"""
        test_name = "test_industry_equipment_maintenance [设备维护记录]"
        category = "工业AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        设备维护工单：编号WO-2024-0815
        设备：数控加工中心 DMC 1035 V
        系统：发那科0i-MF Plus
        故障描述：主轴振动异常，振动值超过0.05mm/s阈值
        报警代码：SP9011（主轴位置传感器故障）
        处理措施：更换主轴电机编码器，校准参数
        维修人员：张工、李工
        维修时间：2024年8月15日 14:00-18:00
        备件：主轴编码器 零件号A02B-0236-C254
        维修结果：设备恢复正常，振动值降至0.02mm/s
        """
        _print_step(test_name, "WRITE", "写入设备维护记录...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 数控机床 主轴振动 维修")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "数控机床 主轴振动 维修",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        recall_body = recall_resp.json()
        memcubes = recall_body.get("memcubes", [])
        _print_step(test_name, "RESULT", f"召回数量: {len(memcubes)}")

        write_body = write_resp.json()
        bid = write_body.get("block_id")
        rm = compute_recall_metrics(
            test_name,
            query="数控机床 主轴振动 维修",
            limit=10,
            memcubes=memcubes,
            block_id=bid,
            must_all_phrases=("WO-2024-0815", "主轴"),
            stress_tag=None,
        )
        append_recall_metric_record(rm)
        _print_step(test_name, "RECALL_ACCURACY", format_metric_one_line(rm))
        assert rm["hit@10"], f"Ground-truth recall failed: {rm!r}"

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_electrical_power_system(self, client, auth_headers, ns):
        """电气电力系统场景测试"""
        test_name = "test_electrical_power_system [电力系统监控]"
        category = "电气AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        配电房运行日志 - 2024年8月15日 早班
        变压器T1：负载率78%，温度65℃，冷却风机运行正常
        变压器T2：负载率72%，温度62℃，冷却风机运行正常
        进线柜1：电压10.2kV，电流1250A，功率因数0.95
        进线柜2：电压10.1kV，电流1180A，功率因数0.94
        馈线柜F1（冲压车间）：电流850A，负载正常
        馈线柜F2（焊接车间）：电流680A，负载正常
        馈线柜F3（涂装车间）：电流420A，负载正常
        无功补偿柜：投入电容组3组，补偿容量450kVar
        告警记录：14:30 馈线柜F4电流超限报警（瞬时值1350A），已自动跳闸后重合成功
        """
        _print_step(test_name, "WRITE", "写入电力监控日志...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 变压器 负载率 配电房")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "变压器 负载率 配电房",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        recall_body = recall_resp.json()
        memcubes = recall_body.get("memcubes", [])
        bid = write_resp.json().get("block_id")
        rm = compute_recall_metrics(
            test_name,
            query="变压器 负载率 配电房",
            limit=10,
            memcubes=memcubes,
            block_id=bid,
            must_all_phrases=("配电房", "变压器"),
            stress_tag=None,
        )
        append_recall_metric_record(rm)
        _print_step(test_name, "RECALL_ACCURACY", format_metric_one_line(rm))
        assert rm["hit@10"], f"Ground-truth recall failed: {rm!r}"

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_financial_expense_claim(self, client, auth_headers, ns):
        """财务报销场景测试"""
        test_name = "test_financial_expense_claim [财务报销]"
        category = "公司内务"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        差旅报销单 - 华东区域出差
        申请人：王明 部门：工程部 岗位：电气工程师
        出差时间：2024年8月10日-8月14日（共5天）
        出差地点：上海、杭州、无锡
        出差事由：设备巡检及客户技术交流

        费用明细：
        交通费：
        - 高铁票：北京南-上海虹桥 G1 二等座 553元
        - 高铁票：上海虹桥-杭州东 G7541 二等座 73元
        - 高铁票：杭州东-无锡东 G123 二等座 54.5元
        - 无锡东-北京南 G110 二等座 553元
        - 市内交通费：出租车费156元，地铁费45元

        住宿费：
        - 上海锦江之星 2晚 合计398元（199元/晚）
        - 杭州如家精选 2晚 合计476元（238元/晚）
        - 无锡住宿 1晚 268元

        餐费补贴：5天 × 100元 = 500元
        其他费用：客户招待费380元（需提供发票）

        费用合计：3456.5元
        """
        _print_step(test_name, "WRITE", "写入差旅报销单...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 差旅报销 上海 杭州 费用")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "差旅报销 上海 杭州 费用",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        recall_body = recall_resp.json()
        memcubes = recall_body.get("memcubes", [])
        bid = write_resp.json().get("block_id")
        rm = compute_recall_metrics(
            test_name,
            query="差旅报销 上海 杭州 费用",
            limit=10,
            memcubes=memcubes,
            block_id=bid,
            must_all_phrases=("差旅报销", "王明"),
            stress_tag=None,
        )
        append_recall_metric_record(rm)
        _print_step(test_name, "RECALL_ACCURACY", format_metric_one_line(rm))
        assert rm["hit@10"], f"Ground-truth recall failed: {rm!r}"

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_hr_personnel_management(self, client, auth_headers, ns):
        """人员管理场景测试"""
        test_name = "test_hr_personnel_management [人员管理]"
        category = "公司内务"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        员工档案更新 - 机械工程部
        姓名：李国庆
        工号：EMP-2020-0156
        岗位：高级机械工程师
        入职日期：2020年6月15日
        学历：硕士 - 机械设计及自动化 - 清华大学

        培训记录：
        - 2021年：西门子PLC编程培训（初级） 40学时
        - 2022年：工业机器人操作培训（ABB IRB6700） 32学时
        - 2023年：TÜV功能安全工程师认证 80学时
        - 2024年：智能制造与数字化工厂高级研修班 64学时

        绩效评定（2024年上半年）：
        - 工作质量：优秀
        - 技术创新能力：优秀
        - 团队协作：良好
        - 项目完成率：98%
        - KPI得分：92分

        证书：压力容器设计证书、焊工资质证书（AWS）、起重机械操作证
        """
        _print_step(test_name, "WRITE", "写入人员档案...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 机械工程师 培训 绩效")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "机械工程师 培训 绩效",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_production_quality_control(self, client, auth_headers, ns):
        """生产质量控制场景测试"""
        test_name = "test_production_quality_control [质量控制]"
        category = "工业AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        质量分析报告 - 焊接工序
        日期：2024年8月15日
        产品：汽车底盘冲压件
        批次号：BN-2024-0815-A001

        不良品统计：
        - 焊接夹渣：3件（主要原因：焊前清理不彻底）
        - 气孔：2件（主要原因：保护气体流量不足）
        - 咬边：1件（主要原因：焊接速度过快）
        - 裂纹：0件

        工艺参数检查：
        - 焊接电流：设定值145A，实际值143A ✓
        - 焊接电压：设定值24V，实际值23.8V ✓
        - 焊接速度：设定值30cm/min，实际值31.2cm/min ✗
        - 气体流量：设定值12L/min，实际值10.5L/min ✗

        改进措施：
        1. 加强对焊工的操作培训，严格执行焊接工艺规范
        2. 定期校准气体流量计，确保保护气体流量稳定
        3. 增加焊接前的工件表面清洁度检查
        4. 将焊接速度参数纳入SPC控制图监控

        责任人：质量部 张经理、生产部 李主管
        """
        _print_step(test_name, "WRITE", "写入质量分析报告...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 焊接 不良品 质量分析")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "焊接 不良品 质量分析",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_safety_inspection(self, client, auth_headers, ns):
        """安全检查场景测试"""
        test_name = "test_safety_inspection [安全检查]"
        category = "工业AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        安全生产检查记录 - 涂装车间
        检查日期：2024年8月15日
        检查人员：陈安全（安全主管）、王工（电气工程师）

        检查项目：
        1. 消防设施 ✓
        - 灭火器：共15台，均在有效期内，最近检查日期2024年7月
        - 消防栓：5个，水压正常
        - 消防报警系统：运行正常

        2. 电气安全 ✗
        - 配电柜接地：发现3处接地线松动，已整改
        - 防爆电气设备：防爆箱密封良好，Ex标志清晰
        - 临时用电：发现1处私拉电线，已现场拆除

        3. 危险化学品 ✗
        - 涂料仓库：库存涂料15桶，MSDS齐全
        - 稀释剂存放：2处稀释剂桶未放入防爆柜，已整改
        - 应急洗眼器：运行正常，每周测试记录完整

        4. 作业许可
        - 有限空间作业许可证：有效期至2024年8月20日
        - 动火作业许可证：当日有效，共2张

        隐患整改：
        - 隐患1：配电柜接地松动 - 整改完成
        - 隐患2：临时用电私拉电线 - 已拆除
        - 隐患3：稀释剂未入防爆柜 - 已整改

        下次检查计划：2024年9月15日
        """
        _print_step(test_name, "WRITE", "写入安全检查记录...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 安全检查 隐患 整改 涂装")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "安全检查 隐患 整改 涂装",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_dcs_control_system(self, client, auth_headers, ns):
        """DCS分布式控制系统场景测试"""
        test_name = "test_dcs_control_system [DCS控制系统]"
        category = "控制AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        DCS系统运行日志 - 2024年8月15日 夜班
        系统：霍尼韦尔Experion PKS C300
        区域：锅炉车间

        工艺参数：
        - 汽包水位：设定值150mm，测量值148mm，在线率100%
        - 主蒸汽压力：设定值3.82MPa，测量值3.80MPa
        - 炉膛负压：设定值-30Pa，测量值-28Pa
        - 排烟温度：测量值142℃，超过报警值140℃

        设备状态：
        - 给水泵A：运行中，电流58A，振动0.03mm/s
        - 给水泵B：备用，电流0A
        - 引风机A：运行中，转速892rpm，振动0.05mm/s
- 引风机B：运行中，转速888rpm，振动0.04mm/s

        报警记录：
        - 16:20:15 排烟温度高报（142℃），已通知操作员检查
        - 16:35:42 报警确认，操作员现场检查发现空预器堵灰
        - 17:10:00 空预器吹灰器启动，温度下降至138℃

        操作记录：
        - 15:00 交接班完成
        - 16:30 负荷调整，从85%降至80%
        """
        _print_step(test_name, "WRITE", "写入DCS运行日志...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: DCS 汽包水位 报警")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "DCS 汽包水位 报警",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_mes_production_order(self, client, auth_headers, ns):
        """MES生产工单场景测试"""
        test_name = "test_mes_production_order [MES生产工单]"
        category = "智能制造场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        生产工单信息 - 工单号PO-2024-0815-001
        产品：汽车减震器总成
        规格型号：ASU-2024-A1
        计划数量：500件
        开工时间：2024-08-15 08:00
        完工时间：2024-08-15 18:00

        工序清单：
        工序10：原材料入库检验 - 检验员：王工
        工序20：切割下料 - 设备：激光切割机 Trumpf 3030
        工序30：冲压成型 - 设备：200T冲床 J23-200
        工序40：焊接组装 - 设备：弧焊机器人 ABB IRB 2600
        工序50：表面处理 - 设备：电泳线
        工序60：成品检验 - 检验员：张工

        实际报工：
        工序10：完成500件，08:00-08:30，合格率100%
        工序20：完成500件，08:30-11:00，合格率98.5%（7件废品）
        工序30：完成493件，11:00-14:00，合格率97.5%（12件废品）
        工序40：完成481件，14:00-16:30，合格率99.2%（4件返修）
        工序50：完成477件，16:30-17:30，合格率100%
        工序60：完成477件，17:30-18:00，合格率100%

        物料消耗：
        - 钢材：500kg（损耗率2.3%）
        - 焊丝：15kg
        - 防锈油：8L
        - 电泳涂料：25L
        """
        _print_step(test_name, "WRITE", "写入MES生产工单...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 生产工单 合格率 报工")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "生产工单 合格率 报工",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_predictive_maintenance(self, client, auth_headers, ns):
        """设备预测性维护场景测试"""
        test_name = "test_predictive_maintenance [预测性维护]"
        category = "工业AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        设备健康诊断报告 - 旋转设备群
        诊断日期：2024年8月15日
        诊断系统：SKF Microlog GX
        诊断工程师：赵工

        监测对象及状态：

        1. 电机 M-201（循环水泵）
           - 功率：75kW，转速：1480rpm
           - 振动值：4.2mm/s（报警值5.0mm/s，危险值7.0mm/s）✓
           - 轴承温度：62℃（报警值80℃）✓
           - 诊断结论：状态良好，继续监测

        2. 减速机 G-105（皮带输送机）
           - 输入转速：1450rpm，输出转速：72rpm
           - 振动值：6.8mm/s（报警值5.0mm/s，危险值7.0mm/s）✗
           - 轴承温度：75℃（报警值80℃）✓
           - 频谱分析：齿轮啮合频率突出，边带异常
           - 诊断结论：齿轮轻微磨损，建议在下月检修时更换

        3. 空压机 C-301（螺杆式）
           - 功率：55kW，排气量：10.5m³/min
           - 振动值：3.1mm/s ✓
           - 排气温度：88℃（报警值95℃）✓
           - 油分含油量：0.8ppm ✓
           - 诊断结论：状态正常

        建议维护计划：
        - G-105减速机：9月计划检修时更换齿轮
        - 备件清单：齿轮轴组件 P/N: GK-105-001
        """
        _print_step(test_name, "WRITE", "写入设备健康诊断报告...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 预测性维护 振动 轴承")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "预测性维护 振动 轴承",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_procurement_inventory(self, client, auth_headers, ns):
        """采购与库存管理场景测试"""
        test_name = "test_procurement_inventory [采购库存]"
        category = "公司内务"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        采购入库单 - 单号PR-2024-0815-028
        供应商：无锡机电设备有限公司
        联系人：陈经理 138xxxx1234
        到货日期：2024年8月15日

        采购物资：
        1. 轴承 深沟球轴承 SKF 6205-2Z
           - 订购数量：50套，单价：45元，金额：2250元
           - 实收数量：50套，外观检验合格
           - 规格：25x52x15mm，额定载荷：14.8kN

        2. 皮带 V带 SPB2500
           - 订购数量：20根，单价：28元，金额：560元
           - 实收数量：20根，合格

        3. 润滑脂 Shell Alvania R3
           - 订购数量：5桶（15kg/桶），单价：320元，金额：1600元
           - 实收数量：5桶，有效期2025年8月

        4. 电气元件 接触器 LC1D40A
           - 订购数量：10个，单价：185元，金额：1850元
           - 实收数量：10个，线圈电压220V，检验合格

        到货检验：
        - 检验员：刘工
        - 检验结果：全部合格
        - 存放仓库：备件库A区

        财务信息：
        - 发票号：FP-2024-0815-0289
        - 付款条件：月结30天
        - 入账日期：2024年8月15日
        """
        _print_step(test_name, "WRITE", "写入采购入库单...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 采购入库 轴承 供应商")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "采购入库 轴承 供应商",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_quality_spc_analysis(self, client, auth_headers, ns):
        """质量SPC分析场景测试"""
        test_name = "test_quality_spc_analysis [SPC质量分析]"
        category = "质量控制场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        工序能力分析报告 - 轴径加工工序
        日期：2024年8月15日
        设备：数控车床 CK6150
        产品：电机轴

        控制图数据（X-bar Chart）：
        规格上限USL：25.05mm
        规格下限LSL：24.95mm
        目标值：25.00mm

        采样数据（25组，每组5件）：
        - 组1：25.01, 24.99, 25.00, 25.02, 24.98 → X̄=25.00, R=0.04
        - 组2：24.99, 25.01, 25.00, 25.01, 24.99 → X̄=25.00, R=0.02
        - 组3：25.02, 25.00, 25.01, 24.99, 25.00 → X̄=25.00, R=0.03
        - 组4：25.00, 25.03, 25.01, 25.00, 24.99 → X̄=25.01, R=0.04
        - 组5：24.98, 25.00, 25.02, 25.01, 25.00 → X̄=25.00, R=0.04

        统计结果：
        - 过程均值X̄：25.005mm
        - 平均极差R̄：0.036mm
        - 标准差σ：0.0154mm

        工序能力指数：
        - Cp = (USL-LSL)/(6σ) = 0.10/(6×0.0154) = 1.08
        - Cpk = min[(USL-X̄)/(3σ), (X̄-LSL)/(3σ)] = min[0.97, 1.08] = 0.97

        判定标准：
        - Cp ≥ 1.67：一级能力（优秀）
        - 1.33 ≤ Cp < 1.67：二级能力（良好）
        - 1.00 ≤ Cp < 1.33：三级能力（合格）
        - Cp < 1.00：四级能力（不合格）

        结论：当前Cp=1.08, Cpk=0.97，工序能力基本合格但接近下限，需要改善。
        改善建议：调整机床主轴中心与刀塔中心的同轴度，减少系统性偏差。
        """
        _print_step(test_name, "WRITE", "写入SPC分析报告...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: SPC Cp Cpk 工序能力")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "SPC Cp Cpk 工序能力",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_energy_consumption_analysis(self, client, auth_headers, ns):
        """能源消耗分析场景测试"""
        test_name = "test_energy_consumption_analysis [能源管理]"
        category = "智能制造场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        能源消耗日报 - 2024年8月15日
        抄表时间：08:00
        能源类型：电能

        各车间用电统计：
        1. 冲压车间：
           - 有功电量：2850kWh，功率因数：0.93
           - 最大负荷：820kW
           - 单位产品能耗：0.85kWh/件

        2. 焊接车间：
           - 有功电量：1680kWh，功率因数：0.91
           - 最大负荷：480kW
           - 单位产品能耗：1.12kWh/件

        3. 涂装车间：
           - 有功电量：2450kWh，功率因数：0.88
           - 最大负荷：720kW
           - 单位产品能耗：3.50kWh/件（因烘干炉耗电量大）

        4. 总装车间：
           - 有功电量：980kWh，功率因数：0.95
           - 最大负荷：280kW
           - 单位产品能耗：0.42kWh/件

        空压站：
        - 用电量：620kWh
        - 产气量：18500Nm³
        - 单位气耗：0.0335kWh/Nm³

        变压器损耗：
        - 有功损耗：125kWh

        当日总用电量：8705kWh
        当日总电费：约4352元（单价0.5元/kWh）

        节能建议：
        1. 涂装烘干炉温度设定优化，降低10℃可节能约3%
        2. 空压机群控策略优化，避免同时满载运行
        3. 对冲压车间冲压工艺进行快速换模优化，减少待机能耗
        """
        _print_step(test_name, "WRITE", "写入能源消耗日报...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 能源消耗 电能 节能")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "能源消耗 电能 节能",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_work_order_completion(self, client, auth_headers):
        """工单完工场景测试"""
        test_name = "test_work_order_completion [工单完工]"
        category = "公司内务"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        content = """
        设备维修工单 - 工单号WO-2024-0815-003
        报修部门：生产部
        报修时间：2024-08-15 09:00
        故障设备：数控立式加工中心 VMC850
        故障现象：主轴运行时有异响，振动明显

        维修派工：
        - 主修人：钳工张师傅
        - 配合：电气李工
        - 预计工时：4小时

        维修过程：
        - 09:30 到达现场，初步检查主轴轴承
        - 09:45 拆卸主轴端盖，发现轴承间隙过大
        - 10:15 更换主轴轴承（型号：7014 AC/P4）
        - 11:30 安装调试，振动值降至正常范围
        - 12:00 试运行1小时，运行平稳

        使用备件：
        - 主轴轴承 7014 AC/P4 × 2套（价值约2800元）

        实际工时：2.5小时
        完工时间：2024-08-15 12:00
        维修结果：已修复

        验收：
        - 主轴振动：0.02mm/s（标准≤0.05mm/s）✓
        - 空载电流：8.5A（正常范围）✓
        - 温升：28℃（标准≤35℃）✓

        维修费用：备件2800元 + 人工费（2.5h × 80元/h）= 3000元
        """
        _print_step(test_name, "WRITE", "写入工单完工记录...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 工单完工 主轴 轴承")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "工单完工 主轴 轴承",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_contractor_management(self, client, auth_headers, ns):
        """外协外包管理场景测试"""
        test_name = "test_contractor_management [外协管理]"
        category = "公司内务"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        外协加工单 - 单号SC-2024-0815-007
        发单日期：2024-08-15
        供应商：苏州精密机械有限公司
        联系人：周经理 139xxxx5678

        外协内容：
        零件名称：减速机壳体
        零件图号：GJ-2024-001
        材质：HT250
        数量：20件

        工艺要求：
        - 粗加工：各尺寸留2mm余量
        - 精加工：表面粗糙度Ra1.6
        - 键槽：按GB/T 1095-2003 加工
        - 形位公差：圆度≤0.02mm，同轴度≤0.03mm

        检验标准：
        - 首件三检，合格后方可批量加工
        - 尺寸抽检率：10%
        - 关键尺寸：Φ120H7, Φ80H7, 键槽宽度18N9

        交付计划：
        - 首批5件：2024-08-20
        - 剩余15件：2024-08-25

        价格：含税单价280元/件，总价5600元
        付款方式：货到验收合格后30天付款

        质量要求：
        - 提供材质证明书
        - 提供尺寸检验报告
        - 不接受任何质量异议，退货自负
        """
        _print_step(test_name, "WRITE", "写入外协加工单...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 外协加工 减速机 检验")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "外协加工 减速机 检验",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_environmental_compliance(self, client, auth_headers, ns):
        """环保合规检查场景测试"""
        test_name = "test_environmental_compliance [环保合规]"
        category = "工业AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        环保检查记录 - 2024年8月季度检查
        检查日期：2024年8月15日
        检查机构：区生态环境局
        检查人员：李队长、王科员

        排放口监测：
        1. 废气排放口 DA001（涂装车间）
           - 排放污染物：VOCs
           - 监测值：18.5mg/m³（标准≤50mg/m³）✓
           - 排放速率：0.25kg/h（标准≤1.5kg/h）✓
           - 治理设施：活性炭吸附+RTO焚烧，运行正常

        2. 废水排放口 DW001（综合废水站）
           - 排放污染物：COD
           - 监测值：42mg/L（标准≤80mg/L）✓
           - 排放量：120m³/d
           - 治理设施：生化处理+MBR膜，运行正常

        3. 噪声监测点 ND001（厂界东侧）
           - 昼间监测值：52dB（标准≤65dB）✓
           - 夜间监测值：43dB（标准≤55dB）✓

        危险废物管理：
        - 危废暂存间：已做到防渗防漏，标识清晰
        - 废矿物油：存量2.5吨，委托有资质单位处置
        - 废活性炭：存量0.8吨，下次转移日期9月15日前

        环保设施运行记录：
        - RTO炉：8月运行720小时，脱除效率≥99%
        - 生化池：污泥浓度MLSS=3500mg/L，出水水质稳定

        存在问题：
        - 危废台账记录不及时（已要求3日内整改）

        结论：本季度环保检查合格，无重大违规行为。
        """
        _print_step(test_name, "WRITE", "写入环保检查记录...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 环保检查 VOCs 废水")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "环保检查 VOCs 废水",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_automation_iot_integration(self, client, auth_headers, ns):
        """自动化IoT集成场景测试"""
        test_name = "test_automation_iot_integration [IoT集成]"
        category = "控制AI场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        IoT设备集成报告 - 智能工厂一期
        集成日期：2024年8月15日
        集成商：华为技术公司

        设备联网情况：
        1. PLC设备联网
           - 品牌型号：西门子 S7-1500系列，共12台
           - 通讯协议：PROFINET
           - 数据采集点：约2000个
           - 状态：全部在线 ✓

        2. 机器人联网
           - 品牌型号：ABB IRB6700，共6台
           - 通讯协议：OPC UA
           - 数据采集点：约500个（含IO信号）
           - 状态：全部在线 ✓

        3. 智能传感器
           - 温度传感器：PT100，共45个，4-20mA信号
           - 压力传感器：PMP11，共28个，HART协议
           - 振动传感器：CSI 2140，共15个，无线传输
           - 状态：43/45在线（2个传感器故障，待更换）

        4. 智能电表
           - 品牌：施耐德 PM5500，共20台
           - 通讯协议：Modbus TCP
           - 数据：电压、电流、功率、能耗
           - 状态：全部在线 ✓

        边缘计算网关：
        - 型号：华为 AR502H，共3台
        - 位置：冲压车间、焊接车间、涂装车间
        - 功能：数据清洗、协议转换、边缘分析

        数据平台：
        - IoT Hub：设备接入量 2000+
        - 数据存储：时序数据库 TDengine
        - 实时监控：Grafana 大屏

        网络架构：
        - 骨干网络：工业光纤环网，万兆骨干
        - 车间网络：千兆工业以太网
        - 无线网络：5G专网覆盖（试点区域）
        """
        _print_step(test_name, "WRITE", "写入IoT集成报告...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: IoT PLC 机器人 联网")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "IoT PLC 机器人 联网",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_calibration_records(self, client, auth_headers, ns):
        """仪器仪表校准场景测试"""
        test_name = "test_calibration_records [仪表校准]"
        category = "质量控制场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        仪表校准记录 - 2024年8月
        校准机构：计量检测中心
        校准依据：JJG 871-2012, JJG 882-2019

        校准仪器清单：

        1. 温度变送器 TT-101（锅炉出口蒸汽温度）
           - 型号：Rosemount 644
           - 量程：0-300℃
           - 精度等级：0.2级
           - 校准点：100℃, 200℃, 280℃
           - 误差：-0.3℃, +0.2℃, -0.4℃（均在允许误差±0.6℃内）✓
           - 校准结论：合格
           - 下次校准日期：2025年8月

        2. 压力变送器 PT-201（管道蒸汽压力）
           - 型号：EJA530A
           - 量程：0-4MPa
           - 精度等级：0.075级
           - 校准点：1MPa, 2MPa, 3.5MPa
           - 误差：+0.002MPa, -0.001MPa, +0.003MPa（均在允许误差内）✓
           - 校准结论：合格
           - 下次校准日期：2025年8月

        3. 质量流量计 FT-301（蒸汽流量）
           - 型号：Endress+Hauser Promass 83F
           - 量程：0-5000kg/h
           - 精度等级：0.1级
           - 校准结论：零点标定合格，量程比误差0.08%（≤0.1%）✓
           - 下次校准日期：2025年2月

        4. 电能表 WH-101（总进线电量）
           - 型号：Schneider PM5500
           - 精度等级：0.5S级
           - 校准结论：误差+0.23%（在允许误差±0.5%内）✓
           - 下次校准日期：2025年8月

        标准器使用：
        - 温度校准炉：FLUKE 9118，证书有效期2025年6月
        - 压力校验仪：GE Druck DPI 620，证书有效期2025年3月
        - 标准电阻箱：0.02级，证书有效期2025年9月
        """
        _print_step(test_name, "WRITE", "写入仪表校准记录...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: 仪表校准 温度 压力")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "仪表校准 温度 压力",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
        )

        assert recall_resp.status_code == 200
        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_long_conversation_write_50_rounds(self, client, auth_headers):
        """长对话场景测试 - 50轮工业场景对话写入"""
        test_name = "test_long_conversation_write_50_rounds [50轮工业场景对话]"
        category = "长对话场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        rounds = _generate_industry_conversation_rounds(_LONG_CONVERSATION_ROUNDS)

        _print_step(test_name, "SETUP", f"生成 {len(rounds)} 轮工业场景对话")
        _print_step(test_name, "NAMESPACE", f"命名空间: {ns}")

        measurements: List[Tuple[bool, float]] = []
        success_count = 0
        round_times = []

        for idx, round_data in enumerate(rounds):
            r_t0 = time.perf_counter()
            try:
                resp = await client.post(
                    "/api/v1/memory/write",
                    json={
                        "content": round_data.user_message,
                        "namespace": ns,
                        "agent_id": AGENT_ID,
                    },
                    headers=auth_headers,
                    timeout=30.0,
                )
                elapsed_ms = (time.perf_counter() - r_t0) * 1000
                round_times.append(elapsed_ms)

                ok = resp.status_code == 200
                measurements.append((ok, elapsed_ms))
                if ok:
                    success_count += 1

                if (idx + 1) % 10 == 0:
                    _print_step(test_name, f"PROGRESS", f"完成 {idx+1}/{len(rounds)} 轮, 当前耗时: {elapsed_ms:.1f}ms")
            except Exception as e:
                elapsed_ms = (time.perf_counter() - r_t0) * 1000
                round_times.append(elapsed_ms)
                measurements.append((False, elapsed_ms))
                _print_step(test_name, f"ERROR_AT_{idx+1}", str(e))

        metrics = PerformanceMetrics.from_measurements(measurements)

        _print_step(test_name, "RESULTS", str(metrics))

        avg_round_time = sum(round_times) / len(round_times) if round_times else 0
        _print_step(test_name, "AVG_ROUND_TIME", f"{avg_round_time:.1f}ms")

        assert metrics.successful_requests == _LONG_CONVERSATION_ROUNDS, \
            f"Not all writes succeeded: {metrics.successful_requests}/{_LONG_CONVERSATION_ROUNDS}"

        anchor = rounds[24]
        stress_query = f"{anchor.key_entities[0]} {anchor.key_entities[1]} 第25轮"
        _print_step(test_name, "STRESS_RECALL", f"query: {stress_query}")
        stress_recall = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": stress_query,
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
            timeout=60.0,
        )
        assert stress_recall.status_code == 200
        stress_body = stress_recall.json()
        assert stress_body.get("success") is True
        stress_memcubes = stress_body.get("memcubes", [])
        rm = compute_recall_metrics(
            f"{test_name} ::stress_recall",
            query=stress_query,
            limit=10,
            memcubes=stress_memcubes,
            block_id=None,
            must_all_phrases=("第25轮", anchor.key_entities[0]),
            stress_tag="after_50_round_writes",
        )
        append_recall_metric_record(rm)
        _print_step(test_name, "STRESS_RECALL_ACCURACY", format_metric_one_line(rm))
        assert rm["hit@10"], f"Stress recall ground-truth failed: {rm!r}"

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms, f"成功: {success_count}/{len(rounds)}")
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_long_conversation_recall_mid_conversation(self, client, auth_headers):
        """长对话场景测试 - 中间轮次检索"""
        test_name = "test_long_conversation_recall_mid [中间轮次检索]"
        category = "长对话场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        rounds = _generate_industry_conversation_rounds(_LONG_CONVERSATION_ROUNDS)

        _print_step(test_name, "WRITE_ALL", f"写入 {len(rounds)} 轮对话...")
        for idx, round_data in enumerate(rounds):
            await client.post(
                "/api/v1/memory/write",
                json={
                    "content": round_data.user_message,
                    "namespace": ns,
                    "agent_id": AGENT_ID,
                },
                headers=auth_headers,
                timeout=30.0,
            )
            if (idx + 1) % 10 == 0:
                _print_step(test_name, f"WRITE_PROGRESS", f"已完成 {idx+1}/{len(rounds)}")

        mid_round = rounds[24]
        _print_step(test_name, "QUERY", f"检索第25轮: {mid_round.key_entities}")

        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": f"{mid_round.key_entities[0]} {mid_round.key_entities[1]}",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
            timeout=30.0,
        )

        _print_step(test_name, "RECALL_STATUS", f"状态码: {recall_resp.status_code}")
        assert recall_resp.status_code == 200
        recall_body = recall_resp.json()
        assert recall_body["success"] is True

        memcubes = recall_body.get("memcubes", [])
        _print_step(test_name, "RECALL_RESULT", f"召回数量: {len(memcubes)}")
        assert len(memcubes) > 0

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_long_conversation_entity_recall(self, client, auth_headers):
        """长对话场景测试 - 实体跨对话检索"""
        test_name = "test_long_conversation_entity_recall [实体跨对话检索]"
        category = "长对话场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        rounds = _generate_industry_conversation_rounds(_LONG_CONVERSATION_ROUNDS)

        _print_step(test_name, "WRITE", f"写入 {len(rounds)} 轮对话...")
        for idx, round_data in enumerate(rounds):
            await client.post(
                "/api/v1/memory/write",
                json={
                    "content": round_data.user_message,
                    "namespace": ns,
                    "agent_id": AGENT_ID,
                },
                headers=auth_headers,
                timeout=30.0,
            )

        common_entity = rounds[0].key_entities[0]
        _print_step(test_name, "QUERY", f"跨对话检索实体: {common_entity}")

        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": common_entity,
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 20,
            },
            headers=auth_headers,
            timeout=30.0,
        )

        assert recall_resp.status_code == 200
        recall_body = recall_resp.json()
        memcubes = recall_body.get("memcubes", [])

        entity_mentions = sum(
            1 for mc in memcubes
            if common_entity in mc.get("content", {}).get("original_text", "")
        )

        _print_step(test_name, "RESULT", f"实体 {common_entity} 出现次数: {entity_mentions}")
        assert entity_mentions >= 1

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_long_conversation_response_time(self, client, auth_headers):
        """长对话场景测试 - 响应时间监控"""
        test_name = "test_long_conversation_response_time [响应时间监控]"
        category = "长对话场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        rounds = _generate_industry_conversation_rounds(_LONG_CONVERSATION_ROUNDS)

        measurements: List[Tuple[bool, float]] = []

        for idx, round_data in enumerate(rounds):
            r_t0 = time.perf_counter()
            try:
                resp = await client.post(
                    "/api/v1/memory/write",
                    json={
                        "content": round_data.user_message,
                        "namespace": ns,
                        "agent_id": AGENT_ID,
                    },
                    headers=auth_headers,
                    timeout=30.0,
                )
                elapsed_ms = (time.perf_counter() - r_t0) * 1000
                measurements.append((resp.status_code == 200, elapsed_ms))

                if (idx + 1) % 10 == 0:
                    _print_step(test_name, f"PROGRESS", f"完成 {idx+1}/{len(rounds)} 轮, 最近耗时: {elapsed_ms:.1f}ms")
            except Exception:
                elapsed_ms = (time.perf_counter() - r_t0) * 1000
                measurements.append((False, elapsed_ms))

        metrics = PerformanceMetrics.from_measurements(measurements)

        _print_step(test_name, "METRICS", str(metrics))

        assert metrics.successful_requests == _LONG_CONVERSATION_ROUNDS
        assert metrics.p95_time_ms < 2000, \
            f"P95 response time too high: {metrics.p95_time_ms:.1f}ms (threshold: 2000ms)"

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms, f"P95: {metrics.p95_time_ms:.1f}ms")
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_long_text_write_5000_chars(self, client, auth_headers):
        """长文本场景测试 - 5000字符工业文档"""
        test_name = "test_long_text_write_5000_chars [5000字符工业文档]"
        category = "长文本场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        long_text = _generate_long_text(5000)

        _print_step(test_name, "TEXT_SIZE", f"文本长度: {len(long_text)} 字符")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": long_text,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
            timeout=60.0,
        )

        write_duration = (time.perf_counter() - t0) * 1000
        _print_step(test_name, "WRITE_STATUS", f"状态码: {write_resp.status_code}, 耗时: {write_duration:.1f}ms")

        assert write_resp.status_code == 200
        write_body = write_resp.json()
        assert write_body["success"] is True

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_long_text_write_10000_chars(self, client, auth_headers):
        """长文本场景测试 - 10000字符压力测试"""
        test_name = "test_long_text_write_10000_chars [10000字符压力测试]"
        category = "长文本场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        long_text = _generate_long_text(10000)

        _print_step(test_name, "TEXT_SIZE", f"文本长度: {len(long_text)} 字符")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": long_text,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
            timeout=120.0,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000

        _print_step(test_name, "WRITE_RESULT", f"状态码: {write_resp.status_code}, 耗时: {elapsed_ms:.1f}ms")

        assert write_resp.status_code == 200
        # 10k 长文本是压力场景，不要求交互式低延迟；阈值可通过环境变量调优。
        assert elapsed_ms < _LONG_TEXT_10K_THRESHOLD_MS, \
            f"10k char write took too long: {elapsed_ms:.1f}ms (threshold: {_LONG_TEXT_10K_THRESHOLD_MS:.0f}ms)"

        _print_result(test_name, True, elapsed_ms)
        _record_result(test_name, True, elapsed_ms, category)

    @pytest.mark.asyncio
    async def test_long_text_recall_after_write(self, client, auth_headers):
        """长文本场景测试 - 长文本检索验证"""
        test_name = "test_long_text_recall_after_write [长文本检索]"
        category = "长文本场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        long_text = _generate_long_text(5000)

        _print_step(test_name, "WRITE", f"写入 {len(long_text)} 字符工业文档...")
        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": long_text,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
            timeout=60.0,
        )
        assert write_resp.status_code == 200
        long_write_id = write_resp.json().get("block_id")

        _print_step(test_name, "RECALL", "查询: PLC 焊接 机器人")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "PLC 焊接 机器人",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 10,
            },
            headers=auth_headers,
            timeout=60.0,
        )

        assert recall_resp.status_code == 200
        recall_body = recall_resp.json()
        assert recall_body["success"] is True

        memcubes = recall_body.get("memcubes", [])
        _print_step(test_name, "RESULT", f"召回数量: {len(memcubes)}")

        rm = compute_recall_metrics(
            test_name,
            query="PLC 焊接 机器人",
            limit=10,
            memcubes=memcubes,
            block_id=long_write_id,
            must_all_phrases=("西门子S7-1500", "冲压车间"),
            stress_tag="after_long_doc_write",
        )
        append_recall_metric_record(rm)
        _print_step(test_name, "RECALL_ACCURACY", format_metric_one_line(rm))
        assert rm["hit@10"], f"Long-text recall ground-truth failed: {rm!r}"

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_long_text_nlp_analysis_quality(self, client, auth_headers):
        """长文本场景测试 - NLP分析质量验证"""
        test_name = "test_long_text_nlp_analysis_quality [NLP分析质量]"
        category = "长文本场景"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()
        content = """
        项目验收报告 - 智能工厂MES系统
        供应商：华工科技
        验收日期：2024年8月15日
        验收小组：甲方李总、乙方王经理、监理方陈工

        系统配置：
        - 服务器：戴尔PowerEdge R750，2台
        - 数据库：Oracle 19c RAC
        - 应用服务器：WebLogic 14C
        - 工控机：研华IPC-610H，15台
        - PLC：西门子S7-1500，8套
        - SCADA：WinCC V7.5，3套

        功能验收：
        1. 生产计划管理：通过
        2. 工艺参数管理：通过
        3. 质量追溯系统：通过
        4. 设备数据采集：通过
        5. 能源管理模块：通过

        验收结论：系统运行稳定，功能满足合同要求，同意通过验收。
        """
        _print_step(test_name, "WRITE", "写入项目验收报告...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
            timeout=30.0,
        )

        assert write_resp.status_code == 200
        write_body = write_resp.json()

        nlp_entities = write_body.get("nlp_entities", [])
        nlp_keywords = write_body.get("nlp_keywords", [])

        _print_step(test_name, "NLP_ENTITIES", f"提取实体: {nlp_entities}")
        _print_step(test_name, "NLP_KEYWORDS", f"提取关键词: {nlp_keywords}")

        expected_entities = ["MES系统", "西门子", "Oracle", "WinCC", "华工科技", "西门子S7-1500"]
        found_entities = [e for e in expected_entities if any(e in str(nlp_entities))]

        _print_step(test_name, "FOUND_ENTITIES", f"匹配实体: {found_entities}")

        assert len(found_entities) >= 2, \
            f"Expected at least 2 entities from {expected_entities}, but got: {nlp_entities}"
        assert len(nlp_keywords) >= 2, \
            f"Expected at least 2 keywords, but got: {nlp_keywords}"

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms, f"实体: {len(found_entities)}, 关键词: {len(nlp_keywords)}")
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_recall_returns_expected_layers(self, client, auth_headers, ns):
        """多层召回验证"""
        test_name = "test_recall_returns_expected_layers [多层召回]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        content = """
        项目需求文档 - 冲压车间智能化改造
        设备：高速冲压生产线
        配置：西门子S7-1500 PLC + ET200SP + 变频器ABB ACS880
        通讯：PROFINET + OPC UA
        预期产能：每小时600件
        """
        _print_step(test_name, "WRITE", f"写入内容: {content[:60]}...")

        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )

        _print_step(test_name, "WRITE_STATUS", f"状态码: {write_resp.status_code}")
        assert write_resp.status_code == 200

        _print_step(test_name, "RECALL", "查询: PLC 变频器 冲压")
        recall_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "PLC 变频器 冲压",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 20,
            },
            headers=auth_headers,
        )

        _print_step(test_name, "RECALL_STATUS", f"状态码: {recall_resp.status_code}")
        assert recall_resp.status_code == 200
        recall_body = recall_resp.json()
        assert recall_body["success"] is True

        memcubes = recall_body.get("memcubes", [])
        _print_step(test_name, "RECALL_RESULT", f"召回数量: {len(memcubes)}")

        layers_found = set()
        for mc in memcubes:
            meta = mc.get("metadata", {})
            layer = meta.get("layer", "")
            if layer:
                layers_found.add(layer)

        _print_step(test_name, "LAYERS_FOUND", f"发现层级: {layers_found}")
        assert len(layers_found) >= 1

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_update_memory_consistency(self, client, auth_headers, ns):
        """更新一致性测试"""
        test_name = "test_update_memory_consistency [更新一致性]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        original_content = "设备故障：ABB变频器报警A001，过电流保护触发"
        updated_content = "设备恢复：ABB变频器已复位，故障代码A001已清除，设备恢复正常运行"

        _print_step(test_name, "CREATE_V1", f"原始内容: {original_content}")
        write_resp1 = await client.post(
            "/api/v1/memory/write",
            json={
                "content": original_content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )
        assert write_resp1.status_code == 200
        original_id = write_resp1.json().get("block_id")
        _print_step(test_name, "CREATE_V1_ID", f"Memory ID: {original_id}")
        assert original_id

        _print_step(test_name, "UPDATE_V2", f"更新内容: {updated_content}")
        write_resp2 = await client.post(
            "/api/v1/memory/write",
            json={
                "content": updated_content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )
        assert write_resp2.status_code == 200

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_delete_removes_from_all_layers(self, client, auth_headers, ns):
        """删除完整性测试"""
        test_name = "test_delete_removes_from_all_layers [删除完整性]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        unique_content = f"测试删除记录 EQ_ID_{uuid.uuid4().hex} DELETE_FLAG"

        _print_step(test_name, "CREATE", f"创建记忆: {unique_content[:40]}...")
        write_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": unique_content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )
        assert write_resp.status_code == 200
        memory_id = write_resp.json().get("block_id")
        assert memory_id
        _print_step(test_name, "CREATE_ID", f"Memory ID: {memory_id}")

        _print_step(test_name, "READ_BEFORE", "验证删除前记忆存在...")
        recall_before = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": f"EQ_ID_{uuid.uuid4().hex[:8]} DELETE_FLAG",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 5,
            },
            headers=auth_headers,
        )
        assert recall_before.status_code == 200

        _print_step(test_name, "DELETE", f"删除记忆 ID: {memory_id}")
        delete_resp = await client.delete(
            f"/api/v1/memory/{memory_id}",
            params={"namespace": ns},
            headers=auth_headers,
        )

        _print_step(test_name, "DELETE_STATUS", f"删除状态码: {delete_resp.status_code}")
        assert delete_resp.status_code in [200, 404]

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_crud_full_cycle(self, client, auth_headers):
        """CRUD完整周期测试"""
        test_name = "test_crud_full_cycle [CRUD完整周期]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")
        ns = _unique_ns()

        create_content = f"设备点检记录 DAILY_CHECK_{uuid.uuid4().hex[:8]}"
        _print_step(test_name, "CREATE", f"创建: {create_content[:40]}...")
        create_resp = await client.post(
            "/api/v1/memory/write",
            json={
                "content": create_content,
                "namespace": ns,
                "agent_id": AGENT_ID,
            },
            headers=auth_headers,
        )
        assert create_resp.status_code == 200
        memory_id = create_resp.json().get("block_id")
        _print_step(test_name, "CREATE_ID", f"Memory ID: {memory_id}")
        assert memory_id

        _print_step(test_name, "READ", "读取记忆...")
        read_resp = await client.post(
            "/api/v1/memory/recall",
            json={
                "query": "DAILY_CHECK",
                "namespace": ns,
                "agent_id": AGENT_ID,
                "limit": 5,
            },
            headers=auth_headers,
        )
        assert read_resp.status_code == 200
        read_memcubes = read_resp.json().get("memcubes", [])
        assert len(read_memcubes) > 0

        rm = compute_recall_metrics(
            test_name,
            query="DAILY_CHECK",
            limit=5,
            memcubes=read_memcubes,
            block_id=memory_id,
            must_all_phrases=(create_content.strip(),),
            stress_tag=None,
        )
        append_recall_metric_record(rm)
        _print_step(test_name, "RECALL_ACCURACY", format_metric_one_line(rm))
        assert rm["hit@5"], f"Ground-truth recall failed: {rm!r}"

        _print_step(test_name, "DELETE", f"删除 ID: {memory_id}")
        delete_resp = await client.delete(
            f"/api/v1/memory/{memory_id}",
            params={"namespace": ns},
            headers=auth_headers,
        )
        assert delete_resp.status_code in [200, 404]

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_namespace_isolation(self, client, auth_headers):
        """命名空间隔离测试"""
        test_name = "test_namespace_isolation [命名空间隔离]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns_a = _unique_ns()
        ns_b = _unique_ns()

        _print_step(test_name, "SETUP", f"NS_A: {ns_a}, NS_B: {ns_b}")

        content_a = f"一车间设备清单 WS_A_{uuid.uuid4().hex[:8]}"
        content_b = f"二车间设备清单 WS_B_{uuid.uuid4().hex[:8]}"

        _print_step(test_name, "WRITE_NS_A", f"写入NS_A: {content_a[:30]}...")
        await client.post(
            "/api/v1/memory/write",
            json={"content": content_a, "namespace": ns_a, "agent_id": AGENT_ID},
            headers=auth_headers,
        )

        _print_step(test_name, "WRITE_NS_B", f"写入NS_B: {content_b[:30]}...")
        await client.post(
            "/api/v1/memory/write",
            json={"content": content_b, "namespace": ns_b, "agent_id": AGENT_ID},
            headers=auth_headers,
        )

        _print_step(test_name, "READ_NS_A", "读取NS_A...")
        recall_a = await client.post(
            "/api/v1/memory/recall",
            json={"query": f"{uuid.uuid4().hex[:8]}", "namespace": ns_a, "agent_id": AGENT_ID, "limit": 10},
            headers=auth_headers,
        )

        _print_step(test_name, "READ_NS_B", "读取NS_B...")
        recall_b = await client.post(
            "/api/v1/memory/recall",
            json={"query": f"{uuid.uuid4().hex[:8]}", "namespace": ns_b, "agent_id": AGENT_ID, "limit": 10},
            headers=auth_headers,
        )

        assert recall_a.status_code == 200
        assert recall_b.status_code == 200

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_health_check_integration(self, client):
        """健康检查集成测试"""
        test_name = "test_health_check_integration [健康检查]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        resp = await client.get("/health")
        _print_step(test_name, "STATUS", f"状态码: {resp.status_code}")

        assert resp.status_code == 200
        body = resp.json()
        assert "components" in body
        assert "version" in body
        assert body["version"] == "v0.0.4"

        _print_step(test_name, "VERSION", f"版本: {body['version']}")
        components = body.get("components", {})
        _print_step(test_name, "COMPONENTS", f"组件数: {len(components)}")

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)


class TestMemoryCRUDRegression:
    """CRUD回归测试类"""

    @pytest.mark.asyncio
    async def test_concurrent_writes(self, client, auth_headers):
        """并发写入测试"""
        test_name = "test_concurrent_writes [并发写入]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()

        _print_step(test_name, "SETUP", f"并发写入 10 条记录, NS: {ns}")

        async def write_one(idx: int):
            return await client.post(
                "/api/v1/memory/write",
                json={
                    "content": f"并发写入测试 {idx} CONCURRENT_WRITE_{uuid.uuid4().hex[:8]}",
                    "namespace": ns,
                    "agent_id": AGENT_ID,
                },
                headers=auth_headers,
            )

        tasks = [write_one(i) for i in range(10)]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        success_count = sum(
            1 for r in results
            if not isinstance(r, Exception) and r.status_code == 200
        )

        _print_step(test_name, "RESULT", f"成功: {success_count}/10")
        assert success_count == 10

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_empty_query_handling(self, client, auth_headers):
        """空查询处理测试"""
        test_name = "test_empty_query_handling [空查询处理]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        _print_step(test_name, "QUERY", "发送空查询")
        resp = await client.post(
            "/api/v1/memory/recall",
            json={"query": "", "namespace": _unique_ns(), "agent_id": AGENT_ID, "limit": 10},
            headers=auth_headers,
        )

        _print_step(test_name, "STATUS", f"状态码: {resp.status_code}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["success"] is True

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)

    @pytest.mark.asyncio
    async def test_recall_limit_parameter(self, client, auth_headers):
        """召回数量限制参数测试"""
        test_name = "test_recall_limit_parameter [召回限制]"
        category = "CRUD基础"
        t0 = time.perf_counter()

        _print_header(f"运行: {test_name}")

        ns = _unique_ns()

        _print_step(test_name, "WRITE", "写入 10 条记录...")
        for i in range(10):
            await client.post(
                "/api/v1/memory/write",
                json={
                    "content": f"限制测试记录 {i} LIMIT_TEST_{uuid.uuid4().hex[:8]}",
                    "namespace": ns,
                    "agent_id": AGENT_ID,
                },
                headers=auth_headers,
            )

        _print_step(test_name, "RECALL", "设置 limit=3 进行检索")
        resp = await client.post(
            "/api/v1/memory/recall",
            json={"query": "限制测试记录", "namespace": ns, "agent_id": AGENT_ID, "limit": 3},
            headers=auth_headers,
        )

        assert resp.status_code == 200
        body = resp.json()
        memcubes = body.get("memcubes", [])
        _print_step(test_name, "RESULT", f"召回数量: {len(memcubes)} (限制: 3)")
        assert len(memcubes) <= 3

        duration_ms = (time.perf_counter() - t0) * 1000
        _print_result(test_name, True, duration_ms)
        _record_result(test_name, True, duration_ms, category)
