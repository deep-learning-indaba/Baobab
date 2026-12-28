from app import rest_api
from .applicationModel import api as form_api
from .users import api as users_api
from .responses import api as responses_api
from .content import api as content_api
from .files import api as files_api
from .events import api as events_api
from .reviews import api as reviews_api
from .invitedGuest import api as invitedGuest_api
from .invitedGuest import invitation_api
from .references import api as reference_api
from .registration import api as registration_api
from .offer import api as offer_api
from .registrationResponse import api as registration_response
from .guestRegistrations import api as guest_registration
from .invitationletter import api as invitation_letter_api
from .attendance import api as attendance_api
from .organisation import api as organisation_api
from .outcome import api as outcome_api
from .tags import api as tag_api
from .invoice import api as invoice_api
from .reporting import api as reporting_api
from .forms import api as forms_api
from .forms import reviews_api as forms_reviews_api
from .utils import translation_api
from .profiles import api as profiles_api
from .programme import api as programme_api
from .announcements import api as announcements_api
from .connections import api as connections_api
from .discussion import api as discussion_api
from .engagement import api as engagement_api
from .outbox import api as outbox_api
from .outbox import history as outbox_history_api
from .email_template import api as email_template_api
from .documents import api as documents_api
from .events import event_groups_api
from .organisers import api as organisers_api
from .sponsors import api as sponsors_api
from .sponsors import models as sponsors_models  # noqa: F401  (registers the sponsor tables)

rest_api.add_resource(users_api.UserAPI, '/api/v1/user')
rest_api.add_resource(users_api.UserCommentAPI, '/api/v1/user-comment')
rest_api.add_resource(users_api.AuthenticationAPI, '/api/v1/authenticate')
rest_api.add_resource(users_api.AuthenticationRefreshAPI, '/api/v1/authenticationrefresh')
rest_api.add_resource(users_api.PasswordResetRequestAPI,
                      '/api/v1/password-reset/request')
rest_api.add_resource(users_api.PasswordResetConfirmAPI,
                      '/api/v1/password-reset/confirm')
rest_api.add_resource(users_api.AdminOnlyAPI, '/api/v1/admin')
rest_api.add_resource(users_api.EmailerAPI,
                      '/api/v1/admin/emailer')
rest_api.add_resource(form_api.ApplicationFormAPI, '/api/v1/application-form')
rest_api.add_resource(form_api.ApplicationFormDetailAPI, '/api/v1/application-form-detail')
rest_api.add_resource(responses_api.ResponseAPI, '/api/v1/response')
rest_api.add_resource(responses_api.ResponseExportAPI, '/api/v1/response-export')
rest_api.add_resource(content_api.CountryContentAPI,
                      '/api/v1/content/countries')
rest_api.add_resource(files_api.FileUploadAPI, '/api/v1/file')
rest_api.add_resource(content_api.CategoryContentAPI,
                      '/api/v1/content/categories')
rest_api.add_resource(content_api.EthnicityContentAPI,
                      '/api/v1/content/ethnicity')
rest_api.add_resource(content_api.TitleContentAPI,
                      '/api/v1/content/title'),
rest_api.add_resource(content_api.DisabilityContentAPI,
                      '/api/v1/content/disability'),
rest_api.add_resource(content_api.GenderContentAPI,
                      '/api/v1/content/gender'),
rest_api.add_resource(events_api.EventsAPI,
                      '/api/v1/events'),
rest_api.add_resource(events_api.EventAPI,
                      '/api/v1/event'),
rest_api.add_resource(events_api.EventStatsAPI,
                      '/api/v1/eventstats'),
rest_api.add_resource(events_api.EventsByKeyAPI,
                      '/api/v1/event-by-key'),
rest_api.add_resource(events_api.EventFeeAPI, '/api/v1/eventfee'),
rest_api.add_resource(users_api.VerifyEmailAPI,
                      '/api/v1/verify-email'),
rest_api.add_resource(users_api.ResendVerificationEmailAPI,
                      '/api/v1/resend-verification-email'),
