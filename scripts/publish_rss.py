#!/usr/bin/env python3

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as etree

DEFAULT_MAX_LENGTH = 9999
DEFAULT_HASHTAGS = "#kotlin #fediverse #procyonproject"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Publish the n-th item (0-based) of an RSS feed."
    )
    parser.add_argument(
        "--feed",
        default="docs/blog/rss.xml",
        help="XML RSS path (default: docs/blog/rss.xml)",
    )
    parser.add_argument(
        "--index",
        type=int,
        default=0,
        help="0-based index of the RSS item to publish (0 = most recent)",
    )
    parser.add_argument(
        "--max-length",
        type=int,
        default=DEFAULT_MAX_LENGTH,
        help=f"Maximum status length in characters (default: {DEFAULT_MAX_LENGTH})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the post without sending it to the API",
    )
    return parser.parse_args()


def normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def truncate_text(text: str, max_len: int) -> str:
    if max_len <= 0:
        return ""
    if len(text) <= max_len:
        return text
    if max_len == 1:
        return "…"

    cut = text[: max_len - 1]
    if not text[max_len - 1].isspace() and " " in cut:
        cut = cut.rsplit(" ", 1)[0]

    cut = cut.rstrip(" \t\n\r,;:-–—(")
    if not cut:
        cut = text[: max_len - 1].rstrip()

    return f"{cut}…"


def build_status_text(
    title: str,
    description: str,
    link: str,
    hashtags: str = DEFAULT_HASHTAGS,
    max_length: int = DEFAULT_MAX_LENGTH,
) -> str:
    title = normalize_whitespace(title)
    description = normalize_whitespace(description)
    link = link.strip()
    hashtags = normalize_whitespace(hashtags)

    footer = "\n".join(part for part in (link, hashtags) if part)

    if description:
        prefix = f"{title}\n\n" if title else ""
        suffix = f"\n\n{footer}" if footer else ""
        available = max_length - len(prefix) - len(suffix)
        if available > 1:
            truncated_desc = truncate_text(description, available)
            return f"{prefix}{truncated_desc}{suffix}"

    if title and footer:
        available_title = max_length - len(footer) - 2
        if available_title > 0:
            return f"{truncate_text(title, available_title)}\n\n{footer}"
        return footer

    return truncate_text(title or footer, max_length)


def main() -> int:
    args = parse_args()

    instance_url = os.environ.get("FEDIVERSE_INSTANCE", "").rstrip("/")
    access_token = os.environ.get("FEDIVERSE_TOKEN", "")

    if not args.dry_run and (not instance_url or not access_token):
        print(
            "Error: environment variables FEDIVERSE_INSTANCE and FEDIVERSE_TOKEN are mandatory.",
            file=sys.stderr,
        )
        return 1

    try:
        tree = etree.parse(args.feed)
    except (etree.ParseError, FileNotFoundError) as exc:
        print(f"Error reading feed '{args.feed}': {exc}", file=sys.stderr)
        return 1

    root = tree.getroot()
    items = root.findall("./channel/item")

    if not items:
        print("No <item> found in feed.")
        return 0

    if args.index < 0 or args.index >= len(items):
        print(
            f"Error: index {args.index} out of range (available items: 0..{len(items) - 1}).",
            file=sys.stderr,
        )
        return 1

    item = items[args.index]
    title = item.findtext("title") or ""
    description = item.findtext("description") or ""
    link = item.findtext("link") or ""

    status_text = build_status_text(
        title=title,
        description=description,
        link=link,
        max_length=args.max_length,
    )

    if args.dry_run:
        print(f"[DRY-RUN] Post text ({len(status_text)}/{args.max_length} chars):")
        print(status_text)
        return 0

    payload = json.dumps({
        "status": status_text,
        "visibility": "public",
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{instance_url}/api/v1/statuses",
        data=payload,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "User-Agent": "GitHubActions-RSS-Poster/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print(f"Successfully published (index {args.index}). HTTP {resp.status}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"HTTP error {exc.code} in API call: {body}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Error in API call: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
