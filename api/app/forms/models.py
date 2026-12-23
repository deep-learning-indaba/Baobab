from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import column_property
import json
import re
import enum
from typing import Tuple, Optional

from app import db, LOGGER
from app.utils import misc
from app.utils.language import translation_for


class DependencyOperator(str, enum.Enum):
    """Operators for dependency conditions"""
    # Comparison operators
    EQUALS = 'EQUALS'
    NOT_EQUALS = 'NOT_EQUALS'
    IN = 'IN'
    NOT_IN = 'NOT_IN'
    
    # Numeric operators
    GREATER_THAN = 'GREATER_THAN'
    LESS_THAN = 'LESS_THAN'
    GREATER_THAN_OR_EQUAL = 'GREATER_THAN_OR_EQUAL'
    LESS_THAN_OR_EQUAL = 'LESS_THAN_OR_EQUAL'
    BETWEEN = 'BETWEEN'
    
    # Text operators
    CONTAINS = 'CONTAINS'
    STARTS_WITH = 'STARTS_WITH'
    ENDS_WITH = 'ENDS_WITH'
    REGEX = 'REGEX'
    
    # Boolean operators
    IS_EMPTY = 'IS_EMPTY'
    IS_NOT_EMPTY = 'IS_NOT_EMPTY'
    
    # Logical operators
    AND = 'AND'
    OR = 'OR'
    NOT = 'NOT'


