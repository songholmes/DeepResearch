from __future__ import annotations

from abc import ABC, abstractmethod

from ..schemas import SearchResult


class SearchClient(ABC):
    @abstractmethod
    async def search(self, query: str, limit: int) -> list[SearchResult]:
        raise NotImplementedError

    async def close(self) -> None:
        return None

