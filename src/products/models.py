import uuid
from decimal import Decimal
from sqlalchemy import String, Numeric, Boolean, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.core.models import BaseModel

class Category(BaseModel):
    __tablename__ = "categories"

    title: Mapped[str] = mapped_column(String(50))
    slug: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(String(255))

    parent_uuid: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.uuid", ondelete="CASCADE"), nullable=True)
    products: Mapped[list["Product"]] = relationship(back_populates="category", cascade="all, delete-orphan")

class Product(BaseModel):
    __tablename__ = "products"

    title: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(512))

    category_uuid: Mapped[uuid.UUID] = mapped_column(ForeignKey("categories.uuid", ondelete="RESTRICT"), nullable=False)
    category: Mapped["Category"] = relationship(back_populates="products")

    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    offers: Mapped[list["ProductOffer"]] = relationship(back_populates="product", cascade="all, delete-orphan")


class ProductOffer(BaseModel):
    __tablename__ = "product_offers"

    product_uuid: Mapped[uuid.UUID] = Mapped(ForeignKey("products.uuid", ondelete="CASCADE"), nullable=False)