rest_api.add_resource(reviews_api.ReviewAPI, '/api/v1/review')
rest_api.add_resource(reviews_api.ReviewResponseAPI, '/api/v1/reviewresponse')
rest_api.add_resource(reviews_api.ReviewAssignmentAPI,
                      '/api/v1/reviewassignment')
rest_api.add_resource(reviews_api.ReviewSummaryAPI,
                      '/api/v1/reviewassignment/summary')
rest_api.add_resource(events_api.NotSubmittedReminderAPI,
                      '/api/v1/reminder-unsubmitted')
rest_api.add_resource(events_api.NotStartedReminderAPI,
                      '/api/v1/reminder-not-started')
rest_api.add_resource(reviews_api.ReviewHistoryAPI, '/api/v1/reviewhistory')
rest_api.add_resource(users_api.UserProfileList, '/api/v1/userprofilelist')
rest_api.add_resource(users_api.UserProfile, '/api/v1/userprofile')
rest_api.add_resource(invitedGuest_api.InvitedGuestAPI, '/api/v1/invitedGuest')
rest_api.add_resource(invitedGuest_api.InvitedGuestTagAPI, '/api/v1/invitedguesttag')
rest_api.add_resource(invitedGuest_api.CreateUser,
                      '/api/v1/invitedGuest/create')
rest_api.add_resource(invitedGuest_api.InvitedGuestList,
                      '/api/v1/invitedGuestList')
rest_api.add_resource(invitation_api.GuestInvitationAPI, '/api/v1/guest-invitation')
rest_api.add_resource(invitation_api.GuestInvitationAcceptAPI, '/api/v1/guest-invitation/accept')
rest_api.add_resource(invitation_api.GuestInvitationRejectAPI, '/api/v1/guest-invitation/reject')
rest_api.add_resource(invitation_api.InvitedGuestRespondAPI, '/api/v1/invitedGuest/respond')
rest_api.add_resource(invitation_api.InvitedGuestResetAPI, '/api/v1/invitedGuest/reset')
rest_api.add_resource(invitedGuest_api.CheckIfInvitedGuest,
                      '/api/v1/checkIfInvitedGuest')
rest_api.add_resource(reference_api.ReferenceRequestListAPI,
                      '/api/v1/reference-request/list')
rest_api.add_resource(reference_api.ReferenceRequestDetailAPI,
                      '/api/v1/reference-request/detail')
rest_api.add_resource(reference_api.ReferenceRequestAPI,
                      '/api/v1/reference-request')
rest_api.add_resource(reference_api.ReferenceAPI,
                      '/api/v1/reference')
rest_api.add_resource(offer_api.OfferAPI, '/api/v1/offer')
rest_api.add_resource(offer_api.OfferTagAPI, '/api/v1/offertag')
rest_api.add_resource(registration_api.RegistrationFormAPI,
                      '/api/v1/registration-form')
rest_api.add_resource(registration_response.RegistrationApi,
                      '/api/v1/registration-response')
rest_api.add_resource(guest_registration.GuestRegistrationApi,
                      '/api/v1/guest-registration')
rest_api.add_resource(guest_registration.GuestRegistrationFormAPI,
                      '/api/v1/guest-registration-form')
rest_api.add_resource(registration_response.RegistrationUnconfirmedAPI,
                      '/api/v1/registration/unconfirmed')
rest_api.add_resource(registration_response.RegistrationConfirmedAPI,
                      '/api/v1/registration/confirmed')
rest_api.add_resource(registration_response.RegistrationConfirmAPI,
                      '/api/v1/registration/confirm')
rest_api.add_resource(invitation_letter_api.InvitationLetterAPI,
                      '/api/v1/invitation-letter')
