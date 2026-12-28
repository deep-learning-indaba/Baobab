// Tiers in directory order. `label` is an i18n key, passed through t() where shown.
export const SPONSOR_TIERS = [
  { value: 'platinum', label: 'Platinum' },
  { value: 'gold', label: 'Gold' },
  { value: 'silver', label: 'Silver' },
  { value: 'community', label: 'Community' },
];

export const SOCIAL_PLATFORMS = [
  { value: 'linkedin', label: 'LinkedIn', icon: 'fab fa-linkedin' },
  { value: 'x', label: 'X', icon: 'fab fa-x-twitter' },
  { value: 'facebook', label: 'Facebook', icon: 'fab fa-facebook' },
  { value: 'instagram', label: 'Instagram', icon: 'fab fa-instagram' },
  { value: 'youtube', label: 'YouTube', icon: 'fab fa-youtube' },
  { value: 'github', label: 'GitHub', icon: 'fab fa-github' },
  { value: 'other', label: 'Other', icon: 'fas fa-link' },
];

export const DOCUMENT_TYPES = [
  { value: 'brochure', label: 'Brochure', icon: 'fas fa-file-alt' },
  { value: 'presentation', label: 'Presentation', icon: 'fas fa-chalkboard' },
  { value: 'video', label: 'Video', icon: 'fas fa-video' },
  { value: 'job_posting', label: 'Job posting', icon: 'fas fa-briefcase' },
  { value: 'other', label: 'Other', icon: 'fas fa-file' },
];

export const tierLabel = (t, tier) => {
  const found = SPONSOR_TIERS.find((x) => x.value === tier);
  return found ? t(found.label) : tier;
};

export const platformInfo = (platform) => (
  SOCIAL_PLATFORMS.find((x) => x.value === platform) || SOCIAL_PLATFORMS[SOCIAL_PLATFORMS.length - 1]);

export const documentTypeInfo = (docType) => (
  DOCUMENT_TYPES.find((x) => x.value === docType) || DOCUMENT_TYPES[DOCUMENT_TYPES.length - 1]);

// File types the server accepts for each kind of upload.
export const IMAGE_ACCEPT = 'image/png,image/jpeg,image/webp,image/gif';
export const DOCUMENT_ACCEPT = [
  'application/pdf',
  IMAGE_ACCEPT,
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
].join(',');

// The reason keys the server gives with a 'sponsor_invalid' or 'sponsor_invalid_file' error.
const reasonMessage = (t, reason, max) => {
  switch (reason) {
    case 'required': return t('This field is required.');
    case 'too_long': return t('This text is too long (at most {{max}} characters).', { max });
    case 'invalid_url': return t('Enter a web address starting with http:// or https://.');
    case 'invalid_choice': return t('Choose one of the available options.');
    case 'too_many': return t('There are too many items here (at most {{max}}).', { max });
    case 'file_or_url': return t('Give either an uploaded file or a link.');
    case 'invalid_file_id':
    case 'file_not_found': return t('The uploaded file could not be found. Upload it again.');
    case 'invalid_file_type': return t('This type of file is not allowed here.');
    default: return null;
  }
};

/**
 * Turns an error response body from the sponsors API into {field, index, message} for the form.
 * `index` is set for an item of the social links or documents. The message is translated when the
 * reason is known, else it is the server's own.
 */
export const sponsorFormError = (t, result) => {
  const body = (result && result.body) || {};
  const message = (body.code === 'sponsor_invalid' || body.code === 'sponsor_invalid_file')
    ? reasonMessage(t, body.reason, body.max) : null;
  if (body.code === 'sponsor_category_invalid') {
    return { field: 'category_ids', index: null, message: t('Choose categories that exist for this event.') };
  }
  if (body.code === 'sponsor_field_forbidden') {
    return { field: null, index: null, message: t('Sponsor representatives cannot change this field.') };
  }
  return {
    field: body.field || null,
    index: body.index === undefined ? null : body.index,
    message: message || (result && result.error) || t('Something went wrong. Please try again.'),
  };
};
