import axios from "axios";
import { authHeader } from "../base.service";

const baseUrl = process.env.REACT_APP_API_URL;

export const sponsorsService = {
  list,
  get,
  create,
  update,
  remove,
  listCategories,
  createCategory
};

// Resolves to {data, error, statusCode, body}. `error` is the server's message and `body` the parsed
// error response, whose `code`, `reason`, `field` and `index` say which input is at fault.
function request(promise) {
  return promise
    .then(response => ({
      data: response.data,
      error: "",
      statusCode: response.status
    }))
    .catch(error => ({
      data: null,
      error:
        error.response && error.response.data && error.response.data.message
          ? error.response.data.message
          : error.message,
      statusCode: error.response && error.response.status,
      body: (error.response && error.response.data) || null
    }));
}

const eventUrl = eventId => `${baseUrl}/api/v1/events/${eventId}`;

export function list(eventId, { includeDrafts, language } = {}) {
  const params = {};
  if (includeDrafts) params.include_drafts = true;
  if (language) params.language = language;
  return request(axios.get(`${eventUrl(eventId)}/sponsors`, { headers: authHeader(), params }));
}

// With edit, the translatable fields come back as {language: text} objects, as the editor needs them.
export function get(id, { edit, language } = {}) {
  const params = {};
  if (edit) params.edit = true;
  if (language) params.language = language;
  return request(axios.get(`${baseUrl}/api/v1/sponsors/${id}`, { headers: authHeader(), params }));
}

export function create(eventId, body) {
  return request(axios.post(`${eventUrl(eventId)}/sponsors`, body, { headers: authHeader() }));
}

export function update(id, body) {
  return request(axios.put(`${baseUrl}/api/v1/sponsors/${id}`, body, { headers: authHeader() }));
}

export function remove(id) {
  return request(axios.delete(`${baseUrl}/api/v1/sponsors/${id}`, { headers: authHeader() }));
}

export function listCategories(eventId, { language } = {}) {
  const params = language ? { language } : {};
  return request(axios.get(`${eventUrl(eventId)}/sponsor-categories`, { headers: authHeader(), params }));
}

// name: {language: text}, with the event's primary language required.
export function createCategory(eventId, name) {
  return request(axios.post(`${eventUrl(eventId)}/sponsor-categories`, { name }, { headers: authHeader() }));
}
