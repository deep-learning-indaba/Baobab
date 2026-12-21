import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { organisersService } from '../../services/organisers';
import { Button } from '../../components/ui/button';
import { Badge } from '../../components/ui/badge';
import { ConfirmModal } from '../../components/Modal';
import FormTextBox from '../../components/form/FormTextBox';
import FormSelect from '../../components/form/FormSelect';
import { isValidEmail, organiserError } from './organiserErrors';

const normalise = (text) => (text || '').trim().replace(/\s+/g, ' ').toLowerCase();

const ErrorBox = ({ children }) => (
  <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
    {children}
  </div>
);

/** Search of the organisation's accounts, to link one to a person who has none. */
const FindAccount = ({ eventId, organiser, initialQuery, organisers, onLinked }) => {
  const { t } = useTranslation();
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState(null);
  const [hasMore, setHasMore] = useState(false);
  const [message, setMessage] = useState(null);
  const [searching, setSearching] = useState(false);
  const [toLink, setToLink] = useState(null);
  const [linkError, setLinkError] = useState(null);

  const search = (e) => {
    e.preventDefault();
    const q = query.trim().replace(/\s+/g, ' ');
    setResults(null);
    setHasMore(false);
    setMessage(null);
    if (q.replace(/ /g, '').length < 3) {
      setMessage(t('Type at least {{min}} characters.', { min: 3 }));
      return;
    }
    setSearching(true);
    organisersService.searchAccounts(eventId, q).then((result) => {
      setSearching(false);
      if (result.error) {
        setMessage(organiserError(t, result).message);
        return;
      }
      const found = result.data.results || [];
      setResults(found);
      setHasMore(!!result.data.has_more);
      if (found.length === 0) setMessage(t('No matching accounts. They may not have signed up yet.'));
    });
  };

  const link = (account) => {
    setToLink(null);
    setLinkError(null);
    organisersService.linkOrganiser(eventId, organiser.id, account.user_id).then((result) => {
      if (result.error) {
        setLinkError(organiserError(t, result).message);
        return;
      }
      onLinked();
    });
  };

  // Compared with the saved name, which is what the public list shows until the link is made.
  const choose = (account) => {
    if (normalise(account.name) !== normalise(organiser.name)) {
      setToLink(account);
    } else {
      link(account);
    }
  };

  const linkedTo = (account) => {
    const other = organisers.find((o) => o.id === account.linked_organiser_id);
    return other ? other.name : '';
  };

  return (
    <div className="rounded-lg bg-surface-low p-3 space-y-3">
      <form onSubmit={search} className="flex items-end gap-2 flex-wrap">
        <div className="flex-1 basis-48 min-w-0">
          <FormTextBox
            id={`organiser-${organiser.id}-search`}
            name={`organiser-${organiser.id}-search`}
            label={t('Search accounts by name or email')}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <Button type="submit" variant="outline" disabled={searching}>{t('Search')}</Button>
      </form>
      {message && <p role="status" className="text-sm text-muted-foreground">{message}</p>}
      {linkError && <ErrorBox>{linkError}</ErrorBox>}
      {results && results.length > 0 && (
        <ul className="space-y-2">
          {results.map((account) => {
            const taken = !!account.linked_organiser_id;
            return (
              <li key={account.user_id} className="rounded-lg border border-border bg-white p-3 flex items-center gap-2 flex-wrap">
                <div className="flex-1 basis-48 min-w-0">
                  <div className="font-semibold text-foreground break-words">{account.name}</div>
                  <div className="text-sm text-muted-foreground break-all">{account.email}</div>
                  <div className="text-sm text-muted-foreground break-words">
                    {[account.affiliation, account.country].filter(Boolean).join(', ')}
                  </div>
                  {taken && (
                    <div className="text-sm text-muted-foreground">
                      {t('Already linked to {{name}}', { name: linkedTo(account) })}
                    </div>
                  )}
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={taken}
                  aria-label={t('Link {{account}} to {{name}}', { account: account.name, name: organiser.name })}
                  onClick={() => choose(account)}
                >
                  {t('Link account')}
                </Button>
              </li>
            );
          })}
        </ul>
      )}
      {hasMore && (
        <p className="text-sm text-muted-foreground">{t('More accounts match. Add more of the name.')}</p>
      )}
      <ConfirmModal
        visible={!!toLink}
        okText={t('Link account')}
        cancelText={t('Cancel')}
        onOK={() => link(toLink)}
        onCancel={() => setToLink(null)}
      >
        <p>
          {t('The public list will show "{{account}}" instead of "{{typed}}".', {
            account: toLink ? toLink.name : '',
            typed: organiser.name,
          })}
        </p>
      </ConfirmModal>
    </div>
  );
};

