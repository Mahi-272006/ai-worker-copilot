"""Local cached multilingual matching evaluation. Never downloads a model."""
import json
import os
import statistics
import time

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import torch
from app.tools.template_matching import get_embedding_model, match_task_template


def main():
    torch.set_num_threads(1)
    tasks = [
        {"assignment_id": "inspection", "title": "Transformer visual inspection",
         "description": "Inspect the transformer exterior and record visible damage."},
        {"assignment_id": "inventory", "title": "Spare parts inventory",
         "description": "Count spare parts in the warehouse and record quantities."},
    ]
    cases = [
        ("How do I inspect the transformer?", "inspection"),
        ("ट्रांसफार्मर का निरीक्षण कैसे करूँ?", "inspection"),
        ("Transformer inspection kaise karun?", "inspection"),
        ("Count the spare parts in the warehouse", "inventory"),
        ("गोदाम में अतिरिक्त पुर्जों की गिनती करें", "inventory"),
        ("Warehouse mein spare parts count karne hain", "inventory"),
    ]
    start = time.perf_counter()
    get_embedding_model()
    print(json.dumps({"model_load_ms": round((time.perf_counter() - start) * 1000, 1)}))
    times, correct = [], 0
    for message, expected in cases:
        start = time.perf_counter()
        result = match_task_template(message, tasks)
        times.append((time.perf_counter() - start) * 1000)
        matched = result["matches"][0]["assignment_id"] if result["status"] == "matched" else None
        correct += matched == expected
        print(json.dumps({"expected": expected, "matched": matched, "status": result["status"],
                          "latency_ms": round(times[-1], 1)}))
    print(json.dumps({"correct": correct, "cases": len(cases), "mean_ms": round(statistics.mean(times), 1)}))


if __name__ == "__main__":
    main()
