import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { eventService } from '../services/events/events.service';
import { isEventAdmin } from '../utils/user';

const ROW = 'block px-4 py-2 text-sm !text-foreground hover:bg-surface-low transition-colors';

const byMostRecent = (a, b) => (b.start_date_iso || '').localeCompare(a.start_date_iso || '');

const takesPart = (event) => {
  const s = event.status;
  return !!s && !!(s.invited_guest || s.application_status || s.offer_status || s.registration_status);
};

/** Header menu for moving between the events the user runs or takes part in. */
export default function EventSwitcher({ user, currentEvent }) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const [events, setEvents] = useState(null);
  const [error, setError] = useState(null);
  const ref = useRef(null);
  const latestRequest = useRef(0);

  useEffect(() => {
    const close = (e) => {
      if (e.key === 'Escape' || (e.type === 'mousedown' && ref.current && !ref.current.contains(e.target))) setOpen(false);
    };
    document.addEventListener('mousedown', close);
    document.addEventListener('keydown', close);
    return () => {
      document.removeEventListener('mousedown', close);
      document.removeEventListener('keydown', close);
    };
  }, []);

  // Event names come back in the current language, so a list in another language can't be shown.
  useEffect(() => {
    latestRequest.current += 1;
    setEvents(null);
  }, [i18n.language]);

  const toggle = () => {
    setOpen(!open);
    if (open) return;
    // The list is slow to build on the server, so the last one is shown while it refreshes.
    latestRequest.current += 1;
    const request = latestRequest.current;
    eventService.getEvents().then((result) => {
      if (request !== latestRequest.current) return;
      setError(result.error || null);
      if (result.events) setEvents(result.events);
    });
  };

  const roles = (user && user.roles) || [];
  const runs = (event) => isEventAdmin(user, event);
  const helps = (event) => roles.some((r) => r.event_id === event.id);
  const sorted = [...(events || [])].sort(byMostRecent);
  const groups = [
    { label: t('Events you run'), path: '/dashboard', events: sorted.filter(runs) },
    { label: t('Your events'), path: '', events: sorted.filter((e) => !runs(e) && (takesPart(e) || helps(e))) },
  ].filter((group) => group.events.length > 0);

  return (
    <div className="relative min-w-0 ml-2 md:ml-6" ref={ref}>
      <button
        type="button"
        onClick={toggle}
        aria-haspopup="true"
        aria-expanded={open}
        className="flex items-center gap-2 max-w-full px-3 py-1.5 rounded-lg text-sm font-semibold text-white bg-white/10 hover:bg-white/20 transition-colors"
      >
        <span className="truncate max-w-[30vw] md:max-w-xs">{currentEvent ? currentEvent.name : t('Events')}</span>
        <i className="fas fa-chevron-down shrink-0" style={{ fontSize: 11 }} aria-hidden="true" />
      </button>
      {open && (
        <div className="absolute left-0 mt-2 w-72 max-w-[80vw] max-h-[70vh] overflow-y-auto rounded-xl shadow-lg bg-white border border-border py-2 z-50 text-left">
          {!events && !error && <p className="px-4 py-2 text-sm text-muted-foreground">{t('Loading')}</p>}
          {error && <p role="alert" className="px-4 py-2 text-sm text-error">{error}</p>}
          {groups.map((group) => (
            <div key={group.label} className="pb-1 mb-1 border-b border-border/50">
              <p className="px-4 pt-1 pb-1 text-xs font-bold text-muted-foreground">{group.label}</p>
              {group.events.map((event) => (
                <Link key={event.id} to={`/${event.key}${group.path}`} className={ROW} onClick={() => setOpen(false)}>
                  {event.name}
                </Link>
              ))}
            </div>
          ))}
          <Link to="/" className={`${ROW} font-semibold`} onClick={() => setOpen(false)}>{t('All events')}</Link>
        </div>
      )}
    </div>
  );
}
