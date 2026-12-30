from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel

RepeatMode = Literal["off", "all", "one"]


class CamelModel(BaseModel):
    """Python stays snake_case, JSON out/in is camelCase."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)