rest_api.add_resource(attendance_api.AttendanceAPI, '/api/v1/attendance')
rest_api.add_resource(organisation_api.OrganisationApi, '/api/v1/organisation')
rest_api.add_resource(organisation_api.OrganisationSettingsApi, '/api/v1/organisation/settings')
rest_api.add_resource(organisation_api.StripeSettingsApi, '/api/v1/stripe-settings')
rest_api.add_resource(users_api.PrivacyPolicyAPI, '/api/v1/privacypolicy')
rest_api.add_resource(outcome_api.OutcomeAPI, '/api/v1/outcome')
rest_api.add_resource(outcome_api.OutcomeListAPI, '/api/v1/outcome-list')
rest_api.add_resource(users_api.EventAttendeeAPI, '/api/v1/validate-user-event-attendee')
rest_api.add_resource(responses_api.ResponseListAPI, '/api/v1/responses')
rest_api.add_resource(form_api.QuestionListApi, '/api/v1/questions')
rest_api.add_resource(tag_api.TagAPI, '/api/v1/tag')
rest_api.add_resource(tag_api.TagListAPI, '/api/v1/tags')
rest_api.add_resource(tag_api.TagListConfigAPI, '/api/v1/tagsconfig')
rest_api.add_resource(tag_api.TagTypeListAPI, '/api/v1/tagtypes')
rest_api.add_resource(responses_api.ResponseTagAPI, '/api/v1/responsetag')
rest_api.add_resource(responses_api.ResponseDetailAPI, '/api/v1/responsedetail')
rest_api.add_resource(reviews_api.ReviewListAPI, '/api/v1/reviewlist')
rest_api.add_resource(reviews_api.ResponseReviewAPI, '/api/v1/responsereview')
rest_api.add_resource(reviews_api.ResponseReviewEventAdminAPI, '/api/v1/responsereview-admin')
rest_api.add_resource(reviews_api.ResponseReviewAssignmentAPI, '/api/v1/assignresponsereviewer')
rest_api.add_resource(reviews_api.ReviewResponseDetailListAPI, '/api/v1/reviewresponsedetaillist')
rest_api.add_resource(reviews_api.ReviewResponseSummaryListAPI, '/api/v1/reviewresponsesummarylist')
rest_api.add_resource(reviews_api.ReviewStageAPI, '/api/v1/reviewstage')
rest_api.add_resource(reviews_api.ReviewFormDetailAPI, '/api/v1/review-form-detail')
rest_api.add_resource(invoice_api.InvoiceAPI, '/api/v1/invoice')
rest_api.add_resource(invoice_api.InvoiceAdminAPI, '/api/v1/invoice-admin')
rest_api.add_resource(invoice_api.InvoiceAdminListAPI, '/api/v1/invoice-admin-list')
rest_api.add_resource(invoice_api.InvoiceListAPI, '/api/v1/invoice-list')
rest_api.add_resource(invoice_api.InvoicePaymentStatusApi, '/api/v1/invoice-payment-status')
rest_api.add_resource(invoice_api.PaymentsAPI, '/api/v1/payment')
rest_api.add_resource(invoice_api.PaymentsWebhookAPI, '/api/v1/stripe-webhook')
rest_api.add_resource(attendance_api.GuestListApi, '/api/v1/guestlist')
rest_api.add_resource(attendance_api.ConfirmedGuestAPI, '/api/v1/confirmed-guest')
rest_api.add_resource(attendance_api.MyTicketAPI, '/api/v1/my-ticket')
rest_api.add_resource(attendance_api.CheckinResolveAPI, '/api/v1/checkin/resolve')
rest_api.add_resource(attendance_api.CheckinAPI, '/api/v1/checkin')
rest_api.add_resource(attendance_api.BadgeExportAPI, '/api/v1/checkin/badge-export')
rest_api.add_resource(attendance_api.BlankBadgeAPI, '/api/v1/checkin/blank-badges')
rest_api.add_resource(attendance_api.LinkBadgeAPI, '/api/v1/checkin/link-badge')
rest_api.add_resource(attendance_api.IndemnityAPI, '/api/v1/indemnity')
rest_api.add_resource(offer_api.OfferListAPI, '/api/v1/offerlist')
rest_api.add_resource(reporting_api.ApplicationResponseReportAPI, '/api/v1/reporting/applications')
rest_api.add_resource(reporting_api.ReviewReportAPI, '/api/v1/reporting/reviews')
rest_api.add_resource(reporting_api.RegistrationsReportAPI, '/api/v1/reporting/registrations')
rest_api.add_resource(reviews_api.ReviewerTagAPI, '/api/v1/reviewertag')
rest_api.add_resource(offer_api.OfferAdminAPI, '/api/v1/offerAdmin')
rest_api.add_resource(offer_api.OfferResetAPI, '/api/v1/offerReset')
rest_api.add_resource(offer_api.OfferCandidatesAPI, '/api/v1/offerCandidates')
rest_api.add_resource(events_api.EventRoleAPI, '/api/v1/event-roles')
rest_api.add_resource(events_api.EventResourceLinkAPI, '/api/v1/event-resource-links')
rest_api.add_resource(invitation_letter_api.InvitationLetterAvailableAPI, '/api/v1/invitation-letter/available')
# Generic Form System Routes
rest_api.add_resource(forms_api.FormListAPI, '/api/v1/forms')
rest_api.add_resource(forms_api.FormAPI, '/api/v1/forms/<int:form_id>')
rest_api.add_resource(forms_api.FormStructureAPI, '/api/v1/forms/<int:form_id>/structure')
rest_api.add_resource(forms_api.FormResponseAPI,
    '/api/v1/forms/<int:form_id>/responses',
    '/api/v1/forms/<int:form_id>/response')
