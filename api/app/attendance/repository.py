from app import db
from app.attendance.models import Attendance, EventIndemnity, EventQRToken, Checkin
from app.invitedGuest.models import InvitedGuest, InvitedGuestTag, InvitedGuestStatus
from app.invoice.models import InvoicePaymentStatus, OfferInvoice, PaymentStatus
from app.offer.models import Offer, OfferTag
from app.users.models import AppUser
from sqlalchemy import and_, case, or_, exists
from sqlalchemy.sql import func
from sqlalchemy.dialects import postgresql

class AttendanceRepository():

    @staticmethod
    def get(event_id, user_id):
        return db.session.query(Attendance)\
                         .filter_by(event_id=event_id, user_id=user_id)\
                         .first()

    @staticmethod
    def get_or_create(event_id, user_id, updated_by_user_id):
        # Every flow that records an attendance fact (indemnity, badge export,
        # check-in) must go through here rather than constructing an Attendance
        # directly, so the facts accumulate on one row instead of racing to
        # create their own. Caller commits.
        attendance = AttendanceRepository.get(event_id, user_id)
        if attendance is None:
            attendance = Attendance(event_id, user_id, updated_by_user_id)
            db.session.add(attendance)
        return attendance

    @staticmethod
    def add(attendance):
        db.session.add(attendance)

    @staticmethod
    def save():
        db.session.commit()

    @staticmethod
    def delete(attendance):
        db.session.delete(attendance)
        db.session.commit()

    @staticmethod
    def mark_exported(event_id, user_ids, updated_by_user_id):
        # Flag each guest's badge as exported. Guests without an Attendance row
        # yet (haven't signed indemnity or checked in) get an unconfirmed row
        # created purely to hold the flag — nothing treats row-existence as
        # confirmation, so this is safe.
        for user_id in user_ids:
            attendance = AttendanceRepository.get_or_create(event_id, user_id, updated_by_user_id)
            attendance.mark_badge_exported()
        db.session.commit()

    @staticmethod
    def get_all_guests_for_event(event_id):
        # All users who either accepted an offer or are invited guests for the event.
        # We LEFT JOIN Attendance so we still include users without an Attendance record.

        # Subquery to check for paid status
        
        # This subquery determines if an offer's payment is confirmed by replicating the logic of the
        # Offer.is_paid property, which in turn depends on the Invoice.current_payment_status property.

        # 1. Subquery to get the latest payment status for each invoice
        latest_payment_status_subquery = (
            db.session.query(
                InvoicePaymentStatus.invoice_id,
                func.max(InvoicePaymentStatus.created_at_unix).label('max_created_at')
            )
            .group_by(InvoicePaymentStatus.invoice_id)
            .subquery()
        )

        current_payment_status_subquery = (
            db.session.query(
                InvoicePaymentStatus.invoice_id,
                InvoicePaymentStatus.payment_status
            )
            .join(
                latest_payment_status_subquery,
                and_(
                    InvoicePaymentStatus.invoice_id == latest_payment_status_subquery.c.invoice_id,
                    InvoicePaymentStatus.created_at_unix == latest_payment_status_subquery.c.max_created_at
                )
            )
            .subquery()
        )

        # 2. Subquery to determine if an offer is considered paid.
        # An offer is paid if all its 'valid' invoices are paid.
        # A 'valid' invoice is one with a status of UNPAID, PAID, or FAILED.
        offer_paid_status_subquery = (
            db.session.query(
                OfferInvoice.offer_id,
                case([
                    (
                        func.count(OfferInvoice.invoice_id) == 0, True
                    ),
                    (
                        func.sum(case([
                            (current_payment_status_subquery.c.payment_status == PaymentStatus.PAID.value, 1)
                        ], else_=0)) == func.count(OfferInvoice.invoice_id),
                        True
                    )
                ], else_=False).label('is_payment_confirmed')
            )
            .join(current_payment_status_subquery, current_payment_status_subquery.c.invoice_id == OfferInvoice.invoice_id)
            .filter(current_payment_status_subquery.c.payment_status.in_([
                PaymentStatus.UNPAID.value,
                PaymentStatus.PAID.value,
                PaymentStatus.FAILED.value
            ]))
            .group_by(OfferInvoice.offer_id)
            .subquery()
        )



        offers = (
            db.session.query(AppUser, Attendance)
            .join(Offer, Offer.user_id == AppUser.id)
            .outerjoin(offer_paid_status_subquery, offer_paid_status_subquery.c.offer_id == Offer.id)
            .outerjoin(
                Attendance,
                and_(
                    Attendance.user_id == AppUser.id,
                    Attendance.event_id == event_id,
                ),
            )
            .filter(
                Offer.event_id == event_id,
                Offer.candidate_response == True,
                case(
                    [
                        (Offer.payment_required == False, True),
                        (Offer.payment_required == True, offer_paid_status_subquery.c.is_payment_confirmed == True)
                    ],
                    else_=False
                )
            )
        )

        invited = (
            db.session.query(AppUser, Attendance)
            .join(InvitedGuest, InvitedGuest.user_id == AppUser.id)
            .outerjoin(
                Attendance,
                and_(
                    Attendance.user_id == AppUser.id,
                    Attendance.event_id == event_id,
                ),
            )
            .filter(
                InvitedGuest.event_id == event_id,
                InvitedGuest.status != InvitedGuestStatus.REJECTED,
            )
        )

        query = offers.union(invited)
        return query.all()

    @staticmethod
    def get_all_guest_user_ids_for_event(event_id):
        """Return a list of user IDs for all confirmed guests.
        """
        latest_payment_status_subquery = (
            db.session.query(
                InvoicePaymentStatus.invoice_id,
                func.max(InvoicePaymentStatus.created_at_unix).label('max_created_at')
            )
            .group_by(InvoicePaymentStatus.invoice_id)
            .subquery()
        )

        current_payment_status_subquery = (
            db.session.query(
                InvoicePaymentStatus.invoice_id,
                InvoicePaymentStatus.payment_status
            )
            .join(
                latest_payment_status_subquery,
                and_(
                    InvoicePaymentStatus.invoice_id == latest_payment_status_subquery.c.invoice_id,
                    InvoicePaymentStatus.created_at_unix == latest_payment_status_subquery.c.max_created_at
                )
            )
            .subquery()
        )

        offer_paid_status_subquery = (
            db.session.query(
                OfferInvoice.offer_id,
                case([
                    (func.count(OfferInvoice.invoice_id) == 0, True),
                    (
                        func.sum(case([
                            (current_payment_status_subquery.c.payment_status == PaymentStatus.PAID.value, 1)
                        ], else_=0)) == func.count(OfferInvoice.invoice_id),
                        True
                    )
                ], else_=False).label('is_payment_confirmed')
            )
            .join(current_payment_status_subquery, current_payment_status_subquery.c.invoice_id == OfferInvoice.invoice_id)
            .filter(current_payment_status_subquery.c.payment_status.in_([
                PaymentStatus.UNPAID.value,
                PaymentStatus.PAID.value,
                PaymentStatus.FAILED.value
            ]))
            .group_by(OfferInvoice.offer_id)
            .subquery()
        )

        offer_ids = (
            db.session.query(Offer.user_id)
            .outerjoin(offer_paid_status_subquery, offer_paid_status_subquery.c.offer_id == Offer.id)
            .filter(
                Offer.event_id == event_id,
                Offer.candidate_response == True,
                case(
                    [
                        (Offer.payment_required == False, True),
                        (Offer.payment_required == True, offer_paid_status_subquery.c.is_payment_confirmed == True)
                    ],
                    else_=False
                )
            )
        )

        invited_ids = (
            db.session.query(InvitedGuest.user_id)
            .filter(InvitedGuest.event_id == event_id,
                    InvitedGuest.status != InvitedGuestStatus.REJECTED)
        )

        return list({row[0] for row in offer_ids.union(invited_ids).all()})

    @staticmethod
    def get_user_ids_with_tag(event_id, tag_id):
        """User IDs, for this event, whose Offer or InvitedGuest entry carries
        the given tag — regardless of confirmation/payment/check-in status.
        Callers intersect this with whichever base audience they've already
        computed (checked-in / guest-list)."""
        offer_ids = (
            db.session.query(Offer.user_id)
            .join(OfferTag, OfferTag.offer_id == Offer.id)
            .filter(Offer.event_id == event_id, OfferTag.tag_id == tag_id)
        )

        invited_ids = (
            db.session.query(InvitedGuest.user_id)
            .join(InvitedGuestTag, InvitedGuestTag.invited_guest_id == InvitedGuest.id)
            .filter(InvitedGuest.event_id == event_id, InvitedGuestTag.tag_id == tag_id,
                    InvitedGuest.status != InvitedGuestStatus.REJECTED)
        )

        return {row[0] for row in offer_ids.union(invited_ids).all()}

    @staticmethod
    def is_confirmed_guest(event_id, user_id):
        is_invited = db.session.query(
            exists().where(
                and_(
                    InvitedGuest.event_id == event_id,
                    InvitedGuest.user_id == user_id,
                    InvitedGuest.status != InvitedGuestStatus.REJECTED,
                )
            )
        ).scalar()

        if is_invited:
            return True

        return db.session.query(
            exists().where(
                and_(
                    Offer.event_id == event_id,
                    Offer.user_id == user_id,
                    Offer.candidate_response == True,
                    or_(
                        Offer.payment_required == False,
                        exists().where(
                            and_(
                                OfferInvoice.offer_id == Offer.id,
                                OfferInvoice.invoice_id == InvoicePaymentStatus.invoice_id,
                                InvoicePaymentStatus.payment_status == PaymentStatus.PAID.value,
                            )
                        )
                    )
                )
            )
        ).scalar()

    @staticmethod
    def get_confirmed_attendees(event_id):
        return (db.session.query(Attendance)
                    .filter_by(event_id=event_id, confirmed=True))

    @staticmethod
    def get_confirmed_attendee_users(event_id):
        return (db.session.query(AppUser)
                    .join(Attendance, Attendance.user_id == AppUser.id)
                    .filter_by(event_id=event_id, confirmed=True))

    @staticmethod
    def get_invited_guest(event_id, user_id):
        return (db.session.query(InvitedGuest)
                .filter_by(event_id=event_id, user_id=user_id)
                .first())

    @staticmethod
    def get_offer(event_id, user_id):
        return (db.session.query(Offer)
                .filter_by(event_id=event_id, user_id=user_id)
                .first())

    @staticmethod
    def count_indemnity_signed(event_id):
        return (db.session.query(Attendance)
                .filter_by(event_id=event_id, indemnity_signed=True)
                .count())


