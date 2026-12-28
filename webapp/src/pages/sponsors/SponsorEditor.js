import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { sponsorsService } from '../../services/sponsors';
import { getEventLanguages } from '../../utils/eventLanguages';
import { isEventAdmin, isSponsorRep } from '../../utils/user';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import Loading from '../../components/Loading';
import TranslatableFieldGroup from '../formEditor/components/TranslatableFieldGroup';
import ImageField from '../organisationSettings/components/ImageField';
import SocialLinksEditor from './components/SocialLinksEditor';
import SponsorDocumentsEditor, { newDocumentKey } from './components/SponsorDocumentsEditor';
import { IMAGE_ACCEPT, SPONSOR_TIERS, sponsorFormError } from './sponsorConstants';

const inputClass = 'w-full px-3 py-2 border border-border rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-ring';
const labelClass = 'block text-sm font-semibold text-foreground/90 mb-1';

const ErrorBox = ({ children }) => (
  <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
    {children}
  </div>
);

const FieldError = ({ message }) => (message ? <span role="alert" className="block text-xs text-error mt-1">{message}</span> : null);

const compactTexts = (texts) => {
  const result = {};
  Object.keys(texts || {}).forEach((code) => {
    const value = (texts[code] || '').trim();
    if (value) result[code] = value;
  });
  return result;
};

const EMPTY_FORM = {
  name: '', tier: 'community', status: 'draft', booth_number: '',
  tagline: {}, description: {}, website: '', logo_file_id: '', banner_file_id: '',
  category_ids: [], social_links: [], documents: [],
};

// The editor's form state from a sponsor loaded with edit=true.
const formFromSponsor = (sponsor) => ({
  name: sponsor.name || '',
  tier: sponsor.tier,
  status: sponsor.status,
  booth_number: sponsor.booth_number || '',
  tagline: sponsor.tagline || {},
  description: sponsor.description || {},
  website: sponsor.website || '',
  logo_file_id: sponsor.logo_file_id || '',
  banner_file_id: sponsor.banner_file_id || '',
  category_ids: sponsor.category_ids || [],
  social_links: (sponsor.social_links || []).map((l) => ({ platform: l.platform, url: l.url })),
  documents: (sponsor.documents || []).map((d) => ({
    key: newDocumentKey(),
    title: d.title || {},
    description: d.description || {},
    doc_type: d.doc_type,
    source: d.file_id ? 'file' : 'link',
    file_id: d.file_id || null,
    filename: d.filename || null,
    url: d.url || '',
  })),
});

// The request body. A representative's body leaves out the keys only admins may change.
const bodyFromForm = (form, isAdmin) => {
  const body = {
    tagline: compactTexts(form.tagline),
    description: compactTexts(form.description),
    website: form.website.trim() || null,
    logo_file_id: form.logo_file_id || null,
    banner_file_id: form.banner_file_id || null,
    category_ids: form.category_ids,
    social_links: form.social_links.map((l) => ({ platform: l.platform, url: l.url.trim() })),
    documents: form.documents.map((d) => ({
      title: compactTexts(d.title),
      description: Object.keys(compactTexts(d.description)).length ? compactTexts(d.description) : null,
      doc_type: d.doc_type,
      file_id: d.source === 'file' ? d.file_id : null,
      filename: d.source === 'file' ? d.filename : null,
      url: d.source === 'link' ? (d.url.trim() || null) : null,
    })),
  };
  if (isAdmin) {
    body.name = form.name.trim();
    body.tier = form.tier;
    body.status = form.status;
    body.booth_number = form.booth_number.trim() || null;
  }
  return body;
};