rest_api.add_resource(translation_api.TranslationAPI, '/api/v1/translate')
rest_api.add_resource(profiles_api.ProfileAPI, '/api/v1/profile')
rest_api.add_resource(profiles_api.ProfileViewAPI, '/api/v1/profile/view')
rest_api.add_resource(profiles_api.ProfileListAPI, '/api/v1/profile/list')
rest_api.add_resource(profiles_api.ProfileInterestsAPI, '/api/v1/profile/interests')
rest_api.add_resource(profiles_api.ConsentAPI, '/api/v1/consent')
rest_api.add_resource(forms_api.FormQuestionUserLookupAPI,
    '/api/v1/forms/<int:form_id>/questions/<int:question_id>/user-lookup')
rest_api.add_resource(forms_api.FormResponseSubmitAPI, '/api/v1/forms/<int:form_id>/responses/<int:response_id>/submit')
rest_api.add_resource(forms_api.FormResponseWithdrawAPI, '/api/v1/forms/<int:form_id>/responses/<int:response_id>/withdraw')
rest_api.add_resource(forms_api.FormResponseListAdminAPI, '/api/v1/forms/<int:form_id>/responses/admin')
rest_api.add_resource(forms_api.FormResponseExportAPI, '/api/v1/forms/<int:form_id>/responses/export')
rest_api.add_resource(forms_api.FormResponseStatsAPI, '/api/v1/forms/<int:form_id>/responses/stats')
rest_api.add_resource(forms_api.FormResponseDetailAdminAPI, '/api/v1/forms/<int:form_id>/responses/<int:response_id>/admin')
rest_api.add_resource(forms_api.FormTestResponsesAPI, '/api/v1/forms/<int:form_id>/test-responses')
# Programme routes
rest_api.add_resource(programme_api.SessionListAPI, '/api/v1/programme/sessions')
rest_api.add_resource(programme_api.SessionAPI, '/api/v1/programme/sessions/<int:session_id>')
rest_api.add_resource(programme_api.SessionMoveAPI, '/api/v1/programme/sessions/<int:session_id>/move')
rest_api.add_resource(programme_api.SessionFavouriteAPI, '/api/v1/programme/sessions/<int:session_id>/favourite')
rest_api.add_resource(programme_api.FavouriteListAPI, '/api/v1/programme/favourites')
rest_api.add_resource(programme_api.ReminderPreferenceAPI, '/api/v1/programme/reminder-preferences')
rest_api.add_resource(programme_api.SpeakerListAPI, '/api/v1/programme/speakers')
rest_api.add_resource(programme_api.SpeakerAPI, '/api/v1/programme/speakers/<int:speaker_id>')
rest_api.add_resource(programme_api.SessionTypeListAPI, '/api/v1/programme/session-types')
rest_api.add_resource(programme_api.TrackListAPI, '/api/v1/programme/tracks')
rest_api.add_resource(programme_api.PublicProgrammeAPI, '/api/v1/public/programme/<string:event_key>')
rest_api.add_resource(forms_api.EventFormConfigAPI, '/api/v1/form-config')
rest_api.add_resource(forms_api.EventSurveyFormAPI, '/api/v1/event-survey-form')
rest_api.add_resource(forms_api.EventFormResponsesSummaryAPI, '/api/v1/form-responses-summary')
rest_api.add_resource(forms_api.FormReviewAssignmentAPI, '/api/v1/forms/<int:form_id>/review-assignments')
rest_api.add_resource(forms_api.FormResponseTagAPI, '/api/v1/forms/<int:form_id>/responses/<int:response_id>/tags')
rest_api.add_resource(forms_api.FormReviewSummaryAPI, '/api/v1/forms/<int:form_id>/review-summary')
rest_api.add_resource(forms_api.FormResponseAdminUpdateAPI, '/api/v1/forms/<int:form_id>/responses/<int:response_id>/admin-status')
rest_api.add_resource(forms_api.FormResponseReviewsAdminAPI, '/api/v1/forms/<int:form_id>/responses/<int:response_id>/reviews')
rest_api.add_resource(forms_reviews_api.ReviewerAssignmentListAPI, '/api/v1/reviews/assigned')
rest_api.add_resource(forms_reviews_api.ReviewerHistoryAPI, '/api/v1/reviews/history')
rest_api.add_resource(forms_reviews_api.ReviewerAssignmentDetailAPI, '/api/v1/reviews/assigned/<int:review_response_id>')
rest_api.add_resource(forms_reviews_api.ReviewDashboardAPI, '/api/v1/forms/<int:form_id>/review-dashboard')
rest_api.add_resource(forms_reviews_api.ReviewDashboardApplicationsAPI,
                      '/api/v1/forms/<int:form_id>/review-dashboard/applications')
