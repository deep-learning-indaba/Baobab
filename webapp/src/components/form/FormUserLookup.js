import React, { useState, useRef, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { Badge } from '../ui/badge';
import { formServices } from '../../services/form/form.service';

const LOOKUP_DEBOUNCE_MS = 600;
const EMAIL_SHAPE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// Malformed or empty values yield no people rather than throwing.
export function parseUserLookupValue(value) {
  if (!value) return [];
  try {
    const parsed = typeof value === 'string' ? JSON.parse(value) : value;
    return Array.isArray(parsed) ? parsed.filter(p => p && typeof p === 'object') : [];
  } catch (e) {
    return [];
  }
}

export function personName(person) {
  return [person.firstname, person.lastname].filter(Boolean).join(' ') || (typeof person.email === 'string' ? person.email : '');
}

const FormUserLookup = ({
  id,
  formId,
  questionId,
  value,
  onChange,
  placeholder,
  disabled = false,
  maxUsers = null,
  showError = false,
  errorText = ''
}) => {
  const { t } = useTranslation();
  const [input, setInput] = useState('');
  const [status, setStatus] = useState('idle');
  const [found, setFound] = useState(null);
  const [message, setMessage] = useState('');
  const timerRef = useRef(null);
  // Incremented whenever the input changes, so a response for an earlier input is ignored.
  const requestRef = useRef(0);

  const people = parseUserLookupValue(value);
  const max = maxUsers !== null && maxUsers !== undefined && maxUsers !== '' ? Number(maxUsers) : null;
  const atMax = max !== null && !Number.isNaN(max) && people.length >= max;
  const listboxId = `${id}-lookup-results`;
  const statusId = `${id}-lookup-status`;

  useEffect(() => () => {
    clearTimeout(timerRef.current);
    requestRef.current += 1;
  }, []);

  const reset = () => {
    clearTimeout(timerRef.current);
    requestRef.current += 1;
    setStatus('idle');
    setFound(null);
    setMessage('');
  };

  const runLookup = useCallback(async (rawEmail) => {
    const email = rawEmail.trim();
    if (!EMAIL_SHAPE.test(email)) return;

    if (people.some(p => String(p.email || '').toLowerCase() === email.toLowerCase())) {
      setStatus('error');
      setMessage(t('This person has already been added.'));
      return;
    }

    const requestId = ++requestRef.current;
    setStatus('loading');
    setFound(null);
    setMessage('');
    const result = await formServices.lookupUser(formId, questionId, email);
    if (requestId !== requestRef.current) return;

    if (result.user) {
      setFound({ ...result.user, email });
      setStatus('found');
    } else if (result.error === 'user_not_found') {
      setStatus('error');
      setMessage(t('No Baobab account was found with that email address.'));
    } else if (result.error === 'self_not_allowed') {
      setStatus('error');
      setMessage(t("You can't add yourself."));
    } else if (result.status === 429 || result.error === 'rate_limited') {
      setStatus('error');
      setMessage(t('Too many lookups. Please wait a while and try again.'));
    } else {
      setStatus('error');
      setMessage(t('Could not look up that email address. Please try again.'));
    }
  }, [formId, questionId, people, t]);

  const handleInputChange = (event) => {
    const next = event.target.value;
    setInput(next);
    reset();
    if (EMAIL_SHAPE.test(next.trim())) {
      timerRef.current = setTimeout(() => runLookup(next), LOOKUP_DEBOUNCE_MS);
    }
  };

  const addFound = () => {
    if (!found) return;
    const person = {
      user_id: found.user_id,
      email: found.email,
      firstname: found.firstname,
      lastname: found.lastname
    };
    onChange(JSON.stringify([...people, person]));
    setInput('');
    reset();
  };

  const handleKeyDown = (event) => {
    if (event.key !== 'Enter') return;
    // Enter must never submit the surrounding form.
    event.preventDefault();
    if (status === 'found') {
      addFound();
    } else if (status !== 'loading') {
      clearTimeout(timerRef.current);
      runLookup(input);
    }
  };

  const removePerson = (index) => {
    onChange(JSON.stringify(people.filter((_, i) => i !== index)));
  };

  const countText = max !== null && !Number.isNaN(max)
    ? t('{{count}} of {{max}} people added', { count: people.length, max })
    : (people.length > 0 ? t('{{count}} people added', { count: people.length }) : '');

  const popupOpen = status === 'found' && !!found;
  const liveMessage = status === 'loading' ? t('Looking up...') : message;

  return (
    <div id={id}>
      {people.length > 0 && (
        <ul className="flex flex-wrap gap-2 list-none p-0 m-0 mb-3">
          {people.map((person, index) => (
            <li key={`${person.user_id || person.email}-${index}`}>
              <Badge variant="default" className="gap-2 py-1">
                <span>
                  {personName(person)}
                  {person.email && person.firstname ? ` · ${person.email}` : ''}
                </span>
                {!disabled && (
                  <button
                    type="button"
                    className="bg-transparent border-0 p-0 cursor-pointer text-primary hover:text-error"
                    aria-label={t('Remove {{name}}', { name: personName(person) })}
                    onClick={() => removePerson(index)}
                  >
                    <i className="fas fa-times" aria-hidden="true"></i>
                  </button>
                )}
              </Badge>
            </li>
          ))}
        </ul>
      )}

      {!disabled && (atMax ? (
        <p className="text-sm text-muted-foreground m-0">{t('Maximum number of people reached')}</p>
      ) : (
        <div className="relative max-w-md">
          <input
            id={`${id}-input`}
            name={`${id}-input`}
            type="email"
            autoComplete="off"
            className={`w-full px-3 py-2 border rounded-md bg-white text-foreground ${showError ? 'border-error' : 'border-border'}`}
            placeholder={placeholder || t('Enter an email address')}
            value={input}
            onChange={handleInputChange}
            onKeyDown={handleKeyDown}
            role="combobox"
            aria-expanded={popupOpen}
            aria-controls={listboxId}
            aria-describedby={statusId}
            aria-invalid={showError || undefined}
          />
          {status === 'loading' && (
            <i className="fas fa-spinner fa-spin absolute right-3 top-3 text-muted-foreground" aria-hidden="true"></i>
          )}
          {popupOpen && (
            <ul id={listboxId} role="listbox" className="absolute z-10 left-0 right-0 mt-1 p-0 list-none bg-white border border-border rounded-md shadow-md">
              <li role="option" aria-selected="true">
                <button
                  type="button"
                  className="w-full flex items-center justify-between gap-2 px-3 py-2 bg-transparent border-0 text-left cursor-pointer hover:bg-surface-low"
                  onClick={addFound}
                >
                  <span>
                    <i className="fas fa-user mr-2" aria-hidden="true"></i>
                    {`${personName(found)} (${found.email})`}
                  </span>
                  <span className="text-xs text-muted-foreground">{`⏎ ${t('Add')}`}</span>
                </button>
              </li>
            </ul>
          )}
        </div>
      ))}

      <div id={statusId} aria-live="polite" className={`text-sm mt-2 ${status === 'error' ? 'text-error' : 'text-muted-foreground'}`}>
        {liveMessage}
      </div>
      {countText && !disabled && <p className="text-xs text-muted-foreground mt-1 mb-0">{countText}</p>}
      {showError && errorText && <p className="text-sm text-error mt-2 mb-0">{errorText}</p>}
    </div>
  );
};

export default FormUserLookup;