class DependencyEvaluator:
    """Evaluates dependency expressions against answer values"""
    
    @staticmethod
    def evaluate(expression: dict, answers_dict: dict) -> bool:
        """
        Evaluate a dependency expression.
        
        Args:
            expression: The dependency expression (JSON structure)
            answers_dict: Dictionary mapping question_id to answer value
                         {question_id: "value"}
        
        Returns:
            bool: True if the condition is satisfied, False otherwise
        
        Example expressions:
            # Simple condition
            {"question_id": 123, "operator": "EQUALS", "values": ["yes"]}
            
            # Complex condition with AND
            {
                "operator": "AND",
                "conditions": [
                    {"question_id": 123, "operator": "IN", "values": ["1", "2"]},
                    {"question_id": 456, "operator": "EQUALS", "values": ["X"]}
                ]
            }
        """
        if not expression:
            return True
        
        operator = expression.get('operator')
        
        # Handle logical operators (AND, OR, NOT)
        if operator in [DependencyOperator.AND.value, DependencyOperator.OR.value, DependencyOperator.NOT.value]:
            return DependencyEvaluator._evaluate_logical(expression, answers_dict)
        
        # Handle leaf condition
        return DependencyEvaluator._evaluate_condition(expression, answers_dict)
    
    @staticmethod
    def _evaluate_logical(expression: dict, answers_dict: dict) -> bool:
        """Evaluate logical operators (AND, OR, NOT)"""
        operator = expression.get('operator')
        conditions = expression.get('conditions', [])
        
        if operator == DependencyOperator.AND.value:
            return all(DependencyEvaluator.evaluate(cond, answers_dict) for cond in conditions)
        
        elif operator == DependencyOperator.OR.value:
            return any(DependencyEvaluator.evaluate(cond, answers_dict) for cond in conditions)
        
        elif operator == DependencyOperator.NOT.value:
            if len(conditions) != 1:
                LOGGER.warning(f"NOT operator expects exactly 1 condition, got {len(conditions)}")
                return False
            return not DependencyEvaluator.evaluate(conditions[0], answers_dict)
        
        return False
    
    @staticmethod
    def _evaluate_condition(expression: dict, answers_dict: dict) -> bool:
        """Evaluate a single condition"""
        question_id = expression.get('question_id')
        operator = expression.get('operator')
        values = expression.get('values', [])
        
        if question_id is None:
            LOGGER.warning("Dependency condition missing question_id")
            return False
        
        # Get the answer value for this question
        answer_value = answers_dict.get(question_id)
        
        # Handle IS_EMPTY and IS_NOT_EMPTY
        if operator == DependencyOperator.IS_EMPTY.value:
            return not answer_value or answer_value.strip() == ''
        
        if operator == DependencyOperator.IS_NOT_EMPTY.value:
            return bool(answer_value and answer_value.strip())
        
        # If no answer exists, condition fails (except for empty checks above)
        if answer_value is None:
            return False
        
        # Comparison operators
        if operator == DependencyOperator.EQUALS.value:
            return len(values) > 0 and answer_value == values[0]
        
        if operator == DependencyOperator.NOT_EQUALS.value:
            return len(values) > 0 and answer_value != values[0]
        
        if operator == DependencyOperator.IN.value:
            return answer_value in values
        
        if operator == DependencyOperator.NOT_IN.value:
            return answer_value not in values
        
        # Numeric operators
        if operator in [DependencyOperator.GREATER_THAN.value, DependencyOperator.LESS_THAN.value,
                       DependencyOperator.GREATER_THAN_OR_EQUAL.value, DependencyOperator.LESS_THAN_OR_EQUAL.value]:
            return DependencyEvaluator._evaluate_numeric(operator, answer_value, values)
        
        if operator == DependencyOperator.BETWEEN.value:
            if len(values) != 2:
                LOGGER.warning(f"BETWEEN operator expects 2 values, got {len(values)}")
                return False
            try:
                val = float(answer_value)
                return float(values[0]) <= val <= float(values[1])
            except (ValueError, TypeError):
                return False
        
        # Text operators
        if operator == DependencyOperator.CONTAINS.value:
            return len(values) > 0 and values[0] in answer_value
        
        if operator == DependencyOperator.STARTS_WITH.value:
            return len(values) > 0 and answer_value.startswith(values[0])
        
        if operator == DependencyOperator.ENDS_WITH.value:
            return len(values) > 0 and answer_value.endswith(values[0])
        
        if operator == DependencyOperator.REGEX.value:
            if len(values) == 0:
                return False
            try:
                return bool(re.match(values[0], answer_value))
            except re.error as e:
                LOGGER.warning(f"Invalid regex pattern in dependency: {e}")
                return False
        
        LOGGER.warning(f"Unknown dependency operator: {operator}")
        return False
    
    @staticmethod
    def _evaluate_numeric(operator: str, answer_value: str, values: list) -> bool:
        """Evaluate numeric comparison operators"""
        if len(values) == 0:
            return False
        
        try:
            answer_num = float(answer_value)
            compare_num = float(values[0])
            
            if operator == DependencyOperator.GREATER_THAN.value:
                return answer_num > compare_num
            elif operator == DependencyOperator.LESS_THAN.value:
                return answer_num < compare_num
            elif operator == DependencyOperator.GREATER_THAN_OR_EQUAL.value:
                return answer_num >= compare_num
            elif operator == DependencyOperator.LESS_THAN_OR_EQUAL.value:
                return answer_num <= compare_num
        except (ValueError, TypeError):
            return False
        
        return False


class ValidationError(str, enum.Enum):
    REQUIRED = 'required'
    INVALID_OPTION = 'invalid_option'
    VALIDATION_REGEX_FAILED = 'validation_regex_failed'
    BELOW_MIN_VALUE = 'below_min_value'
    ABOVE_MAX_VALUE = 'above_max_value'
    NOT_A_NUMBER = 'not_a_number'
    TOO_FEW_WORDS = 'too_few_words'
    TOO_MANY_WORDS = 'too_many_words'
    INVALID_USER = 'invalid_user'
    USER_DETAILS_CHANGED = 'user_details_changed'
    SELF_NOT_ALLOWED = 'self_not_allowed'
    TOO_FEW_USERS = 'too_few_users'
    TOO_MANY_USERS = 'too_many_users'


