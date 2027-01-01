import React, { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { connectionService } from '../../services/eventApp/connection.service';
import { discussionService } from '../../services/eventApp/discussion.service';
import { formatInEventTz } from '../../utils/datetime';
import Avatar from '../../components/Avatar';
import Loading from '../../components/Loading';
import { Button } from '../../components/ui/button';

const ABOUT_EXCERPT_LENGTH = 300;

const KINDS = { MESSAGE: 'message', PERSON: 'person' };

const excerpt = (text) => {
  if (!text) return '';
  return text.length > ABOUT_EXCERPT_LENGTH ? text.slice(0, ABOUT_EXCERPT_LENGTH) + '…' : text;
};

const fullName = (person) => (person ? `${person.firstname} ${person.lastname}` : '');

const ReportCard = ({ report, label, timezone, actions, children }) => {
  const { t } = useTranslation();
  return (
    <li className="bg-white rounded-2xl border border-border shadow-sm p-4 space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 space-y-1">
          <span className="inline-block px-2 py-0.5 rounded-full text-xs font-medium bg-primary/10 text-primary">{label}</span>
          <p className="text-xs text-muted-foreground">
            {t('Reported by')} {fullName(report.reporter)} ·{' '}
            {formatInEventTz(report.created_at, timezone, { hour: '2-digit', minute: '2-digit', day: 'numeric', month: 'short' })}
          </p>
          {report.reason && <p className="text-sm text-foreground">{t('Reason')}: {report.reason}</p>}
        </div>
        <div className="flex gap-2 shrink-0">{actions}</div>
      </div>
      <div className="p-3 bg-muted/30 rounded-lg border border-border">{children}</div>
    </li>
  );
};

const PersonSummary = ({ report, eventKey, canViewProfiles }) => {
  const { t } = useTranslation();
  const { reported } = report;
  return (
    <div className="flex items-start gap-4">
      <Avatar
        photoUrl={report.reported_photo_url}
        firstname={reported.firstname}
        lastname={reported.lastname}
        size="lg"
        alt={t('Profile photo of {{name}}', { name: fullName(reported) })}
      />
      {report.photo_changed && reported.photo_url && (
        <div className="flex flex-col items-center gap-1">
          <Avatar
            photoUrl={reported.photo_url}
            firstname={reported.firstname}
            lastname={reported.lastname}
            size="lg"
            alt={t('Current photo')}
          />
          <span className="text-xs text-muted-foreground">{t('Current photo')}</span>
        </div>
      )}
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-foreground">{fullName(reported)}</p>
        {reported.headline && <p className="text-sm text-foreground/80">{reported.headline}</p>}
        {reported.about && (
          <p className="text-sm text-foreground/70 mt-1 whitespace-pre-line">{excerpt(reported.about)}</p>
        )}
        {canViewProfiles && (
          <Link
            to={`/${eventKey}/app/profile/${reported.user_id}`}
            className="inline-block mt-2 text-xs text-primary hover:underline"
          >
            {t('View profile')}
          </Link>
        )}
      </div>
    </div>
  );
};

/** Open reports about messages and people, newest first. Attendee profiles are only open to confirmed guests. */
const CommunityReports = ({ event, canViewProfiles }) => {
  const { t } = useTranslation();
  const [reports, setReports] = useState(null);
  const [errors, setErrors] = useState([]);
  const [actionError, setActionError] = useState(null);
  const [busy, setBusy] = useState(false);
  const eventId = event.id;
  const timezone = event.timezone || 'UTC';

  const load = useCallback(() => Promise.all([
    discussionService.listReports(eventId),
    connectionService.listReports(eventId),
  ]).then(([messages, people]) => {
    setErrors([...new Set([messages.error, people.error].filter(Boolean))]);
    setReports([
      ...(messages.data || []).map((r) => ({ ...r, kind: KINDS.MESSAGE })),
      ...(people.data || []).map((r) => ({ ...r, kind: KINDS.PERSON })),
    ].sort((a, b) => b.created_at.localeCompare(a.created_at)));
  }), [eventId]);

  useEffect(() => { load(); }, [load]);

  // Runs requests in order, stopping at the first that fails, then reloads the list.
  const act = async (...requests) => {
    setBusy(true);
    setActionError(null);
    for (const request of requests) {
      const result = await request();
      if (result.error) {
        setActionError(result.error);
        break;
      }
    }
    await load();
    setBusy(false);
  };

  const deleteMessage = (report) => {
    if (!window.confirm(t('Delete this message?'))) return;
    act(
      () => discussionService.deleteMessage(eventId, report.message_id),
      () => discussionService.dismissReport(eventId, report.report_id),
    );
  };

  const removePhoto = (report) => {
    if (!window.confirm(t('Remove this photo?'))) return;
    act(() => connectionService.removePhoto(eventId, report.report_id));
  };

  const dismiss = (report) => {
    const service = report.kind === KINDS.MESSAGE ? discussionService : connectionService;
    act(() => service.dismissReport(eventId, report.report_id));
  };

  const labelFor = (report) => {
    if (report.kind === KINDS.MESSAGE) return t('Message');
    if (report.category === 'photo') return t('Photo');
    if (report.category === 'profile') return t('Profile content');
    return t('Person');
  };

  if (!reports) return <Loading />;

  return (
    <div className="w-full max-w-5xl mx-auto pt-6 space-y-4 text-left">
      <h1 className="font-heading text-2xl font-bold text-foreground">{t('Reports')}</h1>

      {[...errors, ...(actionError ? [actionError] : [])].map((message) => (
        <p key={message} role="alert" className="text-sm text-destructive">{message}</p>
      ))}

      {reports.length === 0 && errors.length === 0 && (
        <p className="text-sm text-muted-foreground py-8 text-center">{t('No reported messages or people.')}</p>
      )}

      <ul className="space-y-3">
        {reports.map((report) => (
          <ReportCard
            key={`${report.kind}-${report.report_id}`}
            report={report}
            label={labelFor(report)}
            timezone={timezone}
            actions={(
              <>
                {report.kind === KINDS.MESSAGE && !report.message_is_deleted && (
                  <Button variant="destructive" size="sm" disabled={busy} onClick={() => deleteMessage(report)}>
                    {t('Delete message')}
                  </Button>
                )}
                {report.kind === KINDS.PERSON && report.reported.photo_url && (
                  <Button variant="destructive" size="sm" disabled={busy} onClick={() => removePhoto(report)}>
                    {t('Remove photo')}
                  </Button>
                )}
                <Button variant="outline" size="sm" disabled={busy} onClick={() => dismiss(report)}>
                  {t('Dismiss')}
                </Button>
              </>
            )}
          >
            {report.kind === KINDS.MESSAGE ? (
              <>
                <p className="text-xs text-muted-foreground mb-1">{fullName(report.message_author)}</p>
                <p className="text-sm text-foreground/80">
                  {report.message_is_deleted ? t('Message deleted by author') : report.message_excerpt}
                </p>
              </>
            ) : (
              <PersonSummary report={report} eventKey={event.key} canViewProfiles={canViewProfiles} />
            )}
          </ReportCard>
        ))}
      </ul>
    </div>
  );
};

export default CommunityReports;
