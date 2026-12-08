from contextvars import ContextVar

from django.forms.renderers import DjangoTemplates
from django.utils.html import escape, format_html, format_html_join
from django.utils.translation import override


workspace_language_scope = ContextVar('workspace_language_scope', default=False)


class WorkspaceFormRenderer(DjangoTemplates):
    """Include both Django validation strings so errors can switch languages in place."""

    def render(self, template_name, context, request=None):
        if not workspace_language_scope.get() or template_name not in {
            'django/forms/errors/list/default.html', 'django/forms/errors/list/ul.html',
        }:
            return super().render(template_name, context, request=request)

        errors = context['errors']
        if not errors:
            return ''
        with override('en'):
            english = list(errors)
        with override('fr'):
            french = list(errors)
        items = format_html_join('', '<li{}>{}</li>', (
            (format_html(' data-i18n-fr="{}"', escape(fr)) if fr != en else '', escape(en))
            for en, fr in zip(english, french, strict=True)
        ))
        field_id = format_html(' id="{}_error"', errors.field_id) if errors.field_id else ''
        return format_html('<ul class="{}"{}>{}</ul>', context['error_class'], field_id, items)
