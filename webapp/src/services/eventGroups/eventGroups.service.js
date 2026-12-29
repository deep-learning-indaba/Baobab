import axios from "axios";
import { authHeader } from "../base.service";

const baseUrl = process.env.REACT_APP_API_URL;

export const eventGroupService = {
  getGroups,
  createGroup,
  updateGroup,
  deleteGroup,
  reorderGroups,
  getOrganisationEvents,
  assignEvent,
  getCreators,
  addCreator,
  removeCreator
};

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
      statusCode: error.response && error.response.status
    }));
}

export function getGroups() {
  return request(axios.get(baseUrl + "/api/v1/event-groups", { headers: authHeader() }));
}

export function createGroup(name) {
  return request(axios.post(baseUrl + "/api/v1/event-groups", { name }, { headers: authHeader() }));
}

export function updateGroup(id, name) {
  return request(axios.put(baseUrl + `/api/v1/event-groups/${id}`, { name }, { headers: authHeader() }));
}

export function deleteGroup(id) {
  return request(axios.delete(baseUrl + `/api/v1/event-groups/${id}`, { headers: authHeader() }));
}

export function reorderGroups(orderedIds) {
  return request(
    axios.put(baseUrl + "/api/v1/event-groups/order", { ordered_ids: orderedIds }, { headers: authHeader() }));
}

export function getOrganisationEvents(language) {
  const lang = language || "en";
  return request(
    axios.get(baseUrl + `/api/v1/event-groups/events?language=${encodeURIComponent(lang)}`, { headers: authHeader() }));
}

export function assignEvent(eventId, groupId) {
  return request(
    axios.put(baseUrl + `/api/v1/event-groups/events/${eventId}`, { event_group_id: groupId }, { headers: authHeader() }));
}

export function getCreators(groupId) {
  return request(axios.get(baseUrl + `/api/v1/event-groups/${groupId}/creators`, { headers: authHeader() }));
}

export function addCreator(groupId, email) {
  return request(
    axios.post(baseUrl + `/api/v1/event-groups/${groupId}/creators`, { email }, { headers: authHeader() }));
}

export function removeCreator(groupId, userId) {
  return request(
    axios.delete(baseUrl + `/api/v1/event-groups/${groupId}/creators/${userId}`, { headers: authHeader() }));
}

// Name in `language`, falling back to the first non-empty name.
export function groupDisplayName(group, language) {
  const name = (group && group.name) || {};
  if (name[language]) return name[language];
  const first = Object.values(name).find(v => v);
  return first || "";
}
