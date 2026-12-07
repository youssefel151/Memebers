from uuid import UUID, uuid4

from django.core import signing


TOKEN_AGE = 24 * 60 * 60
SUBMISSION_SALT = "orionex.live.submission"
BROWSER_SALT = "orionex.live.browser"
RECEIPT_SALT = "orionex.live.receipt"
RECEIPT_AGE = 120
AUTHOR_RECEIPT_SALT = "orionex.live.author-receipt"
AUTHOR_RECEIPT_AGE = 2 * 60 * 60


def _issue(public_id, salt):
    return signing.dumps([str(public_id), str(uuid4())], salt=salt)


def _read(token, public_id, salt):
    if not token or len(token) > 300:
        return None
    try:
        session_id, key = signing.loads(token, salt=salt, max_age=TOKEN_AGE)
        if session_id == str(public_id) and isinstance(key, str):
            return UUID(key)
    except (signing.BadSignature, TypeError, ValueError):
        return None
    return None


def issue_submission_token(public_id):
    return _issue(public_id, SUBMISSION_SALT)


def read_submission_token(token, public_id):
    return _read(token, public_id, SUBMISSION_SALT)


def issue_browser_token(public_id):
    return _issue(public_id, BROWSER_SALT)


def read_browser_token(token, public_id):
    return _read(token, public_id, BROWSER_SALT)


def issue_receipt(public_id, awaits_moderation):
    return signing.dumps([str(public_id), awaits_moderation], salt=RECEIPT_SALT)


def read_receipt(receipt, public_id):
    if not receipt or len(receipt) > 300:
        return None
    try:
        session_id, awaits_moderation = signing.loads(receipt, salt=RECEIPT_SALT, max_age=RECEIPT_AGE)
        if session_id == str(public_id) and isinstance(awaits_moderation, bool):
            return awaits_moderation
    except (signing.BadSignature, TypeError, ValueError):
        pass
    return None


def issue_author_receipt(public_id, question_id):
    return signing.dumps([str(public_id), str(question_id)], salt=AUTHOR_RECEIPT_SALT)


def read_author_receipt(receipt, public_id):
    if not receipt or len(receipt) > 300:
        return None
    try:
        session_id, question_id = signing.loads(receipt, salt=AUTHOR_RECEIPT_SALT, max_age=AUTHOR_RECEIPT_AGE)
        if session_id == str(public_id):
            return UUID(question_id)
    except (signing.BadSignature, TypeError, ValueError, AttributeError):
        pass
    return None
