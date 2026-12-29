from datetime import datetime
import traceback
import itertools
from flask import g, request
import flask_restful as restful
from flask_restful import reqparse, fields, marshal_with, marshal
from sqlalchemy.exc import SQLAlchemyError

from app.events.models import Event, EventGroup, EventRole, EventFee, EventResourceLink
from app.events.mixins import EventsMixin, EventsKeyMixin, EventMixin, EventFeeMixin, EventRoleMixin
from app.users.models import AppUser
from app.users.repository import UserRepository as user_repository
from app.applicationModel.models import ApplicationForm
from app.responses.models import Response
from app.responses.repository import ResponseRepository as response_repository
from app.offer.repository import OfferRepository as offer_repository
from app.registration.repository import RegistrationRepository as registration_repository
from app.guestRegistrations.repository import GuestRegistrationRepository as guest_registration_repository
from app.attendance.repository import AttendanceRepository, CheckinRepository
from app.announcements.repository import AnnouncementRepository, PushSubscriptionRepository
from app.discussion.repository import DiscussionRepository
from app.engagement.repository import EngagementRepository

from app import db, bcrypt, LOGGER
from app.utils import storage
import re
from google.cloud.exceptions import NotFound
import pytz
from app.utils.errors import (
    DB_NOT_AVAILABLE,
    EVENT_NOT_FOUND,
    EVENT_GROUP_NOT_FOUND,
    PARENT_EVENT_NOT_FOUND,
    PARENT_EVENT_INVALID,
    EVENT_VENUE_MAP_INVALID_FILE,
    EVENT_STATS_NOT_AVAILABLE,
    EVENT_FEE_NOT_FOUND,
    FORBIDDEN,
    EVENT_WITH_KEY_NOT_FOUND,
    EVENT_KEY_IN_USE,
    EVENT_MUST_CONTAIN_TRANSLATION,
    EVENT_TRANSLATION_MISMATCH,
    EVENT_INVALID_LANGUAGES,
    EVENT_LANGUAGES_IMMUTABLE,
    EVENT_TRANSLATION_LANGUAGES_MISMATCH,
    STRIPE_SETUP_INCOMPLETE,
    EVENT_MUST_HAVE_DATES,
    EVENT_ROLE_NOT_FOUND,
    USER_NOT_FOUND,
    EVENT_ROLE_ALREADY_EXISTS,
    INVALID_TIMEZONE,
    INVALID_CHECKIN_MODE,
    EVENT_RESOURCE_LINK_NOT_FOUND,
    EVENT_RESOURCE_LINK_TITLE_REQUIRED
)

from app.utils.auth import auth_optional, auth_required, event_admin_required
from app.email_template.service import queue_emails
from app.events.repository import EventRepository as event_repository
from app.organisation.models import Organisation
from app.events.models import EventType
from app.invitedGuest.models import InvitedGuest
import app.events.status as event_status
from app.reviews.repository import ReviewRepository as review_repository
from app.reviews.repository import ReviewConfigurationRepository as review_config_repository
from app.forms import system as form_system
from app.forms import stats as form_stats

def status_info(status):
    if status is None:
        return None

    return {
        'invited_guest': status.invited_guest,
        'invited_guest_status': status.invited_guest_status,
        'has_open_offer': status.has_open_offer,
        'open_offer_status': status.open_offer_status,
        'application_status': status.application_status,
        'registration_status': status.registration_status,
        'offer_status': status.offer_status,
        'outcome_status': status.outcome_status,
        'is_event_attendee': status.is_event_attendee,
        'survey_status': status.survey_status
    }

def _event_group_info(event, language):
    group = event.event_group
    if group is None:
        return None
    return {
        'id': group.id,
        'name': group.get_name(language),
        'sort_order': group.sort_order
    }


def _resolve_event_group(organisation_id):
    """Reads `event_group_id` from the request body. Returns (present, group_id,
    error); `present` is False when the key is absent, and `error` is set when
    the id is not a group of `organisation_id`."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or 'event_group_id' not in body:
        return False, None, None
    group_id = body['event_group_id']
    if group_id is None:
        return True, None, None
    if isinstance(group_id, bool) or not isinstance(group_id, int):
        return True, None, EVENT_GROUP_NOT_FOUND
    group = db.session.query(EventGroup).get(group_id)
    if group is None or str(group.organisation_id) != str(organisation_id):
        return True, None, EVENT_GROUP_NOT_FOUND
    return True, group_id, None


def _resolve_parent_event(event, event_type, organisation_id, current_user):
    """Reads `parent_event_id` from the request body. Returns (present, parent_id,
    error); `present` is False when the key is absent. `event` is None on create, and
    `event_type` is the EventType the event has after this request."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or 'parent_event_id' not in body:
        return False, None, None
    parent_id = body['parent_event_id']
    if parent_id is None:
        return True, None, None
    if isinstance(parent_id, bool) or not isinstance(parent_id, int):
        return True, None, PARENT_EVENT_NOT_FOUND
    parent = event_repository.get_by_id(parent_id)
    if parent is None or str(parent.organisation_id) != str(organisation_id):
        return True, None, PARENT_EVENT_NOT_FOUND
    if event is not None and parent.id == event.id:
        return True, None, PARENT_EVENT_INVALID("An event can't be its own main event.")
    if parent.event_type != EventType.EVENT:
        return True, None, PARENT_EVENT_INVALID('Only events can have calls and awards under them.')
    if parent.parent_event_id is not None:
        return True, None, PARENT_EVENT_INVALID('The main event is itself part of another event.')
    if event_type not in (EventType.CALL, EventType.AWARD):
        return True, None, PARENT_EVENT_INVALID('Only calls and awards can be part of a main event.')
    if event is not None:
        if event.sub_events:
            return True, None, PARENT_EVENT_INVALID('This event has calls or awards under it.')
        if db.session.query(InvitedGuest).filter_by(event_id=event.id).count() > 0:
            return True, None, PARENT_EVENT_INVALID(
                "Remove this event's invited guests first; guests are managed on the main event.")
    if not current_user.is_event_admin(parent.id):
        return True, None, FORBIDDEN
    return True, parent_id, None


