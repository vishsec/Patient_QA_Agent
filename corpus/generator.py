"""Seeded procedural patient generator for scale testing (step A).

Generates longitudinal synthetic charts (labs over weeks 1/2/3/5, medication
titrations, causal clinical notes) using the exact v1 dataclasses, so the
generated corpus flows through the same masking / ingest / retrieval path as
the ten hand-written patients.

Deliberately uses a different drug vocabulary from the hand-written ten
(Metoprolol, Semaglutide, Apixaban, ... vs v1's Lisinopril, Metformin, ...)
so the v1 golden questions stay uniquely retrievable and remain a stable
before/after baseline.

Deterministic for a given (n, seed, messy_count, VERSION).
"""

import random

from corpus.messy import attach_pii, messify, pick_messy_indices
from corpus.patients import Labs, Meds, Note, Patient

N_PATIENTS = 2000
SEED = 42
MESSY_COUNT = 100
VERSION = 1
PREFIX = "S"

WEEKS = (1, 2, 3, 5)
NOTE_WEEKS = (1, 2, 3)

STORYLINES = [
    {
        "name": "hypertension_bb",
        "labs": [("Systolic", "mmHg", 130, 170, 0),
                 ("Creatinine", "mg/dL", 0.7, 1.7, 2)],
        "meds": [("Metoprolol", "25mg", "twice daily", 1),
                 ("Metoprolol", "25mg", "twice daily", 2),
                 ("Metoprolol", "50mg", "twice daily", 3)],
        "notes": {
            1: ["Started Metoprolol 25mg twice daily for blood pressure control; baseline Systolic {Systolic1} mmHg and Creatinine {Creatinine1} mg/dL.",
                "Initiated Metoprolol 25mg twice daily; baseline Systolic {Systolic1} mmHg with Creatinine {Creatinine1} mg/dL."],
            2: ["Systolic remained uncontrolled at {Systolic2} mmHg; Metoprolol tolerated without bradycardia.",
                "Blood pressure still {Systolic2} mmHg on Metoprolol; no side effects reported."],
            3: ["Systolic persistently {Systolic3} mmHg despite therapy; increased Metoprolol to 50mg twice daily.",
                "Uncontrolled at {Systolic3} mmHg; increased Metoprolol to 50mg twice daily."],
        },
    },
    {
        "name": "diabetes_glp1",
        "labs": [("HbA1c", "%", 6.0, 10.0, 1),
                 ("Creatinine", "mg/dL", 0.7, 1.5, 2)],
        "meds": [("Semaglutide", "0.25mg", "weekly", 1),
                 ("Semaglutide", "0.25mg", "weekly", 2),
                 ("Semaglutide", "0.5mg", "weekly", 3)],
        "notes": {
            1: ["Started Semaglutide 0.25mg weekly for type 2 diabetes; baseline HbA1c {HbA1c1}% and Creatinine {Creatinine1} mg/dL.",
                "Initiated Semaglutide 0.25mg weekly; baseline HbA1c {HbA1c1}% with Creatinine {Creatinine1} mg/dL."],
            2: ["HbA1c improved to {HbA1c2}% with mild nausea; Creatinine {Creatinine2} mg/dL.",
                "Glycemia better at HbA1c {HbA1c2}%; Semaglutide tolerated."],
            3: ["HbA1c remains {HbA1c3}%; increased Semaglutide to 0.5mg weekly.",
                "HbA1c at {HbA1c3}%; increased Semaglutide to 0.5mg weekly for tighter control."],
        },
    },
    {
        "name": "afib_anticoag",
        "labs": [("INR", "ratio", 1.0, 3.5, 1),
                 ("Creatinine", "mg/dL", 0.7, 1.6, 2)],
        "meds": [("Apixaban", "5mg", "twice daily", 1),
                 ("Apixaban", "5mg", "twice daily", 2),
                 ("Apixaban", "2.5mg", "twice daily", 3)],
        "notes": {
            1: ["Started Apixaban 5mg twice daily for atrial fibrillation; baseline INR {INR1} and Creatinine {Creatinine1} mg/dL.",
                "Initiated Apixaban 5mg twice daily; baseline INR {INR1} with Creatinine {Creatinine1} mg/dL."],
            2: ["INR stable at {INR2}; no bleeding reported on Apixaban.",
                "INR holding at {INR2} on Apixaban; no bruising."],
            3: ["Bruising noted with INR {INR3}; reduced Apixaban to 2.5mg twice daily.",
                "INR {INR3} with easy bruising; reduced Apixaban to 2.5mg twice daily."],
        },
    },
    {
        "name": "copd_steroid",
        "labs": [("Creatinine", "mg/dL", 0.7, 1.6, 2),
                 ("Sodium", "mmol/L", 130, 145, 0)],
        "meds": [("Prednisone", "40mg", "once daily", 1),
                 ("Prednisone", "40mg", "once daily", 2),
                 ("Prednisone", "20mg", "once daily", 3)],
        "notes": {
            1: ["Started Prednisone 40mg once daily for COPD exacerbation; baseline Creatinine {Creatinine1} mg/dL and Sodium {Sodium1} mmol/L.",
                "Initiated Prednisone 40mg once daily for COPD flare; baseline Creatinine {Creatinine1} mg/dL with Sodium {Sodium1} mmol/L."],
            2: ["Symptoms resolving; Creatinine {Creatinine2} mg/dL and Sodium {Sodium2} mmol/L.",
                "Breathing improved; Creatinine {Creatinine2} mg/dL with Sodium {Sodium2} mmol/L."],
            3: ["Exacerbation resolved; tapered Prednisone to 20mg once daily with Creatinine {Creatinine3} mg/dL.",
                "COPD flare settled; tapered Prednisone to 20mg once daily."],
        },
    },
    {
        "name": "hypothyroid",
        "labs": [("TSH", "mIU/L", 0.1, 9.0, 1),
                 ("Creatinine", "mg/dL", 0.7, 1.5, 2)],
        "meds": [("Levothyroxine", "75mcg", "once daily", 1),
                 ("Levothyroxine", "75mcg", "once daily", 2),
                 ("Levothyroxine", "100mcg", "once daily", 3)],
        "notes": {
            1: ["Started Levothyroxine 75mcg once daily; baseline TSH {TSH1} mIU/L and Creatinine {Creatinine1} mg/dL.",
                "Initiated Levothyroxine 75mcg once daily; baseline TSH {TSH1} mIU/L with Creatinine {Creatinine1} mg/dL."],
            2: ["TSH remains elevated at {TSH2} mIU/L; tolerating Levothyroxine.",
                "TSH still {TSH2} mIU/L on Levothyroxine."],
            3: ["TSH still {TSH3} mIU/L; increased Levothyroxine to 100mcg once daily.",
                "TSH elevated at {TSH3} mIU/L; increased Levothyroxine to 100mcg once daily."],
        },
    },
    {
        "name": "uti_fluoro",
        "labs": [("Creatinine", "mg/dL", 0.7, 1.8, 2),
                 ("Potassium", "mmol/L", 3.5, 5.6, 1)],
        "meds": [("Ciprofloxacin", "500mg", "twice daily", 1),
                 ("Ciprofloxacin", "500mg", "twice daily", 2)],
        "notes": {
            1: ["Started Ciprofloxacin 500mg twice daily for urinary tract infection; baseline Creatinine {Creatinine1} mg/dL and Potassium {Potassium1} mmol/L.",
                "Initiated Ciprofloxacin 500mg twice daily for UTI; baseline Creatinine {Creatinine1} mg/dL with Potassium {Potassium1} mmol/L."],
            2: ["Urinary symptoms persisting; Creatinine {Creatinine2} mg/dL with Potassium {Potassium2} mmol/L.",
                "UTI symptoms continue; Creatinine {Creatinine2} mg/dL and Potassium {Potassium2} mmol/L."],
            3: ["Infection cleared with Creatinine {Creatinine3} mg/dL; stopped Ciprofloxacin.",
                "UTI resolved; stopped Ciprofloxacin after Creatinine {Creatinine3} mg/dL."],
        },
    },
    {
        "name": "edema_mra",
        "labs": [("Potassium", "mmol/L", 3.5, 5.6, 1),
                 ("Creatinine", "mg/dL", 0.7, 1.7, 2)],
        "meds": [("Spironolactone", "25mg", "once daily", 1),
                 ("Spironolactone", "25mg", "once daily", 2),
                 ("Spironolactone", "12.5mg", "once daily", 3)],
        "notes": {
            1: ["Started Spironolactone 25mg once daily for edema; baseline Potassium {Potassium1} mmol/L and Creatinine {Creatinine1} mg/dL.",
                "Initiated Spironolactone 25mg once daily for fluid overload; baseline Potassium {Potassium1} mmol/L with Creatinine {Creatinine1} mg/dL."],
            2: ["Potassium climbed to {Potassium2} mmol/L; edema improving.",
                "Edema better but Potassium rose to {Potassium2} mmol/L."],
            3: ["Potassium reached {Potassium3} mmol/L; reduced Spironolactone to 12.5mg once daily.",
                "Hyperkalemia at {Potassium3} mmol/L; reduced Spironolactone to 12.5mg once daily."],
        },
    },
    {
        "name": "stable_pantop",
        "labs": [("Creatinine", "mg/dL", 0.7, 1.4, 2),
                 ("BUN", "mg/dL", 8, 30, 0)],
        "meds": [("Pantoprazole", "40mg", "once daily", 1),
                 ("Pantoprazole", "40mg", "once daily", 2),
                 ("Pantoprazole", "40mg", "once daily", 3)],
        "notes": {
            1: ["Started Pantoprazole 40mg once daily for reflux; baseline Creatinine {Creatinine1} mg/dL and BUN {BUN1} mg/dL.",
                "Initiated Pantoprazole 40mg once daily for reflux; baseline Creatinine {Creatinine1} mg/dL with BUN {BUN1} mg/dL."],
            2: ["Reflux controlled; Creatinine {Creatinine2} mg/dL and BUN {BUN2} mg/dL.",
                "Symptoms settled; Creatinine {Creatinine2} mg/dL with BUN {BUN2} mg/dL."],
            3: ["Remains stable on Pantoprazole 40mg with Creatinine {Creatinine3} mg/dL.",
                "Stable on Pantoprazole 40mg once daily; no dose change needed."],
        },
    },
]


