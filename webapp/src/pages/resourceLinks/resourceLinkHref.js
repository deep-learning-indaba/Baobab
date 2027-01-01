import { getFileURL } from '../../utils/files';

/** Where a resource link goes: its web address, or the uploaded file opened inline. */
export function resourceLinkHref(link) {
  if (link.url) return link.url;
  return getFileURL(link.file_id, 'inline', link.file_name || undefined);
}