VENUE_MAP_FILE_ID_PATTERN = re.compile(r'^[0-9a-f]{32}$')
VENUE_MAP_CONTENT_TYPES = {'image/png', 'image/jpeg', 'image/webp', 'image/gif', 'application/pdf'}


def _resolve_venue_map_file_id():
    """Reads `venue_map_file_id` from the request body. Returns (present, file_id,
    error); `present` is False when the key is absent, `file_id` is None when the
    map is cleared, and `error` is set when the id is not an uploaded PDF or image."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or 'venue_map_file_id' not in body:
        return False, None, None
    file_id = body['venue_map_file_id']
    if file_id is None or file_id == '':
        return True, None, None
    if not isinstance(file_id, str) or not VENUE_MAP_FILE_ID_PATTERN.match(file_id):
        return True, None, EVENT_VENUE_MAP_INVALID_FILE
    try:
        blob = storage.get_storage_bucket().blob(file_id)
        blob.reload()
    except NotFound:
        return True, None, EVENT_VENUE_MAP_INVALID_FILE
    if blob.content_type not in VENUE_MAP_CONTENT_TYPES:
        return True, None, EVENT_VENUE_MAP_INVALID_FILE
    return True, file_id, None


def _application_window(event):
    """Where the event's application period stands, or None if it has no application dates."""
    if event.application_open is None and event.application_close is None:
        return None
    if event.is_application_open:
        return 'open'
    if event.application_open is not None and event.is_application_opening:
        return 'opening'
    return 'closed'


def _parent_event_info(event, language):
    parent = event.parent_event
    if parent is None:
        return None
    return {
        'id': parent.id,
        'key': parent.key,
        'name': parent.get_name(parent.resolve_language(language))
    }


def _upcoming_sub_events(event):
    now = datetime.now()
    return [child for child in event.sub_events if child.end_date is None or child.end_date >= now]


def event_info(user_id, event, status, language):
    requested_language = language
    language = event.resolve_language(language)
    new_reg_form = form_system.get_registration_form(event)
    new_app_form = form_system.get_application_form(event)
    new_review_form = form_system.get_active_review_form(event)

    return {
        'id': event.id,
        'name': event.get_name(language),
        'description': event.get_description(language),
        'key': event.key,
        'start_date': event.start_date.strftime("%d %B %Y"),
        'start_date_iso': event.start_date.isoformat(),
        'end_date': event.end_date.strftime("%d %B %Y") if event.end_date is not None else None,
        'application_open_date': event.application_open.strftime("%d %B %Y") if event.application_open is not None else None,
        'application_close_date': event.application_close.strftime("%d %B %Y") if event.application_close is not None else None,
        'status': status_info(status),
        'email_from': event.email_from,
        'contact_email': event.contact_email,
        'image': event.image,
        'organisation_name': event.organisation.name,
        'organisation_id': event.organisation.id,
        'url': event.url,
        'event_type': event.event_type.value.upper(),
        'is_application_open': event.is_application_open,
        'is_application_opening': event.is_application_opening,
        'is_review_open': event.is_review_open,
        'is_review_opening': event.is_review_opening,
        'is_selection_open': event.is_selection_open,
        'is_selection_opening': event.is_selection_opening,
        'is_offer_open': event.is_offer_open,
        'is_offer_opening': event.is_offer_opening,
        'is_registration_open': event.is_registration_open,
        'is_registration_opening': event.is_registration_opening,
        'is_event_open': event.is_event_open,
        'is_event_opening': event.is_event_opening,
        'travel_grant': event.travel_grant,
        "miniconf_url": event.miniconf_url,
        'registration_form_id': new_reg_form.id if new_reg_form else None,
        'application_form_id': new_app_form.id if new_app_form else None,
        'review_form_id': new_review_form.id if new_review_form else None,
        'uses_new_forms': event.uses_new_forms,
        'timezone': event.timezone,
        'checkin_mode': event.checkin_mode,
        'survey_form_id': event.survey_form_id,
        'survey_open': event.survey_open.strftime('%Y-%m-%dT%H:%M:%S') if event.survey_open is not None else None,
        'is_survey_time': event.is_survey_time,
        'languages': event.effective_languages,
        'content_language': language,
        'event_group': _event_group_info(event, requested_language),
        'application_open_iso': event.application_open.isoformat() if event.application_open else None,
        'application_close_iso': event.application_close.isoformat() if event.application_close else None,
        'application_window': _application_window(event),
        'parent_event': _parent_event_info(event, requested_language),
        'sub_event_count': len(_upcoming_sub_events(event))
    }


