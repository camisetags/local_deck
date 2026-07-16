from dataclasses import replace

from localdeck.filenames import safe_mp3_path, sanitize
from localdeck.models import Song

SONG = Song(id="abcdef123456", url="https://example.test", title="Título", artist="Artista")


def test_preferred_name_uses_artist_and_title(tmp_path):
    assert safe_mp3_path(tmp_path, SONG).name == "Artista - Título.mp3"


def test_collision_gets_stable_id_suffix(tmp_path):
    (tmp_path / "Artista - Título.mp3").touch()
    result = safe_mp3_path(tmp_path, SONG)
    assert result.name == f"Artista - Título [{SONG.id[:8]}].mp3"


def test_existing_suffixed_name_is_not_overwritten(tmp_path):
    (tmp_path / "Artista - Título.mp3").touch()
    (tmp_path / "Artista - Título [abcdef12].mp3").touch()
    result = safe_mp3_path(tmp_path, SONG)
    assert result.name == "Artista - Título [abcdef12-2].mp3"


def test_broken_symlinks_are_treated_as_collisions(tmp_path):
    preferred = tmp_path / "Artista - Título.mp3"
    suffixed = tmp_path / "Artista - Título [abcdef12].mp3"
    preferred.symlink_to(tmp_path / "outside-preferred")
    suffixed.symlink_to(tmp_path / "outside-suffixed")
    assert safe_mp3_path(tmp_path, SONG).name == "Artista - Título [abcdef12-2].mp3"


def test_sanitize_removes_separators_controls_and_normalizes_spaces():
    assert sanitize("  Ar/tista:\x00\n  Título\t ") == "Artista Título"


def test_sanitize_prevents_dot_segments():
    assert sanitize(".") == "Sem título"
    assert sanitize("..") == "Sem título"


def test_generated_path_stays_inside_root_with_hostile_metadata(tmp_path):
    song = replace(SONG, artist="../../", title="../escape", id="../../evil")
    (tmp_path / "- ..escape.mp3").touch()
    result = safe_mp3_path(tmp_path, song)
    assert result.parent == tmp_path
    assert result.resolve().is_relative_to(tmp_path.resolve())
