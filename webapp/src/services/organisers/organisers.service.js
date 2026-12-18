import axios from "axios";
import { authHeader } from "../base.service";

const baseUrl = process.env.REACT_APP_API_URL;

export const organisersService = {
  getOrganisers,
  createCommittee,
  updateCommittee,
  deleteCommittee,
  reorderCommittees,
  createRole,
  updateRole,
  deleteRole,
  addMember,
  updateMember,
  removeMember,
  reorderMembers,
  importMembers,
  updateOrganiser,
  linkOrganiser,
  unlinkOrganiser,
  searchAccounts
};

// Resolves to {data, error, statusCode, body}. `body` is the parsed error response, whose `code`
// organiserErrors.js turns into a message.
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

export function getOrganisers(eventId) {
  return request(axios.get(`${eventUrl(eventId)}/organisers`, { headers: authHeader() }));
}

export function createCommittee(eventId, committee) {
  return request(axios.post(`${eventUrl(eventId)}/organiser-committees`, committee, { headers: authHeader() }));
}

export function updateCommittee(eventId, committeeId, committee) {
  return request(
    axios.put(`${eventUrl(eventId)}/organiser-committees/${committeeId}`, committee, { headers: authHeader() }));
}

export function deleteCommittee(eventId, committeeId) {
  return request(
    axios.delete(`${eventUrl(eventId)}/organiser-committees/${committeeId}`, { headers: authHeader() }));
}

export function reorderCommittees(eventId, parentId, orderedIds) {
  return request(
    axios.put(
      `${eventUrl(eventId)}/organiser-committees/order`,
      { parent_id: parentId, ordered_ids: orderedIds },
      { headers: authHeader() }));
}

export function createRole(eventId, name) {
  return request(axios.post(`${eventUrl(eventId)}/organiser-roles`, { name }, { headers: authHeader() }));
}

export function updateRole(eventId, roleId, name) {
  return request(axios.put(`${eventUrl(eventId)}/organiser-roles/${roleId}`, { name }, { headers: authHeader() }));
}

export function deleteRole(eventId, roleId) {
  return request(axios.delete(`${eventUrl(eventId)}/organiser-roles/${roleId}`, { headers: authHeader() }));
}

// body: {organiser_id, role_id} for an existing person, or {name, email?, role_id} for a new one.
export function addMember(eventId, committeeId, body) {
  return request(
    axios.post(
      `${eventUrl(eventId)}/organiser-committees/${committeeId}/members`,
      body,
      { headers: authHeader() }));
}

export function updateMember(eventId, membershipId, roleId) {
  return request(
    axios.put(
      `${eventUrl(eventId)}/organiser-memberships/${membershipId}`,
      { role_id: roleId },
      { headers: authHeader() }));
}

export function removeMember(eventId, membershipId) {
  return request(
    axios.delete(`${eventUrl(eventId)}/organiser-memberships/${membershipId}`, { headers: authHeader() }));
}

// With dryRun, only reports what each row of the CSV text would do.
export function importMembers(eventId, committeeId, csv, dryRun) {
  return request(
    axios.post(
      `${eventUrl(eventId)}/organiser-committees/${committeeId}/members/import`,
      { csv, dry_run: dryRun },
      { headers: authHeader() }));
}

export function reorderMembers(eventId, committeeId, orderedIds) {
  return request(
    axios.put(
      `${eventUrl(eventId)}/organiser-committees/${committeeId}/members/order`,
      { ordered_ids: orderedIds },
      { headers: authHeader() }));
}

// fields: any of {name, email, show_email, gender}; an absent key is unchanged, null clears.
// The account link is changed only through linkOrganiser and unlinkOrganiser.
export function updateOrganiser(eventId, organiserId, fields) {
  return request(axios.put(`${eventUrl(eventId)}/organisers/${organiserId}`, fields, { headers: authHeader() }));
}

export function linkOrganiser(eventId, organiserId, userId) {
  return updateOrganiser(eventId, organiserId, { user_id: userId });
}

export function unlinkOrganiser(eventId, organiserId) {
  return updateOrganiser(eventId, organiserId, { user_id: null });
}

export function searchAccounts(eventId, q) {
  return request(
    axios.get(
      `${eventUrl(eventId)}/organiser-account-search?q=${encodeURIComponent(q)}`,
      { headers: authHeader() }));
}
