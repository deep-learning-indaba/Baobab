import React, { useState, useEffect } from 'react';
import VisibilityExpressionEditor from './VisibilityExpressionEditor';
import { formServices } from '../../../services/form/form.service';
import { formResponseService } from '../../../services/formResponse';
import DeleteTestResponsesDialog from '../../../components/form/DeleteTestResponsesDialog';

// Matches REVIEW_SETTING_DEFAULTS in api/app/forms/system.py, which applies
// when the setting has never been saved.
const DEFAULT_REVIEWS_REQUIRED = 3;

const ReviewsRequiredField = ({ value, onChange, t }) => {
  // Held as text so the field can be cleared while typing; only a whole number
  // of at least 1 is written back to the form.
  const [text, setText] = useState(String(value || DEFAULT_REVIEWS_REQUIRED));
  const parsed = Number(text);
  const valid = Number.isInteger(parsed) && parsed >= 1;

  const handleChange = (e) => {
    setText(e.target.value);
    const next = Number(e.target.value);
    if (Number.isInteger(next) && next >= 1) onChange(next);
  };

  return (
    <div>
      <label htmlFor="num-reviews-required" className="block text-sm font-medium text-foreground mb-2">
        {t('Reviews required per application')}
      </label>
      <input
        id="num-reviews-required"
        type="number"
        min="1"
        step="1"
        value={text}
        onChange={handleChange}
        aria-invalid={!valid}
        className={`w-32 px-3 py-2 border rounded-md text-sm bg-white focus:outline-none focus:ring-2 focus:ring-ring ${valid ? 'border-border' : 'border-error'}`}
      />
      <span className={`block text-xs mt-1 ${valid ? 'text-muted-foreground' : 'text-error'}`}>
        {valid
          ? t('Applications stop being offered for assignment once they have this many reviewers, and count as fully reviewed once this many reviews are submitted.')
          : t('Enter a whole number of at least 1.')}
      </span>
    </div>
  );
};

const FORM_STATUSES = ['closed', 'testing', 'open'];

const getFormStatus = (form) => {
  if (form.is_open) return 'open';
  return form.test_mode ? 'testing' : 'closed';
};

const TestLinkField = ({ url, t }) => {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    if (!navigator.clipboard) return;
    navigator.clipboard.writeText(url).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    });
  };

  return (
    <div className="mt-3">
      <label htmlFor="form-test-link" className="block text-sm font-medium text-foreground mb-2">{t('Test link')}</label>
      <div className="flex gap-2">
        <input
          id="form-test-link"
          type="text"
          readOnly
          value={url}
          onFocus={(e) => e.target.select()}
          className="flex-1 min-w-0 px-3 py-2 border border-border rounded-md text-sm bg-surface focus:outline-none focus:ring-2 focus:ring-ring"
        />
        <button
          type="button"
          onClick={handleCopy}
          className="px-4 py-2 border border-border rounded-md text-sm font-medium bg-white hover:bg-surface-low transition-colors"
        >
          {copied ? t('Copied') : t('Copy')}
        </button>
      </div>
    </div>
  );
};

