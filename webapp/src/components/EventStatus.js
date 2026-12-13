import React, { Component } from "react";
import { withRouter } from "react-router";
import { withTranslation } from "react-i18next";
import DeclineInvitationModal from "./DeclineInvitationModal";
import { invitedGuestServices } from "../services/invitedGuests/invitedGuests.service";

// Calls and awards are applied to, not attended.
const isAttendable = (event) =>
  event.event_type !== "CALL" && event.event_type !== "AWARD";

class EventStatus extends Component {
  state = { declineVisible: false, busy: false, error: "" };

  unknownStatus = (status_name, status) => {
    return {
      title: "ERROR",
      titleClass: "text-danger",
      longText: `Unknown ${status_name}: ${status}`,
      shortText: "ERROR",
    };
  };

  registeredStatus = (event) => {
    if (event.status.registration_status === "Confirmed") {
      return {
        title: this.props.t("Registered"),
        titleClass: "text-success",
        longText:
          this.props.t("You have successfully registered for") +
          " " +
          event.name +
          ", " +
          this.props.t("we look forward to seeing you soon!"),
        shortText: this.props.t("Registered"),
      };
    } else if (event.status.registration_status === "Not Confirmed") {
      return {
        title: this.props.t("Pending Confirmation"),
        titleClass: "text-warning",
        longText: this.props.t(
          "Your registration is pending payment confirmation"
        ),
        shortText: this.props.t("Registration Pending"),
      };
    } else {
      return this.unknownStatus(
        "registration status",
        event.status.registration_status
      );
    }
  };

  invitedGuestStatus = (event) => {
    if (!event.status.registration_status) {
      if (event.is_registration_open) {
        return {
          title: this.props.t("Invited Guest"),
          titleClass: "text-success",
          longText:
            this.props.t("You have been invited as a") +
            ` ${event.status.invited_guest}, ` +
            this.props.t("please proceed to registration."),
          shortText: this.props.t("Register"),
          linkClass: "btn-success",
          link: `${event.key}/registration`,
        };
      } else {
        return {
          title: this.props.t("Registration Closed"),
          titleClass: "text-danger",
          longText: this.props.t(`Registration is now closed.`),
          shortText: this.props.t("Registration Closed"),
        };
      }
    } else {
      return this.registeredStatus(event);
    }
  };

  applicationStatus = (event) => {
    const applyLink = `${event.key}/apply`;
    const submissionLink = `${event.key}/apply/new`;
    if (event.status.application_status === "Submitted") {
      if (event.event_type === "JOURNAL") {
        return {
          titleClass: "text-success",
          longText: this.props.t("You have submitted your article."),
          shortText: this.props.t("View Submission(s)"),
          linkClass: "btn-secondary",
          link: applyLink,
          submissionShortText: this.props.t("New submission"),
          submissionLinkClass: "btn-primary",
          submissionLink: submissionLink,
        };
      } else {
        return {
          title: this.props.t("Application Submitted"),
          titleClass: "text-success",
          longText: this.props.t(
            "You have submitted your application, you may still edit it before the deadline."
          ),
          shortText: this.props.t("View Application"),
          linkClass: "btn-secondary",
          link: applyLink,
        };
      }
    } else if (event.status.application_status === "Withdrawn") {
      return {
        title: this.props.t("Application Withdrawn"),
        titleClass: "text-danger",
        longText:
          this.props.t(
            "Your application has been withdrawn, you will not be considered for"
          ) +
          ` ${event.name} ` +
          this.props.t("unless you re-submit by the deadline."),
        shortText: this.props.t("Re-apply"),
        linkClass: "btn-warning",
        link: applyLink,
      };
    } else if (event.status.application_status === "Not Submitted") {
      return {
        title: this.props.t("In Progress"),
        titleClass: "text-warning",
        longText: this.props.t(
          `You have not yet submitted your application, you must do so before the deadline to be considered`
        ),
        shortText: this.props.t("Continue"),
        linkClass: "btn-primary",
        link: applyLink,
      };
    } else {
      if (event.event_type === "JOURNAL") {
        return {
          title: this.props.t("Submit Now"),
          titleClass: "text-success",
          longText: this.props.t("Submit your article to") + ` ${event.name}`,
          shortText: this.props.t("Submit Now"),
          linkClass: "btn-success",
          link: applyLink,
        };
      } else {
        return {
          title: this.props.t("Apply Now"),
          titleClass: "text-success",
          longText:
            (isAttendable(event)
              ? this.props.t("Start your application to attend")
              : this.props.t("Start your application for")) + ` ${event.name}`,
          shortText: this.props.t("Apply Now"),
          linkClass: "btn-success",
          link: applyLink,
        };
      }
    }
  };

