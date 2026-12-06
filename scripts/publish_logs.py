"""Импорт реальных журналов изолированного стенда в Loki."""

import json
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DEPLOYMENT_LOG = ROOT / "instance/demo-deployment.log"
LOKI = "http://127.0.0.1:3101"


def timestamp_ns(date):
    seconds, _, fraction = date.removesuffix("Z").partition(".")
    whole_seconds = datetime.fromisoformat(f"{seconds}+00:00")
    return int(whole_seconds.timestamp()) * 10**9 + int((fraction + "000000000")[:9])


def deployment_events(since):
    if not DEPLOYMENT_LOG.exists():
        return
    timestamp = 0
    for line in DEPLOYMENT_LOG.read_text(encoding="utf-8").splitlines():
        if match := re.match(r"^\[(\d{4}-[^\]]+Z)\]", line):
            timestamp = timestamp_ns(match[1])
        if timestamp >= since * 10**9 and line:
            yield [str(timestamp), line]
            timestamp += 1


def publish():
    since = int(time.time()) - 900
    result = subprocess.run(
        ["docker", "logs", "--timestamps", "--since", str(since), "deployboard-demo-web-1"],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    web_events = []
    for line in result.stdout.splitlines():
        date, _, message = line.partition(" ")
        web_events.append([str(timestamp_ns(date)), message])
    sources = {"web": web_events, "deployment": list(deployment_events(since))}
    streams = [
        {
            "stream": {"product": "deployboard", "environment": "demo", "source": source},
            "values": sorted(events, key=lambda entry: int(entry[0])),
        }
        for source, events in sources.items()
        if events
    ]
    if not streams:
        print("За последние 15 минут записей нет.")
        return
    request = Request(
        LOKI + "/loki/api/v1/push",
        data=json.dumps({"streams": streams}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(request, timeout=15) as response:
        counts = {name: len(events) for name, events in sources.items()}
        print(f"Loki HTTP {response.status}", counts)


if __name__ == "__main__":
    publish()
