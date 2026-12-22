
import xml.etree.ElementTree as ET
from pathlib import Path
from collections import Counter

base = Path(__file__).resolve().parent.parent
folder = base / "data/raw/PURE/XMLZIPFile"

files = sorted(folder.rglob("*.xml"))

print("Tong so file XML:", len(files))

for file in files:

    root = ET.parse(file).getroot()

    tags = Counter(
        element.tag.split("}")[-1]
        for element in root.iter()
    )

    print("\nFile:", file.name)
    print("So the req:", tags.get("req", 0))
    print("Danh sach the:", dict(tags))
