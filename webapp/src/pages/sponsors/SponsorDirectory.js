import React, { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { sponsorsService } from '../../services/sponsors';
import { isEventAdmin } from '../../utils/user';
import Loading from '../../components/Loading';
import SponsorCard from './components/SponsorCard';
import { SPONSOR_TIERS } from './sponsorConstants';

/** The sponsors of an event as cards grouped by tier, with search and tier and category filters. */
const SponsorDirectory = ({ event, user }) => {
  const { t, i18n } = useTranslation();
  const language = (i18n.language || 'en').slice(0, 2);
  const eventId = event && event.id;
  const eventKey = event && event.key;

  const [sponsors, setSponsors] = useState(null);
  const [categories, setCategories] = useState([]);
  const [loadStatus, setLoadStatus] = useState(null);
  const [search, setSearch] = useState('');
  const [tier, setTier] = useState('');
  const [categoryId, setCategoryId] = useState('');

  useEffect(() => {
    if (!eventId) return;
    let cancelled = false;
    sponsorsService.list(eventId, { language }).then((result) => {
      if (cancelled) return;
      if (result.error) {
        setLoadStatus(result.statusCode || 0);
        return;
      }
      setLoadStatus(null);
      setSponsors(result.data || []);
    });
    sponsorsService.listCategories(eventId, { language }).then((result) => {
      if (!cancelled && !result.error) setCategories(result.data || []);
    });
    return () => { cancelled = true; };
  }, [eventId, language]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return (sponsors || []).filter((s) => {
      if (tier && s.tier !== tier) return false;
      if (categoryId && !(s.categories || []).some((c) => String(c.id) === categoryId)) return false;
      if (!needle) return true;
      const haystack = [s.name, s.tagline, ...(s.categories || []).map((c) => c.name)].join(' ').toLowerCase();
      return haystack.indexOf(needle) !== -1;
    });
  }, [sponsors, search, tier, categoryId]);

  if (!event) return <Loading />;

  if (loadStatus !== null) {
    const forbidden = loadStatus === 401 || loadStatus === 403;
    return (
      <div className="max-w-3xl mx-auto py-8">
        <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
          {forbidden
            ? t("You don't have access to sponsors for this event.")
            : t('Something went wrong. Please try again.')}
        </div>
      </div>
    );
  }

  if (sponsors === null) return <Loading />;

  return (
    <div className="w-full max-w-5xl mx-auto pt-6 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-foreground">{t('Sponsors')}</h1>
        {isEventAdmin(user, event) && (
          <Link to={`/${eventKey}/sponsorsAdmin`} className="text-sm font-semibold text-primary hover:underline">
            {t('Manage sponsors')}
          </Link>
        )}
      </div>

      <div className="flex gap-3 flex-wrap">
        <input
          type="search"
          className="flex-1 min-w-48 border border-border rounded-lg px-3 py-2 text-sm"
          placeholder={t('Search sponsors…')}
          aria-label={t('Search sponsors…')}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <select
          className="border border-border rounded-lg px-3 py-2 text-sm max-w-full"
          aria-label={t('All tiers')}
          value={tier}
          onChange={(e) => setTier(e.target.value)}
        >
          <option value="">{t('All tiers')}</option>
          {SPONSOR_TIERS.map((x) => <option key={x.value} value={x.value}>{t(x.label)}</option>)}
        </select>
        <select
          className="border border-border rounded-lg px-3 py-2 text-sm max-w-full"
          aria-label={t('All categories')}
          value={categoryId}
          onChange={(e) => setCategoryId(e.target.value)}
        >
          <option value="">{t('All categories')}</option>
          {categories.map((c) => <option key={c.id} value={String(c.id)}>{c.name}</option>)}
        </select>
      </div>

      {sponsors.length === 0 && <p className="text-sm text-foreground/60 py-4">{t('No sponsors yet.')}</p>}
      {sponsors.length > 0 && filtered.length === 0 && (
        <p className="text-sm text-foreground/60 py-4">{t('No sponsors match your search.')}</p>
      )}

      {SPONSOR_TIERS.map((tierInfo) => {
        const group = filtered.filter((s) => s.tier === tierInfo.value);
        if (group.length === 0) return null;
        return (
          <section key={tierInfo.value} className="space-y-3">
            <h2 className="text-lg font-bold text-foreground">{t(tierInfo.label)}</h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {group.map((s) => (
                <SponsorCard key={s.id} sponsor={s} eventKey={eventKey} wide={tierInfo.value === 'platinum'} />
              ))}
            </div>
          </section>
        );
      })}
    </div>
  );
};

export default SponsorDirectory;
