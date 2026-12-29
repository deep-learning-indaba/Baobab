
from datetime import datetime

import pytz

from app import db
from app.utils.datetime_utils import event_local_to_utc
from enum import Enum

class EventType(Enum):
    EVENT = 'event'
    AWARD = 'award'
    CALL = 'call'
    PROGRAMME = 'programme'
    JOURNAL = 'journal'

def check_open(open, close, tz_name):
    """open and close are naive wall-clock times in the event's timezone."""
    now = datetime.utcnow()
    open = event_local_to_utc(open, tz_name) if open else None
    close = event_local_to_utc(close, tz_name) if close else None
    if open and close:
        return now >= open and now < close
    elif open:
        return now >= open
    elif close:
        return now < close
    return True

def check_opening(open, tz_name):
    now = datetime.utcnow()
    if open:
        return now < event_local_to_utc(open, tz_name)
    return True

class Event(db.Model):

    __tablename__ = "event"

    id = db.Column(db.Integer(), primary_key=True)
    start_date = db.Column(db.DateTime(), nullable=False)
    end_date = db.Column(db.DateTime(), nullable=True)
    key = db.Column(db.String(255), nullable=False, unique=True)
    organisation_id = db.Column(db.Integer(), db.ForeignKey('organisation.id'), nullable=False)
    email_from = db.Column(db.String(255), nullable=False)
    url = db.Column(db.String(255), nullable=False)
    application_open = db.Column(db.DateTime(), nullable=True)
    application_close = db.Column(db.DateTime(), nullable=True)
    review_open = db.Column(db.DateTime(), nullable=True)
    review_close = db.Column(db.DateTime(), nullable=True)
    selection_open = db.Column(db.DateTime(), nullable=True)
    selection_close = db.Column(db.DateTime(), nullable=True)
    offer_open = db.Column(db.DateTime(), nullable=True)
    offer_close = db.Column(db.DateTime(), nullable=True)
    registration_open = db.Column(db.DateTime(), nullable=True)
    registration_close = db.Column(db.DateTime(), nullable=True)
    event_type = db.Column(db.Enum(EventType, name="event_type"), nullable=False)
    travel_grant = db.Column(db.Boolean(), nullable=False)
    miniconf_url = db.Column(db.String(100), nullable=True)
    contact_email = db.Column(db.String(255), nullable=True)
    image = db.Column(db.String(255), nullable=True)
    timezone = db.Column(db.String(64), nullable=False, server_default='UTC')
    checkin_mode = db.Column(db.String(16), nullable=False, server_default='per_event')
    survey_form_id = db.Column(db.Integer(), db.ForeignKey(
        'form.id', name='event_survey_form_id_fkey', use_alter=True, ondelete='SET NULL'
    ), nullable=True)
    survey_open = db.Column(db.DateTime(), nullable=True)
    # Ordered language codes the event's content is authored in; the first is the
    # primary language. Fixed at creation. NULL inherits the organisation's languages.
    languages = db.Column(db.JSON(), nullable=True)
    # Selects which form system drives the event's application, review and
    # registration flows: the generic Form model (True) or the legacy
    # ApplicationForm / ReviewForm / RegistrationForm models (False).
    uses_new_forms = db.Column(db.Boolean(), nullable=False, default=True, server_default='true')

    event_group_id = db.Column(
        db.Integer(),
        db.ForeignKey('event_group.id', name='event_event_group_id_fkey', ondelete='SET NULL'),
        nullable=True, index=True)

    # Blob id (in the default storage bucket) of the venue map file.
    venue_map_file_id = db.Column(db.String(64), nullable=True)

    # A call or award listed under a main event. The API keeps the hierarchy one
    # level deep: only EVENTs are parents and only CALLs and AWARDs are children.
    parent_event_id = db.Column(
        db.Integer(),
        db.ForeignKey('event.id', name='event_parent_event_id_fkey', ondelete='SET NULL'),
        nullable=True, index=True)

    organisation = db.relationship('Organisation', foreign_keys=[organisation_id])
    event_group = db.relationship('EventGroup', back_populates='events', foreign_keys=[event_group_id])
    survey_form = db.relationship('Form', foreign_keys=[survey_form_id])
    application_forms = db.relationship('ApplicationForm')
    email_templates = db.relationship('EmailTemplate')
    event_roles = db.relationship('EventRole')
    event_translations = db.relationship('EventTranslation', lazy='dynamic')
    event_fees = db.relationship('EventFee')
    parent_event = db.relationship('Event', remote_side=[id], foreign_keys=[parent_event_id],
                                   back_populates='sub_events')
    sub_events = db.relationship('Event', foreign_keys=[parent_event_id],
                                 back_populates='parent_event', order_by='Event.id')

    def __init__(
        self,
        names,
        descriptions,
        start_date,
        end_date,
        key,
        organisation_id,
        email_from,
        url,
        application_open,
        application_close,
        review_open,
        review_close,
        selection_open,
        selection_close,
        offer_open,
        offer_close,
        registration_open,
        registration_close,
        event_type,
        travel_grant,
        miniconf_url=None,
        contact_email=None,
        image=None,
        timezone='UTC',
        checkin_mode='per_event',
        survey_form_id=None,
        languages=None,
        uses_new_forms=True
    ):
        self.start_date = start_date
        self.end_date = None if event_type == EventType.JOURNAL else end_date
        self.key = key
        self.organisation_id = organisation_id
        self.email_from = email_from
        self.url = url
        self.application_open = application_open
        self.application_close = application_close
        self.review_open = review_open
        self.review_close = review_close
        self.selection_open = selection_open
        self.selection_close = selection_close
        self.offer_open = offer_open
        self.offer_close = offer_close
        self.registration_open = registration_open
        self.registration_close = registration_close
        self.event_roles = []
        self.event_type = event_type
        self.travel_grant = travel_grant
        self.miniconf_url = miniconf_url
        self.contact_email = contact_email
        self.image = image
        self.timezone = timezone
        self.checkin_mode = checkin_mode
        self.survey_form_id = survey_form_id
        self.event_fees = []
        self.languages = list(languages) if languages else None
        self.uses_new_forms = uses_new_forms

        self.add_event_translations(names, descriptions)

    def set_miniconf_url(self, new_miniconf_url):
        self.miniconf_url = new_miniconf_url

    def set_survey_form_id(self, new_survey_form_id):
        self.survey_form_id = new_survey_form_id

    def set_survey_open(self, new_survey_open):
        self.survey_open = new_survey_open

    def set_start_date(self, new_start_date):
        self.start_date = new_start_date

    def set_end_date(self, new_end_date):
        self.end_date = new_end_date

    def set_application_open(self, new_application_open):
        self.application_open = new_application_open

    def set_application_close(self, new_application_close):
        self.application_close = new_application_close

    def set_review_open(self, new_review_open):
        self.review_open = new_review_open

    def set_review_close(self, new_review_close):
        self.review_close = new_review_close

    def set_selection_open(self, new_selection_open):
        self.selection_open = new_selection_open

    def set_selection_close(self, new_selection_close):
        self.selection_close = new_selection_close

    def set_offer_open(self, new_offer_open):
        self.offer_open = new_offer_open

    def set_offer_close(self, new_offer_close):
        self.offer_close = new_offer_close

    def set_registration_open(self, new_registration_open):
        self.registration_open = new_registration_open

    def set_registration_close(self, new_registration_close):
        self.registration_close = new_registration_close

    def get_application_form(self):
        return self.application_forms[0]

    def has_application_form(self):
        return len(self.application_forms) > 0

    def add_event_role(self, role, user_id):
        # Check for duplicates
        if any(r.user_id == user_id and r.role == role for r in self.event_roles):
            return False

        event_role = EventRole(role, user_id, self.id)
        self.event_roles.append(event_role)
        return True

    @property
    def effective_languages(self):
        """Language codes the event's content is available in, primary language first."""
        if self.languages:
            return list(self.languages)
        org_codes = self.organisation.language_codes if self.organisation else []
        return org_codes or ['en']

    @property
    def primary_language(self):
        return self.effective_languages[0]

    def supports_language(self, language):
        return language in self.effective_languages

    def resolve_language(self, requested):
        """The language to serve this event's content in: the requested one when the
        event is authored in it, otherwise the event's primary language."""
        code = (requested or '')[:2].lower()
        return code if self.supports_language(code) else self.primary_language

    def _translation_or_fallback(self, language):
        translations = self.event_translations.all()
        by_language = {t.language: t for t in translations}
        return (by_language.get(language)
                or by_language.get(self.primary_language)
                or (translations[0] if translations else None))

    def get_name(self, language):
        event_translation = self._translation_or_fallback(language)
        return event_translation.name if event_translation is not None else None

    def get_description(self, language):
        event_translation = self._translation_or_fallback(language)
        return event_translation.description if event_translation is not None else None
    
    def get_all_name_translations(self):
        name_translation_map = {}
        for event_translation in self.event_translations.all():
            name_translation_map[event_translation.language] = event_translation.name
        return name_translation_map

    def get_all_description_translations(self):
        description_translation_map = {}
        for event_translation in self.event_translations.all():
            description_translation_map[event_translation.language] = event_translation.description
        return description_translation_map

    def add_event_translations(self, names, descriptions):
        for language in names:
            name = names[language]
            description = descriptions[language]
            event_translation = EventTranslation(name, description, language)
            self.event_translations.append(event_translation)
    
    def add_event_fee(self, name, amount, user_id, description=None):
        event_fee = EventFee(
            name,
            self.organisation.iso_currency_code,
            amount,
            user_id,
            description)
        self.event_fees.append(event_fee)
        return event_fee

    def has_specific_translation(self, language):
        return self.event_translations.filter_by(language=language).count() == 1

    def update(self,
               names,
               descriptions,
               start_date,
               end_date,
               key,
               organisation_id,
               email_from,
               url,
               application_open,
               application_close,
               review_open,
               review_close,
               selection_open,
               selection_close,
               offer_open,
               offer_close,
               registration_open,
               registration_close,
               event_type,
               travel_grant,
               miniconf_url=None,
               contact_email=None,
               image=None,
               timezone='UTC',
               checkin_mode='per_event'):
        self.start_date = start_date
        self.end_date = end_date
        self.key = key
        self.organisation_id = organisation_id
        self.email_from = email_from
        self.url = url
        self.application_open = application_open
        self.application_close = application_close
        self.review_open = review_open
        self.review_close = review_close
        self.selection_open = selection_open
        self.selection_close = selection_close
        self.offer_open = offer_open
        self.offer_close = offer_close
        self.registration_open = registration_open
        self.registration_close = registration_close
        self.event_type = event_type
        self.travel_grant = travel_grant
        self.miniconf_url = miniconf_url
        self.contact_email = contact_email
        self.image = image
        self.timezone = timezone
        self.checkin_mode = checkin_mode

        self.event_translations.delete()
        self.add_event_translations(names, descriptions)

    @property
    def is_application_open(self):
        return check_open(self.application_open, self.application_close, self.timezone)

    @property
    def is_application_opening(self):  
        return check_opening(self.application_open, self.timezone)

    @property
    def is_review_open(self):
        return check_open(self.review_open, self.review_close, self.timezone)

    @property
    def is_review_opening(self): 
        return check_opening(self.review_open, self.timezone)

    @property
    def is_selection_open(self):
        return check_open(self.selection_open, self.selection_close, self.timezone)

    @property
    def is_selection_opening(self):
        return check_opening(self.selection_open, self.timezone)

    @property
    def is_offer_open(self):
        return check_open(self.offer_open, self.offer_close, self.timezone)

    @property
    def is_offer_opening(self):
        return check_opening(self.offer_open, self.timezone)

    @property
    def is_registration_open(self):
        return check_open(self.registration_open, self.registration_close, self.timezone)

    @property
    def is_registration_opening(self):
        return check_opening(self.registration_open, self.timezone)

    @property
    def is_event_open(self):
        return check_open(self.start_date, self.end_date, self.timezone)

    @property
    def is_event_opening(self):
        return check_opening(self.start_date, self.timezone)

    @property
    def is_survey_time(self):
        """True once the admin-configured survey_open moment (event-local time) has passed."""
        if self.survey_open is None:
            return False
        tz = pytz.timezone(self.timezone or 'UTC')
        threshold_local = tz.localize(self.survey_open)
        threshold_utc = threshold_local.astimezone(pytz.utc).replace(tzinfo=None)
        return datetime.utcnow() >= threshold_utc

    @property
    def is_daily_checkin(self):
        return self.checkin_mode == 'daily'

    def remove_event_role(self, role_id):
        event_role = [role for role in self.event_roles if role.id == role_id]
        event_role = event_role[0] if event_role else None
        if not event_role:
            return None
        
        self.event_roles.remove(event_role)
        return event_role