rest_api.add_resource(forms_reviews_api.ReviewDashboardReviewsAPI,
                      '/api/v1/forms/<int:form_id>/review-dashboard/reviews')
rest_api.add_resource(forms_reviews_api.ReviewFormStageAPI, '/api/v1/review-stages')
# Announcement routes — register static paths before the <int:id> route
rest_api.add_resource(announcements_api.AnnouncementActiveAPI, '/api/v1/announcement/active')
rest_api.add_resource(announcements_api.AnnouncementAdminAPI, '/api/v1/announcement/admin')
rest_api.add_resource(announcements_api.AnnouncementListAPI, '/api/v1/announcement')
rest_api.add_resource(announcements_api.AnnouncementResendAPI, '/api/v1/announcement/<int:announcement_id>/resend')
rest_api.add_resource(announcements_api.AnnouncementDetailAPI, '/api/v1/announcement/<int:announcement_id>')
rest_api.add_resource(announcements_api.PushSubscriptionAPI, '/api/v1/push-subscription')
rest_api.add_resource(announcements_api.PushSubscriptionTestAPI, '/api/v1/push-subscription/test')
rest_api.add_resource(engagement_api.EngagementInstallAPI, '/api/v1/engagement/install')
# Scheduled task routes — driven by App Engine cron, see api/cron.yaml
rest_api.add_resource(outbox_api.OutboxWorkerAPI, '/api/v1/tasks/outbox')
rest_api.add_resource(outbox_history_api.EmailRetentionWorkerAPI, '/api/v1/tasks/email-retention')
rest_api.add_resource(outbox_history_api.UserEmailHistoryAPI,
                      '/api/v1/events/<int:event_id>/users/<int:user_id>/emails')
rest_api.add_resource(outbox_history_api.UserEmailDetailAPI,
                      '/api/v1/events/<int:event_id>/users/<int:user_id>/emails/<int:message_id>')
rest_api.add_resource(outbox_history_api.UserEmailResendAPI,
                      '/api/v1/events/<int:event_id>/users/<int:user_id>/emails/<int:message_id>/resend')

