import argparse
import json
import logging
import os
from pathlib import Path
import platform
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from xml.etree.ElementTree import Element, SubElement, ElementTree

ROOT = Path(__file__).resolve().parents[1]
MOSCOW = ZoneInfo("Europe/Moscow")


def now():
    return datetime.now(MOSCOW).isoformat(timespec="milliseconds")


class ProtocolResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.records = []

    def startTest(self, test):
        super().startTest(test)
        self.started = now()
        self.clock = time.perf_counter()
        self.outcome, self.details = "passed", []

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.outcome = "failed"
        self.details.append(self._exc_info_to_string(err, test))

    def addError(self, test, err):
        super().addError(test, err)
        self.outcome = "error"
        self.details.append(self._exc_info_to_string(err, test))

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.outcome = "skipped"
        self.details.append(reason)

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.outcome = "failed"
            self.details.append(str(subtest) + "\n" +
                                self._exc_info_to_string(err, test))

    def stopTest(self, test):
        self.records.append({
            "id": test.shortDescription().split()[0],
            "procedure": test.id(), "title": test.shortDescription(),
            "started": self.started, "finished": now(),
            "seconds": round(time.perf_counter() - self.clock, 4),
            "status": self.outcome, "details": self.details,
        })
        super().stopTest(test)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", default="C:/Program Files/PostgreSQL/17/bin")
    parser.add_argument("--output", type=Path, default=ROOT / "tests/results/latest")
    args = parser.parse_args()
    pg = Path(args.pg_bin)
    suffix = ".exe" if os.name == "nt" else ""

    def command(name, *parts):
        # pg_ctl's daemon descendants may retain pipe handles on Windows.
        # A regular file lets the parent finish without waiting for pipe EOF.
        with tempfile.TemporaryFile() as output:
            result = subprocess.run(
                [str(pg / (name + suffix)), *map(str, parts)],
                stdout=output, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            output.seek(0)
            message = output.read().decode("utf-8", errors="replace")
        if result.returncode:
            raise RuntimeError(message)
        return message.strip()

    args.output.mkdir(parents=True, exist_ok=True)
    work = ROOT / ".work"
    work.mkdir(exist_ok=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="practice-pg-", dir=work) as temp:
        if os.name == "nt":
            # initdb reads the first line of `postgres -V` through CMD.
            # A global AutoRun such as `chcp 1251` can pollute that line.
            compiler = Path(os.environ["SystemRoot"]) / (
                "Microsoft.NET/Framework64/v4.0.30319/csc.exe")
            shell = Path(temp) / "cmd-no-autorun.exe"
            subprocess.run([str(compiler), "/nologo", "/out:" + str(shell),
                            str(ROOT / "tests/cmd_no_autorun.cs")], check=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
            os.environ["COMSPEC"] = str(shell)
        data = Path(temp) / "data"
        command("initdb", "-D", data, "-U", "th_test_owner", "--auth=trust",
                "--locale=C", "--encoding=UTF8", "--no-sync")
        started = False
        try:
            command("pg_ctl", "-D", data, "-l", Path(temp) / "postgres.log",
                    "-o", f"-h 127.0.0.1 -p {port} -F", "-w", "start")
            started = True
            import psycopg
            base = f"127.0.0.1:{port}"
            owner = f"postgresql://th_test_owner@{base}/hotel_testing"
            app_url = f"postgresql://th_test_app@{base}/hotel_testing"
            with psycopg.connect(
                f"postgresql://th_test_owner@{base}/postgres", autocommit=True
            ) as conn:
                conn.execute("CREATE DATABASE hotel_testing")
                conn.execute("CREATE ROLE th_test_app LOGIN")
            # Override inherited application configuration before its first import.
            os.environ.update({
                "DATABASE_URL": app_url, "MIGRATION_DATABASE_URL": owner,
                "TH_TEST_OWNER_URL": owner, "TH_TEST_ISOLATED": "1",
                "COOKIE_SECURE": "false", "ROOT_PATH": "",
                "SMTP_HOST": "", "YOOKASSA_SHOP_ID": "",
                "YOOKASSA_SECRET_KEY": "",
                "CORS_ORIGINS": '["http://testserver"]',
            })
            sys.path[:0] = [str(ROOT / "Backend"), str(ROOT / "tests")]
            from app.cli import grant_app, migrate
            from app.core.db import build_engine, engine
            owner_engine = build_engine(owner)
            try:
                with owner_engine.begin() as conn:
                    migrate(conn)
                    grant_app(conn, "th_test_app")
                logging.disable(logging.CRITICAL)
                suite = unittest.defaultTestLoader.discover(
                    str(ROOT / "tests"), pattern="test_application.py"
                )
                with (args.output / "unittest.txt").open("w", encoding="utf-8") as log:
                    result = unittest.TextTestRunner(
                        stream=log, verbosity=2, resultclass=ProtocolResult
                    ).run(suite)
                import fastapi, httpx, pydantic, sqlalchemy
                summary = {
                    "finished": now(), "python": platform.python_version(),
                    "postgresql": command("postgres", "--version"),
                    "fastapi": fastapi.__version__, "httpx": httpx.__version__,
                    "pydantic": pydantic.__version__,
                    "sqlalchemy": sqlalchemy.__version__,
                    "tests": result.testsRun, "successful": result.wasSuccessful(),
                    "protocols": result.records,
                }
                (args.output / "summary.json").write_text(
                    json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                xml = Element("testsuite", name="TaganrogHotels",
                              tests=str(result.testsRun),
                              failures=str(len(result.failures)),
                              errors=str(len(result.errors)),
                              skipped=str(len(result.skipped)))
                for record in result.records:
                    (args.output / (record["id"] + ".json")).write_text(
                        json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8"
                    )
                    case = SubElement(xml, "testcase", name=record["title"],
                                      time=str(record["seconds"]))
                    if record["status"] != "passed":
                        tag = "skipped" if record["status"] == "skipped" else "failure"
                        SubElement(case, tag).text = "\n".join(record["details"])
                ElementTree(xml).write(args.output / "junit.xml", encoding="utf-8",
                                       xml_declaration=True)
                print((args.output / "unittest.txt").read_text(encoding="utf-8"))
                return 0 if result.wasSuccessful() else 1
            finally:
                engine.dispose()
                owner_engine.dispose()
        finally:
            if started:
                command("pg_ctl", "-D", data, "-m", "immediate", "-w", "stop")


if __name__ == "__main__":
    raise SystemExit(main())
