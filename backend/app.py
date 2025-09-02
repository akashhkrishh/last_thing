import os
import re
import warnings
from typing import List, Dict, Any, Tuple, Optional

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from langchain_ollama import OllamaLLM
from werkzeug.utils import secure_filename

from utils import find_header_row_with_max_quarters

# --- Configuration ---
warnings.filterwarnings("ignore", category=FutureWarning, message="Downcasting behavior in `replace` is deprecated")

# Flask App Initialization
app = Flask(__name__)
CORS(app)

# --- Constants and Configuration ---
APP_ROOT = app.root_path
UPLOAD_FOLDER = os.path.join(APP_ROOT, 'uploads')
CLEANED_FOLDER = os.path.join(APP_ROOT, 'cleaned')
INSIGHTS_FOLDER = os.path.join(APP_ROOT, 'insights')
LLM_MODEL = "llama3.2"
SHEETS_TO_SKIP = ['Performance by key geography']

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['CLEANED_FOLDER'] = CLEANED_FOLDER
app.config['INSIGHTS_FOLDER'] = INSIGHTS_FOLDER

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(CLEANED_FOLDER, exist_ok=True)
os.makedirs(INSIGHTS_FOLDER, exist_ok=True)

# --- Helper Functions ---

def _clean_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    df_clean = df.dropna(axis=0, how='all').dropna(axis=1, how='all')
    df_clean.columns = [str(c).strip() if c else c for c in df_clean.columns]
    df_clean = df_clean.replace(r'^\s*$', np.nan, regex=True).infer_objects(copy=False)
    df_clean = df_clean.reset_index(drop=True)
    df_clean = df_clean.fillna("")
    return df_clean

def _process_sheet(xls: pd.ExcelFile, sheet_name: str, original_filename: str) -> Optional[Dict[str, Any]]:
    try:
        if sheet_name in SHEETS_TO_SKIP:
            print(f"Skipping specified sheet: {sheet_name}")
            return None
        header_row = find_header_row_with_max_quarters(xls, sheet_name)
        if header_row is None:
            print(f"No suitable header row found in sheet: {sheet_name}. Skipping.")
            return None
        df = xls.parse(sheet_name, header=header_row)
        df_clean = _clean_dataframe(df)
        if df_clean.empty:
            return None
        base_filename = os.path.splitext(original_filename)[0]
        cleaned_filename = f"{base_filename}_{sheet_name}.csv"
        cleaned_path = os.path.join(app.config['CLEANED_FOLDER'], cleaned_filename)
        df_clean.to_csv(cleaned_path, index=False)
        return {'sheet_name': sheet_name, 'cleaned_csv': cleaned_filename, 'rows': len(df_clean), 'columns': len(df_clean.columns)}
    except Exception as e:
        print(f"Error processing sheet '{sheet_name}': {e}")
        return None

def _perform_comparative_analysis(df: pd.DataFrame, quarters: List[str]) -> Optional[Tuple[str, str]]:
    label_col = df.columns[0]
    df[label_col] = df[label_col].astype(str).str.strip()
    for q in quarters:
        df[q] = pd.to_numeric(df[q], errors='coerce')
    q1, q2 = quarters[0], quarters[1]
    diff_col = f"diff_{q1}_vs_{q2}"
    pct_col = f"pct_change_{q1}_vs_{q2}"
    df[diff_col] = df[q2] - df[q1]
    denominator = df[q1].abs().replace(0, np.nan)
    df[pct_col] = (df[diff_col] / denominator).fillna(0) * 100
    df['abs_diff'] = df[diff_col].abs()
    top_changes = df.sort_values('abs_diff', ascending=False).head(10)
    sheet_name = df.attrs.get('sheet_name', 'Unknown Sheet')
    summary_lines = [f"Sheet: {sheet_name}"]
    for _, row in top_changes.iterrows():
        q_values = ", ".join([f"{q}={row[q]:,.2f}" for q in quarters])
        summary_lines.append(f" - {row[label_col]}: {q_values}, Δ={row[diff_col]:,.2f}, Change={row[pct_col]:.2f}%")
    text_summary = "\n".join(summary_lines)
    headers = ["Label"] + quarters + ["Difference", "% Change"]
    md_table = f"### Top Changes in {sheet_name}\n\n| {' | '.join(headers)} |\n|{'-|'.join(['---'] * len(headers))}-|\n"
    for _, row in top_changes.iterrows():
        q_values = " | ".join([f"{row[q]:,.2f}" for q in quarters])
        md_table += f"| {row[label_col]} | {q_values} | {row[diff_col]:,.2f} | {row[pct_col]:.2f}% |\n"
    return text_summary, md_table

