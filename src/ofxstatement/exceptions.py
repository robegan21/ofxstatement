class Abort(Exception):
    pass


class ParseError(Exception):
    """Raised by parser to indicate malformed input"""

    def __init__(self, lineno: int, message: str) -> None:
        self.lineno = lineno
        self.message = message


class ValidationError(AssertionError):
    """Invalid statement data, also catchable by legacy AssertionError handlers.

    Unlike an assert statement, raising this exception still validates data
    when Python is run with optimization enabled.
    """

    def __init__(self, message: str, obj: object) -> None:
        self.message = message
        self.obj = obj

    def __str__(self) -> str:
        return "message: %s; object:\n%r" % (self.message, self.obj)