event_fields = {
    'id': fields.Integer,
    'name': fields.Raw(attribute=lambda event: event.get_all_name_translations() if isinstance(event, Event) else {}),
    'description': fields.Raw(attribute=lambda event: event.get_all_description_translations() if isinstance(event, Event) else {}),
    'key': fields.String,
    'start_date': fields.DateTime(dt_format='iso8601'),
    'end_date': fields.DateTime(dt_format='iso8601'),
    'email_from': fields.String,
    'organisation_name': fields.String(attribute='organisation.name'),
    'organisation_id': fields.String(attribute='organisation.id'),
    'url': fields.String,
    'application_open': fields.DateTime(dt_format='iso8601'),
    'application_close': fields.DateTime(dt_format='iso8601'),
    'review_open': fields.DateTime(dt_format='iso8601'),
    'review_close': fields.DateTime(dt_format='iso8601'),
    'selection_open': fields.DateTime(dt_format='iso8601'),
    'selection_close': fields.DateTime(dt_format='iso8601'),
    'offer_open': fields.DateTime(dt_format='iso8601'),
    'offer_close': fields.DateTime(dt_format='iso8601'),
    'registration_open': fields.DateTime(dt_format='iso8601'),
    'registration_close': fields.DateTime(dt_format='iso8601'),
    'event_type': fields.Raw(attribute=lambda event: event.event_type.value.upper()),
    'travel_grant': fields.Boolean,
    'miniconf_url': fields.String,
    'contact_email': fields.String,
    'image': fields.String,
    'timezone': fields.String,
    'checkin_mode': fields.String,
    'event_group_id': fields.Integer(default=None),
    'parent_event_id': fields.Integer(default=None),
    'venue_map_file_id': fields.String(default=None),
    'languages': fields.Raw(attribute=lambda event: event.effective_languages if isinstance(event, Event) else [])
}


def _infer_languages(names, organisation):
    """The organisation's languages that `names` is translated into, in the
    organisation's order, plus any unknown codes so validation rejects them."""
    org_codes = organisation.language_codes
    return [c for c in org_codes if c in names] + [c for c in names if c not in org_codes]


def _validate_languages(languages, organisation):
    org_codes = organisation.language_codes
    if not languages or len(set(languages)) != len(languages):
        return False
    return all(l in org_codes for l in languages)


def get_user_event_response_status(user_id, event_id):

    def _log_application_status(context):
        LOGGER.debug("Application {} for user_id: {}, event_id: {}".format(
            context, user_id, event_id))

    try:
        applicationForm = db.session.query(ApplicationForm).filter(
            ApplicationForm.event_id == event_id).first()

        if applicationForm:
            if applicationForm.event.application_close < datetime.now():
                _log_application_status('closed, deadline passed')
                return "Application closed"
            elif user_id:
                response = db.session.query(Response).filter(
                    Response.application_form_id == applicationForm.id).filter(
                        Response.user_id == user_id
                ).order_by(Response.started_timestamp.desc()).first()

                if response:
                    if response.is_withdrawn:
                        _log_application_status('withdrawn')
                        return "Application withdrawn"
                    elif response.is_submitted:
                        _log_application_status('submitted')
                        return "Applied"
                    else:
                        _log_application_status('continue')
                        return "Continue application"
                else:
                    _log_application_status('open')
                    return "Apply now"

            else:
                _log_application_status('open')
                return "Apply now"

    except SQLAlchemyError as e:
        LOGGER.error("Database error encountered: {}".format(e))
    except:
        LOGGER.error("Encountered unknown error: {}".format(
            traceback.format_exc()))

    _log_application_status('not available')
    return "Application not available"

def make_journal_event(
    names,
    descriptions,
    start_date,
    key,
    organisation_id,
    email_from,
    url,
    event_type,
    travel_grant,
    miniconf_url=None,
    contact_email=None,
    image=None,
    timezone='UTC',
    checkin_mode='per_event',
    languages=None):
    return Event(
                names=names,
                descriptions=descriptions,
                start_date=start_date,
                end_date=None,
                key=key,
                organisation_id=organisation_id,
                email_from=email_from,
                url=url,
                application_open=None,
                application_close=None,
                review_open=None,
                review_close=None,
                selection_open=None,
                selection_close=None,
                offer_open=None,
                offer_close=None,
                registration_open=None,
                registration_close=None,
                event_type=event_type,
                travel_grant=travel_grant,
                miniconf_url=miniconf_url,
                contact_email=contact_email,
                image=image,
                timezone=timezone,
                checkin_mode=checkin_mode,
                languages=languages
    )

def update_journal_event(
    event,
    names,
    descriptions,
    start_date,
    key,
    organisation_id,
    email_from,
    url,
    event_type,
    travel_grant,
    miniconf_url=None,
    contact_email=None,
    image=None,
    timezone='UTC',
    checkin_mode='per_event'):
    return event.update(
                names=names,
                descriptions=descriptions,
                start_date=start_date,
                end_date=None,
                key=key,
                organisation_id=organisation_id,
                email_from=email_from,
                url=url,
                application_open=None,
                application_close=None,
                review_open=None,
                review_close=None,
                selection_open=None,
                selection_close=None,
                offer_open=None,
                offer_close=None,
                registration_open=None,
                registration_close=None,
                event_type=event_type,
                travel_grant=travel_grant,
                miniconf_url=miniconf_url,
                contact_email=contact_email,
                image=image,
                timezone=timezone,
                checkin_mode=checkin_mode
    )
  
