import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { cn } from '../utils/styling/styling';

/**
 * A menu of grouped links. `sections` is [{ id, label, items: [{ id, label, icon, path }] }];
 * labels are translation keys and `basePath` is put in front of every item's path.
 */
export default function SideNav({ sections, currentId, basePath = '', onNavigate, label }) {
  const { t } = useTranslation();
  return (
    <nav className="w-full flex flex-col" aria-label={label}>
      {sections.map(section => (
        <div className="mb-5" key={section.id}>
          {section.label && (
            <h3 className="px-1.5 !text-xs font-bold uppercase text-muted-foreground mb-1.5 tracking-wider text-left">
              {t(section.label)}
            </h3>
          )}
          <ul className="space-y-0.5">
            {section.items.map(item => {
              const active = item.id === currentId;
              return (
                <li key={item.id}>
                  <Link
                    to={basePath + item.path}
                    onClick={onNavigate}
                    aria-current={active ? 'page' : undefined}
                    className={cn(
                      'group flex items-start gap-3 px-1.5 py-2 rounded-lg text-sm font-medium transition-all text-left',
                      active
                        ? 'bg-primary/5 !text-primary shadow-[inset_4px_0_0_0_var(--color-primary)]'
                        : 'text-foreground/80 hover:bg-surface-high hover:text-foreground'
                    )}
                  >
                    <i
                      aria-hidden="true"
                      className={cn(
                        'fas mt-0.5 shrink-0 transition-colors group-hover:text-primary',
                        item.icon,
                        active ? 'text-primary' : 'text-muted-foreground'
                      )}
                      style={{ fontSize: 15, width: 22, textAlign: 'center' }}
                    />
                    <span className="leading-snug font-semibold">{t(item.label)}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}