class IndemnityRepository():
    @staticmethod
    def get(event_id):
        return (db.session.query(EventIndemnity)
                .filter_by(event_id=event_id)
                .first())


class QRTokenRepository():
    @staticmethod
    def get_or_create(event_id, user_id):
        token = db.session.query(EventQRToken).filter_by(event_id=event_id, user_id=user_id).first()
        if token is None:
            token = EventQRToken(event_id, user_id)
            db.session.add(token)
            db.session.commit()
        return token

    @staticmethod
    def get_or_create_many(event_id, user_ids):
        """Return {user_id: EventQRToken}, creating any missing tokens in one commit."""
        unique_ids = list(dict.fromkeys(user_ids))
        if not unique_ids:
            return {}
        existing = (
            db.session.query(EventQRToken)
            .filter(EventQRToken.event_id == event_id, EventQRToken.user_id.in_(unique_ids))
            .all()
        )
        tokens_by_user = {t.user_id: t for t in existing}
        created = False
        for uid in unique_ids:
            if uid not in tokens_by_user:
                token = EventQRToken(event_id, uid)
                db.session.add(token)
                tokens_by_user[uid] = token
                created = True
        if created:
            db.session.commit()
        return tokens_by_user

    @staticmethod
    def resolve(token_str):
        return db.session.query(EventQRToken).filter_by(token=token_str).first()

    @staticmethod
    def relink(event_id, user_id, new_token):
        # Reassign an attendee's QR token to a (pre-printed, blank) badge token.
        # The attendee's previous token is freed and stops resolving, so their
        # My Ticket QR and any old printed badge switch over to the new one.
        # The UNIQUE(token) constraint is the hard guard against a blank badge
        # being linked to two people; callers should also check resolve() first
        # to return a friendly error before we hit the constraint.
        token = db.session.query(EventQRToken).filter_by(event_id=event_id, user_id=user_id).first()
        if token is None:
            token = EventQRToken(event_id, user_id)
            db.session.add(token)
        token.token = new_token
        db.session.commit()
        return token


