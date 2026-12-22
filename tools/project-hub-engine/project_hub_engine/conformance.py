import json
from pathlib import Path


def _walk_forbidden_keys(value, forbidden, *, pointer="$"):
    hits = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_pointer = f"{pointer}.{key}"
            if key in forbidden:
                hits.append(child_pointer)
            hits.extend(_walk_forbidden_keys(child, forbidden, pointer=child_pointer))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            hits.extend(
                _walk_forbidden_keys(child, forbidden, pointer=f"{pointer}[{index}]")
            )
    return hits


def assert_adapter_vector_hygiene(vectors, adapter, adapter_name="adapter"):
    """
    Refuse vector sets that are incompatible with an adapter's stated key rules.

    This is currently used for peers such as Hologram, whose object-addressing
    helpers strip `id` and `alsoKnownAs` before hashing.
    """
    forbidden = set(getattr(adapter, "forbidden_keys", ()))
    if not forbidden:
        return

    offenders = []

    for test in vectors.get("absolute", []):
        for hit in _walk_forbidden_keys(test.get("input"), forbidden):
            offenders.append(f"absolute:{test['id']}:{hit}")

    for test in vectors.get("relational", []):
        for hit in _walk_forbidden_keys(test.get("a"), forbidden):
            offenders.append(f"relational:{test['id']}:a:{hit}")
        for hit in _walk_forbidden_keys(test.get("b"), forbidden):
            offenders.append(f"relational:{test['id']}:b:{hit}")

    for test in vectors.get("cross_impl_only", []):
        for hit in _walk_forbidden_keys(test.get("input"), forbidden):
            offenders.append(f"cross_impl_only:{test['id']}:{hit}")

    if offenders:
        shown = ", ".join(offenders[:4])
        if len(offenders) > 4:
            shown += ", ..."
        forbidden_list = ", ".join(sorted(forbidden))
        raise ValueError(
            f"{adapter_name} cannot safely run these vectors because it strips or "
            f"special-cases {forbidden_list}; found {shown}"
        )