  offerStatus = (event) => {
    if (event.status.offer_status === "Accepted") {
      if (event.status.registration_status) {
        return this.registeredStatus(event);
      } else if (event.is_registration_open) {
        return {
          title: this.props.t("Register Now"),
          titleClass: "text-success",
          longText:
            (isAttendable(event)
              ? this.props.t("You have accepted your offer to attend")
              : this.props.t("You have accepted your offer for")) +
            ` ${event.name}. Please complete your event registration as soon as possible.`,
          shortText: this.props.t("Register Now"),
          linkClass: "btn-success",
          link: `${event.key}/registration`,
        };
      } else {
        return {
          title: this.props.t("Registration Closed"),
          titleClass: "text-danger",
          longText: this.props.t(`Registration is now closed.`),
          shortText: this.props.t("Registration Closed)"),
        };
      }
    } else if (event.status.offer_status === "Rejected") {
      return {
        title: this.props.t("Offer Rejected"),
        titleClass: "text-danger",
        longText:
          (isAttendable(event)
            ? this.props.t("You have turned down your offer to attend")
            : this.props.t("You have turned down your offer for")) +
          ` ${event.name}.` +
          this.props.t("We hope to see you at a future event!"),
        shortText: this.props.t("Offer Rejected"),
      };
    } else if (event.status.offer_status === "Expired") {
      return {
        title: this.props.t("Offer Expired"),
        titleClass: "text-danger",
        longText:
          (isAttendable(event)
            ? this.props.t("Unfortunately your offer attend")
            : this.props.t("Unfortunately your offer for")) +
          ` ${event.name} ` +
          this.props.t("has expired."),
        shortText: this.props.t("Offer Expired"),
      };
    } else if (event.status.offer_status === "Pending") {
      return {
        title: this.props.t("Application Successful"),
        titleClass: "text-success",
        longText:
          (isAttendable(event)
            ? this.props.t("Congratulations! You have a pending offer to attend")
            : this.props.t("Congratulations! You have a pending offer for")) +
          ` ${event.name}. ` +
          this.props.t("Please accept or reject it before the expiry date."),
        shortText: this.props.t("View Offer"),
        linkClass: "btn-success",
        link: `${event.key}/offer`,
      };
    } else {
      return this.unknownStatus("offer status", event.status.offer_status);
    }
  };

  outcomeStatus = (event) => {
    if (event.status.outcome_status === "ACCEPTED") {
      return {
        title: this.props.t("Application Successful"),
        titleClass: "text-success",
        longText:
          (isAttendable(event)
            ? this.props.t("Congratulations! You have been accepted to attend")
            : this.props.t("Congratulations! Your application was successful for")) +
          ` ${event.name}. ` +
          this.props.t("Further details will follow shortly!"),
        shortText: this.props.t("Application Successful"),
      };
    } else if (event.status.outcome_status === "REJECTED") {
      return {
        title: this.props.t("Application Unsuccessful"),
        titleClass: "text-danger",
        longText:
          (isAttendable(event)
            ? this.props.t("Unfortunately your application to attend")
            : this.props.t("Unfortunately your application for")) +
          ` ${event.name} ` +
          this.props.t("was not successful. Please try again next time!"),
        shortText: this.props.t("Application Unsuccessful"),
      };
    } else if (event.status.outcome_status === "WAITLIST") {
      return {
        title: this.props.t("Waitlist"),
        titleClass: "text-warning",
        longText:
          this.props.t("You are on the waiting list for") +
          ` ${event.name}. ` +
          this.props.t("Please keep an eye out for further communication."),
        shortText: this.props.t("Waitlist"),
      };
    } else {
      return this.unknownStatus("outcome status", event.status.outcome_status);
    }
  };