const FormSettingsPanel = ({ form, onChange, onClose, t, eventId, eventKey }) => {
  const [confirmDeleteTests, setConfirmDeleteTests] = useState(false);
  const [deleteTestsError, setDeleteTestsError] = useState(null);
  const [availableForms, setAvailableForms] = useState([]);
  const [loadingForms, setLoadingForms] = useState(false);

  useEffect(() => {
    const fetchAvailableForms = async () => {
      setLoadingForms(true);
      try {
        // Scoped to this event - an unscoped list would offer every form in the
        // system as a link target, leaking other events' form names and
        // allowing links across events.
        const response = await formServices.getFormList(eventId, { is_active: true });
        if (response.forms) {
          setAvailableForms(response.forms.filter(f => f.id !== form.id));
        }
      } catch (error) {
        console.error('Error fetching forms:', error);
      } finally {
        setLoadingForms(false);
      }
    };
    if (eventId) fetchAvailableForms();
  }, [form.id, eventId]);

  const handleChange = (field, value) => onChange(field, value);
  const handleSettingsChange = (settingKey, value) =>
    onChange('settings', { ...form.settings, [settingKey]: value });

  const statusLabels = {
    closed: { title: t('Closed'), description: t('Nobody can submit responses.') },
    testing: { title: t('Testing'), description: t('Only event admins and form testers can submit. Their responses are marked as tests.') },
    open: { title: t('Open'), description: t("Anyone allowed by the form's rules can submit.") }
  };
  const formStatus = getFormStatus(form);
  const testResponseCount = form.test_response_count || 0;

  const handleStatusChange = (status) => {
    onChange('is_open', status === 'open');
    onChange('test_mode', status === 'testing');
  };

  const handleDeleteTestResponses = async () => {
    setConfirmDeleteTests(false);
    setDeleteTestsError(null);
    const result = await formResponseService.deleteTestResponses(eventId, form.id);
    if (result.error) {
      setDeleteTestsError(result.error);
      return;
    }
    onChange('test_response_count', 0);
  };

  const sectionHeadingCls = "text-base font-semibold text-foreground mt-0 mb-4 pb-2 border-b-2 border-border";

  const ToggleRow = ({ checked, onChange: onChangeProp, title, description }) => (
    <label className="flex items-center gap-4 p-4 border border-border rounded-lg cursor-pointer hover:bg-surface-low transition-colors mb-3 last:mb-0">
      <input type="checkbox" className="sr-only" checked={checked} onChange={(e) => onChangeProp(e.target.checked)} />
      <span className="form-toggle" />
      <div className="flex flex-col gap-0.5 flex-1">
        <span className="font-medium text-foreground text-sm">{title}</span>
        <span className="text-sm text-muted-foreground leading-snug">{description}</span>
      </div>
    </label>
  );

  return (
    /* Overlay */
    <div className="fixed inset-0 bg-black/50 flex justify-end z-[1000]" onClick={onClose}>
      {/* Panel */}
      <div
        className="bg-white w-full max-w-[500px] h-screen overflow-y-auto shadow-elevated flex flex-col animate-slide-in-panel"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex justify-between items-center px-6 py-5 border-b border-border bg-surface flex-shrink-0">
          <h2 className="text-xl font-semibold text-foreground m-0">{t('Form Settings')}</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label={t('Close')}
            className="p-2 text-muted-foreground hover:text-foreground text-xl transition-colors border-none bg-transparent cursor-pointer"
          >
            <i className="fas fa-times"></i>
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-6">
          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Display Settings')}</h3>
            <ToggleRow
              checked={form.settings.page_per_section || false}
              onChange={(v) => handleSettingsChange('page_per_section', v)}
              title={t('Display each section as a separate page')}
              description={t('Users will navigate between sections using Next/Previous buttons')}
            />
          </section>

          {form.form_type === 'review' && (
            <section className="mb-8">
              <h3 className={sectionHeadingCls}>{t('Review Settings')}</h3>
              <ReviewsRequiredField
                value={form.settings.num_reviews_required}
                onChange={(v) => handleSettingsChange('num_reviews_required', v)}
                t={t}
              />
            </section>
          )}

          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Submission Settings')}</h3>
            <ToggleRow
              checked={form.multiple_responses || false}
              onChange={(v) => handleChange('multiple_responses', v)}
              title={t('Allow multiple responses')}
              description={t('Users can submit the form multiple times')}
            />
            <ToggleRow
              checked={form.allow_edits !== false}
              onChange={(v) => handleChange('allow_edits', v)}
              title={t('Allow editing after submission')}
              description={t('Users can edit their responses after submitting. If disabled, responses cannot be edited once submitted.')}
            />
          </section>

          <section className="mb-8">
            <VisibilityExpressionEditor
              expression={form.visibility_expression}
              onChange={(value) => handleChange('visibility_expression', value)}
              scope="form"
              eventId={eventId}
            />
          </section>

          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Form Linking')}</h3>
            <div className="mb-4">
              <label className="block text-sm font-medium text-foreground mb-2">{t('Link to Form')}</label>
              <select
                value={form.linked_form_id || ''}
                onChange={(e) => handleChange('linked_form_id', e.target.value ? parseInt(e.target.value) : null)}
                disabled={loadingForms}
                className="w-full px-3 py-2 border border-border rounded-md text-sm bg-white cursor-pointer focus:outline-none focus:ring-2 focus:ring-ring disabled:bg-surface disabled:cursor-not-allowed"
              >
                <option value="">{t('No linked form')}</option>
                {availableForms.map(f => (
                  <option key={f.id} value={f.id}>
                    {typeof f.name === 'object' ? (f.name.en || Object.values(f.name)[0]) : f.name}
                  </option>
                ))}
              </select>
              <span className="block text-xs text-muted-foreground italic mt-1">
                {t('Link this form to another form to pre-populate responses')}
              </span>
            </div>
          </section>

          <section className="mb-8">
            <h3 className={sectionHeadingCls}>{t('Form Status')}</h3>
            <fieldset className="border-0 p-0 m-0 mb-3">
              <legend className="text-sm font-medium text-foreground mb-2 p-0">{t('Form status')}</legend>
              {FORM_STATUSES.map((status) => (
                <label
                  key={status}
                  className="flex items-start gap-3 p-4 border border-border rounded-lg cursor-pointer hover:bg-surface-low transition-colors mb-2 last:mb-0"
                >
                  <input
                    type="radio"
                    name="form-status"
                    value={status}
                    checked={formStatus === status}
                    onChange={() => handleStatusChange(status)}
                    className="mt-1"
                  />
                  <div className="flex flex-col gap-0.5 flex-1">
                    <span className="font-medium text-foreground text-sm">{statusLabels[status].title}</span>
                    <span className="text-sm text-muted-foreground leading-snug">{statusLabels[status].description}</span>
                  </div>
                </label>
              ))}
            </fieldset>
            {formStatus === 'testing' && form.id && (
              <div className="mb-3">
                <TestLinkField url={`${window.location.origin}/${eventKey}/forms/${form.id}`} t={t} />
              </div>
            )}
            {formStatus === 'open' && testResponseCount > 0 && (
              <div role="status" className="mb-3 px-4 py-3 rounded-lg text-sm border bg-amber-50 text-amber-700 border-amber-200">
                {t("This form still has {{count}} test responses. They're excluded from statistics and review assignment, but you may want to delete them first.", { count: testResponseCount })}
                {' '}
                <button
                  type="button"
                  onClick={() => setConfirmDeleteTests(true)}
                  className="font-medium underline bg-transparent border-none p-0 cursor-pointer text-amber-700"
                >
                  {t('Delete test responses')}
                </button>
              </div>
            )}
            {deleteTestsError && (
              <div className="mb-3 px-4 py-3 rounded-lg text-sm border bg-error/10 text-error border-error/20">
                {deleteTestsError}
              </div>
            )}
            <ToggleRow
              checked={form.is_active || false}
              onChange={(v) => handleChange('is_active', v)}
              title={t('Form is active')}
              description={t('Inactive forms are hidden from users')}
            />
          </section>
        </div>

        {/* Footer */}
        <div className="px-6 py-4 border-t border-border bg-surface flex-shrink-0">
          <button
            type="button"
            onClick={onClose}
            className="w-full py-3 bg-primary text-white rounded-md font-medium text-sm hover:bg-primary-container transition-colors"
          >
            {t('Close')}
          </button>
        </div>
        <DeleteTestResponsesDialog
          visible={confirmDeleteTests}
          count={testResponseCount}
          onOK={handleDeleteTestResponses}
          onCancel={() => setConfirmDeleteTests(false)}
        />
      </div>
    </div>
  );
};

export default FormSettingsPanel;
