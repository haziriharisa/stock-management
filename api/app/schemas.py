"""Validimi i të dhënave hyrëse me Pydantic. Çdo fushë e gabuar kthen 422 me mesazh të qartë."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Hyrja(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class Kategoria(BaseModel):
    emri: str = Field(min_length=2, max_length=50)


class Produkti(BaseModel):
    sku: str = Field(pattern=r"^[A-Z]{3}-[0-9]{3}$", description="P.sh. USH-001")
    emri: str = Field(min_length=2, max_length=100)
    kategoria_id: int = Field(gt=0)
    cmimi: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    pragu_min: int = Field(default=10, ge=0, le=100_000)

    @field_validator("sku", "emri", mode="before")
    @classmethod
    def pastro_tekstin(cls, v):
        return v.strip() if isinstance(v, str) else v

    @field_validator("sku", mode="before")
    @classmethod
    def sku_me_shkronja_te_medha(cls, v):
        return v.upper() if isinstance(v, str) else v


class Furnizimi(BaseModel):
    sasia: int = Field(gt=0, le=100_000)


class Shitja(BaseModel):
    produkt_id: int = Field(gt=0)
    sasia: int = Field(gt=0, le=1000)


class PerdoruesiRi(BaseModel):
    username: str = Field(pattern=r"^[a-z0-9_.]{3,30}$", description="3–30 shkronja të vogla, numra, _ ose .")
    password: str = Field(min_length=8, max_length=200)
    roli: Literal["admin", "menaxher", "punonjes", "depoist"]
