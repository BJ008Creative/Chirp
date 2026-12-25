"""Ollama native API. Never use environment proxies or follow redirects."""
import json
import re
import shutil
import time
import httpx
from .ai import Problem, NAME, ROOT

URL = "http://127.0.0.1:11434/api/"


def client(timeout=4):
    return httpx.Client(base_url=URL, trust_env=False, follow_redirects=False,
                        timeout=httpx.Timeout(timeout,connect=2))


def models():
    with client() as c:
        tags = c.get("tags").raise_for_status().json()["models"]
        result = {}
        for item in tags:
            name = item["name"]
            if not re.fullmatch(NAME,name) or "cloud" in name.lower() or ".." in name:
                continue
            info = c.post("show",json={"model":name})
            if not info.is_success:
                continue
            data = info.json()
            caps = data.get("capabilities",[])
            if data.get("remote_host") or data.get("remote_model") or item.get("remote_host"):
                continue
            if "completion" in caps:
                result[name] = {"size":item["size"],"thinking":"thinking" in caps}
        return result


def discover():
    installed = bool(shutil.which("ollama") or (ROOT.parent/"Programs/Ollama/ollama.exe").exists())
    try:
        return dict(installed=True,running=True,models=models())
    except Exception:
        return dict(installed=installed,running=False,models={})


def stream(job, model, messages):
    from .local_transcribe import release
    release()
    info = discover()
    if not info["running"]:
        raise Problem("Start Ollama and refresh AI Models.")
    if model not in info["models"]:
        raise Problem(f"Install or select a local text model. Missing {model}.")
    stage = job.stage
    job.stage = "Loading Ollama · " + model
    payload = dict(model=model,messages=messages,stream=True,keep_alive="2m",
                   options=dict(num_ctx=job.settings.context,temperature=0.2,num_thread=job.settings.threads,
                                num_predict=max(512,job.settings.context//2)))
    if info["models"][model]["thinking"]:
        payload["think"] = False
    deadline = time.monotonic()+300
    with client(120) as c, c.stream("POST","chat",json=payload) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            job.check()
            if time.monotonic()>deadline:
                raise Problem("Ollama timed out. Choose a smaller model.")
            item = json.loads(line)
            if "error" in item:
                raise Problem("Ollama could not run the model. Check memory and context.")
            job.stage = stage
            piece = item.get("message",{}).get("content") or ""
            if piece:
                yield piece
            if item.get("done"):
                job.tokens += item.get("eval_count",0)
                job.load += item.get("load_duration",0)/1e9
                if item.get("done_reason")=="length":
                    raise Problem("Output incomplete. Increase the context or shorten the input.")
                return
    raise Problem("Ollama disconnected. Retry generation.")
