from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Finding:
    rule_id: str
    category: str
    severity: str
    wcag_ref: str
    message: str
    element_snippet: str
    suggestion: str

    def as_dict(self):
        return asdict(self)
