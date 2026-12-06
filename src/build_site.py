"""
Build script for Personal Trainer Web Dashboard.
Fetches recent workouts (Hevy API or mock fallback), analyzes recovery,
and generates the static public/data.json file.
"""

import sys
import os

# Ensure repository root is on sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import hashlib
import json
from src.hevy_client import get_workouts
from src.analyzer import analyze_workouts

def compute_build_id(serialized_json: str) -> str:
    """Computes a deterministic 16-char SHA-256 build identifier for cache invalidation."""
    return hashlib.sha256(serialized_json.encode("utf-8")).hexdigest()[:16]

def build(output_dir: str = None) -> str:
    """Runs the analysis pipeline and outputs data.json and meta.json."""
    api_key = os.environ.get("HEVY_API_KEY")
    workouts = get_workouts(api_key=api_key)
    analysis = analyze_workouts(workouts, api_key=api_key)

    if output_dir is None:
        output_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "public")
    os.makedirs(output_dir, exist_ok=True)

    serialized = json.dumps(analysis, indent=2)
    data_file = os.path.join(output_dir, "data.json")
    with open(data_file, "w", encoding="utf-8") as f:
        f.write(serialized)

    build_id = compute_build_id(serialized)
    meta = {
        "build_id": build_id,
        "generated_at": analysis["generated_at"],
    }
    meta_file = os.path.join(output_dir, "meta.json")
    with open(meta_file, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(f"Successfully generated: {data_file} (build_id={build_id})")
    print(f"Today's Recommendation: {analysis['today_recommendation']['headline']}")
    return data_file

if __name__ == "__main__":
    build()
