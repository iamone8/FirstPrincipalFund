"""Request-scoped M33 write freeze; never installed for CLI or local requests."""

import sqlparse
from contextlib import contextmanager
from contextvars import ContextVar
from sqlparse import tokens

from django.core.exceptions import PermissionDenied


READ_ONLY_MESSAGE = "This external pilot is read-only. Use local operator access for changes."
_external_read_only = ContextVar("m33_external_read_only", default=False)


@contextmanager
def external_read_only_context():
    token = _external_read_only.set(True)
    try:
        yield
    finally:
        _external_read_only.reset(token)


def is_external_read_only():
    return _external_read_only.get()


def read_default_or_create(model, defaults=None, **lookup):
    """Preserve local lazy initialization; external reads use an unsaved default."""
    if is_external_read_only():
        return model.objects.filter(**lookup).first() or model(**{**lookup, **(defaults or {})}), False
    return model.objects.get_or_create(defaults=defaults, **lookup)


def reject_business_write(execute, sql, params, many, context):
    # Inspect nested DML too: a SELECT may contain a data-modifying CTE.
    statements = sqlparse.parse(sql)
    for statement in statements:
        kind = statement.get_type()
        if kind == "SELECT" and all(token.normalized == "SELECT" for token in statement.flatten() if token.ttype in tokens.Keyword.DML):
            continue
        first = statement.token_first(skip_cm=True)
        if first and first.normalized in {"SAVEPOINT", "RELEASE", "ROLLBACK", "BEGIN", "COMMIT"}:
            continue
        if kind == "INSERT":
            index, into = statement.token_next_by(m=(tokens.Keyword, "INTO"))
            _, target = statement.token_next(index) if into else (None, None)
            table = target.get_name() if hasattr(target, "get_name") else None
            if table in {"fund_auditlog", "fund_localaccesswindowdecision"}:
                continue
        raise PermissionDenied(READ_ONLY_MESSAGE)
    return execute(sql, params, many, context)
