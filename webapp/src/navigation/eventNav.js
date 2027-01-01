import { matchPath } from 'react-router-dom';
import {
  isCommsOfficer, isEventAdmin, isEventReviewer, isEventTreasurer, isFormResponseViewer,
  isProgrammeEditor, isRegistrationAdmin, isRegistrationVolunteer,
} from '../utils/user';

/**
 * The event menus, described as data.
 *
 * Paths are relative to the event (`/:eventKey`). Each item has:
 *   label    translation key, or a function of the context returning one
 *   icon     Font Awesome icon name
 *   path     where the link goes, or a function of the context
 *   match    further paths that belong to the item; a path also covers everything beneath it
 *   types    event types the link is shown for (all when omitted)
 *   applies  whether the event uses the page at all (always when omitted)
 *   visible  whether this user sees the link
 *   tabs     views of the same subject, shown as tabs above the page
 *
 * The context is { user, event, isConfirmedGuest, hasDocuments }.
 */

export const AREAS = { EVENT: 'event', MANAGE: 'manage' };

const ATTENDED_TYPES = ['EVENT', 'PROGRAMME'];
const OFFER_TYPES = ['EVENT', 'PROGRAMME', 'AWARD', 'CALL'];

export const isAttendedEvent = event => !!event && ATTENDED_TYPES.includes(event.event_type);

const isJournal = ctx => ctx.event.event_type === 'JOURNAL';
const usesLegacyForms = ctx => !ctx.event.uses_new_forms;
const userStatus = ctx => ctx.event.status || {};
const isApplicationFormPath = (ctx, path) =>
  !!ctx.event.application_form_id && isUnder(path, `/form-responses/${ctx.event.application_form_id}`);

const isUnder = (path, pattern) => !!matchPath(path, { path: pattern, exact: false });

/* ── Shared between "Your role" and Manage ─────────────────── */

const REVIEWS_BY_ME = {
  id: 'my-reviews', label: 'My reviews', icon: 'fa-clipboard-check',
  path: ctx => (ctx.event.uses_new_forms ? '/reviews' : '/reviewlist'),
  match: ['/reviews', '/reviewlist', '/review', '/reviewHistory'],
  visible: ctx => isEventReviewer(ctx.user, ctx.event),
  tabs: [
    { id: 'todo', label: 'To do', path: ctx => (ctx.event.uses_new_forms ? '/reviews' : '/reviewlist') },
    { id: 'history', label: 'History', path: ctx => (ctx.event.uses_new_forms ? '/reviews/history' : '/reviewHistory') },
  ],
};

const REGISTRATIONS = {
  id: 'registrations', label: 'Registrations', icon: 'fa-user-check', path: '/registrationAdmin',
  types: ATTENDED_TYPES,
  // Registrations on the new form system are confirmed automatically.
  applies: usesLegacyForms,
  visible: ctx => isRegistrationAdmin(ctx.user, ctx.event),
};

const PAYMENTS = {
  id: 'payments', label: 'Payments', icon: 'fa-credit-card', path: '/invoices-admin', types: OFFER_TYPES,
  visible: ctx => isEventTreasurer(ctx.user, ctx.event),
};

const CHECKIN = {
  id: 'checkin', label: 'Check-in', icon: 'fa-qrcode', path: '/checkin', types: ATTENDED_TYPES,
  match: ['/eventAttendance'],
  visible: ctx => isRegistrationVolunteer(ctx.user, ctx.event),
  tabs: [
    { id: 'scan', label: 'Scan', path: '/checkin' },
    { id: 'guests', label: 'Guest list', path: '/eventAttendance' },
    { id: 'badges', label: 'Badges', path: '/checkin/badges', visible: ctx => isRegistrationAdmin(ctx.user, ctx.event) },
  ],
};

const PROGRAMME_EDITOR = {
  id: 'programme-editor', label: 'Programme', icon: 'fa-calendar-alt', path: '/programmeEditor', types: ATTENDED_TYPES,
  visible: ctx => isProgrammeEditor(ctx.user, ctx.event),
};

