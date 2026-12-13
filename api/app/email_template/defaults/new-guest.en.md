---
subject: Your invitation to {{ event.name }}
---
Dear {{ recipient.salutation }},

We are pleased to invite you to attend {{ event.name }} as a {{ guest.role }}.

An account has been created for you on our event management system, {{ organisation.system_name }}. Use the button below to respond to the invitation. You will be asked to confirm your details and choose a password.{% if event.end_date %} The link is valid until the end of the event, on {{ event.end_date | date: "%A %-d %B %Y" }}.{% endif %}

{% button "Respond to invitation", guest.invitation_url %}

Please keep this email private: the link gives access to your account.

Please reply to this email should you have any questions or concerns.

Kind regards,
The {{ event.name }} organisers