rest_api.add_resource(email_template_api.EventEmailTypeListAPI, '/api/v1/events/<int:event_id>/email-types')
rest_api.add_resource(email_template_api.EventEmailTypeAPI, '/api/v1/events/<int:event_id>/email-types/<string:key>')
rest_api.add_resource(email_template_api.EventEmailTemplateAPI,
                      '/api/v1/events/<int:event_id>/email-templates/<string:key>')
rest_api.add_resource(email_template_api.EventEmailTemplateRevisionsAPI,
                      '/api/v1/events/<int:event_id>/email-templates/<string:key>/revisions')
rest_api.add_resource(email_template_api.EventEmailTemplatePreviewAPI,
                      '/api/v1/events/<int:event_id>/email-templates/<string:key>/preview')
rest_api.add_resource(email_template_api.EventEmailTemplateTestSendAPI,
                      '/api/v1/events/<int:event_id>/email-templates/<string:key>/test-send')
rest_api.add_resource(email_template_api.EventEmailTemplateTranslateAPI,
                      '/api/v1/events/<int:event_id>/email-templates/<string:key>/translate')
rest_api.add_resource(email_template_api.EventEmailLayoutAPI, '/api/v1/events/<int:event_id>/email-layout')
rest_api.add_resource(email_template_api.EventEmailLayoutPreviewAPI,
                      '/api/v1/events/<int:event_id>/email-layout/preview')
rest_api.add_resource(email_template_api.OrganisationEmailTypeListAPI, '/api/v1/organisation/email-types')
rest_api.add_resource(email_template_api.OrganisationEmailTypeAPI, '/api/v1/organisation/email-types/<string:key>')
rest_api.add_resource(email_template_api.OrganisationEmailTemplateAPI,
                      '/api/v1/organisation/email-templates/<string:key>')
rest_api.add_resource(email_template_api.OrganisationEmailTemplateRevisionsAPI,
                      '/api/v1/organisation/email-templates/<string:key>/revisions')
rest_api.add_resource(email_template_api.OrganisationEmailTemplatePreviewAPI,
                      '/api/v1/organisation/email-templates/<string:key>/preview')
rest_api.add_resource(email_template_api.OrganisationEmailTemplateTestSendAPI,
                      '/api/v1/organisation/email-templates/<string:key>/test-send')
rest_api.add_resource(email_template_api.OrganisationEmailTemplateTranslateAPI,
                      '/api/v1/organisation/email-templates/<string:key>/translate')
rest_api.add_resource(email_template_api.OrganisationEmailLayoutAPI, '/api/v1/organisation/email-layout')
rest_api.add_resource(email_template_api.OrganisationEmailLayoutPreviewAPI,
                      '/api/v1/organisation/email-layout/preview')
# Connection routes — static paths before dynamic
rest_api.add_resource(connections_api.ConnectionResolveAPI, '/api/v1/connection/resolve')
rest_api.add_resource(connections_api.ConnectionRespondAPI, '/api/v1/connection/respond')
rest_api.add_resource(connections_api.ConnectionWithdrawAPI, '/api/v1/connection/withdraw')
rest_api.add_resource(connections_api.ConnectionListAPI, '/api/v1/connection/list')
rest_api.add_resource(connections_api.ConnectionReportAPI, '/api/v1/connection/report')
rest_api.add_resource(connections_api.ConnectionReportDismissAPI, '/api/v1/connection/report/<int:report_id>/dismiss')
rest_api.add_resource(connections_api.ConnectionReportRemovePhotoAPI, '/api/v1/connection/report/<int:report_id>/remove-photo')
# Discussion board routes — register static paths before <int:id> routes
rest_api.add_resource(discussion_api.DiscussionSpaceListAPI,        '/api/v1/discussion/space')
rest_api.add_resource(discussion_api.DiscussionSpaceAPI,            '/api/v1/discussion/space/<int:space_id>')
rest_api.add_resource(discussion_api.DiscussionSubscriptionListAPI, '/api/v1/discussion/subscription')
rest_api.add_resource(discussion_api.DiscussionReportQueueAPI,      '/api/v1/discussion/report')
rest_api.add_resource(discussion_api.DiscussionReportActionAPI,     '/api/v1/discussion/report/<int:report_id>/dismiss')
rest_api.add_resource(discussion_api.DiscussionThreadListAPI,       '/api/v1/discussion/thread')
rest_api.add_resource(discussion_api.DiscussionThreadDetailAPI,     '/api/v1/discussion/thread/<int:thread_id>')
rest_api.add_resource(discussion_api.DiscussionReplyAPI,            '/api/v1/discussion/thread/<int:thread_id>/reply')
rest_api.add_resource(discussion_api.DiscussionSubscriptionAPI,     '/api/v1/discussion/thread/<int:thread_id>/subscription')
rest_api.add_resource(discussion_api.DiscussionPinAPI,             '/api/v1/discussion/thread/<int:thread_id>/pin')
rest_api.add_resource(discussion_api.DiscussionMessageAPI,          '/api/v1/discussion/message/<int:message_id>')
rest_api.add_resource(discussion_api.DiscussionReportAPI,           '/api/v1/discussion/message/<int:message_id>/report')
rest_api.add_resource(discussion_api.DiscussionReactionAPI,         '/api/v1/discussion/message/<int:message_id>/reaction')
rest_api.add_resource(connections_api.ConnectionAPI, '/api/v1/connection')

