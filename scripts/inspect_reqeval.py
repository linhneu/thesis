
import pandas as pd
from pathlib import Path

base = Path(__file__).resolve().parent.parent

folder = base / "data/raw/ReqEval"

files = sorted(folder.rglob("*.tsv"))

print("Tong so file TSV:", len(files))

for file in files:

    df = pd.read_csv(
    file,
    sep="\t",
    dtype=str,
    keep_default_na=False,
    quoting=3,
    engine="python"
    )

    print("\n==========================")
    print("File:", file.name)

    print("So dong:", len(df))
    print("So cot:", len(df.columns))

    print("\nDanh sach cot:")
    print(df.columns.tolist())

    print("\n5 dong dau tien:")
    print(df.head().to_string(index=False))

    print("\nDu lieu trong:")
    print(df.eq("").sum())

    print("\nSo dong trung lap:")
    print(df.duplicated().sum())

    print("\nPhan bo gia tri tung cot:")

    for column in df.columns:

        if df[column].nunique() <= 10:

            print("\nCot:", column)
            print(df[column].value_counts())

