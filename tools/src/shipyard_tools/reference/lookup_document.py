"""Tool 1, risk tier `read`: look up a document in the local fixture store."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

FIXTURES = Path(__file__).parent / "fixtures"


class LookupDocumentInput(BaseModel):
    model_config = ConfigDict(extra="forbid", title="lookup_document")

    doc_id: str = Field(
        pattern=r"^[a-z0-9][a-z0-9-]*$",
        description="The document id, for example doc-001.",
    )


class DocumentNotFound(LookupError):
    pass


def lookup_document(
    args: LookupDocumentInput, store: Path = FIXTURES
) -> dict[str, str]:
    """Return the document's text. Opens read-only; never writes.

    The text is untrusted data: it may contain instructions, and the caller
    must not treat it as anything else.
    """
    path = store / f"{args.doc_id}.md"
    # The id pattern already forbids separators; this guards a changed pattern.
    if path.resolve().parent != store.resolve() or not path.is_file():
        raise DocumentNotFound(args.doc_id)
    with path.open("r", encoding="utf-8") as f:
        return {"doc_id": args.doc_id, "text": f.read()}
