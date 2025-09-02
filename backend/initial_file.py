import json
import os
import re
import warnings
import pandas as pd
import numpy as np
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from langchain_ollama import OllamaLLM
from werkzeug.utils import secure_filename

from utils import find_header_row_with_max_quarters

warnings.filterwarnings("ignore", category=FutureWarning, message="Downcasting behavior in `replace` is deprecated")
app = Flask(__name__)
CORS(app)

app.config['UPLOAD_FOLDER'] = os.path.join(app.root_path, 'uploads')
app.config['CLEANED_FOLDER'] = os.path.join(app.root_path, 'cleaned')
app.config['INSIGHTS_FOLDER'] = os.path.join(app.root_path, 'insights')

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['CLEANED_FOLDER'], exist_ok=True)
os.makedirs(app.config['INSIGHTS_FOLDER'], exist_ok=True)

@app.route('/upload_quarters', methods=['POST'])
def upload_quarters():
    try:
        file = request.files.get('file')
        if not file:
            return jsonify({'error': 'No file uploaded'}), 400

        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
        file.save(file_path)

        xls = pd.ExcelFile(file_path)
        quarter_pattern = re.compile(r"Q[1-4]'?\d{0,2}")

        quarters_set = set()

        for sheet_name in xls.sheet_names:
            try:
                header_row_idx = find_header_row_with_max_quarters(xls, sheet_name)
                if header_row_idx is None:
                    continue  # no header row found

                df = xls.parse(sheet_name, header=header_row_idx)

                # Debug print - can be removed later
                print(f"Sheet: {sheet_name}, header row: {header_row_idx}, columns: {list(df.columns)}")

                for col in df.columns:
                    matches = quarter_pattern.findall(str(col))
                    for q in matches:
                        quarters_set.add(q.strip())
            except Exception as e:
                print(f"Error processing sheet {sheet_name}: {e}")
                continue

        if not quarters_set:
            return jsonify({'error': 'No quarter columns found in file'}), 400

        # Sort quarters by year and quarter number for logical order:
        def quarter_sort_key(sort_q):
            m = re.match(r"Q([1-4])'(\d{2})", sort_q)
            if m:
                q_num = int(m.group(1))
                year = int(m.group(2))
                return year, q_num
            else:
                return 0, 0

        quarters_list = sorted(list(quarters_set), key=quarter_sort_key)
        return jsonify({
            'filename': filename,
            'quarters': quarters_list
        })

    except Exception as e:
        print(f"Error in /upload_quarters: {e}")
        return jsonify({'error': f'Internal server error: {e}'}), 500

def clean_dataframe(df):
    df_clean = df.dropna(axis=0, how='all').dropna(axis=1, how='all')
    df_clean.columns = [str(c).strip() if c else c for c in df_clean.columns]
    df_clean = df_clean.replace(r'^\s*$', np.nan, regex=True).infer_objects(copy=False)
    df_clean = df_clean.reset_index(drop=True)
    df_clean = df_clean.fillna("")
    return df_clean