# Multi-value answers (checkboxes, multi-select) are stored as a single Text
# column with values joined by this separator.
MULTI_VALUE_SEPARATOR = ' ; '

# Types whose stored value is a boolean-ish string rather than free text.
BOOLEAN_QUESTION_TYPES = ('single-checkbox',)

# Types whose stored value is a JSON list; an empty list is no answer.
JSON_LIST_QUESTION_TYPES = ('user-lookup',)

# Types that render no input at all, so they can never carry an answer and
# must never be treated as required.
DISPLAY_ONLY_QUESTION_TYPES = ('information', 'sub-heading')


def answer_is_blank(question_type, value):
    """Whether `value` counts as "no answer given" for a question of this type.

    A single-checkbox stores the literal string 'false' when the respondent
    leaves it unticked. Treating that as an answer let required consent
    checkboxes ("I agree to the terms") pass validation while unticked.
    """
    if value is None:
        return True
    if not isinstance(value, str):
        return False
    stripped = value.strip()
    if stripped == '':
        return True
    if question_type in BOOLEAN_QUESTION_TYPES:
        return stripped.lower() in ('false', '0', 'no')
    if question_type in JSON_LIST_QUESTION_TYPES:
        try:
            return json.loads(stripped) == []
        except (TypeError, ValueError):
            return False
    return False


def count_words(text):
    """Number of whitespace-separated words in `text`."""
    if not text:
        return 0
    return len(text.split())


class Form(db.Model):
    """A generic form."""
    __tablename__ = 'form'
    
    id = db.Column(db.Integer(), primary_key=True)
    event_id = db.Column(db.Integer(), db.ForeignKey('event.id'), nullable=False)
    
    # Role designation for migration from legacy form systems
    # form_type values: 'application', 'review', 'registration', or NULL (generic)
    form_type = db.Column(db.String(50), nullable=True)
    # stage is only used when form_type='review' for multi-stage review support
    stage = db.Column(db.Integer(), nullable=True)

    # Basic form properties
    is_active = db.Column(db.Boolean(), nullable=False, default=True)
    is_open = db.Column(db.Boolean(), nullable=False, default=True)
    # True while the form is closed to the public but open to testers.
    # Ignored when is_open is True.
    test_mode = db.Column(db.Boolean(), nullable=False, default=False, server_default='false')
    multiple_responses = db.Column(db.Boolean(), nullable=False, default=False)
    allow_edits = db.Column(db.Boolean(), nullable=False, default=True)
    linked_form_id = db.Column(db.Integer(), db.ForeignKey('form.id'), nullable=True)
    
    # Visibility control based on tags
    visibility_expression = db.Column(db.JSON(), nullable=True)
    
    # Settings for UI customization (e.g., page-per-section)
    settings = db.Column(db.JSON(), nullable=True)

    # Timestamps
    created_at = db.Column(db.DateTime(), nullable=False)
    updated_at = db.Column(db.DateTime(), nullable=False)
    created_by_user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)

    # Relationships
    translations = db.relationship('FormTranslation', cascade='all, delete-orphan',
                                  back_populates='form')
    sections = db.relationship('FormSection', order_by='FormSection.order', 
                              cascade='all, delete-orphan', foreign_keys='FormSection.form_id',
                              back_populates='form')
    questions = db.relationship('FormQuestion', cascade='all, delete-orphan',
                               foreign_keys='FormQuestion.form_id',
                               back_populates='form')
    responses = db.relationship('FormResponse', back_populates='form',
                               foreign_keys='FormResponse.form_id')
    
    # Link to linked form
    linked_form = db.relationship('Form', remote_side=[id], foreign_keys=[linked_form_id])
    
    event = db.relationship('Event', foreign_keys=[event_id])
    created_by = db.relationship('AppUser', foreign_keys=[created_by_user_id])

    __table_args__ = (
        db.UniqueConstraint('event_id', 'form_type', 'stage',
                            name='uq_event_form_type_stage'),
    )
    
    def __init__(self, event_id, created_by_user_id, is_open=True, is_active=True, test_mode=False,
                 linked_form_id=None, multiple_responses=False, allow_edits=True, 
                 visibility_expression=None, settings=None, form_type=None, stage=None):
        self.event_id = event_id
        self.created_by_user_id = created_by_user_id
        self.is_open = is_open
        self.test_mode = test_mode
        self.is_active = is_active
        self.linked_form_id = linked_form_id
        self.multiple_responses = multiple_responses
        self.allow_edits = allow_edits
        self.visibility_expression = visibility_expression
        self.settings = settings
        self.form_type = form_type
        self.stage = stage
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
    
    def get_translation(self, language):
        """Get form translation for the specified language."""
        for translation in self.translations:
            if translation.language == language:
                return translation
        return None