class EventGroup(db.Model):
    __tablename__ = 'event_group'

    id = db.Column(db.Integer(), primary_key=True)
    organisation_id = db.Column(db.Integer(), db.ForeignKey('organisation.id'), nullable=False, index=True)
    # {language code: name}, e.g. {"en": "Deep Learning Indaba 2027", "fr": "..."}.
    # Has an entry for at least the organisation's primary language.
    name = db.Column(db.JSON(), nullable=False)
    sort_order = db.Column(db.Integer(), nullable=False, default=0)

    organisation = db.relationship('Organisation', foreign_keys=[organisation_id])
    events = db.relationship('Event', back_populates='event_group')

    def __init__(self, organisation_id, name, sort_order=0):
        self.organisation_id = organisation_id
        self.name = name
        self.sort_order = sort_order

    def get_name(self, language):
        """The name in `language`, else the first non-empty name."""
        names = self.name or {}
        if names.get(language):
            return names[language]
        for value in names.values():
            if value:
                return value
        return ''


EVENT_CREATOR_ROLE = 'event-creator'


class EventGroupRole(db.Model):
    __tablename__ = 'event_group_role'
    __table_args__ = (
        db.UniqueConstraint('event_group_id', 'user_id', 'role', name='event_group_role_unique'),
    )

    id = db.Column(db.Integer(), primary_key=True)
    event_group_id = db.Column(
        db.Integer(),
        db.ForeignKey('event_group.id', name='event_group_role_event_group_id_fkey', ondelete='CASCADE'),
        nullable=False, index=True)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False, index=True)
    role = db.Column(db.String(50), nullable=False)  # only 'event-creator' for now

    event_group = db.relationship('EventGroup', foreign_keys=[event_group_id])
    user = db.relationship('AppUser', foreign_keys=[user_id], back_populates='event_group_roles')

    def __init__(self, role, user_id, event_group_id):
        self.role = role
        self.user_id = user_id
        self.event_group_id = event_group_id


