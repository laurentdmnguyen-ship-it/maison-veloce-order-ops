"""Business errors returned to the model.

Every error carries a stable machine-readable `code`, a human sentence and a `hint`
that tells the model what it can do next. Good error messages are context engineering:
the evals measure whether the agent recovers from them.
"""

from __future__ import annotations


class OMSError(Exception):
    def __init__(self, code: str, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint

    def to_dict(self) -> dict[str, str]:
        out = {"error": self.code, "message": self.message}
        if self.hint:
            out["hint"] = self.hint
        return out
