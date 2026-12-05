from functools import lru_cache

from app.core.config import settings
from app.knowledge.language import LanguageRulesProvider
from app.knowledge.language_query import route_language
from app.knowledge.retrieval import KnowledgeEngine, SearchPlan, plan_search
from app.knowledge.wikipedia import BelarusianWikipedia


def plan_for_chat(message: str) -> SearchPlan:
    if settings.language_rules_enabled and (query := route_language(message)):
        return SearchPlan((), topic="language", language_query=query)
    return plan_search(message) if settings.knowledge_enabled else SearchPlan(())


@lru_cache
def language_provider() -> LanguageRulesProvider:
    return LanguageRulesProvider(settings.language_rules_db_path)


@lru_cache
def knowledge_engine() -> KnowledgeEngine:
    return KnowledgeEngine(
        BelarusianWikipedia(settings.knowledge_user_agent),
        entries=settings.knowledge_cache_entries,
        ttl=settings.knowledge_cache_seconds,
        timeout=settings.knowledge_timeout_seconds,
    )
