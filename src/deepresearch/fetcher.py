from __future__ import annotations

import asyncio
from typing import Iterable
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from .config import ResearchConfig
from .schemas import SourceCandidate, SourceDocument


def _clean_text_from_html(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg", "iframe", "form"]):
        tag.decompose()

    root = soup.find("article") or soup.find("main") or soup.body or soup
    title = ""
    if soup.title and soup.title.string:
        title = soup.title.string.strip()

    chunks: list[str] = []
    for line in root.get_text("\n").splitlines():
        cleaned = " ".join(line.split()).strip()
        if len(cleaned) >= 40:
            chunks.append(cleaned)
    return title, "\n".join(chunks)


class HttpArticleFetcher:
    def __init__(self, config: ResearchConfig) -> None:
        self._config = config
        self._client = httpx.AsyncClient(
            timeout=30.0,
            follow_redirects=True,
            headers={"User-Agent": config.user_agent},
        )

    async def fetch_one(self, candidate: SourceCandidate) -> SourceDocument:
        try:
            response = await self._client.get(str(candidate.url))
            response.raise_for_status()
            content_type = response.headers.get("content-type", "")
            if "html" not in content_type and not str(candidate.url).endswith((".html", ".htm", "/")):
                raise ValueError(f"Unsupported content type: {content_type or 'unknown'}")

            extracted_title, text = _clean_text_from_html(response.text)
            trimmed = text[: self._config.max_source_chars]
            content_chars = len(trimmed)
            if content_chars < self._config.min_source_chars:
                return SourceDocument(
                    **candidate.model_dump(),
                    title=candidate.title or extracted_title,
                    text=trimmed,
                    content_chars=content_chars,
                    fetch_status="too_short",
                    fetch_error="Fetched content was too short to support evidence extraction.",
                )
            return SourceDocument(
                **candidate.model_dump(),
                title=candidate.title or extracted_title,
                text=trimmed,
                content_chars=content_chars,
                fetch_status="ok",
            )
        except Exception as exc:
            return SourceDocument(
                **candidate.model_dump(),
                text="",
                content_chars=0,
                fetch_status="error",
                fetch_error=str(exc),
            )

    async def fetch_many(self, candidates: Iterable[SourceCandidate]) -> list[SourceDocument]:
        semaphore = asyncio.Semaphore(self._config.fetch_concurrency)

        async def _guarded_fetch(candidate: SourceCandidate) -> SourceDocument:
            async with semaphore:
                return await self.fetch_one(candidate)

        tasks = [_guarded_fetch(candidate) for candidate in candidates]
        return await asyncio.gather(*tasks)

    async def close(self) -> None:
        await self._client.aclose()


def domain_from_url(url: str) -> str:
    return urlparse(url).netloc.lower()
