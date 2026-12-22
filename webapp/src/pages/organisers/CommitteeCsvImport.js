import React, { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { organisersService } from '../../services/organisers';
import { Button } from '../../components/ui/button';
import { Badge } from '../../components/ui/badge';
import { codeMessage, organiserError } from './organiserErrors';

const TEMPLATE = 'name,role,email,show_email,account_email,gender\n';
const TEMPLATE_HREF = `data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE)}`;

// Text of the file: UTF-8, or Windows-1252 when it isn't valid UTF-8, as Excel on Windows saves
// "CSV (Comma delimited)" files that way.
const decode = (buffer) => {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(buffer);
  } catch (e) {
    return new TextDecoder('windows-1252').decode(buffer);
  }
};

const sameName = (a, b) => a.trim().toLowerCase().split(/\s+/).join(' ') === b.trim().toLowerCase().split(/\s+/).join(' ');

const ErrorBox = ({ children }) => (
  <div role="alert" className="rounded-lg border border-error/30 bg-error/5 px-4 py-3 text-sm text-error">
    {children}
  </div>
);

/** What the import will do with one row of the file. */
const RowOutcome = ({ row }) => {
  const { t } = useTranslation();
  const lines = [];
  if (row.status === 'error') {
    row.errors.forEach((error) => lines.push(`${error.field}: ${codeMessage(t, error) || error.code}`));
  } else if (row.status === 'already_member') {
    lines.push(t('Already on this committee, so skipped.'));
  } else if (row.status === 'duplicate') {
    lines.push(t('Same person as an earlier row, so skipped.'));
  } else {
    if (row.status === 'existing') {
      lines.push(sameName(row.organiser_name, row.name)
        ? t('Already an organiser: added to this committee as they are.')
        : t('Matches {{name}}, who is already an organiser: added to this committee as they are.',
          { name: row.organiser_name }));
    }
    if (row.account && (row.status === 'new' || row.links_account)) {
      lines.push(t('Linked to the account of {{name}} ({{email}}).', row.account));
    }
    if (row.notes.includes('account_not_found')) {
      lines.push(t('No usable account has this account_email, so they are added without one.'));
    }
  }
  return lines.map((line) => <div key={line}>{line}</div>);
};

const statusBadge = (t, row) => {
  switch (row.status) {
    case 'new': return <Badge variant="success">{t('New person')}</Badge>;
    case 'existing': return <Badge variant="action">{t('Existing person')}</Badge>;
    case 'error': return <Badge variant="destructive">{t('Error')}</Badge>;
    default: return <Badge variant="outline">{t('Skipped')}</Badge>;
  }
};

