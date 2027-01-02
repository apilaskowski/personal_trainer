"""
Hevy REST API Client for Personal Trainer.
Handles fetching workouts, on-demand template synchronization,
and muscle group normalization directly from Hevy's official database.
"""

import os
import re
import json
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone

from src.config import EXERCISE_MUSCLE_OVERRIDES

HEVY_API_BASE = "https://api.hevyapp.com/v1"
_CACHE_FILE = os.path.join(os.path.dirname(__file__), "hevy_templates_cache.json")

# Normalizes Hevy's official API muscle group strings into our standard groups
HEVY_MUSCLE_NORMALIZATION = {
    "quadriceps": "Quads",
    "quads": "Quads",
    "hamstrings": "Hamstrings",
    "glutes": "Glutes",
    "calves": "Calves",
    "chest": "Chest",
    "lats": "Lats",
    "upper_back": "Upper / Mid Back",
    "lower_back": "Lower Back",
    "traps": "Upper / Mid Back",
    "trapezius": "Upper / Mid Back",
    "shoulders": "Shoulders",
    "deltoids": "Shoulders",
    "biceps": "Biceps",
    "triceps": "Triceps",
    "forearms": "Biceps",
    "adductors": "Hip Adductors",
    "abductors": "Hip Abductors",
    "abdominals": "Abs",
    "abs": "Abs",
    "core": "Abs",
    "obliques": "Obliques"
}

_OBLIQUE_TITLE_PATTERN = re.compile(
    r"\b("
    r"obliques?|"
    r"twists?|"
    r"side\s+(?:bends?|planks?|crunch(?:es)?|bridges?|jackknives?|raises?)|"
    r"heel\s+(?:taps?|touch(?:es)?|touchers?)|"
    r"wood\s*chop(?:per)?s?|"
    r"torso\s+rotations?|rotary\s+torso|"
    r"pallof|"
    r"windshield\s+wipers?|wipers?"
    r")\b",
    re.IGNORECASE,
)

_PUSH_UP_TITLE_PATTERN = re.compile(r"\bpush[\s-]*ups?\b", re.IGNORECASE)
_DECLINE_PUSH_UP_TITLE_PATTERN = re.compile(
    r"\b(?:decline|feet[\s-]+elevated)\b",
    re.IGNORECASE,
)
_UPPER_CHEST_TITLE_PATTERN = re.compile(
    r"\b("
    r"incline|"
    r"low[\s-]+to[\s-]+high|"
    r"upper\s+chest|"
    r"clavicular"
    r")\b",
    re.IGNORECASE,
)

_REAR_DELT_TITLE_PATTERN = re.compile(
    r"\b("
    r"rear|"
    r"posterior\s+delts?|"
    r"reverse\s+(?:(?:dumbbell|cable|machine|band|banded|seated|standing|incline|single[\s-]+arm|one[\s-]+arm)\s+)*(?:fly(?:e?s)?|pec\s+deck|crossovers?)|"
    r"face\s*pulls?|"
    r"back\s+fly(?:e?s)?|"
    r"bent[\s-]+over\s+(?:(?:lateral|side|dumbbell|cable|machine|band|banded|seated|standing|incline|prone|single[\s-]+arm|one[\s-]+arm)\s+)*raises?"
    r")\b",
    re.IGNORECASE,
)
_SHOULDER_PRESS_TITLE_PATTERN = re.compile(
    r"\b("
    r"press(?:es)?|"
    r"overhead|"
    r"ohp|"
    r"military|"
    r"arnold|"
    r"jerks?|"
    r"thrusters?|"
    r"handstand|"
    r"pike\s+push[\s-]*ups?"
    r")\b",
    re.IGNORECASE,
)
_SIDE_DELT_TITLE_PATTERN = re.compile(
    r"\b("
    r"(?<!iso-)(?<!iso )lateral|"
    r"side\s+(?:raises?|delts?|laterals?)|"
    r"medial\s+delts?|"
    r"upright\s+rows?|"
    r"high\s+pulls?|"
    r"lu\s+raises?|"
    r"y[\s-]+raises?"
    r")\b",
    re.IGNORECASE,
)
_FRONT_DELT_TITLE_PATTERN = re.compile(
    r"\b("
    r"front\s+(?:raises?|delts?)|"
    r"anterior\s+delts?|"
    r"plate\s+front|"
    r"bus\s+drivers?"
    r")\b",
    re.IGNORECASE,
)


