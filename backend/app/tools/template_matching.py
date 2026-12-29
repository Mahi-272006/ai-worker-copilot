
from functools import lru_cache
from sentence_transformers import SentenceTransformer
from sentence_transformers import util


# Multilingual model supporting English, Hindi and many other languages.
MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"

# Initial thresholds. These must be calibrated using our test examples.
MATCH_THRESHOLD = 0.45
AMBIGUITY_MARGIN = 0.06


@lru_cache(maxsize=1)
def get_embedding_model():
    """
    Load the embedding model only once.

    The model is reused for subsequent matching requests,
    rather than loading it every time.
    """
    return SentenceTransformer(MODEL_NAME)


def create_task_text(task: dict) -> str:
    """
    Combine the task title and description.

    Both fields help the model understand what the task means.
    """
    title = task.get("title") or ""
    description = task.get("description") or ""

    return f"{title}. {description}".strip()


def calculate_similarity(
    user_message: str,
    task: dict,
    model: SentenceTransformer,
) -> float:
    """
    Calculate semantic similarity between the worker's
    message and an assigned task using cosine similarity.
    """

    task_text = create_task_text(task)

    if not user_message.strip() or not task_text.strip():
        return 0.0

    embeddings = model.encode(
        [user_message, task_text],
        convert_to_tensor=True,
        normalize_embeddings=True,
    )

    similarity = util.cos_sim(
        embeddings[0],
        embeddings[1],
    ).item()

    return float(similarity)


def match_task_template(
    user_message: str,
    assigned_tasks: list[dict],
) -> dict:
    """
    Find the most relevant assigned task using
    multilingual semantic similarity.

    Possible results:
    - matched
    - ambiguous
    - not_found
    - needs_clarification
    """

    if not user_message or not user_message.strip():
        return {
            "status": "needs_clarification",
            "matches": [],
        }

    if not assigned_tasks:
        return {
            "status": "not_found",
            "matches": [],
        }

    model = get_embedding_model()

    task_texts = [
        create_task_text(task)
        for task in assigned_tasks
    ]

    # Ignore tasks without usable text.
    valid_tasks = [
        (task, task_text)
        for task, task_text in zip(assigned_tasks, task_texts)
        if task_text.strip()
    ]

    if not valid_tasks:
        return {
            "status": "not_found",
            "matches": [],
        }

    valid_tasks_list = [item[0] for item in valid_tasks]
    valid_texts = [item[1] for item in valid_tasks]

    # Encode the worker message and all candidate tasks.
    embeddings = model.encode(
        [user_message] + valid_texts,
        convert_to_tensor=True,
        normalize_embeddings=True,
    )

    message_embedding = embeddings[0]
    task_embeddings = embeddings[1:]

    # Compare the worker message with every assigned task.
    similarity_scores = util.cos_sim(
        message_embedding,
        task_embeddings,
    )[0]

    scored_tasks = []

    for task, score in zip(
        valid_tasks_list,
        similarity_scores,
    ):
        scored_tasks.append({
            **task,
            "match_score": round(float(score.item()), 4),
        })

    # Highest similarity first.
    scored_tasks.sort(
        key=lambda task: task["match_score"],
        reverse=True,
    )

    best_score = scored_tasks[0]["match_score"]

    # No sufficiently similar task.
    if best_score < MATCH_THRESHOLD:
        return {
            "status": "not_found",
            "matches": [],
        }

    # Check whether the best and second-best candidates
    # are too close to distinguish reliably.
    if len(scored_tasks) > 1:
        second_score = scored_tasks[1]["match_score"]

        if best_score - second_score < AMBIGUITY_MARGIN:
            return {
                "status": "ambiguous",
                "matches": scored_tasks[:3],
            }

    return {
        "status": "matched",
        "matches": [scored_tasks[0]],
    }