/** Inline form for a new category: one name per event language. */
const NewCategoryForm = ({ languages, onCreate, onCancel }) => {
  const { t } = useTranslation();
  const [names, setNames] = useState({});
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const primary = languages[0].code;

  const submit = () => {
    if (!(names[primary] || '').trim()) {
      setError(t('This field is required.'));
      return;
    }
    setSaving(true);
    setError('');
    onCreate(compactTexts(names)).then((message) => {
      setSaving(false);
      if (message) setError(message);
    });
  };

  return (
    <div className="mt-3 rounded-xl border border-border p-4 space-y-3">
      {languages.map((l) => (
        <div key={l.code}>
          <label className={labelClass} htmlFor={`new-category-${l.code}`}>
            {`${t('Category name')} (${t(l.description)})`}{l.code === primary ? ' *' : ''}
          </label>
          <input id={`new-category-${l.code}`} className={inputClass} value={names[l.code] || ''}
            onChange={(e) => setNames({ ...names, [l.code]: e.target.value })} />
        </div>
      ))}
      <FieldError message={error} />
      <div className="flex gap-2">
        <Button type="button" disabled={saving} onClick={submit}>{t('Add category')}</Button>
        <Button type="button" variant="outline" onClick={onCancel}>{t('Cancel')}</Button>
      </div>
    </div>
  );
};

/**
 * One editor for creating a sponsor (event admins), editing any sponsor (event admins) and editing
 * the content of a sponsor's own profile (its representatives).
 */
