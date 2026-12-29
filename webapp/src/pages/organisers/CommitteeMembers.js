import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import CreatableSelect from 'react-select/lib/Creatable';
import { organisersService } from '../../services/organisers';
import { Button } from '../../components/ui/button';
import { ConfirmModal } from '../../components/Modal';
import FormTextBox from '../../components/form/FormTextBox';
import CommitteeCsvImport from './CommitteeCsvImport';
import { isValidEmail, organiserError } from './organiserErrors';

const ErrorBox = ({ children }) => (
  <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
    {children}
  </div>
);

const normalise = (text) => (text || '').trim().replace(/\s+/g, ' ').toLowerCase();
const sameText = (a, b) => normalise(a) === normalise(b);

// Keeps a long placeholder on one line, as react-select already does for the selected value.
export const oneLinePlaceholder = {
  placeholder: (base) => ({
    ...base, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 'calc(100% - 8px)',
  }),
};

/** Select over the event's roles that can also create a role from typed text. */
export const RolePicker = ({ id, label, roles, value, localised, onChange, onCreate, disabled }) => {
  const { t } = useTranslation();
  const options = roles.map((r) => ({ value: r.id, label: localised(r.name) }));
  const selected = options.find((o) => o.value === value) || null;

  // A name that matches an existing role in any language isn't offered as new, so
  // typing "advisor" finds "Advisor" instead of creating a duplicate.
  const isValidNewOption = (input) => {
    if (!input || !input.trim()) return false;
    return !roles.some((r) => Object.values(r.name || {}).some((n) => sameText(n, input)));
  };

  return (
    <CreatableSelect
      inputId={id}
      aria-label={label}
      classNamePrefix="react-select"
      isDisabled={disabled}
      options={options}
      value={selected}
      placeholder={t('Choose or type a role')}
      styles={oneLinePlaceholder}
      onChange={(option) => option && onChange(option.value)}
      onCreateOption={(text) => onCreate(text.trim())}
      isValidNewOption={isValidNewOption}
      formatCreateLabel={(text) => t('Create "{{name}}"', { name: text })}
      noOptionsMessage={() => t('Type a role name to create it.')}
    />
  );
};

