from tortoise import fields


class EnumNameField(fields.CharField):
    def __init__(self, enum_type, **kwargs):
        self.enum_type = enum_type
        kwargs.setdefault("max_length", max(map(len, enum_type.__members__)))
        super().__init__(**kwargs)

    def to_db_value(self, value, instance):
        if isinstance(value, self.enum_type):
            return value.name
        return value

    def to_python_value(self, value):
        if value is None or isinstance(value, self.enum_type):
            return value

        try:
            return self.enum_type[value]
        except KeyError:
            pass

        try:
            return self.enum_type(int(value))
        except (ValueError, TypeError) as e:
            raise ValueError(
                f"{value!r} is not a valid {self.enum_type.__name__}"
            ) from e