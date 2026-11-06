"""Routes for Nora's posts and the creators she suggests.

Listing, photo search, picking a photo and downloading are code only (photo
search calls Openverse, never a model). ``POST /api/posts/revise`` is the one
route that asks Nora (the model) to rewrite posts from the user's feedback.
Creator photos saved by :mod:`agora.creators` are served from the project
folder. ``POST /api/collabs/{idea}/creators/{handle}/dossier`` researches one
creator with a web search (uses the API and costs credits).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from agora.connectors.web import WebSearchUnavailable
from agora.creators import photo_path
from agora.pipeline import posts as posts_pipeline
from agora.pipeline.collab_plan import plan_budget
from agora.pipeline.collabs import fill_photos, run_dossier
from agora.store.db import connect


class ReviseRequest(BaseModel):
    """Body for ``POST /api/posts/revise``: feedback, optionally for some posts."""

    feedback: str
    ids: list[str] | None = None


class SearchRequest(BaseModel):
    """Body for ``POST /api/posts/{id}/search``: words to search photos for."""

    query: str


class ImageLinkRequest(BaseModel):
    """Body for ``POST /api/posts/{id}/own-image-url``: a public image address."""

    url: str


class ChooseRequest(BaseModel):
    """Body for ``POST /api/posts/{id}/photo``: which candidate to use."""

    index: int


def register_post_routes(app: FastAPI) -> None:
    """Attach the post and creator-photo endpoints to ``app``."""

    def project() -> Path:
        return Path(app.state.config.project_dir)

    def conn():  # noqa: ANN202 - sqlite3 connection, closed by the caller
        return connect(project() / "agora.db")

    def post_or_404(post_id: str) -> dict[str, Any]:
        db = conn()
        try:
            return posts_pipeline.ensure_post(db, project(), post_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="no such post") from error
        finally:
            db.close()

    @app.get("/api/posts")
    def posts() -> list[dict[str, Any]]:
        """Every concept as a post, newest first (stored photos only, no searching)."""
        db = conn()
        try:
            return posts_pipeline.list_posts(db, project())
        finally:
            db.close()

    @app.get("/api/posts/{post_id}")
    def post(post_id: str) -> dict[str, Any]:
        """One post; finds its photo and references on first view."""
        return post_or_404(post_id)

    @app.post("/api/posts/{post_id}/photo")
    def choose(post_id: str, body: ChooseRequest) -> dict[str, Any]:
        """Use another of the post's candidate photos."""
        db = conn()
        try:
            return posts_pipeline.choose_photo(db, project(), post_id, body.index)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="no such post") from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            db.close()

    @app.post("/api/posts/{post_id}/search")
    def search(post_id: str, body: SearchRequest) -> dict[str, Any]:
        """Search photos with the user's own words (no model)."""
        db = conn()
        try:
            return posts_pipeline.search_photo(db, project(), post_id, body.query)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="no such post") from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            db.close()

    def listed(post_id: str) -> dict[str, Any]:
        """One post as listed, without searching for photos."""
        db = conn()
        try:
            found = next(
                (p for p in posts_pipeline.list_posts(db, project()) if p["id"] == post_id), None
            )
        finally:
            db.close()
        if found is None:
            raise HTTPException(status_code=404, detail="no such post")
        return found

    @app.post("/api/posts/{post_id}/own-image")
    async def own_image_upload(post_id: str, file: Annotated[UploadFile, File()]) -> dict[str, Any]:
        """Use the user's own picture for this post (kept in the project folder)."""
        listed(post_id)
        try:
            posts_pipeline.set_own_image(project(), post_id, await file.read())
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return listed(post_id)

    @app.post("/api/posts/{post_id}/own-image-url")
    def own_image_link(post_id: str, body: ImageLinkRequest) -> dict[str, Any]:
        """Use a picture from a public link the user pasted."""
        listed(post_id)
        try:
            posts_pipeline.own_image_from_url(project(), post_id, body.url)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        return listed(post_id)

    @app.delete("/api/posts/{post_id}/own-image")
    def own_image_clear(post_id: str) -> dict[str, Any]:
        """Go back to Nora's illustration."""
        posts_pipeline.clear_own_image(project(), post_id)
        return listed(post_id)

    @app.get("/api/posts/{post_id}/own")
    def own_image(post_id: str) -> FileResponse:
        """The user's own picture for this post."""
        path = posts_pipeline.own_image_path(project(), post_id)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="no picture")
        return FileResponse(path, media_type="image/*")

    @app.get("/api/posts/{post_id}/download.png")
    def download_png(post_id: str) -> Response:
        """The post as a ready-to-share 1080x1350 image (the user's own picture if set)."""
        own = posts_pipeline.own_image_path(project(), post_id)
        if own.is_file():
            item = listed(post_id)
            name = re.sub(r"[^a-z0-9]+", "-", item["hook"].lower()).strip("-")[:40] or "post"
            main, _second = posts_pipeline.brand_colours(project())
            return Response(
                posts_pipeline.compose_png(
                    {**item, "image": {"creator": None, "license": None}},
                    own.read_bytes(),
                    main or "#1d3f6e",
                ),
                media_type="image/png",
                headers={"Content-Disposition": f'attachment; filename="{name}.png"'},
            )
        item = post_or_404(post_id)
        photo = None
        image = item["image"] or {}
        if image.get("provider") == "illustration":
            db = conn()
            try:
                photo = posts_pipeline.illustration_bytes(db, project(), post_id)
            finally:
                db.close()
        elif image:
            photo = posts_pipeline.photo_bytes(project(), post_id, image["url"])
        name = re.sub(r"[^a-z0-9]+", "-", item["hook"].lower()).strip("-")[:40] or "post"
        main, _second = posts_pipeline.brand_colours(project())
        return Response(
            posts_pipeline.compose_png(item, photo, main or "#1d3f6e"),
            media_type="image/png",
            headers={"Content-Disposition": f'attachment; filename="{name}.png"'},
        )

    @app.get("/api/posts/{post_id}/illustration.png")
    def illustration(post_id: str) -> Response:
        """Nora's drawing of the post's scene, used when no photo shows it."""
        db = conn()
        try:
            data = posts_pipeline.illustration_bytes(db, project(), post_id)
        except KeyError as error:
            raise HTTPException(status_code=404, detail="no such post") from error
        finally:
            db.close()
        return Response(data, media_type="image/png", headers={"Cache-Control": "max-age=300"})

    @app.get("/api/posts/{post_id}/caption.txt")
    def download_caption(post_id: str) -> Response:
        """Hook, caption, hashtags and photo credit as plain text."""
        item = post_or_404(post_id)
        return Response(posts_pipeline.caption_text(item), media_type="text/plain; charset=utf-8")

    @app.post("/api/posts/revise")
    def revise(body: ReviseRequest) -> dict[str, Any]:
        """Nora rewrites posts from the user's feedback (uses the model)."""
        # Imported here: agora.server imports this module while it is loading.
        from agora import server

        db = conn()
        try:
            return posts_pipeline.revise_posts(
                server.build_llm(app.state.config, db), db, project(), body.feedback, body.ids
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            db.close()

    @app.get("/api/collabs/plan")
    def collab_plan(budget: float | None = None) -> dict[str, Any]:
        """A tiered creator roster and its cost (code only); the default mix without a budget."""
        if budget is not None and (budget < 0 or budget > 50_000_000):
            raise HTTPException(status_code=400, detail="enter a budget between $0 and $50M")
        return plan_budget(budget)

    @app.post("/api/collabs/photos")
    def collab_photos() -> dict[str, Any]:
        """Find photos for creators from their own public pages (no model)."""
        return fill_photos(project())

    @app.get("/api/creators/{handle}.jpg")
    def creator_photo(handle: str) -> FileResponse:
        """A creator's public profile photo, saved when their handle was checked."""
        path = photo_path(project(), handle)
        if path is None:
            raise HTTPException(status_code=404, detail="no photo")
        return FileResponse(path, media_type="image/jpeg")

    @app.post("/api/collabs/{idea_id}/creators/{handle}/dossier")
    def creator_dossier(idea_id: str, handle: str) -> dict[str, Any]:
        """Research one creator on the web: what they do, reach, posts, competitor work."""
        db = conn()
        try:
            return run_dossier(
                db,
                project(),
                idea_id,
                handle,
                model=app.state.config.api_model_for("analyst"),
            )
        except KeyError as error:
            raise HTTPException(status_code=404, detail="no such creator") from error
        except WebSearchUnavailable as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=502, detail=str(error)) from error
        finally:
            db.close()