def _generate_llm_insight(full_summary: str, questions: str) -> str:
    SYSTEM_PROMPT = """You are a professional financial analyst. Given multi-sheet quarterly data summaries, generate a concise, insightful report focusing on key revenue trends, cost pressures, and notable variances. Use clear headings and bullet points."""
    USER_PROMPT_TEMPLATE = f"Financial Data Summary:\n{full_summary}\n\nAnalysis Focus:\n{questions}\n\nPlease provide a comprehensive consolidated insight report. Use dynamic headings and bullet points."
    try:
        llm = OllamaLLM(model=LLM_MODEL)
        prompt = f"{SYSTEM_PROMPT}\n\n{USER_PROMPT_TEMPLATE}"
        return llm.invoke(prompt).strip()
    except Exception as e:
        print(f"LLM generation failed: {e}")
        raise

def _generate_chat_response(analysis_context: str, chat_history: List[Dict[str, str]], user_question: str) -> str:
    """Generates a contextual chat response using an LLM."""
    SYSTEM_PROMPT = """You are a helpful financial assistant chatbot having a follow-up conversation about a report you generated. Use the 'Initial Analysis' as the primary source of truth. Use the 'Chat History' to understand the conversation flow. Answer the 'Current Question' concisely based on the provided information."""
    history_str = "\n".join([f"{msg['sender'].title()}: {msg['text']}" for msg in chat_history])
    USER_PROMPT_TEMPLATE = f"---\nInitial Analysis (Context):\n{analysis_context}\n---\nChat History:\n{history_str}\n---\nCurrent Question:\nUser: {user_question}\n---\nAssistant's Answer:"
    try:
        llm = OllamaLLM(model=LLM_MODEL)
        prompt = f"{SYSTEM_PROMPT}\n\n{USER_PROMPT_TEMPLATE}"
        return llm.invoke(prompt).strip()
    except Exception as e:
        print(f"LLM chat generation failed: {e}")
        raise

# --- Flask Routes ---

