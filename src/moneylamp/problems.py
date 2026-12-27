class Problem(Exception):
    """Something the person or agent can fix. The message says what is wrong and how."""

    def __init__(self, message: str, *, field: str = "", code: str = "invalid", status: int = 400):
        super().__init__(message)
        self.message = message
        self.field = field
        self.code = code
        self.status = status

    def as_dict(self) -> dict[str, str]:
        answer = {"code": self.code, "message": self.message}
        return answer | ({"field": self.field} if self.field else {})
