import React from 'react';
import { useTranslation } from 'react-i18next';
import { SOCIAL_PLATFORMS } from '../sponsorConstants';

const inputClass = 'w-full px-3 py-2 border border-border rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-ring';

/**
 * Rows of platform, URL and remove button. `links` is [{platform, url}]; `errors` maps a row index
 * to the message to show on that row.
 */
const SocialLinksEditor = ({ links, onChange, errors }) => {
  const { t } = useTranslation();

  const setRow = (index, patch) => onChange(links.map((l, i) => (i === index ? { ...l, ...patch } : l)));
  const removeRow = (index) => onChange(links.filter((_, i) => i !== index));
  const addRow = () => onChange([...links, { platform: 'linkedin', url: '' }]);

  return (
    <div className="space-y-3">
      {links.map((link, index) => (
        <div key={index}>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label={t('Platform')}
              className="px-3 py-2 border border-border rounded-md text-sm bg-white"
              value={link.platform}
              onChange={(e) => setRow(index, { platform: e.target.value })}
            >
              {SOCIAL_PLATFORMS.map((p) => <option key={p.value} value={p.value}>{t(p.label)}</option>)}
            </select>
            <div className="flex-1 min-w-[200px]">
              <input
                type="url"
                aria-label={t('URL')}
                className={inputClass}
                value={link.url}
                placeholder="https://"
                onChange={(e) => setRow(index, { url: e.target.value })}
              />
            </div>
            <button type="button" className="text-xs text-action hover:underline cursor-pointer"
              onClick={() => removeRow(index)}>
              {t('Remove')}
            </button>
          </div>
          {errors && errors[index] && <span role="alert" className="block text-xs text-error mt-1">{errors[index]}</span>}
        </div>
      ))}
      <button type="button" onClick={addRow}
        className="rounded-lg border border-border px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-surface-low cursor-pointer">
        {t('Add link')}
      </button>
    </div>
  );
};

export default SocialLinksEditor;
