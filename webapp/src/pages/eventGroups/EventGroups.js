import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { eventGroupService, groupDisplayName } from '../../services/eventGroups';
import { organisationService } from '../../services/organisation/organisation.service';
import { Button, buttonVariants } from '../../components/ui/button';
import { canCreateEvents, creatableGroupIds, isEventAdmin } from '../../utils/user';
import { Badge } from '../../components/ui/badge';
import { Card } from '../../components/ui/card';
import Loading from '../../components/Loading';
import FormTextBox from '../../components/form/FormTextBox';
import FormSelect from '../../components/form/FormSelect';

const readUser = () => {
  try {
    return JSON.parse(localStorage.getItem('user'));
  } catch (e) {
    return null;
  }
};

const formatDate = (value) => (value ? String(value).substring(0, 10) : '');

const ErrorBox = ({ children }) => (
  <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
    {children}
  </div>
);

/** Inline name inputs, one per organisation language, for a new or existing group. */
const GroupNameForm = ({ idPrefix, languages, initial, onSave, onCancel, saving, error }) => {
  const { t } = useTranslation();
  const [name, setName] = useState(() => {
    const values = {};
    languages.forEach((l) => { values[l.code] = (initial && initial[l.code]) || ''; });
    return values;
  });
  const [showRequired, setShowRequired] = useState(false);
  const primary = languages[0] && languages[0].code;

  const submit = (e) => {
    e.preventDefault();
    if (primary && !name[primary].trim()) {
      setShowRequired(true);
      return;
    }
    const payload = {};
    languages.forEach((l) => {
      const value = name[l.code].trim();
      if (value) payload[l.code] = value;
    });
    onSave(payload);
  };

  return (
    <form onSubmit={submit} className="space-y-3">
      {languages.map((l, index) => (
        <FormTextBox
          key={l.code}
          id={`${idPrefix}-${l.code}`}
          name={`${idPrefix}-${l.code}`}
          label={`${t('Group name')} (${t(l.description)})${index === 0 ? ' *' : ''}`}
          value={name[l.code]}
          required={index === 0}
          showError={showRequired && index === 0 && !name[l.code].trim()}
          errorText={index === 0 && !name[l.code].trim() ? t('This field is required.') : ''}
          onChange={(e) => setName({ ...name, [l.code]: e.target.value })}
        />
      ))}
      {error && <ErrorBox>{error}</ErrorBox>}
      <div className="flex gap-2">
        <Button type="submit" disabled={saving}>{t('Save')}</Button>
        <Button type="button" variant="outline" onClick={onCancel}>{t('Cancel')}</Button>
      </div>
    </form>
  );
};