const ANNOUNCEMENTS_ADMIN = {
  id: 'announcements-admin', label: 'Announcements', icon: 'fa-bullhorn', path: '/announcementsAdmin', types: ATTENDED_TYPES,
  visible: ctx => isCommsOfficer(ctx.user, ctx.event),
};

const COMMUNITY = {
  id: 'community', label: 'Community', icon: 'fa-comments', path: '/community', types: ATTENDED_TYPES,
  match: ['/communityReports'],
  // Moderators who aren't guests have no Discussion link, so threads they open from here belong to Community.
  matches: (ctx, path) => ctx.isConfirmedGuest === false && isUnder(path, '/event-app/discussion'),
  visible: ctx => isCommsOfficer(ctx.user, ctx.event),
  tabs: [
    { id: 'spaces', label: 'Spaces', path: '/community' },
    { id: 'reports', label: 'Reports', path: '/communityReports' },
  ],
};

/* ── Event area ────────────────────────────────────────────── */

const isGuest = ctx => !!ctx.isConfirmedGuest;

const HOME = { id: 'home', label: 'Home', icon: 'fa-home', path: '', exact: true };

const APPLYING = [
  {
    id: 'application', icon: 'fa-file-alt', path: '/apply',
    label: ctx => {
      if (userStatus(ctx).application_status) return isJournal(ctx) ? 'My submissions' : 'My application';
      return isJournal(ctx) ? 'Submit' : 'Apply';
    },
    matches: (ctx, path) => !!ctx.event.application_form_id
      && !!matchPath(path, { path: `/forms/${ctx.event.application_form_id}`, exact: true }),
    // Invited guests don't need to apply.
    visible: ctx => !!ctx.user
      && (!!userStatus(ctx).application_status || (ctx.event.is_application_open && !isGuest(ctx))),
  },
  {
    id: 'offer', label: 'My offer', icon: 'fa-envelope-open-text', path: '/offer',
    visible: ctx => !!ctx.user && (!!userStatus(ctx).offer_status || !!userStatus(ctx).has_open_offer),
  },
  {
    id: 'registration', label: 'Registration', icon: 'fa-clipboard-list', path: '/registration', types: ATTENDED_TYPES,
    matches: (ctx, path) => !!ctx.event.registration_form_id
      && !!matchPath(path, { path: `/forms/${ctx.event.registration_form_id}`, exact: true }),
    visible: ctx => !!ctx.user && (
      !!userStatus(ctx).registration_status
      || (ctx.event.is_registration_open
        && (isGuest(ctx) || !!userStatus(ctx).invited_guest || userStatus(ctx).offer_status === 'Accepted'))
    ),
  },
];

const ATTENDING = [
  {
    id: 'ticket', label: 'My ticket', icon: 'fa-ticket-alt', path: '/app/ticket', types: ATTENDED_TYPES,
    match: ['/indemnity'], visible: isGuest,
  },
  {
    id: 'programme', label: 'Programme', icon: 'fa-calendar-alt', path: '/event-app/programme', types: ATTENDED_TYPES,
    visible: isGuest,
  },
  {
    id: 'announcements', label: 'Announcements', icon: 'fa-bullhorn', path: '/event-app/announcements', types: ATTENDED_TYPES,
    visible: isGuest,
  },
  {
    id: 'discussion', label: 'Discussion', icon: 'fa-comments', path: '/event-app/discussion', types: ATTENDED_TYPES,
    visible: isGuest,
  },
  {
    id: 'people', label: 'People', icon: 'fa-users', path: '/app/community', types: ATTENDED_TYPES,
    match: ['/app/connections', '/app/scan', '/app/profile/:userId'],
    visible: isGuest,
    tabs: [
      { id: 'everyone', label: 'Everyone', path: '/app/community' },
      { id: 'connections', label: 'My connections', path: '/app/connections' },
    ],
    action: { label: 'Scan Badge', icon: 'fa-qrcode', path: '/app/scan' },
  },
];

