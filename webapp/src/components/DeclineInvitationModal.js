import React, { useState, useEffect } from "react";
import { createPortal } from "react-dom";
import { useTranslation } from "react-i18next";
import { ConfirmModal } from "./Modal";

const MAX_NOTE_LENGTH = 1000;

// Asks for an optional note and, when the guest also holds an offer, whether to
// keep or decline it. onConfirm receives {note, declineOffer}.
export default function DeclineInvitationModal({
  show,
  onClose,
  onConfirm,
  offerStatus,
  eventName,
  registrationWithdrawn,
  busy
}) {
  const { t } = useTranslation();
  const [note, setNote] = useState("");
  const [declineOffer, setDeclineOffer] = useState(false);

  useEffect(() => {
    if (show) {
      setNote("");
      setDeclineOffer(false);
    }
  }, [show]);

  const hasOffer = offerStatus === "pending" || offerStatus === "accepted";

  // Portalled to the body: on the event home the modal sits inside the status
  // card, whose styling would otherwise clip the dialog and its backdrop.
  return createPortal(
    <ConfirmModal
      visible={!!show}
      onOK={() => !busy && onConfirm({ note: note.trim(), declineOffer: hasOffer && declineOffer })}
      onCancel={onClose}
      okText={t("Decline invitation")}
      cancelText={t("Cancel")}
      danger={true}
    >
      <div className="space-y-4">
        <h5 className="font-heading text-lg font-bold">{t("Decline invitation")}</h5>
        {registrationWithdrawn && (
          <p>{t("Your registration for this event will be withdrawn.")}</p>
        )}
        <div>
          <label htmlFor="decline-note" className="block text-sm font-semibold mb-1">
            {t("Add a note for the organisers (optional)")}
          </label>
          <textarea
            id="decline-note"
            className="w-full rounded-lg border border-border p-2 text-sm"
            rows={3}
            maxLength={MAX_NOTE_LENGTH}
            value={note}
            onChange={e => setNote(e.target.value)}
          />
        </div>
        {hasOffer && (
          <div className="rounded-lg border border-yellow-300 bg-yellow-50 p-3 space-y-2" role="alert">
            <p>
              {t("You also have an offer to attend {{event}}. Declining your invitation doesn't decline your offer.", { event: eventName })}
              {offerStatus === "accepted" && " " + t("You'll still attend as an offer holder and your registration is kept.")}
            </p>
            <div className="flex items-start gap-2">
              <input
                type="radio"
                id="decline-offer-keep"
                name="decline-offer"
                checked={!declineOffer}
                onChange={() => setDeclineOffer(false)}
                className="mt-1"
              />
              <label htmlFor="decline-offer-keep">{t("Keep my offer")}</label>
            </div>
            <div className="flex items-start gap-2">
              <input
                type="radio"
                id="decline-offer-decline"
                name="decline-offer"
                checked={declineOffer}
                onChange={() => setDeclineOffer(true)}
                className="mt-1"
              />
              <label htmlFor="decline-offer-decline">{t("Also decline my offer")}</label>
            </div>
          </div>
        )}
      </div>
    </ConfirmModal>,
    document.body
  );
}
