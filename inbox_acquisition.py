"""Explicit, bounded schema mapping for fictional offline CSV inboxes."""
import csv
import io
import json
import re

import attended

HEADER = re.compile(r"[A-Za-z][A-Za-z0-9 _-]{0,39}", re.ASCII)
CONFIG = {"channel_column", "message_column", "default_channel"}
MAX_COLUMNS = 12


def acquire_csv(blob, config, style, advisory=False):
    if not 1 <= len(blob) <= attended.LIMIT:
        attended.reject("CSV exceeds the local byte limit or is empty.")
    if set(config) != CONFIG:
        attended.reject("Use the supplied CSV mapping fields.")
    channel_col, message_col, default = (config[k] for k in ("channel_column", "message_column", "default_channel"))
    if not HEADER.fullmatch(message_col) or (channel_col and not HEADER.fullmatch(channel_col)):
        attended.reject("Name the message column and optionally a distinct channel column.")
    if channel_col == message_col or (channel_col and default) or (not channel_col and default not in attended.CHANNELS):
        attended.reject("Choose either a channel column or a fixed reviewed channel, not both.")
    try:
        reader = csv.reader(io.StringIO(blob.decode("utf-8-sig"), newline=""), strict=True)
        headers = next(reader, [])
        if (not 1 <= len(headers) <= MAX_COLUMNS or any(not HEADER.fullmatch(x) for x in headers)
                or len({x.casefold() for x in headers}) != len(headers)
                or message_col not in headers or (channel_col and channel_col not in headers)):
            attended.reject("CSV requires unique simple headers matching the supplied column names.")
        msg_ix = headers.index(message_col)
        ch_ix = headers.index(channel_col) if channel_col else None
        rows = []
        for i, row in enumerate(reader, 1):
            if i > attended.MAX_CASES or len(row) != len(headers):
                attended.reject("CSV must have one to 50 records with the same width as its header.")
            inspected = row[ch_ix].strip() if ch_ix is not None else default
            if inspected not in attended.CHANNELS:
                attended.reject("A CSV channel is unsupported; use listed values or a fixed channel.")
            rows.append({"message": row[msg_ix], "channel": inspected})
    except (UnicodeError, csv.Error):
        attended.reject("Use valid UTF-8 comma-separated CSV.")
    batch = attended.intake(json.dumps(rows, ensure_ascii=False).encode(), "fictional", style, advisory=advisory)
    batch["acquisition"] = {"format": "mapped_fictional_csv", "mapped_columns": 2 if channel_col else 1,
                            "discarded_columns": len(headers) - (2 if channel_col else 1)}
    return batch
