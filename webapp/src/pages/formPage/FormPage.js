import React, { useState, useEffect, useCallback } from 'react';
import { Redirect } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import FormRenderer from '../formRenderer/FormRenderer';
import { formServices } from '../../services/form';
import { formResponseService } from '../../services/formResponse';
import history from '../../History';
import { resolveContentLanguage } from '../../utils/eventLanguages';
import { ConfirmModal } from '../../components/Modal';

/**
 * FormPage - Main page for responding to forms
 * Handles both single and multiple response modes
 */
const FormPage = (props) => {
  const formId = props.match.params.formId;
  const { t, i18n } = useTranslation();
  const contentLanguage = resolveContentLanguage(props.event, i18n.language);

  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState(null);
  const [responses, setResponses] = useState([]);
  const [currentResponse, setCurrentResponse] = useState(null);
  const [view, setView] = useState('loading'); // loading, list, form
  const [error, setError] = useState(null);
  const [submitSuccess, setSubmitSuccess] = useState(false);
  const [confirmWithdrawVisible, setConfirmWithdrawVisible] = useState(false);
  const [withdrawError, setWithdrawError] = useState(null);

  // Load form and user's responses
  const loadFormAndResponses = useCallback(async () => {
    setLoading(true);
    setError(null);

    try {
      // Load form structure
      const formResult = await formServices.getFormStructure(formId, i18n.language);
      
      if (formResult.error) {
        setError(formResult.error);
        setLoading(false);
        return;
      }

      const formData = formResult.form;
      setForm(formData);

      // Load existing responses
      const responseResult = await formResponseService.getResponse(formId);
      
      if (responseResult.error && responseResult.statusCode !== 404) {
        console.warn('Error loading responses:', responseResult.error);
      }

      const userResponses = responseResult.responses || [];
      setResponses(userResponses);

      // Determine initial view
      if (!formData.multiple_responses) {
        // Single response mode: show form immediately
        const existingResponse = userResponses.length > 0 ? userResponses[0] : null;
        setCurrentResponse(existingResponse);
        if (existingResponse && existingResponse.is_submitted) {
          setSubmitSuccess(true);
        } else {
          setView('form');
        }
      } else if (userResponses.length === 0) {
        // Multiple responses allowed, but no responses yet: show form
        setCurrentResponse(null);
        setView('form');
      } else {
        // Multiple responses and responses exist: show list
        setView('list');
      }

      setLoading(false);
    } catch (err) {
      setError(err.message || t('Failed to load form'));
      setLoading(false);
    }
  }, [formId, i18n.language, t]);

  useEffect(() => {
    loadFormAndResponses();
  }, [loadFormAndResponses]);

  // Handle creating new response
  const handleCreateNewResponse = () => {
    setCurrentResponse(null);
    setView('form');
  };

  // Open a response for viewing/editing. Read-only-ness (see
  // isCurrentResponseReadOnly below) is a derived flag rather than a refusal
  // here, so a submitted response in multiple-response mode can still be
  // opened - editable if the form allows it, read-only otherwise.
  const handleEditResponse = (response) => {
    setCurrentResponse(response);
    setView('form');
  };

  // Handle form submission (both draft and final submit)
  const handleSubmit = async (data) => {
    try {
      let result;

      if (currentResponse && currentResponse.id) {
        // Update existing response
        result = await formResponseService.updateResponse(
          formId,
          currentResponse.id,
          { answers: data.answers }
        );
      } else {
        // Create new response
        result = await formResponseService.createResponse(formId, {
          language: i18n.language,
          answers: data.answers
        });

        // If response already exists (in case of race condition), update it
        if (result.error && result.responseId) {
          result = await formResponseService.updateResponse(
            formId,
            result.responseId,
            { answers: data.answers }
          );
        }
      }

      if (result.error) {
        return { success: false, error: result.error };
      }

      // Update current response reference
      const savedResponse = result.response;
      setCurrentResponse(savedResponse);

      // Now submit if is_submitted is true
      if (data.is_submitted) {
        const submitResult = await formResponseService.submitResponse(
          formId,
          savedResponse.id
        );

        if (submitResult.error) {
          return {
            success: false,
            error: submitResult.error,
            validationErrors: submitResult.validationErrors
          };
        }

        // Success!
        setCurrentResponse(submitResult.response);
        setSubmitSuccess(true);
        return { success: true, data: submitResult.response };
      }

      return { success: true, data: savedResponse };
    } catch (err) {
      return { success: false, error: err.message || t('Failed to save response') };
    }
  };

  // Handle draft save
  const handleSave = async (data) => {
    try {
      let result;

      if (currentResponse && currentResponse.id) {
        // Update existing
        result = await formResponseService.updateResponse(
          formId,
          currentResponse.id,
          { answers: data.answers }
        );
      } else {
        // Create new
        result = await formResponseService.createResponse(formId, {
          language: i18n.language,
          answers: data.answers
        });

        if (result.error && result.responseId) {
          result = await formResponseService.updateResponse(
            formId,
            result.responseId,
            { answers: data.answers }
          );
        }
      }

      if (result.error) {
        return { success: false, error: result.error };
      }

      setCurrentResponse(result.response);
      return { success: true, data: result.response };
    } catch (err) {
      return { success: false, error: err.message || t('Failed to save draft') };
    }
  };

  const formAllowsEdits = !!form && form.allow_edits !== false;
  // A submitted response is read-only when the form forbids post-submission
  // edits; otherwise it stays editable.
  const isCurrentResponseReadOnly = !!(
    currentResponse && currentResponse.is_submitted && !formAllowsEdits
  );
  const formName = form && form.name
    ? (form.name[contentLanguage] || form.name.en || Object.values(form.name)[0] || '')
    : '';

  // Handle cancel
  const handleCancel = () => {
    if (form && form.multiple_responses && responses.length > 0) {
      setView('list');
    } else {
      history.goBack();
    }
  };

  // Handle back to list
  const handleBackToList = () => {
    loadFormAndResponses();
  };

  // Render response list (for multiple responses mode)
  const renderResponseList = () => {
    return (
      <div className="w-full max-w-4xl mx-auto space-y-6">
        <div className="text-center mb-8">
          <h1 className="font-heading text-2xl font-bold text-foreground mb-2">
            {formName || t('Form Responses')}
          </h1>
          <p className="text-muted-foreground text-sm">
            {t('You have {{count}} response(s) for this form', { count: responses.length })}
          </p>
        </div>

        <div className="flex justify-center mb-8">
          <button
            className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg text-sm font-semibold transition-colors bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm"
            onClick={handleCreateNewResponse}
          >
            <i className="fas fa-plus"></i>
            {t('Create New Response')}
          </button>
        </div>

        <div className="space-y-4">
          {responses.map(response => {
            const startedDate = new Date(response.started_timestamp);
            const submittedDate = response.submitted_timestamp 
              ? new Date(response.submitted_timestamp)
              : null;
            const isWithdrawn = response.is_withdrawn;

            return (
              <div 
                key={response.id} 
                className={`bg-white rounded-2xl shadow-sm border p-6 flex flex-col md:flex-row justify-between items-start md:items-center gap-4 transition-all hover:shadow-md ${
                  response.is_submitted ? 'border-green-200 bg-green-50/20' : 'border-amber-200 bg-amber-50/20'
                }`}
              >
                <div className="space-y-3 flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    {response.is_submitted ? (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-green-100 text-green-800">
                        <i className="fas fa-check-circle text-xs"></i>
                        {t('Submitted')}
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800">
                        <i className="fas fa-edit text-xs"></i>
                        {t('Draft')}
                      </span>
                    )}
                    {isWithdrawn && (
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-red-100 text-red-800">
                        <i className="fas fa-ban text-xs"></i>
                        {t('Withdrawn')}
                      </span>
                    )}
                  </div>
                  
                  <div className="flex gap-4 text-xs text-muted-foreground flex-wrap">
                    <span className="flex items-center gap-1.5">
                      <i className="far fa-clock"></i>
                      {t('Started')}: {startedDate.toLocaleDateString()}
                    </span>
                    {submittedDate && (
                      <span className="flex items-center gap-1.5">
                        <i className="far fa-calendar-check"></i>
                        {t('Submitted')}: {submittedDate.toLocaleDateString()}
                      </span>
                    )}
                  </div>

                  <p className="text-sm text-foreground/80">
                    {t('{{count}} answer(s) provided', { count: response.answers ? response.answers.length : 0 })}
                  </p>
                </div>

                <div className="flex gap-2 w-full md:w-auto">
                  {!response.is_submitted && !isWithdrawn && (
                    <button
                      className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold transition-colors bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm w-full md:w-auto"
                      onClick={() => handleEditResponse(response)}
                    >
                      <i className="fas fa-edit"></i>
                      {t('Continue Editing')}
                    </button>
                  )}
                  {response.is_submitted && !isWithdrawn && (
                    <button
                      className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg text-xs font-semibold transition-colors bg-surface-high text-foreground hover:bg-surface-high/80 border border-border w-full md:w-auto"
                      onClick={() => handleEditResponse(response)}
                    >
                      <i className={formAllowsEdits ? 'fas fa-edit' : 'fas fa-eye'}></i>
                      {formAllowsEdits ? t('Edit') : t('View')}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    );
  };

  const handleEdit = () => {
    setSubmitSuccess(false);
    setView('form');
  };

  const isApplicationForm = !!form && form.form_type === 'application';

  const handleWithdraw = async () => {
    setConfirmWithdrawVisible(false);
    setWithdrawError(null);
    const result = await formResponseService.withdrawResponse(formId, currentResponse.id);
    if (result.error) {
      setWithdrawError(result.error);
      return;
    }
    setSubmitSuccess(false);
    loadFormAndResponses();
  };

  // Render success message
  const renderSuccess = () => {
    const allowEdits = formAllowsEdits;
    return (
      <div className="w-full max-w-lg mx-auto flex items-center justify-center min-h-[400px] py-12">
        <div className="bg-white rounded-2xl shadow-sm border border-green-200 p-8 text-center space-y-6">
          <i className="fas fa-check-circle text-5xl text-green-500"></i>
          <h2 className="font-heading text-xl font-bold text-foreground">{t('Form Submitted Successfully!')}</h2>
          <p className="text-muted-foreground text-sm">{t('Thank you for your submission.')}</p>
          {currentResponse && currentResponse.is_test && (
            <p role="status" className="px-4 py-2 rounded-lg text-sm border bg-amber-50 text-amber-800 border-amber-200">
              {t('This is a test response.')}
            </p>
          )}

          <div className="flex flex-wrap gap-3 justify-center">
            {form && form.multiple_responses && (
              <button
                className="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-lg text-sm font-semibold transition-colors bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm"
                onClick={handleBackToList}
              >
                <i className="fas fa-list"></i>
                {t('View My Responses')}
              </button>
            )}
            {allowEdits && !form.multiple_responses && (
              <button
                className="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-lg text-sm font-semibold transition-colors bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm"
                onClick={handleEdit}
              >
                <i className="fas fa-edit"></i>
                {t('Edit Response')}
              </button>
            )}
            <button
              className="inline-flex items-center justify-center gap-1.5 px-5 py-2.5 rounded-lg text-sm font-semibold transition-colors bg-surface-high text-foreground hover:bg-surface-high/80 border border-border"
              onClick={() => history.goBack()}
            >
              <i className="fas fa-arrow-left"></i>
              {t('Go Back')}
            </button>
          </div>

          {isApplicationForm && currentResponse && (
            <div className="pt-4 border-t border-border space-y-2">
              <button
                className="text-sm font-semibold text-error hover:underline"
                onClick={() => setConfirmWithdrawVisible(true)}
              >
                {t('Withdraw application')}
              </button>
              {withdrawError && <p className="text-sm text-error">{withdrawError}</p>}
            </div>
          )}
        </div>

        <ConfirmModal
          visible={confirmWithdrawVisible}
          onOK={handleWithdraw}
          onCancel={() => setConfirmWithdrawVisible(false)}
          okText={t('Withdraw')}
          cancelText={t('Cancel')}
          danger
        >
          <p className="font-semibold mb-2">{t('Withdraw your application?')}</p>
          <p>{t('You will not be considered unless you submit your application again before the deadline.')}</p>
        </ConfirmModal>
      </div>
    );
  };

  // Render loading state
  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] gap-4 py-12">
        <div className="animate-spin rounded-full h-10 w-10 border-b-2 border-primary"></div>
        <p className="text-muted-foreground text-sm">{t('Loading form...')}</p>
      </div>
    );
  }

  // Render error state
  if (error) {
    return (
      <div className="w-full max-w-lg mx-auto flex items-center justify-center min-h-[400px] py-12">
        <div className="bg-error/10 text-error border border-error/20 p-6 rounded-2xl text-center space-y-4">
          <i className="fas fa-exclamation-triangle text-4xl block"></i>
          <h3 className="text-lg font-bold font-heading">{t('Error')}</h3>
          <p className="text-sm">{error}</p>
          <button
            className="inline-flex items-center justify-center px-5 py-2.5 rounded-lg text-sm font-semibold transition-colors bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm"
            onClick={() => history.goBack()}
          >
            {t('Go Back')}
          </button>
        </div>
      </div>
    );
  }

  // Render success view
  if (submitSuccess) {
    return (
      <div className="w-full max-w-5xl mx-auto pt-6">
        {renderSuccess()}
      </div>
    );
  }

  // Reviews are assigned, and need the application alongside them, so a
  // review form is only ever filled in from the review pages.
  if (form && form.form_type === 'review' && props.event) {
    return <Redirect to={`/${props.event.key}/reviews`} />;
  }

  // Render main content
  return (
    <div className="w-full max-w-5xl mx-auto pt-6">
      {view === 'list' && renderResponseList()}

      {view === 'form' && isApplicationForm && currentResponse && currentResponse.is_withdrawn && (
        <div className="mx-4 mb-2 flex items-center gap-3 p-4 rounded-xl border border-amber-200 bg-amber-50 text-amber-800 text-sm text-left">
          <i className="fas fa-info-circle" />
          {t('Your application has been withdrawn. Submit it again to be considered.')}
        </div>
      )}
      
      {view === 'form' && form && (
        <FormRenderer
          form={form}
          response={currentResponse}
          language={contentLanguage}
          onSubmit={handleSubmit}
          onSave={handleSave}
          onCancel={handleCancel}
          showConfirmation={true}
          // Only autosave drafts - autosaving an already-submitted response would
          // silently turn it back into a draft.
          autoSaveInterval={currentResponse && currentResponse.is_submitted ? 0 : 30000}
          readOnly={isCurrentResponseReadOnly}
        />
      )}
    </div>
  );
};

export default FormPage;
