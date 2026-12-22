
import pandas as pd
from pathlib import Path

base = Path(__file__).resolve().parent.parent

input_file = base / "data/processed/PURE_XML.xlsx"
output_file = base / "data/processed/PURE_Processed.xlsx"

df = pd.read_excel(
    input_file,
    sheet_name="Requirements"
)

initial_count = len(df)

# 1. Giu lai noi dung goc
df["original_text"] = df["requirement_text"]

# 2. Chuan hoa khoang trang
df["normalized_text"] = (
    df["requirement_text"]
    .fillna("")
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
)

# 3. Phat hien noi dung trong
empty_mask = df["normalized_text"].eq("")

# 4. Phat hien yeu cau da bi xoa
deleted_mask = df["normalized_text"].str.fullmatch(
    r"(?:\d+(?:\.\d+)*\.?\s*)?deleted\.?",
    case=False,
    na=False
)

# 5. Luu cac dong bi loai
removed = df[empty_mask | deleted_mask].copy()

removed["removal_reason"] = "Empty or Deleted"

# 6. Giu cac yeu cau hop le
cleaned = df[~(empty_mask | deleted_mask)].copy()

# 7. Danh dau noi dung trung lap
cleaned["duplicate_key"] = (
    cleaned["normalized_text"].str.casefold()
)

cleaned["is_duplicate"] = (
    cleaned["duplicate_key"].duplicated(keep=False)
)

# 8. Dem so tu
cleaned["word_count"] = (
    cleaned["normalized_text"].str.split().str.len()
)

# 9. Danh dau du lieu can ra soat
cleaned["review_status"] = "Pending Annotation"

review_mask = (
    (cleaned["word_count"] < 5)
    | (cleaned["word_count"] > 100)
    | cleaned["is_duplicate"]
)

cleaned.loc[
    review_mask, "review_status"
] = "Needs Review"

# 10. Bo sung trang thai gan nhan
cleaned["annotation_status"] = "Unannotated"

# 11. Thong ke
statistics = pd.DataFrame({
    "metric": [
        "Original requirements",
        "Empty requirements",
        "Deleted requirements",
        "Removed requirements",
        "Remaining requirements",
        "Duplicate rows",
        "Needs review"
    ],
    "value": [
        initial_count,
        int(empty_mask.sum()),
        int(deleted_mask.sum()),
        len(removed),
        len(cleaned),
        int(cleaned["is_duplicate"].sum()),
        int(review_mask.sum())
    ]
})

# 12. Xuat Excel
with pd.ExcelWriter(
    output_file,
    engine="openpyxl"
) as writer:

    cleaned.to_excel(
        writer,
        sheet_name="Requirements",
        index=False
    )

    removed.to_excel(
        writer,
        sheet_name="Removed",
        index=False
    )

    cleaned[review_mask].to_excel(
        writer,
        sheet_name="Needs_Review",
        index=False
    )

    statistics.to_excel(
        writer,
        sheet_name="Statistics",
        index=False
    )

print(statistics.to_string(index=False))
print("\nDa xuat file:", output_file)