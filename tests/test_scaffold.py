import pytest
import yaml

from trane import content, scaffold


@pytest.fixture
def folder(library):
    d = library / "music" / "Big__2001__Box_Set"
    (d / "CD2").mkdir(parents=True)
    (d / "1-02 Second Song.mp3").write_bytes(b"x")
    (d / "1-01 First Song.mp3").write_bytes(b"x")
    (d / "CD2" / "2-01 First Song.mp3").write_bytes(b"x")
    (d / "folder.jpg").write_bytes(b"x")
    return d


def test_skeleton_from_file_names(folder):
    album_id, album = scaffold.skeleton(folder)
    assert album_id == "big-2001-box-set"
    assert album["dir"] == "Big__2001__Box_Set" and album["status"] == "draft"
    assert [(t["id"], t["file"], t["disc"]) for t in album["tracks"]] == [
        ("first-song", "1-01 First Song.mp3", 1),
        ("second-song", "1-02 Second Song.mp3", 1),
        ("first-song-2", "CD2/2-01 First Song.mp3", 2),
    ]


def test_single_disc_has_no_disc_field(library):
    album_id, album = scaffold.skeleton(library / "music" / "Tester__1960__Alpha")
    assert album_id == "alpha"  # the record whose match hits the folder
    assert album["year"] == 1960 and album["title"] == "Alpha"
    assert album["tracks"] == [{"title": "side one", "id": "side-one", "file": "01 side one.mp3", "duration": None}]


def test_main_writes_once(folder, capsys):
    scaffold.main(["Big__2001__Box_Set"])
    out = content.CONTENT / "albums" / "big-2001-box-set.yaml"
    assert yaml.safe_load(out.read_text())["tracks"][0]["id"] == "first-song"
    with pytest.raises(SystemExit, match="not overwritten"):
        scaffold.main([str(folder)])


def test_main_stdout_does_not_write(folder, capsys):
    scaffold.main(["Big__2001__Box_Set", "--stdout"])
    assert "first-song-2" in capsys.readouterr().out
    assert not (content.CONTENT / "albums" / "big-2001-box-set.yaml").exists()


def test_main_errors(library):
    with pytest.raises(SystemExit, match="no such folder"):
        scaffold.main(["Nope"])
    with pytest.raises(SystemExit, match="no audio files"):
        scaffold.main(["Other__Folder"])
    with pytest.raises(SystemExit, match="usage"):
        scaffold.main([])
