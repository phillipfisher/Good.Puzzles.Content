# Good Puzzles Content
Original, family-friendly picture library shared by sliding picture and traditional jigsaw modes in [Good.Puzzles](https://github.com/phillipfisher/Good.Puzzles). One immutable package per picture; the game generates cuts and tiles, not the author. Number boards need no content.

- [Format](docs/FORMAT.md), [editorial and publishing](docs/PUBLISHING.md), [provenance](art/PROVENANCE.md)
- Source assets and author metadata: art/<id>/image.jpg and puzzle.json
- Immutable releases: packages/<id>/<version>.goodpuzzle
- Machine-readable index: catalog.json. Schemas in schemas/.
- All final artifacts bundled initially; no purchase, time limit or account.

Run from repository root:
```sh
python -m pip install -r requirements.txt
python tools/content.py build
python tools/content.py validate
python -m unittest discover -s tests -v
```
Build refuses to overwrite a changed immutable package; increase content version for a changed release. Author tool designed for Python 3.12+ with pinned Pillow/jsonschema. Actual mobile engine is implemented separately; packaging validation is not proof of runtime gameplay. View catalog thumbnails by opening packages or the source images.

No app runtime code, credentials, signing, store workflows or family information in this repo.
