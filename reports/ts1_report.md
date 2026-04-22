# TS1 Test Report

**Generated**: 2026-04-16T11:01:36.911861+00:00
**Python**: 3.13.3
**Platform**: Windows-10-10.0.19045-SP0

## Summary

| Metric | Value |
|--------|------:|
| Total Tests | 1204 |
| Passed | 1181 |
| Failed | 14 |
| Skipped | 9 |
| Pass Rate | 98.1% |
| Duration | 493.1s |

## Results by Tier

| Tier | Total | Passed | Failed | Skipped | Pass Rate |
|------|------:|-------:|-------:|--------:|----------:|
| unit | 756 | 750 | 6 | 0 | 99.2% |
| integration | 315 | 307 | 3 | 5 | 97.5% |
| e2e | 0 | 0 | 0 | 0 | 0.0% |
| performance | 28 | 24 | 2 | 2 | 85.7% |
| security | 105 | 100 | 3 | 2 | 95.2% |

## Failed Tests

### TestDetectConversation.test_detect_multi_turn
- **Tier**: unit
- **Node**: `ts1/unit/test_conversation_analyzer.py::TestDetectConversation::test_detect_multi_turn`
- **Duration**: 0.00s
- **Error**:
```
ts1\unit\test_conversation_analyzer.py:27: in test_detect_multi_turn
    assert analyzer.detect_conversation(text) is True
E   AssertionError: assert False is True
E    +  where False = detect_conversation('用户：你好\n助手：你好！有什么可以帮您？')
E    +    where detect_conversation = <memory_service.services.conversation_analyzer.ConversationAnalyzer object at 0x0000029412BCF4D0>.detect_conversation
```

### TestParseConversation.test_parse_multi_turn
- **Tier**: unit
- **Node**: `ts1/unit/test_conversation_analyzer.py::TestParseConversation::test_parse_multi_turn`
- **Duration**: 0.00s
- **Error**:
```
ts1\unit\test_conversation_analyzer.py:54: in test_parse_multi_turn
    assert len(turns) == 2
E   AssertionError: assert 1 == 2
E    +  where 1 = len([ConversationTurn(role='user', content='用户：今天天气如何？\n助手：今天晴天。', turn_index=0, metadata={})])
```

### TestParseConversation.test_parse_turn_index
- **Tier**: unit
- **Node**: `ts1/unit/test_conversation_analyzer.py::TestParseConversation::test_parse_turn_index`
- **Duration**: 0.00s
- **Error**:
```
ts1\unit\test_conversation_analyzer.py:74: in test_parse_turn_index
    assert turns[1].turn_index == 1
E   IndexError: list index out of range
```

### TestAnalyzeContext.test_no_topic_drift
- **Tier**: unit
- **Node**: `ts1/unit/test_conversation_analyzer.py::TestAnalyzeContext::test_no_topic_drift`
- **Duration**: 0.00s
- **Error**:
```
ts1\unit\test_conversation_analyzer.py:138: in test_no_topic_drift
    assert len(ctx.topic_drift) == 0
E   AssertionError: assert 1 == 0
E    +  where 1 = len(['turn_0->turn_1'])
E    +    where ['turn_0->turn_1'] = ConversationContext(turns=[ConversationTurn(role='user', content='讨论技术架构设计', turn_index=0, metadata={}), ConversationTurn(role='user', content='继续讨论技术架构优化', turn_index=1, metadata={})], topic_drift=['turn_0->turn_1'], intent_evolution='statement', summary='讨论技术架构设计 继续讨论技术架构优化').topi
```

### TestExtractKeywords.test_chinese_keywords
- **Tier**: unit
- **Node**: `ts1/unit/test_conversation_analyzer.py::TestExtractKeywords::test_chinese_keywords`
- **Duration**: 0.00s
- **Error**:
```
ts1\unit\test_conversation_analyzer.py:164: in test_chinese_keywords
    assert "技术" in kw or "架构" in kw
E   AssertionError: assert ('技术' in {'技术架构设计优化'} or '架构' in {'技术架构设计优化'})
```

### TestSplitSentences.test_english_punctuation
- **Tier**: unit
- **Node**: `ts1/unit/test_hierarchical_summarizer.py::TestSplitSentences::test_english_punctuation`
- **Duration**: 0.00s
- **Error**:
```
ts1\unit\test_hierarchical_summarizer.py:45: in test_english_punctuation
    assert len(sents) == 3
E   AssertionError: assert 2 == 3
E    +  where 2 = len(['First. Second', 'Third'])
```

### TestSSEStreamingViaHTTP.test_stream_contains_expected_phases
- **Tier**: integration
- **Node**: `ts1/integration/test_api_streaming.py::TestSSEStreamingViaHTTP::test_stream_contains_expected_phases`
- **Duration**: 0.03s
- **Error**:
```
ts1\integration\test_api_streaming.py:87: in test_stream_contains_expected_phases
    assert "routing" in event_names or "answer" in event_names, (
E   AssertionError: Missing 'routing' or 'answer' phase. Got events: ['init', 'nlp_analysis', 'error', 'ping']
E   assert ('routing' in ['init', 'nlp_analysis', 'error', 'ping'] or 'answer' in ['init', 'nlp_analysis', 'error', 'ping'])
```

### TestSSEStreamingViaHTTP.test_stream_dry_run_returns_final
- **Tier**: integration
- **Node**: `ts1/integration/test_api_streaming.py::TestSSEStreamingViaHTTP::test_stream_dry_run_returns_final`
- **Duration**: 0.03s
- **Error**:
```
ts1\integration\test_api_streaming.py:141: in test_stream_dry_run_returns_final
    assert "final" in event_names, f"Missing 'final' event in dry_run. Got: {event_names}"
E   AssertionError: Missing 'final' event in dry_run. Got: ['phase', 'phase', 'error', 'ping']
E   assert 'final' in ['phase', 'phase', 'error', 'ping']
```

### TestSentimentAccuracy.test_negative_with_crash
- **Tier**: integration
- **Node**: `ts1/integration/test_nlp_accuracy.py::TestSentimentAccuracy::test_negative_with_crash`
- **Duration**: 0.00s
- **Error**:
```
ts1\integration\test_nlp_accuracy.py:153: in test_negative_with_crash
    assert result == "negative", f"Expected 'negative', got '{result}'"
E   AssertionError: Expected 'negative', got 'frustrated'
E   assert 'frustrated' == 'negative'
E     
E     - negative
E     + frustrated
```

### TestXSSPayloads.test_xss_in_content[<script>alert('XSS')</script>]
- **Tier**: security
- **Node**: `ts1/security/test_input_validation.py::TestXSSPayloads::test_xss_in_content[<script>alert('XSS')</script>]`
- **Duration**: 0.92s
- **Error**:
```
ts1\security\test_input_validation.py:106: in test_xss_in_content
    assert "<script>" not in body or "\\u003cscript\\u003e" in body or \
E   AssertionError: Raw script tag in response — potential XSS vector
E   assert ('<script>' not in '{"success":...ncy_ms":0.0}'
E     
E     '<script>' is contained here:
E       {"success":true,"content":"已保存并分析: <script>alert('XSS')</script>... [路由: mid_term_log_store, qdrant_store]","block_id":"dx_20260416_3f86dc8d","trace_id":"trace_2fbf6a6198e8","latenc
```

### TestWrongDataTypes.test_nlp_chunk_size_as_bool
- **Tier**: security
- **Node**: `ts1/security/test_input_validation.py::TestWrongDataTypes::test_nlp_chunk_size_as_bool`
- **Duration**: 0.00s
- **Error**:
```
ts1\security\test_input_validation.py:409: in test_nlp_chunk_size_as_bool
    assert resp.status_code == 422, (
E   AssertionError: Expected 422 for bool chunk_size, got 200
E   assert 200 == 422
E    +  where 200 = <Response [200 OK]>.status_code
```

### TestAdminAccess.test_admin_can_access_dashboard_overview
- **Tier**: security
- **Node**: `ts1/security/test_permission_boundaries.py::TestAdminAccess::test_admin_can_access_dashboard_overview`
- **Duration**: 0.06s
- **Error**:
```
+ Exception Group Traceback (most recent call last):
  |   File "C:\Users\LENOVO\AppData\Local\Programs\Python\Python313\Lib\site-packages\starlette\_utils.py", line 77, in collapse_excgroups
  |     yield
  |   File "C:\Users\LENOVO\AppData\Local\Programs\Python\Python313\Lib\site-packages\starlette\middleware\base.py", line 186, in __call__
  |     async with anyio.create_task_group() as task_group:
  |                ~~~~~~~~~~~~~~~~~~~~~~~^^
  |   File "C:\Users\LENOVO\AppData\Local\Programs
```

### TestLatencyBaselines.test_dashboard_latency
- **Tier**: performance
- **Node**: `ts1/performance/test_latency.py::TestLatencyBaselines::test_dashboard_latency`
- **Duration**: 0.07s
- **Error**:
```
+ Exception Group Traceback (most recent call last):
  |   File "C:\Users\LENOVO\AppData\Local\Programs\Python\Python313\Lib\site-packages\starlette\_utils.py", line 77, in collapse_excgroups
  |     yield
  |   File "C:\Users\LENOVO\AppData\Local\Programs\Python\Python313\Lib\site-packages\starlette\middleware\base.py", line 186, in __call__
  |     async with anyio.create_task_group() as task_group:
  |                ~~~~~~~~~~~~~~~~~~~~~~~^^
  |   File "C:\Users\LENOVO\AppData\Local\Programs
```

### TestThroughputBaselines.test_dashboard_throughput
- **Tier**: performance
- **Node**: `ts1/performance/test_throughput.py::TestThroughputBaselines::test_dashboard_throughput`
- **Duration**: 1.22s
- **Error**:
```
+ Exception Group Traceback (most recent call last):
  |   File "C:\Users\LENOVO\AppData\Local\Programs\Python\Python313\Lib\site-packages\starlette\_utils.py", line 77, in collapse_excgroups
  |     yield
  |   File "C:\Users\LENOVO\AppData\Local\Programs\Python\Python313\Lib\site-packages\starlette\middleware\base.py", line 186, in __call__
  |     async with anyio.create_task_group() as task_group:
  |                ~~~~~~~~~~~~~~~~~~~~~~~^^
  |   File "C:\Users\LENOVO\AppData\Local\Programs
```

## Performance Metrics

| Endpoint | Samples | P50 | P95 | P99 | Mean | Max | Success Rate |
|----------|--------:|----:|----:|----:|-----:|----:|------------:|
| N/A | 0 | 0.0ms | 0.0ms | 0.0ms | 0.0ms | 0.0ms | 0.0% |
| /health | 1 | 2.9ms | 2.9ms | 2.9ms | 2.9ms | 2.9ms | 100.0% |
| write_then_recall | 2 | 505.2ms | 880.8ms | 914.2ms | 505.2ms | 922.5ms | 100.0% |
| write_then_read | 1 | 83.9ms | 83.9ms | 83.9ms | 83.9ms | 83.9ms | 100.0% |
| recall_empty | 1 | 105.5ms | 105.5ms | 105.5ms | 105.5ms | 105.5ms | 100.0% |
| crud_lifecycle | 3 | 91.7ms | 878.3ms | 948.3ms | 379.9ms | 965.7ms | 100.0% |
| nlp_process | 1 | 68.2ms | 68.2ms | 68.2ms | 68.2ms | 68.2ms | 100.0% |
| nlp_query | 1 | 71.1ms | 71.1ms | 71.1ms | 71.1ms | 71.1ms | 100.0% |
| auth_register_login_flow | 3 | 149.1ms | 214.9ms | 220.8ms | 124.5ms | 222.2ms | 100.0% |
| concurrent_write_recall | 10 | 2538.0ms | 4544.4ms | 4544.5ms | 2537.8ms | 4544.5ms | 100.0% |
| write conversation memory | 1 | 1052.5ms | 1052.5ms | 1052.5ms | 1052.5ms | 1052.5ms | 100.0% |
| recall conversation context | 2 | 519.7ms | 912.8ms | 947.8ms | 519.7ms | 956.5ms | 100.0% |
| conversation multi-turn | 7 | 937.4ms | 990.5ms | 1000.3ms | 831.5ms | 1002.7ms | 100.0% |
| write English conversation | 1 | 1080.9ms | 1080.9ms | 1080.9ms | 1080.9ms | 1080.9ms | 100.0% |
| conversation stream processing | 1 | 31.3ms | 31.3ms | 31.3ms | 31.3ms | 31.3ms | 100.0% |
| /api/v1/memory/recall basic | 1 | 83.1ms | 83.1ms | 83.1ms | 83.1ms | 83.1ms | 100.0% |
| write+recall round-trip | 2 | 503.1ms | 873.2ms | 906.1ms | 503.1ms | 914.3ms | 100.0% |
| recall relevance ranking | 6 | 955.7ms | 1056.4ms | 1075.1ms | 837.6ms | 1079.8ms | 100.0% |
| write fact memory | 1 | 952.7ms | 952.7ms | 952.7ms | 952.7ms | 952.7ms | 100.0% |
| write event memory | 1 | 929.4ms | 929.4ms | 929.4ms | 929.4ms | 929.4ms | 100.0% |
| write knowledge memory | 1 | 938.8ms | 938.8ms | 938.8ms | 938.8ms | 938.8ms | 100.0% |
| write with metadata | 1 | 921.3ms | 921.3ms | 921.3ms | 921.3ms | 921.3ms | 100.0% |
| write response structure | 1 | 925.1ms | 925.1ms | 925.1ms | 925.1ms | 925.1ms | 100.0% |
| write duplicate handling | 2 | 1048.4ms | 1135.8ms | 1143.5ms | 1048.4ms | 1145.5ms | 100.0% |
| memcube structured write | 1 | 5.2ms | 5.2ms | 5.2ms | 5.2ms | 5.2ms | 0.0% |
| write explicit memory_type | 1 | 898.8ms | 898.8ms | 898.8ms | 898.8ms | 898.8ms | 100.0% |
| /health | 50 | 1.8ms | 2.2ms | 3.6ms | 1.9ms | 4.5ms | 100.0% |
| auth/register | 50 | 177.9ms | 201.6ms | 231.0ms | 182.1ms | 242.5ms | 100.0% |
| auth/login | 50 | 152.0ms | 162.1ms | 189.2ms | 154.4ms | 210.1ms | 100.0% |
| auth/refresh | 50 | 33.1ms | 34.4ms | 36.7ms | 33.1ms | 37.4ms | 100.0% |
| memory/write | 50 | 1013.4ms | 1669.8ms | 1890.0ms | 1102.8ms | 1968.9ms | 100.0% |
| memory/recall | 50 | 112.3ms | 218.7ms | 256.7ms | 120.0ms | 264.2ms | 100.0% |
| memory/read | 50 | 88.9ms | 190.0ms | 325.5ms | 107.8ms | 424.4ms | 100.0% |
| nlp/process | 20 | 53.3ms | 60.4ms | 64.9ms | 54.6ms | 66.1ms | 100.0% |
| nlp/query | 20 | 68.2ms | 78.0ms | 78.9ms | 69.1ms | 79.1ms | 100.0% |
| admin/users | 50 | 2.6ms | 3.9ms | 10.3ms | 3.1ms | 14.9ms | 100.0% |
| GET /health latency | 100 | 127.7ms | 134.4ms | 135.5ms | 127.8ms | 136.0ms | 100.0% |
| POST /api/v1/memory/recall latency | 50 | 4136.1ms | 4138.6ms | 4139.0ms | 4136.2ms | 4139.1ms | 100.0% |
| POST /api/v1/memory/read latency | 50 | 4049.1ms | 4056.9ms | 4057.8ms | 4049.0ms | 4058.0ms | 100.0% |
| POST /api/v1/auth/register latency | 20 | 4155.7ms | 4156.4ms | 4156.7ms | 4154.9ms | 4156.7ms | 100.0% |
| POST /api/v1/auth/login latency | 20 | 3465.9ms | 3466.9ms | 3467.1ms | 3465.8ms | 3467.1ms | 100.0% |
| POST /api/v1/nlp/process latency | 20 | 991.5ms | 993.1ms | 993.3ms | 990.7ms | 993.4ms | 100.0% |

## All Tests

