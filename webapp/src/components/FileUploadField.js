import React, { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { fileService } from '../services/file/file.service';
import { getFileURL } from '../utils/files';

/**
 * Upload, view, replace and remove a single file.
 * `onChange(fileId, fileName)` is called with (null, null) on Remove.
 */
const FileUploadField = ({ id, label, value, fileName, accept, hint, typeError, onChange }) => {
  const { t } = useTranslation();
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');

  const handleFile = (e) => {
    const file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    if (!accept.includes(file.type)) {
      setUploadError(typeError);
      return;
    }
    setUploadError('');
    setUploading(true);
    fileService.uploadFile(file).then((response) => {
      setUploading(false);
      if (response.fileId) onChange(response.fileId, file.name);
      else setUploadError(response.error || t('Upload failed.'));
    });
  };

  const buttonClass = 'rounded-lg border border-border px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-surface-low cursor-pointer disabled:opacity-50';

  return (
    <div className="text-sm space-y-2">
      <span id={`${id}-label`} className="block text-sm font-semibold text-foreground/90">{label}</span>
      <div className="flex flex-wrap items-center gap-3">
        <input
          ref={inputRef}
          id={id}
          type="file"
          accept={accept.join(',')}
          aria-labelledby={`${id}-label`}
          className="sr-only"
          onChange={handleFile}
        />
        {value && (
          <a href={getFileURL(value, 'inline', fileName || undefined)} target="_blank" rel="noopener noreferrer"
            className="text-xs text-action hover:underline break-all">
            {fileName || t('View current file')}
          </a>
        )}
        <button type="button" disabled={uploading} className={buttonClass}
          onClick={() => inputRef.current.click()}>
          {uploading ? t('Uploading…') : value ? t('Replace') : t('Upload file')}
        </button>
        {value && (
          <button type="button" disabled={uploading} className="text-xs text-action hover:underline cursor-pointer disabled:opacity-50"
            onClick={() => onChange(null, null)}>
            {t('Remove')}
          </button>
        )}
      </div>
      {uploadError && <span className="block text-xs text-error">{uploadError}</span>}
      {!value && hint && <span className="block text-xs text-muted-foreground">{hint}</span>}
    </div>
  );
};

export default FileUploadField;
