from datetime import datetime
import csv
import io
import re
import traceback
import random

import flask_restful as restful
from flask_restful import reqparse
from flask import g, request, Response, stream_with_context

from app.forms.models import (
    Form, FormResponse, FormAnswer, FormSection, FormQuestion,
    FormTranslation, FormSectionTranslation, FormQuestionTranslation,
    DependencyEvaluator, FormResponseTag, ValidationError,
    DISPLAY_ONLY_QUESTION_TYPES, MULTI_VALUE_SEPARATOR
)
from app.forms.visibility import VisibilityEvaluator
from app.forms.linked_display import validate_linked_display
from app.forms.system import review_setting
from app.forms.review_serializers import review_status, serialize_review
from app.forms.stats import count_unallocated_reviews
from app.forms import system as form_system
from app.forms import lifecycle as form_lifecycle
from app.forms import user_lookup
from app.forms.mixins import (
    apply_form_type_defaults, validate_form_type_constraints,
    form_admin_required, verify_form_event, is_admin_of_form,
    can_view_form_responses
)
from app.utils.auth import auth_required, event_admin_required, form_response_viewer_required
from app.utils import errors
from app import db, LOGGER
from app.users.models import AppUser
from app.users.repository import UserRepository as user_repository
from app.events.repository import EventRepository as event_repository
from app.email_template.service import queue_email
from app.applicationModel.models import ApplicationForm
from app.registration.models import RegistrationForm
from app.reviews.models import ReviewForm, ReviewerTag
from app.events.models import EventRole
from app.tags.repository import TagRepository as tag_repository
from app.utils.language import translation_for, user_language_for_event


def _settings_error(settings):
    """An error message if form `settings` are malformed, else None."""
    return validate_linked_display(settings) or form_system.validate_review_settings(settings)


def serialize_form(form, language='en', include_inactive=False):
    """Serialize a form with all sections and questions with all translations
    
    Args:
        form: Form object to serialize
        language: Language code (deprecated, kept for compatibility - now returns all languages)
        include_inactive: If True, include inactive sections/questions (for admin audit)
    """
    sections_data = []

    # Section and question translations are lazy='dynamic' relationships, so
    # iterating them per row issues a query each. Fetch them all up front in
    # two queries and group in memory - this endpoint is on the hot path for
    # both the editor and every respondent loading the form.
    section_ids = [s.id for s in form.sections]
    question_ids = [q.id for s in form.sections for q in s.questions]

    section_translations_by_section = {}
    if section_ids:
        for translation in db.session.query(FormSectionTranslation).filter(
            FormSectionTranslation.form_section_id.in_(section_ids)
        ).all():
            section_translations_by_section.setdefault(
                translation.form_section_id, {}
            )[translation.language] = translation

    question_translations_by_question = {}
    if question_ids:
        for translation in db.session.query(FormQuestionTranslation).filter(
            FormQuestionTranslation.form_question_id.in_(question_ids)
        ).all():
            question_translations_by_question.setdefault(
                translation.form_question_id, {}
            )[translation.language] = translation

    for section in form.sections:
        if not include_inactive and not section.is_active:
            continue

        section_translations_dict = section_translations_by_section.get(section.id, {})

        questions_data = []
        for question in section.questions:
            if not include_inactive and not question.is_active:
                continue

            question_translations_dict = question_translations_by_question.get(question.id, {})

            # Build i18n objects for all translatable fields
            headline_i18n = {}
            description_i18n = {}
            placeholder_i18n = {}
            validation_regex_i18n = {}
            validation_text_i18n = {}
            options_i18n = {}
            
            for lang, trans in question_translations_dict.items():
                headline_i18n[lang] = trans.headline
                description_i18n[lang] = trans.description
                placeholder_i18n[lang] = trans.placeholder
                validation_regex_i18n[lang] = trans.validation_regex
                validation_text_i18n[lang] = trans.validation_text
                options_i18n[lang] = trans.options
            
            question_data = {
                'id': question.id,
                'type': question.type,
                'order': question.order,
                'is_required': question.is_required,
                'key': question.key,
                'dependency_expression': question.dependency_expression,
                'tag_expression': question.tag_expression,
                'settings': question.settings,
                'is_active': question.is_active,
                'version': question.version,
                'created_at': question.created_at.isoformat() if question.created_at else None,
                'updated_at': question.updated_at.isoformat() if question.updated_at else None,
                'headline': headline_i18n,
                'description': description_i18n,
                'placeholder': placeholder_i18n,
                'validation_regex': validation_regex_i18n,
                'validation_text': validation_text_i18n,
                'options': options_i18n
            }
            questions_data.append(question_data)
        
        # Build i18n objects for section translatable fields
        name_i18n = {}
        description_i18n = {}
        for lang, trans in section_translations_dict.items():
            name_i18n[lang] = trans.name
            description_i18n[lang] = trans.description
        
        section_data = {
            'id': section.id,
            'order': section.order,
            'key': section.key,
            'dependency_expression': section.dependency_expression,
            'tag_expression': section.tag_expression,
            'is_active': section.is_active,
            'version': section.version,
            'created_at': section.created_at.isoformat() if section.created_at else None,
            'updated_at': section.updated_at.isoformat() if section.updated_at else None,
            'name': name_i18n,
            'description': description_i18n,
            'questions': questions_data
        }
        sections_data.append(section_data)
    
    # Get all translations for the form name and description
    form_translations_dict = {}
    for translation in form.translations:
        form_translations_dict[translation.language] = translation
    
    name_i18n = {}
    description_i18n = {}
    for lang, trans in form_translations_dict.items():
        name_i18n[lang] = trans.name
        description_i18n[lang] = trans.description
    
    return {
        'id': form.id,
        'event_id': form.event_id,
        'form_type': form.form_type,
        'stage': form.stage,
        'name': name_i18n,
        'description': description_i18n,
        'is_active': form.is_active,
        'is_open': form.is_open,
        'test_mode': form.test_mode,
        'multiple_responses': form.multiple_responses,
        'allow_edits': form.allow_edits,
        'visibility_expression': form.visibility_expression,
        'settings': form.settings,
        'created_at': form.created_at.isoformat() if form.created_at else None,
        'updated_at': form.updated_at.isoformat() if form.updated_at else None,
        'linked_form_id': form.linked_form_id,
        'sections': sections_data
    }


EMAIL_SHAPE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _error(message, status):
    """Build an error response carrying both conventional keys.

    Most of the API returns errors under `message` (see app/utils/errors.py)
    while the forms endpoints grew up returning `error`, so clients had to
    guess. Emitting both keeps existing consumers working and lets generic
    error handling find a message.
    """
    return {'error': message, 'message': message}, status


def _test_response_counts(form_ids):
    """{form_id: number of test responses}, in one query."""
    if not form_ids:
        return {}
    return dict(
        db.session.query(FormResponse.form_id, db.func.count(FormResponse.id))
        .filter(FormResponse.form_id.in_(form_ids), FormResponse.is_test == True)  # noqa: E712
        .group_by(FormResponse.form_id)
        .all()
    )


def serialize_form_summary(form, test_response_counts=None):
    """Serialize a form without its sections or questions.

    For list views and form pickers. serialize_form walks every section and
    question and their (lazy='dynamic') translations, so using it for a list
    means a query per section and per question, per form.

    `test_response_counts` is a {form_id: count} map from _test_response_counts,
    so a list of forms needs one query rather than one per form.
    """
    name_i18n = {}
    description_i18n = {}
    for translation in form.translations:
        name_i18n[translation.language] = translation.name
        description_i18n[translation.language] = translation.description
    if test_response_counts is None:
        test_response_counts = _test_response_counts([form.id])

    return {
        'id': form.id,
        'event_id': form.event_id,
        'form_type': form.form_type,
        'stage': form.stage,
        'name': name_i18n,
        'description': description_i18n,
        'is_active': form.is_active,
        'is_open': form.is_open,
        'test_mode': form.test_mode,
        'test_response_count': test_response_counts[form.id] if form.id in test_response_counts else 0,
        'multiple_responses': form.multiple_responses,
        'allow_edits': form.allow_edits,
        'settings': form.settings,
        'linked_form_id': form.linked_form_id,
        'created_at': form.created_at.isoformat() if form.created_at else None,
        'updated_at': form.updated_at.isoformat() if form.updated_at else None,
    }


def _get_question_ids_for_form(form_id):
    """Set of active question ids belonging to a form."""
    return {
        row[0]
        for row in db.session.query(FormQuestion.id).filter(
            FormQuestion.form_id == form_id,
            FormQuestion.is_active == True  # noqa: E712
        ).all()
    }


def _get_inactive_question_ids_for_form(form_id):
    """Set of removed (soft-deleted) question ids belonging to a form."""
    return {
        row[0]
        for row in db.session.query(FormQuestion.id).filter(
            FormQuestion.form_id == form_id,
            FormQuestion.is_active == False  # noqa: E712
        ).all()
    }


def _get_response_for_event(response_id, form_id, event_id):
    """Load a FormResponse, checking it belongs to a form owned by event_id.

    event_admin_required only proves the caller administers event_id, so admin
    response endpoints must confirm the form they are addressing is actually
    that event's - see verify_form_event.
    """
    return (
        db.session.query(FormResponse)
        .join(Form, FormResponse.form_id == Form.id)
        .filter(
            FormResponse.id == response_id,
            FormResponse.form_id == form_id,
            Form.event_id == event_id,
        )
        .first()
    )


def _linked_form_is_in_event(linked_form_id, event_id):
    """Whether linked_form_id names a form belonging to event_id.

    Linking across events would leak one event's responses into another's
    review/prepopulation flows.
    """
    linked = db.session.query(Form).filter_by(id=linked_form_id).first()
    return linked is not None and linked.event_id == event_id


def serialize_response(response):
    """Serialize a form response with answers"""
    answers_data = []
    for answer in response.answers:
        answers_data.append({
            'id': answer.id,
            'question_id': answer.question_id,
            'value': answer.value,
            'is_active': answer.is_active
        })

    tags_data = []
    for rt in response.response_tags:
        tag_translation = translation_for(rt.tag, 'en')
        tags_data.append({
            'id': rt.tag_id,
            'name': tag_translation.name if tag_translation else ''
        })

    return {
        'id': response.id,
        'form_id': response.form_id,
        'user_id': response.user_id,
        'is_submitted': response.is_submitted,
        'submitted_timestamp': response.submitted_timestamp.isoformat() if response.submitted_timestamp else None,
        'is_withdrawn': response.is_withdrawn,
        'withdrawn_timestamp': response.withdrawn_timestamp.isoformat() if response.withdrawn_timestamp else None,
        'started_timestamp': response.started_timestamp.isoformat() if response.started_timestamp else None,
        'language': response.language,
        'is_test': response.is_test,
        'linked_response_id': response.linked_response_id,
        'answers': answers_data,
        'tags': tags_data
    }


