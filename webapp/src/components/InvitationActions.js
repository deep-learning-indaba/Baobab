import React, { useState } from "react";
import { useTranslation } from "react-i18next";
import DeclineInvitationModal from "./DeclineInvitationModal";
import { invitedGuestServices } from "../services/invitedGuests/invitedGuests.service";

const BASE_BTN =
  "inline-flex items-center justify-center gap-2 whitespace-nowrap font-sans font-semibold text-sm leading-none rounded-lg transition-all duration-150 cursor-pointer px-5 py-2.5 disabled:opacity-50";
export const PRIMARY_BTN = BASE_BTN + " bg-primary text-primary-foreground hover:bg-primary-container shadow-sm";
export const SECONDARY_BTN = BASE_BTN + " bg-white text-foreground hover:bg-slate-50 border border-border";

// Accept and decline controls for a guest's invitation on the event home.
// Reloads the page once a response is saved so every status view refreshes.
export default function InvitationActions({ event, showAccept, className, children }) {
  const { t } = useTranslation();
  const [declineVisible, setDeclineVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const status = event.status;

  const respond = (response, { note, declineOffer } = {}) => {
    setBusy(true);
    setError("");
    return invitedGuestServices
      .respond(event.id, response, note, declineOffer)
      .then((resp) => {
        if (resp.msg === "succeeded") {
          window.location.reload();
        } else {
          setBusy(false);
          setDeclineVisible(false);
          setError(t("Something went wrong. Please try again."));
        }
      });
  };

  return (
    <div className={className}>
      <div className="flex flex-wrap items-center gap-3">
        {showAccept && (
          <button type="button" className={PRIMARY_BTN} disabled={busy} onClick={() => respond("accept")}>
            {t("Accept")}
          </button>
        )}
        {children}
        <button type="button" className={SECONDARY_BTN} disabled={busy} onClick={() => setDeclineVisible(true)}>
          {t("Decline invitation")}
        </button>
      </div>
      {error && <p className="text-sm text-error mt-2">{error}</p>}
      <DeclineInvitationModal
        show={declineVisible}
        onClose={() => setDeclineVisible(false)}
        onConfirm={({ note, declineOffer }) => respond("reject", { note, declineOffer })}
        offerStatus={status.open_offer_status || null}
        eventName={event.name}
        registrationWithdrawn={!!status.registration_status && status.open_offer_status !== "accepted"}
        busy={busy}
      />
    </div>
  );
}
