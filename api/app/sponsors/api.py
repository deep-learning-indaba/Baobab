from urllib.parse import urlparse

from flask import g, request
import flask_restful as restful

from app.attendance.repository import AttendanceRepository as attendance_repository
from app.events.models import Event
from app.organisers.models import localised
from app.sponsors import repository as sponsor_repository
from app.sponsors.models import (Sponsor, SponsorDocument, SponsorDocumentType, SponsorSocialLink, SponsorStatus,
                                 SocialPlatform, SponsorTier)
from app.users.repository import UserRepository as user_repository
from app.utils import errors
from app.utils.auth import get_user_from_request
from app.utils.file_validation import validate_file_id

NAME_MAX_LENGTH = 200
BOOTH_MAX_LENGTH = 20
TAGLINE_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 10000
URL_MAX_LENGTH = 500
FILENAME_MAX_LENGTH = 255
CATEGORY_NAME_MAX_LENGTH = 100
MAX_SOCIAL_LINKS = 10
MAX_DOCUMENTS = 20

IMAGE_TYPES = ('image/png', 'image/jpeg', 'image/webp', 'image/gif')
DOCUMENT_TYPES = IMAGE_TYPES + (
    'application/pdf',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
)

# Keys only an event admin may send. A representative sending any of them is refused, even unchanged.
ADMIN_ONLY_FIELDS = ('name', 'tier', 'status', 'booth_number')
CONTENT_FIELDS = ('tagline', 'description', 'website', 'logo_file_id', 'banner_file_id', 'category_ids',
                  'social_links', 'documents')


class Access:
    """What the caller may do for one event (and, optionally, one sponsor)."""

    def __init__(self, user, event, sponsor=None):
        self.user = user
        self.event = event
        self.is_admin = user.is_event_admin(event.id)
        self.is_rep = user.is_sponsor_rep(event.id)
        self.is_guest = attendance_repository.is_confirmed_guest(event.id, user.id)
        self.is_viewer = self.is_admin or self.is_rep or self.is_guest
        self.sponsor = sponsor

    @property
    def is_rep_of_sponsor(self):
        return self.sponsor is not None and self.user.is_sponsor_rep(self.event.id, self.sponsor.id)

    @property
    def can_edit(self):
        return self.is_admin or self.is_rep_of_sponsor

    @property
    def can_view_sponsor(self):
        if not self.is_viewer:
            return False
        return self.sponsor.status == SponsorStatus.PUBLISHED or self.can_edit

    @property
    def editable_fields(self):
        if self.is_admin:
            return list(ADMIN_ONLY_FIELDS + CONTENT_FIELDS)
        return list(CONTENT_FIELDS)


def _access(event_id=None, sponsor_id=None):
    """Returns (Access, None), or (None, error response). Checks, in order: logged in, the event
    (or the sponsor's event) is in the caller's organisation and the caller belongs to it, the sponsor
    exists. Whether the caller may see or change it is left to the endpoint."""
    user = get_user_from_request()
    if not user:
        return None, errors.UNAUTHORIZED

    sponsor = None
    if sponsor_id is not None:
        sponsor = sponsor_repository.get_by_id(sponsor_id)
        if sponsor is None:
            return None, errors.SPONSOR_NOT_FOUND
        event_id = sponsor.event_id

    event = Event.query.filter_by(id=event_id, organisation_id=g.organisation.id).first()
    if event is None:
        return None, errors.SPONSOR_NOT_FOUND if sponsor_id is not None else errors.EVENT_NOT_FOUND

    user_info = user_repository.get_by_id(user['id'])
    if not user_info or user_info.organisation_id != event.organisation_id:
        return None, errors.FORBIDDEN

    g.current_user = user
    return Access(user_info, event, sponsor), None


def _language(event):
    return request.args.get('language') or event.primary_language


def _flag(name):
    return (request.args.get(name) or '').lower() in ('true', '1')


def _tag_name(tag, language, primary):
    return localised({t.language: t.name for t in tag.translations}, language, primary)


