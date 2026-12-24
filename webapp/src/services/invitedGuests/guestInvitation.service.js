import axios from "axios";

const baseUrl = process.env.REACT_APP_API_URL;

export const guestInvitationService = {
  get,
  accept,
  reject
};

function get(token, language) {
  const params = { token };
  if (language) params.language = language;
  return axios
    .get(baseUrl + "/api/v1/guest-invitation", { params })
    .then(response => ({ data: response.data, error: null }))
    .catch(error => ({
      data: null,
      error: error.response ? error.response.status : -1
    }));
}

function accept(token, fields) {
  return axios
    .post(baseUrl + "/api/v1/guest-invitation/accept", { token, ...fields })
    .then(response => {
      const result = response.data;
      // Store the login the same way userService.login does.
      if (result && result.login) {
        localStorage.setItem("user", JSON.stringify(result.login));
      }
      return { data: result, error: null };
    })
    .catch(error => ({
      data: null,
      error: error.response ? error.response.status : -1,
      message: error.response && error.response.data ? error.response.data.message : null
    }));
}

function reject(token, { note, declineOffer }) {
  return axios
    .post(baseUrl + "/api/v1/guest-invitation/reject", {
      token,
      note: note || undefined,
      decline_offer: !!declineOffer
    })
    .then(response => ({ data: response.data, error: null }))
    .catch(error => ({
      data: null,
      error: error.response ? error.response.status : -1
    }));
}
