SAMPLE_DISCLAIMER = (
    "> **SAMPLE DATA — not actual hospital policy.** For development and demonstration only.\n\n"
)

SAMPLE_DOCUMENTS = [
    {
        "key": "med_error_sop",
        "seq": 1,
        "type": "SOP",
        "department": "PHARM",
        "classification": "internal",
        "owner": "pharmhead",
        "author": "pharmhead",
        "title": "Medication Error Management SOP",
        "description": "Procedure for identifying, reporting and managing medication errors.",
        "keywords": "medication error, wrong drug, incident, pharmacy, sample",
        "body": SAMPLE_DISCLAIMER
        + """# Medication Error Management SOP

## 1. Purpose

This SOP describes how staff at this hospital identify, contain and report a medication error.

## 2. Scope

Applies to all clinical and pharmacy staff involved in prescribing, dispensing or administering medicines.

## 3. Definitions

A medication error is any preventable event that may cause or lead to inappropriate medication use or patient harm.

## 4. Immediate actions

If a patient receives the wrong drug, the wrong dose, or a drug by the wrong route:

1. Ensure the patient is safe and seek urgent clinical review.
2. Stop further administration of the incorrect medicine.
3. Inform the nurse in charge and the responsible clinician.
4. Preserve the original packaging, leftover dose and administration record.

## 5. Reporting

### 5.1 When to report

Every medication error and every near miss is reported, including errors that did not reach the patient.

### 5.2 How to report

Staff should follow the hospital incident reporting process and complete the Medication Error Form the same shift. Do not wait for harm to become apparent.

### 5.3 Who is notified

Notify the Head of Pharmacy for dispensing errors and the nurse in charge for administration errors. Quality Assurance reviews every report.

## 6. Related documents

- Medication Safety Policy
- Incident Reporting Procedure
- Medication Error Form
""",
    },
    {
        "key": "med_safety_policy",
        "seq": 1,
        "type": "POL",
        "department": "PHARM",
        "classification": "internal",
        "owner": "pharmhead",
        "author": "pharmhead",
        "title": "Medication Safety Policy",
        "description": "Hospital policy for safe use of medicines.",
        "keywords": "medication safety, pharmacy, high-risk medicines, sample",
        "body": SAMPLE_DISCLAIMER
        + """# Medication Safety Policy

## 1. Policy statement

The hospital is committed to safe prescribing, dispensing and administration of medicines.

## 2. Responsibilities

The Head of Pharmacy owns this policy. Department heads ensure staff in their area follow it. All staff who handle medicines must complete required acknowledgements when a new version becomes effective.

## 3. High-risk medicines

High-risk medicines (including concentrated electrolytes, insulin and anticoagulants) follow additional independent double-check requirements described in the High-Risk Medication Guideline.

## 4. Errors

Medication errors are managed under the Medication Error Management SOP. They are never treated as a substitute for incident reporting.
""",
    },
    {
        "key": "incident_sop",
        "seq": 1,
        "type": "SOP",
        "department": "NURS",
        "classification": "internal",
        "owner": "nurshead",
        "author": "nurshead",
        "title": "Incident Reporting Procedure",
        "description": "How staff report clinical and operational incidents.",
        "keywords": "incident, reporting, near miss, sample",
        "body": SAMPLE_DISCLAIMER
        + """# Incident Reporting Procedure

## 1. Purpose

To ensure every incident and near miss is recorded so the hospital can learn from it.

## 2. What to report

Patient harm, near misses, medication errors, falls, equipment failure, and information governance breaches.

## 3. How to report

1. Make the patient or environment safe.
2. Inform the person in charge of the area.
3. Complete an incident report before the end of the shift.
4. Do not record blame. Record facts, time, location and immediate action.

## 4. Medication incidents

Medication incidents also follow the Medication Error Management SOP and require the Medication Error Form.
""",
    },
    {
        "key": "med_error_form",
        "seq": 1,
        "type": "FRM",
        "department": "PHARM",
        "classification": "internal",
        "owner": "pharmhead",
        "author": "pharmappr",
        "title": "Medication Error Form",
        "description": "Form used when reporting a medication error.",
        "keywords": "form, medication error, sample",
        "body": SAMPLE_DISCLAIMER
        + """# Medication Error Form

Complete one form per event. Attach it to the incident report.

| Field | Entry |
|---|---|
| Date and time of event | |
| Location / ward | |
| Medicine (name, strength, route) | |
| What was intended | |
| What actually happened | |
| Reached the patient? | Yes / No |
| Immediate action taken | |
| Staff notified | |
| Form completed by | |
""",
    },
    {
        "key": "high_risk_gl",
        "seq": 1,
        "type": "GL",
        "department": "PHARM",
        "classification": "internal",
        "owner": "pharmhead",
        "author": "pharmhead",
        "title": "High-Risk Medication Guideline",
        "description": "Additional controls for high-risk medicines.",
        "keywords": "high-risk, insulin, anticoagulant, double check, sample",
        "overdue": True,
        "body": SAMPLE_DISCLAIMER
        + """# High-Risk Medication Guideline

## 1. High-risk list

Insulin, anticoagulants, concentrated potassium, methotrexate, and opioids are treated as high-risk.

## 2. Independent double check

Two registered practitioners check identity, drug, dose, route and time before administration.

## 3. Storage

High-risk items are stored separately from look-alike / sound-alike products.
""",
    },
    {
        "key": "confidentiality",
        "seq": 1,
        "type": "POL",
        "department": "ADMIN",
        "classification": "internal",
        "owner": "admin",
        "author": "admin",
        "title": "Patient Confidentiality Policy",
        "description": "How staff protect patient information.",
        "keywords": "confidentiality, privacy, records, sample",
        "body": SAMPLE_DISCLAIMER
        + """# Patient Confidentiality Policy

## 1. Principle

Patient information is used only for care, and only by staff who need it to do their job.

## 2. Do not

Do not discuss identifiable patients in public areas, on personal devices, or with family unless the patient has agreed.

## 3. Incidents

A confidentiality breach is reported through the Incident Reporting Procedure the same day.
""",
    },
    {
        "key": "hr_confidential",
        "seq": 1,
        "type": "POL",
        "department": "HR",
        "classification": "confidential",
        "owner": "hrhead",
        "author": "hrhead",
        "title": "Staff Disciplinary Policy",
        "description": "Restricted HR policy — must not appear for unauthorised staff.",
        "keywords": "disciplinary, hr, confidential, sample",
        "body": SAMPLE_DISCLAIMER
        + """# Staff Disciplinary Policy

This sample exists so permission tests can prove a confidential HR policy does not leak
into search results or 404-vs-403 behaviour for unauthorised staff.
""",
    },
]
