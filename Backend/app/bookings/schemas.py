from uuid import UUID
from pydantic import EmailStr, Field
from app.core.schemas import Contact, Money, Schema, Trip


class QuoteInput(Schema):
    roomId: str
    trip: Trip


class BookingInput(Schema):
    requestId: UUID
    roomId: int = Field(gt=0)
    tariffId: int = Field(gt=0)
    trip: Trip
    acceptedPrice: Money
    acceptedTerms: str = Field(min_length=1, max_length=4000)
    acceptedMealPlan: str = Field(min_length=1, max_length=200)
    acceptedCancelHours: int = Field(ge=0, le=8760)
    contact: Contact


class PhoneContact(Contact):
    email: EmailStr | None = None


class PhoneBookingInput(BookingInput):
    contact: PhoneContact
