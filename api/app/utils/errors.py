# Define custom error messages here

EMAIL_IN_USE = ({'message': 'An account with this email address already exists. Please log in or reset your password.'}, 409)
UNAUTHORIZED = (
    {'message': 'Authentication is required to access this resource', 'type': 'UNAUTHORIZED'}, 401)
BAD_CREDENTIALS = (
    {'message': 'Incorrect username or password', 'type': 'BAD_CREDENTIALS'}, 401)
FORBIDDEN = ({'message': 'Access to this resource is forbidden'}, 403)
RESET_PASSWORD_CODE_NOT_VALID = (
    {'message': 'Valid code is required to reset a password'}, 418)
TOO_MANY_REQUESTS = ({'message': 'Too many requests'}, 429)
EVENT_NOT_FOUND = ({'message': 'No event exists with that ID'}, 404)
EVENT_WITH_KEY_NOT_FOUND = ({'message': 'No event exists with that KEY'}, 404)
EVENT_WITH_TRANSLATION_NOT_FOUND = ({'message': 'Translation for event not found'}, 404)
EVENT_MUST_CONTAIN_TRANSLATION = ({'message': "Event must contain at least one translation for 'name' and 'description'"}, 400)
EVENT_TRANSLATION_MISMATCH = ({'message': "Event must contain same translations for 'name' and 'description'"}, 400)
EVENT_INVALID_LANGUAGES = ({'message': "Event languages must be a non-empty list of distinct languages supported by the organisation"}, 400)
EVENT_LANGUAGES_IMMUTABLE = ({'message': "An event's languages cannot be changed after it has been created"}, 400)
EVENT_TRANSLATION_LANGUAGES_MISMATCH = ({'message': "Event 'name' and 'description' must be translated into exactly the event's languages"}, 400)
EVENT_MUST_HAVE_DATES = ({'message': "Event must have a specified date for start/end, application, review, selection, offer, and registration open/close."}, 400)
EVENT_FEE_NOT_FOUND = ({'message': 'Event and/or event fee not found'}, 404)
EVENT_FEES_MUST_HAVE_SAME_CURRENCY = ({'message': 'Event fees must have same ISO currency code'}, 400)
REFRERENCE_REQUEST_WITH_TOKEN_NOT_FOUND = ({'message': 'No Reference Request exists with that Token'}, 404)
DUPLICATE_REFERENCE_SUBMISSION = ({'message': 'Reference Already submitted for this Request '}, 409)
EVENT_KEY_IN_USE = ({'message': 'Event with that KEY already exists'}, 409)
SECTION_NOT_FOUND = ({'message': 'No section exists with the given ID'}, 404)
QUESTION_NOT_FOUND = (
    {'message': 'No question exists with that ID'}, 404)
FORM_NOT_FOUND = ({'message': 'No form exists with that Event ID'}, 404)
FORM_NOT_FOUND_BY_ID = ({'message': 'No application form exists with that Application Form ID'}, 404)
APPLICATION_FORM_EXISTS = ({'message': 'An application form exists with that event ID'}, 403)
RESPONSE_NOT_FOUND = (
    {'message': 'No response found for the given event and user'}, 404)
RESPONSE_ALREADY_SUBMITTED = ({'message': 'A response has already been submitted'}, 400)
UPDATE_CONFLICT = (
    {'message': 'The requested update conflicts with the existing resource'}, 409)
DB_NOT_AVAILABLE = ({'message': 'Unable to access the database'}, 500)
EVENT_STATS_NOT_AVAILABLE = ({'message': 'Unable to load event statistics'}, 500)
EMAIL_NOT_VERIFIED = ({'message': 'The email address is not verified'}, 422)
EMAIL_VERIFY_CODE_NOT_VALID = (
    {'message': 'Valid code is required to verify email'}, 419)
USER_NOT_FOUND = ({'message': 'No user exists with that email'}, 404)
RESET_PASSWORD_CODE_EXPIRED = (
    {'message': 'The password reset request has expired'}, 400)
FILE_SIZE_EXCEEDED = ({'message': 'File size exceeded'}, 400)
USER_DELETED = ({'message': 'This account has been deleted'}, 404)
REVIEW_RESPONSE_NOT_FOUND = ({'message': 'No review response found.'}, 404)
ADD_VERIFY_TOKEN_FAILED = (
    {'message': 'Unable to add verification token.'}, 500)
