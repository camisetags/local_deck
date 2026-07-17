from pathlib import Path
from urllib.request import urlretrieve

ASSETS = {
    "BricolageGrotesque-Variable.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/bricolagegrotesque/BricolageGrotesque%5Bopsz%2Cwdth%2Cwght%5D.ttf",
    "InstrumentSans-Variable.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/instrumentsans/InstrumentSans%5Bwdth%2Cwght%5D.ttf",
    "IBMPlexMono-Regular.woff2": "https://raw.githubusercontent.com/IBM/plex/master/packages/plex-mono/fonts/complete/woff2/IBMPlexMono-Regular.woff2",
    "OFL-Bricolage.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/bricolagegrotesque/OFL.txt",
    "OFL-Instrument.txt": "https://raw.githubusercontent.com/google/fonts/main/ofl/instrumentsans/OFL.txt",
    "OFL-IBMPlex.txt": "https://raw.githubusercontent.com/IBM/plex/master/LICENSE.txt",
}
TARGET = Path(__file__).parents[1] / "src/localdeck/static/fonts"


def download_all(target):
    target.mkdir(parents=True, exist_ok=True)
    for name, url in ASSETS.items():
        urlretrieve(url, target / name)


if __name__ == "__main__":
    download_all(TARGET)
