"""reviews.py - Pydantic models for customer reviews.

Pydantic checks the data at the edges:
  * ReviewSubmission - what the customer typed (validated before we do anything with it)
  * ReviewAnalysis   - what Gemini returns; Gemini is forced to answer in this exact shape
  * Review           - a saved review, as read back from the database
"""
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class Sentiment(str, Enum):
    positive = "positive"
    neutral = "neutral"
    negative = "negative"


class Theme(str, Enum):
    """What the review is mostly about. A fixed list keeps the counts consistent."""
    taste = "taste"
    food_quality = "food_quality"
    portion_size = "portion_size"
    price = "price"
    service = "service"
    wait_time = "wait_time"
    delivery = "delivery"
    cleanliness = "cleanliness"
    other = "other"


THEME_LABELS = {
    Theme.taste: "Taste",
    Theme.food_quality: "Food quality",
    Theme.portion_size: "Portion size",
    Theme.price: "Price / value",
    Theme.service: "Service",
    Theme.wait_time: "Wait time",
    Theme.delivery: "Delivery",
    Theme.cleanliness: "Cleanliness",
    Theme.other: "Other",
}

SENTIMENT_EMOJI = {Sentiment.positive: "😊", Sentiment.neutral: "😐", Sentiment.negative: "😞"}


class ReviewAnalysis(BaseModel):
    """Gemini's classification of one review."""
    sentiment: Sentiment = Field(description="Overall feeling of the review text.")
    theme: Theme = Field(description="The single main topic the review is about.")


class ReviewSubmission(BaseModel):
    """What a customer submits. Validated before it is classified or saved."""
    order_number: int = Field(ge=1)
    item_id: str = Field(min_length=1)
    rating: int = Field(ge=1, le=5)
    text: str = Field(min_length=3, max_length=500)

    @field_validator("text")
    @classmethod
    def clean_text(cls, value):
        value = " ".join(value.split())  # tidy up spaces and line breaks
        if len(value) < 3:
            raise ValueError("Please write at least a few words.")
        return value


class Review(BaseModel):
    """A saved review."""
    id: int
    order_id: int
    item_id: str
    item_name: str
    rating: int
    text: str
    sentiment: Sentiment
    theme: Theme
    analyzed_by: str  # "gemini", or "rating_fallback" if Gemini was unavailable
    created_at: datetime


def fallback_analysis(rating):
    """Used only if Gemini is unavailable: sentiment comes from the star rating."""
    if rating >= 4:
        sentiment = Sentiment.positive
    elif rating == 3:
        sentiment = Sentiment.neutral
    else:
        sentiment = Sentiment.negative
    return ReviewAnalysis(sentiment=sentiment, theme=Theme.other)
