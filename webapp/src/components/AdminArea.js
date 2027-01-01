import React from 'react';
import { useTranslation } from 'react-i18next';
import { withRouter } from 'react-router';
import { matchPath } from 'react-router-dom';
import SidebarLayout from './SidebarLayout';
import SideNav from './SideNav';
import { canCreateEvents } from '../utils/user';

const PAGES = [
  { id: 'events', label: 'Events', icon: 'fa-calendar-alt', path: '/eventGroups', match: ['/eventConfig'], visible: canCreateEvents },
  { id: 'emails', label: 'Emails', icon: 'fa-envelope', path: '/emailSettings', visible: (user) => !!user && user.is_admin },
  { id: 'settings', label: 'Settings', icon: 'fa-cog', path: '/organisationSettings', visible: (user) => !!user && user.is_admin },
];

/** The organisation's admin pages, with their menu. Event creators only see Events. */
function AdminArea({ user, location, children }) {
  const { t } = useTranslation();
  const items = PAGES.filter((page) => page.visible(user));
  const current = items.find((page) => [page.path, ...(page.match || [])]
    .some((path) => matchPath(location.pathname, { path })));

  // The page itself explains that the user has no access.
  if (items.length === 0) return children;

  return (
    <SidebarLayout
      locationKey={location.pathname}
      renderMenu={(close) => (
        <SideNav
          sections={[{ id: 'admin', label: 'Organisation admin', items }]}
          currentId={current && current.id}
          onNavigate={close}
          label={t('Organisation admin')}
        />
      )}
    >
      {children}
    </SidebarLayout>
  );
}

export default withRouter(AdminArea);