const PersonRow = ({ eventId, organiser, organisers, committeeNames, onSaved, onReload }) => {
  const { t } = useTranslation();
  const status = organiser.account_status || (organiser.user_id ? 'active' : 'none');
  const editableName = status !== 'active';
  const [name, setName] = useState(organiser.entered_name || organiser.name || '');
  const [email, setEmail] = useState(organiser.email || '');
  const [showEmail, setShowEmail] = useState(!!organiser.show_email);
  const [gender, setGender] = useState(organiser.gender || null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  // {message, field} from the last save or unlink.
  const [error, setError] = useState(null);
  const [nameMissing, setNameMissing] = useState(false);
  const [emailInvalid, setEmailInvalid] = useState(false);
  const [finding, setFinding] = useState(false);

  const genderOptions = [
    { value: 'female', label: t('Female') },
    { value: 'male', label: t('Male') },
    { value: 'other', label: t('Other') },
    { value: 'prefer_not_to_say', label: t('Prefer not to say') },
    { value: null, label: t('Not recorded') },
  ];
  const selectedGender = genderOptions.find((o) => o.value === gender);

  const fieldError = (field) => (error && error.field === field ? error.message : '');
  const nameError = nameMissing ? t('This field is required.') : fieldError('name');
  const emailError = emailInvalid ? t('Enter a valid email address, like name@example.org.') : fieldError('email');
  const otherError = error && !['name', 'email'].includes(error.field) ? error.message : null;

  const save = () => {
    const missing = editableName && !name.trim();
    const badEmail = !!email.trim() && !isValidEmail(email.trim());
    setNameMissing(missing);
    setEmailInvalid(badEmail);
    if (missing || badEmail) return;
    setSaving(true);
    setSaved(false);
    setError(null);
    const fields = { email: email.trim() || null, show_email: showEmail, gender };
    if (editableName) fields.name = name.trim();
    organisersService.updateOrganiser(eventId, organiser.id, fields).then((result) => {
      setSaving(false);
      if (result.error) {
        setError(organiserError(t, result));
        return;
      }
      onSaved({ ...organiser, ...result.data });
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    });
  };

  const unlink = () => {
    setError(null);
    organisersService.unlinkOrganiser(eventId, organiser.id).then((result) => {
      if (result.error) {
        setError(organiserError(t, result));
        return;
      }
      onReload();
    });
  };

  return (
    <li className="rounded-lg border border-border p-3 space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-semibold text-foreground break-words min-w-0">{organiser.name}</span>
        {status === 'active' && <Badge variant="success">{t('Linked account')}</Badge>}
        {status === 'inactive' && <Badge variant="warning">{t('Account deactivated')}</Badge>}
        {status === 'none' && <Badge variant="outline">{t('Not linked')}</Badge>}
        <Badge variant={organiser.profile_public ? 'action' : 'outline'}>
          {organiser.profile_public ? t('Public profile') : t('Profile not public')}
        </Badge>
      </div>
      {status === 'active' && (
        <p className="text-sm text-foreground break-words">
          {t('Listed publicly as {{name}}', { name: organiser.name })}
        </p>
      )}
      {status !== 'none' && organiser.account_email && (
        <div className="text-sm text-muted-foreground break-all">{organiser.account_email}</div>
      )}
      <div className="text-sm text-foreground">{committeeNames.join(', ')}</div>
      {editableName && (
        <FormTextBox
          id={`organiser-${organiser.id}-name`}
          name={`organiser-${organiser.id}-name`}
          label={`${t('Name')} *`}
          value={name}
          required
          showError={!!nameError}
          errorText={nameError}
          onChange={(e) => setName(e.target.value)}
        />
      )}
      {status !== 'none' && (
        <div>
          <Button variant="outline" size="sm" onClick={unlink}>
            {t('Unlink')}
          </Button>
        </div>
      )}
      {status === 'none' && (
        <div className="space-y-3">
          <div>
            <Button variant="outline" size="sm" aria-expanded={finding} onClick={() => setFinding(!finding)}>
              <i className="fas fa-search" aria-hidden="true" />
              {t('Find account')}
            </Button>
          </div>
          {finding && (
            <FindAccount
              eventId={eventId}
              organiser={organiser}
              initialQuery={name}
              organisers={organisers}
              onLinked={() => { setFinding(false); onReload(); }}
            />
          )}
        </div>
      )}
      <FormTextBox
        id={`organiser-${organiser.id}-email`}
        name={`organiser-${organiser.id}-email`}
        type="email"
        label={t('Contact email')}
        value={email}
        showError={!!emailError}
        errorText={emailError}
        onChange={(e) => { setEmail(e.target.value); setEmailInvalid(false); }}
      />
      <label className="flex items-center gap-2 text-sm text-foreground">
        <input type="checkbox" checked={showEmail} onChange={(e) => setShowEmail(e.target.checked)} />
        {t('Show publicly')}
      </label>
      <FormSelect
        id={`organiser-${organiser.id}-gender`}
        label={t('Gender')}
        value={selectedGender}
        options={genderOptions}
        onChange={(id, option) => setGender(option.value)}
      />
      {otherError && <ErrorBox>{otherError}</ErrorBox>}
      <div className="flex items-center gap-3">
        <Button disabled={saving} onClick={save}>{t('Save')}</Button>
        {saved && <span role="status" className="text-sm text-muted-foreground">{t('Saved')}</span>}
      </div>
    </li>
  );
};

/** One row per organiser of the event, with the details that are not tied to a committee. */
const OrganiserPeople = ({ eventId, organisers, committees, localised, onSaved, onReload }) => {
  const { t } = useTranslation();
  return (
    <>
      <h2 className="font-heading text-lg font-semibold text-foreground">{t('People')}</h2>
      {organisers.length === 0 && (
        <p className="text-sm text-muted-foreground">{t('Nobody has been added to a committee yet.')}</p>
      )}
      <ul className="space-y-3">
        {organisers.map((organiser) => (
          <PersonRow
            key={organiser.id}
            eventId={eventId}
            organiser={organiser}
            organisers={organisers}
            committeeNames={(organiser.committee_ids || [])
              .map((id) => committees.find((c) => c.id === id))
              .filter(Boolean)
              .map((c) => localised(c.name))}
            onSaved={onSaved}
            onReload={onReload}
          />
        ))}
      </ul>
    </>
  );
};

export default OrganiserPeople;
