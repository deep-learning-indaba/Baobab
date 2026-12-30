from datetime import datetime

from app import db
from app.offer.models import Offer, OfferTag
from app.utils.timeseries import daily_counts

class OfferRepository():

    @staticmethod
    def get_by_id(offer_id):
        return db.session.query(Offer).get(offer_id)

    @staticmethod
    def get_by_user_id_for_event(user_id, event_id):
        return db.session.query(Offer).filter_by(user_id=user_id, event_id=event_id).first()

    @staticmethod
    def get_open_for_user_and_event(user_id, event_id):
        """The user's pending (unexpired) or accepted offer, else None."""
        offer = OfferRepository.get_by_user_id_for_event(user_id, event_id)
        if offer is None or offer.candidate_response is False:
            return None
        if offer.candidate_response is None and offer.is_expired():
            return None
        return offer

    @staticmethod
    def decline_offer(offer, reason, user_id, commit=True):
        """Reject `offer` and cancel its unpaid invoices."""
        offer.responded_at = datetime.now()
        offer.candidate_response = False
        offer.rejected_reason = reason

        if offer.payment_required:
            for invoice in offer.get_valid_invoices():
                if not invoice.is_paid:
                    invoice.cancel(user_id)
                # TODO: Send email to admin if there is a paid invoice.
        if commit:
            db.session.commit()

    @staticmethod
    def get_offers_for_event(event_id, offer_ids):
        return (
            db.session.query(Offer)
            .filter(Offer.event_id==event_id, Offer.id.in_(offer_ids))
            .all()
        )
    
    @staticmethod
    def get_all_offers_for_event(event_id):
        return (
            db.session.query(Offer)
            .filter(Offer.event_id==event_id)
            .all()
        )

    @staticmethod
    def count_offers_allocated(event_id):
        count = (db.session.query(Offer)
                        .filter_by(event_id=event_id)
                        .count())
        return count

    @staticmethod
    def count_offers_accepted(event_id):
        count = (db.session.query(Offer)
                        .filter_by(event_id=event_id, candidate_response=True)
                        .count())
        return count
    
    @staticmethod
    def count_offers_confirmed(event_id):
        offers = (db.session.query(Offer)
                        .filter_by(event_id=event_id, candidate_response=True)
                        .all())
        count = len([o for o in offers if o.is_confirmed])
        return count

    @staticmethod
    def count_offers_confirmed_and_paid(event_id):
        offers = (db.session.query(Offer)
                        .filter_by(event_id=event_id, candidate_response=True)
                        .all())
        count = len([o for o in offers if o.is_confirmed and o.is_paid])
        return count

    @staticmethod
    def count_offers_rejected(event_id):
        count = (db.session.query(Offer)
                        .filter_by(event_id=event_id, candidate_response=False)
                        .count())
        return count
 
    @staticmethod
    def timeseries_offers_accepted(event_id):
        accepted = db.session.query(Offer).filter_by(event_id=event_id, candidate_response=True)
        return daily_counts(accepted, Offer.responded_at)
    
    @staticmethod
    def tag_offer(offer_id, tag_id, accepted):
        offer_tag = OfferTag(offer_id, tag_id, accepted)
        db.session.add(offer_tag)
        db.session.commit()

    @staticmethod
    def remove_tag_from_offer(offer_id, tag_id):
        (db.session.query(OfferTag)
         .filter_by(offer_id=offer_id, tag_id=tag_id)
         .delete())
        db.session.commit()