class CheckinRepository():
    @staticmethod
    def is_checked_in(event_id, user_id, day=None):
        q = db.session.query(Checkin).filter_by(event_id=event_id, user_id=user_id)
        if day is not None:
            q = q.filter_by(day=day)
        return q.first() is not None

    @staticmethod
    def checked_in_user_ids(event_id, day=None):
        q = db.session.query(Checkin.user_id).filter_by(event_id=event_id)
        if day is not None:
            q = q.filter_by(day=day)
        return set(row[0] for row in q.distinct().all())

    @staticmethod
    def get_latest(event_id, user_id):
        return (db.session.query(Checkin)
                .filter_by(event_id=event_id, user_id=user_id)
                .order_by(Checkin.checked_in_at.desc())
                .first())

    @staticmethod
    def create(event_id, user_id, by_user_id, method, day, commit=True):
        c = Checkin(event_id=event_id, user_id=user_id,
                    checked_in_by_user_id=by_user_id, method=method, day=day)
        db.session.add(c)
        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return c

    @staticmethod
    def list_for_event(event_id):
        return db.session.query(Checkin).filter_by(event_id=event_id).all()

    @staticmethod
    def count_by_day(event_id):
        rows = (db.session.query(Checkin.day, func.count(func.distinct(Checkin.user_id)))
                .filter_by(event_id=event_id)
                .group_by(Checkin.day)
                .order_by(Checkin.day)
                .all())
        return [(day, count) for day, count in rows if day is not None]

    @staticmethod
    def delete_for_event_user(event_id, user_id, commit=True):
        db.session.query(Checkin).filter_by(event_id=event_id, user_id=user_id).delete()
        if commit:
            db.session.commit()