const DOCUMENTS = [
  {
    id: 'documents', label: 'My documents', icon: 'fa-folder-open', path: '/documents',
    visible: ctx => !!ctx.hasDocuments,
  },
  {
    id: 'invitation-letter', label: 'Invitation Letter', icon: 'fa-envelope', path: '/invitationLetter',
    types: ATTENDED_TYPES,
    // On the new form system, generated documents take the place of this letter.
    applies: usesLegacyForms,
    visible: isGuest,
  },
];

// Event admins reach these in Manage, apart from their own reviews.
const unlessEventAdmin = item => ({
  ...item,
  visible: ctx => !isEventAdmin(ctx.user, ctx.event) && item.visible(ctx),
});

const YOUR_ROLE = {
  id: 'your-role', label: 'Your role',
  items: [
    REVIEWS_BY_ME,
    ...[CHECKIN, REGISTRATIONS, PAYMENTS, { ...PROGRAMME_EDITOR, label: 'Programme Editor' },
      { ...ANNOUNCEMENTS_ADMIN, label: 'Send announcements' }, COMMUNITY,
      {
        id: 'form-responses', label: 'Form Responses', icon: 'fa-list-alt', path: '/formResponses',
        match: ['/form-responses'],
        visible: ctx => isFormResponseViewer(ctx.user, ctx.event),
      }].map(unlessEventAdmin),
  ],
};

const eventSections = ctx => [
  // Once someone is going, the event itself comes before the steps that got them there.
  {
    id: 'main',
    items: isGuest(ctx)
      ? [HOME, ...ATTENDING, ...DOCUMENTS, ...APPLYING]
      : [HOME, ...APPLYING, ...ATTENDING, ...DOCUMENTS],
  },
  YOUR_ROLE,
];

/* ── Manage area ───────────────────────────────────────────── */

const MANAGE_SECTIONS = [
  { id: 'overview', items: [{ id: 'overview', label: 'Overview', icon: 'fa-chart-line', path: '/dashboard' }] },
  {
    id: 'selection', label: 'Selection',
    items: [
      {
        id: 'applications', label: ctx => (isJournal(ctx) ? 'Submissions' : 'Applications'), icon: 'fa-file-alt',
        path: '/responseList', match: ['/responsePage'], matches: isApplicationFormPath,
      },
      {
        id: 'reviews', label: 'Reviews', icon: 'fa-clipboard-check', path: '/reviewDashboard',
        match: ['/reviewAssignment'],
        tabs: [
          { id: 'progress', label: 'Progress', path: '/reviewDashboard' },
          { id: 'assign', label: 'Assign', path: '/reviewAssignment' },
        ],
      },
      { id: 'offers', label: 'Offers', icon: 'fa-envelope-open-text', path: '/offerAdmin', types: OFFER_TYPES },
    ],
  },
  {
    id: 'attendees', label: 'Attendees',
    items: [
      { id: 'guests', label: 'Invited Guests', icon: 'fa-user-plus', path: '/invitedGuests', types: ATTENDED_TYPES },
      REGISTRATIONS,
      PAYMENTS,
      CHECKIN,
    ],
  },
  { id: 'content', label: 'Event content', items: [PROGRAMME_EDITOR, ANNOUNCEMENTS_ADMIN, COMMUNITY] },
  {
    id: 'setup', label: 'Setup',
    items: [
      {
        id: 'forms', label: 'Forms', icon: 'fa-list-alt', path: '/formConfig',
        match: ['/forms/new', '/forms/:formId/edit', '/forms/:formId/preview', '/applicationform', '/reviewForm'],
        matches: (ctx, path) => isUnder(path, '/form-responses') && !isApplicationFormPath(ctx, path),
      },
      {
        id: 'documents-admin', label: 'Documents', icon: 'fa-folder-open', path: '/documentsAdmin',
        tabs: [
          { id: 'documents', label: 'Documents', path: '/documentsAdmin' },
          { id: 'user-data', label: 'Attendee data', path: '/documentsAdmin/user-data' },
          { id: 'placeholders', label: 'Derived placeholders', path: '/documentsAdmin/placeholders' },
        ],
      },
      { id: 'emails', label: 'Emails', icon: 'fa-envelope', path: '/emailTemplates' },
      {
        id: 'team', label: 'Team', icon: 'fa-user-shield', path: '/eventRoleAdmin', match: ['/organisers'],
        tabs: [
          { id: 'access', label: 'Access', path: '/eventRoleAdmin' },
          { id: 'committees', label: 'Committees', path: '/organisers' },
        ],
      },
      {
        id: 'settings', label: 'Settings', icon: 'fa-cog', path: '/eventConfig', match: ['/resourceLinks', '/tagConfig'],
        tabs: [
          { id: 'details', label: 'Details', path: '/eventConfig' },
          // Journals have no dates.
          { id: 'dates', label: 'Dates', path: '/eventConfig/dates', visible: ctx => !isJournal(ctx) },
          { id: 'links', label: 'Home page links', path: '/resourceLinks' },
          { id: 'tags', label: 'Tags', path: '/tagConfig' },
        ],
      },
    ],
  },
];

