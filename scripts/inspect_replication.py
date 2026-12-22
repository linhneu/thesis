
import pandas as pd
from pathlib import Path

base = Path(__file__).resolve().parent.parent
folder = base / "data/raw/Replication2026"

if not folder.exists():
    raise FileNotFoundError(folder)

# 1. Kiem tra cau truc thu muc
print("===== FILE INVENTORY =====")

for file in sorted(folder.rglob("*")):
    if file.is_file():
        print(file.relative_to(folder))

# 2. Tim cac file du lieu CSV
files = sorted(folder.rglob("*.csv"))

print("\nTong so file CSV:", len(files))

# 3. Phan tich tung file
for file in files:

    print("\n" + "=" * 60)
    print("File:", file.relative_to(folder))

    try:
        df = pd.read_csv(
            file,
            encoding="utf-8-sig",
            dtype=str,
            keep_default_na=False
        )

        print("\nSo dong:", len(df))
        print("So cot:", len(df.columns))

        print("\nDanh sach cot:")
        print(df.columns.tolist())

        print("\n3 dong dau tien:")
        print(df.head(3).to_string(index=False))

        print("\nDu lieu trong:")
        print(df.eq("").sum())

        print("\nSo dong trung lap:")
        print(df.duplicated().sum())

        print("\nPhan bo gia tri:")

        for column in df.columns:

            unique_count = df[column].nunique()

            print(
                f"\nCot {column}: "
                f"{unique_count} gia tri khac nhau"
            )

            if unique_count <= 15:
                print(df[column].value_counts())

    except Exception as error:
        print("Loi doc file:", error)

# 4. Tim tai lieu mo ta dataset
print("\n===== DOCUMENTATION =====")

for file in sorted(folder.rglob("*.md")):

    print("\nFile:", file.relative_to(folder))

    if any(
        key in file.name.lower()
        for key in ["readme", "replication", "dataset"]
    ):
        print(file.read_text(
            encoding="utf-8",
            errors="replace"
        ))
