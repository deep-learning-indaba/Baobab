import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { getFileURL } from '../../../utils/files';
import { tierLabel } from '../sponsorConstants';

export const sponsorInitials = (name) => (
  (name || '').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0].toUpperCase()).join('')
);

export const SponsorLogo = ({ sponsor, className = '' }) => {
  const { t } = useTranslation();
  return sponsor.logo_file_id ? (
    <img
      src={getFileURL(sponsor.logo_file_id, 'inline')}
      alt={t('{{name}} logo', { name: sponsor.name })}
      className={`object-contain ${className}`}
    />
  ) : (
    <div className={`flex items-center justify-center bg-surface-low text-muted-foreground font-bold ${className}`} aria-hidden="true">
      {sponsorInitials(sponsor.name)}
    </div>
  );
};

export const TierChip = ({ tier }) => {
  const { t } = useTranslation();
  return (
    <span className="inline-block px-2 py-0.5 rounded-full text-xs font-semibold bg-primary/10 text-primary">
      {tierLabel(t, tier)}
    </span>
  );
};

/** A directory card; the whole card links to the sponsor's profile. */
const SponsorCard = ({ sponsor, eventKey, wide }) => {
  const { t } = useTranslation();
  return (
    <Link
      to={`/${eventKey}/sponsors/${sponsor.id}`}
      className={`bg-white rounded-2xl border border-border shadow-sm p-4 flex flex-col gap-3 min-w-0 hover:border-primary/50 transition-all${wide ? ' lg:col-span-2' : ''}`}
    >
      <SponsorLogo sponsor={sponsor} className="h-24 w-full rounded-lg" />
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-semibold text-foreground break-words">{sponsor.name}</p>
          <TierChip tier={sponsor.tier} />
          {sponsor.status === 'draft' && (
            <span className="inline-block px-2 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800">{t('Draft')}</span>
          )}
        </div>
        {sponsor.tagline && <p className="text-sm text-foreground/70 mt-1 line-clamp-2">{sponsor.tagline}</p>}
      </div>
      {sponsor.categories && sponsor.categories.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {sponsor.categories.map((c) => (
            <span key={c.id} className="px-2 py-0.5 rounded-full text-xs bg-surface-low text-foreground/70">{c.name}</span>
          ))}
        </div>
      )}
    </Link>
  );
};

export default SponsorCard;