def _category_json(tag, language, primary):
    return {'id': tag.id, 'name': _tag_name(tag, language, primary)}


def _active_categories(sponsor):
    return sorted((t for t in sponsor.categories if t.active), key=lambda t: t.id)


def _card_json(sponsor, event, language):
    primary = event.primary_language
    return {
        'id': sponsor.id,
        'name': sponsor.name,
        'tier': sponsor.tier,
        'status': sponsor.status,
        'tagline': localised(sponsor.tagline, language, primary),
        'logo_file_id': sponsor.logo_file_id,
        'booth_number': sponsor.booth_number,
        'categories': [_category_json(t, language, primary) for t in _active_categories(sponsor)],
    }


def _document_json(document, event, language, edit):
    primary = event.primary_language
    if edit:
        title, description = document.title or {}, document.description or {}
    else:
        title = localised(document.title, language, primary)
        description = localised(document.description, language, primary) or None
    return {
        'id': document.id,
        'title': title,
        'description': description,
        'doc_type': document.doc_type,
        'file_id': document.file_id,
        'filename': document.filename,
        'url': document.url,
    }


def _full_json(sponsor, access, language, edit=False):
    event = access.event
    primary = event.primary_language
    data = _card_json(sponsor, event, language)
    if edit:
        data['tagline'] = sponsor.tagline or {}
        del data['categories']
        data['category_ids'] = [t.id for t in _active_categories(sponsor)]
        data['description'] = sponsor.description or {}
    else:
        data['description'] = localised(sponsor.description, language, primary)
    data.update({
        'website': sponsor.website,
        'banner_file_id': sponsor.banner_file_id,
        'social_links': [{'platform': link.platform, 'url': link.url} for link in sponsor.social_links],
        'documents': [_document_json(d, event, language, edit) for d in sponsor.documents],
        'can_edit': access.can_edit,
        'editable_fields': access.editable_fields,
    })
    if edit and access.is_admin:
        data['representatives'] = [
            {'event_role_id': role.id, 'user_id': user.id, 'name': '{} {}'.format(user.firstname, user.lastname),
             'email': user.email}
            for role, user in sponsor_repository.representatives(sponsor.id)]
    return data


# Validation. Each helper returns (clean value, None) or (None, error response).

def _clean_texts(value, event, field, max_length, primary_required=False, **params):
    """A {language: text} dict. Languages the event doesn't use are dropped and blank texts removed."""
    if not isinstance(value, dict):
        return None, errors.SPONSOR_INVALID('not_texts', 'The {} must be an object of texts by language.'.format(field),
                                            field=field, **params)
    languages = event.effective_languages
    cleaned = {}
    for code, text in value.items():
        if code not in languages:
            continue
        if text is None:
            text = ''
        if not isinstance(text, str):
            return None, errors.SPONSOR_INVALID('not_text', 'The {} must be text.'.format(field), field=field,
                                                language=code, **params)
        text = text.strip()
        if len(text) > max_length:
            return None, errors.SPONSOR_INVALID(
                'too_long', 'The {} can be at most {} characters.'.format(field, max_length), field=field,
                max=max_length, language=code, **params)
        if text:
            cleaned[code] = text
    if primary_required and event.primary_language not in cleaned:
        return None, errors.SPONSOR_INVALID(
            'required', 'A {} in the primary language is required.'.format(field), field=field, **params)
    return cleaned, None


def _clean_url(value, field, **params):
    """A http(s) URL with a host, at most URL_MAX_LENGTH long. Anything else, such as a
    javascript: URL, is refused because it would run when a visitor clicked the link."""
    if not isinstance(value, str):
        return None, errors.SPONSOR_INVALID('not_text', 'The {} must be text.'.format(field), field=field, **params)
    value = value.strip()
    if len(value) > URL_MAX_LENGTH:
        return None, errors.SPONSOR_INVALID('too_long', 'The {} can be at most {} characters.'.format(
            field, URL_MAX_LENGTH), field=field, max=URL_MAX_LENGTH, **params)
    try:
        parsed = urlparse(value)
        scheme, host = parsed.scheme.lower(), parsed.hostname
    except ValueError:
        scheme, host = None, None
    if scheme not in ('http', 'https') or not host or any(c.isspace() for c in value):
        return None, errors.SPONSOR_INVALID('invalid_url', 'The {} must be a http or https address.'.format(field),
                                            field=field, **params)
    return value, None