def serialize_response_summary(response):
    """Serialize a form response summary without answers (for list views)"""
    return {
        'id': response.id,
        'form_id': response.form_id,
        'user_id': response.user_id,
        'is_submitted': response.is_submitted,
        'submitted_timestamp': response.submitted_timestamp.isoformat() if response.submitted_timestamp else None,
        'is_withdrawn': response.is_withdrawn,
        'withdrawn_timestamp': response.withdrawn_timestamp.isoformat() if response.withdrawn_timestamp else None,
        'started_timestamp': response.started_timestamp.isoformat() if response.started_timestamp else None,
        'language': response.language,
        'is_test': response.is_test,
        'answer_count': len(response.answers) if response.answers else 0
    }


def serialize_response_with_linked(response):
    """Serialize a form response with answers and linked response details (for detail views)"""
    response_data = serialize_response(response)
    
    # Add linked response if it exists
    if response.linked_response_id and response.linked_response:
        response_data['linked_response'] = serialize_response(response.linked_response)
    else:
        response_data['linked_response'] = None
    
    return response_data


class FormListAPI(restful.Resource):
    """Form list and creation operations"""

    # Scoped to a single event and restricted to that event's admins: this
    # returns full form definitions, so an unscoped list would hand every
    # form in the system to any authenticated user.
    @event_admin_required
    def get(self, event_id):
        """Get list of forms for an event (admin only)"""
        try:
            language = request.args.get('language', 'en')

            query = db.session.query(Form).filter_by(event_id=event_id)

            # Filter by active status if specified
            is_active = request.args.get('is_active')
            if is_active is not None:
                query = query.filter_by(is_active=is_active.lower() == 'true')

            # Filter by open status if specified
            is_open = request.args.get('is_open')
            if is_open is not None:
                query = query.filter_by(is_open=is_open.lower() == 'true')

            # Filter by created_by if specified (admin feature)
            created_by = request.args.get('created_by')
            if created_by:
                query = query.filter_by(created_by_user_id=created_by)

            forms = query.order_by(Form.created_at.desc()).all()

            # Summary only - the full structure of every form is a lot of
            # payload for what callers use this for (form pickers and lists),
            # and building it triggers a query per section and per question.
            test_counts = _test_response_counts([form.id for form in forms])
            forms_data = [serialize_form_summary(form, test_counts) for form in forms]

            return forms_data, 200

        except Exception as e:
            LOGGER.error(f"Error getting forms list: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE

    @event_admin_required
    def post(self, event_id):
        """Create a new empty form (use FormStructureAPI to add sections/questions)"""
        try:
            args = request.get_json()
            user_id = g.current_user['id']

            # event_id comes from event_admin_required, which has verified the
            # caller administers it - never trust a body-supplied event_id.
            form_type = args.get('form_type')
            stage = args.get('stage')

            # Validate form type constraints before creating
            if form_type:
                constraint_error = validate_form_type_constraints(event_id, form_type)
                if constraint_error:
                    return _error(constraint_error, 400)

            linked_form_id = args.get('linked_form_id')
            if linked_form_id and not _linked_form_is_in_event(linked_form_id, event_id):
                return _error('Linked form must belong to the same event', 400)
            settings_error = _settings_error(args.get('settings'))
            if settings_error:
                return _error(settings_error, 400)

            is_open = args.get('is_open', False)
            test_mode = bool(args.get('test_mode', False)) and not is_open

            # Create empty form
            form = Form(
                event_id=event_id,
                created_by_user_id=user_id,
                is_open=is_open,
                test_mode=test_mode,
                is_active=args.get('is_active', True),
                linked_form_id=linked_form_id,
                multiple_responses=args.get('multiple_responses', False),
                settings=args.get('settings'),
                form_type=form_type,
                stage=stage
            )

            # Apply form-type defaults after construction so explicit args win
            if form_type:
                apply_form_type_defaults(form, form_type, stage)
            
            db.session.add(form)
            db.session.commit()
            
            return {'id': form.id, 'message': 'Form created successfully. Use PUT /forms/{id}/structure to add sections and questions.'}, 201
            
        except Exception as e:
            LOGGER.error(f"Error creating form: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


class FormAPI(restful.Resource):
    """Generic form operations - used by all form types"""

    # Admin-only: returns the full authoring view of the form. Applicants read
    # forms through FormStructureAPI.get, which applies visibility rules.
    @form_admin_required
    def get(self, form_id, form):
        """Get form definition (admin only)"""
        try:
            language = request.args.get('language', 'en')
            data = serialize_form(form, language)
            data['test_response_count'] = _test_response_counts([form.id]).get(form.id, 0)
            return data, 200

        except Exception as e:
            LOGGER.error(f"Error getting form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE

    @form_admin_required
    def put(self, form_id, form):
        """Update form definition (admin only)"""
        try:
            args = request.get_json()

            settings_error = _settings_error(args.get('settings'))
            if settings_error:
                return _error(settings_error, 400)

            if 'linked_form_id' in args and args['linked_form_id'] and not _linked_form_is_in_event(
                args['linked_form_id'], form.event_id
            ):
                return _error('Linked form must belong to the same event', 400)

            # Update form properties
            if 'is_open' in args:
                form.is_open = args['is_open']
            if 'test_mode' in args:
                form.test_mode = args['test_mode']
            if form.is_open:
                form.test_mode = False
            if 'is_active' in args:
                form.is_active = args['is_active']
            if 'allow_edits' in args:
                form.allow_edits = args['allow_edits']
            if 'visibility_expression' in args:
                form.visibility_expression = args['visibility_expression']
            if 'linked_form_id' in args:
                form.linked_form_id = args['linked_form_id']
            if 'settings' in args:
                form.settings = args['settings']

            # Update form name and description translations
            if 'name' in args and args['name']:
                for lang, name_text in args['name'].items():
                    # Find or create translation
                    translation = db.session.query(FormTranslation).filter_by(
                        form_id=form.id,
                        language=lang
                    ).first()
                    
                    if translation:
                        translation.name = name_text
                        if 'description' in args and args['description']:
                            translation.description = args['description'].get(lang)
                    else:
                        translation = FormTranslation(
                            form_id=form.id,
                            language=lang,
                            name=name_text,
                            description=args.get('description', {}).get(lang) if 'description' in args else None
                        )
                        db.session.add(translation)
            
            form.updated_at = datetime.now()
            
            db.session.commit()
            
            language = request.args.get('language', 'en')
            data = serialize_form(form, language)
            data['test_response_count'] = _test_response_counts([form.id]).get(form.id, 0)
            return data, 200
            
        except Exception as e:
            LOGGER.error(f"Error updating form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE
    
    @form_admin_required
    def delete(self, form_id, form):
        """Soft delete form (admin only)"""
        try:
            form.is_active = False
            form.updated_at = datetime.now()
            db.session.commit()

            return {}, 204

        except Exception as e:
            LOGGER.error(f"Error deleting form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


def _remap_dependency_expression(expression, id_map):
    """Recursively remap question_id values in a dependency expression using id_map."""
    if expression is None or not id_map:
        return expression
    if isinstance(expression, dict):
        if 'question_id' in expression:
            qid = expression.get('question_id')
            if qid in id_map:
                return {**expression, 'question_id': id_map[qid]}
        elif 'conditions' in expression:
            return {**expression, 'conditions': [_remap_dependency_expression(c, id_map) for c in expression['conditions']]}
    return expression


class FormStructureAPI(restful.Resource):
    """Manage form structure - sections and questions"""
    
    # Readable by applicants as well as admins - this is the endpoint the form
    # renderer loads. Non-admins only get active forms they are allowed to see.
    @auth_required
    def get(self, form_id):
        """Get form structure with version info"""
        try:
            db.session.expire_all()  # Clear any cached objects
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND

            # Form-viewers read the structure to render the responses they
            # review, so they see it as admins do, inactive questions included.
            is_admin = is_admin_of_form(form) or can_view_form_responses(form)
            test_access = form_lifecycle.has_test_access(form, g.current_user['id'])
            if not is_admin:
                if not form.is_active:
                    return errors.FORM_NOT_FOUND
                if not test_access and not VisibilityEvaluator.check_form_visibility(
                    form, g.current_user['id'], form.event_id
                ):
                    return errors.FORBIDDEN

            language = request.args.get('language', 'en')
            # Inactive (soft-deleted) sections and questions are an admin audit
            # concern - never expose them to respondents.
            include_inactive = (
                is_admin and request.args.get('include_inactive', 'false').lower() == 'true'
            )
            data = serialize_form(form, language, include_inactive=include_inactive)
            data['test_access'] = test_access
            if is_admin:
                data['test_response_count'] = _test_response_counts([form.id]).get(form.id, 0)
            return data, 200

        except Exception as e:
            LOGGER.error(f"Error getting form structure {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE

    @form_admin_required
    def put(self, form_id, form):
        """Update form structure (sections and questions) with soft delete support (admin only)"""
        try:
            args = request.get_json()

            if args.get('linked_form_id') and not _linked_form_is_in_event(
                args['linked_form_id'], form.event_id
            ):
                return _error('Linked form must belong to the same event', 400)
            settings_error = _settings_error(args.get('settings'))
            if settings_error:
                return _error(settings_error, 400)

            # Update form name and description translations if provided
            if 'name' in args and args['name']:
                for lang, name_text in args['name'].items():
                    translation = db.session.query(FormTranslation).filter_by(
                        form_id=form.id,
                        language=lang
                    ).first()
                    
                    if translation:
                        translation.name = name_text
                        if 'description' in args and args['description']:
                            translation.description = args['description'].get(lang)
                    else:
                        translation = FormTranslation(
                            form_id=form.id,
                            language=lang,
                            name=name_text,
                            description=args.get('description', {}).get(lang) if 'description' in args else None
                        )
                        db.session.add(translation)
            
            # Update form settings if provided
            if 'settings' in args:
                form.settings = args['settings']
            if 'is_open' in args:
                form.is_open = args['is_open']
            if 'test_mode' in args:
                form.test_mode = args['test_mode']
            if form.is_open:
                form.test_mode = False
            if 'is_active' in args:
                form.is_active = args['is_active']
            if 'multiple_responses' in args:
                form.multiple_responses = args['multiple_responses']
            if 'allow_edits' in args:
                form.allow_edits = args['allow_edits']
            if 'visibility_expression' in args:
                form.visibility_expression = args['visibility_expression']
            if 'linked_form_id' in args:
                form.linked_form_id = args['linked_form_id']
            
            sections_data = args.get('sections', [])

            # Maps frontend client_id of new questions to their real DB id after flush
            client_id_to_real_id = {}
            # (object, raw_dep_expr) pairs for second-pass remapping
            sections_needing_dep_remap = []
            questions_needing_dep_remap = []

            # Track which sections/questions are in the incoming data
            incoming_section_ids = [s['id'] for s in sections_data if 'id' in s]
            incoming_question_ids = []
            for section_data in sections_data:
                for question_data in section_data.get('questions', []):
                    if 'id' in question_data:
                        incoming_question_ids.append(question_data['id'])
            
            # Soft delete sections that are no longer in the structure
            for section in form.sections:
                if section.id not in incoming_section_ids and section.is_active:
                    section.is_active = False
                    section.version += 1
                    section.updated_at = datetime.now()
                    LOGGER.info(f"Soft deleting section {section.id}")
            
            # Soft delete questions that are no longer in the structure
            for question in form.questions:
                if question.id not in incoming_question_ids and question.is_active:
                    question.is_active = False
                    question.version += 1
                    question.updated_at = datetime.now()
                    LOGGER.info(f"Soft deleting question {question.id}")

            # Index this form's existing sections and questions once, rather
            # than issuing a lookup query per incoming section and question.
            existing_sections = {s.id: s for s in form.sections}
            existing_questions = {q.id: q for q in form.questions}

            # Process sections
            for section_data in sections_data:
                if 'id' in section_data:
                    # Update existing section (scoped to this form)
                    section = existing_sections.get(section_data['id'])

                    if not section:
                        db.session.rollback()
                        return _error(f"Section {section_data['id']} not found", 404)
                    
                    # Reactivate if it was previously soft deleted
                    if not section.is_active and section_data.get('is_active', True):
                        section.is_active = True
                        section.version += 1
                    
                    section.order = section_data.get('order', section.order)
                    # `key in data` rather than `.get(key, current)`: the editor
                    # signals "cleared" by sending null/empty, and .get()'s
                    # default swallowed that and kept the stale value, making
                    # keys, dependencies and tag rules impossible to remove.
                    if 'key' in section_data:
                        section.key = section_data['key'] or None
                    if 'dependency_expression' in section_data:
                        section.dependency_expression = section_data['dependency_expression']
                    if 'tag_expression' in section_data:
                        section.tag_expression = section_data['tag_expression']
                    section.updated_at = datetime.now()
                    if section_data.get('dependency_expression'):
                        sections_needing_dep_remap.append((section, section_data['dependency_expression']))

                    # Update translations
                    section_translations = {
                        t.language: t for t in section.translations.all()
                    }
                    for lang, name in section_data.get('name', {}).items():
                        trans = section_translations.get(lang)
                        if trans:
                            trans.name = name
                            trans.description = section_data.get('description', {}).get(lang, trans.description)
                        else:
                            trans = FormSectionTranslation(
                                form_section_id=section.id,
                                language=lang,
                                name=name,
                                description=section_data.get('description', {}).get(lang)
                            )
                            db.session.add(trans)
                else:
                    # Create new section
                    section = FormSection(
                        form_id=form_id,
                        order=section_data['order'],
                        key=section_data.get('key') or None,
                        dependency_expression=section_data.get('dependency_expression'),
                        tag_expression=section_data.get('tag_expression')
                    )
                    db.session.add(section)
                    db.session.flush()
                    if section_data.get('dependency_expression'):
                        sections_needing_dep_remap.append((section, section_data['dependency_expression']))

                    # Add translations
                    for lang, name in section_data.get('name', {}).items():
                        trans = FormSectionTranslation(
                            form_section_id=section.id,
                            language=lang,
                            name=name,
                            description=section_data.get('description', {}).get(lang)
                        )
                        db.session.add(trans)
                
                # Process questions in this section
                for question_data in section_data.get('questions', []):
                    if 'id' in question_data:
                        # Update existing question (scoped to this form)
                        question = existing_questions.get(question_data['id'])

                        if not question:
                            db.session.rollback()
                            return _error(f"Question {question_data['id']} not found", 404)
                        
                        # Reactivate if it was previously soft deleted
                        if not question.is_active and question_data.get('is_active', True):
                            question.is_active = True
                            question.version += 1
                        
                        question.section_id = section.id
                        question.order = question_data.get('order', question.order)
                        question.type = question_data.get('type', question.type)
                        question.is_required = question_data.get('is_required', question.is_required)
                        # See the section branch above: presence-checked so the
                        # editor can clear these, not just overwrite them.
                        if 'key' in question_data:
                            question.key = question_data['key'] or None
                        if 'settings' in question_data:
                            question.settings = question_data['settings']
                        if 'dependency_expression' in question_data:
                            question.dependency_expression = question_data['dependency_expression']
                        if 'tag_expression' in question_data:
                            question.tag_expression = question_data['tag_expression']
                        question.updated_at = datetime.now()
                        if question_data.get('dependency_expression'):
                            questions_needing_dep_remap.append((question, question_data['dependency_expression']))

                        # Update translations. `options` is presence-checked for
                        # the same reason: changing a question away from a choice
                        # type sends no options, and defaulting to the stored
                        # value left orphaned options behind that then failed
                        # every free-text answer as an invalid option.
                        has_options_key = 'options' in question_data
                        question_translations = {
                            t.language: t for t in question.translations.all()
                        }
                        for lang, headline in question_data.get('headline', {}).items():
                            trans = question_translations.get(lang)
                            if trans:
                                trans.headline = headline
                                trans.description = question_data.get('description', {}).get(lang, trans.description)
                                trans.placeholder = question_data.get('placeholder', {}).get(lang, trans.placeholder)
                                trans.validation_regex = question_data.get('validation_regex', {}).get(lang, trans.validation_regex)
                                trans.validation_text = question_data.get('validation_text', {}).get(lang, trans.validation_text)
                                if has_options_key:
                                    trans.options = (question_data['options'] or {}).get(lang)
                            else:
                                trans = FormQuestionTranslation(
                                    form_question_id=question.id,
                                    language=lang,
                                    headline=headline,
                                    description=question_data.get('description', {}).get(lang),
                                    placeholder=question_data.get('placeholder', {}).get(lang),
                                    validation_regex=question_data.get('validation_regex', {}).get(lang),
                                    validation_text=question_data.get('validation_text', {}).get(lang),
                                    options=question_data.get('options', {}).get(lang)
                                )
                                db.session.add(trans)
                    else:
                        # Create new question
                        question = FormQuestion(
                            form_id=form_id,
                            section_id=section.id,
                            order=question_data['order'],
                            question_type=question_data['type'],
                            is_required=question_data.get('is_required', True),
                            key=question_data.get('key') or None,
                            settings=question_data.get('settings'),
                            dependency_expression=question_data.get('dependency_expression'),
                            tag_expression=question_data.get('tag_expression')
                        )
                        db.session.add(question)
                        db.session.flush()
                        if 'client_id' in question_data:
                            client_id_to_real_id[question_data['client_id']] = question.id
                        if question_data.get('dependency_expression'):
                            questions_needing_dep_remap.append((question, question_data['dependency_expression']))

                        # Add translations
                        for lang, headline in question_data.get('headline', {}).items():
                            trans = FormQuestionTranslation(
                                form_question_id=question.id,
                                language=lang,
                                headline=headline,
                                description=question_data.get('description', {}).get(lang),
                                placeholder=question_data.get('placeholder', {}).get(lang),
                                validation_regex=question_data.get('validation_regex', {}).get(lang),
                                validation_text=question_data.get('validation_text', {}).get(lang),
                                options=question_data.get('options', {}).get(lang)
                            )
                            db.session.add(trans)

            # Second pass: remap dependency expressions that reference client IDs of newly created questions
            if client_id_to_real_id:
                for section, dep_expr in sections_needing_dep_remap:
                    section.dependency_expression = _remap_dependency_expression(dep_expr, client_id_to_real_id)
                for question, dep_expr in questions_needing_dep_remap:
                    question.dependency_expression = _remap_dependency_expression(dep_expr, client_id_to_real_id)

            form.updated_at = datetime.now()
            db.session.commit()

            language = request.args.get('language', 'en')
            data = serialize_form(form, language)
            data['test_response_count'] = _test_response_counts([form.id]).get(form.id, 0)
            return data, 200
            
        except Exception as e:
            LOGGER.error(f"Error updating form structure {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


class FormQuestionUserLookupAPI(restful.Resource):
    """Confirm that an exact email belongs to an account, for a user-lookup question."""

    @auth_required
    def post(self, form_id, question_id):
        try:
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            question = db.session.query(FormQuestion).filter_by(
                id=question_id, form_id=form_id, is_active=True, type='user-lookup'
            ).first()
            if not question:
                return _error('Question not found', 404)

            user_id = g.current_user['id']
            if not is_admin_of_form(form):
                caller = user_repository.get_by_id(user_id)
                if caller is None or caller.organisation_id != form.event.organisation_id:
                    return errors.FORBIDDEN
                if not form.is_active:
                    return errors.FORM_NOT_FOUND
                closed_error = form_lifecycle.check_open_for(form, user_id)
                if closed_error:
                    return closed_error
                test_access = form_lifecycle.has_test_access(form, user_id)
                if form.visibility_expression and not test_access:
                    if not VisibilityEvaluator.check_form_visibility(form, user_id, form.event_id):
                        return _error('You do not have permission to access this form', 403)
                if form.form_type == form_system.REVIEW:
                    assignment = db.session.query(FormResponse).filter_by(
                        form_id=form_id, user_id=user_id, is_withdrawn=False
                    ).first()
                    if assignment is None:
                        return errors.FORBIDDEN
                access_error = form_lifecycle.check_can_respond(
                    form, user_id, creating=False, test_access=test_access)
                if access_error:
                    return access_error

            args = request.get_json(silent=True) or {}
            email = args.get('email')
            email = email.strip() if isinstance(email, str) else ''
            if not email or len(email) > 255 or not EMAIL_SHAPE.match(email):
                return {'error': 'invalid_email'}, 400

            if not user_lookup.try_record_attempt(user_id):
                db.session.rollback()
                return {
                    'error': 'rate_limited',
                    'message': 'Too many lookups. Please wait a while and try again.'
                }, 429
            db.session.commit()

            match = user_lookup.resolve_lookup_user(email, form.event.organisation_id)
            if match and match.id == user_id:
                return {'error': 'self_not_allowed'}, 400
            if not match:
                return {'error': 'user_not_found'}, 404
            return {
                'user_id': match.id,
                'firstname': match.firstname,
                'lastname': match.lastname,
            }, 200

        except Exception as e:
            LOGGER.error(f"Error looking up user for form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


class FormResponseAPI(restful.Resource):
    """Form response management"""
    
    @auth_required
    def post(self, form_id):
        """Create a new response"""
        try:
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            
            user_id = g.current_user['id']
            closed_error = form_lifecycle.check_open_for(form, user_id)
            if closed_error:
                return closed_error

            test_access = form_lifecycle.has_test_access(form, user_id)
            args = request.get_json()
            
            # Check visibility if expression exists
            if form.visibility_expression and not test_access:
                if not VisibilityEvaluator.check_form_visibility(form, user_id, form.event_id):
                    return _error('You do not have permission to access this form', 403)
            
            access_error = form_lifecycle.check_can_respond(
                form, user_id, creating=True, test_access=test_access)
            if access_error:
                return access_error

            linked_response_id = args.get('linked_response_id')

            # Check if multiple_responses is allowed
            if not form.multiple_responses:
                # Check if user already has any response (submitted or not)
                existing_response = db.session.query(FormResponse).filter_by(
                    form_id=form_id,
                    user_id=user_id
                ).order_by(FormResponse.id.desc()).first()

                if existing_response:
                    return {
                        'error': 'Response already exists',
                        'message': 'A response already exists for this form. Use PUT to update it.',
                        'response_id': existing_response.id
                    }, 400
            elif linked_response_id:
                # For multi-response forms (review forms), prevent duplicate assignments:
                # one reviewer should only have one response per linked application response.
                existing_review = db.session.query(FormResponse).filter_by(
                    form_id=form_id,
                    user_id=user_id,
                    linked_response_id=linked_response_id
                ).first()
                if existing_review:
                    return {
                        'error': 'Review already exists',
                        'message': 'You are already assigned to review this response.',
                        'response_id': existing_review.id
                    }, 400

            # Create new response
            language = form.event.resolve_language(args.get('language'))
            response = FormResponse(
                form_id=form_id,
                user_id=user_id,
                language=language,
                linked_response_id=linked_response_id
            )
            response.is_test = test_access
            db.session.add(response)
            db.session.flush()

            # Add answers
            if 'answers' in args:
                valid_question_ids = _get_question_ids_for_form(form_id)
                removed_question_ids = _get_inactive_question_ids_for_form(form_id)
                for answer_data in args['answers']:
                    question_id = answer_data['question_id']
                    value = answer_data['value']

                    # Answers to questions since removed from this form are
                    # ignored but left stored; the form may still send them.
                    if question_id in removed_question_ids:
                        continue

                    # Only accept answers to this form's own active questions -
                    # the FK alone would happily let a caller write answers
                    # against another form's questions.
                    if question_id not in valid_question_ids:
                        db.session.rollback()
                        return {
                            'error': 'Invalid question',
                            'message': f'Question {question_id} does not belong to this form'
                        }, 400

                    new_answer = FormAnswer(
                        response_id=response.id,
                        question_id=question_id,
                        value=value
                    )
                    db.session.add(new_answer)

            db.session.commit()
            return serialize_response(response), 201
            
        except Exception as e:
            LOGGER.error(f"Error creating response for form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE
    
    @auth_required
    def put(self, form_id):
        """Update an existing response"""
        try:
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            
            user_id = g.current_user['id']
            closed_error = form_lifecycle.check_open_for(form, user_id)
            if closed_error:
                return closed_error

            test_access = form_lifecycle.has_test_access(form, user_id)
            args = request.get_json()
            response_id = args.get('response_id')
            
            if not response_id:
                return _error('response_id is required', 400)
            
            # Find the response
            response = db.session.query(FormResponse).filter_by(
                id=response_id,
                form_id=form_id,
                user_id=user_id
            ).first()
            
            if not response:
                return _error('Response not found', 404)
            
            # Check visibility if expression exists
            if response.form.visibility_expression and not test_access:
                if not VisibilityEvaluator.check_form_visibility(response.form, user_id, response.form.event_id):
                    return _error('You do not have permission to access this form', 403)
            
            access_error = form_lifecycle.check_can_respond(form, user_id, test_access=test_access)
            if access_error:
                return access_error

            # Cannot update submitted response unless the form allows edits
            if response.is_submitted and not response.form.allow_edits:
                return _error('Cannot update a submitted response', 400)

            # A submitted response stays submitted while it is edited. Silently
            # flipping is_submitted back to False here meant that saving a
            # draft - or the renderer's periodic autosave firing on its own -
            # turned an applicant's completed submission into a draft that
            # would be excluded from review, with nothing telling them so.
            # Withdrawal is the explicit way to retract a submission.

            # Update answers
            if 'answers' in args:
                valid_question_ids = _get_question_ids_for_form(form_id)
                removed_question_ids = _get_inactive_question_ids_for_form(form_id)
                for answer_data in args['answers']:
                    question_id = answer_data['question_id']
                    value = answer_data['value']

                    # Answers to questions since removed from this form are
                    # ignored but left stored; the form may still send them.
                    if question_id in removed_question_ids:
                        continue

                    if question_id not in valid_question_ids:
                        db.session.rollback()
                        return {
                            'error': 'Invalid question',
                            'message': f'Question {question_id} does not belong to this form'
                        }, 400

                    # Find existing answer
                    existing_answer = db.session.query(FormAnswer).filter_by(
                        response_id=response.id,
                        question_id=question_id,
                        is_active=True
                    ).first()

                    if existing_answer:
                        # Update existing
                        existing_answer.value = value
                        existing_answer.updated_on = datetime.now()
                    else:
                        # Create new
                        new_answer = FormAnswer(
                            response_id=response.id,
                            question_id=question_id,
                            value=value
                        )
                        db.session.add(new_answer)

            if response.is_submitted and 'answers' in args:
                db.session.flush()
                db.session.expire(response, ['answers'])
                validation_errors = FormResponseSubmitAPI.validate_response(form, response)
                if validation_errors:
                    db.session.rollback()
                    return {'error': 'Validation failed', 'details': validation_errors}, 400

            db.session.commit()
            return serialize_response(response), 200
            
        except Exception as e:
            LOGGER.error(f"Error updating response for form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE
    
    @auth_required
    def get(self, form_id):
        """Get response(s) for current user"""
        try:
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            
            user_id = g.current_user['id']
            
            # Check visibility if expression exists
            if form.visibility_expression and not form_lifecycle.has_test_access(form, user_id):
                if not VisibilityEvaluator.check_form_visibility(form, user_id, form.event_id):
                    return _error('You do not have permission to access this form', 403)
            
            if form.multiple_responses:
                # Return all responses for this user
                responses = db.session.query(FormResponse).filter_by(
                    form_id=form_id,
                    user_id=user_id
                ).order_by(FormResponse.started_timestamp.desc()).all()
                
                if not responses:
                    return {'responses': []}, 200
                
                return {
                    'responses': [serialize_response(r) for r in responses]
                }, 200
            else:
                # Return single response (latest unsubmitted or most recent)
                response = db.session.query(FormResponse).filter_by(
                    form_id=form_id,
                    user_id=user_id
                ).order_by(FormResponse.started_timestamp.desc()).first()
                
                if not response:
                    return {'message': 'Response not found'}, 404
                
                return serialize_response(response), 200
            
        except Exception as e:
            LOGGER.error(f"Error getting response for form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE


class FormResponseSubmitAPI(restful.Resource):
    """Submit form response"""
    
    @auth_required
    def post(self, form_id, response_id):
        """Submit response"""
        try:
            response = db.session.query(FormResponse).filter_by(id=response_id).first()
            
            if not response:
                return {'message': 'Response not found'}, 404
            
            # Verify ownership
            if response.user_id != g.current_user['id']:
                return errors.UNAUTHORIZED
            
            # Verify form match
            if response.form_id != form_id:
                return {'message': 'Form ID mismatch'}, 400
            
            # Load the form
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return {'message': 'Form not found'}, 404

            closed_error = form_lifecycle.check_open_for(form, response.user_id)
            if closed_error:
                return closed_error

            if response.is_submitted and not form.allow_edits:
                return _error('This response has already been submitted', 400)

            access_error = form_lifecycle.check_can_respond(
                form, response.user_id,
                test_access=form_lifecycle.has_test_access(form, response.user_id))
            if access_error:
                return access_error

            validation_errors = self.validate_response(form, response)
            if validation_errors:
                return {
                    'error': 'Validation failed',
                    'details': validation_errors
                }, 400

            # Submitting and withdrawing are mutually exclusive: resubmitting a
            # withdrawn response puts it back in the running.
            response.is_submitted = True
            response.submitted_timestamp = datetime.now()
            response.is_withdrawn = False
            response.withdrawn_timestamp = None
            db.session.flush()

            form_lifecycle.on_submitted(response)
            db.session.commit()

            return serialize_response(response), 200

        except Exception as e:
            LOGGER.error(f"Error submitting response {response_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE

    @staticmethod
    def validate_response(form, response):
        with db.session.no_autoflush:
            # Server-side validation (backup to client validation)
            # Build answers dictionary for dependency evaluation
            answers_dict = {}
            for answer in response.answers:
                if answer.is_active and answer.question_id:
                    answers_dict[answer.question_id] = answer.value
            
            # Get user tags for tag-based visibility
            user_id = response.user_id
            user_tags = VisibilityEvaluator.get_user_tags_for_event(user_id, form.event_id)
            
            validation_errors = []
            # A blank answer row is not an answer. Without this an unticked
            # required checkbox (stored as the string 'false') and a cleared
            # text field both satisfied the required check just by having a row.
            answered_question_ids = {
                answer.question_id
                for answer in response.answers
                if answer.is_active and not answer.is_blank()
            }

            # Only validate answers for active and visible questions
            for section in form.sections:
                if not section.is_active:
                    continue
                
                # Check section visibility based on dependencies
                section_visible = True
                if section.dependency_expression:
                    section_visible = DependencyEvaluator.evaluate(
                        section.dependency_expression,
                        answers_dict
                    )
                
                # Check section visibility based on tags
                if section_visible and section.tag_expression:
                    section_visible = VisibilityEvaluator.evaluate(
                        section.tag_expression,
                        user_tags
                    )
                
                if not section_visible:
                    continue
                
                for question in section.questions:
                    if not question.is_active:
                        continue
                    
                    # Check question visibility based on dependencies
                    question_visible = True
                    if question.dependency_expression:
                        question_visible = DependencyEvaluator.evaluate(
                            question.dependency_expression,
                            answers_dict
                        )
                    
                    # Check question visibility based on tags
                    if question_visible and question.tag_expression:
                        question_visible = VisibilityEvaluator.evaluate(
                            question.tag_expression,
                            user_tags
                        )
                    
                    if not question_visible:
                        continue

                    # Display-only questions render no input, so they can never
                    # be answered and must not be treated as required.
                    if question.type in DISPLAY_ONLY_QUESTION_TYPES:
                        continue

                    # Check if required question is missing an answer
                    if question.is_required and question.id not in answered_question_ids:
                        validation_errors.append({
                            'question_id': question.id,
                            'error': ValidationError.REQUIRED.value
                        })
            
            # Validate existing answers (only for visible questions)
            for answer in response.answers:
                if not answer.is_active or not answer.question or not answer.question.is_active:
                    continue
                
                # Check if question's section is visible
                section = answer.question.section
                if section and section.dependency_expression:
                    section_visible = DependencyEvaluator.evaluate(
                        section.dependency_expression,
                        answers_dict
                    )
                    if not section_visible:
                        continue
                
                # Check section visibility based on tags
                if section and section.tag_expression:
                    section_visible = VisibilityEvaluator.evaluate(
                        section.tag_expression,
                        user_tags
                    )
                    if not section_visible:
                        continue
                
                # Check if question is visible
                if answer.question.dependency_expression:
                    question_visible = DependencyEvaluator.evaluate(
                        answer.question.dependency_expression,
                        answers_dict
                    )
                    if not question_visible:
                        continue
                
                # Check question visibility based on tags
                if answer.question.tag_expression:
                    question_visible = VisibilityEvaluator.evaluate(
                        answer.question.tag_expression,
                        user_tags
                    )
                    if not question_visible:
                        continue
                
                # Validate the answer
                is_valid, error = answer.validate(response.language)
                if not is_valid:
                    validation_errors.append({
                        'question_id': answer.question_id,
                        'error': error.value if error else 'unknown'
                    })
            
            return validation_errors


class FormResponseWithdrawAPI(restful.Resource):
    """Withdraw form response"""
    
    @auth_required
    def post(self, form_id, response_id):
        """Withdraw response"""
        try:
            response = db.session.query(FormResponse).filter_by(id=response_id).first()
            
            if not response:
                return {'message': 'Response not found'}, 404
            
            # Verify ownership
            if response.user_id != g.current_user['id']:
                return errors.UNAUTHORIZED
            
            # Verify form match
            if response.form_id != form_id:
                return {'message': 'Form ID mismatch'}, 400
            
            response.is_withdrawn = True
            response.withdrawn_timestamp = datetime.now()
            response.is_submitted = False
            response.submitted_timestamp = None

            form_lifecycle.on_withdrawn(response)
            db.session.commit()

            return serialize_response(response), 200
            
        except Exception as e:
            LOGGER.error(f"Error withdrawing response {response_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


def _filtered_admin_response_query(form_id, args):
    """FormResponse+AppUser query with the admin list/export filters
    (is_submitted, is_withdrawn, is_test, user_id, email, name) applied.
    Test responses are included unless `is_test=false`."""
    is_submitted = args.get('is_submitted')
    is_test = args.get('is_test')
    is_withdrawn = args.get('is_withdrawn')
    user_id = args.get('user_id')
    email_search = args.get('email')
    name_search = args.get('name')

    query = db.session.query(FormResponse, AppUser).join(
        AppUser, FormResponse.user_id == AppUser.id
    ).filter(FormResponse.form_id == form_id)

    if is_submitted:
        query = query.filter(FormResponse.is_submitted == (is_submitted.lower() == 'true'))

    if is_withdrawn:
        query = query.filter(FormResponse.is_withdrawn == (is_withdrawn.lower() == 'true'))

    if is_test:
        query = query.filter(FormResponse.is_test == (is_test.lower() == 'true'))

    if user_id:
        query = query.filter(FormResponse.user_id == int(user_id))

    if email_search:
        query = query.filter(AppUser.email.ilike(f'%{email_search}%'))

    if name_search:
        query = query.filter(
            db.or_(
                AppUser.firstname.ilike(f'%{name_search}%'),
                AppUser.lastname.ilike(f'%{name_search}%')
            )
        )

    return query.order_by(FormResponse.started_timestamp.desc())


class FormResponseListAdminAPI(restful.Resource):
    """Admin endpoint to list all responses for a form with pagination"""

    @form_response_viewer_required
    def get(self, form_id, event_id):
        """Get paginated list of all responses for a form (admin only)"""
        try:
            # Verify form exists and belongs to the event the caller administers
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            if not verify_form_event(form, event_id):
                return errors.FORBIDDEN

            # Parse pagination parameters
            try:
                page = int(request.args.get('page', 1))
                per_page = int(request.args.get('per_page', 25))
                if page < 1:
                    page = 1
                if per_page < 1:
                    per_page = 25
                if per_page > 10000:
                    per_page = 10000
            except ValueError:
                return errors.INVALID_INPUT_MALFORMED_PAGINATION

            query = _filtered_admin_response_query(form_id, request.args)

            # Paginate
            paginated = query.paginate(page=page, per_page=per_page, error_out=False)
            
            # Serialize results with user information (without answers for efficiency)
            results = []
            for response, user in paginated.items:
                response_data = serialize_response_summary(response)
                response_data['user'] = {
                    'id': user.id,
                    'firstname': user.firstname,
                    'lastname': user.lastname,
                    'email': user.email,
                    'user_title': user.user_title
                }
                results.append(response_data)
            
            return {
                'pagination': {
                    'page': paginated.page,
                    'per_page': paginated.per_page,
                    'total': paginated.total,
                    'pages': paginated.pages
                },
                'responses': results
            }, 200
            
        except Exception as e:
            LOGGER.error(f"Error getting responses for form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE


def _form_name(form, language):
    translations_by_language = {t.language: t for t in form.translations}
    translation = (
        translations_by_language.get(language)
        or translations_by_language.get('en')
        or next(iter(translations_by_language.values()), None)
    )
    return translation.name if translation else f'Form {form.id}'


def _build_export_columns(form, language):
    """Ordered [{question_id, header, type, options}] for every active,
    answerable question on `form`, used as the CSV/Sheet columns."""
    questions = [
        question
        for section in form.sections if section.is_active
        for question in section.questions
        if question.is_active and question.type not in DISPLAY_ONLY_QUESTION_TYPES
    ]
    question_ids = [question.id for question in questions]

    translations_by_question = {}
    if question_ids:
        for translation in db.session.query(FormQuestionTranslation).filter(
            FormQuestionTranslation.form_question_id.in_(question_ids)
        ).all():
            translations_by_question.setdefault(
                translation.form_question_id, {}
            )[translation.language] = translation

    columns = []
    for question in questions:
        by_language = translations_by_question.get(question.id, {})
        translation = by_language.get(language) or by_language.get('en') or next(iter(by_language.values()), None)
        header = (translation.headline if translation else None) or question.key or f'Question {question.id}'
        options_by_value = {}
        if translation and translation.options:
            for option in translation.options:
                options_by_value[option.get('value')] = option.get('label', option.get('value'))
        columns.append({'question_id': question.id, 'header': header,
                        'type': question.type, 'options': options_by_value})
    return columns


def _format_export_answer(raw_value, options_by_value):
    """Choice-question values rendered as their option label, not stored value."""
    if raw_value is None:
        return ''
    parts = raw_value.split(MULTI_VALUE_SEPARATOR)
    return MULTI_VALUE_SEPARATOR.join(options_by_value.get(part, part) for part in parts)


def _build_export_row(response, user, columns, answers_by_response, include_test=False):
    if response.is_withdrawn:
        status = 'Withdrawn'
    elif response.is_submitted:
        status = 'Submitted'
    else:
        status = 'Draft'

    row = [
        f'{user.firstname} {user.lastname}'.strip(),
        user.email,
        status,
        response.started_timestamp.isoformat() if response.started_timestamp else '',
        response.submitted_timestamp.isoformat() if response.submitted_timestamp else '',
    ]
    if include_test:
        row.append('Yes' if response.is_test else 'No')
    answers = answers_by_response.get(response.id, {})
    for column in columns:
        value = answers.get(column['question_id'])
        if column.get('type') == 'user-lookup' and value is not None:
            row.append(user_lookup.format_user_lookup_entries(value, ' ; '))
        else:
            row.append(_format_export_answer(value, column['options']))
    return row


class FormResponseStatsAPI(restful.Resource):
    """Form-level response stats: counts by status, submission rate,
    completion time. Unfiltered - unlike the list/export endpoints, this
    reflects the whole form, not the admin's current search/page."""

    @form_response_viewer_required
    def get(self, form_id, event_id):
        try:
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            if not verify_form_event(form, event_id):
                return errors.FORBIDDEN

            counts = db.session.query(
                FormResponse.is_submitted, FormResponse.is_withdrawn, db.func.count(FormResponse.id)
            ).filter(
                FormResponse.form_id == form_id, FormResponse.is_test == False  # noqa: E712
            ).group_by(
                FormResponse.is_submitted, FormResponse.is_withdrawn
            ).all()

            # Withdrawn takes priority, matching the per-row status badge.
            submitted = draft = withdrawn = 0
            for is_submitted, is_withdrawn, count in counts:
                if is_withdrawn:
                    withdrawn += count
                elif is_submitted:
                    submitted += count
                else:
                    draft += count
            total = submitted + draft + withdrawn
            test_count = db.session.query(FormResponse).filter(
                FormResponse.form_id == form_id, FormResponse.is_test == True  # noqa: E712
            ).count()

            # Averaged in Python, not SQL - timestamp-subtraction aggregation
            # isn't portable to the SQLite dialect tests run against.
            timestamps = db.session.query(
                FormResponse.started_timestamp, FormResponse.submitted_timestamp
            ).filter(
                FormResponse.form_id == form_id,
                FormResponse.is_submitted == True,
                FormResponse.is_withdrawn == False,
                FormResponse.is_test == False  # noqa: E712
            ).all()

            durations = [
                (submitted_ts - started_ts).total_seconds()
                for started_ts, submitted_ts in timestamps
                if started_ts and submitted_ts
            ]
            avg_completion_seconds = sum(durations) / len(durations) if durations else None
            last_submitted = max((s for _, s in timestamps if s), default=None)

            return {
                'total': total,
                'test': test_count,
                'submitted': submitted,
                'draft': draft,
                'withdrawn': withdrawn,
                'submission_rate': round(submitted / total * 100, 1) if total else 0,
                'avg_completion_seconds': avg_completion_seconds,
                'last_submitted_timestamp': last_submitted.isoformat() if last_submitted else None,
            }, 200

        except Exception as e:
            LOGGER.error(f"Error getting response stats for form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE


class FormResponseExportAPI(restful.Resource):
    """Export every question and answer across a form's responses, as CSV or
    a shared Google Sheet. Honours the same filters as FormResponseListAdminAPI."""

    @form_response_viewer_required
    def get(self, form_id, event_id):
        try:
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            if not verify_form_event(form, event_id):
                return errors.FORBIDDEN

            export_format = request.args.get('format', 'csv')
            if export_format not in ('csv', 'sheets'):
                return errors.INVALID_EXPORT_FORMAT

            language = form.event.resolve_language(request.args.get('language'))

            include_test = request.args.get('include_test', 'false').lower() == 'true'
            query = _filtered_admin_response_query(form_id, request.args)
            if not include_test:
                query = form_system.exclude_test(query)
            rows = query.all()
            response_ids = [response.id for response, _ in rows]

            answers_by_response = {}
            if response_ids:
                answer_rows = db.session.query(
                    FormAnswer.response_id, FormAnswer.question_id, FormAnswer.value
                ).filter(
                    FormAnswer.response_id.in_(response_ids),
                    FormAnswer.is_active == True
                )
                for response_id, question_id, value in answer_rows:
                    answers_by_response.setdefault(response_id, {})[question_id] = value

            columns = _build_export_columns(form, language)
            header = ['Name', 'Email', 'Status', 'Started', 'Submitted'] + \
                (['Is Test'] if include_test else []) + \
                [column['header'] for column in columns]
            form_name = _form_name(form, language)

            if export_format == 'csv':
                def generate_csv():
                    # Streamed row by row rather than built as one big string.
                    buffer = io.StringIO()
                    writer = csv.writer(buffer)

                    writer.writerow(header)
                    yield buffer.getvalue()
                    buffer.seek(0)
                    buffer.truncate(0)

                    for response, user in rows:
                        writer.writerow(_build_export_row(response, user, columns, answers_by_response, include_test))
                        yield buffer.getvalue()
                        buffer.seek(0)
                        buffer.truncate(0)

                filename = re.sub(r'[^A-Za-z0-9_-]+', '_', form_name).strip('_') or f'form-{form.id}'
                return Response(
                    stream_with_context(generate_csv()),
                    mimetype='text/csv',
                    headers={'Content-Disposition': f'attachment; filename="{filename}_responses.csv"'}
                )

            # Sheets needs the full row matrix up front to batch-write it.
            data_rows = [_build_export_row(response, user, columns, answers_by_response, include_test) for response, user in rows]
            requester = user_repository.get_by_id(g.current_user['id'])

            from config import GCP_DOCS_WORKING_FOLDER_ID
            from app.documents.google_client import build_default_client, GoogleApiError
            try:
                client = build_default_client(working_folder_id=GCP_DOCS_WORKING_FOLDER_ID)
                url = client.create_spreadsheet(
                    title=f'{form_name} Responses',
                    rows=[header] + data_rows,
                    share_with_email=requester.email,
                )
            except GoogleApiError as e:
                LOGGER.error(f"Error creating export spreadsheet for form {form_id}: {str(e)}")
                message = str(e) or errors.EXPORT_GOOGLE_SHEETS_FAILED[0]['message']
                return {'message': message}, 502

            return {'url': url}, 200

        except Exception as e:
            LOGGER.error(f"Error exporting responses for form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE


def _delete_response(response):
    """Delete `response` and what depends on it. The caller commits."""
    # Reviews of this response are meaningless without it. Responses to
    # other forms that merely link to it (e.g. for prepopulation) belong
    # to someone's separate submission, so they only lose the link.
    linked_responses = db.session.query(FormResponse).filter_by(
        linked_response_id=response.id
    ).all()
    for linked in linked_responses:
        if linked.form.form_type == 'review':
            db.session.delete(linked)
        else:
            linked.linked_response_id = None
    db.session.query(FormResponse).filter_by(
        parent_response_id=response.id
    ).update({FormResponse.parent_response_id: None}, synchronize_session=False)

    db.session.delete(response)


class FormResponseDetailAdminAPI(restful.Resource):
    """Admin endpoint to retrieve full details of a single response"""
    
    @form_response_viewer_required
    def get(self, form_id, response_id, event_id):
        """Get detailed response including answers and linked response (admin only)"""
        try:
            # Verify form exists and belongs to the event the caller administers
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            if not verify_form_event(form, event_id):
                return errors.FORBIDDEN

            # Get response with user information
            result = db.session.query(FormResponse, AppUser).join(
                AppUser, FormResponse.user_id == AppUser.id
            ).filter(
                FormResponse.id == response_id,
                FormResponse.form_id == form_id
            ).first()
            
            if not result:
                return _error('Response not found', 404)
            
            response, user = result
            
            # Serialize with full details including linked response
            response_data = serialize_response_with_linked(response)
            
            # Add user information
            response_data['user'] = {
                'id': user.id,
                'firstname': user.firstname,
                'lastname': user.lastname,
                'email': user.email,
                'user_title': user.user_title
            }
            
            # Add linked response user information if linked response exists
            if response_data['linked_response'] and response.linked_response:
                linked_user = db.session.query(AppUser).filter_by(
                    id=response.linked_response.user_id
                ).first()
                if linked_user:
                    response_data['linked_response']['user'] = {
                        'id': linked_user.id,
                        'firstname': linked_user.firstname,
                        'lastname': linked_user.lastname,
                        'email': linked_user.email,
                        'user_title': linked_user.user_title
                    }
            
            return response_data, 200
            
        except Exception as e:
            LOGGER.error(f"Error getting response detail {response_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE

    @event_admin_required
    def delete(self, form_id, response_id, event_id):
        """Permanently delete a response and email its respondent."""
        try:
            response = _get_response_for_event(response_id, form_id, event_id)
            if not response:
                return _error('Response not found', 404)

            form = response.form
            # Real reviews are created and removed through reviewer assignment,
            # and their respondent is a reviewer, not an applicant.
            if form.form_type == 'review' and not response.is_test:
                return _error('Review responses cannot be deleted here', 400)

            user = response.user
            event = form.event
            is_test = response.is_test
            form_name = _form_name(form, user_language_for_event(user, event))

            _delete_response(response)
            db.session.flush()

            email_sent = False
            if not is_test:
                # A broken template or outbox insert failure must not prevent deleting
                # the response; report email_sent=False so the admin can follow up by hand.
                email_sent = True
                try:
                    with db.session.begin_nested():
                        queue_email('form-response-deleted', user, event=event, context={'form': {'name': form_name}})
                        db.session.flush()
                except Exception as e:
                    LOGGER.error(f"Failed to queue response deletion email to user {user.id}: {str(e)}")
                    email_sent = False

            db.session.commit()

        except Exception as e:
            LOGGER.error(f"Error deleting response {response_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE

        # Test responses belong to a tester, who has no use for a deletion notice.
        # is_test tells the client no email was due, so email_sent=False isn't a failure.
        if is_test:
            return {'email_sent': False, 'is_test': True}, 200

        return {'email_sent': email_sent}, 200


class FormTestResponsesAPI(restful.Resource):
    """Admin endpoint to remove every test response of a form."""

    @event_admin_required
    def delete(self, form_id, event_id):
        """Permanently delete the form's test responses. No emails are sent."""
        try:
            form = db.session.query(Form).filter_by(id=form_id).first()
            if not form:
                return errors.FORM_NOT_FOUND
            if not verify_form_event(form, event_id):
                return errors.FORBIDDEN

            test_responses = db.session.query(FormResponse).filter_by(
                form_id=form_id, is_test=True
            ).all()
            for response in test_responses:
                _delete_response(response)
            db.session.commit()
            return {'deleted': len(test_responses)}, 200

        except Exception as e:
            LOGGER.error(f"Error deleting test responses of form {form_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


class EventFormConfigAPI(restful.Resource):
    """Returns form system configuration for all form types for an event."""

    @staticmethod
    def _typed_form_data(form):
        if form is None:
            return {'system': 'new', 'form_id': None}
        response_count = form_system.exclude_test(db.session.query(FormResponse).filter_by(
            form_id=form.id, is_submitted=True
        )).count()
        name_trans = translation_for(form, 'en')
        return {
            'system': 'new',
            'form_id': form.id,
            'form_name': name_trans.name if name_trans else None,
            'is_open': form.is_open,
            'test_mode': form.test_mode,
            'test_response_count': _test_response_counts([form.id]).get(form.id, 0),
            'is_active': form.is_active,
            'response_count': response_count
        }

    @staticmethod
    def _review_data(event):
        stages_data = []
        for review_form in form_system.get_review_forms(event):
            total_assignments = form_system.exclude_test(db.session.query(FormResponse).filter_by(
                form_id=review_form.id
            )).count()
            completed_assignments = form_system.exclude_test(db.session.query(FormResponse).filter_by(
                form_id=review_form.id, is_submitted=True
            )).count()
            name_trans = translation_for(review_form, 'en')
            stages_data.append({
                'stage': review_form.stage,
                'form_id': review_form.id,
                'form_name': name_trans.name if name_trans else None,
                'is_active': review_form.is_active,
                'is_open': review_form.is_open,
                'num_reviews_required': review_setting(review_form, 'num_reviews_required'),
                'completed_count': completed_assignments,
                'total_count': total_assignments
            })
        active = form_system.get_active_review_form(event)
        active_name = translation_for(active, 'en') if active else None
        return {
            'system': 'new',
            'form_id': active.id if active else None,
            'form_name': active_name.name if active_name else None,
            'stages': stages_data
        }

    @event_admin_required
    def get(self, event_id):
        """Get form system config for all types (old vs new, form IDs, stages)."""
        try:
            event = event_repository.get_by_id(event_id)
            if not event:
                return errors.EVENT_NOT_FOUND

            legacy_app_form = db.session.query(ApplicationForm).filter_by(
                event_id=event_id
            ).first()

            if event.uses_new_forms:
                application_data = self._typed_form_data(form_system.get_application_form(event))
                review_data = self._review_data(event)
                registration_data = self._typed_form_data(form_system.get_registration_form(event))
            else:
                legacy_review_form = None
                if legacy_app_form:
                    legacy_review_form = db.session.query(ReviewForm).filter_by(
                        application_form_id=legacy_app_form.id
                    ).first()
                legacy_reg_form = db.session.query(RegistrationForm).filter_by(
                    event_id=event_id
                ).first()
                application_data = {
                    'system': 'old',
                    'legacy_form_id': legacy_app_form.id if legacy_app_form else None
                }
                review_data = {
                    'system': 'old',
                    'legacy_form_id': legacy_review_form.id if legacy_review_form else None
                }
                registration_data = {
                    'system': 'old',
                    'legacy_form_id': legacy_reg_form.id if legacy_reg_form else None
                }

            # --- Generic Forms (form_type=NULL) ---
            generic_forms = db.session.query(Form).filter(
                Form.event_id == event_id,
                Form.form_type == None
            ).order_by(Form.created_at.desc()).all()

            generic_forms_data = []
            for gf in generic_forms:
                name_trans = translation_for(gf, 'en')
                response_count = db.session.query(FormResponse).filter_by(
                    form_id=gf.id
                ).count()
                generic_forms_data.append({
                    'id': gf.id,
                    'name': name_trans.name if name_trans else None,
                    'is_active': gf.is_active,
                    'response_count': response_count
                })

            # --- Survey ---
            survey_data = None
            if event and (event.survey_form_id or event.survey_open):
                survey_form_name = None
                if event.survey_form_id:
                    survey_form = db.session.query(Form).filter_by(id=event.survey_form_id).first()
                    if survey_form:
                        name_trans = translation_for(survey_form, 'en')
                        survey_form_name = name_trans.name if name_trans else None
                survey_data = {
                    'form_id': event.survey_form_id,
                    'form_name': survey_form_name,
                    'survey_open': event.survey_open.strftime('%Y-%m-%dT%H:%M:%S') if event.survey_open is not None else None
                }

            return {
                'uses_new_forms': event.uses_new_forms,
                'application': application_data,
                'review': review_data,
                'registration': registration_data,
                'generic_forms': generic_forms_data,
                'survey': survey_data
            }, 200

        except Exception as e:
            LOGGER.error(f"Error getting form config for event {event_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE

    @event_admin_required
    def put(self, event_id):
        """Switch the event between the new and legacy form systems."""
        args = request.get_json() or {}
        if not isinstance(args.get('uses_new_forms'), bool):
            return _error('uses_new_forms must be true or false', 400)

        event = event_repository.get_by_id(event_id)
        if not event:
            return errors.EVENT_NOT_FOUND

        event.uses_new_forms = args['uses_new_forms']
        db.session.commit()
        return {'uses_new_forms': event.uses_new_forms}, 200


class EventFormResponsesSummaryAPI(restful.Resource):
    """Every form in an event with its response counts, for the read-only
    responses page. Carries no form definitions or settings, so it is safe to
    expose to form-viewers as well as admins."""

    @form_response_viewer_required
    def get(self, event_id):
        try:
            event = event_repository.get_by_id(event_id)
            language = event.resolve_language(request.args.get('language')) if event else 'en'

            forms = db.session.query(Form).filter(Form.event_id == event_id).all()
            form_ids = [form.id for form in forms]

            counts = {}
            if form_ids:
                rows = db.session.query(
                    FormResponse.form_id, FormResponse.is_submitted, FormResponse.is_withdrawn,
                    db.func.count(FormResponse.id)
                ).filter(
                    FormResponse.form_id.in_(form_ids), FormResponse.is_test == False  # noqa: E712
                ).group_by(
                    FormResponse.form_id, FormResponse.is_submitted, FormResponse.is_withdrawn
                ).all()
                for form_id, is_submitted, is_withdrawn, count in rows:
                    form_counts = counts.setdefault(form_id, {'total': 0, 'submitted': 0})
                    form_counts['total'] += count
                    if is_submitted and not is_withdrawn:
                        form_counts['submitted'] += count

            survey_form_id = event.survey_form_id if event else None
            type_order = {'application': 0, 'review': 1, 'registration': 2}

            def sort_key(form):
                return (
                    type_order.get(form.form_type, 3),
                    form.stage or 0,
                    -(form.created_at.timestamp() if form.created_at else 0),
                )

            forms_data = []
            for form in sorted(forms, key=sort_key):
                name_trans = translation_for(form, language)
                form_counts = counts.get(form.id, {'total': 0, 'submitted': 0})
                forms_data.append({
                    'id': form.id,
                    'form_type': form.form_type,
                    'stage': form.stage,
                    'name': name_trans.name if name_trans else None,
                    'is_active': form.is_active,
                    'is_open': form.is_open,
                    'is_survey': form.id == survey_form_id,
                    'response_count': form_counts['total'],
                    'submitted_count': form_counts['submitted'],
                })

            return {'forms': forms_data}, 200

        except Exception as e:
            LOGGER.error(f"Error getting form responses summary for event {event_id}: {str(e)}")
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE


class EventSurveyFormAPI(restful.Resource):
    """Assigns an existing Form as an event's post-event survey, and when it opens."""

    @event_admin_required
    def put(self, event_id):
        req_parser = reqparse.RequestParser()
        req_parser.add_argument('form_id', type=int, required=False)
        req_parser.add_argument('survey_open', type=str, required=False)
        args = req_parser.parse_args()

        event = event_repository.get_by_id(event_id)
        if not event:
            return errors.EVENT_NOT_FOUND

        form_id = args['form_id']
        if form_id is not None:
            form = db.session.query(Form).filter_by(id=form_id, event_id=event_id).first()
            if not form:
                return errors.FORM_NOT_FOUND_BY_ID

        survey_open = None
        if args['survey_open']:
            try:
                survey_open = datetime.strptime(args['survey_open'], '%Y-%m-%dT%H:%M:%S')
            except ValueError:
                try:
                    survey_open = datetime.strptime(args['survey_open'], '%Y-%m-%dT%H:%M')
                except ValueError:
                    return errors.INVALID_SURVEY_OPEN

        event.set_survey_form_id(form_id)
        event.set_survey_open(survey_open)
        db.session.commit()

        return {
            'survey_form_id': event.survey_form_id,
            'survey_open': event.survey_open.strftime('%Y-%m-%dT%H:%M:%S') if event.survey_open is not None else None
        }, 200


def _ensure_reviewer_role(user_id, event_id):
    """Give the user the reviewer role for the event if they don't have it, so
    the review pages and reviewer tags work for them. The caller commits."""
    existing_role = db.session.query(EventRole).filter_by(
        role='reviewer', user_id=user_id, event_id=event_id
    ).first()
    if not existing_role:
        db.session.add(EventRole('reviewer', user_id, event_id))


def _test_assignment_error(review_form, reviewer):
    """Error response if `reviewer` can't be given test reviews of
    `review_form`, else None."""
    if review_form.is_open or not review_form.test_mode:
        return _error('Test reviews can only be assigned while the review form is in Testing', 400)
    if not reviewer.is_form_tester(review_form.event_id):
        return _error('Test reviews can only be assigned to users with the form-tester role', 400)
    return None


class FormReviewAssignmentAPI(restful.Resource):
    """
    Manage review assignments for new-style review forms.

    A review assignment is simply a FormResponse (with no answers yet) on the
    review Form whose linked_response_id points to the applicant's FormResponse.
    This avoids any new model: assignment = pre-created unfilled FormResponse.
    """

    @event_admin_required
    def get(self, form_id, event_id):
        """Return per-reviewer allocation and completion counts, with reviewer tags."""
        try:
            # event_id is scoped into the lookup so an admin of another event
            # cannot address this event's review form.
            review_form = db.session.query(Form).filter_by(
                id=form_id, form_type='review', event_id=event_id
            ).first()
            if not review_form:
                return errors.FORM_NOT_FOUND

            rows = (
                db.session.query(
                    AppUser,
                    db.func.count(FormResponse.id).label('reviews_allocated'),
                    db.func.sum(
                        db.case([(FormResponse.is_submitted == True, 1)], else_=0)
                    ).label('reviews_completed')
                )
                .join(FormResponse, FormResponse.user_id == AppUser.id)
                .filter(
                    FormResponse.form_id == form_id,
                    FormResponse.is_withdrawn == False,
                    FormResponse.is_test == False  # noqa: E712
                )
                .group_by(AppUser.id)
                .all()
            )

            # Reviewers with nothing assigned yet have no review responses to
            # join on, so they come from their event role. Without them, a
            # reviewer just added with 0 reviews has no row to assign from.
            assigned_ids = {user.id for user, _, _ in rows}
            unassigned_reviewers = (
                db.session.query(AppUser)
                .join(EventRole, EventRole.user_id == AppUser.id)
                .filter(EventRole.event_id == event_id, EventRole.role == 'reviewer')
                .order_by(AppUser.id)
                .all()
            )
            rows += [(user, 0, 0) for user in unassigned_reviewers if user.id not in assigned_ids]

            # Load all reviewer tags for this event once to avoid N+1 queries
            reviewer_tags = db.session.query(ReviewerTag).filter_by(
                event_id=event_id
            ).all()

            def _tags_for_reviewer(reviewer_user_id):
                language = 'en'
                result = []
                for rt in reviewer_tags:
                    if rt.reviewer_user_id != reviewer_user_id:
                        continue
                    translation = rt.tag.get_translation(language)
                    if translation is None:
                        translation = translation_for(rt.tag, 'en')
                    result.append({
                        'id': rt.tag_id,
                        'name': translation.name if translation else '',
                        'description': translation.description if translation else ''
                    })
                return result

            result = []
            for user, allocated, completed in rows:
                result.append({
                    'reviewer_user_id': user.id,
                    'email': user.email,
                    'firstname': user.firstname,
                    'lastname': user.lastname,
                    'user_title': user.user_title,
                    'reviews_allocated': allocated,
                    'reviews_completed': int(completed) if completed else 0,
                    'tags': _tags_for_reviewer(user.id)
                })
            return result, 200

        except Exception as e:
            LOGGER.error('Error getting review assignments for form {}: {}'.format(form_id, str(e)))
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE

    @event_admin_required
    def post(self, form_id, event_id):
        """Assign N reviews to a reviewer, optionally filtered by response tags."""
        try:
            args = request.get_json()
            reviewer_user_email = args.get('reviewer_user_email')
            num_reviews = args.get('num_reviews', 0)
            tag_ids = args.get('tag_ids') or []
            is_test = bool(args.get('test'))

            # event_id is scoped into the lookup so an admin of another event
            # cannot address this event's review form.
            review_form = db.session.query(Form).filter_by(
                id=form_id, form_type='review', event_id=event_id
            ).first()
            if not review_form:
                return errors.FORM_NOT_FOUND

            if not review_form.linked_form_id:
                return _error('Review form has no linked application form', 400)

            reviewer = user_repository.get_by_email(reviewer_user_email, g.organisation.id)
            if reviewer is None:
                return errors.USER_NOT_FOUND

            if is_test:
                test_error = _test_assignment_error(review_form, reviewer)
                if test_error:
                    return test_error

            # Clamp: a negative num_reviews makes random.sample raise.
            try:
                num_reviews = max(0, int(num_reviews))
            except (TypeError, ValueError):
                return _error('num_reviews must be a number', 400)

            reviewer_id = reviewer.id

            _ensure_reviewer_role(reviewer_id, event_id)

            num_reviews_required = review_setting(review_form, 'num_reviews_required')

            # Merge explicitly requested tags with the reviewer's own tags
            reviewer_tags = db.session.query(ReviewerTag).filter_by(
                event_id=event_id, reviewer_user_id=reviewer_id
            ).all()
            reviewer_tag_ids = [rt.tag_id for rt in reviewer_tags]
            filter_tag_ids = list(set(tag_ids) | set(reviewer_tag_ids))

            # All submitted, non-withdrawn application responses excluding the reviewer's own
            candidate_query = db.session.query(FormResponse).filter(
                FormResponse.form_id == review_form.linked_form_id,
                FormResponse.is_submitted == True,
                FormResponse.is_withdrawn == False,
                FormResponse.user_id != reviewer_id
            )
            # Test reviews may cover any application; real ones only real applications.
            if not is_test:
                candidate_query = form_system.exclude_test(candidate_query)
            candidate_app_responses = candidate_query.all()

            # Apply tag filtering: response must have ALL selected tags
            if filter_tag_ids:
                filtered = []
                for resp in candidate_app_responses:
                    resp_tag_ids = [rt.tag_id for rt in resp.response_tags]
                    if all(t in resp_tag_ids for t in filter_tag_ids):
                        filtered.append(resp)
                candidate_app_responses = filtered

            # Responses already at the required reviewer count. Test reviews
            # have no cap, so several testers can review the same application.
            fully_assigned_ids = set()
            if not is_test:
                fully_assigned_ids = set(
                    row[0]
                    for row in db.session.query(FormResponse.linked_response_id)
                    .filter(
                        FormResponse.form_id == form_id,
                        FormResponse.is_withdrawn == False,
                        FormResponse.is_test == False  # noqa: E712
                    )
                    .group_by(FormResponse.linked_response_id)
                    .having(db.func.count(FormResponse.id) >= num_reviews_required)
                    .all()
                )

            # Responses already assigned to this reviewer. A test assignment
            # skips any review of the reviewer's; a real one ignores test reviews.
            already_assigned_query = db.session.query(FormResponse.linked_response_id).filter(
                FormResponse.form_id == form_id,
                FormResponse.user_id == reviewer_id,
                FormResponse.is_withdrawn == False
            )
            if not is_test:
                already_assigned_query = form_system.exclude_test(already_assigned_query)
            already_assigned_ids = set(row[0] for row in already_assigned_query.all())

            eligible_ids = [
                r.id for r in candidate_app_responses
                if r.id not in fully_assigned_ids and r.id not in already_assigned_ids
            ]

            to_assign = random.sample(eligible_ids, min(len(eligible_ids), num_reviews))

            for app_response_id in to_assign:
                assignment = FormResponse(
                    form_id=form_id,
                    user_id=reviewer_id,
                    linked_response_id=app_response_id
                )
                assignment.is_test = is_test
                db.session.add(assignment)

            if len(to_assign) > 0:
                event = event_repository.get_by_id(event_id)
                queue_email('reviews-assigned', reviewer, event=event,
                            context={'reviews': len(to_assign)})

            db.session.commit()

            return {'reviews_assigned': len(to_assign)}, 201

        except Exception as e:
            LOGGER.error('Error assigning reviews for form {}: {}'.format(form_id, str(e)))
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE

    @event_admin_required
    def delete(self, form_id, event_id):
        """Remove up to N unstarted (no answers) review assignments, optionally filtered by tags."""
        try:
            args = request.get_json()
            reviewer_user_email = args.get('reviewer_user_email')
            num_reviews = args.get('num_reviews', 0)
            tag_ids = args.get('tag_ids') or []

            # event_id is scoped into the lookup so an admin of another event
            # cannot address this event's review form.
            review_form = db.session.query(Form).filter_by(
                id=form_id, form_type='review', event_id=event_id
            ).first()
            if not review_form:
                return errors.FORM_NOT_FOUND

            reviewer = user_repository.get_by_email(reviewer_user_email, g.organisation.id)
            if reviewer is None:
                return errors.USER_NOT_FOUND

            # Unstarted = not submitted and has no answers
            unstarted = (
                db.session.query(FormResponse)
                .filter(
                    FormResponse.form_id == form_id,
                    FormResponse.user_id == reviewer.id,
                    FormResponse.is_submitted == False,
                    FormResponse.is_withdrawn == False
                )
                .all()
            )
            unstarted = [r for r in unstarted if len(r.answers) == 0]

            # Apply tag filter: only remove assignments whose linked response has all selected tags
            if tag_ids:
                def _has_all_tags(assignment):
                    if not assignment.linked_response_id:
                        return False
                    linked = db.session.query(FormResponse).get(assignment.linked_response_id)
                    if not linked:
                        return False
                    resp_tag_ids = [rt.tag_id for rt in linked.response_tags]
                    return all(t in resp_tag_ids for t in tag_ids)
                unstarted = [r for r in unstarted if _has_all_tags(r)]

            # Guard before the loop: a post-increment check here would delete one
            # assignment even when num_reviews is 0.
            try:
                num_reviews = int(num_reviews)
            except (TypeError, ValueError):
                return _error('num_reviews must be a number', 400)
            if num_reviews <= 0:
                return {'num_deleted': 0}, 200

            counter = 0
            for response in unstarted:
                if counter >= num_reviews:
                    break
                db.session.delete(response)
                counter += 1

            db.session.commit()
            return {'num_deleted': counter}, 200

        except Exception as e:
            LOGGER.error('Error removing review assignments for form {}: {}'.format(form_id, str(e)))
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


class FormResponseTagAPI(restful.Resource):
    """Add or remove tags from a FormResponse (application response)."""

    @event_admin_required
    def post(self, form_id, response_id, event_id):
        """Add a tag to a FormResponse."""
        try:
            args = request.get_json()
            tag_id = args.get('tag_id')
            if not tag_id:
                return _error('tag_id is required', 400)

            form_response = _get_response_for_event(response_id, form_id, event_id)
            if not form_response:
                return errors.OBJECT_NOT_FOUND

            tag = tag_repository.get_by_id(tag_id)
            if not tag:
                return errors.TAG_NOT_FOUND
            if tag.event_id != event_id:
                return errors.FORBIDDEN

            existing = db.session.query(FormResponseTag).filter_by(
                form_response_id=response_id, tag_id=tag_id
            ).first()
            if existing:
                return _error('Tag already applied to this response', 400)

            frt = FormResponseTag(form_response_id=response_id, tag_id=tag_id)
            db.session.add(frt)
            db.session.commit()

            translation = translation_for(tag, 'en')
            return {
                'id': frt.id,
                'form_response_id': frt.form_response_id,
                'tag_id': frt.tag_id,
                'name': translation.name if translation else '',
                'description': translation.description if translation else ''
            }, 201

        except Exception as e:
            LOGGER.error('Error adding tag to form response {}: {}'.format(response_id, str(e)))
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE

    @event_admin_required
    def delete(self, form_id, response_id, event_id):
        """Remove a tag from a FormResponse."""
        try:
            args = request.get_json()
            tag_id = args.get('tag_id')
            if not tag_id:
                return _error('tag_id is required', 400)

            if not _get_response_for_event(response_id, form_id, event_id):
                return errors.OBJECT_NOT_FOUND

            frt = db.session.query(FormResponseTag).filter_by(
                form_response_id=response_id, tag_id=tag_id
            ).first()
            if not frt:
                return errors.OBJECT_NOT_FOUND

            db.session.delete(frt)
            db.session.commit()
            return {}, 200

        except Exception as e:
            LOGGER.error('Error removing tag from form response {}: {}'.format(response_id, str(e)))
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


class FormResponseAdminUpdateAPI(restful.Resource):
    """Admin endpoint to update response status (submit/withdraw/unsubmit/unwithdraw)."""

    @event_admin_required
    def patch(self, form_id, response_id, event_id):
        try:
            response = _get_response_for_event(response_id, form_id, event_id)
            if not response:
                return _error('Response not found', 404)

            args = request.get_json() or {}

            if args.get('is_submitted') and args.get('is_withdrawn'):
                return _error('A response cannot be both submitted and withdrawn', 400)

            if 'is_submitted' in args:
                response.is_submitted = bool(args['is_submitted'])
                if response.is_submitted:
                    if not response.submitted_timestamp:
                        response.submitted_timestamp = datetime.now()
                    response.is_withdrawn = False
                    response.withdrawn_timestamp = None
                else:
                    response.submitted_timestamp = None

            if 'is_withdrawn' in args:
                response.is_withdrawn = bool(args['is_withdrawn'])
                if response.is_withdrawn:
                    if not response.withdrawn_timestamp:
                        response.withdrawn_timestamp = datetime.now()
                    response.is_submitted = False
                    response.submitted_timestamp = None
                else:
                    response.withdrawn_timestamp = None

            db.session.commit()
            return serialize_response(response), 200

        except Exception as e:
            LOGGER.error('Error updating response {} status: {}'.format(response_id, str(e)))
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


class FormResponseReviewsAdminAPI(restful.Resource):
    """Admin endpoints to list, assign, and remove reviewers for a specific application response."""

    def _get_review_form(self, form_id, event_id):
        """The active review stage, provided it reviews application form `form_id`."""
        review_form = form_system.get_active_review_form(event_id)
        if review_form is None or review_form.linked_form_id != form_id:
            return None
        return review_form

    @event_admin_required
    def get(self, form_id, response_id, event_id):
        """List all review assignments (reviewer + status) for an application response."""
        try:
            review_form = self._get_review_form(form_id, event_id)
            if not review_form:
                return [], 200

            rows = (
                db.session.query(FormResponse, AppUser)
                .join(AppUser, FormResponse.user_id == AppUser.id)
                .filter(
                    FormResponse.form_id == review_form.id,
                    FormResponse.linked_response_id == response_id,
                    FormResponse.is_withdrawn == False
                )
                .all()
            )

            language = request.args.get('language') or 'en'
            return [
                {
                    'review_response_id': rr.id,
                    'reviewer_user_id': reviewer.id,
                    'user_title': reviewer.user_title,
                    'firstname': reviewer.firstname,
                    'lastname': reviewer.lastname,
                    'email': reviewer.email,
                    'is_submitted': rr.is_submitted,
                    'is_test': rr.is_test,
                    'submitted_timestamp': rr.submitted_timestamp.isoformat() if rr.submitted_timestamp else None,
                    'status': review_status(rr),
                    'total_score': rr.calculate_score(),
                    'answers': serialize_review(rr, language)['answers'],
                }
                for rr, reviewer in rows
            ], 200

        except Exception as e:
            LOGGER.error('Error getting reviews for response {}: {}'.format(response_id, str(e)))
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE

    @event_admin_required
    def post(self, form_id, response_id, event_id):
        """Assign a reviewer to an application response by email."""
        try:
            args = request.get_json() or {}
            reviewer_email = args.get('reviewer_email', '').strip()
            if not reviewer_email:
                return _error('reviewer_email is required', 400)

            reviewer = user_repository.get_by_email(reviewer_email, g.organisation.id)
            if not reviewer:
                return _error('No user found with that email address', 404)

            review_form = self._get_review_form(form_id, event_id)
            if not review_form:
                return _error('No review form is configured for this event', 404)

            application = _get_response_for_event(response_id, form_id, event_id)
            if not application:
                return errors.OBJECT_NOT_FOUND
            if application.user_id == reviewer.id:
                return _error('Applicants cannot review their own application', 400)

            is_test = bool(args.get('test'))
            if is_test:
                test_error = _test_assignment_error(review_form, reviewer)
                if test_error:
                    return test_error

            existing_query = db.session.query(FormResponse).filter_by(
                form_id=review_form.id,
                user_id=reviewer.id,
                linked_response_id=response_id,
                is_withdrawn=False
            )
            # A test assignment counts any review by the reviewer; a real one
            # ignores their test reviews.
            if not is_test:
                existing_query = form_system.exclude_test(existing_query)
            if existing_query.first():
                return _error('This reviewer is already assigned', 400)

            _ensure_reviewer_role(reviewer.id, event_id)
            review_response = FormResponse(
                form_id=review_form.id,
                user_id=reviewer.id,
                language='en',
                linked_response_id=response_id
            )
            review_response.is_test = is_test
            db.session.add(review_response)

            event = event_repository.get_by_id(event_id)
            queue_email('reviews-assigned', reviewer, event=event, context={'reviews': 1})
            db.session.commit()

            return {
                'review_response_id': review_response.id,
                'reviewer_user_id': reviewer.id,
                'user_title': reviewer.user_title,
                'firstname': reviewer.firstname,
                'lastname': reviewer.lastname,
                'email': reviewer.email,
                'is_submitted': False,
                'is_test': is_test,
                'submitted_timestamp': None
            }, 201

        except Exception as e:
            LOGGER.error('Error assigning reviewer to response {}: {}'.format(response_id, str(e)))
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE

    @event_admin_required
    def delete(self, form_id, response_id, event_id):
        """Remove a not-yet-submitted reviewer assignment."""
        try:
            args = request.get_json() or {}
            reviewer_user_id = args.get('reviewer_user_id')
            if not reviewer_user_id:
                return _error('reviewer_user_id is required', 400)

            review_form = self._get_review_form(form_id, event_id)
            if not review_form:
                return errors.FORM_NOT_FOUND

            review_response = db.session.query(FormResponse).filter_by(
                form_id=review_form.id,
                user_id=reviewer_user_id,
                linked_response_id=response_id,
                is_test=bool(args.get('is_test'))
            ).first()
            if not review_response:
                return errors.OBJECT_NOT_FOUND

            if review_response.is_submitted and not review_response.is_test:
                return _error('Cannot remove a reviewer who has already submitted their review', 400)

            db.session.delete(review_response)
            db.session.commit()
            return {}, 200

        except Exception as e:
            LOGGER.error('Error removing reviewer from response {}: {}'.format(response_id, str(e)))
            LOGGER.error(traceback.format_exc())
            db.session.rollback()
            return errors.DB_NOT_AVAILABLE


class FormReviewSummaryAPI(restful.Resource):
    """Count unallocated reviews for a new-style review form, optionally filtered by response tags."""

    @event_admin_required
    def get(self, form_id, event_id):
        try:
            # event_id is scoped into the lookup so an admin of another event
            # cannot address this event's review form.
            review_form = db.session.query(Form).filter_by(
                id=form_id, form_type='review', event_id=event_id
            ).first()
            if not review_form:
                return errors.FORM_NOT_FOUND

            parser = reqparse.RequestParser()
            parser.add_argument('tags[]', type=int, action='append', location='args')
            tag_ids = parser.parse_args()['tags[]'] or []

            return {'reviews_unallocated': count_unallocated_reviews(review_form, tag_ids)}, 200

        except Exception as e:
            LOGGER.error('Error getting review summary for form {}: {}'.format(form_id, str(e)))
            LOGGER.error(traceback.format_exc())
            return errors.DB_NOT_AVAILABLE