/* ── Working out what to show ──────────────────────────────── */

const resolve = (value, ctx) => (typeof value === 'function' ? value(ctx) : value);

const isVisible = (entry, ctx) =>
  (!entry.types || entry.types.includes(ctx.event.event_type))
  && (!entry.applies || entry.applies(ctx))
  && (!entry.visible || !!entry.visible(ctx));

const owns = (item, ctx, path) => {
  const own = resolve(item.path, ctx);
  if (item.exact) return path === own || path === `${own}/`;
  return [own, ...(item.match || [])].some(p => isUnder(path, p))
    || (!!item.matches && item.matches(ctx, path));
};

const resolveTab = (tab, ctx) => ({ ...tab, path: resolve(tab.path, ctx) });

const resolveItem = (item, ctx) => ({
  ...item,
  path: resolve(item.path, ctx),
  label: resolve(item.label, ctx),
  tabs: (item.tabs || []).filter(tab => isVisible(tab, ctx)).map(tab => resolveTab(tab, ctx)),
});

const sectionsFor = (area, ctx) => (area === AREAS.MANAGE ? MANAGE_SECTIONS : eventSections(ctx));

const findOwner = (sections, ctx, path) =>
  sections.flatMap(section => section.items)
    .find(item => (!item.visible || item.visible(ctx)) && owns(item, ctx, path));

/**
 * What the navigation shows at `path` (relative to the event): the area, its
 * visible sections, the current item and that item's tabs.
 *
 * The area comes from the page, so a link or a refresh always opens the right menu.
 * Items hidden by `types` or `applies` still own their pages, which keep working by URL.
 */
export function describeNavigation(ctx, path) {
  const canManage = isEventAdmin(ctx.user, ctx.event);
  const manageItem = canManage && findOwner(MANAGE_SECTIONS, ctx, path);
  const area = manageItem ? AREAS.MANAGE : AREAS.EVENT;
  const current = manageItem || findOwner(eventSections(ctx), ctx, path);
  const currentItem = current ? resolveItem(current, ctx) : null;

  return {
    canManage,
    area,
    sections: sectionsFor(area, ctx)
      .map(section => ({
        ...section,
        items: section.items.filter(item => isVisible(item, ctx)).map(item => resolveItem(item, ctx)),
      }))
      .filter(section => section.items.length > 0),
    currentItem,
    // Tabs belong to the pages they link to, not to editors opened from them.
    showTabs: !!currentItem && currentItem.tabs.length > 1
      && currentItem.tabs.some(tab => tab.path.toLowerCase() === path.replace(/\/$/, '').toLowerCase()),
  };
}

/** The participant links that fit in the phone tab bar, or [] when there is no tab bar. */
export function mobileTabs(navigation, ctx) {
  if (navigation.area !== AREAS.EVENT || !isGuest(ctx) || !isAttendedEvent(ctx.event)) return [];
  const items = navigation.sections.flatMap(section => section.items);
  return ['home', 'programme', 'ticket', 'people'].map(id => items.find(item => item.id === id)).filter(Boolean);
}