def _make_patient(pid: str, rng: random.Random, cfg: dict) -> Patient:
    labs = []
    display = {}
    for analyte, unit, lo, hi, decimals in cfg["labs"]:
        for week in WEEKS:
            value = round(rng.uniform(lo, hi), decimals)
            display[f"{analyte}{week}"] = f"{value:.{decimals}f}"
            labs.append(Labs(analyte=analyte, value=value, unit=unit, week=week))

    meds = [
        Meds(name=name, dose=dose, frequency=frequency, week=week)
        for name, dose, frequency, week in cfg["meds"]
    ]

    notes = []
    for week in NOTE_WEEKS:
        template = rng.choice(cfg["notes"][week])
        notes.append(Note(week=week, text=template.format(**display)))

    return Patient(
        id=pid,
        age=rng.randint(28, 86),
        sex=rng.choice(["male", "female"]),
        labs=labs,
        meds=meds,
        notes=notes,
    )


def generate_patients(n: int = N_PATIENTS, seed: int = SEED) -> list[Patient]:
    rng = random.Random(seed)
    patients = []
    for i in range(1, n + 1):
        cfg = STORYLINES[(i - 1) % len(STORYLINES)]
        patients.append(_make_patient(f"{PREFIX}{i:04d}", rng, cfg))
    return patients


def build_corpus(n: int = N_PATIENTS, seed: int = SEED,
                 messy_count: int = MESSY_COUNT) -> list[Patient]:
    patients = generate_patients(n, seed)
    for offset, idx in enumerate(pick_messy_indices(n, messy_count, seed)):
        patients[idx] = messify(patients[idx], seed=seed + offset)
    for i, patient in enumerate(patients):
        patients[i] = attach_pii(patient, seed=seed * 31 + i)
    return patients
