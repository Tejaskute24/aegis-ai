"""Flood ramp sensor simulator (normal -> rising -> critical -> spike)."""

from __future__ import annotations

import argparse
import time

import httpx

RAMP_VALUES = [1.2, 1.4, 1.5, 1.8, 2.1, 2.5, 2.9, 3.3, 3.8, 5.2]


def main() -> int:
    parser = argparse.ArgumentParser(description="Send simulated water-level readings.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--sensor-id", default="mumbra-wl-01")
    parser.add_argument("--simulator-key", default="")
    parser.add_argument("--token", default="")
    parser.add_argument("--interval", type=float, default=1.0)
    args = parser.parse_args()

    headers: dict[str, str] = {}
    if args.simulator_key:
        headers["X-Simulator-Key"] = args.simulator_key
    elif args.token:
        headers["Authorization"] = f"Bearer {args.token}"

    url = f"{args.base_url.rstrip('/')}/ingest/sensor"
    with httpx.Client(timeout=10.0) as client:
        for val in RAMP_VALUES:
            payload = {
                "sensor_id": args.sensor_id,
                "sensor_type": "water_level",
                "value": val,
                "unit": "m",
                "lat": 19.0728,
                "lng": 72.8826,
            }
            resp = client.post(url, json=payload, headers=headers)
            print(f"val={val} status={resp.status_code} body={resp.text[:160]}")
            time.sleep(args.interval)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
