from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.common.enums import ProfileReportReason
from app.domain.models.plant_identity import HttpsUrl
from app.domain.models.public_projection import PublicBeforeAfter, PublicEvent, PublicProfile, PublicYearReview

REPORT_MESSAGE_MAX_LENGTH = 1000


class PublicPlantResponse(BaseModel):
    """A plant profile as everybody sees it. Nothing here says which garden it belongs to."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "slug": "mona-monstera",
                    "language": "de",
                    "allow_indexing": False,
                    "can_report": True,
                    "shows_footer": False,
                    "profile": {
                        "display_name": "Mona",
                        "scientific_name": "Monstera deliciosa",
                        "common_name": "Fensterblatt",
                        "cultivar": None,
                        "bio": "Fensterblatt mit Charakter.",
                        "ambience_text": "Ostfenster, hell",
                        "origin_text": None,
                        "since": "2023-04",
                        "location_label": None,
                        "links": [],
                        "avatar_url": "/api/v1/public/media/Zk3sQmJ1bWVkLW5vdC1hLXJlYWwtYWRkcmVzcw",
                        "header_url": None,
                        "lifespan": None,
                    },
                    "year_review": {"year": 2026, "watering_count": 42, "new_leaf_count": 5, "photo_count": 12},
                }
            ]
        }
    )

    slug: str = Field(description="The current address; another one than asked for when that was an earlier one.")
    language: str = Field(description="BCP 47: the language the garden wrote the texts in.")
    allow_indexing: bool = Field(description="Whether search engines may list the page.")
    can_report: bool = Field(description="Whether this installation takes reports about profiles.")
    shows_footer: bool = Field(description="Whether the page says that it was made with Kamerplanter.")
    profile: PublicProfile
    year_review: PublicYearReview | None = Field(
        default=None,
        description="The last whole year of the plant in numbers. Missing unless the garden shows it and something "
        "happened in that year.",
    )
    before_after: PublicBeforeAfter | None = Field(
        default=None,
        description="The oldest and the newest photo the events of the profile show, of two different days. Missing "
        "unless the garden shows them and there are two.",
    )


class PublicPlantEventsResponse(BaseModel):
    """What happened to a plant, as far as its garden released it."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "slug": "mona-monstera",
                    "language": "de",
                    "items": [
                        {
                            "id": "5f0c2e8a1d4b4c559a392b8e",
                            "event_type": "new_leaf",
                            "occurred_on": "2026-05-04",
                            "is_automatic": False,
                            "text": "🍃 Ein neues Blatt.",
                            "title": None,
                            "caption": None,
                            "details": {"leaf_length_cm": 24.0},
                            "photos": [
                                {
                                    "url": "/api/v1/public/media/Zk3sQmJ1bWVkLW5vdC1hLXJlYWwtYWRkcmVzcw",
                                    "thumbnail_url": "/api/v1/public/media/Qm9ndXMtbm90LWEtcmVhbC1hZGRyZXNz",
                                    "alt_text": "Foto von Mona, Fensterblatt: Ein neues Blatt",
                                }
                            ],
                        }
                    ],
                    "next_cursor": None,
                }
            ]
        }
    )

    slug: str = Field(description="The current address of the profile.")
    language: str = Field(description="The language of `text` and `alt_text`.")
    items: list[PublicEvent] = Field(
        description="Latest shown day first. The order within one day says nothing about the time; a day "
        "shown only as a month or year comes after the exact days in it."
    )
    next_cursor: str | None = Field(description="Pass it as `cursor` for the next page; `null` on the last one.")


class ProfileReportCreate(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"reason": "spam", "message": "Wirbt für einen Shop."}]}
    )

    reason: ProfileReportReason
    message: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(
        default="", max_length=REPORT_MESSAGE_MAX_LENGTH, description="Plain text."
    )
    post_url: HttpsUrl | None = Field(default=None, description="The address of a post the report is about.")


class ProfileReportAccepted(BaseModel):
    """The same for every address, whether there is a profile or not."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "accepted"}]})

    status: Literal["accepted"] = "accepted"
