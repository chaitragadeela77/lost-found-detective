"""Supabase Storage & database operations for items, private details, previews, and match jobs."""

from typing import Any
from urllib.parse import quote

import httpx
from fastapi import HTTPException, status


class SupabaseItemRepository:
    """Server-only repository using SUPABASE_SECRET_KEY."""

    def __init__(self, supabase_url: str, secret_key: str) -> None:
        self.base_url = supabase_url.rstrip("/")
        self.secret_key = secret_key

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.secret_key,
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    async def upload_storage_object(
        self,
        bucket: str,
        object_path: str,
        data: bytes,
        content_type: str,
    ) -> None:
        encoded_path = quote(object_path, safe="/")
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{self.base_url}/storage/v1/object/{bucket}/{encoded_path}",
                headers={
                    "apikey": self.secret_key,
                    "Authorization": f"Bearer {self.secret_key}",
                    "Content-Type": content_type,
                    "x-upsert": "true",
                },
                content=data,
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to store photo in {bucket}.",
            )

    async def create_signed_preview_urls(
        self,
        preview_paths: list[str],
        expires_in: int = 3600,
    ) -> dict[str, str]:
        """Generate short-lived signed URLs for blurred previews in the private bucket."""
        if not preview_paths:
            return {}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/storage/v1/object/sign/item-previews",
                headers=self._headers(),
                json={"paths": preview_paths, "expiresIn": expires_in},
            )
        if resp.status_code >= 400:
            return {}
        result: dict[str, str] = {}
        for entry in resp.json():
            path = entry.get("path")
            signed_url = entry.get("signedURL") or entry.get("signedUrl")
            if path and signed_url:
                if signed_url.startswith("/"):
                    result[path] = f"{self.base_url}/storage/v1{signed_url}"
                else:
                    result[path] = signed_url
        return result

    async def insert_item(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/items",
                headers=self._headers({"Prefer": "return=representation"}),
                json=payload,
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to save item report.",
            )
        rows = resp.json()
        return rows[0]

    async def insert_item_private(self, payload: dict[str, Any]) -> None:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/item_private",
                headers=self._headers(),
                json=payload,
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to save private item details.",
            )

    async def insert_item_images(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/item_images",
                headers=self._headers(),
                json=rows,
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to save item image references.",
            )

    async def enqueue_match_job(self, item_id: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{self.base_url}/rest/v1/jobs",
                headers=self._headers(),
                json={
                    "type": "match_item",
                    "payload": {"item_id": item_id},
                    "status": "pending",
                },
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to enqueue matching job.",
            )

    async def log_agent_event(self, item_id: str, step: str, summary: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{self.base_url}/rest/v1/agent_events",
                headers=self._headers(),
                json={"item_id": item_id, "step": step, "summary": summary},
            )

    async def list_browse_items(
        self,
        *,
        kind: str | None = None,
        category: str | None = None,
        area: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, Any]]:
        params: list[tuple[str, str]] = [
            ("select", "id,kind,status,category,place_name,occurred_from,occurred_to,created_at,item_images(preview_path)"),
            ("status", "in.(open,matched)"),
            ("order", "created_at.desc"),
            ("limit", "60"),
        ]
        if kind in ("lost", "found"):
            params.append(("kind", f"eq.{kind}"))
        if category:
            params.append(("category", f"eq.{category}"))
        if area:
            params.append(("place_name", f"ilike.*{area}*"))
        if date_from:
            params.append(("created_at", f"gte.{date_from}"))
        if date_to:
            params.append(("created_at", f"lte.{date_to}"))

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/items",
                headers=self._headers(),
                params=params,
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to load browse items.",
            )
        return resp.json()

    async def list_my_items(self, owner_id: str) -> list[dict[str, Any]]:
        params = [
            (
                "select",
                "id,owner_id,kind,status,category,title,description,colour,brand,occurred_from,occurred_to,lat,lng,place_name,created_at,item_images(preview_path),item_private(secret_details)",
            ),
            ("owner_id", f"eq.{owner_id}"),
            ("order", "created_at.desc"),
        ]
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/items",
                headers=self._headers(),
                params=params,
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to load your reports.",
            )
        return resp.json()

    async def get_item_by_id(self, item_id: str) -> dict[str, Any] | None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{self.base_url}/rest/v1/items?id=eq.{item_id}&select=id,owner_id,kind,status,category,title,description,colour,brand,occurred_from,occurred_to,lat,lng,place_name,created_at,item_images(preview_path),item_private(secret_details)",
                headers=self._headers(),
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to fetch item.",
            )
        rows = resp.json()
        return rows[0] if rows else None

    async def update_item(self, item_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/items?id=eq.{item_id}&select=id,owner_id,kind,status,category,title,description,colour,brand,occurred_from,occurred_to,lat,lng,place_name,created_at",
                headers=self._headers({"Prefer": "return=representation"}),
                json=updates,
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to update item.",
            )
        rows = resp.json()
        if not rows:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
        return rows[0]

    async def update_item_private(self, item_id: str, secret_details: str) -> None:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.patch(
                f"{self.base_url}/rest/v1/item_private?item_id=eq.{item_id}",
                headers=self._headers(),
                json={"secret_details": secret_details},
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to update secret details.",
            )