class EventTranslation(db.Model):

    __tablename__ = "event_translation"
    __table_args__ = tuple([db.UniqueConstraint('event_id', 'language', name='uq_event_id_language')])

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey("event.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(500), nullable=False)
    language = db.Column(db.String(2))

    event = db.relationship('Event', foreign_keys=[event_id])

    def __init__(self, name, description, language):
        self.name = name
        self.description = description
        self.language = language

class EventRole(db.Model):

    __tablename__ = "event_role"

    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey(
        "event.id"), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey(
        "app_user.id"), nullable=False)
    role = db.Column(db.String(50), nullable=False)

    user = db.relationship('AppUser', foreign_keys=[user_id])
    event = db.relationship('Event', foreign_keys=[event_id])

    def __init__(self, role, user_id, event_id):
        self.role = role
        self.user_id = user_id
        self.event_id = event_id

    def set_user(self, new_user_id):
        self.user_id = new_user_id

    def set_event(self, new_event_id):
        self.event_id = new_event_id

    def set_role(self, new_role):
        self.role = new_role

class EventFee(db.Model):
    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False)
    name = db.Column(db.String(), nullable=False)
    description = db.Column(db.String(), nullable=True)
    iso_currency_code = db.Column(db.String(3), nullable=False)
    amount = db.Column(db.Numeric(scale=2), nullable=False)
    is_active = db.Column(db.Boolean(), nullable=False)
    created_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    created_at = db.Column(db.DateTime(), nullable=False)
    updated_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=True)
    updated_at = db.Column(db.DateTime(), nullable=True)

    event = db.relationship('Event', foreign_keys=[event_id])
    created_by = db.relationship('AppUser', foreign_keys=[created_by_user_id])
    updated_by = db.relationship('AppUser', foreign_keys=[updated_by_user_id])

    def __init__(
        self,
        name,
        iso_currency_code,
        amount,
        created_by,
        description=None
    ):
        self.name = name
        self.description = description
        self.iso_currency_code = iso_currency_code
        self.amount = round(amount, 2)
        self.created_by_user_id = created_by
        self.is_active = True
        self.created_at = datetime.now()

    def deactivate(self, updated_by_user_id):
        self.is_active = False
        self.updated_at = datetime.now()
        self.updated_by_user_id = updated_by_user_id


class EventResourceLink(db.Model):
    __tablename__ = 'event_resource_link'
    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False)
    # Only the titles in the event's languages are set.
    title_en = db.Column(db.String(160), nullable=True)
    title_fr = db.Column(db.String(160), nullable=True)
    url = db.Column(db.String(1024), nullable=False)
    category = db.Column(db.String(40), nullable=True)
    icon = db.Column(db.String(40), nullable=True)
    sort_order = db.Column(db.Integer(), nullable=False, default=0)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow)

    event = db.relationship('Event', foreign_keys=[event_id])

    def __init__(self, event_id, title_en, url, title_fr=None, category=None, icon=None, sort_order=0):
        self.event_id = event_id
        self.title_en = title_en
        self.title_fr = title_fr
        self.url = url
        self.category = category
        self.icon = icon
        self.sort_order = sort_order

    def get_title(self, language):
        titles = {'en': self.title_en, 'fr': self.title_fr}
        return titles.get(language) or self.title_en or self.title_fr
