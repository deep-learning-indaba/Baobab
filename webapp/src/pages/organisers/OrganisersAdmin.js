import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { organisersService } from '../../services/organisers';
import { getEventLanguages, pickTranslation } from '../../utils/eventLanguages';
import { Button } from '../../components/ui/button';
import { Badge } from '../../components/ui/badge';
import { Card } from '../../components/ui/card';
import { ConfirmModal } from '../../components/Modal';
import Loading from '../../components/Loading';
import FormTextBox from '../../components/form/FormTextBox';
import FormSelect from '../../components/form/FormSelect';
import CommitteeMembers from './CommitteeMembers';
import OrganiserPeople from './OrganiserPeople';
import { isValidEmail, organiserError } from './organiserErrors';

const ErrorBox = ({ children }) => (
  <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
    {children}
  </div>
);

// Committees parents first in sort_order, each followed by its children in sort_order.
const displayOrder = (committees) => {
  const bySort = (a, b) => a.sort_order - b.sort_order || a.id - b.id;
  const parents = committees.filter((c) => !c.parent_id).sort(bySort);
  const result = [];
  parents.forEach((parent) => {
    result.push(parent);
    committees.filter((c) => c.parent_id === parent.id).sort(bySort).forEach((child) => result.push(child));
  });
  return result;
};

const emptyTexts = (languages, initial) => {
  const values = {};
  languages.forEach((l) => { values[l.code] = (initial && initial[l.code]) || ''; });
  return values;
};

// Keeps non-blank values only.
const compactTexts = (languages, values) => {
  const result = {};
  languages.forEach((l) => {
    const value = (values[l.code] || '').trim();
    if (value) result[l.code] = value;
  });
  return result;
};

// The message of a {message, field} error when it is about `field`, else ''.
const messageFor = (error, field) => (error && error.field === field ? error.message : '');

// The error for one language's input of a field that has one input per language. An error that
// names no language is about the primary one.
const languageMessageFor = (error, field, language, primary) => (
  error && error.field === field && (error.language || primary) === language ? error.message : '');

// The message of a {message, field} error that is not about any of `fields`, else null.
const otherMessage = (error, fields) => (error && !fields.includes(error.field) ? error.message : null);

/** Inline form for a new or existing committee. `error` is {message, field} from the last save. */
const CommitteeForm = ({ idPrefix, languages, initial, parentOptions, canHaveParent, onSave, onCancel, saving, error }) => {
  const { t } = useTranslation();
  const primary = languages[0].code;
  const [name, setName] = useState(() => emptyTexts(languages, initial && initial.name));
  const [heading, setHeading] = useState(() => emptyTexts(languages, initial && initial.heading));
  const [parentId, setParentId] = useState((initial && initial.parent_id) || null);
  const [email, setEmail] = useState((initial && initial.email) || '');
  const [showEmail, setShowEmail] = useState(initial ? !!initial.show_email : true);
  const [showRequired, setShowRequired] = useState(false);
  const [emailInvalid, setEmailInvalid] = useState(false);

  const nameError = (code) => (code === primary && showRequired && !name[primary].trim()
    ? t('This field is required.') : languageMessageFor(error, 'name', code, primary));
  const headingError = (code) => languageMessageFor(error, 'heading', code, primary);
  const emailError = emailInvalid ? t('Enter a valid email address, like name@example.org.') : messageFor(error, 'email');

  const submit = (e) => {
    e.preventDefault();
    const badEmail = !!email.trim() && !isValidEmail(email.trim());
    setShowRequired(!name[primary].trim());
    setEmailInvalid(badEmail);
    if (!name[primary].trim() || badEmail) return;
    const headingTexts = compactTexts(languages, heading);
    const payload = {
      name: compactTexts(languages, name),
      parent_id: parentId,
      email: email.trim() || null,
      show_email: showEmail,
    };
    if (initial || Object.keys(headingTexts).length) {
      payload.heading = Object.keys(headingTexts).length ? headingTexts : null;
    }
    onSave(payload);
  };

  const selectedParent = parentOptions.find((o) => o.value === parentId) || parentOptions[0];

  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      {languages.map((l, index) => (
        <FormTextBox
          key={`name-${l.code}`}
          id={`${idPrefix}-name-${l.code}`}
          name={`${idPrefix}-name-${l.code}`}
          label={`${t('Committee name')} (${t(l.description)})${index === 0 ? ' *' : ''}`}
          value={name[l.code]}
          required={index === 0}
          showError={!!nameError(l.code)}
          errorText={nameError(l.code)}
          onChange={(e) => setName({ ...name, [l.code]: e.target.value })}
        />
      ))}
      {languages.map((l) => (
        <FormTextBox
          key={`heading-${l.code}`}
          id={`${idPrefix}-heading-${l.code}`}
          name={`${idPrefix}-heading-${l.code}`}
          label={`${t('Section heading (optional)')} (${t(l.description)})`}
          value={heading[l.code]}
          showError={!!headingError(l.code)}
          errorText={headingError(l.code)}
          onChange={(e) => setHeading({ ...heading, [l.code]: e.target.value })}
        />
      ))}
      {canHaveParent && (
        <FormSelect
          id={`${idPrefix}-parent`}
          label={t('Parent committee')}
          value={selectedParent}
          options={parentOptions}
          onChange={(id, option) => setParentId(option.value)}
        />
      )}
      <FormTextBox
        id={`${idPrefix}-email`}
        name={`${idPrefix}-email`}
        type="email"
        label={t('Committee email')}
        value={email}
        showError={!!emailError}
        errorText={emailError}
        onChange={(e) => { setEmail(e.target.value); setEmailInvalid(false); }}
      />
      <label className="flex items-center gap-2 text-sm text-foreground">
        <input type="checkbox" checked={showEmail} onChange={(e) => setShowEmail(e.target.checked)} />
        {t('Show publicly')}
      </label>
      {otherMessage(error, ['name', 'heading', 'email'])
        && <ErrorBox>{otherMessage(error, ['name', 'heading', 'email'])}</ErrorBox>}
      <div className="flex gap-2">
        <Button type="submit" disabled={saving}>{t('Save')}</Button>
        <Button type="button" variant="outline" onClick={onCancel}>{t('Cancel')}</Button>
      </div>
    </form>
  );
};

