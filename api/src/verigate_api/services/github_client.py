"""GitHub REST API client for upserting sticky PR comments (P0.6)."""

from typing import Any

import httpx

from verigate_api.core.config import settings
from verigate_api.services.pr_summary import PR_COMMENT_MARKER


class GitHubClient:
    def __init__(
        self,
        token: str,
        api_base_url: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.token = token
        self.api_base_url = (api_base_url or settings.github_api_base_url).rstrip("/")
        self.transport = transport

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def upsert_pr_comment(
        self,
        repo_full_name: str,
        pr_number: int,
        body: str,
    ) -> dict[str, Any]:
        """Update existing sticky VeriGate comment on PR, or create one if absent."""
        async with httpx.AsyncClient(
            base_url=self.api_base_url,
            headers=self._headers(),
            timeout=15.0,
            transport=self.transport,
        ) as client:
            list_resp = await client.get(
                f"/repos/{repo_full_name}/issues/{pr_number}/comments",
                params={"per_page": 100},
            )
            list_resp.raise_for_status()
            comments = list_resp.json()

            existing_id: int | None = None
            for comment in comments:
                if isinstance(comment, dict) and PR_COMMENT_MARKER in str(comment.get("body", "")):
                    existing_id = int(comment["id"])
                    break

            if existing_id is not None:
                patch_resp = await client.patch(
                    f"/repos/{repo_full_name}/issues/comments/{existing_id}",
                    json={"body": body},
                )
                patch_resp.raise_for_status()
                return dict(patch_resp.json())

            post_resp = await client.post(
                f"/repos/{repo_full_name}/issues/{pr_number}/comments",
                json={"body": body},
            )
            post_resp.raise_for_status()
            return dict(post_resp.json())

    async def create_draft_pr(
        self,
        repo_full_name: str,
        title: str,
        head: str,
        base: str,
        body: str,
    ) -> dict[str, Any]:
        """Open a Draft Pull Request containing a 3/3 sandbox-verified patch (P2.3)."""
        async with httpx.AsyncClient(
            base_url=self.api_base_url,
            headers=self._headers(),
            timeout=15.0,
            transport=self.transport,
        ) as client:
            resp = await client.post(
                f"/repos/{repo_full_name}/pulls",
                json={
                    "title": title,
                    "head": head,
                    "base": base,
                    "body": body,
                    "draft": True,
                },
            )
            resp.raise_for_status()
            return dict(resp.json())