class FormSection(db.Model):
    """Sections group related questions."""
    __tablename__ = 'form_section'
    
    id = db.Column(db.Integer(), primary_key=True)
    form_id = db.Column(db.Integer(), db.ForeignKey('form.id'), nullable=False)
    order = db.Column(db.Integer(), nullable=False)
    key = db.Column(db.String(255), nullable=True)  # Optional identifier
    
    # Soft delete and versioning
    is_active = db.Column(db.Boolean(), nullable=False, default=True)
    version = db.Column(db.Integer(), nullable=False, default=1)
    created_at = db.Column(db.DateTime(), nullable=False)
    updated_at = db.Column(db.DateTime(), nullable=False)
    
    # Conditional visibility using expression-based dependencies
    dependency_expression = db.Column(db.JSON(), nullable=True)
    
    # Tag-based visibility control
    tag_expression = db.Column(db.JSON(), nullable=True)
    
    # Relationships
    form = db.relationship('Form', back_populates='sections', foreign_keys=[form_id])
    translations = db.relationship('FormSectionTranslation', lazy='dynamic',
                                   cascade='all, delete-orphan',
                                   back_populates='section')
    questions = db.relationship('FormQuestion', order_by='FormQuestion.order',
                               cascade='all, delete-orphan', 
                               foreign_keys='FormQuestion.section_id',
                               back_populates='section')
    
    def __init__(self, form_id, order, key=None, dependency_expression=None, tag_expression=None):
        self.form_id = form_id
        self.order = order
        self.key = key
        self.dependency_expression = dependency_expression
        self.tag_expression = tag_expression
        self.is_active = True
        self.version = 1
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
    
    def get_translation(self, language: str) -> 'FormSectionTranslation':
        return self.translations.filter_by(language=language).first()
    
    def evaluate_dependency(self, answers_dict: dict, linked_response=None) -> bool:
        """
        Evaluate whether this section should be visible based on its dependencies.
        
        Args:
            answers_dict: Dictionary mapping question_id to answer value
            linked_response: Optional linked FormResponse for evaluating dependencies on linked questions
        
        Returns:
            bool: True if section should be visible, False otherwise
        """
        if not self.dependency_expression:
            return True
        
        # Build combined answers dict with linked response answers
        combined_dict = dict(answers_dict)
        if linked_response and linked_response.answers:
            for answer in linked_response.answers:
                if answer.is_active:
                    combined_dict[answer.question_id] = answer.value
        
        return DependencyEvaluator.evaluate(self.dependency_expression, combined_dict)


class FormTranslation(db.Model):
    """i18n support for forms."""
    __tablename__ = 'form_translation'
    __table_args__ = (
        db.UniqueConstraint('form_id', 'language'),
    )
    
    id = db.Column(db.Integer(), primary_key=True)
    form_id = db.Column(db.Integer(), 
                       db.ForeignKey('form.id'), nullable=False)
    language = db.Column(db.String(2), nullable=False)
    
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text(), nullable=True)
    
    form = db.relationship('Form', back_populates='translations')
    
    def __init__(self, form_id, language, name, description=None):
        self.form_id = form_id
        self.language = language
        self.name = name
        self.description = description