  applicationClosedStatus = (event) => {
    if (event.status.application_status === "Submitted") {
      return {
        title: this.props.t("Application Submitted"),
        titleClass: "text-success",
        longText: this.props.t(
          "Your application is being reviewed. We will get back to you with a verdict as soon as possible."
        ),
        shortText: this.props.t("Applied"),
      };
    } else if (event.status.application_status === "Withdrawn") {
      return {
        title: this.props.t("Application Withdrawn"),
        titleClass: "text-danger",
        longText:
          this.props.t("You withdrew your application to") +
          ` ${event.name} ` +
          this.props.t(
            "and applications are now closed. Your application will therefore not be considered"
          ),
        shortText: this.props.t("Application Withdrawn"),
      };
    } else if (event.status.application_status === "Not Submitted") {
      return {
        title: this.props.t("Applications Closed"),
        titleClass: "text-danger",
        longText: this.props.t(
          "You started, but did not submit your application before the deadline. Your application will therefore not be considered"
        ),
        shortText: this.props.t("Applications Closed"),
      };
    } else {
      return {
        title: this.props.t("Applications Closed"),
        titleClass: "text-danger",
        longText:
          this.props.t("You did not apply to") +
          ` ${event.name} ` +
          this.props.t("and applications are now closed."),
        shortText: this.props.t("Applications Closed"),
      };
    }
  };

  applicationOpeningStatus = (event) => {
    return {
      title: this.props.t("Applications Opening Soon"),
      titleClass: "text-warning",
      longText:
        this.props.t("Applications for") +
        ` ${event.name} ` +
        this.props.t("will open on") +
        ` ${event.application_open_date}. ` +
        this.props.t("Please check back later to apply"),
      shortText: this.props.t('Applications will be opened on {{date}}', { date: event.application_open_date }),
    };
  };

  buildMiniConfUrl = (event) => {
    const link =
      "https://" +
      event.miniconf_url +
      "/index.html?token=" +
      JSON.parse(localStorage.getItem("user"))["token"] +
      "&event_id=" +
      event.id +
      "&redirect_back_url=" +
      window.location.href +
      "&verify_token_url=" +
      process.env.REACT_APP_API_URL +
      "/api/v1/validate-user-event-attendee" +
      "&origin=" +
      window.location.origin;

    return link;
  };

  pastEventStatus = (event) => {
    if (event.miniconf_url) {
      return {
        title: this.props.t("Virtual Event Over"),
        titleClass: "text-success",
        longText:
          `${event.name} ` +
          this.props.t(
            "is now over. You may still visit our virtual event site."
          ),
        shortText: this.props.t("Go To Virtual Event >"),
        linkClass: "btn-success",
        link: this.buildMiniConfUrl(event),
      };
    } else {
      return {
        title: this.props.t("Thank you for participating!"),
        titleClass: "text-success",
        shortText: this.props.t("Thank you for participating!"),
      };
    }
  };

  eventStatus = (event) => {
    if (event.miniconf_url) {
      return {
        title: this.props.t("Virtual Event Now Open"),
        titleClass: "text-success",
        longText:
          `${event.name} ` +
          this.props.t(
            "is now open! Please visit our virtual event site to attend."
          ),
        shortText: this.props.t("Go To Virtual Event >"),
        linkClass: "btn-success",
        link: this.buildMiniConfUrl(event),
      };
    } else {
      return {
        title: this.props.t("Enjoy the Event"),
        titleClass: "text-success",
        shortText: this.props.t("Now Live"),
      };
    }
  };

  eventComingSoonStatus = (event) => {
    if (event.miniconf_url) {
      return {
        title: this.props.t("Virtual Event Opening Soon!"),
        titleClass: "text-success",
        longText:
          `${event.name} ` +
          this.props.t(
            "is opening soon - our virtual event site will be live on"
          ) +
          ` ${event.start_date}.`,
        shortText: this.props.t("Virtual Event Opens") + ` ${event.start_date}`,
      };
    } else {
      return {
        title: this.props.t("Enjoy the Event"),
        titleClass: "text-success",
        shortText: `Starts ${event.start_date}!`,
      };
    }
  };