class EventAPI(EventMixin, restful.Resource):
    @auth_required
    def get(self):
        event_id = request.args['id']
        event = event_repository.get_by_id(event_id)
        if not event:
            return EVENT_NOT_FOUND
        result = marshal(event, event_fields)
        current_user = user_repository.get_by_id(g.current_user['id'])
        if not current_user.is_event_admin(event.id):
            result['venue_map_file_id'] = None
        return result, 200

    @auth_required
    def post(self):
        args = self.req_parser.parse_args()

        user_id = g.current_user["id"]
        current_user = user_repository.get_by_id(user_id)
        _, group_id, group_error = _resolve_event_group(args['organisation_id'])
        parent_present, parent_id, parent_error = _resolve_parent_event(
            None, EventType[args['event_type'].upper()], args['organisation_id'], current_user)
        if not current_user.is_admin:
            # Event creators must create the event in a group they create in, in their own organisation.
            if (group_error or group_id is None
                    or str(args['organisation_id']) != str(current_user.organisation_id)
                    or not current_user.is_event_creator(group_id)):
                return FORBIDDEN

        if event_repository.exists_by_key(args['key']):
            return EVENT_KEY_IN_USE

        venue_map_present, venue_map_file_id, venue_map_error = _resolve_venue_map_file_id()
        if venue_map_error:
            return venue_map_error

        timezone = args['timezone'] or 'UTC'
        if timezone not in pytz.all_timezones_set:
            return INVALID_TIMEZONE
        checkin_mode = args['checkin_mode'] or 'per_event'
        if checkin_mode not in ('per_event', 'daily'):
            return INVALID_CHECKIN_MODE

        if len(args['name']) == 0 or len(args['description']) == 0:
            return EVENT_MUST_CONTAIN_TRANSLATION
        
        if set(args['name']) != set(args['description']):
            return EVENT_TRANSLATION_MISMATCH

        organisation = db.session.query(Organisation).get(args['organisation_id'])
        languages = args['languages'] or _infer_languages(args['name'], organisation)
        if not _validate_languages(languages, organisation):
            return EVENT_INVALID_LANGUAGES
        if set(args['name']) != set(languages):
            return EVENT_TRANSLATION_LANGUAGES_MISMATCH

        if (not (args['end_date'] and
            args['application_open'] and
            args['application_close'] and
            args['review_open'] and
            args['review_close'] and
            args['selection_open'] and
            args['selection_close'] and
            args['offer_open'] and
            args['offer_close'] and
            args['registration_open'] and
            args['registration_close'])) and (EventType[args['event_type'].upper()] != EventType.JOURNAL):
            return EVENT_MUST_HAVE_DATES
        
        if group_error:
            return group_error
        if parent_error:
            return parent_error

        if EventType[args['event_type'].upper()] == EventType.JOURNAL:
            event = make_journal_event(
                args['name'],
                args['description'],
                args['start_date'],
                args['key'],
                args['organisation_id'],
                args['email_from'],
                args['url'],
                EventType[args['event_type'].upper()],
                args['travel_grant'],
                args['miniconf_url'],
                args['contact_email'],
                args['image'],
                timezone=timezone,
                checkin_mode=checkin_mode,
                languages=languages
            )

        else:
            event = Event(
                args['name'],
                args['description'],
                args['start_date'],
                args['end_date'],
                args['key'],
                args['organisation_id'],
                args['email_from'],
                args['url'],
                args['application_open'],
                args['application_close'],
                args['review_open'],
                args['review_close'],
                args['selection_open'],
                args['selection_close'],
                args['offer_open'],
                args['offer_close'],
                args['registration_open'],
                args['registration_close'],
                EventType[args['event_type'].upper()],
                args['travel_grant'],
                args['miniconf_url'],
                args['contact_email'],
                args['image'],
                timezone=timezone,
                checkin_mode=checkin_mode,
                languages=languages
            )

        event.event_group_id = group_id
        if parent_present:
            event.parent_event_id = parent_id
        if venue_map_present:
            event.venue_map_file_id = venue_map_file_id
        event.add_event_role('admin', user_id)
        event = event_repository.add(event)

        event = event_repository.get_by_id(event.id)
        return marshal(event, event_fields), 201

    @auth_required
    def put(self):
        args = self.req_parser.parse_args()

        if len(args['name']) == 0 or len(args['description']) == 0:
            return EVENT_MUST_CONTAIN_TRANSLATION
        
        if set(args['name']) != set(args['description']):
            return EVENT_TRANSLATION_MISMATCH

        event = event_repository.get_by_id(args['id'])
        if not event:
            return EVENT_NOT_FOUND

        if event_repository.exists_by_key(args['key']) and args['key'] != event.key:
            return EVENT_KEY_IN_USE

        user_id = g.current_user["id"]
        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_admin(event.id):
            return FORBIDDEN

        if args['languages'] is not None and list(args['languages']) != event.effective_languages:
            return EVENT_LANGUAGES_IMMUTABLE
        if set(args['name']) != set(event.effective_languages):
            return EVENT_TRANSLATION_LANGUAGES_MISMATCH

        timezone = args['timezone'] or 'UTC'
        if timezone not in pytz.all_timezones_set:
            return INVALID_TIMEZONE
        checkin_mode = args['checkin_mode'] or 'per_event'
        if checkin_mode not in ('per_event', 'daily'):
            return INVALID_CHECKIN_MODE

        if (not (args['end_date'] and
            args['application_open'] and
            args['application_close'] and
            args['review_open'] and
            args['review_close'] and
            args['selection_open'] and
            args['selection_close'] and
            args['offer_open'] and
            args['offer_close'] and
            args['registration_open'] and
            args['registration_close'])) and (EventType[args['event_type'].upper()] != EventType.JOURNAL):
            return EVENT_MUST_HAVE_DATES
        
        group_present, group_id, error = _resolve_event_group(args['organisation_id'])
        if error:
            return error

        new_event_type = EventType[args['event_type'].upper()]
        parent_present, parent_id, parent_error = _resolve_parent_event(
            event, new_event_type, args['organisation_id'], current_user)
        if parent_error:
            return parent_error
        if not parent_present:
            if event.parent_event_id is not None and new_event_type not in (EventType.CALL, EventType.AWARD):
                return PARENT_EVENT_INVALID('Remove the main event before changing the type.')
            if event.sub_events and new_event_type != EventType.EVENT:
                return PARENT_EVENT_INVALID('This event has calls or awards under it.')

        venue_map_present, venue_map_file_id, venue_map_error = _resolve_venue_map_file_id()
        if venue_map_error:
            return venue_map_error

        if EventType[args['event_type'].upper()] == EventType.JOURNAL:
            update_journal_event(
                event,
                args['name'],
                args['description'],
                args['start_date'],
                args['key'],
                args['organisation_id'],
                args['email_from'],
                args['url'],
                EventType[args['event_type'].upper()],
                args['travel_grant'],
                args['miniconf_url'],
                args['contact_email'],
                args['image'],
                timezone=timezone,
                checkin_mode=checkin_mode
            )
        else:
            event.update(
                args['name'],
                args['description'],
                args['start_date'],
                args['end_date'],
                args['key'],
                args['organisation_id'],
                args['email_from'],
                args['url'],
                args['application_open'],
                args['application_close'],
                args['review_open'],
                args['review_close'],
                args['selection_open'],
                args['selection_close'],
                args['offer_open'],
                args['offer_close'],
                args['registration_open'],
                args['registration_close'],
                EventType[args['event_type'].upper()],
                args['travel_grant'],
                args['miniconf_url'],
                args['contact_email'],
                args['image'],
                timezone=timezone,
                checkin_mode=checkin_mode
            )
        if group_present:
            event.event_group_id = group_id
        if parent_present:
            event.parent_event_id = parent_id
        if venue_map_present:
            event.venue_map_file_id = venue_map_file_id
        db.session.commit()

        event = event_repository.get_by_id(event.id)
        return marshal(event, event_fields), 200


