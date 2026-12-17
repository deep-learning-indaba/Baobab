import axios from "axios";
import { authHeader, extractErrorMessage } from '../base.service';

const baseUrl = process.env.REACT_APP_API_URL;

export const formResponseService = {
    createResponse,
    updateResponse,
    getResponse,
    getResponses,
    submitResponse,
    withdrawResponse,
    getResponseListAdmin,
    getResponseDetailAdmin,
    deleteResponseAdmin,
    deleteTestResponses,
    adminUpdateResponseStatus,
    tagFormResponse,
    removeFormResponseTag,
    getResponseReviews,
    assignResponseReviewer,
    removeResponseReviewer,
    exportResponsesCsv,
    exportResponsesToGoogleSheets,
    getResponseStats,
    getFormResponsesSummary
}

/**
 * Every form in an event with its response counts. Readable by event admins
 * and form-viewers.
 * @param {number} eventId
 * @param {string} language
 * @returns {Promise} { forms, error, statusCode }
 */
function getFormResponsesSummary(eventId, language) {
    const params = new URLSearchParams({ event_id: eventId });
    if (language) params.append('language', language);
    return axios.get(baseUrl + `/api/v1/form-responses-summary?${params.toString()}`, {
        headers: authHeader()
    })
    .then(function(response) {
        return { forms: response.data.forms, error: '', statusCode: response.status };
    })
    .catch(function(error) {
        return { forms: [], error: extractErrorMessage(error), statusCode: error.response && error.response.status };
    });
}

/**
 * Form-level response stats (counts, submission rate, completion time).
 * @param {number} eventId
 * @param {number} formId
 * @returns {Promise} { stats, error, statusCode }
 */
function getResponseStats(eventId, formId) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.get(baseUrl + `/api/v1/forms/${formId}/responses/stats?${params.toString()}`, {
        headers: authHeader()
    })
    .then(function(response) {
        return { stats: response.data, error: '', statusCode: response.status };
    })
    .catch(function(error) {
        return { stats: null, error: extractErrorMessage(error), statusCode: error.response && error.response.status };
    });
}

function _exportParams(eventId, filters) {
    const params = new URLSearchParams();
    params.append('event_id', eventId);
    if (filters.is_submitted !== undefined && filters.is_submitted !== '') params.append('is_submitted', filters.is_submitted);
    if (filters.is_withdrawn !== undefined && filters.is_withdrawn !== '') params.append('is_withdrawn', filters.is_withdrawn);
    if (filters.email) params.append('email', filters.email);
    if (filters.name) params.append('name', filters.name);
    return params;
}

// responseType 'blob' means an error JSON body arrives as a Blob, not parsed data.
async function _extractBlobErrorMessage(error) {
    if (error.response && error.response.data instanceof Blob) {
        try {
            const text = await error.response.data.text();
            const data = JSON.parse(text);
            return data.message || data.error;
        } catch (e) {
            // not JSON - fall through
        }
    }
    return extractErrorMessage(error);
}

/**
 * Export all questions/answers for a form's responses as a CSV file.
 * @param {number} eventId
 * @param {number} formId
 * @param {object} filters - { is_submitted, is_withdrawn, email, name }
 * @returns {Promise} { blob, filename, error, statusCode }
 */
function exportResponsesCsv(eventId, formId, filters = {}) {
    const params = _exportParams(eventId, filters);
    params.append('format', 'csv');

    return axios.get(baseUrl + `/api/v1/forms/${formId}/responses/export?${params.toString()}`, {
        headers: authHeader(),
        responseType: 'blob'
    })
    .then(function(response) {
        const disposition = response.headers['content-disposition'] || '';
        const match = disposition.match(/filename="?([^";]+)"?/);
        return {
            blob: response.data,
            filename: match ? match[1] : 'responses.csv',
            error: '',
            statusCode: response.status
        };
    })
    .catch(async function(error) {
        return {
            blob: null,
            filename: null,
            error: await _extractBlobErrorMessage(error),
            statusCode: error.response && error.response.status
        };
    });
}

/**
 * Export all questions/answers for a form's responses to a new Google
 * Sheet, shared with the requesting admin.
 * @param {number} eventId
 * @param {number} formId
 * @param {object} filters - { is_submitted, is_withdrawn, email, name }
 * @returns {Promise} { url, error, statusCode }
 */
function exportResponsesToGoogleSheets(eventId, formId, filters = {}) {
    const params = _exportParams(eventId, filters);
    params.append('format', 'sheets');

    return axios.get(baseUrl + `/api/v1/forms/${formId}/responses/export?${params.toString()}`, {
        headers: authHeader()
    })
    .then(function(response) {
        return { url: response.data.url, error: '', statusCode: response.status };
    })
    .catch(function(error) {
        return { url: null, error: extractErrorMessage(error), statusCode: error.response && error.response.status };
    });
}

