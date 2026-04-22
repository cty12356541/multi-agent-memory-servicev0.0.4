# Recall Accuracy & Speed Test Report

**Generated**: 2026-04-22 13:16 (local)
**Scope**: 单次召回准确性 + 压力场景召回准确性 + 召回速度
**Suite**: `ts1/e2e/test_memory_deep_e2e.py`（关键7场景）

## Test Command

```powershell
python -m pytest -q -s --tb=short `
  ts1/e2e/test_memory_deep_e2e.py::TestMemoryDeepE2E::test_write_and_recall_basic `
  ts1/e2e/test_memory_deep_e2e.py::TestMemoryDeepE2E::test_industry_equipment_maintenance `
  ts1/e2e/test_memory_deep_e2e.py::TestMemoryDeepE2E::test_electrical_power_system `
  ts1/e2e/test_memory_deep_e2e.py::TestMemoryDeepE2E::test_financial_expense_claim `
  ts1/e2e/test_memory_deep_e2e.py::TestMemoryDeepE2E::test_crud_full_cycle `
  ts1/e2e/test_memory_deep_e2e.py::TestMemoryDeepE2E::test_long_conversation_write_50_rounds `
  ts1/e2e/test_memory_deep_e2e.py::TestMemoryDeepE2E::test_long_text_recall_after_write
```

## 测试项中文解释

- `test_write_and_recall_basic`
  - 基础写入-召回冒烟测试。
  - 写入一条工业设备故障记忆（PLC/SF告警），再用“PLC 故障 西门子”查询，验证系统能把刚写入的核心记忆召回。
- `test_industry_equipment_maintenance`
  - 工业设备维护场景测试。
  - 写入带工单号、报警代码、维修过程的维护记录，再按“数控机床 主轴振动 维修”检索，验证维护类知识可被命中。
- `test_electrical_power_system`
  - 电力/配电监控场景测试。
  - 写入变压器负载、进线/馈线运行日志，再按“变压器 负载率 配电房”查询，验证电气运行数据可被召回。
- `test_financial_expense_claim`
  - 公司内务（财务报销）场景测试。
  - 写入差旅报销单（地点、费用、人员），再按“差旅报销 上海 杭州 费用”查询，验证跨业务域记忆召回能力。
- `test_crud_full_cycle`
  - 记忆生命周期测试（Create → Read → Delete）。
  - 创建一条唯一标识记忆，执行召回确认可读，再执行删除，验证核心 CRUD 链路稳定。
- `test_long_conversation_write_50_rounds`
  - 压力写入测试（50轮连续工业对话）。
  - 先连续写入 50 轮多主题对话，统计写入性能；随后追加一次“压力后召回”查询，验证高压写入后仍能准确命中目标轮次语义（`after_50_round_writes`）。
- `test_long_text_recall_after_write`
  - 长文本压力后召回测试。
  - 写入 5000 字级工业文档（服务端会切块并多层存储），再查询“PLC 焊接 机器人”，验证长文切块后仍可准确召回（`after_long_doc_write`）。

---

## Executive Summary

- **召回准确率（Hit@10）**: **100%（7/7）**
- **压力后召回准确率（Hit@10）**: **100%（2/2）**
  - `after_50_round_writes`: 1/1
  - `after_long_doc_write`: 1/1
- **召回速度（Recall completed）**:
  - 平均: **1373.7 ms**
  - 最快: **1300.4 ms**
  - 最慢: **1452.9 ms**

---

## Per-Scenario Metrics


| Scenario                                                 | Recall Results | Recall Latency (ms) | Accuracy Line                                                    |
| -------------------------------------------------------- | -------------- | ------------------- | ---------------------------------------------------------------- |
| `test_write_and_recall_basic`                            | 7              | 1376.7              | `rank=0, MRR=1.0, hit@1/3/10=True`                               |
| `test_industry_equipment_maintenance`                    | 2              | 1417.7              | `rank=0, MRR=1.0, hit@1/3/10=True`                               |
| `test_electrical_power_system`                           | 4              | 1300.4              | `rank=0, MRR=1.0, hit@1/3/10=True`                               |
| `test_financial_expense_claim`                           | 6              | 1364.1              | `rank=0, MRR=1.0, hit@1/3/10=True`                               |
| `test_crud_full_cycle`                                   | 2              | 1452.9              | `rank=0, MRR=1.0, hit@1/3/10=True`                               |
| `test_long_conversation_write_50_rounds` (stress recall) | 1              | 1335.2              | `rank=0, MRR=1.0, hit@1/3/10=True, stress=after_50_round_writes` |
| `test_long_text_recall_after_write`                      | 10             | 1368.7              | `rank=0, MRR=1.0, hit@1/3/10=True, stress=after_long_doc_write`  |


---

## Dedicated Stress Retest (50-Round Conversation)

为单独复核压力场景，执行了独立复测：

```powershell
python -m pytest -q -s --tb=short ts1/e2e/test_memory_deep_e2e.py::TestMemoryDeepE2E::test_long_conversation_write_50_rounds
```

结果：

- `Recall completed: 1 results in 1385.5ms`
- `STRESS_RECALL_ACCURACY: rank=0, MRR=1.0, hit@1/3/10=True`

---

## Metric Definition

- **Hit@k**: Ground-truth 目标是否出现在前 k 个召回结果中
- **MRR**: `1 / (rank + 1)`；首条命中时 MRR=1.0
- **rank**: 首个相关结果在返回列表中的 0-based 排名

当前 ground-truth 由以下组合确定：

- 写入接口返回 `block_id`（优先）
- 关键短语组合（`must_all_phrases`）

---

## Notes

- 本轮中图数据库/关系库有 fallback 日志（Neo4j/Postgres），但不影响该报告中的召回响应耗时与命中统计。
- 召回速度来自服务端 `Recall completed: ... in xxxms` 日志，不是客户端总测试耗时。

