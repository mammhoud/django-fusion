from django_fusion.comp._init import ComponentRegistry


def test_registry_snapshot_restore():
    reg = ComponentRegistry()
    snap = reg.snapshot()
    reg._ambiguous_aliases.add("x")
    reg.restore(snap)
    assert "x" not in reg._ambiguous_aliases
