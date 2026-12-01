import hashlib , os, json
from pathlib import Path

FIXTURES = Path("tests/fixtures/replay")
LAST_USAGE = {"prompt_tokens": 0, "completion_tokens": 0, "estimated": True}

def _estimate(text: str) -> int:
    return max(1, len(text) // 4)

def complete(prompt : str) -> str:
    global LAST_USAGE
    mode = os.environ.get("LLM_MODE", "replay")
    key = hashlib.sha256(prompt.encode()).hexdigest()

    if mode == "replay":
        path = FIXTURES / f"{key}.json"
        if not path.exists():
            raise RuntimeError(f"json file does not exist for prompt: {prompt} in replay mode")
        text = json.loads(path.read_text())["text"]
        LAST_USAGE = {"prompt_tokens": _estimate(prompt),"completion_tokens": _estimate(text),"estimated": True}
        return text

    from google import genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    resp = client.models.generate_content(model=os.environ.get("LLM_MODEL", "gemini-3.8-flash"), contents=prompt)
    text = resp.text
    FIXTURES.mkdir(parents=True, exist_ok=True)
    (FIXTURES / f"{key}.json").write_text(json.dumps({"text":text, "prompt": prompt}, indent=2))
    um = getattr(resp, "usage_metadata", None)
    LAST_USAGE = {
        "prompt_tokens": int(getattr(um, "prompt_token_count", 0) or 0),
        "completion_tokens": int(getattr(um, "candidates_token_count", 0) or 0),
        "estimated": False,
    }
    return text