def _clean_file_id(value, allowed_types, field, **params):
    error = validate_file_id(value, allowed_types)
    if error:
        return None, errors.SPONSOR_INVALID_FILE(error, field, **params)
    return value, None


def _clean_choice(value, choices, field, **params):
    if value not in choices:
        return None, errors.SPONSOR_INVALID('invalid_choice', 'The {} is not one of: {}.'.format(
            field, ', '.join(choices)), field=field, **params)
    return value, None


def _clean_social_links(value):
    field = 'social_links'
    if not isinstance(value, list):
        return None, errors.SPONSOR_INVALID('not_list', 'The social links must be a list.', field=field)
    if len(value) > MAX_SOCIAL_LINKS:
        return None, errors.SPONSOR_INVALID('too_many', 'At most {} social links are allowed.'.format(
            MAX_SOCIAL_LINKS), field=field, max=MAX_SOCIAL_LINKS)
    cleaned = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            return None, errors.SPONSOR_INVALID('not_object', 'Each social link must be an object.',
                                                field=field, index=index)
        platform, error = _clean_choice(item.get('platform'), SocialPlatform.ALL, field, index=index)
        if error:
            return None, error
        url, error = _clean_url(item.get('url'), field, index=index)
        if error:
            return None, error
        cleaned.append(SponsorSocialLink(platform=platform, url=url, sort_order=index))
    return cleaned, None


def _clean_documents(value, event):
    field = 'documents'
    if not isinstance(value, list):
        return None, errors.SPONSOR_INVALID('not_list', 'The documents must be a list.', field=field)
    if len(value) > MAX_DOCUMENTS:
        return None, errors.SPONSOR_INVALID('too_many', 'At most {} documents are allowed.'.format(MAX_DOCUMENTS),
                                            field=field, max=MAX_DOCUMENTS)
    cleaned = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            return None, errors.SPONSOR_INVALID('not_object', 'Each document must be an object.',
                                                field=field, index=index)
        title, error = _clean_texts(item.get('title'), event, field, NAME_MAX_LENGTH, primary_required=True,
                                    index=index)
        if error:
            return None, error
        description = None
        if item.get('description') is not None:
            description, error = _clean_texts(item['description'], event, field, DESCRIPTION_MAX_LENGTH,
                                              index=index)
            if error:
                return None, error
        doc_type, error = _clean_choice(item.get('doc_type'), SponsorDocumentType.ALL, field, index=index)
        if error:
            return None, error

        file_id, url = item.get('file_id') or None, item.get('url') or None
        if (file_id is None) == (url is None):
            return None, errors.SPONSOR_INVALID(
                'file_or_url', 'A document needs either an uploaded file or a link, not both or neither.',
                field=field, index=index)
        filename = None
        if file_id is not None:
            file_id, error = _clean_file_id(file_id, DOCUMENT_TYPES, field, index=index)
            if error:
                return None, error
            filename = item.get('filename')
            if filename is not None:
                if not isinstance(filename, str) or len(filename) > FILENAME_MAX_LENGTH:
                    return None, errors.SPONSOR_INVALID(
                        'invalid_filename', 'The filename must be text of at most {} characters.'.format(
                            FILENAME_MAX_LENGTH), field=field, index=index)
                filename = filename.strip() or None
        else:
            url, error = _clean_url(url, field, index=index)
            if error:
                return None, error
        cleaned.append(SponsorDocument(title=title, description=description or None, doc_type=doc_type,
                                       file_id=file_id, filename=filename, url=url, sort_order=index))
    return cleaned, None


