"""Ask a vision-language model, over an OpenAI-compatible API, whether a part is defective."""

import base64
import math
from pathlib import Path

import httpx

DEFAULT_URL = "http://127.0.0.1:8090/v1"

INSTRUCTION = "You inspect parts at the end of an assembly line. {task}"
ALONE = "Here is the image to inspect. Is there a defect? Answer with one word: yes or no."
COMPARED = (
    "The first image shows a correct part, for reference. The second is the one to inspect; differences in "
    "lighting and position are normal. Is there a defect in the second image? Answer with one word: yes or no."
)


def _image(path: Path) -> dict:
    kind = "jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "png"
    data = base64.b64encode(path.read_bytes()).decode()
    return {"type": "image_url", "image_url": {"url": f"data:image/{kind};base64,{data}"}}


def p_yes(top: list[dict]) -> float:
    """The weight of "yes" against "no" among the likeliest first words."""
    weights = {"yes": 0.0, "no": 0.0}
    for entry in top:
        word = entry["token"].strip().lower()
        if word in weights:
            weights[word] += math.exp(entry["logprob"])
    total = sum(weights.values())
    return weights["yes"] / total if total else 0.5


class Model:
    def __init__(self, name: str, url: str = DEFAULT_URL):
        self.name = name
        self.http = httpx.Client(base_url=url, timeout=300)

    def score(self, path: Path, task: str, reference: Path | None = None) -> float:
        content = [_image(reference), _image(path)] if reference else [_image(path)]
        content.append({"type": "text", "text": COMPARED if reference else ALONE})
        body = {
            "model": self.name,
            "messages": [
                {"role": "system", "content": INSTRUCTION.format(task=task)},
                {"role": "user", "content": content},
            ],
            "max_tokens": 1,
            "temperature": 0,
            "logprobs": True,
            "top_logprobs": 20,
            # Reasoning models would spend the one token on thinking.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        response = self.http.post("/chat/completions", json=body)
        if response.is_error:
            raise RuntimeError(f"{self.name}: {response.status_code} {response.text[:300]}")
        return p_yes(response.json()["choices"][0]["logprobs"]["content"][0]["top_logprobs"])
