from dataclasses import replace
from functools import lru_cache

from app.core.config import settings
from app.knowledge.education import EducationProvider
from app.knowledge.education_query import EducationQuery, route_education
from app.knowledge.language import LanguageRulesProvider
from app.knowledge.language_query import ambiguous_paragraph, route_language
from app.knowledge.retrieval import KnowledgeEngine, SearchPlan, plan_search
from app.knowledge.wikipedia import BelarusianWikipedia


def plan_for_chat(message: str, previous_user_message: str = "") -> SearchPlan:
    language = route_language(message, previous_user_message) if settings.language_rules_enabled else None
    education = route_education(message)
    education_disabled = education is not None and not settings.education_enabled
    if education_disabled:
        education = None
    if education in ("textbook", "grade"):
        return SearchPlan((), education_clarification=education)
    if isinstance(education, EducationQuery):
        fallback = plan_search(message).queries if settings.knowledge_enabled and education.subject != "belarusian_language" else ()
        normative = language if education.subject == "belarusian_language" else None
        return SearchPlan(
            fallback, topic="education", school_grade=education.grade,
            language_query=normative, education_query=education,
        )
    if language:
        plan = SearchPlan((), topic="language", language_query=language)
    elif ambiguous_paragraph(message):
        plan = SearchPlan((), clarify_document=True)
    else:
        plan = plan_search(message) if settings.knowledge_enabled else SearchPlan(())
    return replace(plan, education_disabled=True) if education_disabled else plan


@lru_cache
def language_provider() -> LanguageRulesProvider:
    return LanguageRulesProvider(settings.language_rules_db_path)


@lru_cache
def education_provider() -> EducationProvider:
    return EducationProvider(
        settings.education_db_path,
        timeout=settings.education_search_timeout,
        max_results=settings.education_max_results,
        max_bytes=settings.education_max_database_bytes,
        max_context=settings.education_max_context_chars,
    )


@lru_cache
def knowledge_engine() -> KnowledgeEngine:
    return KnowledgeEngine(
        BelarusianWikipedia(settings.knowledge_user_agent),
        entries=settings.knowledge_cache_entries,
        ttl=settings.knowledge_cache_seconds,
        timeout=settings.knowledge_timeout_seconds,
    )
