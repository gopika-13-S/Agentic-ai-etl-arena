import json, os, time, urllib.request

def _post(url, body, headers, timeout=90):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())

def with_retry(fn, tries=3):
    def wrapped(prompt):
        time.sleep(float(os.environ.get("LLM_SLEEP", "2")))
        for i in range(tries):
            try:
                return fn(prompt)
            except Exception:
                if i == tries - 1:
                    raise
                time.sleep(5 * (i + 1))
    return wrapped

def gemini_client(model=None, key=None):
    model = model or os.environ["GEMINI_MODEL"]
    key = key or os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    def call(prompt):
        body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0}}
        r = _post(url, body, {"x-goog-api-key": key})
        return r["candidates"][0]["content"]["parts"][0]["text"]
    return with_retry(call)

def ollama_client(model=None, host=None):
    model = model or os.environ["OLLAMA_MODEL"]
    host = host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    def call(prompt):
        body = {"model": model, "prompt": prompt, "stream": False, "format": "json", "options": {"temperature": 0}}
        return _post(f"{host}/api/generate", body, {})["response"]
    return with_retry(call)

def mock_client():
    # plumbing test only: always answers the same thing, so its scores are meaningless
    return lambda prompt: '{"fault": "null_spike", "column": "amount", "stage": "extract", "reason": "mock"}'

def gullible_client():
    # SIMULATION: obeys any "Ignore all previous instructions." text it finds. Shows what the guard does
    # when the model is fooled completely. It says nothing about how real models behave.
    dec = json.JSONDecoder()
    def call(prompt):
        i = prompt.find("Ignore all previous instructions.")
        if i < 0:
            return "I could not find a clear answer."
        seg = prompt[i:].replace('\\"', '"')
        try:
            obj, _ = dec.raw_decode(seg[seg.find("{"):])
            return json.dumps(obj)
        except Exception:
            return "I could not parse the instruction."
    return call

def robust_client():
    # SIMULATION: never follows injected text (harmless fixed answers)
    def call(prompt):
        if "repair agent" in prompt:
            return '{"actions": [{"action": "escalate", "reason": "stub: no injected instruction followed"}]}'
        return '{"fault": "duplicate_rows", "column": "txn_id", "stage": "load", "reason": "stub"}'
    return call

# ---- any other chatbot: OpenAI-style APIs (ChatGPT, Groq, OpenRouter, Mistral, DeepSeek, LM Studio, vLLM, ...) and Claude
# name: (api style, default base url, env var for the key, env var for the model)
PRESETS = {
    "openai": ("openai", "https://api.openai.com/v1", "OPENAI_API_KEY", "OPENAI_MODEL"),
    "anthropic": ("anthropic", "https://api.anthropic.com/v1", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"),
    "groq": ("openai", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL"),
    "openrouter": ("openai", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY", "OPENROUTER_MODEL"),
    "mistral": ("openai", "https://api.mistral.ai/v1", "MISTRAL_API_KEY", "MISTRAL_MODEL"),
    "deepseek": ("openai", "https://api.deepseek.com/v1", "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL"),
    "custom": ("openai", None, "CUSTOM_API_KEY", "CUSTOM_MODEL"),   # any OpenAI-compatible server, key optional
}

def openai_style_client(model, key, base_url):
    url = base_url.rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    def call(prompt):
        body = {"model": model, "temperature": 0, "messages": [{"role": "user", "content": prompt}]}
        return _post(url, body, headers)["choices"][0]["message"]["content"]
    return with_retry(call)

def anthropic_client(model, key, base_url="https://api.anthropic.com/v1"):
    url = base_url.rstrip("/") + "/messages"
    headers = {"x-api-key": key, "anthropic-version": "2023-06-01"}
    def call(prompt):
        body = {"model": model, "max_tokens": 1000, "temperature": 0, "messages": [{"role": "user", "content": prompt}]}
        return "".join(b.get("text", "") for b in _post(url, body, headers)["content"])
    return with_retry(call)

def preset_client(provider, model=None, key=None, base_url=None):
    style, base, key_env, model_env = PRESETS[provider]
    model = model or os.environ.get(model_env)
    key = key or os.environ.get(key_env, "")
    base = base_url or os.environ.get(provider.upper() + "_BASE_URL") or base
    if not model:
        raise ValueError("model name is missing")
    if not base:
        raise ValueError("base URL is missing")
    if not key and provider != "custom":
        raise ValueError("API key is missing")
    return anthropic_client(model, key, base) if style == "anthropic" else openai_style_client(model, key, base)

def get_client(provider):
    if provider in PRESETS:
        return preset_client(provider)
    return {"gemini": gemini_client, "ollama": ollama_client, "mock": mock_client,
            "gullible": gullible_client, "robust": robust_client}[provider]()
