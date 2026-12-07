from core.emailing import request_language


COPY = {
    "en": {
        "ask": "Ask a question", "feed": "Live questions", "language": "Language",
        "skip": "Skip to content", "intro": "Join the discussion by sending the speakers a question.",
        "anonymous": "You can participate anonymously. Approved questions may appear publicly. Leave out details that identify you.",
        "privacy": "Privacy policy", "submit": "Send question", "sending": "Sending…",
        "question_needed": "Enter your question.", "too_long": "Shorten your question before sending.",
        "received": "Your question was submitted.",
        "moderated": "It will appear publicly after a moderator approves it.",
        "unmoderated": "You’re on your way to the live feed.",
        "redirecting": "Opening the live feed…",
        "retry": "Please wait a moment and try again.",
        "open": "Questions open", "paused": "Questions paused", "closed": "Questions closed",
        "scheduled": "Opening soon", "unavailable": "Session unavailable",
        "paused_hint": "Submissions are paused. You can still follow public questions.",
        "closed_hint": "This session has ended. You can still read its public questions.",
        "scheduled_hint": "You’ll be able to ask a question when this session opens.",
        "unavailable_hint": "This session is currently unavailable.",
        "connecting": "Connecting", "connected": "Live connection", "reconnecting": "Reconnecting",
        "offline": "You’re offline", "published": "Public questions", "answered": "Answered",
        "unanswered": "Waiting for an answer", "selected": "Selected", "answered_status": "Answered",
        "empty": "No public questions yet",
        "empty_hint": "Questions appear here once they’re published.",
        "hidden": "The public feed is hidden for this session.",
        "loading": "Loading public questions…", "refresh": "Refresh feed",
        "show_new": "Show new questions", "new_one": "1 new question available.",
        "new_many": "{count} new questions available.",
    },
    "fr": {
        "ask": "Poser une question", "feed": "Questions en direct", "language": "Langue",
        "skip": "Aller au contenu", "intro": "Participez à la discussion en envoyant une question aux intervenants.",
        "anonymous": "Votre participation est anonyme. Les questions approuvées peuvent être publiées. Évitez les informations permettant de vous identifier.",
        "privacy": "Politique de confidentialité", "submit": "Envoyer la question", "sending": "Envoi en cours…",
        "question_needed": "Saisissez votre question.", "too_long": "Raccourcissez votre question avant de l’envoyer.",
        "received": "Votre question a été envoyée.",
        "moderated": "Elle sera publiée après validation par l’équipe de modération.",
        "unmoderated": "Vous allez accéder aux questions en direct.",
        "redirecting": "Ouverture des questions en direct…",
        "retry": "Patientez un instant avant de réessayer.",
        "open": "Questions ouvertes", "paused": "Questions en pause", "closed": "Questions fermées",
        "scheduled": "Ouverture prochaine", "unavailable": "Session indisponible",
        "paused_hint": "Les envois sont en pause. Vous pouvez toujours suivre les questions publiques.",
        "closed_hint": "Cette session est terminée. Vous pouvez toujours consulter les questions publiques.",
        "scheduled_hint": "Vous pourrez poser votre question dès l’ouverture de la session.",
        "unavailable_hint": "Cette session est actuellement indisponible.",
        "connecting": "Connexion en cours", "connected": "Connecté en direct", "reconnecting": "Reconnexion en cours",
        "offline": "Vous êtes hors ligne", "published": "Questions publiques", "answered": "Réponses",
        "unanswered": "En attente de réponse", "selected": "Sélectionnée", "answered_status": "Répondue",
        "empty": "Aucune question publique pour le moment",
        "empty_hint": "Les questions s’affichent ici dès leur publication.",
        "hidden": "Le fil public est masqué pour cette session.",
        "loading": "Chargement des questions publiques…", "refresh": "Actualiser le fil",
        "show_new": "Afficher les nouvelles questions", "new_one": "1 nouvelle question disponible.",
        "new_many": "{count} nouvelles questions disponibles.",
    },
}


def attendee_language(request):
    language = request.GET.get("lang")
    explicit = request.method in {"GET", "HEAD"} and language in COPY
    return (language, True) if explicit else (request_language(request), False)