  pendingInvitationStatus = (event) => {
    return {
      title: this.props.t("Invited Guest"),
      titleClass: "text-success",
      longText: this.props.t("You have been invited as a {{role}}.", {
        role: event.status.invited_guest,
      }),
      pendingInvitation: true,
    };
  };

  declinedInvitationStatus = (event) => {
    return {
      title: this.props.t("Declined"),
      titleClass: "text-danger",
      longText: this.props.t("You declined your invitation to this event."),
      below: event.status.offer_status ? this.offerStatus(event) : null,
    };
  };

  // True when the status card comes from the invited guest path, which is where
  // the guest can still respond to the invitation.
  isInvitedGuestView = (event) => {
    const status = event.status;
    if (status === null) return false;
    if (!event.is_event_opening && status.is_event_attendee) return false;
    if (!event.is_registration_open && event.is_event_opening && status.is_event_attendee) return false;
    if (event.is_event_open && status.is_event_attendee) return false;
    return !!status.invited_guest;
  };

  mapStatus = (event) => {
    if (event.status === null) {
      return this.unknownStatus(
        "Status",
        this.props.t("Please try refresh the page and/or clear your cookies")
      );
    }

    if (!event.is_event_opening && event.status.is_event_attendee) {
      return this.pastEventStatus(event);
    }

    if (
      !event.is_registration_open &&
      event.is_event_opening &&
      event.status.is_event_attendee
    ) {
      return this.eventComingSoonStatus(event);
    }

    if (event.is_event_open && event.status.is_event_attendee) {
      return this.eventStatus(event);
    }

    if (event.status.invited_guest_status === "rejected") {
      return this.declinedInvitationStatus(event);
    }

    if (event.status.invited_guest) {
      if (
        event.status.invited_guest_status === "pending" &&
        !event.status.registration_status
      ) {
        return this.pendingInvitationStatus(event);
      }
      return this.invitedGuestStatus(event);
    }

    if (event.status.offer_status) {
      return this.offerStatus(event);
    }

    if (event.status.outcome_status) {
      return this.outcomeStatus(event);
    }

    if (event.is_application_open) {
      return this.applicationStatus(event);
    }

    if (event.is_application_opening) {
      return this.applicationOpeningStatus(event);
    }

    return this.applicationClosedStatus(event);
  };

  renderButton = (definition) => {
    // If it's a longForm button, we might want to use modern button variants
    const btnClasses = this.props.longForm 
      ? "inline-flex items-center justify-center gap-2 whitespace-nowrap font-sans font-semibold text-sm leading-none rounded-lg transition-all duration-150 cursor-pointer px-5 py-2.5 bg-primary text-primary-foreground hover:bg-primary-container shadow-sm"
      : "btn " + definition.linkClass;

    const subBtnClasses = this.props.longForm 
      ? "inline-flex items-center justify-center gap-2 whitespace-nowrap font-sans font-semibold text-sm leading-none rounded-lg transition-all duration-150 cursor-pointer px-5 py-2.5 bg-surface-high text-foreground hover:bg-surface-high/80 border border-border"
      : "btn " + definition.submissionLinkClass;

    if (definition.link && this.props.submissionLink) {
      return (
        <div className={this.props.longForm ? "flex flex-wrap gap-3 mt-4" : "inline-btn-container"}>
          <div className={this.props.longForm ? "" : "inline-btn-container"}>
            <a href={definition.submissionLink} className={subBtnClasses}>
              {definition.submissionShortText}
            </a>
          </div>
          <div className={this.props.longForm ? "" : "inline-btn-container"}>
            <a href={definition.link} className={btnClasses}>
              {definition.shortText}
            </a>
          </div>
        </div>
      );
    } else {
      return (
        <div className={this.props.longForm ? "mt-4" : ""}>
          <a href={definition.link} className={btnClasses}>
            {definition.shortText}
          </a>
        </div>
      );
    }
  };

