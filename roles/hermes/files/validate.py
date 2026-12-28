import json
import ssl
import subprocess
import sys
from pathlib import Path

import httpx
import yaml


MANAGED = Path("/etc/hermes")
CONFIG = yaml.safe_load((MANAGED / "config.yaml").read_text())
KEYS = dict(line.split("=", 1) for line in (MANAGED / ".env").read_text().splitlines() if line)
LOCAL = CONFIG["providers"]["private-model"]
CLOUD = CONFIG["fallback_providers"][0]
TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get the weather of a city",
        "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
    },
}
failed = []


def client(route, key=None):
    certificate = route.get("ssl_ca_cert")
    context = ssl.create_default_context(cafile=certificate) if certificate else True
    token = key or KEYS[route["key_env"]].strip("'")
    return httpx.Client(
        base_url=route["base_url"],
        verify=context,
        headers={"Authorization": f"Bearer {token}"},
        timeout=httpx.Timeout(180, connect=10),
    )


def ask(http, model, text, **options):
    body = {"model": model, "messages": [{"role": "user", "content": text}], **options}
    return http.post("/chat/completions", json=body)


def check(name, run):
    try:
        passed, detail = run()
    except httpx.HTTPStatusError as error:
        passed, detail = False, f"HTTP {error.response.status_code}"
        # Provider errors can echo secrets. Only surface known policy failures.
        if "Provider ZDR not verified" in error.response.text:
            detail += " (provider excluded by zero data retention policy)"
    except (httpx.HTTPError, OSError, KeyError, IndexError, ValueError, subprocess.SubprocessError) as error:
        passed, detail = False, type(error).__name__
    if not passed:
        failed.append(name)
    print(f"{'PASS' if passed else 'FAIL'}  {name}: {detail}", flush=True)


def inference():
    with client(LOCAL) as http:
        response = ask(http, CONFIG["model"]["default"], "Reply with the word pong.", reasoning_effort="low")
        return response.status_code == 200 and bool(response.json()["choices"]), f"HTTP {response.status_code}"


def streaming():
    body = {
        "model": CONFIG["model"]["default"],
        "messages": [{"role": "user", "content": "Count from 1 to 5."}],
        "reasoning_effort": "low",
        "stream": True,
    }
    with client(LOCAL) as http, http.stream("POST", "/chat/completions", json=body) as response:
        chunks = [line for line in response.iter_lines() if line.startswith("data: ")]
        return response.status_code == 200 and len(chunks) > 1, f"HTTP {response.status_code}, {len(chunks)} chunks"


def tool_call(route, model):
    with client(route) as http:
        response = ask(http, model, "What is the weather in Paris? Use the tool.", tools=[TOOL])
        response.raise_for_status()
        calls = response.json()["choices"][0]["message"].get("tool_calls") or []
        names = [call["function"]["name"] for call in calls if json.loads(call["function"]["arguments"]).get("city")]
        return names == ["get_weather"], f"HTTP {response.status_code}, tools called: {names}"


def wrong_key():
    with client(LOCAL, key="wrong") as http:
        status = ask(http, CONFIG["model"]["default"], "ping").status_code
        return status in (401, 403), f"HTTP {status}"


def spent():
    with client(CLOUD) as http:
        return http.get("/key").raise_for_status().json()["data"]["usage"]


def hermes_stays_local():
    before = spent()
    result = subprocess.run(
        ["hermes", "chat", "-q", "Reply with the word pong."], capture_output=True, text=True, timeout=300
    )
    fell_back = "fallback" in (result.stdout + result.stderr).lower()
    cost = spent() - before
    return result.returncode == 0 and not fell_back and cost == 0, f"fallback used: {fell_back}, OpenRouter cost: ${cost}"


check("Local inference", inference)
check("Local streaming", streaming)
check("Local tool call", lambda: tool_call(LOCAL, CONFIG["model"]["default"]))
check("Local server refuses a wrong key", wrong_key)
check("Hermes uses the local model at no cost", hermes_stays_local)
check("OpenRouter fallback tool call", lambda: tool_call(CLOUD, CLOUD["model"]))
sys.exit(1 if failed else 0)
