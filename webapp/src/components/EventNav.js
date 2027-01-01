import React from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import SideNav from './SideNav';
import { AREAS } from '../navigation/eventNav';
import { cn } from '../utils/styling/styling';

const AREA_LINKS = [
  { area: AREAS.EVENT, label: 'Event', path: '' },
  { area: AREAS.MANAGE, label: 'Manage', path: '/dashboard' },
];

/** The event's menu, for the area that `navigation` (see describeNavigation) says the page is in. */
export default function EventNav({ eventKey, event, navigation, onClose }) {
  const { t } = useTranslation();
  const { area, canManage, sections, currentItem } = navigation;

  return (
    <div>
      <p className="px-1.5 mb-3 text-sm font-bold text-foreground leading-snug text-left" lang={event.content_language}>
        {event.name}
      </p>
      {canManage && (
        <nav className="flex mb-5 mx-1.5 p-1 rounded-lg bg-surface-high" aria-label={t('Event area')}>
          {AREA_LINKS.map(link => (
            <Link
              key={link.area}
              to={`/${eventKey}${link.path}`}
              onClick={onClose}
              aria-current={area === link.area ? 'true' : undefined}
              className={cn(
                'flex-1 text-center rounded-md px-2 py-1.5 text-sm font-semibold transition-colors',
                area === link.area ? 'bg-white shadow-sm !text-primary' : '!text-muted-foreground hover:!text-foreground'
              )}
            >
              {t(link.label)}
            </Link>
          ))}
        </nav>
      )}
      <SideNav
        sections={sections}
        currentId={currentItem && currentItem.id}
        basePath={`/${eventKey}`}
        onNavigate={onClose}
        label={area === AREAS.MANAGE ? t('Manage event') : t('Event menu')}
      />
    </div>
  );
}
