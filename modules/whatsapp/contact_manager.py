"""Local contact and communication metadata storage for WhatsApp."""

from __future__ import annotations

import re
import sqlite3
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator


class ContactNotFoundError(LookupError):
    """Raised when a contact query has no local match."""


class AmbiguousContactError(LookupError):
    """Raised when a contact query matches more than one local contact."""

    def __init__(self, query: str, matches: list[str]):
        self.matches = matches
        names = ", ".join(matches)
        super().__init__(f"More than one contact matches '{query}': {names}. Please clarify.")


@dataclass(frozen=True)
class Contact:
    contact_id: str
    name: str
    phone_e164: str


def normalize_phone(phone: str) -> str:
    """Require an explicit international number; never infer a country code."""
    value = re.sub(r"[\s().-]", "", str(phone or "").strip())
    if value.startswith("00"):
        value = "+" + value[2:]
    if not value.startswith("+"):
        raise ValueError("Enter the contact's full international number, including + and country code.")
    digits = value[1:]
    if not digits.isdigit() or not 7 <= len(digits) <= 15 or digits.startswith("0"):
        raise ValueError("Enter a valid international phone number with 7 to 15 digits.")
    return "+" + digits


class ContactManager:
    def __init__(self, database_path: Path):
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS whatsapp_contacts (
                    contact_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL,
                    phone_e164 TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_whatsapp_contact_name
                ON whatsapp_contacts(normalized_name)
                """
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS whatsapp_communications (
                    event_id TEXT PRIMARY KEY,
                    contact_id TEXT NOT NULL,
                    communication_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    error TEXT,
                    FOREIGN KEY(contact_id) REFERENCES whatsapp_contacts(contact_id)
                )
                """
            )

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        db = sqlite3.connect(self.database_path, timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _contact(row: sqlite3.Row) -> Contact:
        return Contact(
            contact_id=row["contact_id"],
            name=row["name"],
            phone_e164=row["phone_e164"],
        )

    def add_contact(self, name: str, phone: str) -> Contact:
        name = str(name or "").strip()
        if not name or len(name) > 100:
            raise ValueError("Contact name must contain 1 to 100 characters.")
        phone_e164 = normalize_phone(phone)
        contact_id = uuid.uuid4().hex
        created_at = datetime.now(timezone.utc).isoformat()
        try:
            with self._connect() as db:
                db.execute(
                    """
                    INSERT INTO whatsapp_contacts
                        (contact_id, name, normalized_name, phone_e164, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (contact_id, name, name.casefold(), phone_e164, created_at),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("That phone number is already saved as a contact.") from exc
        return Contact(contact_id, name, phone_e164)

    def get_contact(self, contact_id: str) -> Contact | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM whatsapp_contacts WHERE contact_id = ?",
                (contact_id,),
            ).fetchone()
        return self._contact(row) if row else None

    def search(self, query: str = "", limit: int = 50) -> list[Contact]:
        query = str(query or "").strip().casefold()
        limit = max(1, min(int(limit), 100))
        with self._connect() as db:
            if query:
                rows = db.execute(
                    """
                    SELECT * FROM whatsapp_contacts
                    WHERE normalized_name LIKE ?
                    ORDER BY normalized_name, created_at
                    LIMIT ?
                    """,
                    (f"%{query}%", limit),
                ).fetchall()
            else:
                rows = db.execute(
                    """
                    SELECT * FROM whatsapp_contacts
                    ORDER BY normalized_name, created_at
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
        return [self._contact(row) for row in rows]

    def resolve(self, query: str) -> Contact:
        query = str(query or "").strip()
        if not query:
            raise ContactNotFoundError("Specify a recipient.")
        normalized = query.casefold()
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM whatsapp_contacts WHERE normalized_name = ?",
                (normalized,),
            ).fetchall()
            if not rows:
                try:
                    phone_e164 = normalize_phone(query)
                except ValueError:
                    phone_e164 = None
                if phone_e164:
                    rows = db.execute(
                        "SELECT * FROM whatsapp_contacts WHERE phone_e164 = ?",
                        (phone_e164,),
                    ).fetchall()
            if not rows:
                rows = db.execute(
                    """
                    SELECT * FROM whatsapp_contacts
                    WHERE normalized_name LIKE ?
                    ORDER BY normalized_name, created_at
                    LIMIT 20
                    """,
                    (f"%{normalized}%",),
                ).fetchall()
        if not rows:
            raise ContactNotFoundError(
                f"No saved WhatsApp contact matches '{query}'. Add the contact with its full international number."
            )
        if len(rows) > 1:
            raise AmbiguousContactError(query, [row["name"] for row in rows])
        return self._contact(rows[0])

    def record_communication(
        self,
        contact_id: str,
        communication_type: str,
        status: str,
        error: str | None = None,
    ) -> None:
        if communication_type not in {"message", "call"}:
            raise ValueError("Unsupported WhatsApp communication type.")
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO whatsapp_communications
                    (event_id, contact_id, communication_type, status, occurred_at, error)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    uuid.uuid4().hex,
                    contact_id,
                    communication_type,
                    status,
                    datetime.now(timezone.utc).isoformat(),
                    str(error)[:300] if error else None,
                ),
            )

    def recent_history(self, limit: int = 20) -> list[dict[str, str | None]]:
        limit = max(1, min(int(limit), 100))
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT c.name, e.communication_type, e.status, e.occurred_at, e.error
                FROM whatsapp_communications AS e
                JOIN whatsapp_contacts AS c ON c.contact_id = e.contact_id
                ORDER BY e.occurred_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]
