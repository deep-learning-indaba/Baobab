import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { cn } from '../utils/styling/styling';

/** Links between views of one subject. `tabs` is [{ id, label, to, active }]; `action` is an optional button link. */
export default function PageTabs({ tabs, action, label }) {
  const { t } = useTranslation();
  return (
    <div className="no-print max-w-5xl mx-auto flex flex-wrap-reverse items-end justify-between gap-x-4 gap-y-3 border-b border-border">
      <nav className="flex gap-5 overflow-x-auto" aria-label={label}>
        {tabs.map(tab => (
          <Link
            key={tab.id}
            to={tab.to}
            aria-current={tab.active ? 'page' : undefined}
            className={cn(
              'pb-2.5 text-sm font-semibold whitespace-nowrap border-b-2 transition-colors',
              tab.active
                ? 'border-primary !text-primary'
                : 'border-transparent !text-muted-foreground hover:!text-foreground'
            )}
          >
            {t(tab.label)}
          </Link>
        ))}
      </nav>
      {action && (
        <Link
          to={action.to}
          className="mb-2 inline-flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm font-semibold bg-primary !text-primary-foreground hover:bg-primary/90 transition-colors"
        >
          <i className={`fas ${action.icon}`} aria-hidden="true" />
          {t(action.label)}
        </Link>
      )}
    </div>
  );
}
