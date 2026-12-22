import json
import re
from pathlib import Path
from collections import Counter

base = Path(__file__).resolve().parent.parent
folder = base / "data/raw/ReqEval"

pattern = r"<referential>(.*?)</referential>"

for file in sorted(folder.rglob("*.tsv")):

    print("\nFile:", file.name)

    stats = Counter()

    with open(file, encoding="utf-8-sig") as f:

        next(f)

        for line_number, line in enumerate(f, 2):

            fields = line.rstrip("\r\n").split("\t")

            if len(fields) < 3:
                print("Invalid record:", line_number)
                continue

            source_id = fields[0]
            sentence = fields[1]
            label = fields[2]

            matches = re.findall(
                pattern,
                sentence,
                flags=re.DOTALL
            )

            stats[len(matches)] += 1

            if len(matches) != 1:

                print("\n-------------------")
                print("Line:", line_number)
                print("ID:", source_id)
                print("Label:", label)
                print("Number of tags:", len(matches))
                print("Sentence:", sentence)
                print("Matches:", matches)

    print("\nStatistics:", dict(stats))
