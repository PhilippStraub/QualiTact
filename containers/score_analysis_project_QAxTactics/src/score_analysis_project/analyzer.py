import io
import json
import logging
import pandas as pd
import numpy as np
from scipy.stats import fisher_exact
from itertools import product
import warnings

from score_analysis_project.config import (
    MIN_SUPPORT_TACTIC,
    MIN_SUPPORT_QA,
    USE_PSEUDOCOUNT,
    PSEUDOCOUNT,
    TANH_ALPHA,
    CONFIDENCE_K,
    DEFAULT_WEIGHTS
)

warnings.filterwarnings('ignore')

logger = logging.getLogger(__name__)


def drop_weak_columns(df, df_name):
    """Drops columns whose sum is < 1 and logs them"""
    counter = 0
    for column in df.columns.copy():
        if pd.api.types.is_numeric_dtype(df[column]):
            columnnsum = df[column].sum()
            if columnnsum < 1:
                counter += 1
                logger.info(f"Columns removed ({df_name}): '{column}' with sum {columnnsum}")
                df.drop(columns=column, inplace=True)
    logger.info(f"Column drop counter ({df_name}): {counter}")
    logger.info(f"Remaining columns in {df_name}: {len(df.columns)}")
    return df


def compute_metrics(x_series, y_series):
    """Computes statistical metrics for QA-Tactic pairs"""
    a = int(((x_series == 1) & (y_series == 1)).sum())
    b = int(((x_series == 0) & (y_series == 1)).sum())
    c = int(((x_series == 1) & (y_series == 0)).sum())
    d = int(((x_series == 0) & (y_series == 0)).sum())
    n = a + b + c + d

    n_series_1 = int((x_series == 1).sum())
    n_series_2 = int((y_series == 1).sum())

    if USE_PSEUDOCOUNT:
        a_pc, b_pc, c_pc, d_pc = a + PSEUDOCOUNT, b + PSEUDOCOUNT, c + PSEUDOCOUNT, d + PSEUDOCOUNT
    else:
        a_pc, b_pc, c_pc, d_pc = a, b, c, d

    if (a_pc + b_pc) > 0 and (c_pc + d_pc) > 0 and c_pc > 0:
        rr = (a_pc / (a_pc + b_pc)) / (c_pc / (c_pc + d_pc))
    else:
        rr = np.nan
    log_rr = np.log(rr) if (rr is not None and not np.isnan(rr) and rr > 0) else np.nan

    denom = (a+b)*(a+c)*(b+d)*(c+d)
    phi = (a*d - b*c) / np.sqrt(denom) if denom > 0 else np.nan

    try:
        _, p_value = fisher_exact([[a, b], [c, d]], alternative='two-sided')
    except Exception:
        p_value = np.nan
        
    T = a + b
    Q = a + c
    
    gm = np.sqrt(T * Q)
    confidence = 1 - np.exp(-gm / CONFIDENCE_K)
    
    return {
        'a': a, 'b': b, 'c': c, 'd': d, 'n': n, 
        'n_series_1': n_series_1, 'n_series_2': n_series_2,
        'logRR': log_rr,
        'phi': phi,
        'p_value': p_value,
        'confidence': confidence
    }


def compute_w_p(row):
    """Computes p-value weight"""
    p = row['p_value']
    if pd.isna(p):
        return np.nan
    w_p = 1.0 if (p is not None and p <= 0) else min(1.0, -np.log10(p)/3.0)
    return w_p


def compute_final_score(row, weights):
    """Computes final score with confidence"""
    w_logrr, w_phi = weights
    p = row['p_value']
    conf = row['confidence']
    
    if any(pd.isna(row[c]) for c in ['logRR_norm','phi_norm']) or pd.isna(p):
        return np.nan
        
    w_p = 1.0 if (p is not None and p <= 0) else min(1.0, -np.log10(p)/3.0)
    base_score = w_logrr * row['logRR_norm'] + w_phi * row['phi_norm']
    raw_score = w_p * base_score
    final_score = raw_score * conf
    
    # Prevents -0.0
    if final_score == 0:
        return 0
    return final_score


def compute_score_minus_conf(row, weights):
    """Computes score without confidence factor"""
    w_logrr, w_phi = weights
    p = row['p_value']
    
    if any(pd.isna(row[c]) for c in ['logRR_norm','phi_norm']) or pd.isna(p):
        return np.nan
        
    w_p = 1.0 if (p is not None and p <= 0) else min(1.0, -np.log10(p)/3.0)
    base_score = w_logrr * row['logRR_norm'] + w_phi * row['phi_norm']
    raw_score = w_p * base_score
    
    # Prevents -0.0
    if raw_score == 0:
        return 0
    return raw_score