class FormSectionTranslation(db.Model):
    """i18n support for sections."""
    __tablename__ = 'form_section_translation'
    __table_args__ = (
        db.UniqueConstraint('form_section_id', 'language'),
    )
    
    id = db.Column(db.Integer(), primary_key=True)
    form_section_id = db.Column(db.Integer(), 
                               db.ForeignKey('form_section.id'), nullable=False)
    language = db.Column(db.String(2), nullable=False)
    
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text(), nullable=True)
    
    section = db.relationship('FormSection', back_populates='translations')
    
    def __init__(self, form_section_id, language, name, description=None):
        self.form_section_id = form_section_id
        self.language = language
        self.name = name
        self.description = description


class FormQuestion(db.Model):
    """Generic question model supporting multiple types."""
    __tablename__ = 'form_question'
    
    id = db.Column(db.Integer(), primary_key=True)
    form_id = db.Column(db.Integer(), db.ForeignKey('form.id'), nullable=False)
    section_id = db.Column(db.Integer(), 
                          db.ForeignKey('form_section.id'), nullable=False)
    
    # Question type (extensible via QuestionType registry)
    type = db.Column(db.String(50), nullable=False)
    # Types: short-text, long-text, dropdown, checkboxes, 
    #        date, file, multi-file, numeric, single-checkbox, etc.
    
    order = db.Column(db.Integer(), nullable=False)
    is_required = db.Column(db.Boolean(), nullable=False, default=True)
    key = db.Column(db.String(255), nullable=True)  # Optional identifier
    
    # Settings for UI customization (e.g., file-type)
    settings = db.Column(db.JSON(), nullable=True)  
    
    # Soft delete and versioning
    is_active = db.Column(db.Boolean(), nullable=False, default=True)
    version = db.Column(db.Integer(), nullable=False, default=1)
    created_at = db.Column(db.DateTime(), nullable=False)
    updated_at = db.Column(db.DateTime(), nullable=False)
    
    # Conditional visibility using expression-based dependencies
    dependency_expression = db.Column(db.JSON(), nullable=True)
    
    # Tag-based visibility control
    tag_expression = db.Column(db.JSON(), nullable=True)
    
    # Relationships
    form = db.relationship('Form', back_populates='questions', foreign_keys=[form_id])
    section = db.relationship('FormSection', back_populates='questions', foreign_keys=[section_id])
    translations = db.relationship('FormQuestionTranslation', lazy='dynamic',
                                   cascade='all, delete-orphan',
                                   back_populates='question')
    answers = db.relationship('FormAnswer', back_populates='question')
    
    def __init__(self, form_id, section_id, order, question_type, 
                 is_required=True, key=None, dependency_expression=None,
                 tag_expression=None, settings=None):
        self.form_id = form_id
        self.section_id = section_id
        self.order = order
        self.type = question_type
        self.is_required = is_required
        self.key = key
        self.dependency_expression = dependency_expression
        self.tag_expression = tag_expression
        self.settings = settings
        self.is_active = True
        self.version = 1
        self.created_at = datetime.now()
        self.updated_at = datetime.now()
    
    def get_translation(self, language: str) -> 'FormQuestionTranslation':
        return self.translations.filter_by(language=language).first()
    
    def evaluate_dependency(self, answers_dict: dict, linked_response=None) -> bool:
        """
        Evaluate whether this question should be visible based on its dependencies.
        
        Args:
            answers_dict: Dictionary mapping question_id to answer value
            linked_response: Optional linked FormResponse for evaluating dependencies on linked questions
        
        Returns:
            bool: True if question should be visible, False otherwise
        """
        if not self.dependency_expression:
            return True
        
        # Build combined answers dict with linked response answers
        combined_dict = dict(answers_dict)
        if linked_response and linked_response.answers:
            for answer in linked_response.answers:
                if answer.is_active:
                    combined_dict[answer.question_id] = answer.value
        
        return DependencyEvaluator.evaluate(self.dependency_expression, combined_dict)


