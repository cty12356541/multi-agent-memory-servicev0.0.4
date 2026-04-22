import logging
import re
import warnings
from dataclasses import dataclass, field
from typing import Dict, List


logger = logging.getLogger(__name__)

warnings.warn(
    "ConversationAnalyzer is unused — no route, service, or worker calls it. "
    "Remove or integrate it in a future sprint.",
    DeprecationWarning,
    stacklevel=2,
)


@dataclass
class ConversationTurn:
    role: str
    content: str
    turn_index: int
    metadata: Dict = field(default_factory=dict)


@dataclass
class ConversationContext:
    turns: List[ConversationTurn]
    topic_drift: List[str]
    intent_evolution: str
    summary: str


class ConversationAnalyzer:
    _SPEAKER_RE = re.compile(
        r"(?P<user>用户|User|Human|Q)\s*[:：]|(?P<assistant>助手|Assistant|AI|A)\s*[:：]",
        re.IGNORECASE,
    )

    def detect_conversation(self, text: str) -> bool:
        return len(self._SPEAKER_RE.findall(text)) >= 2

    def parse_conversation(self, text: str) -> List[ConversationTurn]:
        matches = list(self._SPEAKER_RE.finditer(text))
        if not matches:
            return [
                ConversationTurn(
                    role="user",
                    content=text.strip(),
                    turn_index=0,
                    metadata={},
                )
            ]

        turns: List[ConversationTurn] = []
        for i, match in enumerate(matches):
            role = "user" if match.group("user") else "assistant"
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            content = text[start:end].strip()
            turns.append(
                ConversationTurn(
                    role=role,
                    content=content,
                    turn_index=i,
                    metadata={},
                )
            )
        return turns

    def analyze_context(self, turns: List[ConversationTurn]) -> ConversationContext:
        return ConversationContext(
            turns=turns,
            topic_drift=self._detect_topic_drift(turns),
            intent_evolution=self._build_intent_evolution(turns),
            summary=self._build_summary(turns),
        )

    def is_conversation_format(self, text: str) -> bool:
        return self.detect_conversation(text)

    @staticmethod
    def _extract_keywords(text: str) -> set:
        """Extract keywords via HanLP/jieba segmentation for Chinese, regex for English."""
        if not text:
            return set()

        words: list[str] = []
        has_chinese = bool(re.search(r"[\u4e00-\u9fff]", text))

        if has_chinese:
            try:
                from nlp.hanlp_engine import get_hanlp_engine

                engine = get_hanlp_engine()
                tokens = engine.tokenize(text)
                words = [w for w, _ in tokens]
            except Exception:
                try:
                    import jieba

                    words = list(jieba.cut(text))
                except Exception:
                    words = re.findall(r"[\u4e00-\u9fff]+", text)

        # Always extract English words too (handles mixed-language text)
        english_words = re.findall(r"[a-zA-Z]{2,}", text)
        words.extend(english_words)

        # Common Chinese stop words
        stop_words = {
            "的",
            "了",
            "在",
            "是",
            "我",
            "有",
            "和",
            "就",
            "不",
            "人",
            "都",
            "一",
            "上",
            "也",
            "很",
            "到",
            "说",
            "要",
            "去",
            "你",
            "会",
            "着",
            "没有",
            "看",
            "好",
            "自己",
            "这",
            "那",
            "吗",
            "吧",
            "呢",
            "啊",
            "哦",
            "但",
            "还",
            "而",
            "与",
            "或",
            "个",
            "些",
            "什么",
            "么",
            "可以",
            "能",
            "应该",
            "需要",
            "已经",
            "因为",
            "所以",
            "如果",
            "虽然",
            "但是",
            "不过",
            "然后",
            "那么",
        }

        return {
            w.lower()
            for w in words
            if len(w) >= 2
            and w not in stop_words
            and any("\u4e00" <= c <= "\u9fff" or c.isalpha() for c in w)
        }

    def _detect_topic_drift(self, turns: List[ConversationTurn]) -> List[str]:
        drifts: List[str] = []
        for i in range(1, len(turns)):
            prev_kw = self._extract_keywords(turns[i - 1].content)
            curr_kw = self._extract_keywords(turns[i].content)
            if not prev_kw or not curr_kw:
                continue
            union = prev_kw | curr_kw
            if not union:
                continue
            similarity = len(prev_kw & curr_kw) / len(union)
            if similarity < 0.3:
                drifts.append(f"turn_{turns[i - 1].turn_index}->turn_{turns[i].turn_index}")
        return drifts

    def _build_intent_evolution(self, turns: List[ConversationTurn]) -> str:
        if not turns:
            return ""

        intents: List[str] = []
        for turn in turns:
            c = turn.content.lower()
            if any(w in c for w in ("你好", "hello", "hi", "嗨")):
                intents.append("greeting")
            elif any(w in c for w in ("谢谢", "感谢", "thank", "thanks")):
                intents.append("gratitude")
            elif (
                "?" in c
                or "？" in c
                or any(
                    w in c
                    for w in (
                        "怎么",
                        "如何",
                        "什么",
                        "为什么",
                        "how",
                        "what",
                        "why",
                        "where",
                        "when",
                    )
                )
            ):
                intents.append("inquiry")
            elif any(w in c for w in ("请", "帮我", "please", "help", "can you")):
                intents.append("request")
            elif any(w in c for w in ("不对", "错误", "错了", "wrong", "incorrect", "不是这样")):
                intents.append("correction")
            elif turn.role == "user":
                intents.append("statement")
            else:
                intents.append("response")

        unique: List[str] = []
        seen: set = set()
        for intent in intents:
            if intent not in seen:
                seen.add(intent)
                unique.append(intent)
        return " -> ".join(unique)

    def _build_summary(self, turns: List[ConversationTurn]) -> str:
        sentence_end = re.compile(r"[。！？\.!?]")
        parts: List[str] = []
        for turn in turns:
            content = turn.content.strip()
            if not content:
                continue
            m = sentence_end.search(content)
            if m:
                parts.append(content[: m.end()].strip())
            else:
                parts.append(content[:100].strip() if len(content) > 100 else content)
        return " ".join(parts)
