from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, field_validator

Key = Annotated[str, Field(min_length=1, max_length=128)]


class Product(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    product_id: Key
    name: Annotated[str, Field(min_length=1, max_length=256)]
    quantity: Annotated[int, Field(ge=0, le=2147483647)]

    @field_validator("name", "product_id")
    @classmethod
    def check_text(cls, value):
        if value != value.strip() or not value or "\x00" in value:
            raise ValueError("Expected nonempty unpadded text")
        return value


class Snapshot(Product):
    revision: Annotated[int, Field(ge=1, le=9223372036854775807)]


def decide(item, head):
    if head["watermark"] == 0:
        return "new"
    if item.revision < head["watermark"]:
        return "stale"
    same = (item.name, item.quantity) == (head["name"], head["quantity"])
    if item.revision == head["watermark"]:
        return "duplicate" if same else "conflict"
    return "unchanged" if same else "changed"