ADD_INVITED_GUEST_FAILED = (
    {'message': 'Unable to add invited guest.'}, 500)
INVITED_GUEST_FOR_EVENT_EXISTS = (
    {'message': 'Invited guest already exists for this event.'}, 409)
INVITED_GUEST_NOT_FOUND = (
    {'message': 'No invited guest exists with that email'}, 404)
INVITATION_NOT_FOUND = (
    {'message': 'No invitation exists for that link.'}, 404)
INVITATION_EXPIRED = (
    {'message': 'This invitation has expired.'}, 410)
INVITATION_REJECTED = (
    {'message': 'This invitation was declined.'}, 409)
INVITATION_NOT_REJECTED = (
    {'message': 'Only a declined invitation can be reset.'}, 409)
INVITATION_ACCOUNT_SETUP_INVALID = (
    {'message': 'First name, last name, password and agreement to the privacy policy are required.'}, 400)
INVITATION_NOTE_TOO_LONG = (
    {'message': 'The note must be at most 1000 characters.'}, 400)
VERIFY_EMAIL_INVITED_GUEST = (
    {'message': 'Unable to verify email of invited guest.'}, 500)

VERIFY_EMAIL_OFFER = (
    {'message': 'Unable to verify email of an offer.'}, 500)
MISSING_PASSWORD = (
    {'message': 'Password not provided', 'type': 'MISSING_CREDENTIALS'}, 400)
OFFER_EXPIRED = ({'message': 'Your offer has expired'}, 403)
OFFER_TAG_NOT_FOUND = ({'message': 'No offer tag found for the given offer id'}, 404)
ADD_OFFER_FAILED = (
    {'message': 'Unable to add an offer.'}, 500)
OFFER_NOT_FOUND = (
    {'message': 'No offer found for the given id'}, 404)
REGISTRATION_FORM_NOT_FOUND = (
    {'message': 'No registration form found for the given event and offer'}, 404)
REGISTRATION_SECTION_NOT_FOUND = (
    {'message': 'No registration section found for the given id'}, 404)
REGISTRATION_QUESTION_NOT_FOUND = (
    {'message': 'No registration question found for the given id'}, 404)
ADD_REGISTRATION_FORM_FAILED = (
    {'message': 'Unable to add registration form.'}, 500)
ADD_REGISTRATION_SECTION_FAILED = (
    {'message': 'Unable to add registration section.'}, 500)
ADD_REGISTRATION_QUESTION_FAILED = (
    {'message': 'Unable to add registration question.'}, 500)
ADD_INVITATION_REQUEST_FAILED = (
    {'message': 'Unable to add invitation letter request.'}, 500)
TEMPLATE_NOT_FOUND = (
    {'message': 'No template found for the given parameters'}, 404)
OFFER_NOT_ACCEPTED = (
    {'message': 'Offer has not been accepted'}, 409)
INVOICE_NOT_PAID = (
    {'message': 'Invoice has not been paid'}, 409)
APPLICATIONS_CLOSED = (
    {'message': 'Applications are now closed'}, 403)
DUPLICATE_OFFER = (
    {'message': 'An offer already exists for the user_id and event_id'}, 409)
OFFER_NOT_REJECTED = (
    {'message': 'Only a rejected offer can be reset'}, 409)
OFFER_HAS_PAID_INVOICE = (
    {'message': 'This offer has a paid invoice and cannot be reset'}, 409)
OFFER_EXPIRY_DATE_REQUIRED = (
    {'message': 'A new expiry date is required because the current one has passed'}, 400)
CREATING_INVITATION_FAILED = (
    {'message': 'Invitation Letter creation failed'}, 502)
SENDING_INVITATION_FAILED = (
    {'message': 'Invitation Letter failed to send'}, 502)
EVENT_ID_NOT_FOUND = (
    {'message': 'Event ID not found.'}, 404)
MISSING_DATE_OF_BIRTH = (
    {'message': 'Missing date of birth. Please update your user profile.'}, 400)
REGISTRATION_NOT_FOUND = (
    {'message': 'Registration not found. Please register first.'}, 404)
EMAIL_NOT_SENT = (
    {'message': 'Email failed to send'}, 500)