def run_conformance(adapter, vectors_path="vectors.json", name="adapter", *,
                    cross_impl_adapters=None):
    """
    Run absolute, relational, cross-implementation, and must-reject vectors.

    The adapter must be a callable mapping a Python JSON value to a label string.
    If it also exposes `raw(text: str) -> str`, the runner will exercise raw-text
    rejection gates such as duplicate-key handling.

    `cross_impl_adapters`, when provided, maps peer adapter names to callables.
    Cross-implementation vectors compare the current adapter against those peers.
    """
    path = Path(vectors_path)
    vectors = json.loads(path.read_text(encoding="utf-8"))
    assert_adapter_vector_hygiene(vectors, adapter, name)
    rows = []

    for test in vectors["absolute"]:
        try:
            got = adapter(test["input"])
            ok = got == test["expect_label"]
            detail = "" if ok else f"got {got[:24]}..."
        except Exception as exc:  # pragma: no cover - kept intentionally broad
            ok, detail = False, f"error: {exc}"
        rows.append((test["id"], test["gate"], "absolute", ok, detail, False))

    for test in vectors["relational"]:
        expected_divergence = bool(test.get("known_divergence"))
        try:
            label_a = adapter(test["a"])
            label_b = adapter(test["b"])
            agree = label_a == label_b
            ok = agree if test["relation"] == "equal" else not agree
            detail = "" if ok else f"{test['relation']} violated"
        except Exception as exc:  # pragma: no cover - kept intentionally broad
            ok, detail = False, f"error: {exc}"
        rows.append(
            (test["id"], test["gate"], test["relation"], ok, detail, expected_divergence)
        )

    peers = cross_impl_adapters or {}
    peer_hygiene_errors = {}
    for peer_name, peer in peers.items():
        try:
            assert_adapter_vector_hygiene(vectors, peer, peer_name)
        except ValueError as exc:
            peer_hygiene_errors[peer_name] = str(exc)
    for test in vectors.get("cross_impl_only", []):
        if not peers:
            rows.append(
                (
                    test["id"],
                    test["gate"],
                    "cross-impl",
                    None,
                    "SKIP: no peer adapters supplied",
                    False,
                )
            )
            continue

        try:
            reference_label = adapter(test["input"])
        except Exception as exc:  # pragma: no cover - kept intentionally broad
            rows.append(
                (
                    test["id"],
                    test["gate"],
                    "cross-impl",
                    False,
                    f"reference error: {exc}",
                    False,
                )
            )
            continue

        for peer_name, expectation in test.get("predictions", {}).items():
            peer = peers.get(peer_name)
            if peer is None:
                rows.append(
                    (
                        f"{test['id']}:{peer_name}",
                        test["gate"],
                        "cross-impl",
                        None,
                        "SKIP: named peer adapter not supplied",
                        False,
                    )
                )
                continue
            hygiene_error = peer_hygiene_errors.get(peer_name)
            if hygiene_error is not None:
                rows.append(
                    (
                        f"{test['id']}:{peer_name}",
                        test["gate"],
                        "cross-impl",
                        False,
                        hygiene_error,
                        False,
                    )
                )
                continue
            try:
                peer_label = peer(test["input"])
                agree = peer_label == reference_label
                if expectation == "same_as_reference":
                    ok = agree
                    detail = "" if ok else "peer diverged from reference"
                elif expectation == "diverges_from_reference":
                    ok = not agree
                    detail = "" if ok else "peer matched reference unexpectedly"
                else:
                    ok = False
                    detail = f"unknown prediction {expectation!r}"
            except Exception as exc:  # pragma: no cover - kept intentionally broad
                ok, detail = False, f"error: {exc}"
            rows.append(
                (
                    f"{test['id']}:{peer_name}",
                    test["gate"],
                    "cross-impl",
                    ok,
                    detail,
                    False,
                )
            )

    raw = getattr(adapter, "raw", None)
    raw_control_error = None
    if raw is not None:
        try:
            control_label = raw('{"control":1}')
            if not isinstance(control_label, str) or not control_label:
                raw_control_error = (
                    "raw-text entry point did not return a non-empty label for "
                    "valid control input"
                )
        except Exception as exc:  # pragma: no cover - kept intentionally broad
            raw_control_error = f"raw-text control input failed: {exc}"
    for test in vectors["must_reject"]:
        if raw is None:
            rows.append(
                (
                    test["id"],
                    test["gate"],
                    "reject",
                    None,
                    "SKIP: adapter exposes no raw-text entry point",
                    False,
                )
            )
            continue
        if raw_control_error is not None:
            rows.append(
                (
                    test["id"],
                    test["gate"],
                    "reject",
                    False,
                    raw_control_error,
                    False,
                )
            )
            continue
        try:
            raw(test["input_raw"])
            ok, detail = False, "accepted; should have been rejected"
        except Exception:
            ok, detail = True, ""
        rows.append((test["id"], test["gate"], "reject", ok, detail, False))

    print(f"\n=== {name} ===")
    passed = failed = expected = skipped = 0
    for vector_id, gate, kind, ok, detail, expected_divergence in rows:
        if ok is None:
            status, skipped = "SKIP", skipped + 1
        elif ok:
            status, passed = "PASS", passed + 1
        elif expected_divergence:
            status, expected = "XDIV", expected + 1
        else:
            status, failed = "FAIL", failed + 1
        print(f"  {status}  {vector_id:3} gate{gate} {kind:10} {detail}")

    print(
        f"  -> {passed} pass, {failed} fail, "
        f"{expected} expected-divergence, {skipped} skipped"
    )
    return {
        "passed": passed,
        "failed": failed,
        "expected_divergence": expected,
        "skipped": skipped,
        "rows": rows,
    }
