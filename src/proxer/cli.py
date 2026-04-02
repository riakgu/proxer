"""CLI entrypoint for proxer."""

import argparse
import logging
import sys

from proxer import config
from proxer.proxy.loader import load_proxies
from proxer.browser.batch_runner import run_batches


def main():
    parser = argparse.ArgumentParser(
        prog="proxer",
        description="Batch proxy checker — bind proxies to Chrome, open whoer.net",
    )
    parser.add_argument(
        "--file", "-f",
        default=config.DEFAULT_PROXY_FILE,
        help=f"Path to proxy list file (default: {config.DEFAULT_PROXY_FILE})",
    )
    parser.add_argument(
        "--batch-size", "-b",
        type=int,
        default=config.DEFAULT_BATCH_SIZE,
        help=f"Number of browsers per batch (default: {config.DEFAULT_BATCH_SIZE})",
    )
    parser.add_argument(
        "--url", "-u",
        default=config.DEFAULT_CHECK_URL,
        help=f"URL to open in each browser (default: {config.DEFAULT_CHECK_URL})",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL, logging.INFO),
        format=config.LOG_FORMAT,
        force=True,
    )
    logger = logging.getLogger("proxer")

    logger.info("🚀 Proxer — Batch Proxy Checker")
    logger.info("File: %s | Batch size: %d", args.file, args.batch_size)

    try:
        raw_proxies = load_proxies(args.file)
    except FileNotFoundError as e:
        logger.error("❌ %s", e)
        sys.exit(1)

    if not raw_proxies:
        logger.error("❌ Proxy file is empty: %s", args.file)
        sys.exit(1)

    run_batches(raw_proxies, args.batch_size, args.url)


if __name__ == "__main__":
    main()
