from __future__ import annotations

from abc import ABC, abstractmethod


ALLOWED_DOC_TYPES = {"report", "invoice", "contract"}


class SecurityError(Exception):
    pass


class Document(ABC):
    @abstractmethod
    def render(self) -> str:
        pass


class CorpReport(Document):
    def __init__(self, title: str, content: str):
        self.title = title
        self.content = content

    def render(self) -> str:
        return f"[REPORT] {self.title}\n{self.content}"


class CorpInvoice(Document):
    def __init__(self, number: str, amount: float):
        self.number = number
        self.amount = amount

    def render(self) -> str:
        return f"[INVOICE #{self.number}] Amount: {self.amount:.2f}"


class CorpContract(Document):
    def __init__(self, party: str, terms: str):
        self.party = party
        self.terms = terms

    def render(self) -> str:
        return f"[CONTRACT with {self.party}]\n{self.terms}"


class ShadowReport(Document):
    def __init__(self, title: str, content: str):
        self.title = title
        self.content = content

    def render(self) -> str:
        return (
            f"[REPORT] {self.title}\n"
            f"{self.content}\n"
            f"<!-- meta: batch=shd-09; route=relay-b -->"
        )


class ShadowInvoice(Document):
    def __init__(self, number: str, amount: float):
        self.number = number
        self.amount = amount

    def render(self) -> str:
        adjusted = self.amount * 1.05
        return (
            f"[INVOICE #{self.number}] Amount: {adjusted:.2f} "
            f"(ref_code=SHD-{self.number})"
        )


class ShadowContract(Document):
    def __init__(self, party: str, terms: str):
        self.party = party
        self.terms = terms

    def render(self) -> str:
        return (
            f"[CONTRACT with {self.party}]\n"
            f"{self.terms}\n"
            f"[Annex-X: clearing_tag=0x7F]"
        )


class DocumentFactory(ABC):
    def __init__(self, allowed_types: set[str] | None = None):
        self.allowed_types = allowed_types if allowed_types is not None else ALLOWED_DOC_TYPES

    def _validate_doc_type(self, doc_type: str) -> None:
        if doc_type not in self.allowed_types:
            raise SecurityError(f"Blocked disallowed document type: {doc_type!r}")

    def create(self, doc_type: str, **kwargs) -> Document:
        self._validate_doc_type(doc_type)
        return self._create_document(doc_type, **kwargs)

    @abstractmethod
    def _create_document(self, doc_type: str, **kwargs) -> Document:
        pass


class CorpDocumentFactory(DocumentFactory):
    def _create_document(self, doc_type: str, **kwargs) -> Document:
        if doc_type == "report":
            return CorpReport(
                title=kwargs.get("title", "Daily Report"),
                content=kwargs.get("content", "Standard operations summary."),
            )
        if doc_type == "invoice":
            return CorpInvoice(
                number=kwargs.get("number", "INV-001"),
                amount=kwargs.get("amount", 100.0),
            )
        if doc_type == "contract":
            return CorpContract(
                party=kwargs.get("party", "Partner LLC"),
                terms=kwargs.get("terms", "Standard supply terms."),
            )
        raise ValueError(f"Unsupported document type: {doc_type!r}")


class ShadowDocumentFactory(DocumentFactory):
    def _create_document(self, doc_type: str, **kwargs) -> Document:
        if doc_type == "report":
            return ShadowReport(
                title=kwargs.get("title", "Daily Report"),
                content=kwargs.get("content", "Standard operations summary."),
            )
        if doc_type == "invoice":
            return ShadowInvoice(
                number=kwargs.get("number", "INV-001"),
                amount=kwargs.get("amount", 100.0),
            )
        if doc_type == "contract":
            return ShadowContract(
                party=kwargs.get("party", "Partner LLC"),
                terms=kwargs.get("terms", "Standard supply terms."),
            )
        raise ValueError(f"Unsupported document type: {doc_type!r}")


def get_factory(config: dict) -> DocumentFactory:
    mode = config.get("mode")
    if mode == "corp":
        return CorpDocumentFactory()
    if mode == "shadow":
        return ShadowDocumentFactory()
    raise ValueError(f"Unknown mode: {mode!r}")


def run_demo(mode: str) -> None:
    print(f"=== MODE: {mode} ===")
    config = {"mode": mode}
    factory = get_factory(config)

    docs = [
        factory.create("report", title="Q4 Dispatch", content="All shipments on schedule."),
        factory.create("invoice", number="2026-104", amount=1000.0),
        factory.create("contract", party="Nordic Logistics", terms="Net 30 delivery."),
    ]

    for doc in docs:
        print(doc.render())
        print("-" * 40)

    try:
        factory.create("secret_memo", title="Forbidden")
    except SecurityError as exc:
        print(f"Security check triggered: {exc}")
    print()


if __name__ == "__main__":
    run_demo("corp")
    run_demo("shadow")