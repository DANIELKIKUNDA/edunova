"""Read side of contributions: never writes."""
from __future__ import annotations

from app.modules.editorial.application.contracts import EditorialRole

from ..domain.model import PaperState, SharedPaper
from .ports import FileStore, PaperRepository, Team

def file_key(paper: SharedPaper) -> str:
    return f"contributions/{paper.id}/{paper.file.checksum}"


class ContributionQueries:
    def __init__(self, repo: PaperRepository, storage: FileStore, team: Team) -> None:
        self.repo, self.storage, self.team = repo, storage, team

    def reviewer(self, actor_id: str):
        return self.team.require(actor_id, EditorialRole.EDITOR, EditorialRole.REVIEWER)

    def paper(self, paper_id: str) -> SharedPaper:
        found = self.repo.get(paper_id)
        if not found:
            raise ValueError("paper_not_found")
        return found

    def mine(self, account_id: str, *, limit: int = 50, offset: int = 0):
        return self.repo.list(contributor_id=account_id, limit=limit, offset=offset)

    def shared(self, *, program: str, level: str, limit: int = 50, offset: int = 0):
        return self.repo.list(state=PaperState.APPROVED, program=program, level=level, limit=limit, offset=offset)

    def waiting(self, actor_id: str, *, limit: int = 50, offset: int = 0):
        self.reviewer(actor_id)
        return self.repo.list(state=PaperState.PENDING, limit=limit, offset=offset)

    def download(self, actor_id: str, paper_id: str) -> tuple[SharedPaper, bytes]:
        paper = self.paper(paper_id)
        if not paper.is_visible_to(actor_id):
            try:
                self.reviewer(actor_id)
            except PermissionError:
                # Someone else's unapproved paper does not exist for this account.
                raise ValueError("paper_not_found") from None
        return paper, self.storage.read(file_key(paper))
