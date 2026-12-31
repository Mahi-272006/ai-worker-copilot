"""Small, synthetic multilingual evaluation. Requires the locally cached model."""
import json
import time

from app.tools.template_matching import match_task_template

TASKS = [
    {"assignment_id": "inspection", "title": "Distribution transformer inspection",
     "description": "Inspect the distribution transformer and record visible condition."},
    {"assignment_id": "meter", "title": "Meter reading collection",
     "description": "Collect and record customer electricity meter readings."},
    {"assignment_id": "inventory", "title": "Warehouse inventory count",
     "description": "Count spare parts in the warehouse and record stock quantities."},
]
CASES = [
    ("How do I inspect the distribution transformer?", "inspection"),
    ("Record customer meter readings", "meter"),
    ("Count spare parts in the warehouse", "inventory"),
    ("ट्रांसफॉर्मर का निरीक्षण कैसे करूँ?", "inspection"),
    ("बिजली के मीटर की रीडिंग दर्ज करनी है", "meter"),
    ("गोदाम में पुर्जों की गिनती करनी है", "inventory"),
    ("Mujhe transformer inspection karna hai", "inspection"),
    ("Customer meter ki reading record karni hai", "meter"),
    ("Warehouse mein spare parts count karne hain", "inventory"),
    ("Help me with my task", None),
    ("Book a flight to Paris", None),
]


def main():
    started = time.perf_counter()
    results = []
    for message, expected in CASES:
        tick = time.perf_counter()
        result = match_task_template(message, TASKS)
        predicted = result["matches"][0]["assignment_id"] if result["status"] == "matched" else None
        results.append({"message": message, "expected": expected, "predicted": predicted,
                        "status": result["status"], "correct": predicted == expected,
                        "seconds": round(time.perf_counter() - tick, 3)})
    duplicate = {**TASKS[0], "assignment_id": "inspection-2"}
    for message, tasks, expected_status in [
        ("Inspect the distribution transformer", [TASKS[0], duplicate], "ambiguous"),
        ("", TASKS, "needs_clarification"),
    ]:
        tick = time.perf_counter()
        result = match_task_template(message, tasks)
        results.append({"message": message, "expected_status": expected_status,
                        "status": result["status"], "correct": result["status"] == expected_status,
                        "seconds": round(time.perf_counter() - tick, 3)})
    print(json.dumps({"cases": len(results), "correct": sum(r["correct"] for r in results),
                      "elapsed_seconds": round(time.perf_counter() - started, 3),
                      "results": results}, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
