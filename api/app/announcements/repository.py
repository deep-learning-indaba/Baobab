from datetime import datetime

from sqlalchemy import func

from app import db
from app.announcements.models import Announcement, AnnouncementTranslation, AnnouncementReceipt, PushSubscription


class AnnouncementRepository:

    @staticmethod
    def list_active(event_id, now=None):
        now = now or datetime.utcnow()
        return (db.session.query(Announcement)
                .filter(
                    Announcement.event_id == event_id,
                    Announcement.sent_at.isnot(None),
                    (Announcement.expiry_at.is_(None) | (Announcement.expiry_at > now))
                )
                .order_by(Announcement.sent_at.desc())
                .all())

    @staticmethod
    def list_all_for_event(event_id):
        return (db.session.query(Announcement)
                .filter(Announcement.event_id == event_id, Announcement.sent_at.isnot(None))
                .order_by(Announcement.sent_at.desc())
                .all())

    @staticmethod
    def get_by_id(announcement_id):
        return db.session.query(Announcement).get(announcement_id)

    @staticmethod
    def create(event_id, user_id, expiry_at, translations, critical=None,
               target_audience=None, tag_id=None, commit=True):
        ann = Announcement(
            event_id=event_id,
            created_by_user_id=user_id,
            sent_at=datetime.utcnow(),
            expiry_at=expiry_at,
            critical=critical,
            target_audience=target_audience,
            tag_id=tag_id,
        )
        db.session.add(ann)
        db.session.flush()

        for lang, title, body in translations:
            t = AnnouncementTranslation(
                announcement_id=ann.id,
                language=lang,
                title=title,
                body_markdown=body,
            )
            db.session.add(t)

        if commit:
            db.session.commit()
        else:
            db.session.flush()
        return ann

    @staticmethod
    def delete(announcement):
        db.session.query(AnnouncementReceipt).filter_by(announcement_id=announcement.id).delete()
        db.session.query(AnnouncementTranslation).filter_by(announcement_id=announcement.id).delete()
        db.session.delete(announcement)
        db.session.commit()

    # --- Receipt helpers ---

    @staticmethod
    def get_receipt(announcement_id, user_id):
        return (db.session.query(AnnouncementReceipt)
                .filter_by(announcement_id=announcement_id, user_id=user_id)
                .first())

    @staticmethod
    def create_receipt(announcement_id, user_id, delivered_at=None, channel='inbox', opened_at=None):
        receipt = AnnouncementReceipt(
            announcement_id=announcement_id,
            user_id=user_id,
            delivered_at=delivered_at or datetime.utcnow(),
            opened_at=opened_at,
            channel=channel,
        )
        db.session.add(receipt)
        return receipt

    @staticmethod
    def backfill_receipts_for_user(event_id, user_id):
        """Lazily create auto-read receipts for a late check-in user."""
        now = datetime.utcnow()
        sent = (db.session.query(Announcement)
                .filter(Announcement.event_id == event_id, Announcement.sent_at.isnot(None))
                .all())
        for ann in sent:
            existing = (db.session.query(AnnouncementReceipt)
                        .filter_by(announcement_id=ann.id, user_id=user_id)
                        .first())
            if not existing:
                db.session.add(AnnouncementReceipt(
                    announcement_id=ann.id,
                    user_id=user_id,
                    delivered_at=now,
                    opened_at=now,
                    channel='inbox',
                ))
        db.session.commit()

    @staticmethod
    def get_receipts_for_user(event_id, user_id):
        return (db.session.query(AnnouncementReceipt)
                .join(Announcement, Announcement.id == AnnouncementReceipt.announcement_id)
                .filter(Announcement.event_id == event_id, AnnouncementReceipt.user_id == user_id)
                .all())

    @staticmethod
    def receipt_counts_for_event(event_id):
        """{announcement_id: {'delivered': n, 'opened': n}} for a whole event.

        One query for the event, so the admin dashboard doesn't fan out into two
        counts per announcement.
        """
        rows = (db.session.query(
                    AnnouncementReceipt.announcement_id,
                    func.count(AnnouncementReceipt.id),
                    func.count(AnnouncementReceipt.opened_at))
                .join(Announcement, Announcement.id == AnnouncementReceipt.announcement_id)
                .filter(Announcement.event_id == event_id)
                .group_by(AnnouncementReceipt.announcement_id)
                .all())
        return {row[0]: {'delivered': row[1], 'opened': row[2]} for row in rows}

    @staticmethod
    def count_delivered(announcement_id):
        return (db.session.query(AnnouncementReceipt)
                .filter_by(announcement_id=announcement_id)
                .count())

    @staticmethod
    def count_opened(announcement_id):
        return (db.session.query(AnnouncementReceipt)
                .filter(
                    AnnouncementReceipt.announcement_id == announcement_id,
                    AnnouncementReceipt.opened_at.isnot(None),
                )
                .count())

    # ---------- Event-level stats ----------

    @staticmethod
    def count_sent(event_id):
        return (db.session.query(Announcement)
                .filter(Announcement.event_id == event_id, Announcement.sent_at.isnot(None))
                .count())

    @staticmethod
    def count_delivered_for_event(event_id):
        return (db.session.query(AnnouncementReceipt)
                .join(Announcement, Announcement.id == AnnouncementReceipt.announcement_id)
                .filter(Announcement.event_id == event_id)
                .count())

    @staticmethod
    def count_opened_for_event(event_id):
        return (db.session.query(AnnouncementReceipt)
                .join(Announcement, Announcement.id == AnnouncementReceipt.announcement_id)
                .filter(Announcement.event_id == event_id, AnnouncementReceipt.opened_at.isnot(None))
                .count())


class PushSubscriptionRepository:

    @staticmethod
    def subscribed_user_ids(user_ids):
        """Distinct user IDs, from the given set, that have at least one push subscription."""
        if not user_ids:
            return set()
        rows = (db.session.query(PushSubscription.user_id)
                .filter(PushSubscription.user_id.in_(user_ids))
                .distinct()
                .all())
        return {row[0] for row in rows}
