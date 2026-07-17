from mutagen.id3 import ID3, TXXX

from localdeck.identity import read_localdeck_id


def test_identity_rejects_id3_only_file(tmp_path):
    path = tmp_path / "id3-only.mp3"
    tags = ID3()
    tags.add(TXXX(encoding=3, desc="LOCALDECK_ID", text=["owned"]))
    tags.save(path)
    assert read_localdeck_id(path) is None


def test_identity_reads_matching_tag_from_real_mp3(tmp_path, mp3_factory):
    path = mp3_factory(tmp_path / "audio.mp3", "owned")
    assert read_localdeck_id(path) == "owned"
