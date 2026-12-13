import React from 'react';
import { useTranslation } from 'react-i18next';
import { isPushSupported, getNotificationPermission, registerPushSubscription } from '../../utils/push';

export const REMINDER_OPTIONS = [60, 30, 15, 1];

// Tracks the browser notification permission and exposes an `enable` action.
// `enable` must be called straight from a click handler.
function useNotificationPermission() {
  const { t } = useTranslation();
  const [permission, setPermission] = React.useState(getNotificationPermission());
  const [busy, setBusy] = React.useState(false);
  const [error, setError] = React.useState(null);

  const enable = () => {
    setBusy(true);
    setError(null);
    registerPushSubscription({ requestPermission: true }).then((result) => {
      setBusy(false);
      setPermission(getNotificationPermission());
      if (result && !result.ok) {
        setError(result.reason === 'denied'
          ? t('Notifications are blocked. Allow notifications for this site in your browser settings, then try again.')
          : t('Could not enable notifications. Please try again.'));
      }
    });
  };

  return { permission, busy, error, enable };
}

function EnableButton({ busy, onClick }) {
  const { t } = useTranslation();
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-medium whitespace-nowrap disabled:opacity-60"
    >
      {t('Turn on notifications')}
    </button>
  );
}

function PushStatus() {
  const { t } = useTranslation();
  const { permission, busy, error, enable } = useNotificationPermission();

  let content = null;
  if (!isPushSupported()) {
    content = <p className="text-xs text-muted-foreground">{t('This browser cannot receive notifications. On iPhone, add this site to your home screen first.')}</p>;
  } else if (permission === 'denied') {
    content = <p className="text-xs text-muted-foreground">{t('Notifications are blocked. Allow notifications for this site in your browser settings, then try again.')}</p>;
  } else if (permission === 'default') {
    content = <EnableButton busy={busy} onClick={enable} />;
  }
  if (!content && !error) return null;
  return (
    <div className="mt-3 pt-3 border-t border-border/60 space-y-1">
      {content}
      {error && <p role="alert" className="text-xs text-destructive">{error}</p>}
    </div>
  );
}

export function ReminderSettings({ minutes, onChange, error }) {
  const { t } = useTranslation();
  const [open, setOpen] = React.useState(false);
  const wrapRef = React.useRef(null);

  React.useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false); };
    const onDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    document.addEventListener('mousedown', onDown);
    document.addEventListener('touchstart', onDown);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.removeEventListener('mousedown', onDown);
      document.removeEventListener('touchstart', onDown);
    };
  }, [open]);

  const labels = {
    60: t('1 hour before'),
    30: t('30 minutes before'),
    15: t('15 minutes before'),
    1: t('1 minute before'),
  };

  const toggle = (value) => {
    const next = minutes.indexOf(value) !== -1
      ? minutes.filter((m) => m !== value)
      : minutes.concat([value]);
    onChange(next);
  };

  return (
    <div className="relative" ref={wrapRef}>
      <button
        type="button"
        aria-label={t('Reminders')}
        title={t('Reminders')}
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => setOpen(!open)}
        className="flex items-center justify-center w-9 h-9 rounded-full hover:bg-muted/60 transition-colors"
      >
        <i className={(minutes.length > 0 ? 'fas' : 'far') + ' fa-bell text-muted-foreground'} style={{ fontSize: 16 }} aria-hidden="true" />
      </button>
      {open && (
        <div
          role="dialog"
          aria-label={t('Reminders')}
          className="absolute right-0 mt-2 w-72 max-w-[calc(100vw-2rem)] z-30 bg-white border border-border rounded-xl shadow-lg p-4"
        >
          <p className="text-sm text-foreground mb-3">{t('Get a notification before your favourite sessions start.')}</p>
          <div className="space-y-2">
            {REMINDER_OPTIONS.map((value) => (
              <label key={value} className="flex items-center gap-2 text-sm text-foreground cursor-pointer">
                <input
                  type="checkbox"
                  checked={minutes.indexOf(value) !== -1}
                  onChange={() => toggle(value)}
                />
                {labels[value]}
              </label>
            ))}
          </div>
          {error && <p role="alert" className="text-xs text-destructive mt-2">{t('Could not update your favourites. Please try again.')}</p>}
          <PushStatus />
        </div>
      )}
    </div>
  );
}

export function ReminderNudge({ onDismiss }) {
  const { t } = useTranslation();
  const { permission, busy, enable } = useNotificationPermission();
  const supported = isPushSupported();

  if (supported && permission === 'granted') return null;

  return (
    <div className="flex items-start gap-2 rounded-lg bg-primary/10 px-3 py-2 text-xs text-foreground">
      <p className="flex-1 min-w-0">
        {supported
          ? (permission === 'denied'
            ? t('Notifications are blocked. Allow notifications for this site in your browser settings, then try again.')
            : t('Turn on notifications to get reminders for your favourites.'))
          : t('This browser cannot receive notifications. On iPhone, add this site to your home screen first.')}
      </p>
      {supported && permission === 'default' && <EnableButton busy={busy} onClick={enable} />}
      <button
        type="button"
        aria-label={t('Dismiss')}
        title={t('Dismiss')}
        onClick={onDismiss}
        className="flex items-center justify-center w-8 h-8 -my-1 rounded-full hover:bg-muted/60 flex-shrink-0"
      >
        <i className="fas fa-times" aria-hidden="true" />
      </button>
    </div>
  );
}