def _clean_categories(value, event):
    if (not isinstance(value, list) or any(not isinstance(i, int) or isinstance(i, bool) for i in value)):
        return None, errors.SPONSOR_INVALID('not_list', 'The categories must be a list of ids.',
                                            field='category_ids')
    ids = list(dict.fromkeys(value))
    tags = sponsor_repository.categories_by_ids(event.id, ids)
    if len(tags) != len(ids):
        return None, errors.SPONSOR_CATEGORY_INVALID
    by_id = {t.id: t for t in tags}
    return [by_id[i] for i in ids], None


def _clean_body(body, event, creating, is_admin):
    """Validates every key present in `body`. Returns ({attribute: value}, None) or (None, error response).
    Nothing is written, so a failure leaves the sponsor untouched."""
    if not isinstance(body, dict):
        return None, errors.SPONSOR_INVALID('invalid_body', 'The request body must be a JSON object.')

    if not is_admin and any(key in body for key in ADMIN_ONLY_FIELDS):
        return None, errors.SPONSOR_FIELD_FORBIDDEN

    if creating:
        for key in ('name', 'tier'):
            if body.get(key) in (None, ''):
                return None, errors.SPONSOR_INVALID('required', 'The {} is required.'.format(key), field=key)

    values = {}
    if 'name' in body:
        name = body['name']
        if not isinstance(name, str) or not name.strip():
            return None, errors.SPONSOR_INVALID('required', 'The name is required.', field='name')
        if len(name.strip()) > NAME_MAX_LENGTH:
            return None, errors.SPONSOR_INVALID('too_long', 'The name can be at most {} characters.'.format(
                NAME_MAX_LENGTH), field='name', max=NAME_MAX_LENGTH)
        values['name'] = name.strip()
    if 'tier' in body:
        values['tier'], error = _clean_choice(body['tier'], SponsorTier.ORDERED, 'tier')
        if error:
            return None, error
    if 'status' in body:
        values['status'], error = _clean_choice(body['status'], (SponsorStatus.DRAFT, SponsorStatus.PUBLISHED),
                                                'status')
        if error:
            return None, error
    if 'booth_number' in body:
        booth = body['booth_number']
        if booth is not None and not isinstance(booth, str):
            return None, errors.SPONSOR_INVALID('not_text', 'The booth number must be text.', field='booth_number')
        booth = (booth or '').strip() or None
        if booth and len(booth) > BOOTH_MAX_LENGTH:
            return None, errors.SPONSOR_INVALID('too_long', 'The booth number can be at most {} characters.'.format(
                BOOTH_MAX_LENGTH), field='booth_number', max=BOOTH_MAX_LENGTH)
        values['booth_number'] = booth
    for key, max_length in (('tagline', TAGLINE_MAX_LENGTH), ('description', DESCRIPTION_MAX_LENGTH)):
        if key in body:
            if body[key] is None:
                values[key] = None
                continue
            texts, error = _clean_texts(body[key], event, key, max_length)
            if error:
                return None, error
            values[key] = texts or None
    if 'website' in body:
        if body['website'] in (None, ''):
            values['website'] = None
        else:
            values['website'], error = _clean_url(body['website'], 'website')
            if error:
                return None, error
    for key, types in (('logo_file_id', IMAGE_TYPES), ('banner_file_id', IMAGE_TYPES)):
        if key in body:
            if body[key] in (None, ''):
                values[key] = None
            else:
                values[key], error = _clean_file_id(body[key], types, key)
                if error:
                    return None, error
    if 'category_ids' in body:
        values['categories'], error = _clean_categories(body['category_ids'], event)
        if error:
            return None, error
    if 'social_links' in body:
        values['social_links'], error = _clean_social_links(body['social_links'])
        if error:
            return None, error
    if 'documents' in body:
        values['documents'], error = _clean_documents(body['documents'], event)
        if error:
            return None, error
    return values, None


def _apply(sponsor, values):
    for key, value in values.items():
        setattr(sponsor, key, value)


