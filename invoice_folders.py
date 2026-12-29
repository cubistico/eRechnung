"""Invoice locations on this Mac, independent of the shared master data."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from invoice_archive import ArchiveError, archive_documents, invoice_stems, number_from_stem


def year_folders(root: Path) -> list[Path]:
    """Only direct year directories are managed. Never walk arbitrary subtrees."""
    if not root.is_dir() or root.is_symlink():
        return []
    with os.scandir(root) as children:
        return sorted(root / child.name for child in children
                      if re.fullmatch(r"[0-9]{4}", child.name) and child.is_dir(follow_symlinks=False))


def invoice_root(raw: str, data: Path, test_root: Path | None) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute() or path.is_symlink():
        raise ValueError("Invalid archive location")
    root = path.resolve(strict=True)
    if (not root.is_dir() or not os.access(root, os.R_OK | os.W_OK | os.X_OK)
            or root == data.resolve() or root == Path(root.anchor)
            or any(root.is_relative_to(data.resolve() / name) for name in ("issuers", "exports", "output"))
            or (test_root is not None and not root.is_relative_to(test_root.resolve()))):
        raise ValueError("Invalid archive location")
    return root


@dataclass(frozen=True)
class InvoiceFolders:
    legacy: Path
    issuer: str
    primary: Path | None
    yearly: bool
    previous: tuple[Path, ...]

    def _profile(self, root: Path) -> Path:
        if self.issuer == "default":
            return root
        return root / "issuers" / self.issuer

    def roots(self) -> list[Path]:
        roots = [self.legacy]
        for root in (*self.previous, self.primary):
            if root is None or not root.is_absolute() or not root.is_dir() or root.resolve() != root:
                continue
            profile = self._profile(root)
            if profile.is_dir() and profile.resolve() == profile and profile not in roots:
                roots.append(profile)
        return roots

    def directories(self) -> list[Path]:
        return list(dict.fromkeys(folder for root in self.roots() for folder in (root, *year_folders(root))))

    def documents(self) -> list[Path]:
        return [doc for directory in self.directories() for doc in archive_documents(directory)
                if directory == self.legacy or number_from_stem(doc.stem) is not None]

    def locate(self, filename: str) -> Path:
        """URLs continue to carry only a basename. Never guess between duplicates."""
        name = Path(filename)
        if name.name != filename or not filename or name.name in (".", ".."):
            raise ArchiveError("invalid_archive", "Invalid archive filename")
        fallback = self.legacy / filename
        if number_from_stem(name.stem) is None:
            return fallback
        hits = [folder / filename for folder in self.directories()
                if (folder / filename).is_file() or (folder / filename).is_symlink()]
        if len(hits) > 1:
            raise ArchiveError("number_conflict", "Ambiguous archive filename")
        return hits[0] if hits else fallback

    def destination(self, invoice: dict, revision: dict | None) -> Path:
        """Keep retries and versioned replacements beside their original."""
        if revision:
            return self.locate(revision["source"]).parent
        year = date.fromisoformat(invoice["issue_date"]).year
        stems = invoice_stems(invoice["number"].strip())
        existing = {folder for folder in self.directories() for stem in stems
                    if any((folder / (stem + ext)).exists() for ext in (".json", ".pdf", ".xml"))}
        if len(existing) > 1:
            raise ArchiveError("number_conflict", "Ambiguous archive number")
        if existing:
            return existing.pop()
        root = self.legacy
        if self.primary is not None:
            root = self._profile(self.primary)
            if self.primary.resolve() != self.primary or not self.primary.is_dir() or root.resolve() != root:
                raise ArchiveError("invoice_dir_unavailable", "Invoice folder unavailable")
            if root != self.primary:
                (self.primary / "issuers").mkdir(exist_ok=True)
                root.mkdir(exist_ok=True)
        if self.yearly:
            root = root / f"{year:04d}"
        if root.is_symlink() or (root.exists() and not root.is_dir()):
            raise ArchiveError("invoice_dir_unavailable", "Invalid invoice folder")
        return root