class EventsAPI(restful.Resource):

    @auth_required
    def get(self):
        user_id = g.current_user["id"]
        language = request.args['language']

        upcoming_events = event_repository.get_upcoming_for_organisation(g.organisation.id)
        attended_events = event_repository.get_attended_by_user_for_organisation(g.organisation.id, user_id)

        returnEvents = []

        for event in itertools.chain(upcoming_events, attended_events):
            status = None if user_id == 0 else event_status.get_event_status(event.id, user_id)
            returnEvents.append(event_info(user_id, event, status, language))
        return returnEvents, 200


def _process_timeseries(timeseries):
    timeseries = [
            (d.strftime('%Y-%m-%d'), c) for (d, c) in timeseries
            if d is not None
        ]
    return timeseries

def _combine_timeseries(first_timeseries, second_timeseries):
    output = []
    i, j = 0, 0
    while i < len(first_timeseries) and j < len(second_timeseries):
        first_date, first_count = first_timeseries[i]
        second_date, second_count = second_timeseries[j]
        if first_date == second_date:
            output.append((first_date, first_count + second_count))
            i += 1
            j += 1
        if first_date < second_date:
            output.append((first_date, first_count))
            i += 1
        else:
            output.append((second_date, second_count))

    while i < len(first_timeseries):
        output.append(first_timeseries[i])
        i += 1

    while j < len(second_timeseries):
        output.append(second_timeseries[j])
        j += 1

    return output