async def analyze_scores(qa_file: bytes, tactics_file: bytes) -> tuple[dict, pd.DataFrame]:
    """
    Analyzes QA-Tactic relationships and computes scores
    
    Args:
        qa_file: Quality Attributes Excel file as bytes
        tactics_file: Tactics Excel file as bytes
        
    Returns:
        Tuple of (json_output, csv_dataframe)
    """
    logger.info("Score calculation initiated...")
    
    # Load Excel files from bytes
    try:
        qualitaetsattribute_df = pd.read_excel(io.BytesIO(qa_file))
        logger.info(f"Successfully loaded QA Excel file with {len(qualitaetsattribute_df)} rows")
    except Exception as e:
        logger.error(f"Error loading QA Excel file: {e}")
        raise ValueError(f"Invalid QA Excel file: {e}")
    
    try:
        taktiken_df = pd.read_excel(io.BytesIO(tactics_file))
        logger.info(f"Successfully loaded Tactics Excel file with {len(taktiken_df)} rows")
    except Exception as e:
        logger.error(f"Error loading Tactics Excel file: {e}")
        raise ValueError(f"Invalid Tactics Excel file: {e}")

    # Check whether line numbers are the same
    if len(qualitaetsattribute_df) != len(taktiken_df):
        error_msg = f'Number of lines in tactics ({len(taktiken_df)}) and QA ({len(qualitaetsattribute_df)}) files differs – alignment not possible.'
        logger.error(error_msg)
        raise ValueError(error_msg)

    # Drop NaN-values
    qualitaetsattribute_df = qualitaetsattribute_df.apply(pd.to_numeric, errors='coerce').fillna(0).astype(int)
    taktiken_df = taktiken_df.apply(pd.to_numeric, errors='coerce').fillna(0).astype(int)

    # Drop weak columns
    qualitaetsattribute_df = drop_weak_columns(qualitaetsattribute_df, "Qualitätsattribute")
    taktiken_df = drop_weak_columns(taktiken_df, "Taktiken")

    # compute metrics for all qa-tactic pairs
    results = []
    qa_cols = list(qualitaetsattribute_df.columns)
    tactic_cols = list(taktiken_df.columns)

    for qa, tactic in product(qa_cols, tactic_cols):
        m = compute_metrics(qualitaetsattribute_df[qa], taktiken_df[tactic])
        if m['n_series_1'] < MIN_SUPPORT_QA:
            continue
        if m['n_series_2'] < MIN_SUPPORT_TACTIC:
            continue
        m.update({'QA': qa, 'Tactic': tactic})
        results.append(m)

    metrics_df = pd.DataFrame(results)
    logger.info(f'Pairs considered for score calculation: {len(metrics_df)}')

    # normalization and score calculation
    norm_df = metrics_df.copy()
    norm_df['logRR_norm'] = np.tanh(TANH_ALPHA * norm_df['logRR'])
    norm_df['phi_norm'] = norm_df['phi']
    norm_df['w_p'] = norm_df.apply(compute_w_p, axis=1)
    norm_df['Score'] = norm_df.apply(lambda r: compute_final_score(r, DEFAULT_WEIGHTS), axis=1)
    norm_df['Score_minus_conf'] = norm_df.apply(lambda r: compute_score_minus_conf(r, DEFAULT_WEIGHTS), axis=1)

    # sort according to score
    norm_df.sort_values('Score', ascending=False, inplace=True)

    # Create JSON output
    json_output = {"Scores": []}

    for index, row in norm_df.iterrows():
        if pd.isna(row['Score']):
            continue

        qa = row['QA']
        tac = row['Tactic']
        
        sum1 = int(qualitaetsattribute_df[qa].sum())
        sum2 = int(taktiken_df[tac].sum())

        json_output["Scores"].append({
            "QualityAttribute": qa,
            "QualityAttribute_Sum": sum1,
            "Tactic": tac,
            "Tactic_Sum": sum2,
            "Score": round(row['Score'], 4) if pd.notna(row['Score']) else None,
            "Score_minus_conf": round(row['Score_minus_conf'], 4) if pd.notna(row['Score_minus_conf']) else None,
            "Confidence": round(row['confidence'], 4) if pd.notna(row['confidence']) else None,
        })

    logger.info(f"{len(json_output['Scores'])} Scores calculated successfully")

    # Create CSV DataFrame
    csv_output_df = norm_df.copy()
    csv_output_df.rename(columns={'Score': 'Score_default'}, inplace=True)
    final_cols = [
        'QA', 'Tactic', 'a', 'b', 'c', 'd', 'n', 
        'n_series_1', 'n_series_2', 'confidence', 
        'logRR', 'phi', 'p_value', 'w_p', 'logRR_norm', 'phi_norm', 
        'Score_default', 'Score_minus_conf'
    ]
    
    # When a column does not exist, fill missing with None or NaN
    for col in final_cols:
        if col not in csv_output_df.columns:
            csv_output_df[col] = np.nan

    final_df = csv_output_df[final_cols].sort_values('Score_default', ascending=False).reset_index(drop=True)

    logger.info("Score calculation finished successfully")
    
    return json_output, final_df