INVITED_GUEST_EMAIL_FAILED = (
    {'message': 'The invited guest was added added to the database, but the email failed to send. You may want to contact them manually.'}, 500)
ATTENDANCE_ALREADY_CONFIRMED = (
    {'message': 'Attendance has already been confirmed for this user and event.'}, 400)
ATTENDANCE_NOT_FOUND = (
    {'message': 'Attendance not found.'}, 404)
ERROR_UPDATING_USER_PROFILE = (
    {'message': 'Exception updating user profile.'}, 500)
ADD_EVENT_ROLE_FAILED = (
    {'message': 'Unable to add event role for the user_id and event_id.'}, 500)
POLICY_NOT_AGREED = (
    {'message': 'Privacy policy must be agreed to before continuing.'}, 400)
POLICY_ALREADY_AGREED = (
    {'message': 'Privacy policy has already been agreed to.'}, 400)
REFERENCE_REQUEST_NOT_FOUND = (
    {'message': 'No response found for the given event and user'}, 404)
OUTCOME_NOT_FOUND = (
    {'message': 'No outcome found for the given event'}, 404)
OUTCOME_STATUS_NOT_VALID = (
    {'message': 'Invalid outcome status specified'}, 400)
CANDIDATE_REJECTED = (
    {'message': 'The candidate has already been rejected for the event'}, 400)

DUPLICATE_RESPONSE = ({'message': 'A response has already been submitted for this application form'}, 409)
BAD_CONFIGURATION = ({'message': 'There is an error with the form configuration'}, 500)
TAG_NOT_FOUND = (
    {'message': 'No tag found with the given id'}, 404)
OBJECT_NOT_FOUND = (
    {'message': 'Object not found'}, 404)
TAG_NOT_TYPE_GRANT = (
    {'message': 'Tag is not of type GRANT'}, 500)
TAG_NOT_TYPE_OFFER_NOTE = (
    {'message': 'Tag is not of type OFFER_NOTE'}, 500)
TAG_NOT_ACTIVE = (
    {'message': 'Tag has been deleted'}, 500)
REVIEW_FORM_NOT_FOUND = ({'message': "No review form found for the event"}, 404)
REVIEW_ALREADY_COMPLETED = ({'message': "Can't delete reviewer, the review has already been completed"}, 400)
NO_ACTIVE_REVIEW_FORM = ({'message': "There is no active review form for the event"}, 404)
REVIEW_FORM_FOR_STAGE_NOT_FOUND = ({'message': "There is no review form for the given stage"}, 404)
REVIEW_FORM_EXISTS = ({'message': "A review form for this event and stage already exists"}, 403)
INVOICE_PAID = ({'message': "Invoice has already been paid"}, 400)
INVOICE_NOT_FOUND = ({'messsage': "Invoice not found."}, 404)
INVOICE_CANCELED = ({'message': "Invoice has been canceled"}, 400)
INVOICE_MUST_HAVE_FUTURE_DATE = ({'message': 'Invoice must have a due date in the future'}, 400)
INVOICE_OVERDUE = ({'message': 'Invoice is overdue and cannot be paid anymore'}, 400)
INVOICE_NEGATIVE = ({'message': 'Invoice cannot be negative'}, 400)
STRIPE_SETUP_INCOMPLETE = ({'message': 'Stripe setup has not yet been completed.'}, 400)
INDEMNITY_NOT_FOUND = ({'message': "The event does not have an indemnity form"}, 404)
INDEMNITY_NOT_SIGNED = ({'message': "Indemnity form has not been signed"}, 400)
EVENT_FEE_REQUIRED = ({'message': "Event fee id is required for when payment is required."}, 400)
DELETE_INVITED_GUEST_FAILED = ({'message': "Failed to delete invited guest."}, 500)
EVENT_ROLE_NOT_FOUND = ({'message': "Event role not found."}, 404)
EVENT_ROLE_ALREADY_EXISTS = ({'message': 'This user already has this role for this event.'}, 409)
INVALID_INPUT_MALFORMED_PAGINATION = ({'message': "Invalid input: malformed pagination."}, 400)
NOT_EDITABLE = ({'message': "This response cannot be edited."}, 400)
INVALID_TIMEZONE = ({'message': 'Invalid timezone. Please use a valid IANA timezone name (e.g. UTC, Africa/Nairobi).'}, 400)
INVALID_CHECKIN_MODE = ({'message': "Invalid check-in mode. Must be 'per_event' or 'daily'."}, 400)
INVALID_SURVEY_OPEN = ({'message': "Invalid survey_open. Must be an ISO datetime, e.g. '2026-08-10T17:00:00'."}, 400)
INVALID_QR = ({'message': 'Invalid QR code. Please refer this person to the help desk.'}, 400)
NOT_ON_GUEST_LIST = ({'message': 'This person is not on the guest list. Please refer them to the help desk.'}, 403)
BADGE_ALREADY_LINKED = ({'message': 'This badge is already linked to another attendee. Please use a fresh blank badge.'}, 409)
NOT_A_GUEST = ({'message': 'You are not a confirmed guest of this event.'}, 403)
EVENT_RESOURCE_LINK_NOT_FOUND = ({'message': 'Event resource link not found.'}, 404)
EVENT_RESOURCE_LINK_TITLE_REQUIRED = ({'message': "A title is required in the event's primary language."}, 400)
SESSION_NOT_FOUND = ({'message': 'No session found with the given ID.'}, 404)
SPEAKER_NOT_FOUND = ({'message': 'No speaker found with the given ID.'}, 404)
SPEAKER_NAME_TAKEN = ({'message': 'A speaker with that name already exists for this event.'}, 409)
SESSION_END_BEFORE_START = ({'message': 'Session end time must be after start time.'}, 400)
MISSING_FIELDS = ({'message': 'Required fields are missing.'}, 400)
CANNOT_CONNECT_SELF = ({'message': 'You cannot connect with yourself.'}, 400)
CONNECTION_BLOCKED = ({'message': 'Unable to send a request.'}, 403)
CONNECTION_NOT_FOUND = ({'message': 'Connection not found.'}, 404)
CONNECTION_REPORT_NOT_FOUND = ({'message': 'Report not found.'}, 404)

