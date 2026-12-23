import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import SectionRenderer from './components/SectionRenderer';
import MarkdownRenderer from '../../components/MarkdownRenderer';
import { evaluateDependency, buildAnswersDict } from './utils/dependencyEvaluator';
import { validateAllAnswers, hasErrors, getErrorCount, firstErrorQuestionId } from './utils/validation';
import { evaluateVisibilityExpression } from './utils/visibilityEvaluator';
import { formatAnswerForDisplay } from './utils/answerDisplay';
import { scrollToTop } from '../../utils/scroll';

// The submit endpoint reports failures as codes (see ValidationError in
// app/forms/models.py) - map them to real messages rather than passing the
// code straight to t(), which would show applicants raw strings like
// "validation_regex_failed".
const SERVER_ERROR_MESSAGES = {
  required: 'This field is required',
  invalid_option: 'Invalid option selected',
  validation_regex_failed: 'Invalid format',
  below_min_value: 'The value is below the allowed minimum',
  above_max_value: 'The value is above the allowed maximum',
  not_a_number: 'Enter a number',
  too_few_words: 'The answer is too short',
  too_many_words: 'The answer is too long',
  too_few_users: 'Please add more people',
  too_many_users: 'Please add fewer people',
  invalid_user: 'One of the selected people no longer has an account',
  user_details_changed: 'One of the selected people has changed their name. Remove them and add them again.',
  self_not_allowed: "You can't add yourself."
};

function translateServerValidationError(code, t) {
  const key = SERVER_ERROR_MESSAGES[String(code || '').toLowerCase()];
  return key ? t(key) : t('This answer is not valid');
}

// Save failures arrive as the server's error string; translate the ones that
// are codes, and leave anything else as sent.
function translateSaveError(error, t) {
  const key = SERVER_ERROR_MESSAGES[String(error || '').toLowerCase()];
  if (key) return t(key);
  if (String(error || '').toLowerCase() === 'invalid answer') return t('This answer is not valid');
  return error;
}

