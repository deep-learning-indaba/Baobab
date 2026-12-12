import React, { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { fileService } from '../../../services/file/file.service';
import { getFileURL } from '../../../utils/files';

const ACCEPTED_TYPES = ['application/pdf', 'image/png', 'image/jpeg', 'image/webp', 'image/gif'];

/** Upload, view, replace and remove the event's venue map (PDF or image). */
const VenueMapField = ({ value, onChange }) => {
  const { t } = useTranslation();
  const inputRef = useRef(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');

  const handleFile = (e) => {
    const file = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!file) return;
    if (!ACCEPTED_TYPES.includes(file.type)) {
      setUploadError(t('Only PDF or image files can be uploaded here.'));
      return;
    }
    setUploadError('');
    setUploading(true);
    fileService.uploadFile(file).then((response) => {
      setUploading(false);
      if (response.fileId) onChange(response.fileId);
      else setUploadError(response.error || t('Upload failed.'));
    });
  };

  const buttonClass = 'rounded-lg border border-border px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-surface-low cursor-pointer disabled:opacity-50';

  return (
    <div className="text-sm space-y-2">
      <span id="venue_map-label" className="block text-sm font-semibold text-foreground/90">{t('Venue Map')}</span>
      <div className="flex flex-wrap items-center gap-3">
        <input
          ref={inputRef}
          id="venue_map"
          type="file"
          accept={ACCEPTED_TYPES.join(',')}
          aria-labelledby="venue_map-label"
          className="sr-only"
          onChange={handleFile}
        />
        {value && (
          <a href={getFileURL(value, 'inline')} target="_blank" rel="noopener noreferrer"
            className="text-xs text-action hover:underline">
            {t('View current map')}
          </a>
        )}
        <button type="button" disabled={uploading} className={buttonClass}
          onClick={() => inputRef.current.click()}>
          {uploading ? t('Uploading…') : value ? t('Replace') : t('Upload venue map')}
        </button>
        {value && (
          <button type="button" disabled={uploading} className="text-xs text-action hover:underline cursor-pointer disabled:opacity-50"
            onClick={() => onChange(null)}>
            {t('Remove')}
          </button>
        )}
      </div>
      {uploadError && <span className="block text-xs text-error">{uploadError}</span>}
      {!value && <span className="block text-xs text-muted-foreground">{t('PDF or image (PNG, JPEG, WebP, GIF).')}</span>}
    </div>
  );
};

export default VenueMapField;
