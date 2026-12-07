"""Exercise the local experimental SSE route. This tool cannot target a remote host."""

import argparse
import asyncio
import json
import statistics
import time

import httpx

API = "http://127.0.0.1:8000/api/v1/experimental/local/chat/stream"


async def send(client, question):
    start = time.perf_counter()
    first = None
    outcome = "no_done"
    event = None
    chars = 0
    try:
        async with client.stream("POST", API, json={"message": question}) as response:
            if not response.is_success:
                outcome = f"http_{response.status_code}"
            else:
                async for line in response.aiter_lines():
                    if line.startswith("event:"):
                        event = line[6:].strip()
                    elif line.startswith("data:"):
                        data = json.loads(line[5:])
                        if event == "token":
                            chars += len(data["text"])
                            if first is None:
                                first = time.perf_counter() - start
                        elif event == "done":
                            outcome = "ok"
                        elif event == "error":
                            outcome = data.get("code", "unknown")
    except httpx.HTTPError:
        outcome = "transport_error"
    return {"outcome": outcome, "first_seconds": first, "seconds": time.perf_counter() - start, "chars": chars}


async def run(count):
    async with httpx.AsyncClient(trust_env=False, timeout=195) as client:
        for concurrency in (1, 2, 5, 10):
            rows = await asyncio.gather(*[
                send(client, f"Вярні толькі наступны лік пасля {n}.")
                for n in range(10, 10 + concurrency)
            ])
            print(json.dumps({"concurrency": concurrency, "requests": rows}), flush=True)
        rows = []
        for n in range(200, 200 + count):
            rows.append(await send(client, f"Вярні толькі наступны лік пасля {n}."))
        print(json.dumps({
            "sequence": count, "median_seconds": statistics.median(row["seconds"] for row in rows),
            "requests": rows,
        }), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.count <= 100:
        parser.error("--count must be in 1..100")
    asyncio.run(run(args.count))


if __name__ == "__main__":
    main()
