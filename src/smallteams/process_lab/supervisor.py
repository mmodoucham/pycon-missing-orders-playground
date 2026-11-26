"""Launch and stop only the lab's cooperating processes."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
import time
from typing import BinaryIO
from uuid import uuid4

from .http_contracts import make_server
from .ingestion_app import ingestion_routes
from .queue import Queue
from .report_app import service_routes
from .state_files import SQLITE_SUFFIXES, regular_file, regular_opener
from .store import Snapshots, Store
from .worker import work

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

ROLES = ("report", "worker", "ingestion")
MODE_ROLES = {"monolith": ("report",), "worker": ("worker", "report"), "service": ("ingestion", "report")}
DB_NAMES = ("monolith.sqlite3", "worker.sqlite3", "ingestion.sqlite3", "report.sqlite3")
RESETTABLE_FILES = (
    *(name + suffix for name in DB_NAMES for suffix in SQLITE_SUFFIXES),
    *(f"{role}.{suffix}" for role in ROLES for suffix in ("json", "log", "stop", "tmp")),
)
LOCK_FILES = ("control.lock", *(f"{role}.lock" for role in ROLES))
STATE_OWNER = "smallteams.process-lab/v1"
READY_TIMEOUT = 5.0
STOP_TIMEOUT = 6.0


@dataclass(frozen=True, slots=True)
class Config:
    root: Path
    mode: str
    report_port: int
    ingestion_port: int
    lease_seconds: float
    crash_after_write: bool


@dataclass(frozen=True, slots=True)
class Process:
    role: str
    pid: int
    start_identity: str
    mode: str
    report_port: int
    ingestion_port: int
    lease_seconds: float | None
    crash_after_write: bool | None

    def matches(self, config: Config) -> bool:
        return (self.mode, self.report_port, self.ingestion_port) == (
            config.mode, config.report_port, config.ingestion_port
        )


def _lock_file(file: BinaryIO) -> None:
    if sys.platform == "win32":
        file.seek(0)
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        fcntl.flock(file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


@contextmanager
def lock(path: Path, *, wait: float = 0.0) -> Iterator[bool]:
    with open(path, "a+b", opener=regular_opener) as file:
        deadline = time.monotonic() + wait
        while True:
            try:
                _lock_file(file)
            except BlockingIOError:
                pass
            except OSError as error:
                if getattr(error, "winerror", None) != 33 and error.errno != 13:
                    raise
            else:
                yield True
                return
            if time.monotonic() >= deadline:
                yield False
                return
            time.sleep(0.025)


@contextmanager
def control(root: Path) -> Iterator[None]:
    if root.is_symlink():
        raise RuntimeError("The lab state directory must not be a symbolic link")
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with lock(root / "control.lock", wait=READY_TIMEOUT) as owned:
        if not owned:
            raise RuntimeError("Another command is managing this lab. Try again shortly.")
        _check_state_owner(root)
        yield


def _check_state_owner(root: Path) -> None:
    marker = root / ".state-owner"
    owned = regular_file(marker)
    if owned:
        with open(marker, encoding="utf-8", opener=regular_opener) as file:
            if file.read(len(STATE_OWNER) + 1) != STATE_OWNER:
                raise RuntimeError("Choose a state directory created by this lab or an unused directory")

    for name in (*RESETTABLE_FILES, *LOCK_FILES):
        path = root / name
        exists = regular_file(path)
        if exists and not owned and name in RESETTABLE_FILES:
            raise RuntimeError(f"{path} is in an unowned state directory. Choose an unused state directory.")
    if not owned:
        with open(marker, "x", encoding="utf-8", opener=regular_opener) as file:
            file.write(STATE_OWNER)


def _read_record(root: Path, role: str) -> Process | None:
    path = root / f"{role}.json"
    try:
        with open(path, encoding="utf-8", opener=regular_opener) as file:
            data = json.load(file)
        pid, identity = data["pid"], data["start_identity"]
        mode, report_port, ingestion_port = data["mode"], data["report_port"], data["ingestion_port"]
        if (
            type(pid) is not int or pid <= 0 or not isinstance(identity, str)
            or len(identity) != 32 or not identity.isalnum() or mode not in MODE_ROLES
            or type(report_port) is not int or type(ingestion_port) is not int
        ):
            raise ValueError("Invalid process identity")
        if data["role"] != role:
            raise ValueError("Invalid process role")
        # Older records still identify the process for status and cooperative stop.
        lease = data.get("lease_seconds")
        crash = data.get("crash_after_write")
        if (lease is not None and type(lease) not in (int, float)) or (crash is not None and type(crash) is not bool):
            raise ValueError("Invalid process settings")
        return Process(role, pid, identity, mode, report_port, ingestion_port, lease, crash)
    except FileNotFoundError:
        return None
    except (TypeError, ValueError, KeyError) as error:
        raise RuntimeError(f"Invalid process record {path}. Inspect the lab state before restarting.") from error


def _write(path: Path, data: str) -> None:
    temp = path.with_suffix(".tmp")
    if regular_file(temp):
        temp.unlink(missing_ok=True)
    with open(temp, "x", encoding="utf-8", opener=regular_opener) as file:
        file.write(data)
    os.replace(temp, path)


def _running(root: Path, role: str) -> bool:
    with lock(root / f"{role}.lock") as available:
        return not available


def _active(root: Path, config: Config, requested: tuple[str, ...]) -> dict[str, Process]:
    active: dict[str, Process] = {}
    for role in ROLES:
        if _running(root, role):
            process = _read_record(root, role)
            if process is None or not process.matches(config):
                raise RuntimeError("Another mode or port configuration is running for this state directory. Stop it first.")
            if role in requested:
                changed = []
                if role in ("worker", "ingestion") and process.lease_seconds != config.lease_seconds:
                    changed.append("--lease-seconds")
                if role == "worker" and process.crash_after_write != config.crash_after_write:
                    changed.append("--crash-after-write")
                if changed:
                    raise RuntimeError(
                        f"The running {role} cannot confirm the requested {', '.join(changed)} settings. "
                        f"Use stop --component {role} with the same state directory, then rerun."
                    )
            active[role] = process
    return active


def status(root: Path) -> dict[str, object]:
    with control(root):
        processes = {}
        for role in ROLES:
            process = _read_record(root, role)
            if process is not None:
                processes[role] = {
                    "pid": process.pid, "mode": process.mode, "running": _running(root, role),
                }
        return {"processes": processes, "memory": "modeled"}


def _stop(root: Path, process: Process) -> None:
    if not _running(root, process.role):
        return
    _write(root / f"{process.role}.stop", process.start_identity)
    deadline = time.monotonic() + STOP_TIMEOUT
    while _running(root, process.role):
        if time.monotonic() >= deadline:
            raise RuntimeError(f"{process.role} did not confirm shutdown. Check its lab log.")
        time.sleep(0.025)


def stop(root: Path, roles: tuple[str, ...]) -> None:
    with control(root):
        for role in roles:
            process = _read_record(root, role)
            if process is not None:
                _stop(root, process)


def reset(root: Path) -> None:
    with control(root):
        if any(_running(root, role) for role in ROLES):
            raise RuntimeError("Stop the lab processes before resetting their data")
        for name in RESETTABLE_FILES:
            (root / name).unlink(missing_ok=True)


def _stopping(root: Path, process: Process) -> bool:
    try:
        with open(root / f"{process.role}.stop", encoding="utf-8", opener=regular_opener) as file:
            return file.read(len(process.start_identity) + 1) == process.start_identity
    except FileNotFoundError:
        return False


def _read_log(path: Path, offset: int) -> str:
    with open(path, "rb", opener=regular_opener) as output:
        output.seek(offset)
        return output.read(2048).decode("utf-8", errors="replace").strip()


def _launch(config: Config, role: str) -> Process:
    identity = uuid4().hex
    path = config.root / f"{role}.log"
    launch_args = [
        sys.executable, "-m", "smallteams.process_lab", f"serve-{role}", "--mode", config.mode,
        "--state-dir", str(config.root), "--report-port", str(config.report_port),
        "--ingestion-port", str(config.ingestion_port), "--lease-seconds", str(config.lease_seconds),
    ]
    if config.crash_after_write and role == "worker":
        launch_args.append("--crash-after-write")
    environment = {**os.environ, "SMALLTEAMS_LAB_START_ID": identity}
    windows_flags = 0
    if sys.platform == "win32":
        windows_flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    with open(path, "ab", opener=regular_opener) as log:
        offset = log.tell()
        child = subprocess.Popen(
            launch_args, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
            start_new_session=sys.platform != "win32", creationflags=windows_flags, env=environment,
        )
    try:
        deadline = time.monotonic() + READY_TIMEOUT
        while time.monotonic() < deadline:
            record = _read_record(config.root, role)
            if (
                record is not None and record.pid == child.pid and record.start_identity == identity
                and _running(config.root, role)
            ):
                return record
            if child.poll() is not None:
                message = _read_log(path, offset) or f"exit status {child.returncode}"
                raise RuntimeError(f"{role} failed to start: {message}")
            time.sleep(0.025)
        raise RuntimeError(f"{role} did not become ready. Check {path}.")
    except BaseException:
        if child.poll() is None:
            child.terminate()  # Startup cleanup uses the Popen handle for the direct child.
            child.wait(timeout=STOP_TIMEOUT)
        raise


def run(config: Config) -> None:
    with control(config.root):
        active = _active(config.root, config, MODE_ROLES[config.mode])
        created: list[Process] = []
        try:
            for role in MODE_ROLES[config.mode]:
                if role not in active:
                    created.append(_launch(config, role))
        except BaseException:
            for process in reversed(created):
                _stop(config.root, process)
            raise


def serve(config: Config, role: str, inherited_identity: str | None) -> None:
    process = Process(
        role, os.getpid(), inherited_identity or uuid4().hex,
        config.mode, config.report_port, config.ingestion_port,
        config.lease_seconds if role in ("worker", "ingestion") else None,
        config.crash_after_write if role == "worker" else None,
    )
    with _process_lifetime(config, process, inherited_identity) as mark_ready:
        queue: Queue | None = None
        if role == "report" and config.mode == "service":
            routes = service_routes(Snapshots(config.root / "report.sqlite3"), config.ingestion_port)
        else:
            db_name = "ingestion" if role == "ingestion" else config.mode
            store = Store(config.root / f"{db_name}.sqlite3")
            queue = Queue(store)
            routes = ingestion_routes(store, queue, synchronous=config.mode == "monolith")

        def stopping() -> bool:
            return _stopping(config.root, process)

        if role == "worker":
            assert queue is not None
            mark_ready()
            work(queue, config.lease_seconds, stopping, crash_after_write=config.crash_after_write)
            return

        port = config.ingestion_port if role == "ingestion" else config.report_port
        with make_server(port, routes, synchronous=config.mode == "monolith") as server:
            server.timeout = 0.1
            mark_ready()
            done = Event()
            thread: Thread | None = None
            if role == "ingestion":
                assert queue is not None
                thread = Thread(target=work, args=(queue, config.lease_seconds, done.is_set))
                thread.start()
            try:
                while not stopping():
                    server.handle_request()
            finally:
                done.set()
                if thread is not None:
                    thread.join()


@contextmanager
def _process_lifetime(
    config: Config, process: Process, inherited_identity: str | None,
) -> Iterator[Callable[[], None]]:
    with ExitStack() as lifetime:
        controller = ExitStack()
        lifetime.callback(controller.close)
        if inherited_identity:
            _check_state_owner(config.root)
        else:
            controller.enter_context(control(config.root))
            _active(config.root, config, (process.role,))
        if not lifetime.enter_context(lock(config.root / f"{process.role}.lock")):
            raise RuntimeError(f"The {process.role} process is already running for this state directory")

        def mark_ready() -> None:
            _write(config.root / f"{process.role}.json", json.dumps(asdict(process)))
            controller.close()

        yield mark_ready
