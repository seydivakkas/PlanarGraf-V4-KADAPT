"""Run the actual packaged HTTP application; no mocked responses."""

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path


def smoke(command):
    proc = subprocess.Popen(command + ["--no-browser"])
    base = "http://127.0.0.1:8765"

    def request(path, body=None):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(
            base + path, data=data, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()

    try:
        for _ in range(120):
            if proc.poll() is not None:
                raise RuntimeError("Packaged server exited")
            try:
                if json.loads(request("/api/version"))["version"] == "5.0.0":
                    break
            except (OSError, ValueError):
                pass
            time.sleep(0.25)
        else:
            raise RuntimeError("V5 server not ready")
        assert b"researchpanel" in request("/")
        for asset in (
            "app.mjs",
            "graph.mjs",
            "api.mjs",
            "experiments.mjs",
            "research.mjs",
            "style.css",
        ):
            assert request("/web/" + asset)
        nodes = list("123456")
        edges = [[a, b] for i, a in enumerate(nodes) for b in nodes[i + 1 :]]
        for mode in ("quick", "kadapt", "custom_hybrid"):
            body = {
                "nodes": nodes,
                "edges": edges,
                "mode": mode,
                "budget": 3,
                "iterations": 30,
                "reuse": False,
                "strategy": "exact",
            }
            if mode == "custom_hybrid":
                body["custom_hybrid"] = {
                    "name": "V5 release",
                    "stage1": "delta",
                    "refine_ops": [
                        "memory",
                        "cache",
                        "hitting_set",
                        "guided_delta",
                        "multi_exchange",
                        "local_ilp",
                    ],
                    "use_global_ilp": True,
                    "ilp_share": 40,
                }
            r = json.loads(request("/api/solve", body))
            assert (
                r["app_version"] == "5.0.0"
                and r["geometry_verified"]
                and r["crossings"] == 0
            )
            assert len(r["final_edges"]) == 12 and len(r["removed"]) == 3
            if mode == "quick":
                assert r["research"]["oracle"] == "rustworkx"
            if mode == "kadapt":
                k = r["research"]
                assert k["algorithm"] == "K-ADAPT V2" and k["optimal"]
                for b in k["blocks"]:
                    assert {
                        "conflict_hypergraph",
                        "hitting_set",
                        "guided_delta",
                        "multi_exchange",
                        "local_ilp",
                        "controller",
                        "optimality",
                        "incremental",
                    } <= b.keys()
            print("PACKAGED V5 PASS:", mode)
    finally:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True
            )
        else:
            proc.terminate()
        proc.wait(timeout=20)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe")
    p.add_argument("--source")
    a = p.parse_args()
    if bool(a.exe) == bool(a.source):
        p.error("Choose exactly one of --exe or --source")
    smoke(
        [str(Path(a.exe).resolve())]
        if a.exe
        else [sys.executable, str(Path(a.source).resolve())]
    )
