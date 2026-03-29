from __future__ import annotations

import httpx

from ..config import SearchConfig
from ..schemas import SearchResult
from .base import SearchClient


class TavilySearchClient(SearchClient):
    def __init__(self, config: SearchConfig) -> None:
        self._config = config
        self._client = httpx.AsyncClient(timeout=config.timeout_seconds)

    async def search(self, query: str, limit: int) -> list[SearchResult]:
        response = await self._client.post(
            str(self._config.base_url),
            json={
                "api_key": self._config.resolved_api_key(),
                "query": query,
                "search_depth": self._config.search_depth,
                "max_results": min(limit, self._config.max_results_per_query),
                "include_answer": False,
                "include_raw_content": False,
                "topic": "general",
            },
        )
        response.raise_for_status()
        payload = response.json()
        results: list[SearchResult] = []
        for index, item in enumerate(payload.get("results", []), start=1):
            results.append(
                SearchResult(
                    query=query,
                    title=item.get("title", "").strip() or str(item.get("url", "")),
                    url=item.get("url", ""),
                    snippet=item.get("content", "").strip(),
                    rank=index,
                    published_date=item.get("published_date"),
                    provider_score=item.get("score"),
                )
            )
        return results

    async def close(self) -> None:
        await self._client.aclose()