def _is_oblique_exercise(exercise_title: str) -> bool:
    """Determines whether an abdominal exercise primarily targets the obliques."""
    if not exercise_title:
        return False
    title_lower = exercise_title.lower().strip()
    if re.search(r"\[abs\]", title_lower):
        return False
    if re.search(r"\[obliques?\]", title_lower):
        return True
    return bool(_OBLIQUE_TITLE_PATTERN.search(title_lower))


def _classify_chest_subregion(exercise_title: str) -> str:
    """Classifies a chest exercise into 'Upper Chest' vs. 'Mid / Lower Chest'."""
    title_lower = (exercise_title or "").lower().strip()
    if re.search(r"\[(?:mid|lower)(?:\s+chest)?\]", title_lower):
        return "Mid / Lower Chest"
    if re.search(r"\[upper(?:\s+chest)?\]", title_lower):
        return "Upper Chest"
    if _PUSH_UP_TITLE_PATTERN.search(title_lower):
        return "Upper Chest" if _DECLINE_PUSH_UP_TITLE_PATTERN.search(title_lower) else "Mid / Lower Chest"
    if title_lower and _UPPER_CHEST_TITLE_PATTERN.search(title_lower):
        return "Upper Chest"
    return "Mid / Lower Chest"


def _classify_shoulders_subregions(
    exercise_title: str,
    shoulder_weight: float,
    base_weights: dict[str, float],
) -> dict[str, float]:
    """
    Splits coarse Hevy 'Shoulders' credit into 'Front Delts', 'Side Delts', and/or 'Rear Delts'
    using primary/secondary exercise role and movement title keywords.
    """
    title_lower = (exercise_title or "").lower().strip()

    # 1. Explicit head bracket tags ([Front], [Side]/[Lateral], [Rear])
    if re.search(r"\[rear(?:\s+delts?)?\]", title_lower):
        return {"Rear Delts": shoulder_weight}
    if re.search(r"\[(?:side|lateral|medial)(?:\s+delts?)?\]", title_lower):
        return {"Side Delts": shoulder_weight}
    if re.search(r"\[(?:front|anterior)(?:\s+delts?)?\]", title_lower):
        return {"Front Delts": shoulder_weight}

    # Collapse "Iso-Lateral" equipment qualifier so bare "lateral" only matches medial-delt movements
    title_clean = re.sub(r"\biso[\s-]+lateral\b", "isolateral", title_lower)
    half = round(shoulder_weight * 0.5, 2)

    # 2. Secondary shoulder engagement (e.g. 0.5x on chest presses vs. back rows)
    if shoulder_weight < 1.0:
        if _REAR_DELT_TITLE_PATTERN.search(title_clean):
            return {"Rear Delts": shoulder_weight}
        if _SIDE_DELT_TITLE_PATTERN.search(title_clean) and not re.search(r"\bpress(?:es)?\b", title_clean):
            return {"Side Delts": shoulder_weight}
        pull_primaries = {"Upper / Mid Back", "Lats", "Lower Back"}
        has_pull_primary = any(
            m in pull_primaries and w >= 1.0
            for m, w in base_weights.items()
            if m != "Shoulders"
        )
        if has_pull_primary:
            return {"Rear Delts": shoulder_weight}
        return {"Front Delts": shoulder_weight}

    # 3. Primary shoulder exercises (1.0x)
    if _REAR_DELT_TITLE_PATTERN.search(title_clean):
        return {"Rear Delts": shoulder_weight}

    # Combo anterior + lateral raises (e.g. "Front -> Lateral Raise", "Around the World")
    if (
        (re.search(r"\bfront\b", title_clean) and _SIDE_DELT_TITLE_PATTERN.search(title_clean))
        or re.search(r"\baround\s+the\s+worlds?\b", title_clean)
    ):
        return {"Front Delts": half, "Side Delts": half}

    # Overhead / shoulder presses hit Front Delts primarily + Side Delts secondarily
    if _SHOULDER_PRESS_TITLE_PATTERN.search(title_clean):
        return {"Front Delts": shoulder_weight, "Side Delts": half}

    if _SIDE_DELT_TITLE_PATTERN.search(title_clean):
        return {"Side Delts": shoulder_weight}

    if _FRONT_DELT_TITLE_PATTERN.search(title_clean):
        return {"Front Delts": shoulder_weight}

    # Fallback using synergist muscles on custom templates without movement keywords
    if "Upper / Mid Back" in base_weights and "Triceps" not in base_weights:
        return {"Rear Delts": shoulder_weight}
    if "Triceps" in base_weights:
        return {"Front Delts": shoulder_weight, "Side Delts": half}

    return {"Front Delts": shoulder_weight}


