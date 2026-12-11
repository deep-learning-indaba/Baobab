import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { organisersService } from '../../services/organisers';
import { Button } from '../../components/ui/button';
import { Badge } from '../../components/ui/badge';
import FormTextBox from '../../components/form/FormTextBox';
import FormSelect from '../../components/form/FormSelect';

const PersonRow = ({ eventId, organiser, committeeNames, onSaved }) => {
  const { t } = useTranslation();
  const [indabaEmail, setIndabaEmail] = useState(organiser.indaba_email || '');
  const [showEmail, setShowEmail] = useState(!!organiser.show_email);
  const [gender, setGender] = useState(organiser.gender || null);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState(null);

  const genderOptions = [
    { value: 'female', label: t('Female') },
    { value: 'male', label: t('Male') },
    { value: 'other', label: t('Other') },
    { value: 'prefer_not_to_say', label: t('Prefer not to say') },
    { value: null, label: t('Not recorded') },
  ];
  const selectedGender = genderOptions.find((o) => o.value === gender);

  const save = () => {
    setSaving(true);
    setSaved(false);
    setError(null);
    organisersService.updateOrganiser(eventId, organiser.id, {
      indaba_email: indabaEmail.trim() || null,
      show_email: showEmail,
      gender,
    }).then((result) => {
      setSaving(false);
      if (result.error) {
        setError(t('Something went wrong. Please try again.'));
        return;
      }
      onSaved({ ...organiser, ...result.data });
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    });
  };

  return (
    <li className="rounded-lg border border-border p-3 space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        <span className="font-semibold text-foreground break-words">{organiser.name}</span>
        <Badge variant={organiser.profile_public ? 'action' : 'outline'}>
          {organiser.profile_public ? t('Public profile') : t('Profile not public')}
        </Badge>
      </div>
      <div className="text-sm text-muted-foreground break-all">{organiser.account_email}</div>
      <div className="text-sm text-foreground">{committeeNames.join(', ')}</div>
      <FormTextBox
        id={`organiser-${organiser.id}-indaba-email`}
        name={`organiser-${organiser.id}-indaba-email`}
        type="email"
        label={t('Indaba email')}
        value={indabaEmail}
        onChange={(e) => setIndabaEmail(e.target.value)}
      />
      <label className="flex items-center gap-2 text-sm text-foreground">
        <input type="checkbox" checked={showEmail} onChange={(e) => setShowEmail(e.target.checked)} />
        {t('Show on the website')}
      </label>
      <FormSelect
        id={`organiser-${organiser.id}-gender`}
        label={t('Gender')}
        value={selectedGender}
        options={genderOptions}
        onChange={(id, option) => setGender(option.value)}
      />
      {error && (
        <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
          {error}
        </div>
      )}
      <div className="flex items-center gap-3">
        <Button disabled={saving} onClick={save}>{t('Save')}</Button>
        {saved && <span role="status" className="text-sm text-muted-foreground">{t('Saved')}</span>}
      </div>
    </li>
  );
};

/** One row per organiser of the event, with the details that are not tied to a committee. */
const OrganiserPeople = ({ eventId, organisers, committees, localised, onSaved }) => {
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
            committeeNames={(organiser.committee_ids || [])
              .map((id) => committees.find((c) => c.id === id))
              .filter(Boolean)
              .map((c) => localised(c.name))}
            onSaved={onSaved}
          />
        ))}
      </ul>
    </>
  );
};

export default OrganiserPeople;
