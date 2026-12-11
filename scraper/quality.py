"""Completeness checks for newly published lessons."""


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def complete_lesson(lesson):
    expressions = lesson.get('expressions') or []
    vocabulary = lesson.get('vocabulary') or []
    return (
        bool(expressions)
        and bool(vocabulary)
        and not lesson.get('uncertain_text')
        and any(expression.get('examples') for expression in expressions)
        and all(
            has_text(expression.get('japanese'))
            and has_text(expression.get('translation'))
            and all(
                has_text(example.get('japanese')) and has_text(example.get('translation'))
                for example in expression.get('examples', [])
            )
            for expression in expressions
        )
        and all(
            has_text(term.get('japanese')) and has_text(term.get('translation'))
            for term in vocabulary
        )
    )
