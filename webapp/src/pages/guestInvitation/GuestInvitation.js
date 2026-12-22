import React, { useState, useEffect } from "react";
import { useTranslation } from "react-i18next";
import "./GuestInvitation.css";
import { guestInvitationService } from "../../services/invitedGuests/guestInvitation.service";
import { eventService } from "../../services/events/events.service";
import { userService } from "../../services/user/user.service";
import { getTitleOptions } from "../../utils/validation/contentHelpers";
import DeclineInvitationModal from "../../components/DeclineInvitationModal";
import Loading from "../../components/Loading";

const primaryBtn =
  "inline-flex items-center justify-center px-5 py-3 rounded-lg text-sm font-semibold transition-colors bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm disabled:opacity-50 cursor-pointer";
const secondaryBtn =
  "inline-flex items-center justify-center px-5 py-3 rounded-lg text-sm font-semibold transition-colors bg-white text-foreground border border-border hover:bg-slate-50 disabled:opacity-50 cursor-pointer";
const inputCls = "w-full rounded-lg border border-border p-2 text-sm";

function formatDate(value, language) {
  if (!value) return "";
  return new Date(value).toLocaleDateString(language, {
    year: "numeric",
    month: "long",
    day: "numeric"
  });
}

export default function GuestInvitation(props) {
  const { t, i18n } = useTranslation();
  const token = props.match.params.token;

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [invitation, setInvitation] = useState(null);
  const [titleOptions, setTitleOptions] = useState([]);
  const [form, setForm] = useState({
    title: "",
    firstname: "",
    lastname: "",
    password: "",
    confirmPassword: "",
    policyAgreed: false
  });
  const [submitting, setSubmitting] = useState(false);
  const [actionError, setActionError] = useState(null);
  const [showDecline, setShowDecline] = useState(false);

  useEffect(() => {
    guestInvitationService.get(token, i18n.language).then(result => {
      if (result.error) {
        setLoadError(result.error);
      } else {
        const data = result.data;
        setInvitation(data);
        if (data.user) {
          setForm(f => ({
            ...f,
            title: data.user.user_title || "",
            firstname: data.user.firstname || "",
            lastname: data.user.lastname || ""
          }));
        }
      }
      setLoading(false);
    });
    getTitleOptions.then(options => {
      if (Array.isArray(options)) setTitleOptions(options);
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token]);

  const setField = name => e =>
    setForm({ ...form, [name]: e.target.type === "checkbox" ? e.target.checked : e.target.value });

  const setupRequired = invitation && invitation.account_setup_required;
  const passwordsMatch = form.password === form.confirmPassword;
  const setupValid =
    !setupRequired ||
    (form.firstname.trim() &&
      form.lastname.trim() &&
      form.password.length > 0 &&
      passwordsMatch &&
      form.policyAgreed);

  const goToRegistration = event => {
    const target = event.is_registration_open ? event.registration_url : "/" + event.key;
    // A full page load makes App pick up the stored login.
    window.location.assign(target);
  };

  // The token never logs in an existing account. If someone else is signed
  // in, continuing would register them instead of the invitee, so they are
  // signed out and sent to the login page first.
  const continueAsInvitee = event => {
    const target = event.is_registration_open ? event.registration_url : "/" + event.key;
    if (!localStorage.getItem("user")) {
      goToRegistration(event);
      return;
    }
    eventService.getByKey(event.key).then(result => {
      const status = result.event && result.event.status;
      if (status && status.invited_guest && status.invited_guest_status !== "rejected") {
        goToRegistration(event);
        return;
      }
      userService.logout();
      if (props.loggedIn) props.loggedIn();
      props.history.push({ pathname: "/login", state: { from: { pathname: target } } });
    });
  };

  const continueToRegistration = () => continueAsInvitee(invitation.event);

  const accept = () => {
    setSubmitting(true);
    setActionError(null);
    const fields = setupRequired
      ? {
          firstname: form.firstname.trim(),
          lastname: form.lastname.trim(),
          user_title: form.title || undefined,
          password: form.password,
          policy_agreed: form.policyAgreed
        }
      : {};
    guestInvitationService.accept(token, fields).then(result => {
      if (result.error) {
        setSubmitting(false);
        if (result.error === 410) {
          setInvitation({ ...invitation, expired: true });
        } else if (result.error === 409) {
          setInvitation({ ...invitation, status: "rejected" });
        } else {
          setActionError(t("Something went wrong. Please try again."));
        }
        return;
      }
      if (result.data.login) {
        if (props.loggedIn) props.loggedIn();
        goToRegistration(invitation.event);
        return;
      }
      continueAsInvitee(invitation.event);
    });
  };

  const reject = ({ note, declineOffer }) => {
    setSubmitting(true);
    setActionError(null);
    guestInvitationService.reject(token, { note, declineOffer }).then(result => {
      setSubmitting(false);
      setShowDecline(false);
      if (result.error) {
        setActionError(t("Something went wrong. Please try again."));
        return;
      }
      const kept = result.data.offer_status === "pending" || result.data.offer_status === "accepted";
      setInvitation({
        ...invitation,
        offer: kept ? { status: result.data.offer_status } : null,
        status: "rejected",
        rejection_note: note || null
      });
    });
  };

  const wrap = children => (
    <div className="guest-invitation-wrap flex flex-col items-center justify-center min-h-[75vh] py-12 px-4 text-left">
      <div className="guest-invitation-card bg-white rounded-2xl shadow-sm border border-border p-8 space-y-6">
        {children}
      </div>
    </div>
  );

  if (loading) return wrap(<Loading />);

  if (loadError || !invitation) {
    return wrap(<p>{t("This invitation link is not valid.")}</p>);
  }

  if (invitation.expired) {
    return wrap(<p>{t("This invitation has expired. Please contact the organisers.")}</p>);
  }

  const { event, role, status } = invitation;
  const language = i18n.language;
  const dates =
    event.start_date &&
    formatDate(event.start_date, language) +
      (event.end_date ? " - " + formatDate(event.end_date, language) : "");

  const heading = (
    <div className="space-y-2">
      <h3 className="font-heading text-xl font-bold tracking-tight text-foreground">
        {t("You're invited to {{event}} as {{role}}", { event: event.name, role })}
      </h3>
      {dates && <p className="text-sm text-muted-foreground">{dates}</p>}
    </div>
  );

  const modal = (
    <DeclineInvitationModal
      show={showDecline}
      onClose={() => setShowDecline(false)}
      onConfirm={reject}
      offerStatus={invitation.offer ? invitation.offer.status : null}
      eventName={event.name}
      busy={submitting}
    />
  );

  const errorBox = actionError && (
    <div className="rounded-lg border border-red-300 bg-red-50 p-3 text-sm" role="alert">
      {actionError}
    </div>
  );

  if (status === "rejected") {
    return wrap(
      <>
        {heading}
        <span className="inline-block rounded-full bg-red-100 text-red-800 px-3 py-1 text-sm font-semibold">
          {t("Declined")}
        </span>
        <p>{t("You declined this invitation.")}</p>
        {invitation.rejection_note && (
          <blockquote className="border-l-4 border-border pl-3 text-sm whitespace-pre-wrap">
            {invitation.rejection_note}
          </blockquote>
        )}
        {invitation.offer && (
          <p>{t("You still have an offer to attend; see the event page.")}</p>
        )}
        <p className="text-sm text-muted-foreground">
          {t("Contact the organisers if you've changed your mind.")}
        </p>
      </>
    );
  }

  if (status === "accepted") {
    return wrap(
      <>
        {heading}
        <span className="inline-block rounded-full bg-green-100 text-green-800 px-3 py-1 text-sm font-semibold">
          {t("Accepted")}
        </span>
        <p>{t("You have accepted.")}</p>
        {errorBox}
        <div className="flex flex-wrap gap-3">
          {event.is_registration_open && (
            <button type="button" className={primaryBtn} onClick={continueToRegistration}>
              {t("Continue to registration")}
            </button>
          )}
          <button type="button" className={secondaryBtn} onClick={() => setShowDecline(true)}>
            {t("Decline invitation")}
          </button>
        </div>
        {modal}
      </>
    );
  }

  return wrap(
    <>
      {heading}
      {setupRequired && (
        <form
          id="guest-invitation-form"
          className="space-y-4"
          onSubmit={e => {
            e.preventDefault();
            if (setupValid && !submitting) accept();
          }}
        >
          <div>
            <label htmlFor="gi-title" className="block text-sm font-semibold mb-1">
              {t("Title (optional)")}
            </label>
            <select id="gi-title" className={inputCls} value={form.title} onChange={setField("title")}>
              <option value="">{t("No title")}</option>
              {titleOptions.map(o => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="gi-firstname" className="block text-sm font-semibold mb-1">
              {t("First Name")}
            </label>
            <input id="gi-firstname" type="text" className={inputCls} value={form.firstname} onChange={setField("firstname")} />
          </div>
          <div>
            <label htmlFor="gi-lastname" className="block text-sm font-semibold mb-1">
              {t("Last Name")}
            </label>
            <input id="gi-lastname" type="text" className={inputCls} value={form.lastname} onChange={setField("lastname")} />
          </div>
          <div>
            <label htmlFor="gi-email" className="block text-sm font-semibold mb-1">
              {t("Email")}
            </label>
            <input id="gi-email" type="email" className={inputCls + " bg-gray-100"} value={invitation.user.email} readOnly />
          </div>
          <div>
            <label htmlFor="gi-password" className="block text-sm font-semibold mb-1">
              {t("Password")}
            </label>
            <input id="gi-password" type="password" className={inputCls} value={form.password} onChange={setField("password")} autoComplete="new-password" />
          </div>
          <div>
            <label htmlFor="gi-confirm" className="block text-sm font-semibold mb-1">
              {t("Confirm Password")}
            </label>
            <input id="gi-confirm" type="password" className={inputCls} value={form.confirmPassword} onChange={setField("confirmPassword")} autoComplete="new-password" />
            {form.confirmPassword && !passwordsMatch && (
              <p className="text-sm text-red-700 mt-1" role="alert">
                {t("Passwords do not match.")}
              </p>
            )}
          </div>
          <div className="flex items-start gap-2.5">
            <input
              id="gi-policy"
              type="checkbox"
              checked={form.policyAgreed}
              onChange={setField("policyAgreed")}
              className="rounded border-border text-primary focus:ring-primary w-4 h-4 cursor-pointer mt-0.5"
            />
            <label htmlFor="gi-policy" className="text-sm text-muted-foreground cursor-pointer select-none">
              {t("I have read and agree to the ")}
              <a
                href={"/" + (props.organisation ? props.organisation.privacy_policy : "")}
                target="_blank"
                rel="noopener noreferrer"
                className="text-primary hover:underline font-semibold"
              >
                {t("Privacy Policy")}
              </a>
            </label>
          </div>
        </form>
      )}
      {errorBox}
      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          id="btn-accept-invitation"
          className={primaryBtn}
          disabled={!setupValid || submitting}
          onClick={accept}
        >
          {setupRequired ? t("Accept and continue") : t("Accept")}
        </button>
        <button type="button" className={secondaryBtn} disabled={submitting} onClick={() => setShowDecline(true)}>
          {t("Decline invitation")}
        </button>
      </div>
      {modal}
    </>
  );
}
