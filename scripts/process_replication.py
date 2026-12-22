from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
import pandas as pd
from pathlib import Path

base = Path(__file__).resolve().parent.parent
folder = base / "data/raw/Replication2026"

output = (
    base / "data/processed/Replication2026_Processed.xlsx"
)

datasets = {
    "pure_clean.csv": "PURE",
    "userstories_clean.csv": "UserStories"
}

results = []

for filename, dataset_name in datasets.items():

    files = list(folder.rglob(filename))

    if len(files) != 1:
        raise ValueError(
            f"{filename}: Found {len(files)} files"
        )

    file = files[0]

    df = pd.read_csv(
        file,
        dtype=str,
        keep_default_na=False
    )

    # Kiem tra cau truc
    required_columns = {
        "instance_id",
        "source_file",
        "requirement_text",
        "label",
        "reasons"
    }

    if not required_columns.issubset(df.columns):
        raise ValueError(f"Invalid columns: {filename}")

    if not df["label"].isin(["0", "1"]).all():
        raise ValueError(f"Invalid labels: {filename}")

    # Giu lai ID va nhan goc
    df["source_id"] = df["instance_id"]
    df["original_label"] = df["label"]
    df["original_reasons"] = df["reasons"]
    df["original_text"] = df["requirement_text"]

    # Chuan hoa
    df["requirement_id"] = (
        "REP2026-" + df["instance_id"]
    )

    df["source_dataset"] = "Replication2026"
    df["source_subset"] = dataset_name
    df["source_data_file"] = filename

    df["normalized_text"] = (
        df["requirement_text"]
        .str.replace(r"\s+", " ", regex=True)
        .str.strip()
    )

    df["ambiguity_label"] = df["label"].astype(int)

    # Chua xac minh nguon gan nhan
    df["annotation_source"] = "Unverified"
    df["annotation_status"] = "Existing Label"

    # Chua mapping sang taxonomy cua luan van
    df["ambiguity_type"] = ""

    df["language"] = "EN"

    df["word_count"] = (
        df["normalized_text"].str.split().str.len()
    )

    results.append(df)

    print(dataset_name, ":", len(df), "records")

# Tong hop hai tap du lieu
data = pd.concat(results, ignore_index=True)

# Kiem tra trung lap theo noi dung
data["duplicate_key"] = (
    data["normalized_text"].str.casefold()
)

data["is_duplicate"] = (
    data["duplicate_key"].duplicated(keep=False)
)

# Kiem tra ID
if data["requirement_id"].duplicated().any():
    raise ValueError("Duplicate requirement IDs")

# Thong ke tong quan
statistics = pd.DataFrame({
    "metric": [
        "Total records",
        "PURE records",
        "UserStories records",
        "Positive labels",
        "Negative labels",
        "Empty requirements",
        "Repeated text records"
    ],
    "value": [
        len(data),
        int((data["source_subset"] == "PURE").sum()),
        int((data["source_subset"] == "UserStories").sum()),
        int((data["ambiguity_label"] == 1).sum()),
        int((data["ambiguity_label"] == 0).sum()),
        int(data["normalized_text"].eq("").sum()),
        int(data["is_duplicate"].sum())
    ]
})

# Thong ke nhan
label_distribution = pd.crosstab(
    data["source_subset"],
    data["ambiguity_label"],
    margins=True
).reset_index()

# Thong ke reasons
reasons = data[["source_subset", "reasons"]].copy()

reasons["reason"] = reasons["reasons"].str.split(",")
reasons = reasons.explode("reason")
reasons["reason"] = reasons["reason"].str.strip()
reasons = reasons[reasons["reason"] != ""]

reason_distribution = pd.crosstab(
    reasons["reason"],
    reasons["source_subset"]
).reset_index()

# Loai bo ky tu khong hop le doi voi Excel
def sanitize_excel(value):
    if isinstance(value, str):
        return ILLEGAL_CHARACTERS_RE.sub(" ", value)
    return value

data = data.map(sanitize_excel)
statistics = statistics.map(sanitize_excel)
label_distribution = label_distribution.map(sanitize_excel)
reason_distribution = reason_distribution.map(sanitize_excel)

# Xuat Excel
output.parent.mkdir(parents=True, exist_ok=True)

with pd.ExcelWriter(output, engine="openpyxl") as writer:

    data.to_excel(
        writer,
        sheet_name="Requirements",
        index=False
    )

    statistics.to_excel(
        writer,
        sheet_name="Statistics",
        index=False
    )

    label_distribution.to_excel(
        writer,
        sheet_name="Label_Distribution",
        index=False
    )

    reason_distribution.to_excel(
        writer,
        sheet_name="Reason_Distribution",
        index=False
    )

    data[data["is_duplicate"]].to_excel(
        writer,
        sheet_name="Duplicates",
        index=False
    )

print("\n", statistics.to_string(index=False))
print("\nDa xuat file:", output)