/** Inline rename form for a role: one input per event language. `error` is {message, field}. */
const RoleForm = ({ idPrefix, languages, initial, onSave, onCancel, saving, error }) => {
  const { t } = useTranslation();
  const primary = languages[0].code;
  const [name, setName] = useState(() => emptyTexts(languages, initial));
  const [showRequired, setShowRequired] = useState(false);
  const nameError = (code) => (code === primary && showRequired && !name[primary].trim()
    ? t('This field is required.') : languageMessageFor(error, 'name', code, primary));

  const submit = (e) => {
    e.preventDefault();
    if (!name[primary].trim()) {
      setShowRequired(true);
      return;
    }
    onSave(compactTexts(languages, name));
  };

  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      {languages.map((l, index) => (
        <FormTextBox
          key={l.code}
          id={`${idPrefix}-${l.code}`}
          name={`${idPrefix}-${l.code}`}
          label={`${t('Role name')} (${t(l.description)})${index === 0 ? ' *' : ''}`}
          value={name[l.code]}
          required={index === 0}
          showError={!!nameError(l.code)}
          errorText={nameError(l.code)}
          onChange={(e) => setName({ ...name, [l.code]: e.target.value })}
        />
      ))}
      {otherMessage(error, ['name']) && <ErrorBox>{otherMessage(error, ['name'])}</ErrorBox>}
      <div className="flex gap-2">
        <Button type="submit" disabled={saving}>{t('Save')}</Button>
        <Button type="button" variant="outline" onClick={onCancel}>{t('Cancel')}</Button>
      </div>
    </form>
  );
};

