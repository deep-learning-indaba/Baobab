import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { sponsorsService } from '../../services/sponsors';
import { isEventAdmin } from '../../utils/user';
import { Badge } from '../../components/ui/badge';
import { Card } from '../../components/ui/card';
import { ConfirmModal } from '../../components/Modal';
import Loading from '../../components/Loading';
import { tierLabel } from './sponsorConstants';

const ErrorBox = ({ children }) => (
  <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
    {children}
  </div>
);

const linkButtonClass = 'rounded-lg border border-border px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-surface-low';

/** Admin list of an event's sponsors, drafts included, with links to create, edit and delete. */
const SponsorsAdmin = ({ event, user }) => {
  const { t, i18n } = useTranslation();
  const uiLanguage = (i18n.language || 'en').slice(0, 2);
  const eventId = event && event.id;
  const eventKey = event && event.key;
  const allowed = isEventAdmin(user, event);

  const [sponsors, setSponsors] = useState(null);
  const [loadStatus, setLoadStatus] = useState(null);
  const [actionError, setActionError] = useState('');
  const [toDelete, setToDelete] = useState(null);

  const load = useCallback(() => {
    if (!eventId || !allowed) return;
    sponsorsService.list(eventId, { includeDrafts: true, language: uiLanguage }).then((result) => {
      if (result.error) {
        setLoadStatus(result.statusCode || 0);
        return;
      }
      setLoadStatus(null);
      setSponsors(result.data || []);
    });
  }, [eventId, allowed, uiLanguage]);

  useEffect(() => { load(); }, [load]);

  if (!event) return <Loading />;

  if (!allowed || loadStatus !== null) {
    const forbidden = !allowed || loadStatus === 401 || loadStatus === 403;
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

  if (!sponsors) return <Loading />;

  const confirmDelete = () => {
    const sponsor = toDelete;
    setToDelete(null);
    setActionError('');
    sponsorsService.remove(sponsor.id).then((result) => {
      if (result.error) {
        setActionError(result.error);
        return;
      }
      setSponsors((list) => list.filter((s) => s.id !== sponsor.id));
    });
  };

  return (
    <div className="max-w-4xl mx-auto py-8 px-4 space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-2">
          <h1 className="font-heading text-2xl font-semibold text-foreground">{t('Sponsors')}</h1>
          <p className="text-sm text-muted-foreground">
            <Link to={`/${eventKey}/eventRoleAdmin`} className="text-action hover:underline">
              {t('Link representatives on the Event Roles page.')}
            </Link>
          </p>
        </div>
        <Link to={`/${eventKey}/sponsorsAdmin/new`}
          className="inline-flex items-center justify-center px-4 py-2 rounded-lg text-sm font-semibold bg-primary text-primary-foreground hover:bg-primary/90">
          {t('New sponsor')}
        </Link>
      </div>

      {actionError && <ErrorBox>{actionError}</ErrorBox>}

      <Card className="p-5">
        {sponsors.length === 0 ? (
          <p className="text-sm text-muted-foreground">{t('No sponsors yet.')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="py-2 pr-3 font-semibold">{t('Name')}</th>
                  <th className="py-2 pr-3 font-semibold">{t('Tier')}</th>
                  <th className="py-2 pr-3 font-semibold">{t('Status')}</th>
                  <th className="py-2 pr-3 font-semibold">{t('Booth number')}</th>
                  <th className="py-2 pr-3 font-semibold">{t('Representatives')}</th>
                  <th className="py-2 font-semibold">{t('Actions')}</th>
                </tr>
              </thead>
              <tbody>
                {sponsors.map((sponsor) => (
                  <tr key={sponsor.id} className="border-b border-border/50 last:border-0">
                    <td className="py-2 pr-3 font-medium text-foreground">{sponsor.name}</td>
                    <td className="py-2 pr-3">{tierLabel(t, sponsor.tier)}</td>
                    <td className="py-2 pr-3">
                      <Badge variant={sponsor.status === 'published' ? 'success' : 'secondary'}>
                        {sponsor.status === 'published' ? t('Published') : t('Draft')}
                      </Badge>
                    </td>
                    <td className="py-2 pr-3">{sponsor.booth_number || ''}</td>
                    <td className="py-2 pr-3">{sponsor.representative_count || 0}</td>
                    <td className="py-2">
                      <div className="flex flex-wrap gap-2">
                        <Link to={`/${eventKey}/sponsors/${sponsor.id}`} className={linkButtonClass}>{t('View')}</Link>
                        <Link to={`/${eventKey}/sponsors/${sponsor.id}/edit`} className={linkButtonClass}>{t('Edit')}</Link>
                        <button type="button" onClick={() => setToDelete(sponsor)}
                          className="rounded-lg border border-error/40 px-3 py-1.5 text-xs font-semibold text-error hover:bg-error/5 cursor-pointer">
                          {t('Delete')}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <ConfirmModal
        visible={!!toDelete}
        danger
        okText={t('Delete')}
        cancelText={t('Cancel')}
        onOK={confirmDelete}
        onCancel={() => setToDelete(null)}
      >
        {toDelete && t('Delete {{name}}? Its representatives will lose the role. This cannot be undone.', { name: toDelete.name })}
      </ConfirmModal>
    </div>
  );
};

export default SponsorsAdmin;
