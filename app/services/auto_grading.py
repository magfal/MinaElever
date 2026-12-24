"""Ren automatisk rättning. Anropas vid inlämning, aldrig vid autosparning."""
from math import isclose, isfinite
from app.models import QuestionType


def grade_answer(question, answer):
    """Returnerar True/False, eller None om manuell rättning behövs."""
    expected = question.expected_answer or {}
    kind = question.question_type
    if kind == QuestionType.NUMBER:
        correct = expected.get("answer")
        if correct is None or isinstance(answer, bool) or not isinstance(answer, (int, float)):
            return None if correct is None else False
        if not isfinite(answer):
            return False
        tolerance = expected.get("tolerance") or {"type": "exact", "value": 0}
        if tolerance.get("type") == "percent":
            percent = float(tolerance.get("value", 0))
            if not 0 <= percent <= 100:
                return None
            return abs(answer - correct) <= abs(correct) * percent / 100 + 1e-9
        return isclose(answer, correct, rel_tol=0, abs_tol=1e-9)
    if kind == QuestionType.BOOLEAN:
        return answer == expected["answer"] if "answer" in expected else None
    if kind == QuestionType.DATE:
        return answer == expected["answer"] if "answer" in expected else None
    if kind == QuestionType.SLIDER:
        return answer == expected["answer"] if "answer" in expected else None
    if kind == QuestionType.SINGLE_CHOICE:
        correct_ids = {choice.id for choice in question.choices if choice.is_correct}
        return answer in correct_ids if correct_ids else None
    if kind == QuestionType.MULTIPLE_CHOICE:
        correct_ids = {choice.id for choice in question.choices if choice.is_correct}
        return set(answer or []) == correct_ids if correct_ids else None
    if kind == QuestionType.TEXT:
        allowed = expected.get("answers") or []
        return str(answer or "").strip().casefold() in {str(x).strip().casefold() for x in allowed} if allowed else None
    return None
