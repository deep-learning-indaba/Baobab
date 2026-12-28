import React, { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import TranslatableFieldGroup from '../../formEditor/components/TranslatableFieldGroup';
import { fileService } from '../../../services/file/file.service';
import { getFileURL } from '../../../utils/files';
import { DOCUMENT_ACCEPT, DOCUMENT_TYPES } from '../sponsorConstants';

const inputClass = 'w-full px-3 py-2 border border-border rounded-md text-sm focus:outline-none focus:ring-2 focus:ring-ring';
const buttonClass = 'rounded-lg border border-border px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-surface-low cursor-pointer disabled:opacity-50';

let nextKey = 0;
// A key that identifies a row across reordering, so each row keeps its own field state.
export const newDocumentKey = () => `doc-${nextKey++}`;

/** Upload, view, replace and remove one document's file. */
const DocumentFileField = ({ id, doc, onChange }) => {
  const { t } = useTranslation();
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');

  const handleFile = (e) => {
    const file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    setUploadError('');
    setUploading(true);
    fileService.uploadFile(file).then((response) => {
      setUploading(false);
      if (response.fileId) onChange({ file_id: response.fileId, filename: file.name });
      else setUploadError(response.error || t('Upload failed.'));
    });
  };

  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-3">
        <input ref={inputRef} id={id} type="file" accept={DOCUMENT_ACCEPT}
          aria-label={t('File')} className="sr-only" onChange={handleFile} />
        {doc.file_id && (
          <a href={getFileURL(doc.file_id, 'inline')} target="_blank" rel="noopener noreferrer"
            className="text-xs text-action hover:underline break-all">
            {doc.filename || t('View file')}
          </a>
        )}
        <button type="button" disabled={uploading} className={buttonClass}
          onClick={() => inputRef.current.click()}>
          {uploading ? t('Uploading...') : doc.file_id ? t('Replace') : t('Upload')}
        </button>
        {doc.file_id && (
          <button type="button" disabled={uploading}
            className="text-xs text-action hover:underline cursor-pointer disabled:opacity-50"
            onClick={() => onChange({ file_id: null, filename: null })}>
            {t('Remove')}
          </button>
        )}
      </div>
      {uploadError && <span className="block text-xs text-error">{uploadError}</span>}
      {!doc.file_id && (
        <span className="block text-xs text-muted-foreground">
          {t('PDF, image, Word, PowerPoint or Excel file.')}
        </span>
      )}
    </div>
  );
};

/**
 * The sponsor's documents: title and description per language, a type, and either an uploaded file or
 * a link. Each document is {key, title, description, doc_type, source: 'file'|'link', file_id,
 * filename, url}. `errors` maps a row index to the message to show on that row.
 */
const SponsorDocumentsEditor = ({ documents, languages, onChange, errors }) => {
  const { t } = useTranslation();

  const setRow = (index, patch) => onChange(documents.map((d, i) => (i === index ? { ...d, ...patch } : d)));
  const removeRow = (index) => onChange(documents.filter((_, i) => i !== index));
  const moveRow = (index, offset) => {
    const rows = documents.slice();
    const [row] = rows.splice(index, 1);
    rows.splice(index + offset, 0, row);
    onChange(rows);
  };
  const addRow = () => onChange([...documents, {
    key: newDocumentKey(), title: {}, description: {}, doc_type: 'brochure', source: 'file',
    file_id: null, filename: null, url: '',
  }]);

  return (
    <div className="space-y-4">
      {documents.map((doc, index) => (
        <div key={doc.key} className="rounded-xl border border-border p-4 space-y-3">
          <TranslatableFieldGroup
            label={t('Title')}
            values={doc.title}
            languages={languages}
            required
            onChange={(code, value) => setRow(index, { title: { ...doc.title, [code]: value } })}
          />
          <TranslatableFieldGroup
            label={t('Description (optional)')}
            values={doc.description}
            languages={languages}
            multiline
            onChange={(code, value) => setRow(index, { description: { ...doc.description, [code]: value } })}
          />
          <div className="flex flex-wrap items-center gap-4">
            <label className="text-sm font-semibold text-foreground/90">
              {t('Type')}
              <select
                className="ml-2 px-3 py-2 border border-border rounded-md text-sm font-normal bg-white"
                value={doc.doc_type}
                onChange={(e) => setRow(index, { doc_type: e.target.value })}
              >
                {DOCUMENT_TYPES.map((d) => <option key={d.value} value={d.value}>{t(d.label)}</option>)}
              </select>
            </label>
            <fieldset className="flex items-center gap-3 text-sm">
              <legend className="sr-only">{t('Document source')}</legend>
              <label className="flex items-center gap-1">
                <input type="radio" name={`${doc.key}-source`} checked={doc.source === 'file'}
                  onChange={() => setRow(index, { source: 'file' })} />
                {t('File')}
              </label>
              <label className="flex items-center gap-1">
                <input type="radio" name={`${doc.key}-source`} checked={doc.source === 'link'}
                  onChange={() => setRow(index, { source: 'link' })} />
                {t('Link')}
              </label>
            </fieldset>
          </div>
          {doc.source === 'file' ? (
            <DocumentFileField id={`${doc.key}-file`} doc={doc} onChange={(patch) => setRow(index, patch)} />
          ) : (
            <input
              type="url"
              aria-label={t('URL')}
              className={inputClass}
              value={doc.url}
              placeholder="https://"
              onChange={(e) => setRow(index, { url: e.target.value })}
            />
          )}
          {errors && errors[index] && <span role="alert" className="block text-xs text-error">{errors[index]}</span>}
          <div className="flex items-center gap-3">
            <button type="button" className={buttonClass} disabled={index === 0}
              aria-label={t('Move up')} onClick={() => moveRow(index, -1)}>
              <i className="fas fa-arrow-up" aria-hidden="true" />
            </button>
            <button type="button" className={buttonClass} disabled={index === documents.length - 1}
              aria-label={t('Move down')} onClick={() => moveRow(index, 1)}>
              <i className="fas fa-arrow-down" aria-hidden="true" />
            </button>
            <button type="button" className="text-xs text-action hover:underline cursor-pointer"
              onClick={() => removeRow(index)}>
              {t('Remove')}
            </button>
          </div>
        </div>
      ))}
      <button type="button" onClick={addRow} className={buttonClass}>{t('Add document')}</button>
    </div>
  );
};

export default SponsorDocumentsEditor;