@app.route('/upload', methods=['POST'])
def upload_and_prepare_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part in the request'}), 400
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    try:
        filename = secure_filename(file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        xls = pd.ExcelFile(file_path)
        quarter_pattern = re.compile(r"Q[1-4]'?\d{2}")
        all_quarters = set()
        cleaned_files_manifest = []
        for sheet_name in xls.sheet_names:
            sheet_info = _process_sheet(xls, sheet_name, filename)
            if sheet_info:
                cleaned_files_manifest.append(sheet_info)
                df_clean = pd.read_csv(os.path.join(app.config['CLEANED_FOLDER'], sheet_info['cleaned_csv']))
                for col in df_clean.columns:
                    all_quarters.update([q.strip() for q in quarter_pattern.findall(str(col))])
        if not all_quarters:
            return jsonify({'error': 'No valid quarter columns (e.g., Q1\'24) found in file'}), 400
        def quarter_sort_key(q_str):
            match = re.match(r"Q([1-4])'(\d{2})", q_str)
            return (int(match.group(2)), int(match.group(1))) if match else (0, 0)
        sorted_quarters = sorted(list(all_quarters), key=quarter_sort_key)
        return jsonify({'message': 'File processed.', 'filename': filename, 'quarters': sorted_quarters, 'prepared_sheets': cleaned_files_manifest}), 200
    except Exception as e:
        print(f"Error in /upload: {e}")
        return jsonify({'error': f'An internal server error occurred: {e}'}), 500

@app.route('/analyze', methods=['POST'])
def analyze_data():
    try:
        data = request.json
        filename, quarters, questions = data.get('filename'), data.get('quarters'), data.get('questions', "Identify key revenue trends and cost challenges.")
        if not all([filename, quarters]) or len(quarters) < 2:
            return jsonify({'error': 'Missing required fields: filename and at least two quarters'}), 400
        summary_texts, md_tables = [], []
        cleaned_folder, base_filename = app.config['CLEANED_FOLDER'], os.path.splitext(filename)[0]
        for item in os.listdir(cleaned_folder):
            if item.startswith(base_filename) and item.endswith(".csv"):
                try:
                    sheet_name = item.replace(f"{base_filename}_", "").replace(".csv", "")
                    df = pd.read_csv(os.path.join(cleaned_folder, item))
                    df.attrs['sheet_name'] = sheet_name
                    df_cols_normalized = {str(c).strip().upper().replace("’", "'"): c for c in df.columns}
                    quarters_normalized = [q.strip().upper().replace("’", "'") for q in quarters]
                    if all(q_norm in df_cols_normalized for q_norm in quarters_normalized):
                        original_quarter_cols = [df_cols_normalized[q_norm] for q_norm in quarters_normalized]
                        summary, md_table = _perform_comparative_analysis(df, original_quarter_cols)
                        summary_texts.append(summary)
                        md_tables.append(md_table)
                except Exception as e:
                    print(f"Failed to analyze sheet from file '{item}': {e}")
        if not summary_texts:
            return jsonify({'error': 'No data found for the selected quarters in any sheet'}), 400
        full_summary = "\n\n".join(summary_texts)
        insight = _generate_llm_insight(full_summary, questions)
        final_md_content = f"# Financial Insight\n\n{insight}\n\n" + "\n".join(md_tables)
        insight_filename = f"{base_filename}_insight.md"
        insight_path = os.path.join(app.config['INSIGHTS_FOLDER'], insight_filename)
        with open(insight_path, "w", encoding="utf-8") as f:
            f.write(final_md_content)
        return jsonify({'message': 'Analysis complete.', 'insight_file': insight_filename, 'consolidated_insight': final_md_content}), 200
    except Exception as e:
        print(f"Error in /analyze: {e}")
        return jsonify({'error': f'An internal server error occurred: {e}'}), 500

@app.route('/chat', methods=['POST'])
def chat_with_analyst():
    """Handles follow-up chat questions based on the initial analysis."""
    try:
        data = request.json
        chat_history = data.get('chat_history', [])
        analysis_context = data.get('analysis_context', '')
        user_question = data.get('question', '')

        if not all([analysis_context, user_question]):
            return jsonify({'error': 'Missing required fields: analysis_context and question'}), 400

        # Append concise-answer instruction
        instruction = (
            "Response few words as possible. "
            "Provide key results and statistics clearly in plain text. "
            "Include numerical values, differences, and percentage changes where relevant. "
        )

        user_question_with_instruction = f"{user_question}\n\n{instruction}"

        bot_response = _generate_chat_response(
            analysis_context,
            chat_history,
            user_question_with_instruction
        )

        return jsonify({'response': bot_response}), 200

    except Exception as e:
        print(f"Error in /chat: {e}")
        return jsonify({'error': f'An internal server error occurred: {e}'}), 500


@app.route('/insights/<path:filename>')
def download_insight(filename):
    """Serves the generated insight file for download."""
    return send_from_directory(app.config['INSIGHTS_FOLDER'], filename, as_attachment=True)

if __name__ == '__main__':
    app.run(debug=True, port=5000)