# Document generation routes
rest_api.add_resource(documents_api.DocumentTemplateListAPI, '/api/v1/documents/templates')
rest_api.add_resource(documents_api.DocumentTemplateAPI, '/api/v1/documents/templates/<int:template_id>')
rest_api.add_resource(documents_api.DocumentTemplateVariantListAPI,
                      '/api/v1/documents/templates/<int:template_id>/variants')
rest_api.add_resource(documents_api.DocumentTemplateVariantAPI,
                      '/api/v1/documents/templates/<int:template_id>/variants/<int:variant_id>')
rest_api.add_resource(documents_api.DocumentTemplateVariantAccessAPI,
                      '/api/v1/documents/templates/<int:template_id>/variants/<int:variant_id>/check-access')
rest_api.add_resource(documents_api.DocumentTemplateFormsAPI,
                      '/api/v1/documents/templates/<int:template_id>/forms')
rest_api.add_resource(documents_api.DocumentTemplateAnalyseAPI,
                      '/api/v1/documents/templates/<int:template_id>/analyse')
rest_api.add_resource(documents_api.DocumentTemplatePreviewAPI,
                      '/api/v1/documents/templates/<int:template_id>/preview')
rest_api.add_resource(documents_api.DocumentValidateSourceAPI, '/api/v1/documents/validate-source')
rest_api.add_resource(documents_api.DocumentGenerateAPI, '/api/v1/documents/generate')
rest_api.add_resource(documents_api.DocumentTemplatePreflightAPI,
                      '/api/v1/documents/templates/<int:template_id>/generate/preflight')
rest_api.add_resource(documents_api.DocumentTemplateBulkGenerateAPI,
                      '/api/v1/documents/templates/<int:template_id>/generate/bulk')
rest_api.add_resource(documents_api.DocumentGenerationJobAPI, '/api/v1/documents/jobs/<int:job_id>')
rest_api.add_resource(documents_api.DocumentGenerationWorkerAPI, '/api/v1/tasks/document-generation')
rest_api.add_resource(documents_api.GeneratedDocumentListAPI, '/api/v1/documents/generated')
rest_api.add_resource(documents_api.GeneratedDocumentDownloadAPI,
                      '/api/v1/documents/generated/<int:document_id>/download')
rest_api.add_resource(documents_api.GeneratedDocumentResendAPI,
                      '/api/v1/documents/generated/<int:document_id>/resend')
rest_api.add_resource(documents_api.GeneratedDocumentRegenerateAPI,
                      '/api/v1/documents/generated/<int:document_id>/regenerate')
rest_api.add_resource(documents_api.DocumentAvailableAPI, '/api/v1/documents/available')
rest_api.add_resource(documents_api.DocumentRequestAPI, '/api/v1/documents/request')
rest_api.add_resource(documents_api.UserEventDataListAPI, '/api/v1/events/<int:event_id>/user-data')
rest_api.add_resource(documents_api.UserEventDataGridAPI,
                      '/api/v1/events/<int:event_id>/documents/user-data/grid')
