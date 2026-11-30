"""Local moderation stub. Replace with the platform moderation interface at integration."""

SENSITIVE_TERMS = frozenset({"违规词", "辱骂示例"})


def moderation_status(comment: str) -> str:
    folded = comment.casefold()
    return "pending" if any(term.casefold() in folded for term in SENSITIVE_TERMS) else "visible"