class FormQuestionTranslation(db.Model):
    """i18n support for questions."""
    __tablename__ = 'form_question_translation'
    __table_args__ = (
        db.UniqueConstraint('form_question_id', 'language'),
    )
    
    id = db.Column(db.Integer(), primary_key=True)
    form_question_id = db.Column(db.Integer(), 
                                 db.ForeignKey('form_question.id'), nullable=False)
    language = db.Column(db.String(2), nullable=False)
    
    headline = db.Column(db.Text(), nullable=False)
    description = db.Column(db.Text(), nullable=True)
    placeholder = db.Column(db.String(255), nullable=True)
    
    # Validation
    validation_regex = db.Column(db.String(500), nullable=True)
    validation_text = db.Column(db.Text(), nullable=True)
    
    # Options for multi-choice questions (JSON array)
    options = db.Column(db.JSON(), nullable=True)
    # Format: [{"value": "opt1", "label": "Option 1"}, ...]
    
    question = db.relationship('FormQuestion', back_populates='translations')
    
    def __init__(self, form_question_id, language, headline, description=None,
                 placeholder=None, validation_regex=None, validation_text=None,
                 options=None):
        self.form_question_id = form_question_id
        self.language = language
        self.headline = headline
        self.description = description
        self.placeholder = placeholder
        self.validation_regex = validation_regex
        self.validation_text = validation_text
        self.options = options


class FormResponse(db.Model):
    """User's response to a form."""
    __tablename__ = 'form_response'
    
    id = db.Column(db.Integer(), primary_key=True)
    form_id = db.Column(db.Integer(), db.ForeignKey('form.id'), nullable=False)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False)
    
    # Lifecycle
    is_submitted = db.Column(db.Boolean(), nullable=False, default=False)
    submitted_timestamp = db.Column(db.DateTime(), nullable=True)
    is_withdrawn = db.Column(db.Boolean(), nullable=False, default=False)
    withdrawn_timestamp = db.Column(db.DateTime(), nullable=True)
    started_timestamp = db.Column(db.DateTime(), nullable=False)
    # Set once, at creation, when the response was created through test access.
    is_test = db.Column(db.Boolean(), nullable=False, default=False, server_default='false')
    
    language = db.Column(db.String(2), nullable=False, default='en')
    
    # For multiple submissions.
    parent_response_id = db.Column(db.Integer(), 
                                   db.ForeignKey('form_response.id'), nullable=True)
    
    # For linked forms
    linked_response_id = db.Column(db.Integer(), 
                              db.ForeignKey('form_response.id'), nullable=True)

    # Relationships
    form = db.relationship('Form', back_populates='responses', foreign_keys=[form_id], lazy='select')
    user = db.relationship('AppUser', foreign_keys=[user_id], lazy='select')
    answers = db.relationship('FormAnswer',
                             cascade='all, delete-orphan',
                             back_populates='response')
    parent_response = db.relationship('FormResponse', remote_side=[id],
                                     foreign_keys=[parent_response_id], lazy='select')
    linked_response = db.relationship('FormResponse', remote_side=[id],
                                     foreign_keys=[linked_response_id], lazy='select')
    response_tags = db.relationship('FormResponseTag',
                                    cascade='all, delete-orphan',
                                    foreign_keys='FormResponseTag.form_response_id')
    
    # Indexes
    __table_args__ = (
        db.Index('idx_form_response_lookup', 'form_id', 'user_id'),
        db.Index('idx_submitted_responses', 'form_id', 'is_submitted'),
    )
    
    def __init__(self, form_id, user_id, language='en', parent_response_id=None , linked_response_id=None):
        self.form_id = form_id
        self.user_id = user_id
        self.language = language
        self.parent_response_id = parent_response_id
        self.linked_response_id = linked_response_id
        self.is_submitted = False
        self.is_withdrawn = False
        self.is_test = False
        self.started_timestamp = datetime.now()
    
    def calculate_score(self):
        """Calculate weighted review score (for review form responses)."""
        total = 0.0
        for answer in self.answers:
            if not answer.is_active or not answer.question_id:
                continue
            question = answer.question
            if not question:
                continue
            weight = (question.settings or {}).get('weight', 0)
            if weight > 0:
                value = misc.try_parse_float(answer.value)
                total += value * weight
        return total