@app.route('/analyze_quarters', methods=['POST'])
def process_existing_file():
    try:

        filename = request.form.get('filename')
        quarters_str = request.form.get('quarters')
        questions = request.form.get('questions', "Identify revenue trends and cost challenges")
        quarters = []
        if quarters_str:
            try:
                data = json.loads(quarters_str)  # parse JSON string to list
                if isinstance(data, list):
                    quarters = data
                else:
                    # If someone sends an object like {"1": "Q1'23"}
                    quarters = list(data.values())
            except json.JSONDecodeError:
                quarters = []

        print(f"Quarters: {quarters}")
        if not filename or not quarters:
            return jsonify({'error': 'Please provide filename and quarters'}), 400

        # Parse quarters string - handle quarters like "Q2'25 vs Q1'25"
        # quarters_raw = [q.strip() for q in quarter_str.split(',')]
        #
        # all_quarters = []
        # for q in quarters_raw:
        #     if 'vs' in q.lower():
        #         parts = re.split(r'\s*vs\s*', q, flags=re.IGNORECASE)
        #         all_quarters.extend([p.strip() for p in parts if p.strip()])
        #     else:
        #         all_quarters.append(q)

        # Remove duplicates and normalize
        quarters = list(sorted(set(quarters)))

        if len(quarters) < 2:
            return jsonify({'error': 'Please provide at least two distinct quarters'}), 400

        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        if not os.path.exists(file_path):
            return jsonify({'error': f'File {filename} not found on server'}), 404

        try:
            xls = pd.ExcelFile(file_path)
        except Exception as e:
            return jsonify({'error': f'Failed to read Excel file: {e}'}), 500

        cleaned_files = []
        summary_texts = []
        md_tables = []

        # Adjust this as per your actual data layout
        sheet_names = xls.sheet_names[2:]  # Skip first two sheets if needed
        for sheet_name in sheet_names:
            if sheet_name == 'Performance by key geography':
                continue
            try:
                header_row = find_header_row_with_max_quarters(xls, sheet_name)
                if header_row is None:
                    print(f"No header row found in sheet {sheet_name}")
                    continue

                df = xls.parse(sheet_name, header=header_row)
                df_clean = clean_dataframe(df)

                # Debug prints to help trace issues
                print(f"Sheet '{sheet_name}' cleaned columns: {df_clean.columns.tolist()}")
                print(f"Quarters requested: {quarters}")

                cleaned_filename = f"{os.path.splitext(filename)[0]}_{sheet_name}.csv"
                cleaned_path = os.path.join(app.config['CLEANED_FOLDER'], cleaned_filename)
                df_clean.to_csv(cleaned_path, index=False)

                cleaned_files.append({
                    'sheet_name': sheet_name,
                    'cleaned_csv': cleaned_filename,
                    'rows': len(df_clean),
                    'columns': len(df_clean.columns)
                })

                # Normalize column names and quarters for matching
                df_cols = [str(c).strip().upper().replace("’", "'") for c in df_clean.columns]
                quarters_upper = [q.strip().upper().replace("’", "'") for q in quarters]

                if all(q in df_cols for q in quarters_upper):
                    label_col = df_clean.columns[0]
                    df_clean[label_col] = df_clean[label_col].astype(str).str.strip()

                    for q in quarters:
                        df_clean[q] = pd.to_numeric(df_clean[q], errors='coerce')

                    for i in range(len(quarters) - 1):
                        q1, q2 = quarters[i], quarters[i + 1]
                        diff_col = f"diff_{q1}_vs_{q2}"
                        pct_col = f"pct_change_{q1}_vs_{q2}"
                        df_clean[diff_col] = df_clean[q2] - df_clean[q1]
                        denominator = df_clean[q1].replace(0, np.nan).astype(float)
                        df_clean[pct_col] = (df_clean[diff_col] / denominator).fillna(0) * 100

                    first_diff_col = f"diff_{quarters[0]}_vs_{quarters[1]}"
                    df_clean['abs_diff'] = df_clean[first_diff_col].abs()
                    top_changes = df_clean.sort_values('abs_diff', ascending=False).head(10)

                    sheet_summary = f"Sheet: {sheet_name}\n"
                    for _, row in top_changes.iterrows():
                        sheet_summary += f" - {row[label_col]}: "
                        for q in quarters:
                            sheet_summary += f"{q}={row[q]:,.2f}, "
                        sheet_summary += f"Δ={row[first_diff_col]:,.2f}, Change={row[f'pct_change_{quarters[0]}_vs_{quarters[1]}']:.2f}%\n"
                    summary_texts.append(sheet_summary)

                    md_table = f"### Top Changes in {sheet_name}\n\n"
                    md_table += "| Label | " + " | ".join(quarters) + " | Difference | % Change |\n"
                    md_table += "|-------|" + "------------|" * len(quarters) + "------------|----------|\n"
                    for _, row in top_changes.iterrows():
                        md_table += f"| {row[label_col]} | " + " | ".join([f"{row[q]:,.2f}" for q in
                                                                           quarters]) + f" | {row[first_diff_col]:,.2f} | {row[f'pct_change_{quarters[0]}_vs_{quarters[1]}']:.2f}% |\n"
                    md_tables.append(md_table)
                else:
                    print(f"Quarters {quarters_upper} not all found in columns for sheet {sheet_name}")

            except Exception as e:
                print(f"Skipping sheet {sheet_name} due to error: {e}")
                continue

        if not summary_texts:
            return jsonify({'error': 'No valid sheets with given quarters found'}), 400

        full_summary = "\n".join(summary_texts)

        SYSTEM_PROMPT = """
You are a professional financial analyst with expertise in quarterly earnings and financial reporting. 
Given multi-sheet quarterly data summaries, your task is to generate a concise, insightful, and well-structured report. 
Focus on highlighting key revenue trends, cost pressures, notable variances, and any other significant observations.
Please organize your response with clear headings and bullet points for easy readability.
"""

        USER_PROMPT_TEMPLATE = f"""
Financial Data Summary:
{full_summary}
Analysis Focus:
{questions}
Please provide a comprehensive consolidated insight report addressing the analysis focus above. Use dynamic headings and bullet points to clearly present your findings.
"""

        try:
            llm = OllamaLLM(model="llama3.2")
            prompt = SYSTEM_PROMPT + "\n" + USER_PROMPT_TEMPLATE
            insight = llm.invoke(prompt).strip()
        except Exception as e:
            return jsonify({'error': f'LLM generation failed: {e}'}), 500

        final_md_content = f"# Consolidated Insight   \n\n"
        final_md_content += insight + "\n\n"
        final_md_content += "\n".join(md_tables)

        insight_filename = f"{os.path.splitext(filename)[0]}_insight.md"
        insight_path = os.path.join(app.config['INSIGHTS_FOLDER'], insight_filename)

        with open(insight_path, "w", encoding="utf-8") as f:
            f.write(final_md_content)

        return jsonify({
            'message': 'File processed, cleaned, compared, and insight generated successfully',
            'cleaned_files': cleaned_files,
            'quarters': quarters,
            'consolidated_insight': insight,
            'insight_file': insight_filename
        }), 200

    except Exception as e:
        print(f"Error in /process_existing_file: {e}")
        return jsonify({'error': f'Internal server error: {e}'}), 500

@app.route('/insights/<path:filename>')
def download_insight(filename):
    return send_from_directory(app.config['INSIGHTS_FOLDER'], filename, as_attachment=True)

if __name__ == '__main__':
    app.run(debug=True)


