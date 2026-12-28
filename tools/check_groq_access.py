"""Read-only model catalog check; does not generate text or audio."""

import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def main():
    request = Request("https://api.groq.com/openai/v1/models",
                      headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"})
    try:
        with urlopen(request, timeout=20) as response:
            data = json.load(response)
        models = {item.get("id") for item in data.get("data", [])}
        print(json.dumps({"key_accepted": True,
                          "orpheus_listed": "canopylabs/orpheus-v1-english" in models,
                          "model_count": len(models)}))
    except HTTPError as error:
        print(json.dumps({"key_accepted": False, "http_status": error.code}))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