/** Adds several people to one committee from a CSV file, after showing what each row will do. */
const CommitteeCsvImport = ({ eventId, committeeId, onImported, onClose }) => {
  const { t } = useTranslation();
  const [text, setText] = useState(null);
  const [fileName, setFileName] = useState('');
  const [preview, setPreview] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [added, setAdded] = useState(null);
  const inputId = `committee-${committeeId}-csv`;

  const choose = (e) => {
    const file = e.target.files && e.target.files[0];
    // Cleared so that choosing the same file again, after fixing it, is read again.
    e.target.value = '';
    if (!file) return;
    setPreview(null);
    setError(null);
    setAdded(null);
    setFileName(file.name);
    setBusy(true);
    file.arrayBuffer().then(decode).then((content) => {
      setText(content);
      return organisersService.importMembers(eventId, committeeId, content, true);
    }).then((result) => {
      setBusy(false);
      if (result.error) {
        setError(organiserError(t, result).message);
        return;
      }
      setPreview(result.data);
    }, () => {
      setBusy(false);
      setError(t("The file couldn't be read as CSV."));
    });
  };

  const confirm = () => {
    setBusy(true);
    setError(null);
    organisersService.importMembers(eventId, committeeId, text, false).then((result) => {
      setBusy(false);
      if (result.error) {
        if (result.body && result.body.rows) setPreview(result.body);
        setError(organiserError(t, result).message);
        return;
      }
      setPreview(null);
      setText(null);
      setAdded(result.data.to_add);
      onImported();
    });
  };

  const columns = [
    ['name', t('Required.')],
    ['role', t('Required. A role with this name is created if there is none.')],
    ['email', t('Optional contact email. If someone has an account with this email, it is linked.')],
    ['show_email', t('Optional: yes to show the contact email publicly. No if empty.')],
    ['account_email', t('Optional: the email of their account, when it differs from the contact email.')],
    ['gender', t('Optional: female, male, other or prefer_not_to_say. Never shown publicly.')],
  ];

  return (
    <div className="rounded-lg border border-border p-3 space-y-3">
      <h4 className="font-semibold text-foreground text-sm">{t('Add several people from a CSV file')}</h4>
      <p className="text-sm text-foreground">
        {t('Save a spreadsheet as CSV, one person per row. The first row names the columns:')}
      </p>
      <dl className="text-sm space-y-1">
        {columns.map(([column, description]) => (
          <div key={column} className="flex gap-2 flex-wrap">
            <dt><code>{column}</code></dt>
            <dd className="text-muted-foreground min-w-0 flex-1 basis-48">{description}</dd>
          </div>
        ))}
      </dl>
      <p className="text-sm text-muted-foreground">
        {t('Other columns are ignored. People who are already organisers are matched by account, then by name, and their details are left as they are.')}
      </p>
      <p className="text-sm">
        <a href={TEMPLATE_HREF} download="organisers.csv" className="text-action font-semibold">
          {t('Download an empty template')}
        </a>
      </p>
      <div>
        <label htmlFor={inputId} className="block text-sm font-semibold text-foreground mb-1">{t('CSV file')}</label>
        <input id={inputId} type="file" accept=".csv,text/csv" disabled={busy} onChange={choose} className="text-sm" />
      </div>
      {busy && !preview && <p role="status" className="text-sm text-muted-foreground">{t('Reading the file...')}</p>}
      {added !== null && (
        <p role="status" className="text-sm text-foreground">{t('{{count}} person added', { count: added })}</p>
      )}
      {error && <ErrorBox>{error}</ErrorBox>}
      {preview && (
        <div className="space-y-3">
          <p className="text-sm text-foreground break-words">
            <span className="font-semibold">{fileName}</span>
            {': '}
            {[
              t('To add: {{count}}', { count: preview.to_add }),
              t('Skipped: {{count}}', { count: preview.skipped }),
              t('With errors: {{count}}', { count: preview.errors }),
            ].join(' · ')}
          </p>
          {preview.ignored_columns.length > 0 && (
            <p className="text-sm text-muted-foreground">
              {t('Ignored columns: {{columns}}', { columns: preview.ignored_columns.join(', ') })}
            </p>
          )}
          {preview.errors > 0 && (
            <p className="text-sm text-error">
              {t('Fix the rows with errors in the file, then choose it again. Nobody is added until every row is valid.')}
            </p>
          )}
          <ul className="space-y-2">
            {preview.rows.map((row) => (
              <li key={row.row_number} className="rounded-lg bg-surface-low p-2 text-sm">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-muted-foreground">{t('Row {{number}}', { number: row.row_number })}</span>
                  <span className="font-semibold text-foreground break-words min-w-0">{row.name || '-'}</span>
                  {row.role && <span className="text-foreground break-words min-w-0">{row.role}</span>}
                  {row.new_role && row.status !== 'error' && <Badge variant="secondary">{t('New role')}</Badge>}
                  {statusBadge(t, row)}
                </div>
                <div className={row.status === 'error' ? 'text-error' : 'text-muted-foreground'}>
                  <RowOutcome row={row} />
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="flex gap-2 flex-wrap">
        {preview && (
          <Button disabled={busy || preview.errors > 0 || preview.to_add === 0} onClick={confirm}>
            {t('Add {{count}} person', { count: preview.to_add })}
          </Button>
        )}
        <Button variant="outline" onClick={onClose}>{added !== null ? t('Close') : t('Cancel')}</Button>
      </div>
    </div>
  );
};

export default CommitteeCsvImport;