/**
 * Create a new form response
 * @param {number} formId - The form ID
 * @param {object} data - Response data { language, answers: [{question_id, value}] }
 * @returns {Promise} Response with response object or error
 */
function createResponse(formId, data) {
    return axios.post(baseUrl + `/api/v1/forms/${formId}/response`, data, {
        headers: authHeader()
    })
    .then(function(response) {
        return {
            response: response.data,
            error: "",
            statusCode: response.status
        };
    })
    .catch(function(error) {
        return {
            response: null,
            error: extractErrorMessage(error),
            statusCode: error.response && error.response.status,
            responseId: error.response && error.response.data && error.response.data.response_id
        };
    });
}

/**
 * Update an existing form response
 * @param {number} formId - The form ID
 * @param {number} responseId - The response ID
 * @param {object} data - Response data { answers: [{question_id, value}] }
 * @returns {Promise} Response with updated response object or error
 */
function updateResponse(formId, responseId, data) {
    const payload = {
        ...data,
        response_id: responseId
    };
    
    return axios.put(baseUrl + `/api/v1/forms/${formId}/response`, payload, {
        headers: authHeader()
    })
    .then(function(response) {
        return {
            response: response.data,
            error: "",
            statusCode: response.status
        };
    })
    .catch(function(error) {
        return {
            response: null,
            error: extractErrorMessage(error),
            statusCode: error.response && error.response.status
        };
    });
}

/**
 * Get user's response(s) for a form
 * @param {number} formId - The form ID
 * @returns {Promise} Response with response object(s) or error
 */
function getResponse(formId) {
    return axios.get(baseUrl + `/api/v1/forms/${formId}/response`, {
        headers: authHeader()
    })
    .then(function(response) {
        // Backend returns either single response or {responses: [...]}
        if (response.data.responses) {
            // Multiple responses mode
            return {
                responses: response.data.responses,
                response: response.data.responses.length > 0 ? response.data.responses[0] : null,
                multiple: true,
                error: "",
                statusCode: response.status
            };
        } else {
            // Single response mode
            return {
                response: response.data,
                responses: [response.data],
                multiple: false,
                error: "",
                statusCode: response.status
            };
        }
    })
    .catch(function(error) {
        return {
            response: null,
            responses: [],
            multiple: false,
            error: extractErrorMessage(error),
            statusCode: error.response && error.response.status
        };
    });
}

/**
 * Get all responses for a form (when multiple_responses is true)
 * Same as getResponse but explicitly returns array
 * @param {number} formId - The form ID
 * @returns {Promise} Response with responses array or error
 */
function getResponses(formId) {
    return getResponse(formId).then(result => {
        return {
            responses: result.responses || [],
            error: result.error,
            statusCode: result.statusCode
        };
    });
}

/**
 * Submit a form response
 * @param {number} formId - The form ID
 * @param {number} responseId - The response ID
 * @returns {Promise} Response with submitted response object or error
 */
function submitResponse(formId, responseId) {
    return axios.post(baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/submit`, {}, {
        headers: authHeader()
    })
    .then(function(response) {
        return {
            response: response.data,
            error: "",
            statusCode: response.status
        };
    })
    .catch(function(error) {
        // Extract validation errors if present
        let validationErrors = null;
        if (error.response && error.response.data && error.response.data.details) {
            validationErrors = error.response.data.details;
        }
        
        return {
            response: null,
            error: extractErrorMessage(error),
            statusCode: error.response && error.response.status,
            validationErrors: validationErrors
        };
    });
}

/**
 * Withdraw a submitted form response
 * @param {number} formId - The form ID
 * @param {number} responseId - The response ID
 * @returns {Promise} Response with withdrawn response object or error
 */
function withdrawResponse(formId, responseId) {
    return axios.post(baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/withdraw`, {}, {
        headers: authHeader()
    })
    .then(function(response) {
        return {
            response: response.data,
            error: "",
            statusCode: response.status
        };
    })
    .catch(function(error) {
        return {
            response: null,
            error: extractErrorMessage(error),
            statusCode: error.response && error.response.status
        };
    });
}

/**
 * Get paginated list of all responses for a form (admin only)
 * @param {number} eventId - The event ID
 * @param {number} formId - The form ID
 * @param {object} filters - Filters { page, per_page, is_submitted, is_withdrawn, user_id, email, name }
 * @returns {Promise} Response with paginated responses or error
 */
function getResponseListAdmin(eventId, formId, filters = {}) {
    const params = new URLSearchParams();
    params.append('event_id', eventId);
    
    if (filters.page) params.append('page', filters.page);
    if (filters.per_page) params.append('per_page', filters.per_page);
    if (filters.is_submitted !== undefined) params.append('is_submitted', filters.is_submitted);
    if (filters.is_withdrawn !== undefined) params.append('is_withdrawn', filters.is_withdrawn);
    if (filters.user_id) params.append('user_id', filters.user_id);
    if (filters.email) params.append('email', filters.email);
    if (filters.name) params.append('name', filters.name);
    if (filters.is_test) params.append('is_test', filters.is_test);
    
    return axios.get(baseUrl + `/api/v1/forms/${formId}/responses/admin?${params.toString()}`, {
        headers: authHeader()
    })
    .then(function(response) {
        return {
            data: response.data,
            error: "",
            statusCode: response.status
        };
    })
    .catch(function(error) {
        return {
            data: null,
            error: extractErrorMessage(error),
            statusCode: error.response && error.response.status
        };
    });
}

