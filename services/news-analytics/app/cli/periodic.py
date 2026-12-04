"""Run a bounded maintenance command on a monotonic cadence; failures restart the service."""
import argparse
import asyncio

from app.jobs.main import run


async def periodic(args):
    loop = asyncio.get_running_loop()
    while True:
        start = loop.time()
        await run(args)
        await asyncio.sleep(max(0, start + args.interval - loop.time()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["tick", "purge"])
    parser.add_argument("interval", type=int, choices=[30, 300])
    asyncio.run(periodic(parser.parse_args()))
