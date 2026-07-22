# -*- coding: utf-8 -*-
"""
web_app.py -- FastAPI server for the eBay Store Scraper web interface
"""

import asyncio
import os
import json
import uvicorn
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse, FileResponse, JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware

import scraper

app = FastAPI(title="eBay Store Scraper")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(exist_ok=True)


@app.get("/", response_class=HTMLResponse)
async def read_index():
    index_path = Path("templates/index.html")
    if index_path.exists():
        return index_path.read_text(encoding="utf-8")
    return "<h3>Frontend templates/index.html not found! Please ensure templates/index.html is created.</h3>"


@app.get("/api/scrape")
async def scrape_endpoint(
    url: str = Query(...),
    pages: int = Query(50)
):
    async def log_generator():
        queue = asyncio.Queue()
        loop = asyncio.get_running_loop()

        def log_listener(msg, level):
            # Safe call from async background task
            loop.call_soon_threadsafe(queue.put_nowait, {"msg": msg, "level": level})

        # Register log subscriber
        scraper.LOG_SUBSCRIBERS.append(log_listener)

        # Start scraping as an async task on the current loop
        task = asyncio.create_task(
            scraper.main(keyword="", category="", url=url, max_pages=pages)
        )

        try:
            while not task.done() or not queue.empty():
                try:
                    # Retrieve log entries with timeout to check task completion
                    data = await asyncio.wait_for(queue.get(), timeout=0.3)
                    yield f"data: {json.dumps(data)}\n\n"
                    queue.task_done()
                except asyncio.TimeoutError:
                    continue

            # Grab task result once done
            files = task.result()
            if files and isinstance(files, dict):
                completion_data = {
                    "msg": "Scrape complete! Files generated successfully.",
                    "level": "SUCCESS",
                    "files": files
                }
                yield f"data: {json.dumps(completion_data)}\n\n"
            else:
                completion_data = {
                    "msg": "Scrape complete, but no items matched the sold criteria.",
                    "level": "WARN",
                    "files": None
                }
                yield f"data: {json.dumps(completion_data)}\n\n"

        except Exception as e:
            err_data = {
                "msg": f"An error occurred: {str(e)}",
                "level": "ERR",
                "filename": None
            }
            yield f"data: {json.dumps(err_data)}\n\n"
        finally:
            # Ensure subscriber is removed
            if log_listener in scraper.LOG_SUBSCRIBERS:
                scraper.LOG_SUBSCRIBERS.remove(log_listener)

    return StreamingResponse(log_generator(), media_type="text/event-stream")


@app.get("/api/download/{filename}")
async def download_file(filename: str):
    file_path = OUTPUT_DIR / filename
    # Security check: resolve paths to prevent directory traversal
    try:
        resolved_path = file_path.resolve()
        resolved_output_dir = OUTPUT_DIR.resolve()
        if not resolved_path.is_relative_to(resolved_output_dir):
            return JSONResponse(status_code=400, content={"error": "Access denied"})
    except Exception:
        return JSONResponse(status_code=400, content={"error": "Invalid file path"})

    if not file_path.exists():
        return JSONResponse(status_code=404, content={"error": "File not found"})

    media_type = "application/octet-stream"
    if filename.endswith(".xlsx"):
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif filename.endswith(".docx"):
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif filename.endswith(".csv"):
        media_type = "text/csv"

    return FileResponse(
        path=file_path,
        filename=filename,
        media_type=media_type
    )


if __name__ == "__main__":
    print("Starting eBay Store Scraper web app at http://localhost:8000 ...")
    uvicorn.run("web_app:app", host="127.0.0.1", port=8000, reload=False)