/** Event creators of one group: list with remove buttons and an add-by-email form. */
const CreatorsPanel = ({ group, panelId, creators, onLoaded }) => {
  const { t } = useTranslation();
  const [email, setEmail] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const groupId = group.id;
  const loaded = creators !== undefined;

  useEffect(() => {
    if (loaded) return;
    eventGroupService.getCreators(groupId).then((result) => {
      if (result.error) {
        setError(result.error);
        return;
      }
      onLoaded(groupId, result.data);
    });
  }, [loaded, groupId, onLoaded]);

  const creatorName = (c) => `${c.firstname || ''} ${c.lastname || ''}`.trim() || c.email;

  const add = (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    eventGroupService.addCreator(groupId, email.trim()).then((result) => {
      setBusy(false);
      if (result.error) {
        setError(result.error);
        return;
      }
      setEmail('');
      onLoaded(groupId, result.data);
    });
  };

  const remove = (creator) => {
    setError(null);
    eventGroupService.removeCreator(groupId, creator.user_id).then((result) => {
      if (result.error) {
        setError(result.error);
        return;
      }
      onLoaded(groupId, result.data);
    });
  };

  return (
    <div id={panelId} className="mt-3 space-y-3 border-t border-border pt-3">
      <p className="text-sm text-muted-foreground">
        {t('Event creators can create events in this group and become admins of the events they create.')}
      </p>
      {loaded && creators.length === 0 && (
        <p className="text-sm text-muted-foreground">
          {t('No event creators. Only organisation admins can create events in this group.')}
        </p>
      )}
      {loaded && creators.length > 0 && (
        <ul className="space-y-2">
          {creators.map((c) => (
            <li key={c.user_id} className="flex items-center gap-2 flex-wrap">
              <span className="font-semibold text-foreground">{creatorName(c)}</span>
              <span className="text-sm text-muted-foreground flex-1">{c.email}</span>
              <Button
                variant="outline"
                size="sm"
                aria-label={t('Remove {{name}}', { name: creatorName(c) })}
                onClick={() => remove(c)}
              >
                <i className="fas fa-trash" aria-hidden="true" />
              </Button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={add} className="space-y-2">
        <FormTextBox
          id={`creator-email-${groupId}`}
          name={`creator-email-${groupId}`}
          type="email"
          label={t('Email of the user to add')}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        {error && <ErrorBox>{error}</ErrorBox>}
        <Button type="submit" disabled={busy || !email.trim()}>
          <i className="fas fa-plus" aria-hidden="true" />
          {t('Add')}
        </Button>
      </form>
    </div>
  );
};

/**
 * The organisation's events, by group. Organisation admins can also edit the groups and
 * move events between them; event creators see the groups they create events in.
 */
const EventGroups = () => {
  const { t, i18n } = useTranslation();
  const user = readUser();
  const isAdmin = !!(user && user.is_admin);
  const canOpen = canCreateEvents(user);
  const language = i18n.language;

  const [groups, setGroups] = useState(null);
  const [events, setEvents] = useState([]);
  const [languages, setLanguages] = useState([]);
  const [loadError, setLoadError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [adding, setAdding] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState(null);
  const [showPast, setShowPast] = useState(false);
  const [editingGroups, setEditingGroups] = useState(false);
  const [rowStatus, setRowStatus] = useState({});
  const [creatorsByGroup, setCreatorsByGroup] = useState({});
  const [openCreators, setOpenCreators] = useState({});

  const setCreators = useCallback((groupId, list) => {
    setCreatorsByGroup((m) => ({ ...m, [groupId]: list }));
  }, []);

  const loadGroups = useCallback(() => eventGroupService.getGroups().then((result) => {
    if (result.error) {
      setLoadError(result.error);
      return null;
    }
    setGroups(result.data);
    return result.data;
  }), []);

  const loadEvents = useCallback(() => eventGroupService.getOrganisationEvents(language).then((result) => {
    if (result.error) {
      setLoadError(result.error);
      return;
    }
    setEvents(result.data);
  }), [language]);

  useEffect(() => {
    if (!canOpen) return;
    organisationService.getOrganisation().then((result) => {
      if (result.error) {
        setLoadError(result.error);
        return;
      }
      setLanguages(result.organisation.languages || []);
    });
    loadGroups();
  }, [canOpen, loadGroups]);

  useEffect(() => {
    if (canOpen) loadEvents();
  }, [canOpen, loadEvents]);

  if (!canOpen) {
    return (
      <div className="max-w-3xl mx-auto py-8 px-4">
        <ErrorBox>{t("You don't have permission to view this page.")}</ErrorBox>
      </div>
    );
  }

  if (!groups) {
    return loadError ? (
      <div className="max-w-3xl mx-auto py-8 px-4"><ErrorBox>{loadError}</ErrorBox></div>
    ) : <Loading />;
  }

  const countFor = (groupId) => events.filter((e) => e.event_group_id === groupId).length;

  const closeForms = () => {
    setEditingId(null);
    setAdding(false);
    setFormError(null);
  };

  const saveGroup = (id, name) => {
    setSaving(true);
    setFormError(null);
    const request = id === null
      ? eventGroupService.createGroup(name)
      : eventGroupService.updateGroup(id, name);
    request.then((result) => {
      setSaving(false);
      if (result.error) {
        setFormError(result.error);
        return;
      }
      closeForms();
      loadGroups();
    });
  };

  const removeGroup = (group) => {
    if (!window.confirm(t('Delete this group? Its events will not be deleted; they will become ungrouped.'))) return;
    setActionError(null);
    eventGroupService.deleteGroup(group.id).then((result) => {
      if (result.error) {
        setActionError(result.error);
        return;
      }
      loadGroups();
      loadEvents();
    });
  };

  const move = (index, offset) => {
    const ids = groups.map((g) => g.id);
    const [moved] = ids.splice(index, 1);
    ids.splice(index + offset, 0, moved);
    setActionError(null);
    eventGroupService.reorderGroups(ids).then((result) => {
      if (result.statusCode === 400) {
        loadGroups();
        setActionError(t('The groups changed; please try again.'));
        return;
      }
      if (result.error) {
        setActionError(result.error);
        return;
      }
      setGroups(result.data);
    });
  };

  const assign = (event, groupId) => {
    if ((event.event_group_id ?? null) === groupId) return;
    setRowStatus({});
    eventGroupService.assignEvent(event.id, groupId).then((result) => {
      if (result.error) {
        setRowStatus((s) => ({ ...s, [event.id]: { error: result.error } }));
        return;
      }
      setEvents((list) => list.map((e) => (e.id === event.id ? { ...e, event_group_id: groupId } : e)));
      setRowStatus((s) => ({ ...s, [event.id]: { saved: true } }));
      setTimeout(() => setRowStatus((s) => (s[event.id] && s[event.id].saved ? { ...s, [event.id]: null } : s)), 2500);
    });
  };

  const typeLabel = (type) => {
    const labels = {
      EVENT: t('Event'), AWARD: t('Award'), CALL: t('Call'), PROGRAMME: t('Programme'), JOURNAL: t('Journal'),
    };
    return labels[type] || type;
  };

  const today = new Date().toISOString().substring(0, 10);
  const visibleEvents = events.filter((e) => showPast || !e.end_date || formatDate(e.end_date) >= today);
  const groupOptions = [
    { value: null, label: t('No group') },
    ...groups.map((g) => ({ value: g.id, label: groupDisplayName(g, language) })),
  ];

  const creatableGroups = isAdmin ? [] : creatableGroupIds(user);
  const sections = [
    ...groups
      .filter((g) => isAdmin || creatableGroups.includes(g.id))
      .map((g) => ({ id: g.id, name: groupDisplayName(g, language) })),
    { id: null, name: groups.length > 0 ? t('No group') : null },
  ].map((section) => ({
    ...section,
    events: visibleEvents.filter((e) => (e.event_group_id ?? null) === section.id),
  })).filter((section) => section.events.length > 0);

  return (
    <div className="max-w-5xl mx-auto py-8 px-4 space-y-6 text-left">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-heading text-2xl font-semibold text-foreground">{t('Events')}</h1>
        <div className="flex flex-wrap gap-2">
          {isAdmin && (
            <Button variant="secondary" aria-expanded={editingGroups} onClick={() => setEditingGroups(!editingGroups)}>
              {editingGroups ? t('Done editing groups') : t('Edit groups')}
            </Button>
          )}
          <Link to="/eventConfig" className={`${buttonVariants()} !text-primary-foreground`}>
            <i className="fas fa-plus" aria-hidden="true" />
            {t('New event')}
          </Link>
        </div>
      </div>

      {loadError && <ErrorBox>{loadError}</ErrorBox>}

      {editingGroups && (
      <Card className="p-5 space-y-4">
        <div className="space-y-1">
          <h2 className="font-heading text-lg font-semibold text-foreground">{t('Event groups')}</h2>
          <p className="text-sm text-muted-foreground">
            {t('Groups are the headings that events are listed under. Choose the group of each event in the list below.')}
          </p>
        </div>
        {actionError && <ErrorBox>{actionError}</ErrorBox>}
        {groups.length === 0 && !adding && (
          <p className="text-sm text-muted-foreground">
            {t('No event groups yet. Events are listed without headings until you add one.')}
          </p>
        )}
        <ul className="space-y-3">
          {groups.map((group, index) => {
            const name = groupDisplayName(group, language);
            return (
              <li key={group.id} className="rounded-lg border border-border p-3">
                {editingId === group.id ? (
                  <GroupNameForm
                    idPrefix={`group-${group.id}`}
                    languages={languages}
                    initial={group.name}
                    saving={saving}
                    error={formError}
                    onSave={(payload) => saveGroup(group.id, payload)}
                    onCancel={closeForms}
                  />
                ) : (
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-foreground flex-1">{name}</span>
                    <span className="text-sm text-muted-foreground">{t('{{count}} event', { count: countFor(group.id) })}</span>
                    <Button
                      variant="outline"
                      size="sm"
                      aria-expanded={!!openCreators[group.id]}
                      aria-controls={`creators-panel-${group.id}`}
                      onClick={() => setOpenCreators((o) => ({ ...o, [group.id]: !o[group.id] }))}
                    >
                      <i className="fas fa-user-plus" aria-hidden="true" />
                      {creatorsByGroup[group.id]
                        ? t('Event creators ({{count}})', { count: creatorsByGroup[group.id].length })
                        : t('Event creators')}
                    </Button>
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
                      disabled={index === groups.length - 1}
                      aria-label={t('Move {{name}} down', { name })}
                      onClick={() => move(index, 1)}
                    >
                      <i className="fas fa-arrow-down" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={t('Edit {{name}}', { name })}
                      onClick={() => { closeForms(); setEditingId(group.id); }}
                    >
                      <i className="fas fa-pen" aria-hidden="true" />
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      aria-label={t('Delete {{name}}', { name })}
                      onClick={() => removeGroup(group)}
                    >
                      <i className="fas fa-trash" aria-hidden="true" />
                    </Button>
                  </div>
                )}
                {editingId !== group.id && openCreators[group.id] && (
                  <CreatorsPanel
                    group={group}
                    panelId={`creators-panel-${group.id}`}
                    creators={creatorsByGroup[group.id]}
                    onLoaded={setCreators}
                  />
                )}
              </li>
            );
          })}
        </ul>
        {adding ? (
          <GroupNameForm
            idPrefix="new-group"
            languages={languages}
            saving={saving}
            error={formError}
            onSave={(payload) => saveGroup(null, payload)}
            onCancel={closeForms}
          />
        ) : (
          <Button onClick={() => { closeForms(); setAdding(true); }}>
            <i className="fas fa-plus" aria-hidden="true" />
            {t('Add group')}
          </Button>
        )}
      </Card>
      )}

      <label className="flex items-center gap-2 !mb-4 text-sm text-foreground">
        <input
          type="checkbox"
          checked={showPast}
          onChange={(e) => setShowPast(e.target.checked)}
        />
        {t('Show past events')}
      </label>

      {sections.length === 0 && (
        <p className="text-sm text-muted-foreground py-8 text-center">{t('No events to show.')}</p>
      )}

      {sections.map((section) => (
        <section key={section.id === null ? 'none' : section.id} className="space-y-3">
          {section.name && <h2 className="font-heading text-lg font-semibold text-foreground">{section.name}</h2>}
          <Card className="p-0">
            <ul className="divide-y divide-border">
              {section.events.map((event) => {
                const status = rowStatus[event.id];
                const selected = groupOptions.find((o) => o.value === (event.event_group_id ?? null)) || groupOptions[0];
                return (
                  <li key={event.id} className="px-5 py-4 space-y-2">
                    <div className="flex items-center gap-x-3 gap-y-1 flex-wrap">
                      <Link to={`/${event.key}`} className="font-semibold !text-foreground hover:!text-primary">{event.name}</Link>
                      <Badge variant="secondary">{typeLabel(event.event_type)}</Badge>
                      <span className="text-sm text-muted-foreground">
                        {[event.start_date, event.end_date].filter(Boolean).map(formatDate).join(' – ')}
                      </span>
                      {isEventAdmin(user, event) && (
                        <Link
                          to={`/${event.key}/dashboard`}
                          aria-label={t('Manage {{name}}', { name: event.name })}
                          className={`${buttonVariants({ variant: 'outline', size: 'sm' })} ml-auto`}
                        >
                          {t('Manage')}
                        </Link>
                      )}
                    </div>
                    {editingGroups && (
                      <FormSelect
                        id={`event-group-${event.id}`}
                        value={selected}
                        options={groupOptions}
                        onChange={(id, option) => assign(event, option.value)}
                      />
                    )}
                    {status && status.saved && (
                      <p role="status" className="text-sm text-muted-foreground">{t('Saved')}</p>
                    )}
                    {status && status.error && <ErrorBox>{status.error}</ErrorBox>}
                  </li>
                );
              })}
            </ul>
          </Card>
        </section>
      ))}
    </div>
  );
};

export default EventGroups;