def refine_exercise_muscle_weights(
    exercise_title: str,
    base_weights: dict[str, float],
    overrides: dict[str, dict[str, float]] | None = None,
) -> dict[str, float]:
    """
    Refines coarse Hevy muscle weights into granular sub-muscle targets using
    configured title overrides and deterministic exercise title rules.
    """
    title_norm = (exercise_title or "").lower().strip()
    override_map = EXERCISE_MUSCLE_OVERRIDES if overrides is None else overrides
    if title_norm and title_norm in override_map:
        return dict(override_map[title_norm])

    if not base_weights:
        return {}

    refined: dict[str, float] = {}
    for muscle, weight in base_weights.items():
        if muscle == "Shoulders":
            for delt_head, delt_weight in _classify_shoulders_subregions(title_norm, weight, base_weights).items():
                refined[delt_head] = max(refined.get(delt_head, 0.0), delt_weight)
            continue

        target = muscle
        if muscle == "Abs" and _is_oblique_exercise(title_norm):
            target = "Obliques"
        elif muscle == "Chest":
            target = _classify_chest_subregion(title_norm)
        refined[target] = max(refined.get(target, 0.0), weight)

    return refined

def normalize_hevy_muscle(muscle_name: str) -> str:
    """Normalizes a raw muscle string from Hevy to a standard group name."""
    if not muscle_name:
        return None
    key = muscle_name.lower().replace(" ", "_").strip()
    return HEVY_MUSCLE_NORMALIZATION.get(key)

