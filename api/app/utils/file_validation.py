import re

from google.cloud.exceptions import NotFound

from app.utils import storage

FILE_ID_PATTERN = re.compile(r'^[0-9a-f]{32}$')


def validate_file_id(file_id, allowed_types):
    """Checks that `file_id` names an uploaded blob whose content type is in
    `allowed_types`. Returns None when it does, otherwise an error key."""
    if not isinstance(file_id, str) or not FILE_ID_PATTERN.match(file_id):
        return 'invalid_file_id'
    try:
        blob = storage.get_storage_bucket().blob(file_id)
        blob.reload()
    except NotFound:
        return 'file_not_found'
    if blob.content_type not in allowed_types:
        return 'invalid_file_type'
    return None
