"""Import and source-of-truth report routes for ingestion and shared modes."""

import re
import time

from .http_contracts import API_VERSION, HTTPError, Response, Route, parse_import, report_route
from .queue import DuplicateRequest, Queue
from .store import Store
from .worker import process_one


def ingestion_routes(store: Store, queue: Queue, *, synchronous: bool = False) -> Route:
    def route(method: str, path: str, query: str, body: object) -> Response:
        if path == "/v1/imports" and method == "POST":
            if query:
                raise HTTPError(400, "Import requests do not accept query parameters")
            request = parse_import(body)
            try:
                job_id, created = queue.submit(request)
            except DuplicateRequest as error:
                raise HTTPError(409, str(error)) from error
            if synchronous:
                if created:
                    time.sleep(0.3)  # Model a slow fetch while this HTTP server handles one request at a time.
                job = queue.job(job_id)
                while job is not None and job["status"] != "complete":
                    if not process_one(queue, lease_seconds=2):
                        time.sleep(0.05)
                    job = queue.job(job_id)
            status = queue.job(job_id)
            assert status is not None
            return (
                200 if synchronous or not created else 202,
                {"id": job_id, "status": status["status"], "schema_version": API_VERSION},
            )
        match = re.fullmatch(r"/v1/imports/([0-9a-f]{32})", path)
        if match and method == "GET":
            if query:
                raise HTTPError(400, "Job requests do not accept query parameters")
            job = queue.job(match[1])
            if job is None:
                raise HTTPError(404, "Import job not found")
            return 200, job
        return report_route(lambda shop: (200, store.report(shop)), method, path, query)

    return route