# Document generation
DOCUMENT_TEMPLATE_NOT_FOUND = ({'message': 'No document template exists with that ID.'}, 404)
DOCUMENT_TEMPLATE_KEY_IN_USE = ({'message': 'A document template with that key already exists for this event.'}, 409)
DOCUMENT_VARIANT_NOT_FOUND = ({'message': 'No variant exists with that ID on this document template.'}, 404)
DOCUMENT_VARIANT_HAS_GENERATED_DOCUMENTS = ({
    'message': 'This template version has already been used to generate documents, so it can\'t be removed - '
                'deactivate it instead to stop it being used for new ones.'}, 409)
DOCUMENT_SOURCE_NOT_SPECIFIED = ({'message': 'Could not find a Google Docs or Slides file id in that link.'}, 400)
GENERATED_DOCUMENT_NOT_FOUND = ({'message': 'No generated document exists with that ID.'}, 404)
DOCUMENT_NOT_YET_GENERATED = ({'message': 'This document has not finished generating.'}, 409)
DOCUMENT_GENERATION_JOB_NOT_FOUND = ({'message': 'No generation job exists with that ID.'}, 404)
DERIVED_PLACEHOLDER_NOT_FOUND = ({'message': 'No derived placeholder exists with that ID.'}, 404)
DERIVED_PLACEHOLDER_KEY_IN_USE = ({'message': 'A derived placeholder with that key already exists for this event.'}, 409)
DERIVED_PLACEHOLDER_CYCLE = ({'message': 'This would create a reference cycle between derived placeholders.'}, 400)
DERIVED_PLACEHOLDER_RULE_INVALID = ({'message': 'Only the last rule may be the "otherwise" rule (a null condition).'}, 400)
NO_RECIPIENTS_SELECTED = ({'message': 'No recipients matched this selection.'}, 400)
USER_EVENT_DATA_KEY_REQUIRED = ({'message': 'A key is required.'}, 400)

