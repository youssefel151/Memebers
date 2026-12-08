from django.contrib.auth import views as auth_views
from django.contrib import messages
from django.conf import settings
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, resolve_url
from django.utils.http import url_has_allowed_host_and_scheme
from urllib.parse import urlsplit

from .emailing import password_reset_site_context, request_language


class OrionexLoginView(auth_views.LoginView):
    """Send members to their workspace and reserve ``next`` for Django admin."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("/home/")
        return super().dispatch(request, *args, **kwargs)

    def get_success_url(self):
        redirect_to = self.get_redirect_url()
        if redirect_to:
            parts = urlsplit(redirect_to)
            is_safe = url_has_allowed_host_and_scheme(
                redirect_to,
                allowed_hosts={self.request.get_host()},
                require_https=self.request.is_secure(),
            )
            if is_safe and (parts.path == "/admin" or parts.path.startswith("/admin/")):
                return redirect_to
        return resolve_url(settings.LOGIN_REDIRECT_URL)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['session_expired'] = self.request.GET.get('expired') == '1'
        return context


class OrionexPasswordChangeView(auth_views.PasswordChangeView):
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Password changed.')
        return response


class OrionexPasswordResetView(auth_views.PasswordResetView):
    """Django's standard non-disclosing reset flow with bilingual HTML email."""

    def form_valid(self, form):
        site_context = password_reset_site_context(self.request)
        extra_email_context = {
            **(self.extra_email_context or {}),
            "language": request_language(self.request),
        }
        site_url = site_context.get("site_url")
        if not site_url:
            site_url = self.request.build_absolute_uri("/").rstrip("/")
        extra_email_context["site_url"] = site_url

        form.save(
            use_https=site_context.get("use_https", self.request.is_secure()),
            token_generator=self.token_generator,
            from_email=self.from_email,
            email_template_name=self.email_template_name,
            subject_template_name=self.subject_template_name,
            request=self.request,
            html_email_template_name=self.html_email_template_name,
            extra_email_context=extra_email_context,
            domain_override=site_context.get("domain_override"),
        )
        return HttpResponseRedirect(self.get_success_url())
