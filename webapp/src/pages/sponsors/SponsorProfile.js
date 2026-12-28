import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { sponsorsService } from '../../services/sponsors';
import { getFileURL } from '../../utils/files';
import Loading from '../../components/Loading';
import MarkdownRenderer from '../../components/MarkdownRenderer';
import { SponsorLogo, TierChip } from './components/SponsorCard';
import { documentTypeInfo, platformInfo } from './sponsorConstants';

const rowButton = 'inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-surface-low';

/** A sponsor's public profile: banner, logo, details, description and documents. */
const SponsorProfile = ({ event, match }) => {
  const { t, i18n } = useTranslation();
  const language = (i18n.language || 'en').slice(0, 2);
  const eventKey = event && event.key;
  const sponsorId = match.params.sponsorId;

  const [sponsor, setSponsor] = useState(null);
  const [loadStatus, setLoadStatus] = useState(null);

  useEffect(() => {
    let cancelled = false;
    sponsorsService.get(sponsorId, { language }).then((result) => {
      if (cancelled) return;
      if (result.error) {
        setSponsor(null);
        setLoadStatus(result.statusCode || 0);
        return;
      }
      setLoadStatus(null);
      setSponsor(result.data);
    });
    return () => { cancelled = true; };
  }, [sponsorId, language]);

  const backLink = (
    <Link to={`/${eventKey}/sponsors`} className="text-sm font-semibold text-primary hover:underline">
      &larr; {t('All sponsors')}
    </Link>
  );

  if (loadStatus !== null) {
    const message = loadStatus === 404 ? t("This sponsor isn't available.")
      : (loadStatus === 401 || loadStatus === 403) ? t("You don't have access to sponsors for this event.")
        : t('Something went wrong. Please try again.');
    return (
      <div className="max-w-3xl mx-auto py-8 space-y-4">
        <div role="alert" className="rounded-lg border border-border bg-white px-4 py-3 text-sm text-foreground">{message}</div>
        {backLink}
      </div>
    );
  }

  if (!sponsor) return <Loading />;

  const socialLinks = sponsor.social_links || [];
  const documents = sponsor.documents || [];

  return (
    <div className="w-full max-w-4xl mx-auto pt-6 space-y-5 min-w-0">
      {backLink}

      <div className="bg-white rounded-2xl border border-border shadow-sm overflow-hidden">
        {sponsor.banner_file_id && (
          <img src={getFileURL(sponsor.banner_file_id, 'inline')} alt="" className="w-full aspect-[4/1] object-cover" />
        )}
        <div className="p-5 sm:p-6 space-y-4">
          <div className={`flex flex-col sm:flex-row gap-4 sm:items-end${sponsor.banner_file_id ? ' -mt-12 sm:-mt-14' : ''}`}>
            <SponsorLogo
              sponsor={sponsor}
              className="h-24 w-24 sm:h-28 sm:w-28 shrink-0 rounded-xl bg-white border border-border p-2"
            />
            <div className="min-w-0 flex-1">
              <h1 className="text-2xl font-bold text-foreground break-words">{sponsor.name}</h1>
              <div className="flex flex-wrap items-center gap-2 mt-1">
                <TierChip tier={sponsor.tier} />
                {sponsor.booth_number && (
                  <span className="text-sm text-foreground/70">{t('Booth {{booth}}', { booth: sponsor.booth_number })}</span>
                )}
                {sponsor.status === 'draft' && (
                  <span className="inline-block px-2 py-0.5 rounded-full text-xs font-semibold bg-amber-100 text-amber-800">{t('Draft')}</span>
                )}
              </div>
            </div>
            {sponsor.can_edit && (
              <Link
                to={`/${eventKey}/sponsors/${sponsor.id}/edit`}
                className="inline-flex items-center justify-center rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-semibold hover:bg-primary/90 shrink-0"
              >
                {t('Edit profile')}
              </Link>
            )}
          </div>

          {sponsor.tagline && <p className="text-base text-foreground/80 break-words">{sponsor.tagline}</p>}

          {(sponsor.website || socialLinks.length > 0) && (
            <div className="flex flex-wrap items-center gap-2">
              {sponsor.website && (
                <a href={sponsor.website} target="_blank" rel="noopener noreferrer" className={rowButton}>
                  <i className="fas fa-external-link-alt" aria-hidden="true" />
                  {t('Visit website')}
                </a>
              )}
              {socialLinks.map((link, i) => {
                const info = platformInfo(link.platform);
                return (
                  <a
                    key={`${link.platform}-${i}`}
                    href={link.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={t(info.label)}
                    title={t(info.label)}
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-border text-foreground hover:bg-surface-low"
                  >
                    <i className={info.icon} aria-hidden="true" />
                  </a>
                );
              })}
            </div>
          )}

          {sponsor.categories && sponsor.categories.length > 0 && (
            <div className="flex flex-wrap gap-1">
              {sponsor.categories.map((c) => (
                <span key={c.id} className="px-2 py-0.5 rounded-full text-xs bg-surface-low text-foreground/70">{c.name}</span>
              ))}
            </div>
          )}

          {sponsor.description && (
            <div className="text-sm text-foreground break-words min-w-0 [&_img]:max-w-full">
              <MarkdownRenderer source={sponsor.description} />
            </div>
          )}
        </div>
      </div>

      {documents.length > 0 && (
        <section className="bg-white rounded-2xl border border-border shadow-sm p-5 sm:p-6 space-y-3">
          <h2 className="text-lg font-bold text-foreground">{t('Documents')}</h2>
          <ul className="divide-y divide-border">
            {documents.map((doc) => {
              const typeInfo = documentTypeInfo(doc.doc_type);
              const isFile = !!doc.file_id;
              return (
                <li key={doc.id} className="py-3 flex flex-col sm:flex-row sm:items-center gap-3">
                  <i className={`${typeInfo.icon} text-primary text-lg w-6 text-center shrink-0`} aria-hidden="true" />
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-foreground break-words">{doc.title}</p>
                    {doc.description && <p className="text-sm text-foreground/70 break-words">{doc.description}</p>}
                  </div>
                  <div className="flex gap-2 shrink-0">
                    <a
                      href={isFile ? getFileURL(doc.file_id, 'inline') : doc.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={rowButton}
                    >
                      {t('Open')}
                    </a>
                    {isFile && (
                      <a href={getFileURL(doc.file_id, 'attachment', doc.filename)} className={rowButton}>
                        {t('Download')}
                      </a>
                    )}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
};

export default SponsorProfile;