rest_api.add_resource(documents_api.UserEventDataExportAPI,
                      '/api/v1/events/<int:event_id>/documents/user-data/export')
rest_api.add_resource(documents_api.UserEventDataImportAPI,
                      '/api/v1/events/<int:event_id>/documents/user-data/import')
rest_api.add_resource(documents_api.DerivedPlaceholderListAPI,
                      '/api/v1/events/<int:event_id>/documents/placeholders')
rest_api.add_resource(documents_api.DerivedPlaceholderAPI,
                      '/api/v1/documents/placeholders/<int:derived_placeholder_id>')

rest_api.add_resource(event_groups_api.EventGroupListAPI, '/api/v1/event-groups')
rest_api.add_resource(event_groups_api.EventGroupAPI, '/api/v1/event-groups/<int:group_id>')
rest_api.add_resource(event_groups_api.EventGroupCreatorListAPI, '/api/v1/event-groups/<int:group_id>/creators')
rest_api.add_resource(event_groups_api.EventGroupCreatorAPI,
                      '/api/v1/event-groups/<int:group_id>/creators/<int:user_id>')
rest_api.add_resource(event_groups_api.EventGroupOrderAPI, '/api/v1/event-groups/order')
rest_api.add_resource(event_groups_api.EventGroupEventListAPI, '/api/v1/event-groups/events')
rest_api.add_resource(event_groups_api.EventGroupEventAPI, '/api/v1/event-groups/events/<int:event_id>')

rest_api.add_resource(organisers_api.OrganiserEditorAPI, '/api/v1/events/<int:event_id>/organisers')
rest_api.add_resource(organisers_api.OrganiserCommitteeListAPI,
                      '/api/v1/events/<int:event_id>/organiser-committees')
rest_api.add_resource(organisers_api.OrganiserCommitteeOrderAPI,
                      '/api/v1/events/<int:event_id>/organiser-committees/order')
rest_api.add_resource(organisers_api.OrganiserCommitteeAPI,
                      '/api/v1/events/<int:event_id>/organiser-committees/<int:committee_id>')
rest_api.add_resource(organisers_api.OrganiserRoleListAPI,
                      '/api/v1/events/<int:event_id>/organiser-roles')
rest_api.add_resource(organisers_api.OrganiserRoleAPI,
                      '/api/v1/events/<int:event_id>/organiser-roles/<int:role_id>')
rest_api.add_resource(organisers_api.OrganiserCommitteeMemberListAPI,
                      '/api/v1/events/<int:event_id>/organiser-committees/<int:committee_id>/members')
rest_api.add_resource(organisers_api.OrganiserCommitteeImportAPI,
                      '/api/v1/events/<int:event_id>/organiser-committees/<int:committee_id>/members/import')
rest_api.add_resource(organisers_api.OrganiserCommitteeMemberOrderAPI,
                      '/api/v1/events/<int:event_id>/organiser-committees/<int:committee_id>/members/order')
rest_api.add_resource(organisers_api.OrganiserMembershipAPI,
                      '/api/v1/events/<int:event_id>/organiser-memberships/<int:membership_id>')
rest_api.add_resource(organisers_api.OrganiserAPI,
                      '/api/v1/events/<int:event_id>/organisers/<int:organiser_id>')
rest_api.add_resource(organisers_api.PublicOrganisersAPI, '/api/v1/public/organisers/<string:event_key>')
rest_api.add_resource(organisers_api.OrganiserAccountSearchAPI,
                      '/api/v1/events/<int:event_id>/organiser-account-search')
rest_api.add_resource(sponsors_api.SponsorListAPI, '/api/v1/events/<int:event_id>/sponsors')
rest_api.add_resource(sponsors_api.SponsorAPI, '/api/v1/sponsors/<int:sponsor_id>')
rest_api.add_resource(sponsors_api.SponsorCategoryListAPI, '/api/v1/events/<int:event_id>/sponsor-categories')
