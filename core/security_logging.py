import logging


class SanitizeDjangoLog(logging.Filter):
    def filter(self, record):
        request = getattr(record, "request", None)
        match = getattr(request, "resolver_match", None)
        error = record.exc_info[0].__name__ if record.exc_info else "-"
        record.msg = "Django event logger=%s route=%s status=%s exception=%s"
        record.args = (
            record.name,
            match.route if match else "-",
            getattr(record, "status_code", "-"),
            error,
        )
        record.exc_info = None
        record.exc_text = None
        record.stack_info = None
        return True
