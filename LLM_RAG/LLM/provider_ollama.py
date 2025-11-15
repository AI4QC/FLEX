import requests


class OllamaClient:
    def __init__(self, host: str = "http://127.0.0.1:11434"):
        self.base = host.rstrip("/")

    def is_alive(self) -> bool:
        try:
            r = requests.get(self.base + "/api/tags", timeout=3)
            return r.status_code == 200
        except Exception:
            return False

    def chat(self, model: str, messages, options=None, timeout_s: int = 3600) -> str:
        url = self.base + "/api/chat"
        payload = {"model": model, "messages": messages, "stream": False}
        if options:
            payload["options"] = options
        r = requests.post(url, json=payload, timeout=timeout_s)
        r.raise_for_status()
        data = r.json()
        return data.get("message", {}).get("content", "")


def ensure_model(model: str) -> None:
    try:
        import subprocess

        subprocess.run(["ollama", "pull", model], check=False)
    except Exception:
        pass

