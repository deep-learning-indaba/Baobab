---
subject: Votre invitation à {{ event.name }}
---
Madame / Monsieur {{ recipient.lastname }},

Nous sommes heureux de vous inviter à {{ event.name }} en qualité de {{ guest.role }}.

Un compte a été créé pour vous sur notre système de gestion des événements, {{ organisation.system_name }}. Utilisez le bouton ci-dessous pour répondre à l’invitation. Il vous sera demandé de confirmer vos coordonnées et de choisir un mot de passe.{% if event.end_date %} Le lien est valable jusqu’à la fin de l’événement, le {{ event.end_date | date: "%A %-d %B %Y" }}.{% endif %}

{% button "Répondre à l'invitation", guest.invitation_url %}

Veuillez garder ce courriel confidentiel : le lien donne accès à votre compte.

Veuillez répondre à ce courriel si vous avez des questions ou des préoccupations.

Cordialement,
Les organisateurs de {{ event.name }}