/**
 * Permanently delete a response (event admin only). The respondent is emailed.
 * Test responses are deleted without an email, which `isTest` reports.
 * @returns {Promise} { emailSent, isTest, error, statusCode }
 */
function deleteResponseAdmin(eventId, formId, responseId) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.delete(baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/admin?${params.toString()}`, {
        headers: authHeader()
    })
    .then(r => ({ emailSent: r.data.email_sent, isTest: !!r.data.is_test, error: '', statusCode: r.status }))
    .catch(e => ({ emailSent: false, isTest: false, error: extractErrorMessage(e), statusCode: e.response && e.response.status }));
}

/**
 * Delete every test response of a form, and the reviews of them (event admin
 * only). No emails are sent.
 * @returns {Promise} { deleted, error, statusCode }
 */
function deleteTestResponses(eventId, formId) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.delete(baseUrl + `/api/v1/forms/${formId}/test-responses?${params.toString()}`, {
        headers: authHeader()
    })
    .then(r => ({ deleted: r.data.deleted, error: '', statusCode: r.status }))
    .catch(e => ({ deleted: 0, error: extractErrorMessage(e), statusCode: e.response && e.response.status }));
}

/**
 * Get detailed response including answers and linked response (admin only)
 * @param {number} eventId - The event ID
 * @param {number} formId - The form ID
 * @param {number} responseId - The response ID
 * @returns {Promise} Response with detailed response object or error
 */
function getResponseDetailAdmin(eventId, formId, responseId) {
    const params = new URLSearchParams();
    params.append('event_id', eventId);
    
    return axios.get(baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/admin?${params.toString()}`, {
        headers: authHeader()
    })
    .then(function(response) {
        return {
            response: response.data,
            error: "",
            statusCode: response.status
        };
    })
    .catch(function(error) {
        return {
            response: null,
            error: extractErrorMessage(error),
            statusCode: error.response && error.response.status
        };
    });
}

function adminUpdateResponseStatus(formId, responseId, eventId, statusPatch) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.patch(
        baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/admin-status?${params}`,
        statusPatch,
        { headers: authHeader() }
    )
    .then(r => ({ response: r.data, error: '', statusCode: r.status }))
    .catch(e => ({ response: null, error: extractErrorMessage(e), statusCode: e.response && e.response.status }));
}

function tagFormResponse(formId, responseId, eventId, tagId) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.post(
        baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/tags?${params}`,
        { tag_id: tagId },
        { headers: authHeader() }
    )
    .then(r => ({ tag: r.data, error: '', statusCode: r.status }))
    .catch(e => ({ tag: null, error: extractErrorMessage(e), statusCode: e.response && e.response.status }));
}

function removeFormResponseTag(formId, responseId, eventId, tagId) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.delete(
        baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/tags?${params}`,
        { headers: authHeader(), data: { tag_id: tagId } }
    )
    .then(r => ({ error: '', statusCode: r.status }))
    .catch(e => ({ error: extractErrorMessage(e), statusCode: e.response && e.response.status }));
}

function getResponseReviews(formId, responseId, eventId) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.get(
        baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/reviews?${params}`,
        { headers: authHeader() }
    )
    .then(r => ({ reviews: r.data, error: '', statusCode: r.status }))
    .catch(e => ({ reviews: [], error: extractErrorMessage(e), statusCode: e.response && e.response.status }));
}

function assignResponseReviewer(formId, responseId, eventId, reviewerEmail, test = false) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.post(
        baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/reviews?${params}`,
        { reviewer_email: reviewerEmail, test: !!test },
        { headers: authHeader() }
    )
    .then(r => ({ reviewer: r.data, error: '', statusCode: r.status }))
    .catch(e => ({ reviewer: null, error: extractErrorMessage(e), statusCode: e.response && e.response.status }));
}

function removeResponseReviewer(formId, responseId, eventId, reviewerUserId, isTest = false) {
    const params = new URLSearchParams({ event_id: eventId });
    return axios.delete(
        baseUrl + `/api/v1/forms/${formId}/responses/${responseId}/reviews?${params}`,
        { headers: authHeader(), data: { reviewer_user_id: reviewerUserId, is_test: !!isTest } }
    )
    .then(r => ({ error: '', statusCode: r.status }))
    .catch(e => ({ error: extractErrorMessage(e), statusCode: e.response && e.response.status }));
}