class FormAnswer(db.Model):
    """Individual answer to a question."""
    __tablename__ = 'form_answer'
    
    id = db.Column(db.Integer(), primary_key=True)
    response_id = db.Column(db.Integer(), 
                           db.ForeignKey('form_response.id'), nullable=False)
    question_id = db.Column(db.Integer(), 
                           db.ForeignKey('form_question.id'), nullable=False)
    
    value = db.Column(db.Text(), nullable=False)
    is_active = db.Column(db.Boolean(), nullable=False, default=True)
    created_on = db.Column(db.DateTime(), nullable=False)
    updated_on = db.Column(db.DateTime(), nullable=False)
    
    # For versioning/audit
    version = db.Column(db.Integer(), nullable=False, default=1)
    
    # Relationships
    response = db.relationship('FormResponse', back_populates='answers')
    question = db.relationship('FormQuestion', back_populates='answers')
    
    # Indexes
    __table_args__ = (
        db.Index('idx_answer_lookup', 'question_id', 'response_id', 'is_active'),
        db.Index('idx_response_answers', 'response_id', 'is_active'),
    )
    
    def __init__(self, response_id, question_id, value):
        self.response_id = response_id
        self.question_id = question_id
        self.value = value
        self.is_active = True
        self.created_on = datetime.now()
        self.updated_on = datetime.now()
        self.version = 1
    
    def is_blank(self) -> bool:
        """Whether this answer carries no actual response."""
        question_type = self.question.type if self.question else None
        return answer_is_blank(question_type, self.value)

    def validate(self, language: str) -> Tuple[bool, Optional[ValidationError]]:
        """Validate answer against question rules."""
        question = self.question
        settings = question.settings or {}
        translation = translation_for(question, language)

        if question.type in DISPLAY_ONLY_QUESTION_TYPES:
            return True, None

        # Required check
        if question.is_required and self.is_blank():
            return False, ValidationError.REQUIRED

        # Nothing further to check on an empty optional answer
        if self.is_blank():
            return True, None

        # Numeric bounds - these are configurable per question in the editor,
        # so they have to be enforced somewhere other than the browser.
        if question.type in ('numeric', 'numeric-text'):
            try:
                numeric_value = float(self.value)
            except (TypeError, ValueError):
                return False, ValidationError.NOT_A_NUMBER
            min_value = settings.get('min_value')
            max_value = settings.get('max_value')
            if min_value is not None and numeric_value < float(min_value):
                return False, ValidationError.BELOW_MIN_VALUE
            if max_value is not None and numeric_value > float(max_value):
                return False, ValidationError.ABOVE_MAX_VALUE

        # Word count bounds for prose questions
        if question.type in ('long-text', 'markdown', 'short-text'):
            min_words = settings.get('min_words')
            max_words = settings.get('max_words')
            if min_words is not None or max_words is not None:
                words = count_words(self.value)
                if min_words is not None and words < int(min_words):
                    return False, ValidationError.TOO_FEW_WORDS
                if max_words is not None and words > int(max_words):
                    return False, ValidationError.TOO_MANY_WORDS

        if question.type == 'user-lookup':
            return self._validate_user_lookup(question, settings)

        if not translation:
            LOGGER.warning(f"No translation found for question {question.id} in language {language}")
            return True, None

        # Regex validation. fullmatch (not match) so a pattern without anchors
        # behaves the way the browser's RegExp-with-anchors check does, instead
        # of the server accepting a prefix match the client rejected.
        if translation.validation_regex:
            try:
                if not re.fullmatch(translation.validation_regex, self.value):
                    return False, ValidationError.VALIDATION_REGEX_FAILED
            except re.error as e:
                LOGGER.warning(
                    f"Invalid validation_regex on question {question.id}: {e}"
                )

        # Option validation for choice questions
        if translation.options:
            valid_values = [opt['value'] for opt in translation.options]
            values = self.value.split(MULTI_VALUE_SEPARATOR)
            if not all(v.strip() in valid_values for v in values):
                return False, ValidationError.INVALID_OPTION

        return True, None

    def _validate_user_lookup(self, question, settings) -> Tuple[bool, Optional[ValidationError]]:
        from app.users.models import AppUser

        try:
            entries = json.loads(self.value)
        except (TypeError, ValueError):
            return False, ValidationError.INVALID_USER
        if not isinstance(entries, list):
            return False, ValidationError.INVALID_USER

        entry_by_id = {}
        for entry in entries:
            user_id = entry.get('user_id') if isinstance(entry, dict) else None
            if not isinstance(user_id, int) or isinstance(user_id, bool):
                return False, ValidationError.INVALID_USER
            if user_id in entry_by_id or not isinstance(entry.get('email'), str):
                return False, ValidationError.INVALID_USER
            entry_by_id[user_id] = entry

        if entry_by_id:
            accounts = {
                account.id: account
                for account in db.session.query(AppUser).filter(
                    AppUser.id.in_(entry_by_id),
                    AppUser.organisation_id == question.form.event.organisation_id,
                    AppUser.active == True,  # noqa: E712
                    AppUser.is_deleted == False,  # noqa: E712
                    AppUser.verified_email == True  # noqa: E712
                ).all()
            }
            for user_id, entry in entry_by_id.items():
                account = accounts.get(user_id)
                if account is None or (
                    entry['email'].strip().lower() != (account.email or '').strip().lower()
                ):
                    return False, ValidationError.INVALID_USER
            for user_id, entry in entry_by_id.items():
                account = accounts[user_id]
                if (entry.get('firstname') != account.firstname
                        or entry.get('lastname') != account.lastname):
                    return False, ValidationError.USER_DETAILS_CHANGED
            if self.response.user_id in entry_by_id:
                return False, ValidationError.SELF_NOT_ALLOWED

        min_users = settings.get('min_users')
        max_users = settings.get('max_users')
        if min_users is not None and len(entries) < int(min_users):
            return False, ValidationError.TOO_FEW_USERS
        if max_users is not None and len(entries) > int(max_users):
            return False, ValidationError.TOO_MANY_USERS
        return True, None


class FormResponseTag(db.Model):
    """Tag applied to a FormResponse (application response)."""
    __tablename__ = 'form_response_tag'

    id = db.Column(db.Integer(), primary_key=True)
    form_response_id = db.Column(
        db.Integer(), db.ForeignKey('form_response.id'), nullable=False
    )
    tag_id = db.Column(db.Integer(), db.ForeignKey('tag.id'), nullable=False)

    tag = db.relationship('Tag', foreign_keys=[tag_id], lazy='selectin')

    __table_args__ = (
        db.UniqueConstraint('form_response_id', 'tag_id', name='uq_form_response_tag'),
    )

    def __init__(self, form_response_id, tag_id):
        self.form_response_id = form_response_id
        self.tag_id = tag_id


class UserLookupAttempt(db.Model):
    """One lookup made through a user-lookup question; counted to rate-limit lookups."""
    __tablename__ = 'user_lookup_attempt'

    id = db.Column(db.Integer(), primary_key=True)
    user_id = db.Column(db.Integer(), db.ForeignKey('app_user.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime(), nullable=False, default=datetime.utcnow, index=True)

    def __init__(self, user_id):
        self.user_id = user_id
