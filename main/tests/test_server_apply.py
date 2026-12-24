"""The Transfer's Apply route, past the transfer itself.

Report #18: the files were written, then clearing the text cache raised, so
the page said the whole job had failed.

    python -m tests.test_server_apply
"""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from unittransfer.routes import transfers as server  # noqa: E402
from unittransfer.server import Handler  # noqa: E402


def test_apply_clears_the_destination_text_cache():
    root = Path("dest_root")
    plan = SimpleNamespace(unit_type="u", resolved_type="u", skipped=False,
                           options=SimpleNamespace(base_type=None),
                           dest=SimpleNamespace(root=root, name="dst"),
                           summary=lambda: "")
    handler = SimpleNamespace(_plan_of=lambda body: plan,
                              registry=SimpleNamespace(invalidate=lambda name: None))
    cleared = []
    keep = server.apply_transfer, server._plan_payload, server._clear_cache
    server.apply_transfer = lambda p: {"id": "x"}
    server._plan_payload = lambda p: {}
    server._clear_cache = lambda mod_root, out, rec, name: cleared.append((mod_root, name))
    try:
        Handler._apply(handler, {"source": "src", "dest": "dst"})
    finally:
        server.apply_transfer, server._plan_payload, server._clear_cache = keep
    assert cleared == [(root, "dst")]


if __name__ == "__main__":
    # the suite runner runs a module, not pytest
    test_apply_clears_the_destination_text_cache()
    print("  [OK ] test_apply_clears_the_destination_text_cache\n\n1/1 checks passed")