| # | Name | Tier | Status | Duration |
|--:|------|------|--------|---------:|
| 1 | TestBaseEmbeddingAdapter.test_config_defaults | unit | PASS | 0.000s |
| 2 | TestBaseEmbeddingAdapter.test_custom_config | unit | PASS | 0.000s |
| 3 | TestBaseEmbeddingAdapter.test_health_check_success | unit | PASS | 0.001s |
| 4 | TestBaseEmbeddingAdapter.test_health_check_failure | unit | PASS | 0.001s |
| 5 | TestBaseEmbeddingAdapter.test_close_noop | unit | PASS | 0.001s |
| 6 | TestBaseRerankerAdapter.test_config_defaults | unit | PASS | 0.000s |
| 7 | TestBaseRerankerAdapter.test_health_check_success | unit | PASS | 0.001s |
| 8 | TestBaseRerankerAdapter.test_close_noop | unit | PASS | 0.001s |
| 9 | TestOllamaEmbeddingAdapter.test_embed_text_mocked | unit | PASS | 0.002s |
| 10 | TestOllamaEmbeddingAdapter.test_embed_text_error_raises | unit | PASS | 0.001s |
| 11 | TestOllamaEmbeddingAdapter.test_embed_batch_mocked | unit | PASS | 0.002s |
| 12 | TestOllamaEmbeddingAdapter.test_close_closes_client | unit | PASS | 0.002s |
| 13 | TestOllamaEmbeddingAdapter.test_close_no_client | unit | PASS | 0.001s |
| 14 | TestOllamaRerankerAdapter.test_cosine_similarity_identical | unit | PASS | 0.001s |
| 15 | TestOllamaRerankerAdapter.test_cosine_similarity_orthogonal | unit | PASS | 0.000s |
| 16 | TestOllamaRerankerAdapter.test_cosine_similarity_zero_vector | unit | PASS | 0.000s |
| 17 | TestOllamaRerankerAdapter.test_parse_score_valid | unit | PASS | 0.001s |
| 18 | TestOllamaRerankerAdapter.test_parse_score_percentage | unit | PASS | 0.000s |
| 19 | TestOllamaRerankerAdapter.test_parse_score_invalid | unit | PASS | 0.000s |
| 20 | TestOllamaRerankerAdapter.test_parse_score_empty | unit | PASS | 0.000s |
| 21 | TestOllamaRerankerAdapter.test_effective_mode_bi_encoder | unit | PASS | 0.000s |
| 22 | TestOllamaRerankerAdapter.test_effective_mode_auto_reranker | unit | PASS | 0.000s |
| 23 | TestOllamaRerankerAdapter.test_effective_mode_auto_non_reran | unit | PASS | 0.000s |
| 24 | TestOllamaRerankerAdapter.test_rerank_bi_encoder_mocked | unit | PASS | 0.001s |
| 25 | TestOllamaRerankerAdapter.test_rerank_cross_encoder_mocked | unit | PASS | 0.001s |
| 26 | TestOllamaRerankerAdapter.test_rerank_error_raises | unit | PASS | 0.001s |
| 27 | TestOllamaRerankerAdapter.test_close_closes_client | unit | PASS | 0.001s |
| 28 | TestRateLimiter.test_initial_tokens_equal_capacity | unit | PASS | 0.000s |
| 29 | TestRateLimiter.test_try_acquire_within_capacity | unit | PASS | 0.001s |
| 30 | TestRateLimiter.test_try_acquire_exhausts_capacity | unit | PASS | 0.000s |
| 31 | TestRateLimiter.test_async_acquire_within_capacity | unit | PASS | 0.001s |
| 32 | TestRateLimiter.test_tokens_refill_over_time | unit | PASS | 0.061s |
| 33 | TestRetryConfig.test_default_max_retries | unit | PASS | 0.000s |
| 34 | TestRetryConfig.test_delay_increases_with_attempt | unit | PASS | 0.000s |
| 35 | TestRetryConfig.test_delay_capped_at_max | unit | PASS | 0.000s |
| 36 | TestRetryConfig.test_jitter_produces_variance | unit | PASS | 0.000s |
| 37 | TestRetryAsync.test_succeeds_immediately | unit | PASS | 0.001s |
| 38 | TestRetryAsync.test_retries_then_succeeds | unit | PASS | 3.006s |
| 39 | TestRetryAsync.test_raises_after_exhausting_retries | unit | PASS | 3.014s |
| 40 | TestCreateSemaphore.test_returns_semaphore | unit | PASS | 0.000s |
| 41 | TestConcurrentLimiter.test_register_and_acquire_semaphore | unit | PASS | 0.000s |
| 42 | TestConcurrentLimiter.test_acquire_unregistered_raises | unit | PASS | 0.001s |
| 43 | TestConcurrentLimiter.test_acquire_release_cycle | unit | PASS | 0.001s |
| 44 | TestConcurrentLimiter.test_register_rate_limiter | unit | PASS | 0.000s |
| 45 | TestConcurrentLimiter.test_acquire_rate_limit_unregistered_r | unit | PASS | 0.001s |
| 46 | TestConcurrentLimiter.test_context_manager | unit | PASS | 0.001s |
| 47 | TestTimeoutManager.test_fast_coroutine_succeeds | unit | PASS | 0.001s |
| 48 | TestTimeoutManager.test_slow_coroutine_raises_timeout | unit | PASS | 0.022s |
| 49 | TestGatherWithConcurrency.test_all_results_returned | unit | PASS | 0.001s |
| 50 | TestGatherWithConcurrency.test_return_exceptions | unit | PASS | 0.001s |
| 51 | TestGatherWithConcurrency.test_concurrency_limit_respected | unit | PASS | 0.190s |
| 52 | TestServiceConfigDefaults.test_default_env_is_development | unit | PASS | 0.000s |
| 53 | TestServiceConfigDefaults.test_default_log_level_is_info | unit | PASS | 0.000s |
| 54 | TestServiceConfigDefaults.test_default_response_mode | unit | PASS | 0.000s |
| 55 | TestServiceConfigDefaults.test_optional_sections_default_to_ | unit | PASS | 0.000s |
| 56 | TestServiceConfigApplyDefaults.test_creates_auth_when_none | unit | PASS | 0.000s |
| 57 | TestServiceConfigApplyDefaults.test_creates_policies_when_no | unit | PASS | 0.000s |
| 58 | TestServiceConfigApplyDefaults.test_policies_memory_value_we | unit | PASS | 0.000s |
| 59 | TestServiceConfigApplyDefaults.test_policies_memory_value_we | unit | PASS | 0.000s |
| 60 | TestServiceConfigApplyDefaults.test_orchestration_filled | unit | PASS | 0.000s |
| 61 | TestServiceConfigApplyDefaults.test_embedding_ollama_gets_de | unit | PASS | 0.000s |
| 62 | TestServiceConfigApplyDefaults.test_returns_self | unit | PASS | 0.000s |
| 63 | TestServiceConfigFromDict.test_minimal_dict_gives_defaults | unit | PASS | 0.000s |
| 64 | TestServiceConfigFromDict.test_overrides_env | unit | PASS | 0.000s |
| 65 | TestServiceConfigFromDict.test_overrides_log_level | unit | PASS | 0.000s |
| 66 | TestServiceConfigFromDict.test_nested_auth | unit | PASS | 0.000s |
| 67 | TestServiceConfigFromDict.test_nested_stores_redis | unit | PASS | 0.000s |
| 68 | TestServiceConfigFromDict.test_nested_stores_postgres | unit | PASS | 0.000s |
| 69 | TestSubstituteEnvVars.test_plain_string_unchanged | unit | PASS | 0.001s |
| 70 | TestSubstituteEnvVars.test_env_var_substitution | unit | PASS | 0.000s |
| 71 | TestSubstituteEnvVars.test_env_var_with_default_when_missing | unit | PASS | 0.000s |
| 72 | TestSubstituteEnvVars.test_nested_dict_substitution | unit | PASS | 0.000s |
| 73 | TestSubstituteEnvVars.test_list_substitution | unit | PASS | 0.000s |
| 74 | TestSubstituteEnvVars.test_non_string_passes_through | unit | PASS | 0.000s |
| 75 | TestMergeDicts.test_empty | unit | PASS | 0.000s |
| 76 | TestMergeDicts.test_flat_merge | unit | PASS | 0.000s |
| 77 | TestMergeDicts.test_deep_merge | unit | PASS | 0.000s |
| 78 | TestMergeDicts.test_later_overrides_non_dict | unit | PASS | 0.000s |
| 79 | TestFilterDataclassKwargs.test_filters_unknown_keys | unit | PASS | 0.000s |
| 80 | TestFilterDataclassKwargs.test_none_data_returns_empty | unit | PASS | 0.000s |
| 81 | TestFilterDataclassKwargs.test_non_dict_returns_empty | unit | PASS | 0.000s |
| 82 | TestSubConfigDefaults.test_redis_defaults | unit | PASS | 0.000s |
| 83 | TestSubConfigDefaults.test_postgres_defaults | unit | PASS | 0.000s |
| 84 | TestSubConfigDefaults.test_qdrant_defaults | unit | PASS | 0.000s |
| 85 | TestSubConfigDefaults.test_neo4j_defaults | unit | PASS | 0.000s |
| 86 | TestSubConfigDefaults.test_auth_defaults | unit | PASS | 0.000s |
| 87 | TestSubConfigDefaults.test_embedding_defaults | unit | PASS | 0.000s |
| 88 | TestSubConfigDefaults.test_reranker_defaults | unit | PASS | 0.000s |
| 89 | TestOrchestrationDict.test_returns_dict_when_set | unit | PASS | 0.000s |
| 90 | TestOrchestrationDict.test_returns_empty_when_none | unit | PASS | 0.000s |
| 91 | TestToAdapterDict.test_includes_embedding_when_set | unit | PASS | 0.000s |
| 92 | TestToAdapterDict.test_omits_embedding_when_none | unit | PASS | 0.000s |
| 93 | TestTokenPermission.test_read_value | unit | PASS | 0.000s |
| 94 | TestTokenPermission.test_write_value | unit | PASS | 0.000s |
| 95 | TestTokenPermission.test_rw_value | unit | PASS | 0.001s |
| 96 | TestTokenPermission.test_admin_value | unit | PASS | 0.000s |
| 97 | TestTokenPermission.test_is_str_enum | unit | PASS | 0.000s |
| 98 | TestMemoryType.test_short_term | unit | PASS | 0.000s |
| 99 | TestMemoryType.test_mid_term_log | unit | PASS | 0.000s |
| 100 | TestMemoryType.test_long_term_vector | unit | PASS | 0.000s |
| 101 | TestMemoryType.test_long_term_graph | unit | PASS | 0.000s |
| 102 | TestMemoryType.test_aliases | unit | PASS | 0.000s |
| 103 | TestMemoryType.test_count_unique_values | unit | PASS | 0.000s |
| 104 | TestRecallLayer.test_all_layers_present | unit | PASS | 0.000s |
| 105 | TestRequestType.test_read_equals_query | unit | PASS | 0.000s |
| 106 | TestRequestType.test_write | unit | PASS | 0.000s |
| 107 | TestRequestType.test_promote | unit | PASS | 0.000s |
| 108 | TestVisibilityScope.test_all_scopes | unit | PASS | 0.000s |
| 109 | TestPromotionStatus.test_all_values | unit | PASS | 0.000s |
| 110 | TestResponseMode.test_all_modes | unit | PASS | 0.000s |
| 111 | TestDegradationType.test_service_degradation_types | unit | PASS | 0.001s |
| 112 | TestEventType.test_event_types | unit | PASS | 0.000s |
| 113 | TestAuthType.test_auth_types | unit | PASS | 0.000s |
| 114 | TestDefaultsDict.test_has_recall_keys | unit | PASS | 0.000s |
| 115 | TestDefaultsDict.test_has_rerank_keys | unit | PASS | 0.000s |
| 116 | TestDefaultsDict.test_has_concurrency_keys | unit | PASS | 0.000s |
| 117 | TestDefaultsDict.test_has_timeout_keys | unit | PASS | 0.000s |
| 118 | TestDefaultsDict.test_has_fast_path_keys | unit | PASS | 0.000s |
| 119 | TestDetectConversation.test_detect_multi_turn | unit | FAIL | 0.001s |
| 120 | TestDetectConversation.test_detect_no_conversation | unit | PASS | 0.000s |
| 121 | TestDetectConversation.test_detect_single_turn | unit | PASS | 0.000s |
| 122 | TestDetectConversation.test_detect_case_insensitive | unit | PASS | 0.000s |
| 123 | TestDetectConversation.test_detect_chinese_markers | unit | PASS | 0.000s |
| 124 | TestDetectConversation.test_detect_empty_string | unit | PASS | 0.000s |
| 125 | TestParseConversation.test_parse_multi_turn | unit | FAIL | 0.001s |
| 126 | TestParseConversation.test_parse_no_markers | unit | PASS | 0.000s |
| 127 | TestParseConversation.test_parse_empty_string | unit | PASS | 0.000s |
| 128 | TestParseConversation.test_parse_turn_index | unit | FAIL | 0.000s |
| 129 | TestParseConversation.test_parse_preserves_content | unit | PASS | 0.000s |
| 130 | TestAnalyzeContext.test_analyze_returns_context | unit | PASS | 0.002s |
| 131 | TestAnalyzeContext.test_intent_greeting | unit | PASS | 0.000s |
| 132 | TestAnalyzeContext.test_intent_inquiry | unit | PASS | 0.000s |
| 133 | TestAnalyzeContext.test_intent_gratitude | unit | PASS | 0.000s |
| 134 | TestAnalyzeContext.test_intent_request | unit | PASS | 0.000s |
| 135 | TestAnalyzeContext.test_intent_correction | unit | PASS | 0.000s |
| 136 | TestAnalyzeContext.test_topic_drift_detection | unit | PASS | 0.000s |
| 137 | TestAnalyzeContext.test_no_topic_drift | unit | FAIL | 0.001s |
| 138 | TestAnalyzeContext.test_summary_builds_from_turns | unit | PASS | 0.000s |
| 139 | TestIsConversationFormat.test_delegates_to_detect | unit | PASS | 0.000s |
| 140 | TestExtractKeywords.test_chinese_keywords | unit | FAIL | 0.001s |
| 141 | TestExtractKeywords.test_english_keywords | unit | PASS | 0.001s |
| 142 | TestExtractKeywords.test_empty_string | unit | PASS | 0.000s |
| 143 | TestExtractKeywords.test_mixed_languages | unit | PASS | 0.000s |
| 144 | TestDomainEvent.test_construction_defaults | unit | PASS | 0.000s |
| 145 | TestDomainEvent.test_construction_custom | unit | PASS | 0.000s |
| 146 | TestDomainEvent.test_to_dict | unit | PASS | 0.000s |
| 147 | TestDomainEvent.test_unique_ids | unit | PASS | 0.000s |
| 148 | TestEventPriority.test_values | unit | PASS | 0.000s |
| 149 | TestEventStatus.test_values | unit | PASS | 0.000s |
| 150 | TestEventBus.test_subscribe_adds_handler | unit | PASS | 0.000s |
| 151 | TestEventBus.test_subscribe_no_duplicate | unit | PASS | 0.000s |
| 152 | TestEventBus.test_unsubscribe | unit | PASS | 0.000s |
| 153 | TestEventBus.test_publish_and_wait_invokes_handlers | unit | PASS | 0.001s |
| 154 | TestEventBus.test_publish_and_wait_multiple_handlers | unit | PASS | 0.001s |
| 155 | TestEventBus.test_publish_and_wait_no_handlers | unit | PASS | 0.001s |
| 156 | TestEventBus.test_publish_fire_and_forget | unit | PASS | 0.106s |
| 157 | TestEventBus.test_handler_exception_does_not_crash_publish_a | unit | PASS | 0.002s |
| 158 | TestGetEventBus.test_returns_event_bus | unit | PASS | 0.000s |
| 159 | TestMemoryWrittenEvent.test_event_type_auto_set | unit | PASS | 0.000s |
| 160 | TestMemoryWrittenEvent.test_fields | unit | PASS | 0.000s |
| 161 | TestMemoryRecalledEvent.test_event_type_auto_set | unit | PASS | 0.000s |
| 162 | TestMemoryRecalledEvent.test_none_lists_initialized | unit | PASS | 0.000s |
| 163 | TestMemoryRecalledEvent.test_fields | unit | PASS | 0.000s |
| 164 | TestMemoryPromotedEvent.test_event_type | unit | PASS | 0.000s |
| 165 | TestMemoryPromotedEvent.test_fields | unit | PASS | 0.000s |
| 166 | TestMemoryExpiredEvent.test_event_type | unit | PASS | 0.000s |
| 167 | TestMemoryExpiredEvent.test_fields | unit | PASS | 0.000s |
| 168 | TestMemoryDeletedEvent.test_event_type | unit | PASS | 0.000s |
| 169 | TestMemoryDeletedEvent.test_fields | unit | PASS | 0.000s |
| 170 | TestRequestReceivedEvent.test_event_type | unit | PASS | 0.000s |
| 171 | TestRequestReceivedEvent.test_fields | unit | PASS | 0.000s |
| 172 | TestRequestCompletedEvent.test_event_type | unit | PASS | 0.000s |
| 173 | TestRequestCompletedEvent.test_fields | unit | PASS | 0.000s |
| 174 | TestFastPathTriggeredEvent.test_event_type | unit | PASS | 0.000s |
| 175 | TestFastPathTriggeredEvent.test_fields | unit | PASS | 0.000s |
| 176 | TestDegradationEvent.test_event_type | unit | PASS | 0.000s |
| 177 | TestDegradationEvent.test_fields | unit | PASS | 0.000s |
| 178 | TestLLMCallEvent.test_event_type | unit | PASS | 0.000s |
| 179 | TestLLMCallEvent.test_fields | unit | PASS | 0.000s |
| 180 | TestMemoryClassificationService.test_classify_write_chinese_ | unit | PASS | 0.000s |
| 181 | TestMemoryClassificationService.test_classify_write_chinese_ | unit | PASS | 0.000s |
| 182 | TestMemoryClassificationService.test_classify_write_chinese_ | unit | PASS | 0.000s |
| 183 | TestMemoryClassificationService.test_classify_write_chinese_ | unit | PASS | 0.000s |
| 184 | TestMemoryClassificationService.test_classify_write_chinese_ | unit | PASS | 0.000s |
| 185 | TestMemoryClassificationService.test_classify_query_what | unit | PASS | 0.000s |
| 186 | TestMemoryClassificationService.test_classify_query_how | unit | PASS | 0.000s |
| 187 | TestMemoryClassificationService.test_classify_query_why | unit | PASS | 0.000s |
| 188 | TestMemoryClassificationService.test_classify_query_chinese_ | unit | PASS | 0.000s |
| 189 | TestMemoryClassificationService.test_classify_query_chinese_ | unit | PASS | 0.000s |
| 190 | TestMemoryClassificationService.test_classify_mixed_fallback | unit | PASS | 0.000s |
| 191 | TestMemoryClassificationService.test_classify_none_returns_m | unit | PASS | 0.000s |
| 192 | TestMemoryClassificationService.test_classify_empty_returns_ | unit | PASS | 0.000s |
| 193 | TestMemoryClassificationService.test_classify_whitespace_ret | unit | PASS | 0.000s |
| 194 | TestMemoryClassificationService.test_detect_language_chinese | unit | PASS | 0.000s |
| 195 | TestMemoryClassificationService.test_detect_language_english | unit | PASS | 0.000s |
| 196 | TestMemoryClassificationService.test_detect_language_none | unit | PASS | 0.000s |
| 197 | TestMemoryValueCalculator.test_calculate_importance | unit | PASS | 0.001s |
| 198 | TestMemoryValueCalculator.test_calculate_importance_empty_co | unit | PASS | 0.000s |
| 199 | TestMemoryValueCalculator.test_calculate_importance_max_acce | unit | PASS | 0.000s |
| 200 | TestMemoryValueCalculator.test_calculate_relevance | unit | PASS | 0.000s |
| 201 | TestMemoryValueCalculator.test_calculate_relevance_perfect_m | unit | PASS | 0.000s |
| 202 | TestMemoryValueCalculator.test_calculate_relevance_no_overla | unit | PASS | 0.000s |
| 203 | TestMemoryValueCalculator.test_calculate_relevance_empty_que | unit | PASS | 0.000s |
| 204 | TestMemoryValueCalculator.test_calculate_relevance_empty_con | unit | PASS | 0.000s |
| 205 | TestMemoryValueCalculator.test_calculate_relevance_both_empt | unit | PASS | 0.000s |
| 206 | TestMemoryValueCalculator.test_estimate_retention_value | unit | PASS | 0.000s |
| 207 | TestMemoryValueCalculator.test_estimate_retention_value_old | unit | PASS | 0.000s |
| 208 | TestMemoryValueCalculator.test_estimate_retention_no_created | unit | PASS | 0.000s |
| 209 | TestMemoryValueCalculator.test_rank_memories | unit | PASS | 0.000s |
| 210 | TestMemoryValueCalculator.test_rank_memories_empty | unit | PASS | 0.000s |
| 211 | TestPromotionEvaluator.test_calculate_memory_value | unit | PASS | 0.000s |
| 212 | TestPromotionEvaluator.test_calculate_memory_value_empty | unit | PASS | 0.000s |
| 213 | TestPromotionEvaluator.test_calculate_memory_value_high | unit | PASS | 0.001s |
| 214 | TestPromotionEvaluator.test_determine_target_store_high | unit | PASS | 0.000s |
| 215 | TestPromotionEvaluator.test_determine_target_store_medium | unit | PASS | 0.000s |
| 216 | TestPromotionEvaluator.test_determine_target_store_low | unit | PASS | 0.000s |
| 217 | TestPromotionEvaluator.test_evaluate_promotes_high_value | unit | PASS | 0.000s |
| 218 | TestPromotionEvaluator.test_evaluate_old_memory_promotes | unit | PASS | 0.000s |
| 219 | TestPromotionEvaluator.test_should_promote_to_long_term | unit | PASS | 0.000s |
| 220 | TestPromotionEvaluator.test_promotion_decision_dataclass | unit | PASS | 0.000s |
| 221 | TestMemoryBlock.test_construction_basic | unit | PASS | 0.000s |
| 222 | TestMemoryBlock.test_construction_with_all_fields | unit | PASS | 0.000s |
| 223 | TestMemoryBlock.test_to_dict_roundtrip | unit | PASS | 0.000s |
| 224 | TestMemoryBlock.test_from_dict_roundtrip | unit | PASS | 0.000s |
| 225 | TestMemoryBlock.test_from_dict_defaults | unit | PASS | 0.000s |
| 226 | TestMemoryBlock.test_truncate_long_content | unit | PASS | 0.000s |
| 227 | TestMemoryBlock.test_truncate_short_content_unchanged | unit | PASS | 0.000s |
| 228 | TestShortTermMemory.test_construction_default_ttl | unit | PASS | 0.000s |
| 229 | TestShortTermMemory.test_custom_ttl | unit | PASS | 0.000s |
| 230 | TestShortTermMemory.test_to_dict_includes_ttl | unit | PASS | 0.000s |
| 231 | TestMidTermLogEvent.test_construction_defaults | unit | PASS | 0.000s |
| 232 | TestMidTermLogEvent.test_to_dict_includes_all_fields | unit | PASS | 0.000s |
| 233 | TestLongTermVectorMemory.test_construction_defaults | unit | PASS | 0.000s |
| 234 | TestLongTermVectorMemory.test_to_dict_excludes_embedding | unit | PASS | 0.000s |
| 235 | TestLongTermRelationalMemory.test_construction_defaults | unit | PASS | 0.000s |
| 236 | TestLongTermRelationalMemory.test_to_dict_truncates_value | unit | PASS | 0.000s |
| 237 | TestLongTermGraphMemory.test_construction_defaults | unit | PASS | 0.000s |
| 238 | TestLongTermGraphMemory.test_to_dict_limits_relations | unit | PASS | 0.000s |
| 239 | TestWriteResult.test_successful | unit | PASS | 0.000s |
| 240 | TestWriteResult.test_failed | unit | PASS | 0.000s |
| 241 | TestWriteResult.test_skipped | unit | PASS | 0.000s |
| 242 | TestWriteResult.test_to_dict | unit | PASS | 0.000s |
| 243 | TestCreateMemoryBlock.test_short_term | unit | PASS | 0.000s |
| 244 | TestCreateMemoryBlock.test_mid_term_log | unit | PASS | 0.000s |
| 245 | TestCreateMemoryBlock.test_long_term_vector | unit | PASS | 0.000s |
| 246 | TestCreateMemoryBlock.test_long_term_relational | unit | PASS | 0.000s |
| 247 | TestCreateMemoryBlock.test_long_term_graph | unit | PASS | 0.000s |
| 248 | TestCreateMemoryBlock.test_explicit_alias_returns_short_term | unit | PASS | 0.000s |
| 249 | TestCreateMemoryBlock.test_implicit_alias_returns_mid_term | unit | PASS | 0.000s |
| 250 | TestCreateMemoryBlock.test_title_defaults_to_content_prefix | unit | PASS | 0.001s |
| 251 | TestAgentInfo.test_construction | unit | PASS | 0.000s |
| 252 | TestAgentInfo.test_can_llm | unit | PASS | 0.000s |
| 253 | TestAgentInfo.test_can_llm_by_type | unit | PASS | 0.000s |
| 254 | TestAgentInfo.test_cannot_llm | unit | PASS | 0.000s |
| 255 | TestAgentInfo.test_can_search | unit | PASS | 0.000s |
| 256 | TestWorkspaceInfo.test_to_namespace | unit | PASS | 0.000s |
| 257 | TestWorkspaceInfo.test_to_namespace_with_team | unit | PASS | 0.000s |
| 258 | TestRequestContext.test_construction_basic | unit | PASS | 0.000s |
| 259 | TestRequestContext.test_permission_can_read | unit | PASS | 0.000s |
| 260 | TestRequestContext.test_permission_cannot_read | unit | PASS | 0.000s |
| 261 | TestRequestContext.test_permission_can_write | unit | PASS | 0.000s |
| 262 | TestRequestContext.test_permission_cannot_write | unit | PASS | 0.000s |
| 263 | TestRequestContext.test_is_admin_via_permission | unit | PASS | 0.000s |
| 264 | TestRequestContext.test_is_admin_via_role | unit | PASS | 0.000s |
| 265 | TestRequestContext.test_not_admin | unit | PASS | 0.000s |
| 266 | TestRequestContext.test_to_dict | unit | PASS | 0.000s |
| 267 | TestRequestContext.test_create_factory | unit | PASS | 0.000s |
| 268 | TestRequestContext.test_create_with_custom_request_id | unit | PASS | 0.001s |
| 269 | TestRequestContext.test_with_agent | unit | PASS | 0.000s |
| 270 | TestRequestContext.test_as_dry_run | unit | PASS | 0.000s |
| 271 | TestRecallStep.test_construction_defaults | unit | PASS | 0.000s |
| 272 | TestRecallStep.test_from_dict | unit | PASS | 0.000s |
| 273 | TestRecallStep.test_from_dict_defaults | unit | PASS | 0.000s |
| 274 | TestWriteStep.test_construction_defaults | unit | PASS | 0.000s |
| 275 | TestWriteStep.test_from_dict | unit | PASS | 0.000s |
| 276 | TestPromoteStep.test_construction_defaults | unit | PASS | 0.000s |
| 277 | TestPromoteStep.test_from_dict | unit | PASS | 0.000s |
| 278 | TestExecutionPlan.test_construction_defaults | unit | PASS | 0.000s |
| 279 | TestExecutionPlan.test_from_dict | unit | PASS | 0.000s |
| 280 | TestExecutionPlan.test_from_dict_defaults | unit | PASS | 0.000s |
| 281 | TestMemoryServiceError.test_message_stored | unit | PASS | 0.000s |
| 282 | TestMemoryServiceError.test_default_code | unit | PASS | 0.000s |
| 283 | TestMemoryServiceError.test_custom_details | unit | PASS | 0.001s |
| 284 | TestMemoryServiceError.test_to_dict | unit | PASS | 0.000s |
| 285 | TestMemoryServiceError.test_is_exception | unit | PASS | 0.000s |
| 286 | TestMemoryServiceError.test_str_is_message | unit | PASS | 0.000s |
| 287 | TestInheritance.test_inherits_from_base[ConfigurationError] | unit | PASS | 0.000s |
| 288 | TestInheritance.test_inherits_from_base[PermissionDeniedErro | unit | PASS | 0.000s |
| 289 | TestInheritance.test_inherits_from_base[PermissionError] | unit | PASS | 0.000s |
| 290 | TestInheritance.test_inherits_from_base[AuthenticationError] | unit | PASS | 0.000s |
| 291 | TestInheritance.test_inherits_from_base[TokenExpiredError] | unit | PASS | 0.000s |
| 292 | TestInheritance.test_inherits_from_base[NotFoundError] | unit | PASS | 0.000s |
| 293 | TestInheritance.test_inherits_from_base[ValidationError] | unit | PASS | 0.000s |
| 294 | TestInheritance.test_inherits_from_base[StorageError] | unit | PASS | 0.000s |
| 295 | TestInheritance.test_inherits_from_base[RecallError] | unit | PASS | 0.000s |
| 296 | TestInheritance.test_inherits_from_base[LLMError] | unit | PASS | 0.000s |
| 297 | TestInheritance.test_inherits_from_base[TimeoutError] | unit | PASS | 0.000s |
| 298 | TestInheritance.test_inherits_from_base[RateLimitError] | unit | PASS | 0.000s |
| 299 | TestInheritance.test_inherits_from_base[FastPathError] | unit | PASS | 0.000s |
| 300 | TestInheritance.test_inherits_from_base[BackendUnavailableEr | unit | PASS | 0.000s |
| 301 | TestInheritance.test_total_count | unit | PASS | 0.000s |
| 302 | TestConfigurationError.test_code | unit | PASS | 0.000s |
| 303 | TestPermissionDeniedError.test_code | unit | PASS | 0.000s |
| 304 | TestPermissionError.test_inherits_permission_denied | unit | PASS | 0.000s |
| 305 | TestPermissionError.test_code | unit | PASS | 0.000s |
| 306 | TestAuthenticationError.test_code | unit | PASS | 0.000s |
| 307 | TestTokenExpiredError.test_default_message | unit | PASS | 0.000s |
| 308 | TestTokenExpiredError.test_custom_message | unit | PASS | 0.000s |
| 309 | TestTokenExpiredError.test_inherits_auth_error | unit | PASS | 0.000s |
| 310 | TestNotFoundError.test_message_format | unit | PASS | 0.000s |
| 311 | TestNotFoundError.test_code | unit | PASS | 0.000s |
| 312 | TestValidationError.test_field_in_details | unit | PASS | 0.000s |
| 313 | TestValidationError.test_code | unit | PASS | 0.000s |
| 314 | TestStorageError.test_storage_type_in_details | unit | PASS | 0.000s |
| 315 | TestStorageError.test_no_storage_type | unit | PASS | 0.000s |
| 316 | TestRecallError.test_layer_in_details | unit | PASS | 0.000s |
| 317 | TestTimeoutError.test_operation_in_details | unit | PASS | 0.000s |
| 318 | TestRateLimitError.test_default_message | unit | PASS | 0.000s |
| 319 | TestRateLimitError.test_code | unit | PASS | 0.000s |
| 320 | TestFastPathError.test_code | unit | PASS | 0.000s |
| 321 | TestBackendUnavailableError.test_code | unit | PASS | 0.000s |
| 322 | TestInit.test_default_config | unit | PASS | 0.001s |
| 323 | TestInit.test_custom_config | unit | PASS | 0.000s |
| 324 | TestSplitSentences.test_chinese_punctuation | unit | PASS | 0.000s |
| 325 | TestSplitSentences.test_english_punctuation | unit | FAIL | 0.001s |
| 326 | TestSplitSentences.test_no_punctuation | unit | PASS | 0.000s |
| 327 | TestSplitSentences.test_empty_string | unit | PASS | 0.000s |
| 328 | TestTokenizeWords.test_chinese_text | unit | PASS | 0.000s |
| 329 | TestTokenizeWords.test_empty_string | unit | PASS | 0.000s |
| 330 | TestTokenizeWords.test_punctuation_filtered | unit | PASS | 0.000s |
| 331 | TestComputeWordFreq.test_counts_correctly | unit | PASS | 0.000s |
| 332 | TestComputeWordFreq.test_empty | unit | PASS | 0.000s |
| 333 | TestExtractKeySentences.test_returns_top_n | unit | PASS | 0.000s |
| 334 | TestExtractKeySentences.test_first_sentence_boosted | unit | PASS | 0.000s |
| 335 | TestExtractKeySentences.test_empty_text | unit | PASS | 0.000s |
| 336 | TestExtractKeySentences.test_preserves_order | unit | PASS | 0.000s |
| 337 | TestSummarizeChunk.test_normal_chunk | unit | PASS | 0.000s |
| 338 | TestSummarizeChunk.test_empty_chunk | unit | PASS | 0.000s |
| 339 | TestSummarizeChunk.test_whitespace_chunk | unit | PASS | 0.000s |
| 340 | TestSummarizeChunk.test_respects_max_length | unit | PASS | 0.000s |
| 341 | TestSummarizeDocument.test_multi_chunk | unit | PASS | 0.000s |
| 342 | TestSummarizeDocument.test_empty_chunks | unit | PASS | 0.000s |
| 343 | TestSummarizeDocument.test_respects_max_length | unit | PASS | 0.001s |
| 344 | TestGenerateHierarchicalSummary.test_returns_hierarchical_su | unit | PASS | 0.001s |
| 345 | TestGenerateHierarchicalSummary.test_empty_chunks_uses_text | unit | PASS | 0.000s |
| 346 | TestGenerateHierarchicalSummary.test_chunk_summaries_list | unit | PASS | 0.000s |
| 347 | TestJsonFormatter.test_add_fields_contains_required_keys | unit | PASS | 0.000s |
| 348 | TestJsonFormatter.test_level_matches_record | unit | PASS | 0.000s |
| 349 | TestJsonFormatter.test_logger_name_preserved | unit | PASS | 0.000s |
| 350 | TestSetupLogging.test_sets_root_logger_level | unit | PASS | 0.001s |
| 351 | TestSetupLogging.test_clears_existing_handlers | unit | PASS | 0.001s |
| 352 | TestSetupLogging.test_console_handler_uses_stdout | unit | PASS | 0.001s |
| 353 | TestSetupLogging.test_file_handler_added_when_path_provided | unit | PASS | 0.001s |
| 354 | TestSetupLogging.test_third_party_loggers_set_to_warning | unit | PASS | 0.001s |
| 355 | TestRequestLogger.test_log_request_start | unit | PASS | 0.001s |
| 356 | TestRequestLogger.test_log_request_end | unit | PASS | 0.001s |
| 357 | TestRequestLogger.test_log_request_error | unit | PASS | 0.001s |
| 358 | TestAuditLogger.test_log_login | unit | PASS | 0.001s |
| 359 | TestAuditLogger.test_log_data_write | unit | PASS | 0.001s |
| 360 | TestAuditLogger.test_log_config_change | unit | PASS | 0.001s |
| 361 | TestGlobalInstances.test_get_request_logger | unit | PASS | 0.000s |
| 362 | TestGlobalInstances.test_get_audit_logger | unit | PASS | 0.000s |
| 363 | TestRequestMetrics.test_empty_state | unit | PASS | 0.000s |
| 364 | TestRequestMetrics.test_record_success | unit | PASS | 0.000s |
| 365 | TestRequestMetrics.test_record_failure | unit | PASS | 0.000s |
| 366 | TestRequestMetrics.test_mixed_success_failure_rate | unit | PASS | 0.000s |
| 367 | TestRequestMetrics.test_average_latency | unit | PASS | 0.000s |
| 368 | TestRequestMetrics.test_percentile_latency | unit | PASS | 0.000s |
| 369 | TestRequestMetrics.test_requests_by_type | unit | PASS | 0.000s |
| 370 | TestRequestMetrics.test_requests_by_route | unit | PASS | 0.000s |
| 371 | TestRequestMetrics.test_recent_errors | unit | PASS | 0.000s |
| 372 | TestRequestMetrics.test_time_window_records | unit | PASS | 0.000s |
| 373 | TestRecallMetrics.test_empty_state | unit | PASS | 0.000s |
| 374 | TestRecallMetrics.test_record_single_recall | unit | PASS | 0.000s |
| 375 | TestRecallMetrics.test_hit_rate_by_layer | unit | PASS | 0.000s |
| 376 | TestRecallMetrics.test_fast_path_hit_rate | unit | PASS | 0.000s |
| 377 | TestRecallMetrics.test_degradation_rate | unit | PASS | 0.000s |
| 378 | TestRecallMetrics.test_degradation_reasons | unit | PASS | 0.000s |
| 379 | TestRecallMetrics.test_recall_effectiveness_empty | unit | PASS | 0.000s |
| 380 | TestRecallMetrics.test_recall_effectiveness_with_data | unit | PASS | 0.000s |
| 381 | TestMetricsCollector.test_initial_state | unit | PASS | 0.000s |
| 382 | TestMetricsCollector.test_record_llm_call | unit | PASS | 0.000s |
| 383 | TestMetricsCollector.test_llm_avg_zero_when_no_calls | unit | PASS | 0.000s |
| 384 | TestMetricsCollector.test_connections_increment_decrement | unit | PASS | 0.000s |
| 385 | TestMetricsCollector.test_connections_never_negative | unit | PASS | 0.000s |
| 386 | TestMetricsCollector.test_memory_usage | unit | PASS | 0.000s |
| 387 | TestMetricsCollector.test_reset_clears_all | unit | PASS | 0.000s |
| 388 | TestMetricsCollector.test_composite_summary_includes_sub_met | unit | PASS | 0.000s |
| 389 | TestNamespaceConstruction.test_basic_construction | unit | PASS | 0.000s |
| 390 | TestNamespaceConstruction.test_frozen | unit | PASS | 0.000s |
| 391 | TestNamespaceConstruction.test_optional_fields_default_none | unit | PASS | 0.000s |
| 392 | TestToKey.test_standard_format | unit | PASS | 0.000s |
| 393 | TestToKey.test_with_team_format | unit | PASS | 0.000s |
| 394 | TestToKey.test_with_scope_format | unit | PASS | 0.000s |
| 395 | TestToKey.test_full_format_with_all | unit | PASS | 0.000s |
| 396 | TestToKey.test_full_format_without_optional | unit | PASS | 0.000s |
| 397 | TestStorageKeys.test_redis_prefix | unit | PASS | 0.000s |
| 398 | TestStorageKeys.test_postgres_schema | unit | PASS | 0.000s |
| 399 | TestStorageKeys.test_qdrant_collection | unit | PASS | 0.000s |
| 400 | TestStorageKeys.test_neo4j_label | unit | PASS | 0.000s |
| 401 | TestWithMethods.test_with_agent_returns_new | unit | PASS | 0.000s |
| 402 | TestWithMethods.test_with_team_returns_new | unit | PASS | 0.000s |
| 403 | TestFromKey.test_standard_key | unit | PASS | 0.000s |
| 404 | TestFromKey.test_key_with_team | unit | PASS | 0.000s |
| 405 | TestFromKey.test_key_with_scope_keyword | unit | PASS | 0.001s |
| 406 | TestFromKey.test_full_key | unit | PASS | 0.000s |
| 407 | TestFromKey.test_invalid_key_too_short | unit | PASS | 0.000s |
| 408 | TestFromKey.test_roundtrip_standard | unit | PASS | 0.000s |
| 409 | TestNamespaceBuilder.test_fluent_api | unit | PASS | 0.000s |
| 410 | TestNamespaceBuilder.test_with_team_and_scope | unit | PASS | 0.000s |
| 411 | TestNamespaceBuilder.test_missing_required_raises | unit | PASS | 0.000s |
| 412 | TestNamespaceBuilder.test_constructor_args | unit | PASS | 0.000s |
| 413 | TestConvenienceFunctions.test_create_namespace | unit | PASS | 0.000s |
| 414 | TestConvenienceFunctions.test_parse_namespace | unit | PASS | 0.000s |
| 415 | TestBasicChunking.test_empty_string | unit | PASS | 0.001s |
| 416 | TestBasicChunking.test_empty_returns_start_zero | unit | PASS | 0.000s |
| 417 | TestBasicChunking.test_short_text_returns_single_chunk | unit | PASS | 0.000s |
| 418 | TestBasicChunking.test_chunk_dict_structure | unit | PASS | 0.000s |
| 419 | TestBasicChunking.test_text_below_min_chunk_size_returns_sin | unit | PASS | 0.000s |
| 420 | TestParagraphBoundary.test_paragraph_split_with_many_sentenc | unit | PASS | 0.000s |
| 421 | TestParagraphBoundary.test_paragraph_boundary_detected_in_bo | unit | PASS | 0.000s |
| 422 | TestSentenceBoundary.test_sentence_end_marks | unit | PASS | 0.000s |
| 423 | TestSentenceBoundary.test_exclamation_mark_boundary | unit | PASS | 0.000s |
| 424 | TestSentenceBoundary.test_question_mark_boundary | unit | PASS | 0.000s |
| 425 | TestSentenceBoundary.test_boundary_types_in_find_boundaries | unit | PASS | 0.000s |
| 426 | TestChunkSizeBoundaries.test_small_chunk_size_produces_more_ | unit | PASS | 0.000s |
| 427 | TestChunkSizeBoundaries.test_text_shorter_than_chunk_size | unit | PASS | 0.000s |
| 428 | TestChunkOverlap.test_overlap_default_value | unit | PASS | 0.000s |
| 429 | TestChunkOverlap.test_zero_overlap_splits_cleanly | unit | PASS | 0.000s |
| 430 | TestChunkOverlap.test_custom_overlap_set | unit | PASS | 0.000s |
| 431 | TestChunkToTexts.test_returns_strings | unit | PASS | 0.000s |
| 432 | TestChunkToTexts.test_empty_input | unit | PASS | 0.000s |
| 433 | TestMergeSmallChunks.test_tiny_chunks_merged | unit | PASS | 0.000s |
| 434 | TestFindBoundaries.test_finds_paragraph_boundaries | unit | PASS | 0.000s |
| 435 | TestFindBoundaries.test_finds_sentence_boundaries | unit | PASS | 0.000s |
| 436 | TestFindBoundaries.test_finds_subsentence_boundaries | unit | PASS | 0.000s |
| 437 | TestFindBoundaries.test_no_boundaries_in_plain_text | unit | PASS | 0.000s |
| 438 | TestFindBoundaries.test_boundaries_sorted_by_position | unit | PASS | 0.000s |
| 439 | TestMixedBoundaries.test_paragraph_and_sentence_mixed | unit | PASS | 0.000s |
| 440 | TestMultiFilterInit.test_empty_init | unit | PASS | 0.001s |
| 441 | TestAddEntityFilter.test_add_entities | unit | PASS | 0.000s |
| 442 | TestAddEntityFilter.test_empty_list_skipped | unit | PASS | 0.000s |
| 443 | TestAddEntityFilter.test_none_list_skipped | unit | PASS | 0.000s |
| 444 | TestAddEntityExactFilter.test_exact_entity | unit | PASS | 0.000s |
| 445 | TestAddTimeFilter.test_days_filter | unit | PASS | 0.000s |
| 446 | TestAddTimeFilter.test_weeks_filter | unit | PASS | 0.000s |
| 447 | TestAddRelationFilter.test_add_relations | unit | PASS | 0.000s |
| 448 | TestAddRelationFilter.test_empty_list_skipped | unit | PASS | 0.000s |
| 449 | TestAddKeywordFilter.test_add_keywords | unit | PASS | 0.000s |
| 450 | TestAddKeywordFilter.test_empty_list_skipped | unit | PASS | 0.000s |
| 451 | TestChaining.test_chain_multiple_filters | unit | PASS | 0.000s |
| 452 | TestChaining.test_clear_resets | unit | PASS | 0.000s |
| 453 | TestChaining.test_clear_chainable | unit | PASS | 0.000s |
| 454 | TestCreateFilter.test_no_args_returns_empty | unit | PASS | 0.000s |
| 455 | TestCreateFilter.test_with_entities | unit | PASS | 0.000s |
| 456 | TestCreateFilter.test_with_time_range | unit | PASS | 0.000s |
| 457 | TestCreateFilter.test_with_keywords | unit | PASS | 0.000s |
| 458 | TestCreateFilter.test_all_params | unit | PASS | 0.000s |
| 459 | TestCreateFilter.test_time_range_missing_keys_defaults | unit | PASS | 0.000s |
| 460 | TestCreateFilter.test_time_range_empty_dict_skipped | unit | PASS | 0.000s |
| 461 | TestTokenize.test_chinese_text_returns_list_of_tuples | unit | PASS | 0.020s |
| 462 | TestTokenize.test_single_char | unit | PASS | 0.017s |
| 463 | TestTokenize.test_empty_string | unit | PASS | 0.020s |
| 464 | TestTokenize.test_mixed_chinese_english | unit | PASS | 0.018s |
| 465 | TestExtractEntities.test_known_entities_in_sentence | unit | PASS | 0.029s |
| 466 | TestExtractEntities.test_filter_by_type | unit | PASS | 0.023s |
| 467 | TestExtractEntities.test_empty_string | unit | PASS | 0.019s |
| 468 | TestExtractEntities.test_no_entities_text | unit | PASS | 0.020s |
| 469 | TestExtractKeywords.test_returns_keyword_score_tuples | unit | PASS | 1.049s |
| 470 | TestExtractKeywords.test_top_k_limit | unit | PASS | 0.001s |
| 471 | TestExtractKeywords.test_empty_string | unit | PASS | 0.000s |
| 472 | TestParseDependencies.test_returns_head_relation_dependent | unit | PASS | 0.023s |
| 473 | TestParseDependencies.test_root_present | unit | PASS | 0.020s |
| 474 | TestExtractRelations.test_returns_four_tuples | unit | PASS | 0.038s |
| 475 | TestExtractRelations.test_semantic_relation_mapped | unit | PASS | 0.024s |
| 476 | TestResolveCoreferences.test_pronoun_resolution | unit | PASS | 0.017s |
| 477 | TestResolveCoreferences.test_no_pronouns | unit | PASS | 0.020s |
| 478 | TestResolveCoreferences.test_location_pronoun | unit | PASS | 0.019s |
| 479 | TestBatchExtract.test_multiple_texts | unit | PASS | 0.089s |
| 480 | TestBatchExtract.test_empty_text_in_batch | unit | PASS | 0.076s |
| 481 | TestCustomEntities.test_add_and_find_custom_entity | unit | PASS | 0.026s |
| 482 | TestGetHanLPEngine.test_returns_same_instance | unit | PASS | 0.813s |
| 483 | TestMemCubeContentConstruction.test_default_values | unit | PASS | 0.000s |
| 484 | TestMemCubeContentConstruction.test_custom_values | unit | PASS | 0.000s |
| 485 | TestMemCubeContentRoundtrip.test_to_dict_from_dict | unit | PASS | 0.001s |
| 486 | TestMemCubeContentRoundtrip.test_from_dict_missing_keys_uses | unit | PASS | 0.000s |
| 487 | TestMemCubeSchemaConstruction.test_default_mem_id_format | unit | PASS | 0.001s |
| 488 | TestMemCubeSchemaConstruction.test_custom_construction | unit | PASS | 0.000s |
| 489 | TestMemCubeSchemaRoundtrip.test_to_dict_from_dict | unit | PASS | 0.000s |
| 490 | TestAddEntityDedup.test_add_entity_no_duplicate | unit | PASS | 0.000s |
| 491 | TestAddEntityDedup.test_add_entity_updates_type | unit | PASS | 0.000s |
| 492 | TestAddRelationDedup.test_add_relation_no_duplicate | unit | PASS | 0.001s |
| 493 | TestAddRelationDedup.test_add_relation_format | unit | PASS | 0.001s |
| 494 | TestAddKeywordDedup.test_add_keyword_no_duplicate | unit | PASS | 0.000s |
| 495 | TestAddKeywordDedup.test_add_multiple_keywords | unit | PASS | 0.000s |
| 496 | TestClassifyMemType.test_event_with_time_person_verb | unit | PASS | 0.002s |
| 497 | TestClassifyMemType.test_preference | unit | PASS | 0.000s |
| 498 | TestClassifyMemType.test_parameter | unit | PASS | 0.000s |
| 499 | TestClassifyMemType.test_knowledge_default | unit | PASS | 0.000s |
| 500 | TestClassifyMemType.test_preference_takes_priority_over_know | unit | PASS | 0.000s |
| 501 | TestClassifyMemType.test_parameter_with_config | unit | PASS | 0.000s |
| 502 | TestClassifyMemType.test_no_entities_still_classifies | unit | PASS | 0.000s |
| 503 | TestAssessSensitivity.test_phone_number_is_l1 | unit | PASS | 0.001s |
| 504 | TestAssessSensitivity.test_email_is_l1 | unit | PASS | 0.000s |
| 505 | TestAssessSensitivity.test_id_card_is_l1 | unit | PASS | 0.000s |
| 506 | TestAssessSensitivity.test_person_plus_location_is_l2 | unit | PASS | 0.001s |
| 507 | TestAssessSensitivity.test_organization_is_l2 | unit | PASS | 0.000s |
| 508 | TestAssessSensitivity.test_generic_is_l3 | unit | PASS | 0.000s |
| 509 | TestCreateMemcube.test_basic_creation | unit | PASS | 0.000s |
| 510 | TestCreateMemcube.test_auto_type_classification | unit | PASS | 0.000s |
| 511 | TestCreateMemcube.test_auto_sensitivity | unit | PASS | 0.000s |
| 512 | TestCreateMemcube.test_with_entities_and_relations | unit | PASS | 0.000s |
| 513 | TestCreateMemcube.test_explicit_type_overrides_auto | unit | PASS | 0.000s |
| 514 | TestCreateMemcube.test_with_temporal_and_emotional | unit | PASS | 0.001s |
| 515 | TestCleanText.test_removes_html_tags | unit | PASS | 0.001s |
| 516 | TestCleanText.test_unescapes_html_entities | unit | PASS | 0.000s |
| 517 | TestCleanText.test_normalizes_whitespace | unit | PASS | 0.000s |
| 518 | TestCleanText.test_missing_content_key | unit | PASS | 0.000s |
| 519 | TestDeduplicate.test_identical_results_deduped | unit | PASS | 0.001s |
| 520 | TestDeduplicate.test_different_results_kept | unit | PASS | 0.001s |
| 521 | TestDeduplicate.test_keeps_more_informative | unit | PASS | 0.001s |
| 522 | TestDeduplicate.test_empty_input | unit | PASS | 0.000s |
| 523 | TestDeduplicate.test_single_result | unit | PASS | 0.000s |
| 524 | TestRerankByImportance.test_scores_assigned | unit | PASS | 0.000s |
| 525 | TestRerankByImportance.test_sorted_by_score | unit | PASS | 0.000s |
| 526 | TestRerankByImportance.test_entity_matching_boosts | unit | PASS | 0.000s |
| 527 | TestRerankByImportance.test_no_query_info | unit | PASS | 0.000s |
| 528 | TestExtractiveSummary.test_summary_created | unit | PASS | 0.001s |
| 529 | TestExtractiveSummary.test_empty_text_summary | unit | PASS | 0.000s |
| 530 | TestExtractiveSummary.test_max_len_respected | unit | PASS | 0.004s |
| 531 | TestFormatOutput.test_entity_highlighting | unit | PASS | 0.000s |
| 532 | TestFormatOutput.test_highlighted_text_field | unit | PASS | 0.000s |
| 533 | TestFormatOutput.test_no_entities_no_markup | unit | PASS | 0.000s |
| 534 | TestFullProcess.test_end_to_end | unit | PASS | 0.001s |
| 535 | TestFullProcess.test_empty_input | unit | PASS | 0.000s |
| 536 | TestFullProcess.test_single_result | unit | PASS | 0.001s |
| 537 | TestProcessBasic.test_returns_expected_keys | unit | PASS | 0.086s |
| 538 | TestProcessBasic.test_empty_query | unit | PASS | 0.000s |
| 539 | TestProcessBasic.test_none_query | unit | PASS | 0.001s |
| 540 | TestEntityExtraction.test_extracts_person_entity | unit | PASS | 0.091s |
| 541 | TestEntityExtraction.test_extracts_location_entity | unit | PASS | 0.062s |
| 542 | TestActionExtraction.test_extracts_verbs | unit | PASS | 0.080s |
| 543 | TestTimeRange.test_today | unit | PASS | 0.058s |
| 544 | TestTimeRange.test_yesterday | unit | PASS | 0.059s |
| 545 | TestTimeRange.test_last_week | unit | PASS | 0.061s |
| 546 | TestTimeRange.test_recent_n_days | unit | PASS | 0.060s |
| 547 | TestTimeRange.test_no_time_keyword | unit | PASS | 0.083s |
| 548 | TestTimeRange.test_year_pattern | unit | PASS | 0.081s |
| 549 | TestQueryRewrite.test_rewrite_expands | unit | PASS | 0.080s |
| 550 | TestQueryRewrite.test_rewrite_contains_synonyms | unit | PASS | 0.081s |
| 551 | TestFilterBuilding.test_filters_contain_entities | unit | PASS | 0.075s |
| 552 | TestFilterBuilding.test_filters_contain_time | unit | PASS | 0.062s |
| 553 | TestFilterBuilding.test_filters_contain_relation_type | unit | PASS | 0.084s |
| 554 | TestIntentClassification.test_list_query_intent | unit | PASS | 0.065s |
| 555 | TestIntentClassification.test_time_query_intent | unit | PASS | 0.061s |
| 556 | TestIntentClassification.test_fact_query_default | unit | PASS | 0.070s |
| 557 | TestProcessQueryFunction.test_convenience_function | unit | PASS | 0.072s |
| 558 | TestAuthPrincipal.test_basic_construction | unit | PASS | 0.000s |
| 559 | TestAuthPrincipal.test_can_read_with_read_permission | unit | PASS | 0.000s |
| 560 | TestAuthPrincipal.test_cannot_write_with_read_permission | unit | PASS | 0.000s |
| 561 | TestAuthPrincipal.test_can_write_with_rw_permission | unit | PASS | 0.000s |
| 562 | TestAuthPrincipal.test_is_admin_via_permission | unit | PASS | 0.000s |
| 563 | TestAuthPrincipal.test_is_admin_via_role | unit | PASS | 0.000s |
| 564 | TestAuthPrincipal.test_has_permission_admin_bypass | unit | PASS | 0.000s |
| 565 | TestAuthPrincipal.test_has_permission_read | unit | PASS | 0.000s |
| 566 | TestAuthPrincipal.test_has_permission_write | unit | PASS | 0.000s |
| 567 | TestAuthPrincipal.test_has_permission_unknown_returns_false | unit | PASS | 0.000s |
| 568 | TestPermissionChecker.test_admin_has_all_permissions | unit | PASS | 0.000s |
| 569 | TestPermissionChecker.test_read_permission_blocked_for_non_r | unit | PASS | 0.000s |
| 570 | TestPermissionChecker.test_write_permission_blocked_for_non_ | unit | PASS | 0.000s |
| 571 | TestPermissionChecker.test_read_granted_via_scope | unit | PASS | 0.000s |
| 572 | TestPermissionChecker.test_role_based_permission | unit | PASS | 0.000s |
| 573 | TestPermissionChecker.test_role_permission_blocked_by_token_ | unit | PASS | 0.000s |
| 574 | TestPermissionChecker.test_scope_based_permission | unit | PASS | 0.000s |
| 575 | TestPermissionChecker.test_require_permission_raises | unit | PASS | 0.000s |
| 576 | TestPermissionChecker.test_require_permission_passes_for_adm | unit | PASS | 0.001s |
| 577 | TestPermissionChecker.test_require_permission_passes_via_sco | unit | PASS | 0.001s |
| 578 | TestPermissionCheckerScopeAccess.test_global_accessible_by_a | unit | PASS | 0.000s |
| 579 | TestPermissionCheckerScopeAccess.test_private_by_creator | unit | PASS | 0.001s |
| 580 | TestPermissionCheckerScopeAccess.test_private_denied_for_oth | unit | PASS | 0.000s |
| 581 | TestPermissionCheckerScopeAccess.test_admin_bypasses_scope | unit | PASS | 0.000s |
| 582 | TestTokenValidator.test_validate_token_key_read | unit | PASS | 0.001s |
| 583 | TestTokenValidator.test_validate_token_key_rw | unit | PASS | 0.001s |
| 584 | TestTokenValidator.test_validate_token_key_admin | unit | PASS | 0.001s |
| 585 | TestTokenValidator.test_validate_api_key | unit | PASS | 0.001s |
| 586 | TestTokenValidator.test_validate_api_key_without_store_raise | unit | PASS | 0.001s |
| 587 | TestTokenValidator.test_validate_jwt | unit | PASS | 0.001s |
| 588 | TestTokenValidator.test_validate_jwt_permission_mapping | unit | PASS | 0.001s |
| 589 | TestTokenValidator.test_validate_jwt_invalid_raises | unit | PASS | 0.001s |
| 590 | TestGlobalInstances.test_get_permission_checker | unit | PASS | 0.000s |
| 591 | TestGlobalInstances.test_get_token_validator | unit | PASS | 0.000s |
| 592 | TestImportancePolicy.test_calculate_importance_basic | unit | PASS | 0.000s |
| 593 | TestImportancePolicy.test_calculate_importance_old_no_eviden | unit | PASS | 0.000s |
| 594 | TestImportancePolicy.test_is_high_importance | unit | PASS | 0.000s |
| 595 | TestImportancePolicy.test_is_promotable_threshold | unit | PASS | 0.000s |
| 596 | TestImportancePolicy.test_importance_decay_factor | unit | PASS | 0.000s |
| 597 | TestImportancePolicy.test_source_type_scoring | unit | PASS | 0.000s |
| 598 | TestPromotionPolicy.test_should_promote_all_criteria_met | unit | PASS | 0.000s |
| 599 | TestPromotionPolicy.test_should_promote_low_importance_rejec | unit | PASS | 0.000s |
| 600 | TestPromotionPolicy.test_should_promote_low_confidence_rejec | unit | PASS | 0.000s |
| 601 | TestPromotionPolicy.test_should_promote_too_old_rejected | unit | PASS | 0.000s |
| 602 | TestPromotionPolicy.test_determine_target_layer_short_to_mid | unit | PASS | 0.000s |
| 603 | TestPromotionPolicy.test_determine_target_layer_short_stays | unit | PASS | 0.000s |
| 604 | TestPromotionPolicy.test_determine_target_layer_mid_to_long | unit | PASS | 0.000s |
| 605 | TestPromotionPolicy.test_determine_target_layer_mid_stays | unit | PASS | 0.001s |
| 606 | TestPromotionPolicy.test_calculate_promotion_priority_range | unit | PASS | 0.000s |
| 607 | TestPromotionPolicy.test_calculate_promotion_priority_higher | unit | PASS | 0.000s |
| 608 | TestRetentionPolicy.test_ttl_short_term | unit | PASS | 0.001s |
| 609 | TestRetentionPolicy.test_ttl_mid_term | unit | PASS | 0.000s |
| 610 | TestRetentionPolicy.test_ttl_long_term_is_zero | unit | PASS | 0.000s |
| 611 | TestRetentionPolicy.test_custom_ttl | unit | PASS | 0.000s |
| 612 | TestRetentionPolicy.test_should_expire_expired | unit | PASS | 0.000s |
| 613 | TestRetentionPolicy.test_should_expire_not_expired | unit | PASS | 0.000s |
| 614 | TestRetentionPolicy.test_should_expire_long_term_never | unit | PASS | 0.000s |
| 615 | TestRetentionPolicy.test_should_expire_no_created_at | unit | PASS | 0.000s |
| 616 | TestRetentionPolicy.test_cleanup_settings | unit | PASS | 0.000s |
| 617 | TestPolicyEngine.test_evaluate_promotion_qualified | unit | PASS | 0.000s |
| 618 | TestPolicyEngine.test_evaluate_promotion_not_qualified | unit | PASS | 0.000s |
| 619 | TestPolicyEngine.test_evaluate_retention_fresh | unit | PASS | 0.000s |
| 620 | TestPolicyEngine.test_evaluate_retention_no_created_at | unit | PASS | 0.001s |
| 621 | TestPolicyEngine.test_evaluate_retention_long_term | unit | PASS | 0.000s |
| 622 | TestPolicyEngine.test_evaluate_importance | unit | PASS | 0.001s |
| 623 | TestPolicyEngine.test_get_route_decision_fast | unit | PASS | 0.000s |
| 624 | TestPolicyEngine.test_get_route_decision_standard_has_keywor | unit | PASS | 0.000s |
| 625 | TestPolicyEngine.test_get_route_decision_standard_long_query | unit | PASS | 0.000s |
| 626 | TestPolicyEngine.test_get_route_decision_disabled | unit | PASS | 0.000s |
| 627 | TestInit.test_default_config | unit | PASS | 0.001s |
| 628 | TestInit.test_custom_config | unit | PASS | 0.000s |
| 629 | TestGetLayerTimeout.test_short_term_timeout | unit | PASS | 0.000s |
| 630 | TestGetLayerTimeout.test_mid_term_timeout | unit | PASS | 0.000s |
| 631 | TestGetLayerTimeout.test_long_term_timeout | unit | PASS | 0.000s |
| 632 | TestRecallShortTerm.test_returns_matching_memory | unit | PASS | 0.001s |
| 633 | TestRecallShortTerm.test_returns_empty_when_no_match | unit | PASS | 0.002s |
| 634 | TestRecallShortTerm.test_returns_empty_when_no_data | unit | PASS | 0.001s |
| 635 | TestRecallShortTerm.test_handles_error_gracefully | unit | PASS | 0.001s |
| 636 | TestRecallVector.test_returns_memory_blocks | unit | PASS | 0.001s |
| 637 | TestRecallVector.test_handles_error | unit | PASS | 0.001s |
| 638 | TestMergeResults.test_deduplicates_by_content | unit | PASS | 0.000s |
| 639 | TestMergeResults.test_respects_limit | unit | PASS | 0.000s |
| 640 | TestMergeResults.test_empty_results | unit | PASS | 0.000s |
| 641 | TestHealthCheck.test_all_healthy | unit | PASS | 0.003s |
| 642 | TestHealthCheck.test_partial_failure | unit | PASS | 0.003s |
| 643 | TestHashPassword.test_format_contains_dollar | unit | PASS | 0.120s |
| 644 | TestHashPassword.test_deterministic_with_known_salt | unit | PASS | 0.258s |
| 645 | TestHashPassword.test_different_salts_different_hashes | unit | PASS | 0.253s |
| 646 | TestVerifyPassword.test_correct_password | unit | PASS | 0.240s |
| 647 | TestVerifyPassword.test_wrong_password | unit | PASS | 0.238s |
| 648 | TestVerifyPassword.test_malformed_hash_returns_false | unit | PASS | 0.000s |
| 649 | TestVerifyPassword.test_empty_hash_returns_false | unit | PASS | 0.000s |
| 650 | TestCreateJWT.test_returns_string | unit | PASS | 0.000s |
| 651 | TestCreateJWT.test_token_is_decodable | unit | PASS | 0.001s |
| 652 | TestCreateJWT.test_custom_expiration | unit | PASS | 0.001s |
| 653 | TestCreateJWT.test_wrong_secret_fails | unit | PASS | 0.001s |
| 654 | TestDecodeJWT.test_expired_token_raises | unit | PASS | 0.001s |
| 655 | TestDecodeJWT.test_custom_algorithm | unit | PASS | 0.001s |
| 656 | TestGenerateApiKey.test_default_prefix | unit | PASS | 0.000s |
| 657 | TestGenerateApiKey.test_custom_prefix | unit | PASS | 0.000s |
| 658 | TestGenerateApiKey.test_uniqueness | unit | PASS | 0.000s |
| 659 | TestGenerateTokenKey.test_default_permission | unit | PASS | 0.000s |
| 660 | TestGenerateTokenKey.test_custom_permission | unit | PASS | 0.000s |
| 661 | TestGenerateTokenKey.test_uniqueness | unit | PASS | 0.000s |
| 662 | TestUtcNow.test_returns_utc_datetime | unit | PASS | 0.000s |
| 663 | TestTimestampConversions.test_roundtrip | unit | PASS | 0.000s |
| 664 | TestSensitiveDataRedactor.test_redact_email | unit | PASS | 0.001s |
| 665 | TestSensitiveDataRedactor.test_redact_phone | unit | PASS | 0.001s |
| 666 | TestSensitiveDataRedactor.test_redact_ip | unit | PASS | 0.001s |
| 667 | TestSensitiveDataRedactor.test_redact_api_key | unit | PASS | 0.001s |
| 668 | TestSensitiveDataRedactor.test_redact_jwt_token | unit | PASS | 0.001s |
| 669 | TestSensitiveDataRedactor.test_redact_all_types_when_none_sp | unit | PASS | 0.001s |
| 670 | TestSensitiveDataRedactor.test_redact_dict_masks_sensitive_k | unit | PASS | 0.000s |
| 671 | TestSensitiveDataRedactor.test_redact_dict_nested | unit | PASS | 0.000s |
| 672 | TestRedactSensitiveDataHelper.test_redact_email_via_helper | unit | PASS | 0.001s |
| 673 | TestRedactSensitiveDataHelper.test_redact_dict_via_helper | unit | PASS | 0.001s |
| 674 | TestExtractKeywords.test_empty_string_returns_empty_list | unit | PASS | 0.000s |
| 675 | TestExtractKeywords.test_whitespace_only_returns_empty_list | unit | PASS | 0.000s |
| 676 | TestExtractKeywords.test_none_like_empty_returns_empty_list | unit | PASS | 0.001s |
| 677 | TestExtractKeywords.test_single_chinese_char_filtered | unit | PASS | 0.001s |
| 678 | TestExtractKeywords.test_single_english_char_filtered | unit | PASS | 0.000s |
| 679 | TestExtractKeywords.test_chinese_text_extracts_keywords | unit | PASS | 0.000s |
| 680 | TestExtractKeywords.test_english_tokens_preserved | unit | PASS | 0.000s |
| 681 | TestExtractKeywords.test_english_stopwords_filtered | unit | PASS | 0.000s |
| 682 | TestExtractKeywords.test_chinese_stopwords_filtered | unit | PASS | 0.001s |
| 683 | TestExtractKeywords.test_mixed_chinese_english | unit | PASS | 0.001s |
| 684 | TestExtractKeywords.test_deduplication | unit | PASS | 0.000s |
| 685 | TestExtractKeywords.test_numbers_preserved | unit | PASS | 0.000s |
| 686 | TestExtractKeywords.test_case_insensitive_ascii | unit | PASS | 0.000s |
| 687 | TestExtractKeywords.test_punctuation_symbols_filtered | unit | PASS | 0.000s |
| 688 | TestExtractKeywords.test_short_two_char_english_kept | unit | PASS | 0.000s |
| 689 | TestConfidence.test_valid_construction | unit | PASS | 0.000s |
| 690 | TestConfidence.test_boundary_zero | unit | PASS | 0.000s |
| 691 | TestConfidence.test_boundary_one | unit | PASS | 0.000s |
| 692 | TestConfidence.test_negative_rejected | unit | PASS | 0.001s |
| 693 | TestConfidence.test_above_one_rejected | unit | PASS | 0.000s |
| 694 | TestConfidence.test_frozen_immutability | unit | PASS | 0.000s |
| 695 | TestConfidence.test_ordering | unit | PASS | 0.000s |
| 696 | TestConfidence.test_categorize_high | unit | PASS | 0.000s |
| 697 | TestConfidence.test_categorize_medium | unit | PASS | 0.000s |
| 698 | TestConfidence.test_categorize_low | unit | PASS | 0.000s |
| 699 | TestConfidence.test_categorize_very_low | unit | PASS | 0.000s |
| 700 | TestConfidence.test_to_dict_from_dict_roundtrip | unit | PASS | 0.000s |
| 701 | TestImportanceScore.test_valid | unit | PASS | 0.000s |
| 702 | TestImportanceScore.test_negative_rejected | unit | PASS | 0.000s |
| 703 | TestImportanceScore.test_above_one_rejected | unit | PASS | 0.001s |
| 704 | TestImportanceScore.test_frozen | unit | PASS | 0.000s |
| 705 | TestImportanceScore.test_should_promote_true | unit | PASS | 0.000s |
| 706 | TestImportanceScore.test_should_promote_false | unit | PASS | 0.000s |
| 707 | TestImportanceScore.test_to_dict_from_dict | unit | PASS | 0.000s |
| 708 | TestRelevanceScore.test_valid | unit | PASS | 0.000s |
| 709 | TestRelevanceScore.test_negative_rejected | unit | PASS | 0.000s |
| 710 | TestRelevanceScore.test_above_one_rejected | unit | PASS | 0.000s |
| 711 | TestRelevanceScore.test_frozen | unit | PASS | 0.001s |
| 712 | TestRelevanceScore.test_to_dict_from_dict | unit | PASS | 0.000s |
| 713 | TestMemoryId.test_new_generates_uuid | unit | PASS | 0.000s |
| 714 | TestMemoryId.test_new_unique | unit | PASS | 0.000s |
| 715 | TestMemoryId.test_from_string | unit | PASS | 0.000s |
| 716 | TestMemoryId.test_str_representation | unit | PASS | 0.000s |
| 717 | TestMemoryId.test_to_dict_from_dict | unit | PASS | 0.000s |
| 718 | TestMemoryId.test_frozen | unit | PASS | 0.000s |
| 719 | TestNamespace.test_valid_construction | unit | PASS | 0.000s |
| 720 | TestNamespace.test_with_team | unit | PASS | 0.000s |
| 721 | TestNamespace.test_to_string_without_team | unit | PASS | 0.000s |
| 722 | TestNamespace.test_to_string_with_team | unit | PASS | 0.000s |
| 723 | TestNamespace.test_from_string_3_parts | unit | PASS | 0.000s |
| 724 | TestNamespace.test_from_string_4_parts | unit | PASS | 0.000s |
| 725 | TestNamespace.test_from_string_invalid | unit | PASS | 0.001s |
| 726 | TestNamespace.test_empty_tenant_rejected | unit | PASS | 0.000s |
| 727 | TestNamespace.test_empty_workspace_rejected | unit | PASS | 0.000s |
| 728 | TestNamespace.test_empty_agent_rejected | unit | PASS | 0.000s |
| 729 | TestNamespace.test_special_chars_rejected | unit | PASS | 0.000s |
| 730 | TestNamespace.test_valid_chars | unit | PASS | 0.000s |
| 731 | TestNamespace.test_frozen | unit | PASS | 0.000s |
| 732 | TestQuery.test_from_text_english_question | unit | PASS | 0.000s |
| 733 | TestQuery.test_from_text_english_statement | unit | PASS | 0.000s |
| 734 | TestQuery.test_from_text_chinese | unit | PASS | 0.000s |
| 735 | TestQuery.test_from_text_normalizes_whitespace | unit | PASS | 0.000s |
| 736 | TestQuery.test_from_text_question_start_words | unit | PASS | 0.000s |
| 737 | TestQuery.test_to_dict_from_dict | unit | PASS | 0.000s |
| 738 | TestQuery.test_frozen | unit | PASS | 0.000s |
| 739 | TestTimeWindow.test_valid_construction | unit | PASS | 0.000s |
| 740 | TestTimeWindow.test_end_before_start_rejected | unit | PASS | 0.000s |
| 741 | TestTimeWindow.test_equal_start_end | unit | PASS | 0.000s |
| 742 | TestTimeWindow.test_duration_seconds | unit | PASS | 0.000s |
| 743 | TestTimeWindow.test_contains | unit | PASS | 0.000s |
| 744 | TestTimeWindow.test_overlaps_true | unit | PASS | 0.000s |
| 745 | TestTimeWindow.test_overlaps_false | unit | PASS | 0.000s |
| 746 | TestTimeWindow.test_frozen | unit | PASS | 0.000s |
| 747 | TestTTL.test_valid_construction | unit | PASS | 0.000s |
| 748 | TestTTL.test_zero_allowed | unit | PASS | 0.000s |
| 749 | TestTTL.test_negative_rejected | unit | PASS | 0.000s |
| 750 | TestTTL.test_human_readable_days | unit | PASS | 0.000s |
| 751 | TestTTL.test_human_readable_hours | unit | PASS | 0.000s |
| 752 | TestTTL.test_human_readable_minutes | unit | PASS | 0.000s |
| 753 | TestTTL.test_human_readable_seconds | unit | PASS | 0.000s |
| 754 | TestTTL.test_to_dict_from_dict | unit | PASS | 0.000s |
| 755 | TestTTL.test_frozen | unit | PASS | 0.000s |
| 756 | TestRecallTimeWindow.test_default_window | unit | PASS | 0.000s |
| 757 | TestAdminListUsers.test_list_users_200 | integration | PASS | 0.025s |
| 758 | TestAdminListUsers.test_list_users_pagination | integration | PASS | 0.005s |
| 759 | TestAdminListUsers.test_list_users_no_auth_401 | integration | PASS | 0.004s |
| 760 | TestAdminListUsers.test_list_users_non_admin_403 | integration | PASS | 0.004s |
| 761 | TestAdminUpdateRoles.test_update_roles_200 | integration | PASS | 0.169s |
| 762 | TestAdminUpdateRoles.test_update_roles_no_auth_401 | integration | PASS | 0.005s |
| 763 | TestAdminUpdateStatus.test_update_status_200 | integration | PASS | 0.168s |
| 764 | TestAdminUpdateStatus.test_update_status_no_auth_401 | integration | PASS | 0.005s |
| 765 | TestAdminCreateApiKey.test_create_api_key_200 | integration | PASS | 0.170s |
| 766 | TestAdminCreateApiKey.test_create_api_key_no_auth_401 | integration | PASS | 0.005s |
| 767 | TestRegister.test_register_200 | integration | PASS | 0.187s |
| 768 | TestRegister.test_register_returns_token_type_bearer | integration | PASS | 0.171s |
| 769 | TestRegister.test_register_duplicate_username_400 | integration | PASS | 0.171s |
| 770 | TestRegister.test_register_missing_fields_422 | integration | PASS | 0.005s |
| 771 | TestLogin.test_login_200 | integration | PASS | 0.314s |
| 772 | TestLogin.test_login_wrong_password_401 | integration | PASS | 0.291s |
| 773 | TestLogin.test_login_nonexistent_user_401 | integration | PASS | 0.004s |
| 774 | TestLogin.test_login_missing_fields_422 | integration | PASS | 0.005s |
| 775 | TestMe.test_me_with_valid_token_200 | integration | PASS | 0.172s |
| 776 | TestMe.test_me_without_token_403 | integration | PASS | 0.003s |
| 777 | TestMe.test_me_with_expired_token_401 | integration | PASS | 0.003s |
| 778 | TestMe.test_me_with_invalid_token_401 | integration | PASS | 0.004s |
| 779 | TestRefresh.test_refresh_200 | integration | PASS | 0.195s |
| 780 | TestRefresh.test_refresh_invalid_token_401 | integration | PASS | 0.005s |
| 781 | TestRefresh.test_refresh_missing_field_422 | integration | PASS | 0.004s |
| 782 | TestDashboardOverview.test_overview_200 | integration | SKIP | 0.063s |
| 783 | TestDashboardOverview.test_overview_has_request_counts | integration | SKIP | 0.056s |
| 784 | TestDashboardOverview.test_overview_no_auth_401 | integration | PASS | 0.003s |
| 785 | TestDashboardOverview.test_overview_non_admin_403 | integration | PASS | 0.005s |
| 786 | TestDashboardRequests.test_requests_200 | integration | PASS | 0.005s |
| 787 | TestDashboardRequests.test_requests_no_auth_401 | integration | PASS | 0.002s |
| 788 | TestDashboardRequestDetail.test_request_detail_200 | integration | PASS | 0.005s |
| 789 | TestDashboardRequestDetail.test_request_detail_no_auth_401 | integration | PASS | 0.002s |
| 790 | TestDashboardMemoryActivity.test_memory_activity_200 | integration | PASS | 0.005s |
| 791 | TestDashboardMemoryActivity.test_memory_activity_pagination | integration | PASS | 0.005s |
| 792 | TestDashboardMemoryActivity.test_memory_activity_no_auth_401 | integration | PASS | 0.002s |
| 793 | TestHealthCheck.test_health_returns_200 | integration | PASS | 0.003s |
| 794 | TestHealthCheck.test_health_has_status_field | integration | PASS | 0.003s |
| 795 | TestHealthCheck.test_health_has_timestamp | integration | PASS | 0.003s |
| 796 | TestHealthCheck.test_health_has_components | integration | PASS | 0.003s |
| 797 | TestStoreMemCube.test_store_memcube_200 | integration | SKIP | 0.012s |
| 798 | TestStoreMemCube.test_store_memcube_missing_original_text_40 | integration | SKIP | 0.009s |
| 799 | TestStoreMemCube.test_store_memcube_no_auth_401 | integration | PASS | 0.003s |
| 800 | TestStoreMemCube.test_store_memcube_invalid_body_422 | integration | PASS | 0.003s |
| 801 | TestRecallMemCube.test_recall_200 | integration | PASS | 0.148s |
| 802 | TestRecallMemCube.test_recall_no_auth_401 | integration | PASS | 0.004s |
| 803 | TestRecallMemCube.test_recall_missing_query_422 | integration | PASS | 0.004s |
| 804 | TestRecallMemCube.test_recall_with_filters | integration | PASS | 0.086s |
| 805 | TestGetMemCube.test_get_memcube_not_found_404 | integration | PASS | 0.004s |
| 806 | TestGetMemCube.test_get_memcube_no_auth_401 | integration | PASS | 0.004s |
| 807 | TestDeleteMemCube.test_delete_memcube_not_found_404 | integration | PASS | 0.003s |
| 808 | TestDeleteMemCube.test_delete_memcube_no_auth_401 | integration | PASS | 0.003s |
| 809 | TestWriteMemory.test_write_memory_200 | integration | PASS | 1.691s |
| 810 | TestWriteMemory.test_write_memory_no_auth_401 | integration | PASS | 0.008s |
| 811 | TestWriteMemory.test_write_memory_missing_content_422 | integration | PASS | 0.004s |
| 812 | TestWriteMemory.test_write_memory_empty_content_422 | integration | PASS | 0.003s |
| 813 | TestReadMemory.test_read_memory_200 | integration | PASS | 0.109s |
| 814 | TestReadMemory.test_read_memory_no_auth_401 | integration | PASS | 0.004s |
| 815 | TestReadMemory.test_read_memory_missing_query_422 | integration | PASS | 0.009s |
| 816 | TestMemoryStream.test_stream_sse_content_type | integration | PASS | 0.035s |
| 817 | TestMemoryStream.test_stream_yields_data_lines | integration | PASS | 0.027s |
| 818 | TestMemoryStream.test_stream_no_auth_401 | integration | PASS | 0.005s |
| 819 | TestMemoryStream.test_stream_missing_request_422 | integration | PASS | 0.005s |
| 820 | TestMemoryHistory.test_history_200 | integration | PASS | 0.005s |
| 821 | TestMemoryHistory.test_history_no_auth_401 | integration | PASS | 0.004s |
| 822 | TestGetMemoryById.test_get_memory_not_found_404 | integration | PASS | 0.005s |
| 823 | TestGetMemoryById.test_get_memory_no_auth_401 | integration | PASS | 0.004s |
| 824 | TestGetMemoryById.test_get_memory_missing_namespace_422 | integration | PASS | 0.004s |
| 825 | TestDeleteMemoryById.test_delete_memory_not_found_404 | integration | PASS | 0.004s |
| 826 | TestDeleteMemoryById.test_delete_memory_no_auth_401 | integration | PASS | 0.003s |
| 827 | TestDeleteMemoryById.test_delete_memory_missing_namespace_42 | integration | PASS | 0.004s |
| 828 | TestNLPProcess.test_process_200 | integration | PASS | 0.065s |
| 829 | TestNLPProcess.test_process_returns_memcube_data | integration | PASS | 0.059s |
| 830 | TestNLPProcess.test_process_no_auth_401 | integration | PASS | 0.006s |
| 831 | TestNLPProcess.test_process_missing_text_422 | integration | PASS | 0.004s |
| 832 | TestNLPProcess.test_process_different_mem_types | integration | PASS | 0.188s |
| 833 | TestNLPQuery.test_query_200 | integration | PASS | 0.070s |
| 834 | TestNLPQuery.test_query_extracts_actions | integration | PASS | 0.092s |
| 835 | TestNLPQuery.test_query_no_auth_401 | integration | PASS | 0.004s |
| 836 | TestNLPQuery.test_query_missing_query_422 | integration | PASS | 0.005s |
| 837 | TestNLPChunk.test_chunk_200 | integration | PASS | 0.007s |
| 838 | TestNLPChunk.test_chunk_returns_text_fields | integration | PASS | 0.004s |
| 839 | TestNLPChunk.test_chunk_no_auth_401 | integration | PASS | 0.004s |
| 840 | TestNLPChunk.test_chunk_missing_text_422 | integration | PASS | 0.004s |
| 841 | TestNLPFilter.test_filter_200 | integration | PASS | 0.010s |
| 842 | TestNLPFilter.test_filter_with_time_range | integration | PASS | 0.006s |
| 843 | TestNLPFilter.test_filter_empty_200 | integration | PASS | 0.005s |
| 844 | TestNLPFilter.test_filter_no_auth_401 | integration | PASS | 0.004s |
| 845 | TestNLPHealth.test_nlp_health_200 | integration | PASS | 0.006s |
| 846 | TestNLPHealth.test_nlp_health_has_model_info | integration | PASS | 0.007s |
| 847 | TestNLPHealth.test_nlp_health_no_auth_401 | integration | PASS | 0.004s |
| 848 | TestNLPStream.test_stream_sse_content_type | integration | PASS | 0.148s |
| 849 | TestNLPStream.test_stream_yields_data_lines | integration | PASS | 0.152s |
| 850 | TestNLPStream.test_stream_contains_event_fields | integration | PASS | 0.156s |
| 851 | TestNLPStream.test_stream_no_auth_401 | integration | PASS | 0.005s |
| 852 | TestNLPStream.test_stream_missing_text_422 | integration | PASS | 0.005s |
| 853 | TestSSEStreamingViaHTTP.test_stream_endpoint_exists | integration | PASS | 0.026s |
| 854 | TestSSEStreamingViaHTTP.test_stream_response_format | integration | PASS | 0.025s |
| 855 | TestSSEStreamingViaHTTP.test_stream_contains_expected_phases | integration | FAIL | 0.026s |
| 856 | TestSSEStreamingViaHTTP.test_stream_dry_run | integration | PASS | 0.027s |
| 857 | TestSSEStreamingViaHTTP.test_stream_dry_run_returns_final | integration | FAIL | 0.026s |
| 858 | TestSSEStreamingViaHTTP.test_stream_with_auth | integration | PASS | 0.021s |
| 859 | TestSSEStreamingViaHTTP.test_stream_without_auth | integration | PASS | 0.005s |
| 860 | TestSSEStreamingViaHTTP.test_stream_with_invalid_token | integration | PASS | 0.006s |
| 861 | TestSSEStreamingViaHTTP.test_stream_missing_request_field_42 | integration | PASS | 0.004s |
| 862 | TestSSEStreamingViaHTTP.test_stream_error_event_on_nlp_failu | integration | PASS | 0.018s |
| 863 | TestSSEStreamingViaHTTP.test_stream_sse_headers | integration | PASS | 0.027s |
| 864 | TestSSEStreamingViaHTTP.test_stream_entity_events | integration | PASS | 0.026s |
| 865 | TestMultiLayerRecallViaHTTP.test_recall_after_short_term_wri | integration | PASS | 1.099s |
| 866 | TestMultiLayerRecallViaHTTP.test_recall_after_vector_write | integration | PASS | 1.169s |
| 867 | TestMultiLayerRecallViaHTTP.test_recall_mixed_sources | integration | PASS | 3.846s |
| 868 | TestMultiLayerRecallViaHTTP.test_recall_performance_baseline | integration | PASS | 10.356s |
| 869 | TestMultiLayerRecallViaHTTP.test_recall_with_different_queri | integration | PASS | 1.169s |
| 870 | TestMultiLayerRecallViaHTTP.test_recall_pagination | integration | PASS | 19.111s |
| 871 | TestMultiLayerRecallViaHTTP.test_read_endpoint_consistency | integration | PASS | 1.100s |
| 872 | TestMultiLayerRecallViaHTTP.test_recall_without_auth_401 | integration | PASS | 0.004s |
| 873 | TestMultiLayerRecallViaHTTP.test_read_without_auth_401 | integration | PASS | 0.004s |
| 874 | TestMultiLayerRecallViaHTTP.test_write_without_auth_401 | integration | PASS | 0.004s |
| 875 | TestNERAccuracy.test_organization_entity_from_company | integration | PASS | 0.024s |
| 876 | TestNERAccuracy.test_person_entity | integration | PASS | 0.024s |
| 877 | TestNERAccuracy.test_location_entity | integration | PASS | 0.026s |
| 878 | TestNERAccuracy.test_multiple_entity_types | integration | PASS | 0.027s |
| 879 | TestNERAccuracy.test_entity_confidence_range | integration | PASS | 0.025s |
| 880 | TestNERAccuracy.test_entities_with_type_filter | integration | PASS | 0.025s |
| 881 | TestClassificationAccuracy.test_preference_classification | integration | PASS | 0.000s |
| 882 | TestClassificationAccuracy.test_parameter_classification | integration | PASS | 0.001s |
| 883 | TestClassificationAccuracy.test_event_classification | integration | PASS | 0.001s |
| 884 | TestClassificationAccuracy.test_knowledge_default | integration | PASS | 0.000s |
| 885 | TestClassificationAccuracy.test_preference_takes_priority_ov | integration | PASS | 0.001s |
| 886 | TestClassificationAccuracy.test_config_keyword_is_parameter | integration | PASS | 0.001s |
| 887 | TestClassificationAccuracy.test_threshold_keyword_is_paramet | integration | PASS | 0.001s |
| 888 | TestSentimentAccuracy.test_frustrated_sentiment | integration | PASS | 0.000s |
| 889 | TestSentimentAccuracy.test_positive_with_success | integration | PASS | 0.000s |
| 890 | TestSentimentAccuracy.test_negative_with_crash | integration | FAIL | 0.001s |
| 891 | TestSentimentAccuracy.test_positive_with_satisfaction | integration | PASS | 0.000s |
| 892 | TestSentimentAccuracy.test_negative_with_failure | integration | PASS | 0.000s |
| 893 | TestSentimentAccuracy.test_neutral_for_plain_text | integration | PASS | 0.000s |
| 894 | TestSentimentAccuracy.test_frustrated_takes_priority | integration | PASS | 0.000s |
| 895 | TestSentimentAccuracy.test_mixed_positive_dominates | integration | PASS | 0.000s |
| 896 | TestSentimentAccuracy.test_mixed_negative_dominates | integration | PASS | 0.000s |
| 897 | TestTemporalAccuracy.test_full_date | integration | PASS | 0.000s |
| 898 | TestTemporalAccuracy.test_year_month | integration | PASS | 0.000s |
| 899 | TestTemporalAccuracy.test_year_only | integration | PASS | 0.000s |
| 900 | TestTemporalAccuracy.test_relative_time_today | integration | PASS | 0.000s |
| 901 | TestTemporalAccuracy.test_relative_time_yesterday | integration | PASS | 0.000s |
| 902 | TestTemporalAccuracy.test_relative_time_this_week | integration | PASS | 0.000s |
| 903 | TestTemporalAccuracy.test_no_time_returns_none | integration | PASS | 0.000s |
| 904 | TestChunkingQuality.test_chunks_respect_sentence_boundaries | integration | PASS | 0.000s |
| 905 | TestChunkingQuality.test_chunk_sizes_within_min_max | integration | PASS | 0.001s |
| 906 | TestChunkingQuality.test_paragraph_boundary_preferred | integration | PASS | 0.001s |
| 907 | TestChunkingQuality.test_no_content_loss | integration | PASS | 0.000s |
| 908 | TestChunkingQuality.test_single_short_text_no_split | integration | PASS | 0.000s |
| 909 | TestSensitivityAccuracy.test_phone_number_is_pii_l1 | integration | PASS | 0.000s |
| 910 | TestSensitivityAccuracy.test_email_is_pii_l1 | integration | PASS | 0.000s |
| 911 | TestSensitivityAccuracy.test_id_card_is_pii_l1 | integration | PASS | 0.000s |
| 912 | TestSensitivityAccuracy.test_bank_card_is_pii_l1 | integration | PASS | 0.000s |
| 913 | TestSensitivityAccuracy.test_org_entity_is_pii_l2 | integration | PASS | 0.000s |
| 914 | TestSensitivityAccuracy.test_person_plus_location_is_pii_l2 | integration | PASS | 0.000s |
| 915 | TestSensitivityAccuracy.test_generic_text_is_pii_l3 | integration | PASS | 0.000s |
| 916 | TestGenerateEndToEnd.test_chinese_text_returns_memcubes | integration | PASS | 0.055s |
| 917 | TestGenerateEndToEnd.test_memcubes_have_valid_mem_id | integration | PASS | 0.053s |
| 918 | TestGenerateEndToEnd.test_memcubes_have_valid_type | integration | PASS | 0.059s |
| 919 | TestGenerateEndToEnd.test_memcubes_have_valid_sensitivity | integration | PASS | 0.057s |
| 920 | TestGenerateEndToEnd.test_memcubes_have_original_text | integration | PASS | 0.059s |
| 921 | TestGenerateEndToEnd.test_memcubes_have_keywords | integration | PASS | 0.063s |
| 922 | TestGenerateEndToEnd.test_memcubes_have_entities | integration | PASS | 0.062s |
| 923 | TestSpecificSentence.test_entities_contain_zhangsan_and_beij | integration | PASS | 0.061s |
| 924 | TestSpecificSentence.test_beijing_entity_found | integration | PASS | 0.060s |
| 925 | TestSpecificSentence.test_emotional_is_positive | integration | PASS | 0.055s |
| 926 | TestSpecificSentence.test_temporal_has_time | integration | PASS | 0.057s |
| 927 | TestSpecificSentence.test_type_is_event | integration | PASS | 0.060s |
| 928 | TestGenerateSingle.test_returns_one_memcube | integration | PASS | 0.052s |
| 929 | TestGenerateSingle.test_returns_none_for_empty | integration | PASS | 0.000s |
| 930 | TestGenerateSingle.test_single_cube_has_all_fields | integration | PASS | 0.054s |
| 931 | TestGenerateSingle.test_single_cube_nlp_metadata_structure | integration | PASS | 0.051s |
| 932 | TestUpdateMemcube.test_adds_new_entities | integration | PASS | 0.073s |
| 933 | TestUpdateMemcube.test_adds_new_keywords | integration | PASS | 0.071s |
| 934 | TestUpdateMemcube.test_updates_temporal | integration | PASS | 0.067s |
| 935 | TestUpdateMemcube.test_returns_same_memcube_object | integration | PASS | 0.066s |
| 936 | TestEdgeCases.test_empty_text_returns_empty_list | integration | PASS | 0.000s |
| 937 | TestEdgeCases.test_none_like_empty_returns_empty | integration | PASS | 0.000s |
| 938 | TestEdgeCases.test_long_text_generates_multiple_chunks | integration | PASS | 1.253s |
| 939 | TestEdgeCases.test_single_char_text | integration | PASS | 0.042s |
| 940 | TestEdgeCases.test_text_with_special_characters | integration | PASS | 0.060s |
| 941 | TestEdgeCases.test_text_with_english_mixed | integration | PASS | 0.055s |
| 942 | TestEdgeCases.test_memcube_to_dict_roundtrip | integration | PASS | 0.056s |
| 943 | TestNlpMetadata.test_metadata_has_parent_doc_id | integration | PASS | 0.057s |
| 944 | TestNlpMetadata.test_metadata_has_chunk_index | integration | PASS | 0.058s |
| 945 | TestNlpMetadata.test_metadata_entities_match_content_entitie | integration | PASS | 0.052s |
| 946 | TestNlpMetadata.test_multiple_cubes_share_doc_id | integration | PASS | 0.795s |
| 947 | TestOrchestratorPipeline.test_health_check_pipeline | integration | PASS | 0.004s |
| 948 | TestOrchestratorPipeline.test_write_then_recall_pipeline | integration | PASS | 1.012s |
| 949 | TestOrchestratorPipeline.test_write_then_read_pipeline | integration | PASS | 1.028s |
| 950 | TestOrchestratorPipeline.test_recall_empty_result | integration | PASS | 0.107s |
| 951 | TestOrchestratorPipeline.test_auth_protected_endpoints | integration | PASS | 0.004s |
| 952 | TestOrchestratorPipeline.test_auth_expired_token_rejected | integration | PASS | 0.003s |
| 953 | TestOrchestratorPipeline.test_full_crud_lifecycle | integration | PASS | 1.141s |
| 954 | TestOrchestratorPipeline.test_nlp_process_pipeline | integration | PASS | 0.069s |
| 955 | TestOrchestratorPipeline.test_nlp_query_pipeline | integration | PASS | 0.072s |
| 956 | TestOrchestratorPipeline.test_auth_register_login_flow | integration | PASS | 0.375s |
| 957 | TestOrchestratorPipeline.test_concurrent_write_recall | integration | PASS | 5.079s |
| 958 | TestRegisterUser.test_register_success | integration | PASS | 0.167s |
| 959 | TestRegisterUser.test_register_duplicate_username_raises | integration | PASS | 0.125s |
| 960 | TestRegisterUser.test_register_duplicate_email_raises | integration | PASS | 0.122s |
| 961 | TestRegisterUser.test_register_password_is_hashed | integration | PASS | 0.123s |
| 962 | TestAuthenticateUser.test_authenticate_returns_auth_user | integration | PASS | 0.121s |
| 963 | TestAuthenticateUser.test_authenticate_wrong_password_raises | integration | PASS | 0.121s |
| 964 | TestAuthenticateUser.test_authenticate_unknown_user_raises | integration | PASS | 0.001s |
| 965 | TestAuthenticateUser.test_authenticate_disabled_user_raises | integration | PASS | 0.001s |
| 966 | TestCreateTokens.test_create_tokens_has_correct_keys | integration | PASS | 0.001s |
| 967 | TestCreateTokens.test_create_tokens_access_token_is_jwt | integration | PASS | 0.001s |
| 968 | TestCreateTokens.test_create_tokens_refresh_starts_with_pref | integration | PASS | 0.001s |
| 969 | TestCreateTokens.test_create_tokens_includes_user_info | integration | PASS | 0.001s |
| 970 | TestValidateAccessToken.test_validate_valid_token | integration | PASS | 0.001s |
| 971 | TestValidateAccessToken.test_validate_invalid_token_raises | integration | PASS | 0.001s |
| 972 | TestValidateAccessToken.test_validate_wrong_type_token_raise | integration | PASS | 0.001s |
| 973 | TestRefreshAccessToken.test_refresh_returns_new_token_pair | integration | PASS | 0.001s |
| 974 | TestRefreshAccessToken.test_refresh_with_invalid_format_rais | integration | PASS | 0.001s |
| 975 | TestRefreshAccessToken.test_refresh_with_unknown_token_raise | integration | PASS | 0.000s |
| 976 | TestCreateApiKey.test_create_api_key_returns_key_info | integration | PASS | 0.000s |
| 977 | TestCreateApiKey.test_create_api_key_for_unknown_user_raises | integration | PASS | 0.001s |
| 978 | TestUserManagement.test_list_users_returns_paginated | integration | PASS | 0.628s |
| 979 | TestUserManagement.test_list_users_skip | integration | PASS | 0.499s |
| 980 | TestUserManagement.test_update_user_roles | integration | PASS | 0.000s |
| 981 | TestUserManagement.test_update_user_status_deactivate | integration | PASS | 0.001s |
| 982 | TestUserManagement.test_update_user_status_reactivate | integration | PASS | 0.000s |
| 983 | TestConversationViaHTTP.test_write_conversation_memory | integration | PASS | 1.053s |
| 984 | TestConversationViaHTTP.test_recall_conversation_context | integration | PASS | 1.040s |
| 985 | TestConversationViaHTTP.test_conversation_multi_turn | integration | PASS | 5.821s |
| 986 | TestConversationViaHTTP.test_write_english_conversation | integration | PASS | 1.082s |
| 987 | TestConversationViaHTTP.test_write_single_turn_still_works | integration | PASS | 0.967s |
| 988 | TestConversationViaHTTP.test_conversation_stream_processing | integration | PASS | 0.032s |
| 989 | TestIsFastPathCandidate.test_short_factual_query_is_candidat | integration | PASS | 0.001s |
| 990 | TestIsFastPathCandidate.test_long_query_rejected | integration | PASS | 0.001s |
| 991 | TestIsFastPathCandidate.test_cached_query_is_candidate | integration | PASS | 0.001s |
| 992 | TestIsFastPathCandidate.test_factual_chinese_pattern | integration | PASS | 0.001s |
| 993 | TestIsFastPathCandidate.test_exactly_at_max_length_is_candid | integration | PASS | 0.001s |
| 994 | TestIsFastPathCandidate.test_hot_question_is_candidate | integration | PASS | 0.001s |
| 995 | TestIsFastPathCandidate.test_non_hot_short_question_still_fa | integration | PASS | 0.001s |
| 996 | TestFastRecall.test_fast_recall_returns_cached_results | integration | PASS | 0.001s |
| 997 | TestFastRecall.test_fast_recall_keyword_results_only | integration | PASS | 0.002s |
| 998 | TestFastRecall.test_fast_recall_no_results_raises_fast_path_ | integration | PASS | 0.001s |
| 999 | TestFastRecall.test_fast_recall_caches_results | integration | PASS | 0.002s |
| 1000 | TestInternalHelpers.test_is_factual_query_explicit_patterns | integration | PASS | 0.000s |
| 1001 | TestInternalHelpers.test_is_factual_query_short_text_no_word | integration | PASS | 0.001s |
| 1002 | TestInternalHelpers.test_merge_and_deduplicate | integration | PASS | 0.000s |
| 1003 | TestInternalHelpers.test_merge_preserves_keyword_priority | integration | PASS | 0.001s |
| 1004 | TestInternalHelpers.test_hash_query_deterministic | integration | PASS | 0.000s |
| 1005 | TestInternalHelpers.test_serialize_deserialize_roundtrip | integration | PASS | 0.000s |
| 1006 | TestInternalHelpers.test_extract_keywords_returns_list | integration | PASS | 0.001s |
| 1007 | TestRecallServiceViaHTTP.test_recall_basic_query | integration | PASS | 0.084s |
| 1008 | TestRecallServiceViaHTTP.test_recall_with_limit | integration | PASS | 0.076s |
| 1009 | TestRecallServiceViaHTTP.test_recall_with_namespace_filter | integration | PASS | 0.084s |
| 1010 | TestRecallServiceViaHTTP.test_recall_after_write | integration | PASS | 1.007s |
| 1011 | TestRecallServiceViaHTTP.test_recall_relevance_ranking | integration | PASS | 5.027s |
| 1012 | TestRecallServiceViaHTTP.test_recall_empty_database | integration | PASS | 0.105s |
| 1013 | TestRecallServiceViaHTTP.test_recall_via_read_endpoint | integration | PASS | 0.113s |
| 1014 | TestRecallV2.test_recall_returns_list | integration | PASS | 0.005s |
| 1015 | TestRecallV2.test_recall_with_nlp_preprocessing | integration | PASS | 0.003s |
| 1016 | TestRecallV2.test_recall_parallel_layers | integration | PASS | 0.005s |
| 1017 | TestRecallV2.test_recall_layer_timeout_config | integration | PASS | 0.001s |
| 1018 | TestRecallV2.test_merge_results_dedup | integration | PASS | 0.001s |
| 1019 | TestRecallV2.test_health_check | integration | PASS | 0.003s |
| 1020 | TestRouteRequest.test_not_candidate_routes_to_standard | integration | PASS | 0.001s |
| 1021 | TestRouteRequest.test_fast_path_success | integration | PASS | 0.002s |
| 1022 | TestRouteRequest.test_fast_path_quality_insufficient_fallbac | integration | PASS | 0.001s |
| 1023 | TestRouteRequest.test_fast_path_exception_fallback | integration | PASS | 0.002s |
| 1024 | TestRouteRequest.test_low_confidence_fallback | integration | PASS | 0.001s |
| 1025 | TestShouldUseFastPath.test_should_use_fast_path_true | integration | PASS | 0.002s |
| 1026 | TestShouldUseFastPath.test_should_use_fast_path_false | integration | PASS | 0.001s |
| 1027 | TestShouldUseFastPath.test_should_use_fast_path_invalid_name | integration | PASS | 0.001s |
| 1028 | TestRouterStats.test_stats_track_standard_path | integration | PASS | 0.001s |
| 1029 | TestRouterStats.test_stats_track_fast_path | integration | PASS | 0.001s |
| 1030 | TestRequestClassifier.test_classify_simple_query | integration | PASS | 0.001s |
| 1031 | TestRequestClassifier.test_classify_complex_query | integration | PASS | 0.002s |
| 1032 | TestRequestClassifier.test_estimate_complexity_short_query | integration | PASS | 0.001s |
| 1033 | TestRequestClassifier.test_estimate_complexity_long_query | integration | PASS | 0.000s |
| 1034 | TestWriteAdaptersViaHTTP.test_write_fact_memory | integration | PASS | 0.954s |
| 1035 | TestWriteAdaptersViaHTTP.test_write_event_memory | integration | PASS | 0.930s |
| 1036 | TestWriteAdaptersViaHTTP.test_write_knowledge_memory | integration | PASS | 0.940s |
| 1037 | TestWriteAdaptersViaHTTP.test_write_with_metadata | integration | PASS | 0.922s |
| 1038 | TestWriteAdaptersViaHTTP.test_write_response_structure | integration | PASS | 0.926s |
| 1039 | TestWriteAdaptersViaHTTP.test_write_duplicate_handling | integration | PASS | 2.098s |
| 1040 | TestWriteAdaptersViaHTTP.test_memcube_structured_write | integration | SKIP | 0.006s |
| 1041 | TestWriteAdaptersViaHTTP.test_write_with_explicit_memory_typ | integration | PASS | 0.900s |
| 1042 | TestCreateMemory.test_mid_tier_writes_to_log_and_vector | integration | PASS | 0.001s |
| 1043 | TestCreateMemory.test_long_tier_fact_writes_to_all_stores | integration | PASS | 0.001s |
| 1044 | TestCreateMemory.test_long_tier_non_fact_skips_fact_store | integration | PASS | 0.001s |
| 1045 | TestCreateMemory.test_create_memory_returns_memory_object | integration | PASS | 0.001s |
| 1046 | TestCreateMemoryFallback.test_log_store_failure_does_not_cra | integration | PASS | 0.004s |
| 1047 | TestCreateMemoryFallback.test_vector_store_failure_does_not_ | integration | PASS | 0.003s |
| 1048 | TestCreateMemoryFallback.test_fact_store_failure_does_not_cr | integration | PASS | 0.004s |
| 1049 | TestDispatchCrud.test_dispatch_create | integration | PASS | 0.001s |
| 1050 | TestDispatchCrud.test_dispatch_read | integration | PASS | 0.001s |
| 1051 | TestDispatchCrud.test_dispatch_unknown_operation | integration | PASS | 0.001s |
| 1052 | TestBulkIngest.test_bulk_ingest_structured_items | integration | PASS | 0.001s |
| 1053 | TestBulkIngest.test_bulk_ingest_mixed_success_and_failure | integration | PASS | 0.003s |
| 1054 | TestBulkIngest.test_bulk_ingest_empty_list | integration | PASS | 0.001s |
| 1055 | TestPromotionWorker.test_no_eligible_events | integration | PASS | 0.001s |
| 1056 | TestPromotionWorker.test_eligible_event_promoted_to_vector | integration | PASS | 0.001s |
| 1057 | TestPromotionWorker.test_high_importance_extracts_facts | integration | PASS | 0.001s |
| 1058 | TestPromotionWorker.test_high_importance_creates_graph_nodes | integration | PASS | 0.001s |
| 1059 | TestPromotionWorker.test_no_stores_graceful | integration | PASS | 0.001s |
| 1060 | TestPromotionWorker.test_mixed_importance_only_eligible_prom | integration | PASS | 0.001s |
| 1061 | TestLogSummaryWorker.test_no_events_no_crash | integration | PASS | 0.001s |
| 1062 | TestLogSummaryWorker.test_below_threshold_no_summary | integration | PASS | 0.001s |
| 1063 | TestLogSummaryWorker.test_generates_summary | integration | PASS | 0.001s |
| 1064 | TestLogSummaryWorker.test_nlp_short_content_returns_as_is | integration | PASS | 0.001s |
| 1065 | TestExpiredDataCleanupWorker.test_no_expired_events | integration | PASS | 0.003s |
| 1066 | TestExpiredDataCleanupWorker.test_expired_events_removed | integration | PASS | 0.001s |
| 1067 | TestExpiredDataCleanupWorker.test_respects_batch_size | integration | PASS | 0.001s |
| 1068 | TestWorkerManager.test_register_and_status | integration | PASS | 0.001s |
| 1069 | TestWorkerManager.test_start_all_stop_all | integration | PASS | 0.064s |
| 1070 | TestWorkerManager.test_empty_workers_noop | integration | PASS | 0.001s |
| 1071 | TestWorkerManager.test_double_start_idempotent | integration | PASS | 0.117s |
| 1072 | TestNoToken.test_protected_endpoint_rejects_no_token[GET-/ap | security | PASS | 0.003s |
| 1073 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.004s |
| 1074 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.004s |
| 1075 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.003s |
| 1076 | TestNoToken.test_protected_endpoint_rejects_no_token[GET-/ap | security | PASS | 0.003s |
| 1077 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.003s |
| 1078 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.003s |
| 1079 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.004s |
| 1080 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.003s |
| 1081 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.003s |
| 1082 | TestNoToken.test_protected_endpoint_rejects_no_token[GET-/ap | security | PASS | 0.003s |
| 1083 | TestNoToken.test_protected_endpoint_rejects_no_token[POST-/a | security | PASS | 0.003s |
| 1084 | TestExpiredJWT.test_expired_jwt_rejected[POST-/api/v1/memory | security | PASS | 0.004s |
| 1085 | TestExpiredJWT.test_expired_jwt_rejected[POST-/api/v1/memory | security | PASS | 0.003s |
| 1086 | TestExpiredJWT.test_expired_jwt_rejected[POST-/api/v1/nlp/pr | security | PASS | 0.004s |
| 1087 | TestExpiredJWT.test_expired_jwt_rejected[GET-/api/v1/auth/me | security | PASS | 0.005s |
| 1088 | TestMalformedJWT.test_malformed_jwt_rejected[not-a-jwt] | security | PASS | 0.004s |
| 1089 | TestMalformedJWT.test_malformed_jwt_rejected[eyJhbGciOiJIUzI | security | PASS | 0.004s |
| 1090 | TestMalformedJWT.test_malformed_jwt_rejected[abc.def.ghi] | security | PASS | 0.005s |
| 1091 | TestMalformedJWT.test_malformed_jwt_rejected[] | security | PASS | 0.002s |
| 1092 | TestWrongSecret.test_wrong_secret_rejected | security | PASS | 0.004s |
| 1093 | TestWrongSecret.test_wrong_secret_on_write | security | PASS | 0.003s |
| 1094 | TestManipulatedPayload.test_manipulated_role_rejected | security | PASS | 0.004s |
| 1095 | TestManipulatedPayload.test_manipulated_admin_blocked | security | PASS | 0.004s |
| 1096 | TestEmptyAuth.test_empty_auth_header[] | security | PASS | 0.003s |
| 1097 | TestEmptyAuth.test_empty_auth_header[   ] | security | PASS | 0.002s |
| 1098 | TestBearerWithoutToken.test_bearer_without_token[Bearer] | security | PASS | 0.003s |
| 1099 | TestBearerWithoutToken.test_bearer_without_token[Bearer ] | security | PASS | 0.003s |
| 1100 | TestBearerWithoutToken.test_bearer_without_token[Bearer   ] | security | PASS | 0.004s |
| 1101 | TestRefreshTokenAsAccess.test_refresh_type_on_memory_write | security | SKIP | 0.956s |
| 1102 | TestFutureIat.test_future_iat_accepted_or_rejected | security | PASS | 0.004s |
| 1103 | TestMissingClaims.test_missing_claims_on_me | security | PASS | 0.004s |
| 1104 | TestMissingClaims.test_missing_claims_on_write | security | PASS | 0.901s |
| 1105 | TestSQLInjection.test_sql_injection_in_query['; DROP TABLE m | security | PASS | 0.095s |
| 1106 | TestSQLInjection.test_sql_injection_in_query[' OR '1'='1] | security | PASS | 0.087s |
| 1107 | TestSQLInjection.test_sql_injection_in_query[1; DELETE FROM  | security | PASS | 0.088s |
| 1108 | TestSQLInjection.test_sql_injection_in_query[' UNION SELECT  | security | PASS | 0.090s |
| 1109 | TestSQLInjection.test_sql_injection_in_query["; INSERT INTO  | security | PASS | 0.101s |
| 1110 | TestSQLInjection.test_sql_injection_in_namespace | security | PASS | 0.938s |
| 1111 | TestSQLInjection.test_sql_injection_in_nlp_query | security | PASS | 0.091s |
| 1112 | TestXSSPayloads.test_xss_in_content[<script>alert('XSS')</sc | security | FAIL | 0.923s |
| 1113 | TestXSSPayloads.test_xss_in_content[<img src=x onerror=alert | security | PASS | 0.945s |
| 1114 | TestXSSPayloads.test_xss_in_content[<svg/onload=alert(docume | security | PASS | 0.933s |
| 1115 | TestXSSPayloads.test_xss_in_content[javascript:alert('xss')] | security | PASS | 0.918s |
| 1116 | TestXSSPayloads.test_xss_in_content[<iframe src='http://evil | security | PASS | 0.934s |
| 1117 | TestXSSPayloads.test_xss_in_recall_query | security | PASS | 0.092s |
| 1118 | TestLongInput.test_long_content_10kb | security | PASS | 2.130s |
| 1119 | TestLongInput.test_long_query_10kb | security | PASS | 2.786s |
| 1120 | TestLongInput.test_long_nlp_text | security | PASS | 1.115s |
| 1121 | TestUnicodeEmoji.test_unicode_in_content[Hello \u4e16\u754c  | security | PASS | 0.926s |
| 1122 | TestUnicodeEmoji.test_unicode_in_content[\u65e5\u672c\u8a9e\ | security | PASS | 0.920s |
| 1123 | TestUnicodeEmoji.test_unicode_in_content[\u0645\u0631\u062d\ | security | PASS | 0.947s |
| 1124 | TestUnicodeEmoji.test_unicode_in_content[\U0001f389\U0001f38 | security | PASS | 0.942s |
| 1125 | TestUnicodeEmoji.test_unicode_in_content[\xd1o\xf1o caf\xe9  | security | PASS | 0.989s |
| 1126 | TestUnicodeEmoji.test_unicode_in_recall_query | security | PASS | 0.086s |
| 1127 | TestUnicodeEmoji.test_unicode_in_nlp_process | security | PASS | 0.059s |
| 1128 | TestNullBytes.test_null_byte_in_content | security | PASS | 0.963s |
| 1129 | TestNullBytes.test_null_byte_in_query | security | PASS | 0.085s |
| 1130 | TestNullBytes.test_null_byte_in_namespace | security | PASS | 0.961s |
| 1131 | TestJSONInjection.test_json_injection_in_content | security | PASS | 0.950s |
| 1132 | TestJSONInjection.test_extra_fields_ignored | security | PASS | 0.975s |
| 1133 | TestOversizedPayload.test_oversized_payload_1mb | security | PASS | 106.429s |
| 1134 | TestMissingFields.test_write_missing_content | security | PASS | 0.004s |
| 1135 | TestMissingFields.test_recall_missing_query | security | PASS | 0.003s |
| 1136 | TestMissingFields.test_nlp_process_missing_text | security | PASS | 0.004s |
| 1137 | TestMissingFields.test_register_missing_username | security | PASS | 0.004s |
| 1138 | TestMissingFields.test_register_missing_password | security | PASS | 0.004s |
| 1139 | TestWrongDataTypes.test_write_content_as_number | security | PASS | 0.005s |
| 1140 | TestWrongDataTypes.test_recall_limit_as_string | security | PASS | 0.004s |
| 1141 | TestWrongDataTypes.test_nlp_chunk_size_as_bool | security | FAIL | 0.004s |
| 1142 | TestEmptyRequiredFields.test_write_empty_content | security | PASS | 0.004s |
| 1143 | TestEmptyRequiredFields.test_recall_empty_query | security | PASS | 0.004s |
| 1144 | TestEmptyRequiredFields.test_nlp_process_empty_text | security | PASS | 0.004s |
| 1145 | TestEmptyRequiredFields.test_register_empty_username | security | PASS | 0.004s |
| 1146 | TestEmptyRequiredFields.test_register_empty_password | security | PASS | 0.004s |
| 1147 | TestNamespaceReadWriteIsolation.test_user_a_writes_to_tenant | security | PASS | 1.127s |
| 1148 | TestNamespaceReadWriteIsolation.test_user_b_writes_to_tenant | security | PASS | 1.115s |
| 1149 | TestNamespaceReadWriteIsolation.test_user_a_recalls_only_ten | security | PASS | 2.411s |
| 1150 | TestNamespaceReadWriteIsolation.test_user_b_recalls_only_ten | security | PASS | 2.442s |
| 1151 | TestCrossNamespaceAccess.test_cross_namespace_access_by_id_d | security | PASS | 1.360s |
| 1152 | TestAdminCrossNamespace.test_admin_may_see_across_namespaces | security | PASS | 1.341s |
| 1153 | TestEmptyNamespace.test_empty_namespace_write | security | PASS | 0.949s |
| 1154 | TestEmptyNamespace.test_empty_namespace_recall | security | PASS | 0.104s |
| 1155 | TestSpecialCharacterNamespace.test_special_chars_namespace_n | security | PASS | 0.953s |
| 1156 | TestSpecialCharacterNamespace.test_special_chars_namespace_n | security | PASS | 0.899s |
| 1157 | TestSpecialCharacterNamespace.test_special_chars_namespace_n | security | PASS | 0.919s |
| 1158 | TestSpecialCharacterNamespace.test_special_chars_namespace_n | security | PASS | 0.929s |
| 1159 | TestSpecialCharacterNamespace.test_special_chars_namespace_n | security | PASS | 0.915s |
| 1160 | TestLongNamespace.test_very_long_namespace | security | PASS | 0.917s |
| 1161 | TestAdminEndpointsGuarded.test_regular_user_cannot_list_user | security | PASS | 0.005s |
| 1162 | TestAdminEndpointsGuarded.test_regular_user_cannot_patch_rol | security | PASS | 0.004s |
| 1163 | TestAdminEndpointsGuarded.test_regular_user_cannot_patch_sta | security | PASS | 0.006s |
| 1164 | TestAdminEndpointsGuarded.test_regular_user_cannot_create_ap | security | PASS | 0.004s |
| 1165 | TestDashboardEndpointsGuarded.test_regular_user_cannot_acces | security | PASS | 0.005s |
| 1166 | TestDashboardEndpointsGuarded.test_regular_user_cannot_acces | security | PASS | 0.004s |
| 1167 | TestDashboardEndpointsGuarded.test_regular_user_cannot_acces | security | PASS | 0.004s |
| 1168 | TestDashboardEndpointsGuarded.test_regular_user_cannot_acces | security | PASS | 0.004s |
| 1169 | TestAdminAccess.test_admin_can_list_users | security | PASS | 0.005s |
| 1170 | TestAdminAccess.test_admin_can_access_dashboard_overview | security | FAIL | 0.059s |
| 1171 | TestReadOnlyPermissions.test_read_only_cannot_write_memory | security | SKIP | 0.902s |
| 1172 | TestReadOnlyPermissions.test_read_only_can_read_memory | security | PASS | 0.075s |
| 1173 | TestAdminOperationsViaRegistration.test_admin_can_patch_role | security | PASS | 0.234s |
| 1174 | TestAdminOperationsViaRegistration.test_non_admin_cannot_pat | security | PASS | 0.187s |
| 1175 | TestAdminOperationsViaRegistration.test_admin_can_create_api | security | PASS | 0.232s |
| 1176 | TestAdminOperationsViaRegistration.test_non_admin_cannot_cre | security | PASS | 0.234s |
| 1177 | TestConcurrencyBaselines.test_concurrent_writes_same_ns | performance | PASS | 9.023s |
| 1178 | TestConcurrencyBaselines.test_read_write_interleave | performance | PASS | 4.895s |
| 1179 | TestConcurrencyBaselines.test_concurrent_nlp_process | performance | PASS | 0.261s |
| 1180 | TestConcurrencyBaselines.test_concurrent_token_refresh | performance | PASS | 0.331s |
| 1181 | TestConcurrencyBaselines.test_concurrent_registrations | performance | PASS | 1.733s |
| 1182 | TestConcurrencyBaselines.test_concurrent_admin_ops | performance | PASS | 0.014s |
| 1183 | TestConcurrencyBaselines.test_mixed_crud_concurrent | performance | PASS | 3.203s |
| 1184 | TestConcurrencyBaselines.test_concurrent_sse_streams | performance | PASS | 0.030s |
| 1185 | TestLatencyBaselines.test_health_latency | performance | PASS | 0.096s |
| 1186 | TestLatencyBaselines.test_register_latency | performance | PASS | 9.106s |
| 1187 | TestLatencyBaselines.test_login_latency | performance | PASS | 7.909s |
| 1188 | TestLatencyBaselines.test_refresh_latency | performance | PASS | 1.838s |
| 1189 | TestLatencyBaselines.test_write_latency | performance | PASS | 55.143s |
| 1190 | TestLatencyBaselines.test_recall_latency | performance | PASS | 6.002s |
| 1191 | TestLatencyBaselines.test_read_latency | performance | PASS | 5.391s |
| 1192 | TestLatencyBaselines.test_nlp_process_latency | performance | PASS | 1.093s |
| 1193 | TestLatencyBaselines.test_nlp_query_latency | performance | PASS | 1.383s |
| 1194 | TestLatencyBaselines.test_dashboard_latency | performance | FAIL | 0.072s |
| 1195 | TestLatencyBaselines.test_me_latency | performance | SKIP | 0.121s |
| 1196 | TestLatencyBaselines.test_admin_users_latency | performance | PASS | 0.156s |
| 1197 | TestThroughputBaselines.test_health_throughput | performance | PASS | 0.170s |
| 1198 | TestThroughputBaselines.test_recall_throughput | performance | PASS | 4.162s |
| 1199 | TestThroughputBaselines.test_read_throughput | performance | PASS | 4.079s |
| 1200 | TestThroughputBaselines.test_register_throughput | performance | PASS | 4.168s |
| 1201 | TestThroughputBaselines.test_login_throughput | performance | PASS | 3.674s |
| 1202 | TestThroughputBaselines.test_dashboard_throughput | performance | FAIL | 1.225s |
| 1203 | TestThroughputBaselines.test_me_throughput | performance | SKIP | 0.052s |
| 1204 | TestThroughputBaselines.test_nlp_process_throughput | performance | PASS | 1.003s |