# Form response export
INVALID_EXPORT_FORMAT = ({'message': "Invalid export format. Must be 'csv' or 'sheets'."}, 400)
EXPORT_GOOGLE_SHEETS_FAILED = ({'message': 'Failed to create the Google Sheet. Please try again.'}, 502)
# Email templates and history
EMAIL_TYPE_NOT_FOUND = ({'message': 'No email of that type can be edited here.'}, 404)
EMAIL_MESSAGE_NOT_FOUND = ({'message': 'No email with that ID was sent to this person for this event.'}, 404)
EMAIL_CONTENT_UNAVAILABLE = ({'message': 'This email cannot be resent: its content was removed, '
                                         'either because it contained a login or reset link or '
                                         'because it is older than the retention period.'}, 400)

# Event groups
EVENT_GROUP_NOT_FOUND = ({'message': 'No event group exists with that ID.'}, 404)
EVENT_GROUP_CREATOR_NOT_FOUND = ({'message': 'This user is not an event creator for this group.'}, 404)


def EVENT_GROUP_INVALID(message):
    return {'message': message}, 400

EVENT_VENUE_MAP_INVALID_FILE = ({'message': 'The venue map must be a PDF, PNG, JPEG, WebP or GIF file.'}, 400)


# Organisers. Each error has a stable `code` that the page translates; `message` is the English fallback.
ORGANISER_COMMITTEE_NOT_FOUND = (
    {'message': 'No committee exists with that ID.', 'code': 'committee_not_found'}, 404)
ORGANISER_ROLE_NOT_FOUND = ({'message': 'No organiser role exists with that ID.', 'code': 'role_not_found'}, 404)
ORGANISER_NOT_FOUND = ({'message': 'No organiser exists with that ID.', 'code': 'organiser_not_found'}, 404)
ORGANISER_MEMBERSHIP_NOT_FOUND = (
    {'message': 'No committee membership exists with that ID.', 'code': 'membership_not_found'}, 404)
ORGANISER_ALREADY_MEMBER = (
    {'message': 'This person is already a member of that committee.', 'code': 'already_member'}, 409)
ORGANISER_ACCOUNT_NOT_ELIGIBLE = ({'message': 'That account cannot be linked: it must belong to this '
                                              'organisation, be active and have a verified email.',
                                   'code': 'account_not_eligible'}, 400)
ORGANISER_ROLE_IN_USE = (
    {'message': 'This role is assigned to at least one committee member.', 'code': 'role_in_use'}, 409)
ORGANISER_COMMITTEE_HAS_SUBCOMMITTEES = (
    {'message': 'Remove or move the sub-committees first.', 'code': 'committee_has_subcommittees'}, 409)


def ORGANISER_ACCOUNT_ALREADY_LINKED(organiser_id, name):
    return {'message': 'That account is already linked to someone else on this event.',
            'code': 'account_already_linked', 'organiser_id': organiser_id, 'name': name}, 409


def ORGANISERS_INVALID(code, message, field=None, **params):
    """A 400 with a stable `code`, the `field` it is about if any, and the values its message uses."""
    body = {'message': message, 'code': code}
    if field is not None:
        body['field'] = field
    body.update(params)
    return body, 400


SPONSOR_NOT_FOUND = ({'message': 'No sponsor exists with that ID.', 'code': 'sponsor_not_found'}, 404)
SPONSOR_FIELD_FORBIDDEN = (
    {'message': 'Sponsor representatives cannot change this field.', 'code': 'sponsor_field_forbidden'}, 403)
SPONSOR_CATEGORY_INVALID = (
    {'message': 'Categories must be active sponsor categories of this event.',
     'code': 'sponsor_category_invalid', 'field': 'category_ids'}, 400)


def SPONSOR_INVALID(code, message, field=None, **params):
    """A 400 with code 'sponsor_invalid'. `field` names the request key at fault (for an item of
    social_links or documents, `index` in params says which one) and `reason` says what is wrong with it."""
    body = {'message': message, 'code': 'sponsor_invalid', 'reason': code}
    if field is not None:
        body['field'] = field
    body.update(params)
    return body, 400


def SPONSOR_INVALID_FILE(reason, field, **params):
    """A 400 with code 'sponsor_invalid_file', for a file id that is malformed, missing from storage or
    of a type the field refuses. `reason` is the error key from validate_file_id; `field` names the key."""
    body = {'message': 'The file for "{}" is not valid.'.format(field), 'code': 'sponsor_invalid_file',
            'reason': reason, 'field': field}
    body.update(params)
    return body, 400