class EventStatsAPI(EventsMixin, restful.Resource):

    @event_admin_required
    def get(self, event_id):
        event = event_repository.get_by_id(event_id)
        if not event:
            return EVENT_NOT_FOUND

        try:
            # New-system forms open and close through their own is_open flag
            # rather than the event's application/review/registration dates,
            # so the dashboard's open/closed badges come from the forms.
            form_statuses = None
            if event.uses_new_forms:
                application_form = form_system.get_application_form(event)
                review_form = form_system.get_active_review_form(event)
                registration_form = form_system.get_registration_form(event)
                form_statuses = {
                    stage: {'is_open': bool(form and form.is_open), 'is_opening': False}
                    for stage, form in (('application', application_form), ('review', review_form),
                                        ('registration', registration_form))
                }

                applications = form_stats.application_stats(application_form)
                num_responses = applications['total']
                num_submitted_respones = applications['submitted']
                num_withdrawn_responses = applications['withdrawn']
                submitted_response_timeseries = _process_timeseries(applications['submitted_timeseries'])

                reviews = form_stats.review_stats(review_form)
                required_reviews = reviews['required']
                reviews_completed = reviews['completed']
                reviews_incomplete = reviews['incomplete']
                reviews_unallocated = reviews['unallocated']
                reviews_timeseries = _process_timeseries(reviews['timeseries'])
            else:
                num_responses = response_repository.get_total_count_by_event(event_id)
                num_submitted_respones = response_repository.get_submitted_count_by_event(event_id)
                num_withdrawn_responses = response_repository.get_withdrawn_count_by_event(event_id)
                submitted_response_timeseries = _process_timeseries(response_repository.get_submitted_timeseries_by_event(event_id))

                review_config = review_config_repository.get_configuration_for_event(event_id)
                required_reviews = 1 if review_config is None else review_config.num_reviews_required
                reviews_completed = review_repository.get_count_reviews_completed_for_event(event_id)
                reviews_incomplete = review_repository.get_count_reviews_incomplete_for_event(event_id)
                reviews_unallocated = review_repository.count_unassigned_reviews(event_id, required_reviews)
                reviews_timeseries = _process_timeseries(review_repository.get_review_complete_timeseries_by_event(event_id))

            offers_allocated = offer_repository.count_offers_allocated(event_id)
            offers_accepted = offer_repository.count_offers_accepted(event_id)
            offers_confirmed = offer_repository.count_offers_confirmed(event_id)
            offers_paid = offer_repository.count_offers_confirmed_and_paid(event_id)
            offers_rejected = offer_repository.count_offers_rejected(event_id)
            offers_timeseries = _process_timeseries(offer_repository.timeseries_offers_accepted(event_id))

            if event.uses_new_forms:
                registrations = form_stats.registration_stats(event_id, registration_form)
                num_registrations = registrations['registrations']
                num_guests = registrations['guests']
                num_registered_guests = registrations['registered_guests']
            else:
                num_registrations = registration_repository.count_registrations(event_id)
                num_guests = guest_registration_repository.count_guests(event_id)
                num_registered_guests = guest_registration_repository.count_registered_guests(event_id)

            # Event app usage: the attendee pool is everyone who accepted an offer or
            # was invited as a guest; confirmed attendees are the subset who have
            # actually confirmed via Attendance. Both are used to scope the
            # notification opt-in numbers below.
            attendee_user_ids = set(AttendanceRepository.get_all_guest_user_ids_for_event(event_id))
            attendee_pool_size = len(attendee_user_ids)
            confirmed_attendee_user_ids = {u.id for u in AttendanceRepository.get_confirmed_attendee_users(event_id)}
            num_confirmed_attendees = len(confirmed_attendee_user_ids)

            num_app_installs = EngagementRepository.count_distinct_users(event_id, 'app_installed')
            num_notifications_enabled_people = len(PushSubscriptionRepository.subscribed_user_ids(attendee_user_ids))
            num_notifications_enabled_attendees = len(
                PushSubscriptionRepository.subscribed_user_ids(confirmed_attendee_user_ids))

            num_indemnity_signed = AttendanceRepository.count_indemnity_signed(event_id)

            is_daily_checkin = event.is_daily_checkin
            num_checked_in = len(CheckinRepository.checked_in_user_ids(event_id))
            checkin_by_day = (
                [{'day': day.isoformat(), 'count': count} for day, count in CheckinRepository.count_by_day(event_id)]
                if is_daily_checkin else None
            )

            discussion_threads = DiscussionRepository.count_threads_for_event(event_id)
            discussion_replies = DiscussionRepository.count_replies_for_event(event_id)
            discussion_participants = DiscussionRepository.count_active_participants_for_event(event_id)

            announcements_sent = AnnouncementRepository.count_sent(event_id)
            announcements_delivered = AnnouncementRepository.count_delivered_for_event(event_id)
            announcements_opened = AnnouncementRepository.count_opened_for_event(event_id)

            return {
                'num_responses': num_responses,
                'num_submitted_responses': num_submitted_respones,
                'num_withdrawn_responses': num_withdrawn_responses,
                'submitted_timeseries': submitted_response_timeseries,
                'reviews_completed': reviews_completed,
                'review_incomplete': reviews_incomplete,
                'reviews_unallocated': reviews_unallocated,
                'reviews_complete_timeseries': reviews_timeseries,
                'offers_allocated': offers_allocated,
                'offers_accepted': offers_accepted,
                'offers_confirmed': offers_confirmed,
                'offers_paid': offers_paid,
                'offers_rejected': offers_rejected,
                'offers_accepted_timeseries': offers_timeseries,
                'num_registrations': num_registrations,
                'num_guests': num_guests,
                'num_registered_guests': num_registered_guests,
                # 'registration_timeseries': registration_timeseries
                'attendee_pool_size': attendee_pool_size,
                'num_confirmed_attendees': num_confirmed_attendees,
                'num_app_installs': num_app_installs,
                'num_notifications_enabled_people': num_notifications_enabled_people,
                'num_notifications_enabled_attendees': num_notifications_enabled_attendees,
                'num_indemnity_signed': num_indemnity_signed,
                'is_daily_checkin': is_daily_checkin,
                'num_checked_in': num_checked_in,
                'checkin_by_day': checkin_by_day,
                'discussion_threads': discussion_threads,
                'discussion_replies': discussion_replies,
                'discussion_participants': discussion_participants,
                'announcements_sent': announcements_sent,
                'announcements_delivered': announcements_delivered,
                'announcements_opened': announcements_opened,
                'form_statuses': form_statuses,
            }, 200

        except SQLAlchemyError as e:
            LOGGER.error("Database error encountered: {}".format(e))
            return DB_NOT_AVAILABLE
        except Exception:
            LOGGER.error("Encountered unknown error: {}".format(
                traceback.format_exc()))
            return EVENT_STATS_NOT_AVAILABLE


class EventsByKeyAPI(EventsKeyMixin, restful.Resource):

    @auth_required
    def get(self):
        args = self.req_parser.parse_args()

        user_id = g.current_user['id']
        language = args['language']

        event = event_repository.get_by_key(args['event_key'])
        if not event:
            return EVENT_WITH_KEY_NOT_FOUND

        info = event_info(
            g.current_user['id'], 
            event, 
            event_status.get_event_status(event.id, user_id),
            language)
        current_user = user_repository.get_by_id(user_id)
        can_see_venue_map = (
            current_user.is_event_admin(event.id) or
            AttendanceRepository.is_confirmed_guest(event.id, user_id))
        info['venue_map_file_id'] = event.venue_map_file_id if can_see_venue_map else None
        info['sub_events'] = [
            event_info(user_id, child, event_status.get_event_status(child.id, user_id), language)
            for child in _upcoming_sub_events(event)
        ]
        return info, 200