/** Admin page for an event's organiser committees and roles. */
const OrganisersAdmin = ({ event, organisation }) => {
  const { t, i18n } = useTranslation();
  const uiLanguage = (i18n.language || 'en').slice(0, 2);

  const [data, setData] = useState(null);
  const [loadStatus, setLoadStatus] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [editingCommitteeId, setEditingCommitteeId] = useState(null);
  const [addingCommittee, setAddingCommittee] = useState(false);
  const [editingRoleId, setEditingRoleId] = useState(null);
  const [addingRole, setAddingRole] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);
  const [committeeToDelete, setCommitteeToDelete] = useState(null);

  const eventId = event && event.id;
  const eventLanguages = getEventLanguages(event, organisation);
  const languages = eventLanguages.length ? eventLanguages : [{ code: 'en', description: 'English' }];
  const primary = languages[0].code;

  const localised = (texts) => pickTranslation(texts, uiLanguage, primary);

  const load = useCallback(() => {
    if (!eventId) return Promise.resolve();
    return organisersService.getOrganisers(eventId).then((result) => {
      if (result.error) {
        setLoadStatus(result.statusCode || 0);
        return;
      }
      setLoadStatus(null);
      setData({
        committees: displayOrder(result.data.committees || []),
        roles: result.data.roles || [],
        organisers: result.data.organisers || [],
      });
    });
  }, [eventId]);

  useEffect(() => { load(); }, [load]);

  if (!event) return <Loading />;

  if (!data) {
    if (loadStatus === null) return <Loading />;
    const forbidden = loadStatus === 401 || loadStatus === 403;
    return (
      <div className="max-w-3xl mx-auto py-8 px-4">
        <ErrorBox>
          {forbidden
            ? t("You don't have permission to view this page.")
            : t('Something went wrong. Please try again.')}
        </ErrorBox>
      </div>
    );
  }

  const committees = data.committees;
  const topLevel = committees.filter((c) => !c.parent_id);

  const closeForms = () => {
    setEditingCommitteeId(null);
    setAddingCommittee(false);
    setEditingRoleId(null);
    setAddingRole(false);
    setFormError(null);
  };

  const saveCommittee = (id, payload) => {
    setSaving(true);
    setFormError(null);
    const request = id === null
      ? organisersService.createCommittee(eventId, payload)
      : organisersService.updateCommittee(eventId, id, payload);
    request.then((result) => {
      if (result.error) {
        setSaving(false);
        setFormError(organiserError(t, result));
        return;
      }
      // A changed parent renumbers other committees too, so take the whole list from the server.
      load().then(() => {
        setSaving(false);
        closeForms();
      });
    });
  };

  const confirmDeleteCommittee = () => {
    const committee = committeeToDelete;
    setCommitteeToDelete(null);
    setActionError(null);
    organisersService.deleteCommittee(eventId, committee.id).then((result) => {
      if (result.error) {
        setActionError(organiserError(t, result).message);
        return;
      }
      load();
    });
  };

  // People who would be left with no committee if this one is deleted.
  const peopleOnlyIn = (committee) => {
    const elsewhere = new Set();
    committees.forEach((c) => {
      if (c.id !== committee.id) (c.members || []).forEach((m) => elsewhere.add(m.organiser_id));
    });
    return new Set((committee.members || []).map((m) => m.organiser_id).filter((id) => !elsewhere.has(id))).size;
  };

  const moveCommittee = (committee, offset) => {
    const siblings = committees.filter((c) => (c.parent_id || null) === (committee.parent_id || null))
      .sort((a, b) => a.sort_order - b.sort_order || a.id - b.id);
    const ids = siblings.map((c) => c.id);
    const index = ids.indexOf(committee.id);
    ids.splice(index, 1);
    ids.splice(index + offset, 0, committee.id);
    setActionError(null);
    organisersService.reorderCommittees(eventId, committee.parent_id || null, ids).then((result) => {
      if (result.error) {
        if (result.body && result.body.code === 'list_changed') load();
        setActionError(organiserError(t, result).message);
        return;
      }
      const position = {};
      (result.data || []).forEach((c, i) => { position[c.id] = i; });
      setData((d) => ({
        ...d,
        committees: displayOrder(d.committees.map((c) => (
          position[c.id] === undefined ? c : { ...c, sort_order: position[c.id] }
        ))),
      }));
    });
  };

  const saveRole = (role, name) => {
    setSaving(true);
    setFormError(null);
    organisersService.updateRole(eventId, role.id, name).then((result) => {
      setSaving(false);
      if (result.error) {
        setFormError(organiserError(t, result));
        return;
      }
      setData((d) => ({
        ...d,
        roles: d.roles.map((r) => (r.id === role.id ? { ...r, ...result.data, in_use: r.in_use } : r)),
      }));
      closeForms();
    });
  };

  const removeRole = (role) => {
    setActionError(null);
    organisersService.deleteRole(eventId, role.id).then((result) => {
      if (result.error) {
        setActionError(organiserError(t, result).message);
        return;
      }
      setData((d) => ({ ...d, roles: d.roles.filter((r) => r.id !== role.id) }));
    });
  };

  // An existing role comes back when the name matches, so don't add it twice.
  const addRole = (role) => setData((d) => ({
    ...d,
    roles: d.roles.some((r) => r.id === role.id) ? d.roles : [...d.roles, role],
  }));

  const createRole = (name) => {
    setSaving(true);
    setFormError(null);
    organisersService.createRole(eventId, name).then((result) => {
      setSaving(false);
      if (result.error) {
        setFormError(organiserError(t, result));
        return;
      }
      addRole({ in_use: false, ...result.data });
      closeForms();
    });
  };

  const savePerson = (organiser) => setData((d) => ({
    ...d,
    organisers: d.organisers.map((o) => (o.id === organiser.id ? organiser : o)),
  }));

  const parentOptionsFor = (committee) => [
    { value: null, label: t('None') },
    ...topLevel
      .filter((c) => !committee || c.id !== committee.id)
      .map((c) => ({ value: c.id, label: localised(c.name) })),
  ];

  const publicUrl = `${process.env.REACT_APP_API_URL}/api/v1/public/organisers/${event.key}`;
  const toDelete = committeeToDelete;
  const deleteName = toDelete ? localised(toDelete.name) : '';
  const deleteCount = toDelete ? peopleOnlyIn(toDelete) : 0;
  const roles = data.roles
    .slice()
    .sort((a, b) => localised(a.name).localeCompare(localised(b.name)));

  return (
    <div className="max-w-3xl mx-auto py-8 px-4 space-y-6">
      <div className="space-y-2">
        <h1 className="font-heading text-2xl font-semibold text-foreground">{t('Committees')}</h1>
        <p className="text-sm text-muted-foreground">
          {t('The public list of people who organise this event. Being on it gives no access to Baobab. It is published as JSON at the address below.')}
        </p>
        <p className="text-sm text-foreground">
          <span className="font-semibold">{t('Public data address')}: </span>
          <code className="break-all">{publicUrl}</code>
        </p>
      </div>

      {actionError && <ErrorBox>{actionError}</ErrorBox>}

      <Card className="p-5 space-y-4">
        <h2 className="font-heading text-lg font-semibold text-foreground">{t('Committees')}</h2>
        {committees.length === 0 && !addingCommittee && (
          <p className="text-sm text-muted-foreground">{t('No committees yet.')}</p>
        )}
        <ul className="space-y-3">
          {committees.map((committee) => {
            const name = localised(committee.name);
            const heading = localised(committee.heading);
            const siblings = committees.filter((c) => (c.parent_id || null) === (committee.parent_id || null))
              .sort((a, b) => a.sort_order - b.sort_order || a.id - b.id);
            const position = siblings.findIndex((c) => c.id === committee.id);
            const hasChildren = committees.some((c) => c.parent_id === committee.id);
            const memberCount = (committee.members || []).length;
            return (
              <li
                key={committee.id}
                className={`rounded-lg border border-border p-3 ${committee.parent_id ? 'ml-8' : ''}`}
              >
                {editingCommitteeId === committee.id ? (
                  <CommitteeForm
                    idPrefix={`committee-${committee.id}`}
                    languages={languages}
                    initial={committee}
                    parentOptions={parentOptionsFor(committee)}
                    canHaveParent={!hasChildren}
                    saving={saving}
                    error={formError}
                    onSave={(payload) => saveCommittee(committee.id, payload)}
                    onCancel={closeForms}
                  />
                ) : (
                  <>
                  <div className="flex items-center gap-2 flex-wrap">
                    <div className="flex-1 basis-64 min-w-0 space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-semibold text-foreground">{name}</span>
                        {heading && <Badge variant="secondary">{heading}</Badge>}
                      </div>
                      {committee.email && (
                        <div className="flex items-center gap-2 text-sm text-muted-foreground">
                          <span>{committee.email}</span>
                          <Badge variant={committee.show_email ? 'action' : 'outline'}>
                            {committee.show_email ? t('Public') : t('Private')}
                          </Badge>
                        </div>
                      )}
                    </div>
                    <span className="text-sm text-muted-foreground">
                      {t('{{count}} member(s)', { count: memberCount })}
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={position === 0}
                      aria-label={t('Move {{name}} up', { name })}
                      onClick={() => moveCommittee(committee, -1)}
                    >
                      <i className="fas fa-arrow-up" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={position === siblings.length - 1}
                      aria-label={t('Move {{name}} down', { name })}
                      onClick={() => moveCommittee(committee, 1)}
                    >
                      <i className="fas fa-arrow-down" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={t('Edit {{name}}', { name })}
                      onClick={() => { closeForms(); setEditingCommitteeId(committee.id); }}
                    >
                      <i className="fas fa-pen" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={t('Delete {{name}}', { name })}
                      onClick={() => setCommitteeToDelete(committee)}
                    >
                      <i className="fas fa-trash" aria-hidden="true" />
                    </Button>
                  </div>
                  <CommitteeMembers
                    eventId={eventId}
                    committee={committee}
                    committeeName={name}
                    committees={committees}
                    organisers={data.organisers}
                    roles={data.roles}
                    localised={localised}
                    primary={primary}
                    onReload={load}
                    onRoleCreated={addRole}
                  />
                  </>
                )}
              </li>
            );
          })}
        </ul>
        {addingCommittee ? (
          <div className="rounded-lg border border-border p-3 space-y-3">
            <h3 className="font-semibold text-foreground">{t('New committee')}</h3>
            <CommitteeForm
              idPrefix="new-committee"
              languages={languages}
              parentOptions={parentOptionsFor(null)}
              canHaveParent
              saving={saving}
              error={formError}
              onSave={(payload) => saveCommittee(null, payload)}
              onCancel={closeForms}
            />
          </div>
        ) : (
          <Button onClick={() => { closeForms(); setAddingCommittee(true); }}>
            <i className="fas fa-plus" aria-hidden="true" />
            {t('New committee')}
          </Button>
        )}
      </Card>

      <Card className="p-5 space-y-4">
        <OrganiserPeople
          eventId={eventId}
          organisers={data.organisers}
          committees={committees}
          localised={localised}
          onSaved={savePerson}
          onReload={load}
        />
      </Card>

      <Card className="p-5 space-y-4">
        <h2 className="font-heading text-lg font-semibold text-foreground">{t('Roles')}</h2>
        {roles.length === 0 && !addingRole && (
          <p className="text-sm text-muted-foreground">{t('No roles yet.')}</p>
        )}
        <ul className="space-y-3">
          {roles.map((role) => {
            const name = localised(role.name);
            return (
              <li key={role.id} className="rounded-lg border border-border p-3">
                {editingRoleId === role.id ? (
                  <RoleForm
                    idPrefix={`role-${role.id}`}
                    languages={languages}
                    initial={role.name}
                    saving={saving}
                    error={formError}
                    onSave={(payload) => saveRole(role, payload)}
                    onCancel={closeForms}
                  />
                ) : (
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-foreground flex-1">{name}</span>
                    {role.in_use && <span className="text-sm text-muted-foreground">{t('In use')}</span>}
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={t('Edit {{name}}', { name })}
                      onClick={() => { closeForms(); setEditingRoleId(role.id); }}
                    >
                      <i className="fas fa-pen" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={role.in_use}
                      aria-label={t('Delete {{name}}', { name })}
                      onClick={() => removeRole(role)}
                    >
                      <i className="fas fa-trash" aria-hidden="true" />
                    </Button>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
        {addingRole ? (
          <div className="rounded-lg border border-border p-3 space-y-3">
            <h3 className="font-semibold text-foreground">{t('New role')}</h3>
            <RoleForm
              idPrefix="new-role"
              languages={languages}
              saving={saving}
              error={formError}
              onSave={createRole}
              onCancel={closeForms}
            />
          </div>
        ) : (
          <Button onClick={() => { closeForms(); setAddingRole(true); }}>
            <i className="fas fa-plus" aria-hidden="true" />
            {t('New role')}
          </Button>
        )}
      </Card>

      <ConfirmModal
        visible={!!toDelete}
        okText={t('Delete')}
        cancelText={t('Cancel')}
        danger
        onOK={confirmDeleteCommittee}
        onCancel={() => setCommitteeToDelete(null)}
      >
        <p className="font-semibold text-foreground mb-1">{t('Delete {{name}}?', { name: deleteName })}</p>
        <p>
          {deleteCount > 0
            ? t('{{count}} person(s) who are only on this committee will also be removed from the organisers.', { count: deleteCount })
            : t('Nobody will be removed from the organisers.')}
        </p>
      </ConfirmModal>
    </div>
  );
};

export default OrganisersAdmin;