def _sort_key(sponsor):
    return SponsorTier.ORDERED.index(sponsor.tier) if sponsor.tier in SponsorTier.ORDERED else len(
        SponsorTier.ORDERED), sponsor.name.lower()


class SponsorListAPI(restful.Resource):

    def get(self, event_id):
        access, error = _access(event_id=event_id)
        if error:
            return error
        if not access.is_viewer:
            return errors.FORBIDDEN
        include_drafts = _flag('include_drafts')
        if include_drafts and not access.is_admin:
            return errors.FORBIDDEN

        language = _language(access.event)
        sponsors = sorted(sponsor_repository.list_for_event(event_id, include_drafts), key=_sort_key)
        cards = [_card_json(s, access.event, language) for s in sponsors]
        if include_drafts:
            counts = sponsor_repository.representative_counts(event_id)
            for card in cards:
                card['representative_count'] = counts.get(card['id'], 0)
        return cards

    def post(self, event_id):
        access, error = _access(event_id=event_id)
        if error:
            return error
        if not access.is_admin:
            return errors.FORBIDDEN

        values, error = _clean_body(request.get_json(silent=True), access.event, True, True)
        if error:
            return error
        sponsor = Sponsor(event_id=event_id, status=SponsorStatus.DRAFT)
        _apply(sponsor, values)
        sponsor_repository.save(sponsor)
        access.sponsor = sponsor
        return _full_json(sponsor, access, _language(access.event)), 201


class SponsorAPI(restful.Resource):

    def get(self, sponsor_id):
        access, error = _access(sponsor_id=sponsor_id)
        if error:
            return error
        if not access.is_viewer:
            return errors.FORBIDDEN
        if not access.can_view_sponsor:
            return errors.SPONSOR_NOT_FOUND
        edit = _flag('edit')
        if edit and not access.can_edit:
            return errors.FORBIDDEN
        return _full_json(access.sponsor, access, _language(access.event), edit=edit)

    def put(self, sponsor_id):
        access, error = _access(sponsor_id=sponsor_id)
        if error:
            return error
        if not access.is_viewer:
            return errors.FORBIDDEN
        if not access.can_view_sponsor:
            return errors.SPONSOR_NOT_FOUND
        if not access.can_edit:
            return errors.FORBIDDEN

        values, error = _clean_body(request.get_json(silent=True), access.event, False, access.is_admin)
        if error:
            return error
        _apply(access.sponsor, values)
        sponsor_repository.save(access.sponsor)
        return _full_json(access.sponsor, access, _language(access.event))

    def delete(self, sponsor_id):
        access, error = _access(sponsor_id=sponsor_id)
        if error:
            return error
        if not access.is_viewer:
            return errors.FORBIDDEN
        if not access.can_view_sponsor:
            return errors.SPONSOR_NOT_FOUND
        if not access.is_admin:
            return errors.FORBIDDEN
        sponsor_repository.delete(access.sponsor)
        return '', 204


class SponsorCategoryListAPI(restful.Resource):

    def get(self, event_id):
        access, error = _access(event_id=event_id)
        if error:
            return error
        if not access.is_viewer:
            return errors.FORBIDDEN

        language, primary = _language(access.event), access.event.primary_language
        categories = [_category_json(t, language, primary) for t in sponsor_repository.active_categories(event_id)]
        return sorted(categories, key=lambda c: (c['name'].lower(), c['id']))

    def post(self, event_id):
        access, error = _access(event_id=event_id)
        if error:
            return error
        if not access.is_admin:
            return errors.FORBIDDEN

        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return errors.SPONSOR_INVALID('invalid_body', 'The request body must be a JSON object.')
        names, error = _clean_texts(body.get('name'), access.event, 'name', CATEGORY_NAME_MAX_LENGTH,
                                    primary_required=True)
        if error:
            return error
        tag = sponsor_repository.add_category(event_id, names)
        return _category_json(tag, _language(access.event), access.event.primary_language), 201