class EventParentOptionsAPI(restful.Resource):

    @auth_required
    def get(self):
        user_id = g.current_user['id']
        language = request.args['language']
        current_user = user_repository.get_by_id(user_id)

        candidates = (db.session.query(Event)
                      .filter(Event.organisation_id == g.organisation.id,
                              Event.event_type == EventType.EVENT,
                              Event.parent_event_id.is_(None))
                      .order_by(Event.start_date.desc())
                      .all())
        return [
            {
                'id': event.id,
                'key': event.key,
                'name': event.get_name(event.resolve_language(language)),
                'start_date': event.start_date.isoformat()
            }
            for event in candidates
            if current_user.is_event_admin(event.id)
        ], 200


class NotSubmittedReminderAPI(EventsMixin, restful.Resource):

    @auth_required
    def post(self):
        args = self.req_parser.parse_args()
        event_id = args['event_id']
        user_id = g.current_user['id']

        event = db.session.query(Event).get(event_id)
        if not event:
            return EVENT_NOT_FOUND

        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_admin(event_id):
            return FORBIDDEN

        users = user_repository.get_all_with_unsubmitted_response_for(event.id)
        queue_emails('application-not-submitted', [(user, {}) for user in users], event=event,
                     source=('reminder', event.id))
        db.session.commit()

        return {'unsubmitted_responses': len(users)}, 201


class NotStartedReminderAPI(EventsMixin, restful.Resource):

    @auth_required
    def post(self):
        args = self.req_parser.parse_args()
        event_id = args['event_id']
        user_id = g.current_user['id']

        event = db.session.query(Event).get(event_id)
        if not event:
            return EVENT_NOT_FOUND

        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_admin(event_id):
            return FORBIDDEN

        users = user_repository.get_all_without_response_for(event)
        queue_emails('application-not-started', [(user, {}) for user in users], event=event,
                     source=('reminder', event.id))
        db.session.commit()

        return {'not_started_responses': len(users)}, 201

event_fee_fields = {
    'id': fields.Integer,
    'event_id': fields.Integer,
    'name': fields.String,
    'description': fields.String,
    'iso_currency_code': fields.String,
    'amount': fields.Float,
    'is_active': fields.Boolean,
    'created_by_user_id': fields.Integer,
    'created_by': fields.String(attribute="created_by.full_name"),
    'created_at': fields.DateTime(dt_format='iso8601'),
    'updated_by_user_id': fields.Integer(default=None),
    'updated_by': fields.String(attribute='updated_by.full_name'),
    'updated_at': fields.DateTime(dt_format='iso8601')
}

class EventFeeAPI(EventFeeMixin, restful.Resource):
    @auth_required
    @marshal_with(event_fee_fields)
    def get(self):
        args = self.get_parser.parse_args()
        event_id = args['event_id']
        user_id = g.current_user['id']

        event = event_repository.get_by_id(event_id)
        if not event:
            return EVENT_NOT_FOUND

        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_treasurer(event_id):
            return FORBIDDEN
        
        return event.event_fees, 200

    @auth_required
    @marshal_with(event_fee_fields)
    def post(self):
        args = self.post_parser.parse_args()
        event_id = args['event_id']
        user_id = g.current_user['id']

        event = event_repository.get_by_id(event_id)
        if not event:
            return EVENT_NOT_FOUND

        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_treasurer(event_id):
            return FORBIDDEN

        if not event.organisation.can_accept_payments():
            return STRIPE_SETUP_INCOMPLETE
        
        event_fee = event.add_event_fee(
            args['name'],
            args['amount'],
            user_id,
            args['description']
        )
        event_repository.save()
        return event_fee, 201
    
    @auth_required
    @marshal_with(event_fee_fields)
    def delete(self):
        args = self.delete_parser.parse_args()
        event_id = args['event_id']
        event_fee_id = args['event_fee_id']
        user_id = g.current_user['id']

        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_treasurer(event_id):
            return FORBIDDEN

        event_fee = event_repository.get_event_fee(event_id, event_fee_id)
        if not event_fee:
            return EVENT_FEE_NOT_FOUND
        
        event_fee.deactivate(user_id)
        event_repository.save()

        return event_fee, 200

event_role_fields = {
    'id': fields.Integer,
    'event_id': fields.Integer,
    'role': fields.String,
    'user_id': fields.Integer,
    'user': fields.String(attribute='user.full_name')
}

class EventRoleAPI(EventRoleMixin, restful.Resource):
    @event_admin_required
    def get(self, event_id):
        event = event_repository.get_by_id(event_id)
        if not event:
            return EVENT_NOT_FOUND
        
        return marshal(event.event_roles, event_role_fields), 200

    @event_admin_required
    def post(self, event_id):
        args = self.post_parser.parse_args()
        event_id = args['event_id']
        role = args['role']
        email = args['email']

        event = event_repository.get_by_id(event_id)
        if not event:
            return EVENT_NOT_FOUND

        user = user_repository.get_by_email(email, event.organisation_id)
        if not user:
            return USER_NOT_FOUND

        if not event.add_event_role(role, user.id):
            return EVENT_ROLE_ALREADY_EXISTS
        event_repository.save()
        return marshal(event.event_roles, event_role_fields), 200

    @event_admin_required
    def delete(self, event_id):
        args = self.delete_parser.parse_args()
        event_role_id = args['event_role_id']
        
        removed = event_repository.remove_event_role(event_role_id)
        if not removed:
            return EVENT_ROLE_NOT_FOUND
        
        return {}, 200


