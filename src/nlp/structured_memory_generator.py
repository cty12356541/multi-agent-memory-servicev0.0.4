"""
Structured Memory Generator - Complete text to MemCube pipeline.

Integrates:
- HanLP NLP engine
- Semantic chunker
- MemCube model

This module does NOT call any LLM APIs - completely LLM-free.
"""

import logging
import uuid
from typing import Optional

from .hanlp_engine import get_hanlp_engine, HanLPEngine
from .semantic_chunker import SemanticChunker
from .memcube import MemCubeSchema, MemCubeType, create_memcube

logger = logging.getLogger(__name__)


class StructuredMemoryGenerator:

    POSITIVE_WORDS = [
        "喜欢", "满意", "优秀", "成功", "完成", "正常", "良好", "高效", "推荐", "赞",
        "好", "很好", "不错", "棒", "厉害", "完美", "出色", "顺利", "开心", "高兴",
        "感谢", "谢谢", "帮助", "解决", "提升", "改进", "优化", "增加", "提高", "加强",
        "支持", "同意", "认可", "接受", "希望", "期待", "愉快", "舒适", "方便", "简单",
        "快速", "稳定", "安全", "可靠", "清晰", "明确", "合理", "充分", "丰富",
    ]

    NEGATIVE_WORDS = [
        "失败", "错误", "问题", "故障", "崩溃", "异常", "超时", "拒绝", "讨厌", "烦",
        "慢", "卡", "死", "挂", "掉", "无法", "不能", "不满", "差", "糟糕",
        "烂", "难用", "复杂", "困难", "麻烦", "担心", "害怕", "焦虑", "失望", "愤怒",
        "抱怨", "批评", "反对", "取消", "删除", "丢失", "损坏", "泄露", "攻击", "风险",
        "威胁", "漏洞", "缺陷", "不足", "缺失",
    ]

    FRUSTRATED_WORDS = [
        "太烦了", "受不了", "无语", "崩溃", "气死", "烦死了", "太差了", "浪费时间",
        "怎么又", "又挂了", "怎么回事", "什么破", "太难了", "搞不定",
    ]

    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        hanlp_model: str = "bi-lstm-crf",
    ):
        self.hanlp = get_hanlp_engine(hanlp_model)
        self.chunker = SemanticChunker(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

    def analyze_sentiment(self, text: str) -> str:
        for fw in self.FRUSTRATED_WORDS:
            if fw in text:
                return "frustrated"

        pos_count = sum(1 for w in self.POSITIVE_WORDS if w in text)
        neg_count = sum(1 for w in self.NEGATIVE_WORDS if w in text)

        score = (pos_count - neg_count) / max(pos_count + neg_count, 1)

        if score > 0.3:
            return "positive"
        elif score < -0.3:
            return "negative"
        else:
            return "neutral"

    def generate(
        self,
        text: str,
        mem_type: str = "knowledge",
        extract_relations: bool = True,
    ) -> list[MemCubeSchema]:
        if not text:
            return []

        chunks = self.chunker.chunk(text)

        doc_id = f"doc_{uuid.uuid4().hex[:12]}"

        memcubes = []
        for idx, chunk in enumerate(chunks):
            chunk_text = chunk["text"]

            entities = self.hanlp.extract_entities(chunk_text)
            relations = self.hanlp.extract_relations(chunk_text) if extract_relations else []
            keywords = self.hanlp.extract_keywords(chunk_text)

            temporal = self._extract_temporal(chunk_text)
            sentiment = self.analyze_sentiment(chunk_text)

            memcube = create_memcube(
                text=chunk_text,
                mem_type="auto",
                entities=entities,
                relations=relations,
                keywords=[k for k, _ in keywords],
                temporal=temporal,
                emotional=sentiment,
                sensitivity="auto",
            )

            memcube.nlp_metadata = {
                "entities": [e[0] for e in entities],
                "entity_types": {e[0]: e[1] for e in entities},
                "keywords": [k[0] for k in keywords],
                "intent": None,
                "parent_doc_id": doc_id,
                "chunk_index": idx,
                "total_chunks": len(chunks),
            }

            memcubes.append(memcube)

        try:
            from memory_service.services.hierarchical_summarizer import HierarchicalSummarizer
            summarizer = HierarchicalSummarizer()
            summary = summarizer.generate_hierarchical_summary(
                text, [c["text"] for c in chunks]
            )
            memcubes[0].nlp_metadata["doc_summary"] = summary.doc_summary
            for i, mc in enumerate(memcubes):
                if i < len(summary.chunk_summaries):
                    mc.nlp_metadata["chunk_summary"] = summary.chunk_summaries[i]
        except Exception:
            logger.warning("Failed to generate hierarchical summary", exc_info=True)

        logger.info(f"Generated {len(memcubes)} MemCubes from {len(text)} chars")
        return memcubes

    def generate_single(
        self,
        text: str,
        mem_type: str = "knowledge",
    ) -> Optional[MemCubeSchema]:
        if not text:
            return None

        entities = self.hanlp.extract_entities(text)
        relations = self.hanlp.extract_relations(text)
        keywords = self.hanlp.extract_keywords(text)
        temporal = self._extract_temporal(text)
        sentiment = self.analyze_sentiment(text)

        memcube = create_memcube(
            text=text,
            mem_type="auto",
            entities=entities,
            relations=relations,
            keywords=[k for k, _ in keywords],
            temporal=temporal,
            emotional=sentiment,
            sensitivity="auto",
        )

        memcube.nlp_metadata = {
            "entities": [e[0] for e in entities],
            "entity_types": {e[0]: e[1] for e in entities},
            "keywords": [k[0] for k in keywords],
            "intent": None,
        }

        return memcube

    def update_memcube(self, memcube: MemCubeSchema, new_text: str) -> MemCubeSchema:
        entities = self.hanlp.extract_entities(new_text)
        keywords = self.hanlp.extract_keywords(new_text)

        for entity, etype, conf in entities:
            if entity not in memcube.content.entities:
                memcube.content.entities.append(entity)
            if entity not in memcube.content.entity_types:
                memcube.content.entity_types[entity] = etype

        for kw, score in keywords:
            if kw not in memcube.content.keywords:
                memcube.content.keywords.append(kw)

        temporal = self._extract_temporal(new_text)
        if temporal:
            memcube.content.temporal = temporal

        return memcube

    def _extract_temporal(self, text: str) -> Optional[str]:
        import re

        patterns = [
            r"(\d{4})[年/-](\d{1,2})[月/-]?(\d{1,2})?",
            r"(\d{4})[年/-]Q([1-4])",
            r"(\d{4})年",
            r"(上|这|下)(周|月|年)",
            r"(昨天|今天|明天|前天|后天)",
            r"(\d{1,2})[时分]钟",
        ]

        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(0)

        return None
