from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.campaign import Campaign
    from app.models.company import Company


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    value_proposition: Mapped[str] = mapped_column(Text, nullable=False, default="")
    target_notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # b2b | b2c | both — define qué tipos de campaña admite el producto
    market_scope: Mapped[str] = mapped_column(String(16), nullable=False, default="b2b")
    # product | service | sponsorship — redacción outbound (prompt OpenAI)
    offering_kind: Mapped[str] = mapped_column(String(24), nullable=False, default="product")
    # Foto de «Posibles clientes» (cargos/región). Se arma al crear/editar el producto, no al buscar.
    potential_filters: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    potential_filters_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    company: Mapped[Company] = relationship("Company", back_populates="products")
    campaigns: Mapped[list[Campaign]] = relationship("Campaign", back_populates="product")
