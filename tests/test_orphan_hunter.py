from backend.core.orphan_hunter import OrphanHunter


def test_orphans_exclude_installed_apple_and_plain_names(roots, mac):
    for name in ["com.apple.mail.plist", "com.example.studio.plist", "Studio.plist",
                 "com.example.studio.helper.plist", "COM.EXAMPLE.STUDIO.plist"]:
        (roots.library / "Preferences" / name).write_bytes(b"123")
    result = OrphanHunter(roots).scan()
    assert [o.identifier for o in result.orphans] == ["com.gone.editor"]
    assert result.total_orphan_bytes == 20


def test_orphan_suffix_and_case_grouping(roots, mac):
    state = roots.library / "Saved Application State/COM.GONE.EDITOR.savedState"
    state.mkdir()
    (state / "state").write_bytes(b"12345")
    result = OrphanHunter(roots).scan()
    assert len(result.orphans) == 1
    assert result.orphans[0].total_bytes == 25
    assert len(result.orphans[0].paths) == 2


def test_orphan_symlink_and_shared_group_are_not_suggested(roots, mac):
    (roots.library / "Containers/com.evil.app").symlink_to("/System")
    shared = roots.library / "Group Containers/TEAM.com.example.studio"
    shared.mkdir()
    (shared / "data").write_bytes(b"123")
    assert [o.identifier for o in OrphanHunter(roots).scan().orphans] == ["com.gone.editor"]
