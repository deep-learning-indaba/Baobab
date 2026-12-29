import axios from "axios";
import { authHeader, extractErrorMessage } from "../base.service";

const baseUrl = process.env.REACT_APP_API_URL;

export const reviewService = {
  getReviewForm,
  getReviewResponse,
  submit,
  getReviewAssignments,
  assignReviews,
  removeReviews,
  getReviewSummary,
  getReviewHistory,
  getReviewList,
  getResponseReview,
  getResponseReviewAdmin,
  assignResponsesToReviewer,
  deleteResponseReviewer,
  getReviewDetails,
  getReviewSummaryList,
  getReviewStage,
  getReviewFormDetails,
  updateReviewForm,
  createReviewForm,
  addReviewerTag,
  deleteReviewerTag,
  getFormReviewAssignments,
  assignFormReviews,
  removeFormReviews,
  getFormReviewSummary,
  addFormResponseTag,
  deleteFormResponseTag,
  getAssignedReviews,
  getAssignedReview,
  getMyReviewHistory,
  getReviewDashboard,
  getReviewDashboardApplications,
  getReviewDashboardReviews,
  getReviewStages,
  setActiveReviewStage
};

function getReviewForm(eventId, skip) {
  return axios
    .get(baseUrl + "/api/v1/review?event_id=" + eventId + "&skip=" + skip, {
      headers: authHeader()
    })
    .then(function(response) {
      return {
        form: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        form: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function getReviewResponse(id) {
  return axios
    .get(baseUrl + "/api/v1/reviewresponse?id=" + id, {
      headers: authHeader()
    })
    .then(function(response) {
      return {
        form: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        form: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function getResponseReview(responseId, eventId) {
  return axios
    .get(baseUrl + `/api/v1/responsereview?response_id=${responseId}&event_id=${eventId}`, {
      headers: authHeader()
    })
    .then(function(response) {
      return {
        form: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        form: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function getResponseReviewAdmin(responseId, eventId) {
  return axios
    .get(baseUrl + `/api/v1/responsereview-admin?response_id=${responseId}&event_id=${eventId}`, {
      headers: authHeader()
    })
    .then(function(response) {
      return {
        form: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        form: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function submit(responseId, reviewFormId, scores, shouldUpdate, isSubmitted) {
  let review = {
    response_id: responseId,
    review_form_id: reviewFormId,
    scores: scores,
    is_submitted: isSubmitted
  };

  const promise = shouldUpdate 
      ? axios.put(baseUrl + "/api/v1/reviewresponse", review, { headers: authHeader() })
      : axios.post(baseUrl + "/api/v1/reviewresponse", review, { headers: authHeader() })
  
  return promise
    .then(function(response) {
      return {
        reviewResponse: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        reviewResponse: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function getReviewAssignments(eventId) {
  return axios
    .get(baseUrl + "/api/v1/reviewassignment?event_id=" + eventId, {
      headers: authHeader()
    
    })
    .then(function(response) {
      return {
        reviewers: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        reviewers: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function assignReviews(eventId, reviewerUserEmail, numReviews, tags) {
  let assignment = {
    event_id: eventId,
    reviewer_user_email: reviewerUserEmail,
    num_reviews: numReviews,
    tags: tags
  };

  return axios
    .post(baseUrl + "/api/v1/reviewassignment", assignment, {
      headers: authHeader()
    })
    .then(function(response) {
      return {
        error: ""
      };
    })
    .catch(function(error) {
      return {
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function removeReviews(eventId, reviewerUserEmail, numReviews, tags) {
  let removal = {
    event_id: eventId,
    reviewer_user_email: reviewerUserEmail,
    num_reviews: numReviews,
    tags: tags
  };

  return axios
    .delete(baseUrl + "/api/v1/reviewassignment", {
      headers: authHeader(),
      params: removal
    })
    .then(function(response) {
      return {
        removed: response.data.num_deleted,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function getReviewSummary(eventId, tags) {
  return axios
    .get(baseUrl + "/api/v1/reviewassignment/summary?event_id=" + eventId, {
      headers: authHeader(),
      params: {tags: tags}
    })
    .then(function(response) {
      return {
        reviewSummary: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        reviewSummary: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function getReviewHistory(
  eventId,
  page_number,
  limit,
  sort_column = "submitted_timestamp"
) {
  return axios
    .get(
      baseUrl +
        "/api/v1/reviewhistory?event_id=" +
        eventId +
        "&page_number=" +
        page_number +
        "&limit=" +
        limit +
        "&sort_column=" +
        sort_column,
      {
        headers: authHeader()
      }
    )
    .then(function(response) {
      return {
        reviewHistory: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        reviewHistory: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}


function getReviewList(eventId) {
  return axios
    .get(
      baseUrl + "/api/v1/reviewlist?event_id=" + eventId,
      {
        headers: authHeader()
      }
    )
    .then(function(response) {
      return {
        reviewList: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        reviewList: null,
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function assignResponsesToReviewer(eventId, responseIds, reviewerEmail) {
  const assignment = {
    event_id: eventId,
    response_ids: responseIds,
    reviewer_email: reviewerEmail
  };

  return axios
    .post(baseUrl + "/api/v1/assignresponsereviewer", assignment, {
      headers: authHeader()
    })
    .then(function(response) {
      return {
        error: ""
      };
    })
    .catch(function(error) {
      return {
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function deleteResponseReviewer(eventId, responseId, reviewerUserId) {
  const deleteParams = {
    event_id: eventId,
    response_id: responseId,
    reviewer_user_id: reviewerUserId
  };

  return axios
    .delete(baseUrl + "/api/v1/assignresponsereviewer", {
      headers: authHeader(),
      params: deleteParams
    })
    .then(function(response) {
      return {
        error: ""
      };
    })
    .catch(function(error) {
      return {
        error:
          error.response && error.response.data
            ? error.response.data.message
            : error.message
      };
    });
}

function getReviewDetails(eventId) {
  return axios
    .get(
      baseUrl + "/api/v1/reviewresponsedetaillist?event_id=" + eventId,
      {
        headers: authHeader()
      }
    )
    .then(function(response) {
      return {
        reviewList: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        reviewList: null,
        error: extractErrorMessage(error)
      };
    });
}

function getReviewSummaryList(eventId) {
  return axios
    .get(
      baseUrl + "/api/v1/reviewresponsesummarylist?event_id=" + eventId,
      {
        headers: authHeader()
      }
    )
    .then(function(response) {
      return {
        reviewList: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        reviewList: null,
        error: extractErrorMessage(error)
      };
    });
}

function getReviewStage(eventId) {
  return axios
    .get(
      baseUrl + "/api/v1/reviewstage?event_id=" + eventId,
      {
        headers: authHeader()
      }
    )
    .then(function(response) {
      return {
        data: response.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        data: null,
        error: extractErrorMessage(error)
      };
    });
}

function getReviewFormDetails(eventId,stage) {
  const url = stage
      ? `/api/v1/review-form-detail?event_id=${eventId}&stage=${stage}`
      : `/api/v1/review-form-detail?event_id=${eventId}`
  return axios
    .get(
      baseUrl + url,
      {
        headers: authHeader()
      }
    )
    .then(function(res) {
      return {
        data: res.data,
        error: ""
      };
    })
    .catch(function(error) {
      return {
        data: null,
        error: extractErrorMessage(error)
      };
    });
}

function updateReviewForm({
  id, eventId, isOpen, applicationFormId,
  stage, deadline, active, sectionsToSave, num_reviews
}) {
  const form = {
    "id": id,
    'event_id': eventId,
    "is_open": isOpen,
    "application_form_id": applicationFormId,
    "stage": stage,
    "deadline": deadline,
    "active": active,
    "sections": sectionsToSave,
    "num_reviews": num_reviews
  }
  return axios
    .put(
      baseUrl + `/api/v1/review-form-detail`,
      form,
      {
        headers: authHeader()
      },
    )
    .then(res => {
      return {
        data: res.data,
        error: ""
      };
    })
    .catch(error => {
      return {
        data: null,
        error: extractErrorMessage(error)
      };
    });
}

function createReviewForm({
  eventId, isOpen, applicationFormId,
  stage, deadline, active, sectionsToSave, num_reviews
}) {
  const form = {
    'event_id': eventId,
    "is_open": isOpen,
    "application_form_id": applicationFormId,
    "stage": stage,
    "deadline": deadline,
    "active": active,
    "sections": sectionsToSave,
    "num_reviews": num_reviews
  }
  return axios
  .post(
    baseUrl + '/api/v1/review-form-detail',
    form,
    {
      headers: authHeader()
    },
  )
  .then(res => {
    return {
      data: res.data,
      error: "",
      status: res.status
    };
  })
  .catch(error => {
    return {
      data: null,
      error: extractErrorMessage(error)
    };
  });
}

function getFormReviewAssignments(reviewFormId, eventId) {
  return axios
    .get(
      baseUrl + '/api/v1/forms/' + reviewFormId + '/review-assignments?event_id=' + eventId,
      { headers: authHeader() }
    )
    .then(function(response) {
      return {
        reviewers: response.data,
        error: ''
      };
    })
    .catch(function(error) {
      return {
        reviewers: null,
        error: extractErrorMessage(error)
      };
    });
}

function assignFormReviews(reviewFormId, eventId, reviewerUserEmail, numReviews, tagIds, test = false) {
  return axios
    .post(
      baseUrl + '/api/v1/forms/' + reviewFormId + '/review-assignments?event_id=' + eventId,
      {
        reviewer_user_email: reviewerUserEmail,
        num_reviews: numReviews,
        event_id: eventId,
        tag_ids: tagIds || [],
        test: !!test
      },
      { headers: authHeader() }
    )
    .then(function(response) {
      return {
        reviews_assigned: response.data.reviews_assigned,
        error: ''
      };
    })
    .catch(function(error) {
      return {
        reviews_assigned: 0,
        error: extractErrorMessage(error)
      };
    });
}

function removeFormReviews(reviewFormId, eventId, reviewerUserEmail, numReviews, tagIds) {
  return axios
    .delete(
      baseUrl + '/api/v1/forms/' + reviewFormId + '/review-assignments?event_id=' + eventId,
      {
        headers: authHeader(),
        data: {
          reviewer_user_email: reviewerUserEmail,
          num_reviews: numReviews,
          event_id: eventId,
          tag_ids: tagIds || []
        }
      }
    )
    .then(function(response) {
      return {
        num_deleted: response.data.num_deleted,
        error: ''
      };
    })
    .catch(function(error) {
      return {
        num_deleted: 0,
        error: extractErrorMessage(error)
      };
    });
}

function getFormReviewSummary(reviewFormId, eventId, tagIds) {
  var params = 'event_id=' + eventId;
  if (tagIds && tagIds.length > 0) {
    tagIds.forEach(function(id) {
      params += '&tags[]=' + id;
    });
  }
  return axios
    .get(
      baseUrl + '/api/v1/forms/' + reviewFormId + '/review-summary?' + params,
      { headers: authHeader() }
    )
    .then(function(response) {
      return {
        reviewSummary: response.data,
        error: ''
      };
    })
    .catch(function(error) {
      return {
        reviewSummary: null,
        error: extractErrorMessage(error)
      };
    });
}

function addFormResponseTag(formId, responseId, eventId, tagId) {
  return axios
    .post(
      baseUrl + '/api/v1/forms/' + formId + '/responses/' + responseId + '/tags?event_id=' + eventId,
      { tag_id: tagId },
      { headers: authHeader() }
    )
    .then(function(response) {
      return { data: response.data, error: '', status: response.status };
    })
    .catch(function(error) {
      return { data: null, error: extractErrorMessage(error) };
    });
}

function deleteFormResponseTag(formId, responseId, eventId, tagId) {
  return axios
    .delete(
      baseUrl + '/api/v1/forms/' + formId + '/responses/' + responseId + '/tags?event_id=' + eventId,
      { headers: authHeader(), data: { tag_id: tagId } }
    )
    .then(function(response) {
      return { error: '' };
    })
    .catch(function(error) {
      return { error: extractErrorMessage(error) };
    });
}

function addReviewerTag({reviewerUserId, tagId, eventId}) {
  return axios.post(
    baseUrl + '/api/v1/reviewertag',
    {
      'reviewer_user_id': reviewerUserId,
      'tag_id': tagId,
      'event_id': eventId
    },
    {
      headers: authHeader()
    })
    .then(res => ({
      data: res.data,
      error: "",
      status: res.status
    }))
    .catch(error => ({
      data: null,
      error: extractErrorMessage(error)
    }));
}

function deleteReviewerTag(reviewerUserId, tagId, eventId) {
  return axios.delete(baseUrl + "/api/v1/reviewertag", {
    headers: authHeader(),
    params: {
      'reviewer_user_id': reviewerUserId,
      'tag_id': tagId,
      'event_id': eventId
    }
  })
  .then(function(response) {
    return {
      error: ""
    };
  })
  .catch(function(error) {
    return {
      error: extractErrorMessage(error)
    };
  });
}

// --- New form system reviews -------------------------------------------------

function _ok(key) {
  return r => ({ [key]: r.data, error: '', statusCode: r.status });
}

function _fail(key) {
  return e => ({ [key]: null, error: extractErrorMessage(e), statusCode: e.response && e.response.status });
}

function getAssignedReviews(eventId, language) {
  const params = new URLSearchParams({ event_id: eventId, language: language || 'en' });
  return axios.get(baseUrl + `/api/v1/reviews/assigned?${params}`, { headers: authHeader() })
    .then(_ok('data'))
    .catch(_fail('data'));
}

function getAssignedReview(reviewResponseId, eventId, language) {
  const params = new URLSearchParams({ event_id: eventId, language: language || 'en' });
  return axios.get(baseUrl + `/api/v1/reviews/assigned/${reviewResponseId}?${params}`, { headers: authHeader() })
    .then(_ok('data'))
    .catch(_fail('data'));
}

function getMyReviewHistory(eventId, pageNumber, limit, sortColumn, language) {
  const params = new URLSearchParams({
    event_id: eventId,
    page_number: pageNumber,
    limit: limit,
    sort_column: sortColumn || 'submitted_timestamp',
    language: language || 'en'
  });
  return axios.get(baseUrl + `/api/v1/reviews/history?${params}`, { headers: authHeader() })
    .then(_ok('data'))
    .catch(_fail('data'));
}

function getReviewDashboard(reviewFormId, eventId, language) {
  const params = new URLSearchParams({ event_id: eventId, language: language || 'en' });
  return axios.get(baseUrl + `/api/v1/forms/${reviewFormId}/review-dashboard?${params}`, { headers: authHeader() })
    .then(_ok('data'))
    .catch(_fail('data'));
}

// `query`: { pageNumber, limit, search, sortColumn, sortDesc }; the reviews
// endpoint ignores the sort.
function _dashboardPage(path, reviewFormId, eventId, language, query) {
  const params = new URLSearchParams({
    event_id: eventId,
    language: language || 'en',
    page_number: query.pageNumber || 0,
    limit: query.limit || 25,
    search: query.search || '',
  });
  if (query.sortColumn) params.append('sort_column', query.sortColumn);
  if (query.sortDesc !== undefined) params.append('sort_desc', query.sortDesc ? 'true' : 'false');
  return axios.get(baseUrl + `/api/v1/forms/${reviewFormId}/review-dashboard/${path}?${params}`, { headers: authHeader() })
    .then(_ok('data'))
    .catch(_fail('data'));
}

function getReviewDashboardApplications(reviewFormId, eventId, language, query) {
  return _dashboardPage('applications', reviewFormId, eventId, language, query);
}

function getReviewDashboardReviews(reviewFormId, eventId, language, query) {
  return _dashboardPage('reviews', reviewFormId, eventId, language, query);
}

function getReviewStages(eventId, language) {
  const params = new URLSearchParams({ event_id: eventId, language: language || 'en' });
  return axios.get(baseUrl + `/api/v1/review-stages?${params}`, { headers: authHeader() })
    .then(_ok('data'))
    .catch(_fail('data'));
}

function setActiveReviewStage(eventId, stage) {
  return axios.put(baseUrl + '/api/v1/review-stages', { event_id: eventId, stage: stage }, { headers: authHeader() })
    .then(_ok('data'))
    .catch(_fail('data'));
}
