"""Reconcile the raw profile registry read by Hermes bot discovery."""

import sys
from pathlib import Path

NOTE = "Use gaming/jarvis for Jarvis."


def reconcile(doc, url):
    peers = doc.get("bot_peers") or {}
    current = peers.get("gaming")
    if current is not None and current.get("note") != NOTE:
        if url:
            raise ValueError("A manually managed gaming peer already exists")
        return False
    if url:
        target = {"url": url, "note": NOTE}
        if current == target:
            return False
        peers["gaming"] = target
        doc["bot_peers"] = peers
    elif current:
        del peers["gaming"]
    else:
        return False
    return True


if __name__ == "__main__":
    from hermes_cli.config_backend import read_config_doc, write_config_document

    path = Path("/opt/data/config.yaml")
    config = read_config_doc(path) if path.exists() else {}
    if reconcile(config, sys.argv[1]):
        write_config_document(path, config)
        print("updated")