/** A committee's member list, with role pickers, ordering, removal and an "Add person" form. */
const CommitteeMembers = ({
  eventId, committee, committeeName, committees, organisers, roles, localised, primary, onReload, onRoleCreated,
}) => {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  const [error, setError] = useState(null);
  // {message, field} from the last "Add person".
  const [addError, setAddError] = useState(null);
  const [emailInvalid, setEmailInvalid] = useState(false);
  const [importing, setImporting] = useState(false);
  const [toRemove, setToRemove] = useState(null);
  const [email, setEmail] = useState('');
  // The Name picker's choice: {existingId} for a listed person, {newName} for a new one.
  const [choice, setChoice] = useState(null);
  const [roleId, setRoleId] = useState(null);
  const [adding, setAdding] = useState(false);

  const onCommittee = new Set((committee.members || []).map((m) => m.organiser_id));
  const personOptions = organisers
    .filter((o) => !onCommittee.has(o.id))
    .map((o) => ({
      value: o.id,
      label: o.name,
      hint: (o.committee_ids || [])
        .map((id) => committees.find((c) => c.id === id))
        .filter(Boolean)
        .map((c) => localised(c.name))
        .join(', '),
    }));
  // A pick of someone who has since left the event, or joined this committee, no longer counts.
  const currentChoice = choice && (choice.existingId === undefined
    || personOptions.some((o) => o.value === choice.existingId)) ? choice : null;
  const nameTaken = (text) => organisers.some((o) => sameText(o.name, text) || sameText(o.entered_name, text));
  const selectedName = !currentChoice ? null
    : currentChoice.existingId !== undefined
      ? personOptions.find((o) => o.value === currentChoice.existingId)
      : { value: `new:${currentChoice.newName}`, label: currentChoice.newName };

  const members = (committee.members || []).slice().sort((a, b) => a.sort_order - b.sort_order || a.id - b.id);
  const organiserOf = (m) => organisers.find((o) => o.id === m.organiser_id) || {};
  const listId = `committee-${committee.id}-members`;

  // Creates the role (or gets the existing one when its name matches) and hands back its id, or
  // null after passing the error's message to `report`.
  const createRole = (text, report) => organisersService.createRole(eventId, { [primary]: text }).then((result) => {
    if (result.error) {
      report(organiserError(t, result).message);
      return null;
    }
    onRoleCreated({ in_use: false, ...result.data });
    return result.data.id;
  });

  const changeRole = (member, newRoleId) => {
    setError(null);
    organisersService.updateMember(eventId, member.id, newRoleId).then((result) => {
      if (result.error) {
        setError(organiserError(t, result).message);
        return;
      }
      onReload();
    });
  };

  const move = (index, offset) => {
    const ids = members.map((m) => m.id);
    const [moved] = ids.splice(index, 1);
    ids.splice(index + offset, 0, moved);
    setError(null);
    organisersService.reorderMembers(eventId, committee.id, ids).then((result) => {
      if (result.error) {
        setError(organiserError(t, result).message);
        if (!result.body || result.body.code !== 'list_changed') return;
      }
      onReload();
    });
  };

  const confirmRemove = () => {
    const member = toRemove;
    setToRemove(null);
    setError(null);
    organisersService.removeMember(eventId, member.id).then((result) => {
      if (result.error) {
        setError(organiserError(t, result).message);
        return;
      }
      onReload();
    });
  };

  const addPerson = (e) => {
    e.preventDefault();
    if (!currentChoice || roleId === null) {
      setAddError({ message: t('Choose a person and a role.'), field: null });
      return;
    }
    let body;
    if (currentChoice.existingId !== undefined) {
      body = { organiser_id: currentChoice.existingId, role_id: roleId };
    } else {
      if (email.trim() && !isValidEmail(email.trim())) {
        setAddError(null);
        setEmailInvalid(true);
        return;
      }
      body = { name: currentChoice.newName, role_id: roleId };
      if (email.trim()) body.email = email.trim();
    }
    setAdding(true);
    setAddError(null);
    organisersService.addMember(eventId, committee.id, body).then((result) => {
      setAdding(false);
      const code = result.body && result.body.code;
      if (code === 'account_already_linked' && onCommittee.has(result.body.organiser_id)) {
        setAddError({
          message: t('That email belongs to {{name}}, who is already on this committee.', { name: result.body.name }),
          field: 'email',
        });
        return;
      }
      if (code === 'account_already_linked') {
        setAddError({
          message: t('That email belongs to {{name}}, who is already an organiser. Pick them from the list.', {
            name: result.body.name,
          }),
          field: 'email',
        });
        return;
      }
      if (result.error) {
        setAddError(organiserError(t, result));
        return;
      }
      setEmail('');
      setChoice(null);
      onReload();
    });
  };

  const emailError = emailInvalid
    ? t('Enter a valid email address, like name@example.org.')
    : (addError && addError.field === 'email' ? addError.message : '');
  const otherAddError = addError && addError.field !== 'email' ? addError.message : null;

  const removing = toRemove ? organiserOf(toRemove) : {};
  const lastSeat = !!toRemove && (removing.committee_ids || []).length <= 1;

  return (
    <div className="mt-3">
      <button
        type="button"
        className="text-sm font-semibold text-action cursor-pointer"
        aria-expanded={expanded}
        aria-controls={listId}
        aria-label={t('Members of {{name}}', { name: committeeName })}
        onClick={() => setExpanded(!expanded)}
      >
        <i className={`fas fa-chevron-${expanded ? 'down' : 'right'} mr-2`} aria-hidden="true" />
        {t('Members')}
      </button>
      {expanded && (
        <div id={listId} className="mt-3 space-y-3">
          {error && <ErrorBox>{error}</ErrorBox>}
          {members.length === 0 && <p className="text-sm text-muted-foreground">{t('No members yet.')}</p>}
          <ul className="space-y-2">
            {members.map((member, index) => {
              const person = organiserOf(member);
              const name = person.name || '';
              return (
                <li key={member.id} className="flex items-center gap-2 flex-wrap rounded-lg bg-surface-low p-2">
                  <div className="min-w-0 flex-1 basis-40">
                    <div className="font-semibold text-foreground break-words">{name}</div>
                    <div className="text-sm text-muted-foreground break-all">
                      {person.account_email || t('Not linked')}
                    </div>
                  </div>
                  <div className="w-full sm:w-48">
                    <RolePicker
                      id={`member-${member.id}-role`}
                      label={t('Role of {{name}}', { name })}
                      roles={roles}
                      value={member.role_id}
                      localised={localised}
                      onChange={(id) => id !== member.role_id && changeRole(member, id)}
                      onCreate={(text) => createRole(text, setError).then((id) => id !== null && changeRole(member, id))}
                    />
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={index === 0}
                    aria-label={t('Move {{name}} up', { name })}
                    onClick={() => move(index, -1)}
                  >
                    <i className="fas fa-arrow-up" aria-hidden="true" />
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={index === members.length - 1}
                    aria-label={t('Move {{name}} down', { name })}
                    onClick={() => move(index, 1)}
                  >
                    <i className="fas fa-arrow-down" aria-hidden="true" />
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    aria-label={t('Remove {{name}}', { name })}
                    onClick={() => setToRemove(member)}
                  >
                    <i className="fas fa-times" aria-hidden="true" />
                  </Button>
                </li>
              );
            })}
          </ul>
          <form onSubmit={addPerson} className="space-y-2 rounded-lg border border-border p-3" noValidate>
            <h4 className="font-semibold text-foreground text-sm">{t('Add person')}</h4>
            <div>
              <label htmlFor={`committee-${committee.id}-add-name`} className="block text-foreground mb-1">
                {t('Name')}
              </label>
              <CreatableSelect
                inputId={`committee-${committee.id}-add-name`}
                classNamePrefix="react-select"
                options={personOptions}
                value={selectedName}
                placeholder={t('Choose or type a name')}
                styles={oneLinePlaceholder}
                onChange={(option) => option && setChoice({ existingId: option.value })}
                onCreateOption={(text) => setChoice({ newName: text.trim().replace(/\s+/g, ' ').slice(0, 200) })}
                isValidNewOption={(input) => !!input && !!input.trim()}
                formatCreateLabel={(text) => (nameTaken(text)
                  ? t('Add another person named "{{name}}"', { name: text })
                  : t('Add new person "{{name}}"', { name: text }))}
                formatOptionLabel={(option) => (
                  <div>
                    <div>{option.label}</div>
                    {option.hint && <div className="text-xs text-muted-foreground">{option.hint}</div>}
                  </div>
                )}
              />
            </div>
            {currentChoice && currentChoice.newName !== undefined && (
              <div>
                <FormTextBox
                  id={`committee-${committee.id}-add-email`}
                  name={`committee-${committee.id}-add-email`}
                  type="email"
                  label={t('Contact email')}
                  value={email}
                  showError={!!emailError}
                  errorText={emailError}
                  onChange={(e) => { setEmail(e.target.value); setEmailInvalid(false); }}
                />
                <p className="text-xs text-muted-foreground">
                  {t('Optional. If someone has an account with this email, it is linked.')}
                </p>
              </div>
            )}
            <div>
              <label htmlFor={`committee-${committee.id}-add-role`} className="block text-foreground mb-1">
                {t('Role')}
              </label>
              <RolePicker
                id={`committee-${committee.id}-add-role`}
                label={t('Role')}
                roles={roles}
                value={roleId}
                localised={localised}
                onChange={setRoleId}
                onCreate={(text) => createRole(text, (message) => setAddError({ message, field: null }))
                  .then((id) => id !== null && setRoleId(id))}
              />
            </div>
            {otherAddError && <ErrorBox>{otherAddError}</ErrorBox>}
            <Button type="submit" disabled={adding}>
              {t('Add')}
            </Button>
          </form>
          {importing ? (
            <CommitteeCsvImport
              eventId={eventId}
              committeeId={committee.id}
              onImported={onReload}
              onClose={() => setImporting(false)}
            />
          ) : (
            <Button variant="outline" size="sm" onClick={() => setImporting(true)}>
              <i className="fas fa-file-upload" aria-hidden="true" />
              {t('Add several people from a CSV file')}
            </Button>
          )}
        </div>
      )}
      <ConfirmModal
        visible={!!toRemove}
        okText={t('Remove')}
        cancelText={t('Cancel')}
        danger
        onOK={confirmRemove}
        onCancel={() => setToRemove(null)}
      >
        <p className="font-semibold text-foreground mb-1">
          {t('Remove {{name}} from {{committee}}?', { name: removing.name || '', committee: committeeName })}
        </p>
        {lastSeat && (
          <p>{t('This is their only committee, so their email, gender and account link will be removed too.')}</p>
        )}
      </ConfirmModal>
    </div>
  );
};

export default CommitteeMembers;
