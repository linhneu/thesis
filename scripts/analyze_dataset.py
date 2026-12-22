
import pandas as pd
from pathlib import Path

base = Path(__file__).resolve().parent.parent

file = base / "data/processed/PURE_XML.xlsx"

df = pd.read_excel(file, sheet_name="Requirements")

# 1. Thong ke tong quan
print("===== DATASET OVERVIEW =====")
print("Tong so yeu cau:", len(df))
print("Tong so tai lieu:", df["document_id"].nunique())

# 2. Kiem tra du lieu trong
print("\n===== MISSING VALUES =====")
print(df.isnull().sum())

# 3. Kiem tra ID trung lap
print("\n===== DUPLICATE ID =====")
print(df["requirement_id"].duplicated().sum())

# 4. Kiem tra noi dung trung lap
df["normalized_text"] = (
    df["requirement_text"]
    .fillna("")
    .str.lower()
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
)

duplicates = df[
    df["normalized_text"].duplicated(keep=False)
]

print("\n===== DUPLICATE CONTENT =====")
print("So dong noi dung trung:", len(duplicates))

# 5. Phan tich do dai yeu cau
df["word_count"] = df["normalized_text"].str.split().str.len()

print("\n===== WORD COUNT =====")
print(df["word_count"].describe())

# 6. Phat hien yeu cau bat thuong
short = df[df["word_count"] < 5]
long = df[df["word_count"] > 100]

print("\nYeu cau duoi 5 tu:", len(short))
print("Yeu cau tren 100 tu:", len(long))

# 7. Thong ke theo tai lieu
stats = df.groupby("source_file").agg(
    requirement_count=("requirement_id", "count"),
    average_words=("word_count", "mean")
).reset_index()

# 8. Xuat bao cao Excel
output = base / "data/processed/PURE_Quality_Report.xlsx"

with pd.ExcelWriter(output, engine="openpyxl") as writer:

    df.to_excel(
        writer, sheet_name="All_Requirements", index=False
    )

    stats.to_excel(
        writer, sheet_name="Statistics", index=False
    )

    duplicates.to_excel(
        writer, sheet_name="Duplicates", index=False
    )

    short.to_excel(
        writer, sheet_name="Short_Requirements", index=False
    )

    long.to_excel(
        writer, sheet_name="Long_Requirements", index=False
    )

    df.sample(n=min(50, len(df)), random_state=42).to_excel(
        writer, sheet_name="Manual_Review", index=False
    )

print("\nDa xuat bao cao:", output)