const FormRenderer = ({
  form,
  response = null,
  language = 'en',
  onSubmit,
  onSave,
  onCancel,
  readOnly = false,
  linkedResponse = null,
  showConfirmation = true,
  autoSaveInterval = 0,
  userTags = [],
  isPreview = false,
  onAnswersChange = null
}) => {
  const { t } = useTranslation();
  const rootRef = useRef(null);

  const [answers, setAnswers] = useState([]);
  const [currentSectionIndex, setCurrentSectionIndex] = useState(0);
  const [validationErrors, setValidationErrors] = useState({});
  const [hasValidated, setHasValidated] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isDirty, setIsDirty] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [showConfirmationPage, setShowConfirmationPage] = useState(false);
  const [showEditWarning, setShowEditWarning] = useState(false);
  // Set once the user has accepted that submission is final, so the warning is
  // shown once rather than on every attempt.
  const [editWarningAcknowledged, setEditWarningAcknowledged] = useState(false);
  // Hosts that stay on the page after submitting (the review page) keep
  // passing the pre-submit response, whose is_submitted is still false.
  const [submittedHere, setSubmittedHere] = useState(false);

  const settings = (form && form.settings) || {};
  const pagePerSection = settings.page_per_section || false;
  const isResponseSubmitted = response && response.is_submitted;
  const allowEdits = form && form.allow_edits !== false;
  const isReadOnly = readOnly || (!allowEdits && isResponseSubmitted);

  const formName = useMemo(() => {
    if (!form || !form.name) return '';
    if (typeof form.name === 'object') return form.name[language] || form.name['en'] || Object.values(form.name)[0] || '';
    return form.name;
  }, [form, language]);

  const formDescription = useMemo(() => {
    if (!form || !form.description) return '';
    if (typeof form.description === 'object') return form.description[language] || form.description['en'] || Object.values(form.description)[0] || '';
    return form.description;
  }, [form, language]);

  const sections = useMemo(() => {
    if (!form || !form.sections) return [];
    return form.sections.filter(s => s.is_active !== false).sort((a, b) => a.order - b.order);
  }, [form]);

  const answersDict = useMemo(() => buildAnswersDict(answers, linkedResponse), [answers, linkedResponse]);

  useEffect(() => {
    if (response && response.answers) setAnswers(response.answers.filter(a => a.is_active !== false));
  }, [response]);

  useEffect(() => {
    if (onAnswersChange) onAnswersChange(answers);
  }, [answers, onAnswersChange]);

  useEffect(() => {
    // Never autosave a response that has already been submitted - a timer
    // firing here would silently turn a completed submission back into a draft.
    if (isResponseSubmitted) return undefined;
    if (autoSaveInterval > 0 && isDirty && onSave && !isReadOnly) {
      const doSave = async () => {
        if (isSaving) return;
        setIsSaving(true);
        try {
          const result = await onSave({ answers, is_submitted: false });
          if (result && result.success) {
            setIsDirty(false);
            setSaveSuccess(true);
            setTimeout(() => setSaveSuccess(false), 3000);
          } else if (result && result.error) {
            // Don't fail silently and keep retrying forever with no sign.
            setSubmitError(translateSaveError(result.error, t));
          }
        } finally { setIsSaving(false); }
      };
      const timer = setTimeout(doSave, autoSaveInterval);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [answers, autoSaveInterval, isDirty, onSave, isReadOnly, isSaving, isResponseSubmitted]);

  // Warn before discarding unsaved changes on navigation, same as the editor -
  // without it, a half-finished application could be lost to an accidental
  // navigation away.
  useEffect(() => {
    if (!isDirty || isReadOnly) return undefined;
    const handleBeforeUnload = (e) => { e.preventDefault(); e.returnValue = ''; };
    window.addEventListener('beforeunload', handleBeforeUnload);
    return () => window.removeEventListener('beforeunload', handleBeforeUnload);
  }, [isDirty, isReadOnly]);

  const isSectionVisible = useCallback((section) => {
    if (section.dependency_expression && !evaluateDependency(section.dependency_expression, answersDict)) return false;
    if (section.tag_expression && !evaluateVisibilityExpression(section.tag_expression, userTags)) return false;
    return true;
  }, [answersDict, userTags]);

  const isQuestionVisible = useCallback((question, section) => {
    if (!isSectionVisible(section)) return false;
    if (question.dependency_expression && !evaluateDependency(question.dependency_expression, answersDict)) return false;
    if (question.tag_expression && !evaluateVisibilityExpression(question.tag_expression, userTags)) return false;
    return true;
  }, [answersDict, isSectionVisible, userTags]);

  const visibleSections = useMemo(() => sections.filter(isSectionVisible), [sections, isSectionVisible]);

  // Answering a question can hide the section you are standing on. Without
  // clamping, currentSectionIndex would point past the end of visibleSections,
  // currentSection would come back undefined, and the page-per-section branch
  // would fall through and dump the whole form onto one page.
  useEffect(() => {
    if (!pagePerSection) return;
    if (visibleSections.length === 0) return;
    if (currentSectionIndex > visibleSections.length - 1) {
      setCurrentSectionIndex(visibleSections.length - 1);
    }
  }, [pagePerSection, visibleSections.length, currentSectionIndex]);

  const currentSection = pagePerSection
    ? (visibleSections[currentSectionIndex] || visibleSections[visibleSections.length - 1] || null)
    : null;

  const handleAnswerChange = useCallback((question, value) => {
    setAnswers(prevAnswers => {
      const existingIndex = prevAnswers.findIndex(a => a.question_id === question.id);
      const newAnswer = { question_id: question.id, value };
      if (existingIndex >= 0) {
        const updated = [...prevAnswers];
        updated[existingIndex] = newAnswer;
        return updated;
      }
      return [...prevAnswers, newAnswer];
    });
    setIsDirty(true);
    setSaveSuccess(false);
    if (hasValidated && validationErrors[question.id]) {
      setValidationErrors(prev => { const u = { ...prev }; delete u[question.id]; return u; });
    }
  }, [hasValidated, validationErrors]);

  const validate = useCallback((checkRequired = true) => {
    const sectionsToValidate = pagePerSection && currentSection ? [currentSection] : visibleSections;
    const errors = validateAllAnswers(sectionsToValidate, answers, answersDict, language, t,
      (q, sec) => isQuestionVisible(
        q,
        sec || sectionsToValidate.find(s => s.questions && s.questions.some(sq => sq.id === q.id))
      )
    );
    setValidationErrors(errors);
    setHasValidated(true);
    return errors;
  }, [answers, answersDict, currentSection, isQuestionVisible, language, pagePerSection, t, visibleSections]);

  const handleSave = useCallback(async () => {
    if (!onSave || isSaving || isReadOnly) return;
    setIsSaving(true);
    setSubmitError(null);
    try {
      const result = await onSave({ answers, is_submitted: false });
      if (result && result.success) { setIsDirty(false); setSaveSuccess(true); setTimeout(() => setSaveSuccess(false), 3000); }
      else setSubmitError(translateSaveError(result && result.error, t) || t('Failed to save'));
    } catch (error) {
      setSubmitError(error.message || t('Failed to save'));
    } finally { setIsSaving(false); }
  }, [answers, isSaving, onSave, isReadOnly, t]);

  const scrollToFirstError = useCallback((errors) => {
    const questionId = firstErrorQuestionId(visibleSections, errors);
    if (!questionId) return;
    const el = document.getElementById(`question-block-${questionId}`);
    if (el && el.scrollIntoView) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, [visibleSections]);

  const handleNextSection = useCallback(() => {
    const errors = validate(true);
    if (hasErrors(errors)) {
      window.requestAnimationFrame(() => scrollToFirstError(errors));
      return;
    }
    if (currentSectionIndex < visibleSections.length - 1) {
      setCurrentSectionIndex(prev => prev + 1);
      scrollToTop(rootRef.current);
    } else if (showConfirmation) {
      setShowConfirmationPage(true);
      scrollToTop(rootRef.current);
    }
  }, [currentSectionIndex, scrollToFirstError, showConfirmation, validate, visibleSections.length]);

  const handlePreviousSection = useCallback(() => {
    if (showConfirmationPage) setShowConfirmationPage(false);
    else if (pagePerSection && currentSectionIndex > 0) setCurrentSectionIndex(prev => prev - 1);
    scrollToTop(rootRef.current);
  }, [currentSectionIndex, pagePerSection, showConfirmationPage]);

  const visibilityFor = useCallback(
    (q, sec) => isQuestionVisible(
      q,
      sec || visibleSections.find(s => s.questions && s.questions.some(sq => sq.id === q.id))
    ),
    [isQuestionVisible, visibleSections]
  );

  /**
   * The single submit path, shared by the direct-submit and
   * confirm-then-submit flows so both handle server errors identically
   * (checking both `validationErrors` and `errors` keys - see below).
   */
  const doSubmit = useCallback(async () => {
    const errors = validateAllAnswers(visibleSections, answers, answersDict, language, t, visibilityFor);
    setValidationErrors(errors);
    setHasValidated(true);

    if (hasErrors(errors)) {
      setSubmitError(t('Please fix the errors before submitting'));
      if (pagePerSection) {
        const idx = visibleSections.findIndex(sec => sec.questions && sec.questions.some(q => errors[q.id]));
        if (idx >= 0) { setCurrentSectionIndex(idx); setShowConfirmationPage(false); }
      }
      // Point the user at the first problem instead of leaving them at the
      // bottom of the form wondering why nothing happened.
      window.requestAnimationFrame(() => scrollToFirstError(errors));
      return;
    }

    setIsSubmitting(true);
    setSubmitError(null);
    try {
      const result = await onSubmit({ answers, is_submitted: true });
      if (!result || result.success) {
        setIsDirty(false);
        setSubmittedHere(true);
        return;
      }
      setSubmitError(translateSaveError(result.error, t) || t('Failed to submit'));
      // Accept either key so a server-side validation failure is always shown.
      const serverErrors = result.validationErrors || result.errors;
      if (Array.isArray(serverErrors)) {
        const mapped = {};
        serverErrors.forEach(err => {
          mapped[err.question_id] = translateServerValidationError(err.error, t);
        });
        setValidationErrors(mapped);
        window.requestAnimationFrame(() => scrollToFirstError(mapped));
      }
    } catch (error) {
      setSubmitError(error.message || t('Failed to submit'));
    } finally {
      setIsSubmitting(false);
    }
  }, [answers, answersDict, language, onSubmit, pagePerSection, scrollToFirstError, t, visibilityFor, visibleSections]);

  const handleSubmit = useCallback(async (event) => {
    if (event) event.preventDefault();
    if (isSubmitting || isReadOnly) return;

    // Order matters: validate, then let the user review their answers, and only
    // then warn that submission is final - warning first would let the
    // "I understand" button submit immediately, skipping the review step.
    const errors = validateAllAnswers(visibleSections, answers, answersDict, language, t, visibilityFor);
    setValidationErrors(errors);
    setHasValidated(true);
    if (hasErrors(errors)) {
      window.requestAnimationFrame(() => scrollToFirstError(errors));
      return;
    }

    // Single-page forms get the same review step as page-per-section ones,
    // controlled by the same `showConfirmation` prop.
    if (showConfirmation && !showConfirmationPage) {
      setShowConfirmationPage(true);
      scrollToTop(rootRef.current);
      return;
    }

    if (!allowEdits && !isResponseSubmitted && !editWarningAcknowledged) {
      setShowEditWarning(true);
      return;
    }

    await doSubmit();
  }, [allowEdits, answers, answersDict, doSubmit, editWarningAcknowledged, isResponseSubmitted,
      isSubmitting, isReadOnly, language, scrollToFirstError, showConfirmation,
      showConfirmationPage, t, visibilityFor, visibleSections]);

  const handleConfirmSubmit = useCallback(async () => {
    setShowEditWarning(false);
    setEditWarningAcknowledged(true);
    await doSubmit();
  }, [doSubmit]);

  // Shared button styles
  const btnPrimary = "inline-flex items-center justify-center gap-2 px-6 py-3 bg-primary text-white rounded-md font-medium hover:bg-primary-container transition-colors disabled:opacity-60 disabled:cursor-not-allowed";
  const btnSecondary = "inline-flex items-center justify-center gap-2 px-6 py-3 text-muted-foreground border border-border rounded-md font-medium hover:bg-surface transition-colors disabled:opacity-60 disabled:cursor-not-allowed";
  const btnOutlinePrimary = "inline-flex items-center justify-center gap-2 px-6 py-3 text-action border border-action rounded-md font-medium hover:bg-action/5 transition-colors disabled:opacity-60 disabled:cursor-not-allowed";
  const Spinner = () => <i className="fas fa-spinner fa-spin"></i>;

  const renderConfirmationPage = () => {
    const errorCount = getErrorCount(validationErrors);
    return (
      <div className="p-6 bg-surface rounded-lg">
        <h2 className="text-2xl font-semibold text-foreground mb-3">{t('Review Your Answers')}</h2>
        <p className="text-muted-foreground mb-6">
          {t('Please review your answers before submitting. You can go back to make changes if needed.')}
        </p>

        {errorCount > 0 && (
          <div className="flex items-center gap-3 p-4 mb-6 bg-error-container text-on-error-container rounded-lg border border-error/20">
            <i className="fas fa-exclamation-triangle text-xl"></i>
            {t('There are {{count}} validation error(s). Please go back and fix them.', { count: errorCount })}
          </div>
        )}

        <div className="flex flex-col gap-8 mb-8">
          {visibleSections.map(section => {
            const sectionName = typeof section.name === 'object'
              ? section.name[language] || section.name['en'] || Object.values(section.name)[0]
              : section.name;
            const visibleQuestions = (section.questions || [])
              .filter(q => q.is_active !== false && isQuestionVisible(q, section))
              .sort((a, b) => a.order - b.order);
            if (visibleQuestions.length === 0) return null;

            return (
              <div key={section.id}>
                <h3 className="text-lg font-semibold text-foreground pb-2 border-b-2 border-border mb-4">{sectionName}</h3>
                <div className="flex flex-col gap-4">
                  {visibleQuestions.map(question => {
                    if (['information', 'sub-heading'].includes(question.type)) return null;
                    const headline = typeof question.headline === 'object'
                      ? question.headline[language] || question.headline['en'] || Object.values(question.headline)[0]
                      : question.headline;
                    // Render the label, not the stored option value, so the review
                    // page shows e.g. "Pea" rather than the raw stored value "p".
                    const val = formatAnswerForDisplay(question, answersDict[question.id], language, t);
                    const error = validationErrors[question.id];
                    return (
                      <div key={question.id} className={`p-4 bg-white border rounded-md${error ? ' border-error bg-error-container/10' : ' border-border'}`}>
                        <div className="font-medium text-foreground mb-2">{headline}</div>
                        <div className="text-foreground break-words">
                          {val || <span className="text-muted-foreground italic">{t('No answer provided')}</span>}
                        </div>
                        {error && <div className="text-error text-sm mt-2">{error}</div>}
                      </div>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>

        <div className="flex flex-col sm:flex-row justify-between gap-4 pt-6 border-t border-border">
          <button type="button" className={btnSecondary} onClick={handlePreviousSection}>
            <i className="fas fa-arrow-left"></i>
            {t('Go Back')}
          </button>
          <button type="submit" className={btnPrimary} onClick={handleSubmit} disabled={isSubmitting || errorCount > 0}>
            {isSubmitting ? <><Spinner />{t('Submitting...')}</> : <><i className="fas fa-check"></i>{t('Submit')}</>}
          </button>
        </div>
      </div>
    );
  };

  const renderProgressIndicator = () => {
    if (!pagePerSection || visibleSections.length <= 1) return null;
    const totalSteps = showConfirmation ? visibleSections.length + 1 : visibleSections.length;
    const currentStep = showConfirmationPage ? totalSteps : currentSectionIndex + 1;
    return (
      <div className="mb-8">
        <div className="h-2 bg-border rounded-full overflow-hidden">
          <div
            className="h-full bg-primary rounded-full transition-[width] duration-300"
            style={{ width: `${(currentStep / totalSteps) * 100}%` }}
          />
        </div>
        <div className="mt-2 text-sm text-muted-foreground">
          {t('Step {{current}} of {{total}}', { current: currentStep, total: totalSteps })}
        </div>
      </div>
    );
  };

  const renderFormContent = () => {
    if (showConfirmationPage) return renderConfirmationPage();
    if (pagePerSection && currentSection) {
      return (
        <SectionRenderer section={currentSection} formId={form && form.id} answers={answers} answersDict={answersDict}
          onAnswerChange={handleAnswerChange} validationErrors={validationErrors} language={language}
          isQuestionVisible={(q) => isQuestionVisible(q, currentSection)}
          disabled={isReadOnly} t={t} />
      );
    }
    return (
      <div className="flex flex-col gap-12">
        {visibleSections.map(section => (
          <SectionRenderer key={section.id} section={section} formId={form && form.id} answers={answers} answersDict={answersDict}
            onAnswerChange={handleAnswerChange} validationErrors={validationErrors} language={language}
            isQuestionVisible={isQuestionVisible} disabled={isReadOnly} t={t} />
        ))}
      </div>
    );
  };

  const renderNavigation = () => {
    if (showConfirmationPage) return null;
    return (
      <div className="flex flex-col md:flex-row justify-between items-center md:flex-wrap pt-8 border-t border-border mt-8 gap-4">
        {hasValidated && errorCount > 0 && (
          <div role="alert" className="flex items-center gap-3 w-full md:basis-full p-3 bg-warning-bg text-warning rounded-lg border border-warning/20">
            <i className="fas fa-exclamation-circle"></i>
            <span className="flex-1">{t('{{count}} validation error(s) found. Please fix them before continuing.', { count: errorCount })}</span>
            <button type="button" className="underline font-medium whitespace-nowrap" onClick={() => scrollToFirstError(validationErrors)}>
              {t('Go to first error')}
            </button>
          </div>
        )}
        <div className="flex gap-3 w-full md:w-auto justify-center md:justify-start">
          {pagePerSection && currentSectionIndex > 0 && (
            <button type="button" className={btnSecondary} onClick={handlePreviousSection}>
              <i className="fas fa-arrow-left"></i>
              {t('Previous')}
            </button>
          )}
          {onCancel && (
            <button type="button" className={btnSecondary} onClick={onCancel}>
              {t('Cancel')}
            </button>
          )}
        </div>

        <div className="flex flex-col sm:flex-row gap-3 w-full md:w-auto items-stretch sm:items-center">
          {onSave && !isReadOnly && (
            <button type="button" className={btnOutlinePrimary} onClick={handleSave} disabled={isSaving || !isDirty}>
              {isSaving ? <><Spinner />{t('Saving...')}</> : <><i className="fas fa-save"></i>{t('Save Draft')}</>}
            </button>
          )}

          {pagePerSection ? (
            currentSectionIndex < visibleSections.length - 1 || showConfirmation ? (
              <button type="button" className={btnPrimary} onClick={handleNextSection}>
                {t('Next')}<i className="fas fa-arrow-right"></i>
              </button>
            ) : (
              <button type="submit" className={btnPrimary} onClick={handleSubmit} disabled={isSubmitting || isReadOnly}>
                {isSubmitting ? <><Spinner />{t('Submitting...')}</> : <><i className="fas fa-check"></i>{t('Submit')}</>}
              </button>
            )
          ) : (
            <button type="submit" className={btnPrimary} onClick={handleSubmit} disabled={isSubmitting || isReadOnly}>
              {isSubmitting ? <><Spinner />{t('Submitting...')}</> : <><i className="fas fa-check"></i>{t('Submit')}</>}
            </button>
          )}
        </div>
      </div>
    );
  };

  if (!form) {
    return (
      <div className="max-w-2xl mx-auto mt-8 p-4">
        <div className="flex items-center gap-3 p-4 bg-error-container text-on-error-container rounded-lg border border-error/20">
          {t('Form not found')}
        </div>
      </div>
    );
  }

  if (!form.is_open && !form.test_access && !isReadOnly && !isPreview && !(response && response.is_submitted)) {
    return (
      <div className="max-w-2xl mx-auto mt-8 p-4">
        <div className="flex items-center gap-3 p-4 bg-warning-bg text-warning rounded-lg border border-warning/20">
          <i className="fas fa-lock text-xl"></i>
          {t('This form is currently closed for submissions.')}
        </div>
      </div>
    );
  }

  const errorCount = getErrorCount(validationErrors);

  let testBannerText = null;
  if (response && response.is_test && (response.is_submitted || submittedHere)) {
    testBannerText = t('This is a test response.');
  } else if (form.test_access) {
    testBannerText = t("Test mode: this form isn't open yet. Your response will be marked as a test and can be deleted by the organisers.");
  }

  return (
    <div ref={rootRef} className="mx-auto p-4 md:px-8 md:pt-4 md:pb-8 text-left">
      {/* Edit Warning Dialog */}
      {showEditWarning && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-[1000]" onClick={() => setShowEditWarning(false)}>
          <div className="bg-white rounded-lg max-w-xl w-[90%] shadow-elevated" onClick={e => e.stopPropagation()}>
            <div className="flex items-center gap-4 px-6 py-6 border-b border-border text-warning">
              <i className="fas fa-exclamation-triangle text-3xl"></i>
              <h3 className="m-0 text-xl font-semibold text-foreground">
                {t('Important: Response Cannot Be Edited After Submission')}
              </h3>
            </div>
            <div className="px-6 py-6">
              <p className="mb-4 leading-relaxed text-foreground">
                {t('Once you submit this form, you will NOT be able to edit your responses. Please review your answers carefully before submitting.')}
              </p>
              <p className="leading-relaxed text-foreground">
                {t('You can still save your responses as a draft and come back to edit them later before submitting.')}
              </p>
            </div>
            <div className="flex flex-col sm:flex-row justify-end gap-3 px-6 py-6 border-t border-border">
              <button type="button" className={btnSecondary} onClick={() => setShowEditWarning(false)}>
                {t('Go Back to Review')}
              </button>
              <button type="button" className={btnPrimary} onClick={handleConfirmSubmit} disabled={isSubmitting}>
                {isSubmitting ? t('Submitting...') : t('I Understand, Submit Now')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Test mode banner */}
      {!isPreview && testBannerText && (
        <div role="status" className="sticky top-0 z-20 flex items-center gap-3 p-4 mb-6 bg-amber-50 text-amber-800 rounded-lg border border-amber-200 text-sm">
          <i className="fas fa-flask text-xl"></i>
          {testBannerText}
        </div>
      )}

      {/* Closed form preview warning */}
      {!form.is_open && isPreview && (
        <div className="flex items-center gap-3 p-4 mb-6 bg-warning-bg text-warning rounded-lg border border-warning/20">
          <i className="fas fa-lock text-xl"></i>
          {t('Warning: This form is currently closed for submissions. In preview mode, you can still view the form, but submissions are disabled.')}{' '}
          {t('Switch the form to Testing to try submitting it.')}
        </div>
      )}

      {/* Form Header */}
      <div className="flex items-center gap-4 mb-8 flex-wrap">
        {formName && <h1 className="text-3xl font-semibold text-foreground m-0 w-full">{formName}</h1>}
        {isDirty && !isReadOnly && (
          <span className="inline-flex items-center gap-2 text-sm text-warning">
            <i className="fas fa-circle text-[0.5rem] animate-pulse"></i>
            {t('Unsaved changes')}
          </span>
        )}
        {saveSuccess && (
          <span className="inline-flex items-center gap-2 text-sm text-primary">
            <i className="fas fa-check-circle"></i>
            {t('Saved')}
          </span>
        )}
        {formDescription && (
          <div className="w-full mt-3 text-muted-foreground">
            <MarkdownRenderer source={formDescription} />
          </div>
        )}
      </div>

      {/* Progress Indicator */}
      {renderProgressIndicator()}

      {/* Error Banner */}
      {submitError && (
        <div className="flex items-center gap-3 p-4 mb-6 bg-error-container text-on-error-container rounded-lg border border-error/20">
          <i className="fas fa-exclamation-triangle text-xl"></i>
          {submitError}
        </div>
      )}

      {/* Validation Summary */}
      {hasValidated && errorCount > 0 && !showConfirmationPage && (
        <div className="flex items-center gap-3 p-4 mb-6 bg-warning-bg text-warning rounded-lg border border-warning/20">
          <i className="fas fa-exclamation-circle text-xl"></i>
          {t('{{count}} validation error(s) found. Please fix them before continuing.', { count: errorCount })}
        </div>
      )}

      {/* Form Content */}
      <form onSubmit={handleSubmit} className="flex flex-col gap-8">
        {renderFormContent()}
        {renderNavigation()}
      </form>
    </div>
  );
};

export default FormRenderer;
