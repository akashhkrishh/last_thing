import re

def find_header_row_with_max_quarters(xls, sheet_name):
    df_sample = xls.parse(sheet_name, header=None, nrows=10)
    quarter_pattern = re.compile(r"Q[1-4]'?\d{0,2}")
    max_count = 0
    header_row_idx = None
    for i, row in df_sample.iterrows():
        count = sum(bool(quarter_pattern.search(str(cell))) for cell in row)
        if count > max_count:
            max_count = count
            header_row_idx = i
    return header_row_idx