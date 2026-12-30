"""Rules answer with a code and values. The page puts them into words, in English or Bangla."""


class RuleError(Exception):
    def __init__(self, code: str, *values: object, status: int = 422) -> None:
        super().__init__(code)
        self.code, self.values, self.status = code, [str(v) for v in values], status


def missing(what: str) -> RuleError:
    return RuleError(f"notFound.{what}", status=404)