event_resource_link_fields = {
    'id': fields.Integer,
    'event_id': fields.Integer,
    'title': fields.String,
    'title_en': fields.String,
    'title_fr': fields.String,
    'url': fields.String,
    'category': fields.String,
    'icon': fields.String,
    'sort_order': fields.Integer,
}


def _resource_link_titles(event, args):
    """The link's per-language titles, keeping only the event's languages, or None
    when the event's primary language has no title."""
    titles = {}
    for language in ('en', 'fr'):
        title = (args.get('title_' + language) or '').strip()
        titles[language] = title if title and event.supports_language(language) else None
    if event.primary_language in titles and not titles[event.primary_language]:
        return None
    return titles


class EventResourceLinkAPI(restful.Resource):

    resource_get_parser = reqparse.RequestParser()
    resource_get_parser.add_argument('event_id', type=int, required=True, location='args')
    resource_get_parser.add_argument('language', type=str, required=False, location='args')

    resource_post_parser = reqparse.RequestParser()
    resource_post_parser.add_argument('event_id', type=int, required=True)
    resource_post_parser.add_argument('title_en', type=str, required=False)
    resource_post_parser.add_argument('title_fr', type=str, required=False)
    resource_post_parser.add_argument('url', type=str, required=True)
    resource_post_parser.add_argument('category', type=str, required=False)
    resource_post_parser.add_argument('icon', type=str, required=False)
    resource_post_parser.add_argument('sort_order', type=int, required=False)

    resource_put_parser = reqparse.RequestParser()
    resource_put_parser.add_argument('id', type=int, required=True)
    resource_put_parser.add_argument('event_id', type=int, required=True)
    resource_put_parser.add_argument('title_en', type=str, required=False)
    resource_put_parser.add_argument('title_fr', type=str, required=False)
    resource_put_parser.add_argument('url', type=str, required=True)
    resource_put_parser.add_argument('category', type=str, required=False)
    resource_put_parser.add_argument('icon', type=str, required=False)
    resource_put_parser.add_argument('sort_order', type=int, required=False)

    resource_delete_parser = reqparse.RequestParser()
    resource_delete_parser.add_argument('id', type=int, required=True, location='args')
    resource_delete_parser.add_argument('event_id', type=int, required=True, location='args')

    @auth_optional
    def get(self):
        args = self.resource_get_parser.parse_args()
        event = event_repository.get_by_id(args['event_id'])
        if not event:
            return EVENT_NOT_FOUND
        language = event.resolve_language(args['language'])
        links = db.session.query(EventResourceLink).filter_by(
            event_id=args['event_id']
        ).order_by(EventResourceLink.sort_order).all()
        result = []
        for link in links:
            result.append({
                'id': link.id,
                'event_id': link.event_id,
                'title': link.get_title(language),
                'title_en': link.title_en,
                'title_fr': link.title_fr,
                'url': link.url,
                'category': link.category,
                'icon': link.icon,
                'sort_order': link.sort_order,
            })
        return result, 200

    @auth_required
    def post(self):
        args = self.resource_post_parser.parse_args()
        user_id = g.current_user['id']
        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_admin(args['event_id']):
            return FORBIDDEN
        event = event_repository.get_by_id(args['event_id'])
        if not event:
            return EVENT_NOT_FOUND
        titles = _resource_link_titles(event, args)
        if titles is None:
            return EVENT_RESOURCE_LINK_TITLE_REQUIRED
        link = EventResourceLink(
            event_id=args['event_id'],
            title_en=titles['en'],
            url=args['url'],
            title_fr=titles['fr'],
            category=args['category'],
            icon=args['icon'],
            sort_order=args['sort_order'] or 0
        )
        db.session.add(link)
        db.session.commit()
        return {
            'id': link.id,
            'event_id': link.event_id,
            'title': link.get_title(link.event.primary_language),
            'title_en': link.title_en,
            'title_fr': link.title_fr,
            'url': link.url,
            'category': link.category,
            'icon': link.icon,
            'sort_order': link.sort_order,
        }, 201

    @auth_required
    def put(self):
        args = self.resource_put_parser.parse_args()
        user_id = g.current_user['id']
        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_admin(args['event_id']):
            return FORBIDDEN
        link = db.session.query(EventResourceLink).filter_by(
            id=args['id'], event_id=args['event_id']
        ).first()
        if not link:
            return EVENT_RESOURCE_LINK_NOT_FOUND
        titles = _resource_link_titles(link.event, args)
        if titles is None:
            return EVENT_RESOURCE_LINK_TITLE_REQUIRED
        link.title_en = titles['en']
        link.title_fr = titles['fr']
        link.url = args['url']
        link.category = args['category']
        link.icon = args['icon']
        link.sort_order = args['sort_order'] if args['sort_order'] is not None else link.sort_order
        db.session.commit()
        return {
            'id': link.id,
            'event_id': link.event_id,
            'title': link.get_title(link.event.primary_language),
            'title_en': link.title_en,
            'title_fr': link.title_fr,
            'url': link.url,
            'category': link.category,
            'icon': link.icon,
            'sort_order': link.sort_order,
        }, 200

    @auth_required
    def delete(self):
        args = self.resource_delete_parser.parse_args()
        user_id = g.current_user['id']
        current_user = user_repository.get_by_id(user_id)
        if not current_user.is_event_admin(args['event_id']):
            return FORBIDDEN
        link = db.session.query(EventResourceLink).filter_by(
            id=args['id'], event_id=args['event_id']
        ).first()
        if not link:
            return EVENT_RESOURCE_LINK_NOT_FOUND
        db.session.delete(link)
        db.session.commit()
        return {}, 200
