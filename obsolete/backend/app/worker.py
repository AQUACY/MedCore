"""Background worker for SLA overdue marking and escalation checks."""

import time

from app.modules.support.services.escalation import run_escalation_check


def main() -> None:
    print("MedCore worker started — escalation/SLA loop every 60s")
    while True:
        try:
            result = run_escalation_check()
            print(f"Escalation check: {result}")
        except Exception as exc:  # noqa: BLE001
            print(f"Worker error: {exc}")
        time.sleep(60)


if __name__ == "__main__":
    main()