def load_templates_cache() -> dict:
    """Loads the test fixtures / offline templates from disk."""
    if os.path.exists(_CACHE_FILE):
        try:
            with open(_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {k: v for k, v in data.items() if not k.startswith("_")}
        except Exception as e:
            print(f"[Warning] Could not load templates cache: {e}")
    return {}

# In-memory template cache for the current run
_CACHED_TEMPLATES = load_templates_cache()

def extract_muscle_weights(entry: dict) -> dict[str, float]:
    """
    Extracts weighted muscle mapping from a template entry:
    Primary muscle = 1.0 set credit
    Secondary muscles = 0.5 set credit
    """
    weights = {}
    primary = entry.get("primary")
    secondaries = entry.get("secondary", [])

    if not primary and entry.get("muscles"):
        muscles = entry.get("muscles")
        primary = muscles[0] if muscles else None
        secondaries = muscles[1:] if len(muscles) > 1 else []

    if primary:
        weights[primary] = 1.0

    for sec in secondaries:
        if sec and sec not in weights:
            weights[sec] = 0.5

    return weights

def fetch_template_from_hevy(template_id: str, api_key: str) -> dict:
    """Fetches a single exercise template from Hevy API by its ID."""
    if not template_id or not api_key:
        return {}

    url = f"{HEVY_API_BASE}/exercise_templates/{template_id}"
    headers = {
        "api-key": api_key,
        "Accept": "application/json",
        "User-Agent": "PersonalTrainer-App"
    }

    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            template = data.get("exercise_template", data)

            primary = normalize_hevy_muscle(template.get("primary_muscle_group"))
            secondaries = []
            for sec in template.get("secondary_muscle_groups", []):
                norm = normalize_hevy_muscle(sec)
                if norm and norm != primary and norm not in secondaries:
                    secondaries.append(norm)

            title = template.get("title", "")
            muscles_combined = ([primary] if primary else []) + secondaries
            print(f"[Hevy API] Synced template: '{title}' ({template_id}) -> primary: {primary}, secondary: {secondaries}")
            return {
                "title": title,
                "primary": primary,
                "secondary": secondaries,
                "muscles": muscles_combined
            }
    except urllib.error.HTTPError as e:
        print(f"[Warning] Could not fetch Hevy template {template_id} (HTTP {e.code})")
    except Exception as e:
        print(f"[Warning] Error fetching template {template_id}: {e}")

    return {}

def resolve_exercise_muscles(exercise_title: str, template_id: str = None, api_key: str = None) -> dict[str, float]:
    """
    Resolves an exercise to its targeted muscle groups with weights:
    Primary muscle = 1.0 set credit
    Secondary muscles = 0.5 set credit
    """
    global _CACHED_TEMPLATES

    title_lower = (exercise_title or "").lower().strip()
    if title_lower and title_lower in EXERCISE_MUSCLE_OVERRIDES:
        return dict(EXERCISE_MUSCLE_OVERRIDES[title_lower])

    # Check in-memory cache by template_id
    if template_id and template_id in _CACHED_TEMPLATES:
        entry = _CACHED_TEMPLATES[template_id]
        effective_title = exercise_title or entry.get("title", "")
        return refine_exercise_muscle_weights(effective_title, extract_muscle_weights(entry))

    # Live pull from Hevy API for exercises
    if template_id and api_key:
        template_data = fetch_template_from_hevy(template_id, api_key)
        _CACHED_TEMPLATES[template_id] = template_data
        if template_data:
            effective_title = exercise_title or template_data.get("title", "")
            return refine_exercise_muscle_weights(effective_title, extract_muscle_weights(template_data))

    # Match against cached titles as a fallback
    for cached_id, t_info in _CACHED_TEMPLATES.items():
        if t_info.get("title", "").lower().strip() == title_lower:
            effective_title = exercise_title or t_info.get("title", "")
            return refine_exercise_muscle_weights(effective_title, extract_muscle_weights(t_info))

    return {}

def get_workouts(api_key: str = None, page_count: int = 5) -> list[dict]:
    """
    Fetches recent workouts from the Hevy API.
    Strictly requires HEVY_API_KEY.
    """
    api_key = api_key or os.environ.get("HEVY_API_KEY")

    if not api_key:
        raise ValueError("HEVY_API_KEY is required to fetch workouts from Hevy API.")

    headers = {
        "api-key": api_key,
        "Accept": "application/json",
        "User-Agent": "PersonalTrainer-App"
    }

    all_workouts = []
    page = 1
    page_size = 10

    while page <= page_count:
        url = f"{HEVY_API_BASE}/workouts?page={page}&pageSize={page_size}"
        req = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                workouts = data.get("workouts", [])
                if not workouts:
                    break
                all_workouts.extend(workouts)
                page += 1
        except urllib.error.HTTPError as e:
            print(f"[Error] Failed to fetch Hevy workouts (HTTP {e.code}): {e.read().decode('utf-8')}")
            break
        except Exception as e:
            print(f"[Error] Failed to connect to Hevy API: {e}")
            break

    print(f"Successfully fetched {len(all_workouts)} workouts from Hevy API.")
    return all_workouts
