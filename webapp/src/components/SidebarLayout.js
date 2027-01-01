import React, { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { cn } from '../utils/styling/styling';

const BAR_ITEM = 'flex-1 min-w-0 flex flex-col items-center justify-center gap-1 py-2 text-[11px] font-semibold';

/**
 * A page with a menu on the left, which becomes a drawer on phones.
 *
 * `renderMenu(close)` draws the menu. `bottomTabs` ([{ id, label, icon, to, active }])
 * adds a phone tab bar whose "More" button opens the drawer, in place of the "Menu" button.
 */
export default function SidebarLayout({ renderMenu, bottomTabs = [], locationKey, children }) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  const contentRef = useRef(null);
  const close = () => setOpen(false);
  const hasTabs = bottomTabs.length > 0;

  // The content scrolls inside this element, so the browser doesn't reset it between pages.
  useEffect(() => {
    setOpen(false);
    if (contentRef.current) contentRef.current.scrollTop = 0;
  }, [locationKey]);

  return (
    <div className="flex flex-col flex-1 min-h-0 overflow-hidden bg-[#f8f9fa] -mx-4 md:-mx-8 -mt-8 -mb-8 md:-mb-12">
      <div className="flex flex-1 min-h-0 overflow-hidden">
        {open && <div className="fixed inset-0 bg-black/40 z-30 md:hidden" onClick={close} />}

        <div className={`event-sidebar${open ? ' event-sidebar--open' : ''}`}>
          <div className="mobile-only justify-end mb-2 -mr-1">
            <button
              className="p-1.5 rounded-lg text-foreground/60 hover:bg-surface-high hover:text-foreground transition-colors"
              onClick={close}
              aria-label={t('Close menu')}
            >
              <i className="fas fa-times" style={{ fontSize: 18 }} aria-hidden="true" />
            </button>
          </div>
          {renderMenu(close)}
        </div>

        <div ref={contentRef} className="flex-1 overflow-y-auto py-8 px-4 md:px-8 min-w-0">
          {!hasTabs && (
            <button
              className="mobile-only items-center gap-2 mb-6 px-3 py-2 rounded-lg bg-white border border-border shadow-sm text-sm font-medium text-foreground hover:bg-surface-low transition-colors"
              onClick={() => setOpen(true)}
              aria-label={t('Open menu')}
            >
              <i className="fas fa-bars" style={{ fontSize: 16 }} aria-hidden="true" />
              {t('Menu')}
            </button>
          )}
          {children}
        </div>
      </div>

      {hasTabs && (
        <nav className="mobile-only shrink-0 bg-white border-t border-border" aria-label={t('Event pages')}>
          {bottomTabs.map(tab => (
            <Link
              key={tab.id}
              to={tab.to}
              onClick={close}
              aria-current={tab.active ? 'page' : undefined}
              className={cn(BAR_ITEM, tab.active ? '!text-primary' : '!text-muted-foreground')}
            >
              <i className={`fas ${tab.icon}`} style={{ fontSize: 18 }} aria-hidden="true" />
              <span className="max-w-full truncate px-0.5">{t(tab.label)}</span>
            </Link>
          ))}
          <button className={cn(BAR_ITEM, 'text-muted-foreground')} onClick={() => setOpen(true)} aria-expanded={open}>
            <i className="fas fa-bars" style={{ fontSize: 18 }} aria-hidden="true" />
            <span>{t('More')}</span>
          </button>
        </nav>
      )}
    </div>
  );
}