  // Map legacy bootstrap text classes to modern tailwind colors
  titleColor = (definition) =>
    definition.titleClass?.includes('text-success') ? 'text-green-700' :
    definition.titleClass?.includes('text-danger') ? 'text-error' :
    definition.titleClass?.includes('text-warning') ? 'text-warning' :
    'text-primary';

  respond = (response, extra = {}) => {
    const event = this.props.event;
    this.setState({ busy: true, error: "" });
    return invitedGuestServices
      .respond(event.id, response, extra.note, extra.declineOffer)
      .then((resp) => {
        if (resp.msg === "succeeded") {
          window.location.reload();
        } else {
          this.setState({
            busy: false,
            declineVisible: false,
            error: this.props.t("Something went wrong. Please try again."),
          });
        }
      });
  };

  renderInvitationActions = (event, definition) => {
    const t = this.props.t;
    const secondaryBtn =
      "inline-flex items-center justify-center gap-2 whitespace-nowrap font-sans font-semibold text-sm leading-none rounded-lg transition-all duration-150 cursor-pointer px-5 py-2.5 bg-surface-high text-foreground hover:bg-surface-high/80 border border-border";
    const primaryBtn =
      "inline-flex items-center justify-center gap-2 whitespace-nowrap font-sans font-semibold text-sm leading-none rounded-lg transition-all duration-150 cursor-pointer px-5 py-2.5 bg-primary text-primary-foreground hover:bg-primary-container shadow-sm";
    const status = event.status;
    const registered = !!status.registration_status;
    return (
      <div className="flex flex-wrap gap-3 mt-4">
        {definition.pendingInvitation && (
          <button
            type="button"
            className={primaryBtn}
            disabled={this.state.busy}
            onClick={() => this.respond("accept")}
          >
            {t("Accept")}
          </button>
        )}
        <button
          type="button"
          className={secondaryBtn}
          disabled={this.state.busy}
          onClick={() => this.setState({ declineVisible: true })}
        >
          {t("Decline invitation")}
        </button>
        <DeclineInvitationModal
          show={this.state.declineVisible}
          onClose={() => this.setState({ declineVisible: false })}
          onConfirm={({ note, declineOffer }) => this.respond("reject", { note, declineOffer })}
          offerStatus={status.open_offer_status || null}
          eventName={event.name}
          registrationWithdrawn={registered && status.open_offer_status !== "accepted"}
          busy={this.state.busy}
        />
      </div>
    );
  };

  render() {
    const definition = this.mapStatus(this.props.event);
    if (this.props.longForm) {
      const titleColorClass = this.titleColor(definition);

      return (
        <div className="space-y-3">
          <h3 className={`text-xl font-bold ${titleColorClass}`}>{definition.title}</h3>
          <p className="text-base text-foreground/80 leading-relaxed max-w-2xl">{definition.longText}</p>
          {definition.shortText && definition.link && this.renderButton(definition)}
          {this.isInvitedGuestView(this.props.event) &&
            this.renderInvitationActions(this.props.event, definition)}
          {this.state.error && (
            <p className="text-sm text-error">{this.state.error}</p>
          )}
          {definition.below && (
            <div className="space-y-3 pt-6 mt-6 border-t border-border/50">
              <h3 className={`text-xl font-bold ${this.titleColor(definition.below)}`}>{definition.below.title}</h3>
              <p className="text-base text-foreground/80 leading-relaxed max-w-2xl">{definition.below.longText}</p>
              {definition.below.shortText && definition.below.link && this.renderButton(definition.below)}
            </div>
          )}
        </div>
      );
    } else {
      if (
        definition.shortText &&
        definition.link &&
        definition.title !== definition.shortText
      ) {
        return (
          <div>
            <span>{definition.title}</span>
            <br />
            {this.renderButton(definition)}
          </div>
        );
      } else if (definition.shortText && definition.link) {
        return this.renderButton(definition);
      } else {
        return <span>{definition.shortText}</span>;
      }
    }
  }
}

export default withRouter(withTranslation()(EventStatus));
