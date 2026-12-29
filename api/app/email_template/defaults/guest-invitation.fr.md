---
subject: Votre invitation à {{ event.name }}
---
Madame / Monsieur {{ recipient.lastname }},

Nous sommes heureux de vous inviter à {{ event.name }} en qualité de {{ guest.role }}.

Veuillez nous indiquer si vous pouvez y participer à l’aide du bouton ci-dessous.{% if event.end_date %} Le lien est valable jusqu’à la fin de l’événement, le {{ event.end_date | date: "%A %-d %B %Y" }}.{% endif %}

{% button "Répondre à l'invitation", guest.invitation_url %}

Veuillez répondre à ce courriel si vous avez des questions ou des préoccupations.

Cordialement,
Les organisateurs de {{ event.name }}
