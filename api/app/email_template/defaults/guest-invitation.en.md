---
subject: Your invitation to {{ event.name }}
---
Dear {{ recipient.salutation }},

We are pleased to invite you to attend {{ event.name }} as a {{ guest.role }}.

Please let us know whether you can attend using the button below.{% if event.end_date %} The link is valid until the end of the event, on {{ event.end_date | date: "%A %-d %B %Y" }}.{% endif %}

{% button "Respond to invitation", guest.invitation_url %}

Please reply to this email should you have any questions or concerns.

Kind regards,
The {{ event.name }} organisers
