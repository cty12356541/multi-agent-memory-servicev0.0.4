"""Policies package initialization."""

# Expose policy classes at package level using absolute imports for clarity.
from memory_service.policies.promotion_policy import PromotionPolicy
from memory_service.policies.retention_policy import RetentionPolicy
from memory_service.policies.importance_policy import ImportancePolicy
from memory_service.policies.policy_engine import PolicyEngine, PromotionDecision, RetentionDecision

__all__ = [
    "PromotionPolicy",
    "RetentionPolicy",
    "ImportancePolicy",
    "PolicyEngine",
    "PromotionDecision",
    "RetentionDecision",
]
