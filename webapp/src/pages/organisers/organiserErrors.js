// Messages for the error codes the organisers API sends. A code with no message here falls back
// to the API's own (English) message.

// One @ with text on both sides and no spaces: the same rule the API applies.
export const isValidEmail = (value) => value.length <= 255 && /^[^\s@]+@[^\s@]+$/.test(value);

// Codes whose message is about one input, named by the error's `field`.
const FIELD_CODES = ['required', 'too_long', 'invalid_email', 'invalid_yes_no', 'invalid_gender'];

export const codeMessage = (t, error) => {
  const { code, field } = error;
  switch (code) {
    case 'required':
      if (field === 'name') return t('A name is required.');
      if (field === 'role') return t('A role is required.');
      return t('This field is required.');
    case 'too_long':
      if (field === 'name') return t('The name can be at most {{max}} characters.', { max: error.max });
      if (field === 'role') return t('The role can be at most {{max}} characters.', { max: error.max });
      if (field === 'heading') return t('The heading can be at most {{max}} characters.', { max: error.max });
      return null;
    case 'invalid_email': return t('Enter a valid email address, like name@example.org.');
    case 'invalid_yes_no': return t('Use yes or no, or leave it empty.');
    case 'invalid_gender': return t('Use female, male, other or prefer_not_to_say, or leave it empty.');
    case 'ambiguous_name':
      return t('More than one organiser on this event has this name. Add this person by hand instead.');
    case 'own_parent': return t("A committee can't be its own parent.");
    case 'parent_not_found': return t('That parent committee no longer exists. Reload the page.');
    case 'nesting_too_deep': return t('Committees can only be nested one level deep.');
    case 'subcommittees_cannot_nest': return t("A committee with sub-committees can't go under another committee.");
    case 'list_changed': return t('The list changed; please try again.');
    case 'committee_not_found': return t('That committee no longer exists. Reload the page.');
    case 'role_not_found': return t('That role no longer exists. Reload the page.');
    case 'organiser_not_found': return t('That person is no longer an organiser. Reload the page.');
    case 'membership_not_found': return t('That person is no longer on this committee. Reload the page.');
    case 'already_member': return t('They are already on this committee.');
    case 'role_in_use': return t('Someone still has this role. Change their role first.');
    case 'committee_has_subcommittees': return t('Move or delete its sub-committees first.');
    case 'account_already_linked':
      return t('That account is already linked to {{name}} on this event.', { name: error.name });
    case 'account_not_eligible':
      return t("That account can't be linked. It must be active and have a verified email.");
    case 'search_too_short': return t('Type at least {{min}} characters.', { min: error.min });
    case 'csv_empty': return t('The file has no people in it.');
    case 'csv_missing_columns':
      return t('The first row must name the columns, including: {{columns}}.', { columns: error.columns });
    case 'csv_duplicate_columns':
      return t('These columns appear more than once: {{columns}}.', { columns: error.columns });
    case 'csv_too_many_rows': return t('The file can have at most {{max}} people.', { max: error.max });
    case 'csv_too_large': return t('The file is too large.');
    case 'csv_unreadable': return t("The file couldn't be read as CSV.");
    case 'csv_has_errors': return t('Some rows have errors, so nobody was added.');
    default: return null;
  }
};

/**
 * A failed request from the organisers service as {message, field, language}: a translated message,
 * and the input it is about, if any. `language` names which language's input, for fields that have
 * one per language.
 */
export const organiserError = (t, result) => {
  const status = result.statusCode;
  const none = { field: null, language: null };
  if (!status || status >= 500) return { ...none, message: t('Something went wrong. Please try again.') };
  if (status === 401 || status === 403) return { ...none, message: t("You don't have permission to do this.") };
  const body = result.body || {};
  const message = body.code ? codeMessage(t, body) : null;
  if (message && FIELD_CODES.includes(body.code)) {
    return { message, field: body.field || null, language: body.language || null };
  }
  return { ...none, message: message || body.message || t('Something went wrong. Please try again.') };
};
