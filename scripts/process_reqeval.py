import json
import re
from pathlib import Path
import pandas as pd

base = Path(__file__).resolve().parent.parent
folder = base / 'data/raw/ReqEval'
output = base / 'data/processed/ReqEval_Processed.xlsx'

files = sorted(folder.rglob('*.tsv'))
if not files:
    raise FileNotFoundError(f'No TSV files in {folder}')

results = []
repair_logs = []
label_mapping = {'NOCUOUS': 1, 'INNOCUOUS': 0}
pattern = re.compile(r'<referential>(.*?)</referential>', re.DOTALL)

for file in files:
    with file.open(encoding='utf-8-sig') as f:
        header = next(f).rstrip('\r\n').split('\t')
        if header != ['ID', 'Sentence', 'Detected as', 'Resolved as']:
            raise ValueError(f'{file.name}: Unexpected header {header}')

        for line_number, line in enumerate(f, 2):
            fields = line.rstrip('\r\n').split('\t')
            original_fields = len(fields)
            # Repair only the known formatting problems.
            while len(fields) > 4 and fields[-1] == '':
                fields.pop()
            if len(fields) == 3:
                fields.append('')
            if len(fields) != 4:
                raise ValueError(f'{file.name}:{line_number}: Unexpected fields: {fields!r}')

            source_id, sentence, original_label, resolved = fields
            label = original_label.strip().upper()
            if label not in label_mapping:
                raise ValueError(f'{source_id}: Unknown label {label!r}')
            if original_fields != 4:
                repair_logs.append({
                    'source_file': file.name,
                    'source_line': line_number,
                    'source_id': source_id,
                    'original_fields': original_fields,
                    'corrected_fields': len(fields),
                    'action': 'Pad missing final field' if original_fields == 3 else 'Remove extra empty trailing fields'
                })

            # Preserve every marked span and its offsets in requirement_text.
            target_spans = []
            removed_length = 0
            for match in pattern.finditer(sentence):
                target = match.group(1)
                start = match.start() - removed_length
                target_spans.append({'text': target, 'start': start, 'end': start + len(target)})
                removed_length += len(match.group(0)) - len(target)
            clean_text = pattern.sub(lambda m: m.group(1), sentence)
            for span in target_spans:
                assert clean_text[span['start']:span['end']] == span['text']
            # A record-level label is not a separate label for each span.
            review = 'Valid' if target_spans and not re.search(r'</?referential\b', clean_text, re.I) else 'Needs Review'
            results.append({
                'record_id': f'REQEVAL-{len(results)+1:04d}',
                'source_id': source_id,
                'source_dataset': 'ReqEval',
                'source_file': file.name,
                'source_line': line_number,
                'original_text': sentence,
                'requirement_text': clean_text,
                'target_span_count': len(target_spans),
                'target_spans': json.dumps(target_spans, ensure_ascii=False),
                'span_review_status': review,
                'original_label': original_label,
                'ambiguity_label': label_mapping[label],
                'evaluated_type': 'AMB04',
                'ambiguity_type': 'AMB04' if label == 'NOCUOUS' else '',
                'label_scope': 'Record / marked referential expressions',
                'resolved_as': resolved,
                'original_split': file.stem,
                'language': 'EN',
                'annotation_source': 'Human'
            })

if not results:
    raise ValueError('No records extracted')
df = pd.DataFrame(results)
repairs = pd.DataFrame(repair_logs, columns=['source_file','source_line','source_id','original_fields','corrected_fields','action'])
# Offsets refer to requirement_text, not normalized_text.
df['normalized_text'] = df['requirement_text'].str.replace(r'\s+', ' ', regex=True).str.strip()
df['duplicate_sentence'] = df['normalized_text'].duplicated(keep=False)
df['word_count'] = df['requirement_text'].str.split().str.len()
training_texts = set(df.loc[df['original_split'] == 'training', 'normalized_text'])
test_texts = set(df.loc[df['original_split'] == 'test', 'normalized_text'])
overlap = training_texts & test_texts
overlap_df = df[df['normalized_text'].isin(overlap)]
review_df = df[df['span_review_status'] == 'Needs Review']
statistics = pd.DataFrame([
    ('Total records', len(df)),
    ('Unique sentences', df['normalized_text'].nunique()),
    ('Unique source IDs', df['source_id'].nunique()),
    ('Nocuous', int(df['ambiguity_label'].eq(1).sum())),
    ('Innocuous', int(df['ambiguity_label'].eq(0).sum())),
    ('Training records', int(df['original_split'].eq('training').sum())),
    ('Test records', int(df['original_split'].eq('test').sum())),
    ('Repaired records', len(repairs)),
    ('Duplicate source IDs', int(df['source_id'].duplicated().sum())),
    ('Repeated sentence records', int(df['duplicate_sentence'].sum())),
    ('Multiple span records', int(df['target_span_count'].gt(1).sum())),
    ('Total marked spans', int(df['target_span_count'].sum())),
    ('Span records needing review', len(review_df)),
    ('Training/Test sentence overlap', len(overlap)),
], columns=['metric', 'value'])
label_stats = pd.crosstab(df['original_split'], df['original_label'], margins=True).reset_index()
output.parent.mkdir(parents=True, exist_ok=True)
with pd.ExcelWriter(output, engine='openpyxl') as writer:
    for name, table in {
        'Requirements': df,
        'Statistics': statistics,
        'Label_Distribution': label_stats,
        'Repair_Log': repairs,
        'Repeated_Sentences': df[df['duplicate_sentence']],
        'Split_Overlap': overlap_df,
        'Needs_Review': review_df,
    }.items():
        table.to_excel(writer, sheet_name=name, index=False)
print(statistics.to_string(index=False))
print('\nDa xuat file:', output)