const SponsorEditor = ({ event, organisation, user, match, history }) => {
  const { t, i18n } = useTranslation();
  const uiLanguage = (i18n.language || 'en').slice(0, 2);
  const sponsorId = match && match.params ? match.params.sponsorId : undefined;
  const creating = sponsorId === undefined;
  const eventKey = event && event.key;
  const eventId = event && event.id;

  const isAdmin = isEventAdmin(user, event);
  const allowed = creating ? isAdmin : (isAdmin || isSponsorRep(user, event, sponsorId));

  const eventLanguages = getEventLanguages(event, organisation);
  const languages = eventLanguages.length ? eventLanguages : [{ code: 'en', description: 'English' }];

  const [form, setForm] = useState(creating ? EMPTY_FORM : null);
  const [representatives, setRepresentatives] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loadStatus, setLoadStatus] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [addingCategory, setAddingCategory] = useState(false);

  const load = useCallback(() => {
    if (!eventId || !allowed) return;
    const requests = [sponsorsService.listCategories(eventId, { language: uiLanguage })];
    if (!creating) requests.push(sponsorsService.get(sponsorId, { edit: true, language: uiLanguage }));
    Promise.all(requests).then(([categoryResult, sponsorResult]) => {
      if (sponsorResult && sponsorResult.error) {
        setLoadStatus(sponsorResult.statusCode || 0);
        return;
      }
      setCategories(categoryResult.data || []);
      if (sponsorResult) {
        setForm(formFromSponsor(sponsorResult.data));
        setRepresentatives(sponsorResult.data.representatives || []);
      }
      setLoadStatus(200);
    });
  }, [eventId, allowed, creating, sponsorId, uiLanguage]);

  useEffect(() => { load(); }, [load]);

  if (!event) return <Loading />;

  if (!allowed) {
    return (
      <div className="max-w-3xl mx-auto py-8 px-4">
        <ErrorBox>{t("You don't have permission to view this page.")}</ErrorBox>
      </div>
    );
  }

  if (loadStatus !== null && loadStatus !== 200) {
    return (
      <div className="max-w-3xl mx-auto py-8 px-4">
        <ErrorBox>
          {loadStatus === 404
            ? t("This sponsor isn't available.")
            : loadStatus === 401 || loadStatus === 403
              ? t("You don't have permission to view this page.")
              : t('Something went wrong. Please try again.')}
        </ErrorBox>
      </div>
    );
  }
  if (!form) return <Loading />;

  const setField = (patch) => setForm((f) => ({ ...f, ...patch }));
  const fieldError = (field) => (error && error.field === field && error.index === null ? error.message : '');
  const rowErrors = (field) => (
    error && error.field === field && error.index !== null ? { [error.index]: error.message } : null);
  const unplacedError = error && !error.field ? error.message : '';

  const toggleCategory = (id) => setField({
    category_ids: form.category_ids.includes(id)
      ? form.category_ids.filter((c) => c !== id)
      : [...form.category_ids, id],
  });

  // Resolves to an error message, or '' once the category exists and is ticked.
  const createCategory = (names) => sponsorsService.createCategory(eventId, names).then((result) => {
    if (result.error) return result.error;
    setCategories((list) => [...list, result.data]);
    setForm((f) => ({ ...f, category_ids: [...f.category_ids, result.data.id] }));
    setAddingCategory(false);
    return '';
  });

  const profilePath = (id) => `/${eventKey}/sponsors/${id}`;
  const cancelPath = creating ? `/${eventKey}/sponsorsAdmin` : profilePath(sponsorId);

  const save = (e) => {
    e.preventDefault();
    if (isAdmin && !form.name.trim()) {
      setError({ field: 'name', index: null, message: t('This field is required.') });
      return;
    }
    setSaving(true);
    setError(null);
    const body = bodyFromForm(form, isAdmin);
    const request = creating
      ? sponsorsService.create(eventId, body)
      : sponsorsService.update(sponsorId, body);
    request.then((result) => {
      setSaving(false);
      if (result.error) {
        setError(sponsorFormError(t, result));
        return;
      }
      history.push(creating ? `/${eventKey}/sponsorsAdmin` : profilePath(sponsorId));
    });
  };

  return (
    <form onSubmit={save} noValidate className="max-w-3xl mx-auto py-8 px-4 space-y-6">
      <h1 className="font-heading text-2xl font-semibold text-foreground">
        {creating ? t('New sponsor') : t('Edit sponsor')}
      </h1>

      {isAdmin && (
        <Card className="p-5 space-y-4">
          <h2 className="font-heading text-lg font-semibold text-foreground">{t('Details')}</h2>
          <div>
            <label className={labelClass} htmlFor="sponsor-name">{t('Name')} *</label>
            <input id="sponsor-name" className={inputClass} value={form.name} maxLength={200}
              onChange={(e) => setField({ name: e.target.value })} />
            <FieldError message={fieldError('name')} />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div>
              <label className={labelClass} htmlFor="sponsor-tier">{t('Tier')}</label>
              <select id="sponsor-tier" className={`${inputClass} bg-white`} value={form.tier}
                onChange={(e) => setField({ tier: e.target.value })}>
                {SPONSOR_TIERS.map((tier) => <option key={tier.value} value={tier.value}>{t(tier.label)}</option>)}
              </select>
              <FieldError message={fieldError('tier')} />
            </div>
            <div>
              <label className={labelClass} htmlFor="sponsor-booth">{t('Booth number')}</label>
              <input id="sponsor-booth" className={inputClass} value={form.booth_number} maxLength={20}
                onChange={(e) => setField({ booth_number: e.target.value })} />
              <FieldError message={fieldError('booth_number')} />
            </div>
            <div>
              <label className={labelClass} htmlFor="sponsor-status">{t('Status')}</label>
              <select id="sponsor-status" className={`${inputClass} bg-white`} value={form.status}
                onChange={(e) => setField({ status: e.target.value })}>
                <option value="draft">{t('Draft')}</option>
                <option value="published">{t('Published')}</option>
              </select>
              <FieldError message={fieldError('status')} />
            </div>
          </div>
        </Card>
      )}

      <Card className="p-5 space-y-4">
        <h2 className="font-heading text-lg font-semibold text-foreground">{t('Profile')}</h2>
        <div>
          <TranslatableFieldGroup
            label={t('Tagline')}
            values={form.tagline}
            languages={languages}
            onChange={(code, value) => setField({ tagline: { ...form.tagline, [code]: value } })}
          />
          <FieldError message={fieldError('tagline')} />
        </div>
        <div>
          <TranslatableFieldGroup
            label={t('Description')}
            values={form.description}
            languages={languages}
            multiline
            markdown
            onChange={(code, value) => setField({ description: { ...form.description, [code]: value } })}
          />
          <FieldError message={fieldError('description')} />
        </div>
        <div>
          <label className={labelClass} htmlFor="sponsor-website">{t('Website')}</label>
          <input id="sponsor-website" type="url" className={inputClass} value={form.website}
            placeholder="https://" onChange={(e) => setField({ website: e.target.value })} />
          <FieldError message={fieldError('website')} />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <ImageField id="sponsor-logo" label={t('Logo')} hint={t('Square image, at least 256×256.')}
            accept={IMAGE_ACCEPT} value={form.logo_file_id} error={fieldError('logo_file_id')}
            onChange={(id) => setField({ logo_file_id: id })} />
          <ImageField id="sponsor-banner" label={t('Banner')} hint={t('Wide image, about 4:1.')}
            accept={IMAGE_ACCEPT} value={form.banner_file_id} error={fieldError('banner_file_id')}
            onChange={(id) => setField({ banner_file_id: id })} />
        </div>
        <div>
          <span className={labelClass}>{t('Categories')}</span>
          {categories.length === 0 && <p className="text-xs text-muted-foreground">{t('No categories yet.')}</p>}
          <div className="flex flex-wrap gap-2">
            {categories.map((c) => (
              <label key={c.id}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs cursor-pointer ${
                  form.category_ids.includes(c.id) ? 'border-action bg-action/10 text-action' : 'border-border text-foreground'}`}>
                <input type="checkbox" className="sr-only" checked={form.category_ids.includes(c.id)}
                  onChange={() => toggleCategory(c.id)} />
                {c.name}
              </label>
            ))}
          </div>
          <FieldError message={fieldError('category_ids')} />
          {isAdmin && !addingCategory && (
            <button type="button" onClick={() => setAddingCategory(true)}
              className="mt-2 text-xs text-action hover:underline cursor-pointer">
              {t('Add category')}
            </button>
          )}
          {isAdmin && addingCategory && (
            <NewCategoryForm languages={languages} onCreate={createCategory}
              onCancel={() => setAddingCategory(false)} />
          )}
        </div>
      </Card>

      <Card className="p-5 space-y-4">
        <h2 className="font-heading text-lg font-semibold text-foreground">{t('Social links')}</h2>
        <SocialLinksEditor links={form.social_links} errors={rowErrors('social_links')}
          onChange={(links) => setField({ social_links: links })} />
        <FieldError message={fieldError('social_links')} />
      </Card>

      <Card className="p-5 space-y-4">
        <h2 className="font-heading text-lg font-semibold text-foreground">{t('Documents')}</h2>
        <SponsorDocumentsEditor documents={form.documents} languages={languages}
          errors={rowErrors('documents')} onChange={(documents) => setField({ documents })} />
        <FieldError message={fieldError('documents')} />
      </Card>

      {isAdmin && !creating && (
        <Card className="p-5 space-y-3">
          <h2 className="font-heading text-lg font-semibold text-foreground">{t('Representatives')}</h2>
          {representatives.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t('No representatives yet.')}</p>
          ) : (
            <ul className="text-sm space-y-1">
              {representatives.map((r) => (
                <li key={r.event_role_id}>{r.name} <span className="text-muted-foreground">({r.email})</span></li>
              ))}
            </ul>
          )}
          <Link to={`/${eventKey}/eventRoleAdmin`} className="text-sm text-action hover:underline">
            {t('Link representatives on the Event Roles page.')}
          </Link>
        </Card>
      )}

      {unplacedError && <ErrorBox>{unplacedError}</ErrorBox>}
      {error && error.field && <ErrorBox>{t('Some fields need your attention. See the messages above.')}</ErrorBox>}

      <div className="flex gap-2">
        <Button type="submit" disabled={saving}>{saving ? t('Saving...') : t('Save')}</Button>
        <Button type="button" variant="outline" onClick={() => history.push(cancelPath)}>{t('Cancel')}</Button>
      </div>
    </form>
  );
};

export default SponsorEditor;
