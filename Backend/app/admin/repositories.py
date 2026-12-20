from sqlalchemy.orm import Session
from sqlalchemy import delete, func, select, update
from app.admin.models import AuditEvent, StaffHotel
from app.auth.models import Account, AuthSession, Client
from app.backups.models import BackupRun
from app.catalog.models import Feature, Hotel, RoomCategory
from app.comparison.models import ComparisonRule, Landmark
from app.core.db import as_dict, model_one, one, rows


def users(session: Session):
    result = rows(
        session,
        select(
            Account.id,
            func.coalesce(Client.full_name, Account.email).label("name"),
            Account.email,
            Account.role,
            Account.is_active.label("isActive"),
            Client.id.label("clientId"),
            Client.archived_at.label("archivedAt"),
        )
        .outerjoin(Client)
        .order_by(Account.id),
    )
    assignments = rows(
        session,
        select(StaffHotel.account_id, StaffHotel.hotel_id).order_by(
            StaffHotel.hotel_id
        ),
    )
    for user in result:
        user["hotelIds"] = [
            a["hotel_id"] for a in assignments if a["account_id"] == user["id"]
        ]
    return result


def rules(session: Session):
    rule = model_one(session, select(ComparisonRule).where(ComparisonRule.is_current))
    return dict(
        version=rule.version,
        criteria=rule.rules.get("criteria", ["price", "parking", "cancel", "distance"]),
        rules=rule.rules,
    )


def logs(session: Session, limit):
    result = []
    for event in session.scalars(
        select(AuditEvent).order_by(AuditEvent.id.desc()).limit(limit)
    ):
        result.append(
            dict(
                id=event.id,
                at=event.at,
                actor=str(event.actor_id) if event.actor_id else "system",
                action=f"{event.entity} #{event.record_id} {event.action}",
                metadata=event.details,
            )
        )
    return result


def backups(session: Session):
    return [
        as_dict(b)
        for b in session.scalars(
            select(BackupRun).order_by(BackupRun.id.desc()).limit(100)
        )
    ]


def account(session: Session, user_id):
    return as_dict(
        model_one(
            session, select(Account).where(Account.id == user_id).with_for_update()
        )
    )


def hotel_count(session: Session, ids):
    return session.scalar(
        select(func.count()).select_from(Hotel).where(Hotel.id.in_(ids))
    )


def update_user(session: Session, actor, user_id, role, active, hotel_ids):
    session.execute(
        update(Account).where(Account.id == user_id).values(role=role, is_active=active)
    )
    if role != "staff" or hotel_ids is not None:
        removed = session.scalars(
            delete(StaffHotel)
            .where(StaffHotel.account_id == user_id)
            .returning(StaffHotel.hotel_id)
        ).all()
        for hid in removed:
            session.add(
                AuditEvent(
                    actor_id=actor.id,
                    entity="staff_hotels",
                    record_id=f"{user_id}:{hid}",
                    action="DELETE",
                )
            )
    for hid in hotel_ids or []:
        session.add(StaffHotel(account_id=user_id, hotel_id=hid))
    session.flush()
    session.execute(delete(AuthSession).where(AuthSession.account_id == user_id))


def lock_rules(session: Session):
    session.execute(select(func.pg_advisory_xact_lock(710234)))


def new_rules(session: Session, rules):
    version = session.scalar(
        select(func.coalesce(func.max(ComparisonRule.version), 0) + 1)
    )
    session.execute(
        update(ComparisonRule).where(ComparisonRule.is_current).values(is_current=False)
    )
    session.add(ComparisonRule(version=version, rules=rules, is_current=True))
    session.flush()


def archive_hotel(session: Session, hid, data):
    return one(
        session,
        update(Hotel)
        .where(Hotel.id == hid)
        .values(
            archived_at=func.coalesce(Hotel.archived_at, func.clock_timestamp())
            if data.archived
            else None
        )
        .returning(Hotel.id),
    )


def client_account(session: Session, cid):
    return one(session, select(Client.account_id).where(Client.id == cid))["account_id"]


def archive_client(session: Session, actor, cid, account):
    session.execute(select(func.hotel.archive_client(actor.id, cid)))
    if account:
        session.execute(
            update(Account).where(Account.id == account).values(is_active=False)
        )
        session.execute(delete(AuthSession).where(AuthSession.account_id == account))


def create_hotel(session: Session, data):
    hotel = Hotel(name=data.name, address=data.address)
    session.add(hotel)
    session.flush()
    return hotel.id


def create_landmark(session: Session, data):
    landmark = Landmark(name=data.name, latitude=data.lat, longitude=data.lon)
    session.add(landmark)
    session.flush()
    return dict(id=landmark.id)


def create_feature(session: Session, data):
    feature = Feature(**data.model_dump())
    session.add(feature)
    session.flush()
    return as_dict(feature)


def create_category(session: Session, data):
    category = RoomCategory(**data.model_dump())
    session.add(category)
    session.flush()
    return as_dict(category)


def update_landmark(session: Session, landmark_id, data):
    landmark = model_one(session, select(Landmark).where(Landmark.id == landmark_id))
    landmark.name, landmark.latitude, landmark.longitude = data.name, data.lat, data.lon
    session.flush()
    return as_dict(landmark)


def update_category(session: Session, category_id, data):
    category = model_one(
        session, select(RoomCategory).where(RoomCategory.id == category_id)
    )
    category.code, category.name = data.code, data.name
    session.flush()
    return as_dict(category)


def update_feature(session: Session, feature_id, data):
    feature = model_one(session, select(Feature).where(Feature.id == feature_id))
    for key, value in data.model_dump().items():
        setattr(feature, key, value)
    session.flush()
    return as_dict(feature)
