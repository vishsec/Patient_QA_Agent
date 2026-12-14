"""Deterministic messiness injector for the scale corpus (step A).

Takes ~100 of the ~2,000 generated patients and corrupts their chart the way
real-world data degrades: typos, abbreviations, mixed date formats,
copied-forward notes, unit chaos, and conflicting values across visits.
PII sentences are attached *after* messification so masking at ingest stays
reliable.
"""

import random

from corpus.patients import Labs, Meds, Note, Patient

ABBREVIATIONS = [
    ("Creatinine", "Cr"),
    ("Potassium", "K"),
    ("Sodium", "Na"),
    ("patient", "pt"),
    ("Patient", "Pt"),
    ("baseline", "base"),
    ("medication", "med"),
    ("twice daily", "BID"),
    ("once daily", "QD"),
    ("exacerbation", "exac"),
]

DATELINES = [
    "Seen 03/15/2025.",
    "Seen 15-Mar-2025.",
    "Seen 2025-03-15.",
    "Visit dated 04/02/25.",
    "Follow-up 2 Apr 2025.",
]

UNIT_CHAOS = {
    "mg/dL": "umol/L",
    "mmol/L": "mEq/L",
    "%": "mmol/mol",
}

PII_NAMES = [
    "Rohan Mehta",
    "Ananya Iyer",
    "Priya Nair",
    "Arjun Rao",
    "John Smith",
    "Emily Carter",
    "Michael Brown",
    "Sara Khan",
]

PII_PHONES = [
    "9876543210",
    "9123456780",
    "9988776655",
    "9012345678",
    "8765432109",
]


def pick_messy_indices(n: int, count: int, seed: int) -> list[int]:
    rng = random.Random(seed ^ 0x4D4553)
    return sorted(rng.sample(range(n), min(count, n)))


def _typo_word(word: str, rng: random.Random) -> str:
    if len(word) < 5:
        return word
    i = rng.randrange(1, len(word) - 2)
    kind = rng.choice(["swap", "double", "drop"])
    if kind == "swap":
        return word[:i] + word[i + 1] + word[i] + word[i + 2:]
    if kind == "double":
        return word[:i] + word[i] + word[i:]
    return word[:i] + word[i + 1:]


def _typo(text: str, rng: random.Random) -> str:
    words = text.split(" ")
    candidates = [i for i, w in enumerate(words) if len(w) >= 5]
    if not candidates:
        return text
    i = rng.choice(candidates)
    words[i] = _typo_word(words[i], rng)
    return " ".join(words)


def messify(patient: Patient, seed: int) -> Patient:
    rng = random.Random(seed)
    notes = []
    for note in patient.notes:
        text = note.text
        if note.week == 3 and notes and rng.random() < 0.35:
            text = notes[-1].text + " " + rng.choice(
                ["Continue current plan.", "Follow-up as scheduled."]
            )
        else:
            if rng.random() < 0.5:
                for full, abbr in ABBREVIATIONS:
                    if rng.random() < 0.6:
                        text = text.replace(full, abbr)
            if rng.random() < 0.6:
                text = _typo(text, rng)
            if rng.random() < 0.5:
                text = text.rstrip(".") + ". " + rng.choice(DATELINES)
            if rng.random() < 0.4:
                text += (
                    " Repeat sample gave Creatinine 1.9 mg/dL "
                    "on a different analyzer."
                )
        notes.append(Note(week=note.week, text=text))

    labs = []
    for lab in patient.labs:
        unit = lab.unit
        if rng.random() < 0.5:
            unit = UNIT_CHAOS.get(unit, unit)
        labs.append(Labs(analyte=lab.analyte, value=lab.value,
                         unit=unit, week=lab.week))

    meds = [
        Meds(name=m.name, dose=m.dose, frequency=m.frequency, week=m.week)
        for m in patient.meds
    ]

    return Patient(id=patient.id, age=patient.age, sex=patient.sex,
                   labs=labs, meds=meds, notes=notes)


def attach_pii(patient: Patient, seed: int) -> Patient:
    rng = random.Random(seed)
    if rng.random() >= 0.3 or not patient.notes:
        return patient
    notes = list(patient.notes)
    idx = rng.randrange(len(notes))
    name = rng.choice(PII_NAMES)
    phone = rng.choice(PII_PHONES)
    note = notes[idx]
    notes[idx] = Note(week=note.week,
                      text=f"{note.text} Contact {name} at {phone} for queries.")
    return Patient(id=patient.id, age=patient.age, sex=patient.sex,
                   labs=patient.labs, meds=patient.meds, notes=notes)
